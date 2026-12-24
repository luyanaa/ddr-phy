#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""PEX-level DDR1 TX-only pad characterization for the three requested corners.

The hard gate is the SSTL-2 output window (VOH >= VREF+310 mV, VOL <=
VREF-310 mV at 2.5 V nominal VTT/VREF). Propagation and OE-turnaround delays
are reported as informational, matching the DQ budget re-justification.
"""
import argparse
import json
import math
import tempfile
from pathlib import Path

import yaml

from emit_char_pad import ROOT, SPECS, model_lines, parse_measures, run_ngspice

CELL = ROOT / "sch/pads/ihp130/sstl2_tx.spice"
MODEL = Path("libs.tech/ngspice/models")
CASES = {
    "tt": ("tt", "typ", 27, 1.20, 2.50),
    "ss_low": ("ss", "wcs", 125, 1.08, 2.30),
    "ff_high": ("ff", "bcs", -40, 1.32, 2.70),
}


def pdk_root(dev, override):
    import glob
    import os
    required = [MODEL / "cornerRES.lib"] + [
        Path("libs.tech/ngspice/osdi") / f"{name}.osdi"
        for name in ("psp103", "psp103_nqs", "r3_cmc", "mosvar")
    ]
    candidates = [override] if override else sorted(
        glob.glob(os.path.expanduser(dev["char"]["root_glob"])), reverse=True
    )
    for path in candidates:
        root = Path(path).expanduser().resolve()
        if all((root / item).is_file() for item in required):
            return root
    raise SystemExit("IHP PDK root with matching ngspice models and all four OSDI files required")


def subckt_name(netlist):
    for line in Path(netlist).read_text().splitlines():
        words = line.split()
        if len(words) >= 2 and words[0].lower() == ".subckt":
            return words[1]
    raise SystemExit(f"no .subckt in {netlist}")


def transient_deck(vdd, vddio, subckt):
    ref = vddio / 2
    vtt = ref
    lines = f"""VCORE_TX vdd 0 {vdd}
VTX io 0 {vddio}
VREF ref 0 {ref}
VTT term 0 {vtt}
VDATA data 0 PWL(0 0 14n 0 14.3n {vdd} 19n {vdd} 19.3n 0 34n 0 34.3n {vdd} 69n {vdd} 69.3n 0)
VOE oe 0 PWL(0 0 5n 0 5.3n {vdd} 30n {vdd} 30.3n 0 40n 0 40.3n {vdd} 47n {vdd} 47.3n 0 55n 0 55.3n {vdd})
VOK ok 0 PWL(0 {vddio} 65n {vddio} 65.3n 0 72n 0 72.3n {vddio} 80n {vddio} 80.3n 0)
XTX data oe pad_tx ok vdd 0 io 0 {subckt}
CTERM pad_tx 0 5p
RTERM pad_tx term 50
.tran 20p 85n 0 20p
"""
    specs = (
        ("tx_rise", 13, "data", .5*vdd, "RISE", "pad_tx", ref+.31, "RISE"),
        ("tx_fall", 18, "data", .5*vdd, "FALL", "pad_tx", ref-.31, "FALL"),
        ("oe_on_l", 4, "oe", .5*vdd, "RISE", "pad_tx", ref-.31, "FALL"),
        ("oe_on_h", 39, "oe", .5*vdd, "RISE", "pad_tx", ref+.31, "RISE"),
        ("oe_off_l", 29, "oe", .5*vdd, "FALL", "pad_tx", vtt-.05, "RISE"),
        ("oe_off_h", 46, "oe", .5*vdd, "FALL", "pad_tx", vtt+.05, "FALL"),
        ("guard_off_h", 64, "ok", ref, "FALL", "pad_tx", vtt+.05, "FALL"),
        ("guard_off_l", 79, "ok", ref, "FALL", "pad_tx", vtt-.05, "RISE"),
    )
    measures = [f".meas tran {n} TRIG v({a}) VAL={av} TD={d}n {ae}=1 "
                f"TARG v({b}) VAL={bv} TD={d}n {be}=1" for n, d, a, av, ae, b, bv, be in specs]
    measures += [
        ".meas tran tx_low FIND v(pad_tx) AT=12n",
        ".meas tran tx_high FIND v(pad_tx) AT=18n",
        ".meas tran tx_enable_high FIND v(pad_tx) AT=61n",
        ".meas tran tx_io_peak MIN i(vtx) FROM=4n TO=85n",
    ]
    expected = [s[0] for s in specs] + ["tx_low", "tx_high", "tx_enable_high", "tx_io_peak"]
    return lines + "\n".join(measures), expected


def check(vdd, vddio, m):
    ref = vddio / 2
    failures = {}
    for key, (lo, hi) in {
        "tx_low": (0, ref - .31),
        "tx_high": (ref + .31, vddio),
        "tx_enable_high": (ref + .31, vddio),
    }.items():
        value = m.get(key)
        if value is None or not math.isfinite(value):
            failures[key] = {"actual": None, "limit": [lo, hi], "reason": "no_measurement"}
        elif not lo <= value <= hi:
            failures[key] = {"actual": value, "limit": [lo, hi]}
    watch = {}
    for key in ("tx_rise", "tx_fall", "oe_on_l", "oe_on_h",
                "oe_off_l", "oe_off_h", "guard_off_h", "guard_off_l"):
        value = m.get(key)
        watch[key] = value
    return failures, watch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdk-root")
    parser.add_argument("--cell-netlist", type=Path)
    parser.add_argument("--case", choices=CASES, action="append")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    dev = yaml.safe_load((SPECS / "devices/ihp130.yaml").read_text())
    pdk = pdk_root(dev, args.pdk_root)
    cell = args.cell_netlist.resolve(strict=True) if args.cell_netlist else CELL
    subckt = subckt_name(cell)
    results = {}
    with tempfile.TemporaryDirectory(prefix="ihp130-sstl2-tx-") as work:
        work = Path(work)
        setup = dev["char"]["spiceinit"].replace("@root@", str(pdk))
        (work / ".spiceinit").write_text("set num_threads=1\n" + setup)
        for name in args.case or CASES:
            mos, res, temp, vdd, vddio = CASES[name]
            header = f'''* IHP130 SSTL-2 TX-only witness point {name}
{model_lines(dev, pdk, f"mos_{mos}")}
.lib "{pdk / MODEL / 'cornerRES.lib'}" res_{res}
.include "{cell}"
.temp {temp}
'''
            body, expected = transient_deck(vdd, vddio, subckt)
            deck = work / f"{name}_transient.spice"
            deck.write_text(header + ".options klu method=gear maxord=2\n" + body + "\n.end\n")
            text = run_ngspice(work, deck, dev["char"]["ngspice_flags"], pdk)
            (work / f"{name}_ngspice.out").write_text(text)
            values = parse_measures(text)
            missed = set()
            for line in text.splitlines():
                words = line.split()
                if words[:2] == ["Error:", "measure"] and "trig(TARG)" in words and line.endswith("out of interval"):
                    missed.add(words[2])
            measurements = {k: None if k in missed else values.get(k) for k in expected}
            failures, watch = check(vdd, vddio, measurements)
            results[name] = dict(mos=mos, res=res, temp_c=temp, vdd=vdd, vddio=vddio,
                                 measurements_si=measurements, failures=failures,
                                 informational=watch)
            m = measurements
            fmt = lambda x: "no-cross" if x is None else f"{x*1e9:.3f}"
            print(f"{name}: {'FAIL' if failures else 'PASS'}; TX {fmt(m['tx_rise'])}/{fmt(m['tx_fall'])} ns, "
                  f"VOH/VOL {m['tx_high']:.3f}/{m['tx_low']:.3f} V", flush=True)
            if failures:
                print(json.dumps(failures, indent=2), flush=True)
            (work / f"{name}_ngspice.out").unlink()
    if args.output:
        args.output.write_text(json.dumps(dict(
            status="pex_or_custom_netlist", signoff=False, pdk=str(pdk),
            cell=str(cell), subckt=subckt, cases=results,
        ), indent=2) + "\n")
    return int(any(case["failures"] for case in results.values()))


if __name__ == "__main__":
    raise SystemExit(main())
