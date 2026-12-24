#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Power-up Hi-Z leakage characterization of the IHP130 SSTL-2 DQ pad.

Runs on the final PEX deck (or any netlist with the same port order):
PU_OK=0, OE held either low (Hi-Z) or high (drive requested), and the PAD is
held at fixed voltages across 0..VDDIO (0/0.2/0.46/0.8/1.0 of the corner's
VDDIO; at tt/VDDIO=2.5 V this is exactly 0/0.5/1.15/2.0/2.5 V).

Transient-only carrier: the ss_low DC workbench is known to be brittle on the
distributed extracted RC mesh. Each PAD point is a separate constant-bias
transient run so the DC operating point starts settled (a PWL sweep of the
large extracted RC network has hundreds-of-ns relaxation tails that corrupt
naive plateau sampling). Current is measured through the ideal PAD voltage
source at 10 ns and 19 ns to confirm the plateau has settled.

This is SPICE evidence, not qualification. The native ESD junctions are
compact models and contribute reverse leakage by construction.
"""

import argparse
import concurrent.futures
import json
import math
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from emit_char_pad import ROOT, SPECS, parse_measures
from char_ihp130_sstl2 import CASES, MODEL, OSDI, SUBCKT, model_lines, pdk_root

DEFAULT_NETLIST = ROOT / "results/ihp130/sstl2-dq-route-eco/sstl2_dq_pex.spice"
FRACTIONS = (0.0, 0.20, 0.46, 0.80, 1.0)  # tt/VDDIO=2.5V -> 0/0.5/1.15/2.0/2.5 V
SAMPLE_EARLY_NS = 10.0
SAMPLE_LATE_NS = 19.0
TSTOP_NS = 20.0


def build_deck(cell, dev, pdk, mos, res, temp, vdd, vddio, oe_v, vpad):
    lines = [
        f"* IHP130 SSTL-2 DQ power-up Hi-Z leakage, OE={'1' if oe_v else '0'}, PAD={vpad:g}V",
        model_lines(dev, pdk, f"mos_{mos}"),
        f'.lib "{pdk / MODEL / "cornerRES.lib"}" res_{res}',
        f'.include "{cell}"',
        f".temp {temp}",
        f"VDD vdd 0 {vdd}",
        "VSS vss 0 0",
        f"VDDIO vddio 0 {vddio}",
        "VSSIO vssio 0 0",
        "VPU pu_ok 0 0",
        f"VOE oe 0 {oe_v}",
        "VOUT out 0 0",
        f"VREF ref 0 {vddio / 2}",
        f"XDUT out oe in pad ref pu_ok vdd vss vddio vssio {SUBCKT}",
        # Keep these shared-domain passives after the subckt instance: with
        # this ngspice 44.2 OSDI build, placing CIN before the instance makes
        # the initial operating point hit a singular OSDI internal node.
        "CIN in 0 30f",
        f"VPAD pad 0 {vpad:.6f}",
        ".options klu method=gear maxord=2",
        f".tran 0.2n {TSTOP_NS:.1f}n 0 0.5n",
        f".meas tran i_early FIND i(vpad) AT={SAMPLE_EARLY_NS:.3f}n",
        f".meas tran i_late FIND i(vpad) AT={SAMPLE_LATE_NS:.3f}n",
        ".end",
        "",
    ]
    return "\n".join(lines)


def run_one(job):
    tag, corner, oe, k, vpad, args = job
    dev = yaml.safe_load((SPECS / "devices/ihp130.yaml").read_text())
    pdk = pdk_root(dev, args.pdk_root)
    mos, res, temp, vdd, vddio = CASES[corner]
    out = Path(args.out_dir) / "hiz" / tag
    out.mkdir(parents=True, exist_ok=True)
    deck = out / f"{tag}_p{k}.spice"
    cell = args.cell_netlist.resolve()
    deck.write_text(build_deck(cell, dev, pdk, mos, res, temp, vdd, vddio,
                               vdd if oe else 0.0, vpad))
    setup = dev["char"]["spiceinit"].replace("@root@", str(pdk))
    (out / ".spiceinit").write_text("set num_threads=1\n" + setup)
    r = subprocess.run(
        ["ngspice", "-b", str(deck)], cwd=str(out), stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, timeout=600,
    )
    text = r.stdout.decode(errors="replace")
    (out / f"{tag}_p{k}.log").write_text(text)
    if r.returncode != 0 or "run simulation(s) aborted" in text.lower():
        return {"tag": tag, "corner": corner, "oe": oe, "k": k,
                "pad_v": vpad, "error": text[-1500:]}
    vals = parse_measures(text)
    early, late = vals.get("i_early"), vals.get("i_late")
    if late is None or early is None or not math.isfinite(late):
        return {"tag": tag, "corner": corner, "oe": oe, "k": k,
                "pad_v": vpad, "error": f"missing measurement\n{text[-1000:]}"}
    return {
        "tag": tag, "corner": corner, "oe": bool(oe), "k": k,
        "mos": mos, "res": res, "temp_c": temp, "vdd": vdd, "vddio": vddio,
        "pu_ok_v": 0.0, "pad_v": vpad,
        "i_early_a": early, "i_late_a": late,
        "i_late_nA": late * 1e9,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pdk-root")
    ap.add_argument("--cell-netlist", type=Path, default=DEFAULT_NETLIST)
    ap.add_argument("--out-dir", type=Path,
                    default=ROOT / "results/ihp130/pad-hiz-esd-20261224")
    ap.add_argument("--case", action="append", choices=("tt", "ss_low", "ff_high"),
                    help="repeat to select corners; default all three")
    ap.add_argument("--oe", action="append", type=int, choices=(0, 1),
                    help="repeat to select OE state; default both")
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    cases = args.case or ["ss_low", "tt", "ff_high"]
    oes = args.oe if args.oe is not None else [0, 1]
    jobs = []
    for corner in cases:
        _, _, _, _, vddio = CASES[corner]
        for oe in oes:
            tag = f"{corner}_oe{oe}"
            for k, f in enumerate(FRACTIONS):
                jobs.append((tag, corner, oe, k, round(f * vddio, 6), args))
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(args.workers, 4)) as ex:
        for res in ex.map(run_one, jobs):
            results.append(res)
    failures = [r for r in results if "error" in r]
    for r in failures:
        print(f"{r['tag']} p{r['k']}: ERROR {r['error'][-300:]}", flush=True)
    # Aggregate per corner/OE
    groups = {}
    for r in results:
        if "error" in r:
            continue
        key = (r["corner"], r["oe"])
        groups.setdefault(key, []).append(r)
    summary_rows = []
    for (corner, oe), rows in sorted(groups.items()):
        rows.sort(key=lambda x: x["k"])
        summary_rows.append({
            "corner": corner, "oe": oe, "tag": rows[0]["tag"],
            "vddio": rows[0]["vddio"],
            "points": [
                {"pad_v": r["pad_v"], "i_early_nA": r["i_early_a"] * 1e9,
                 "i_late_nA": r["i_late_nA"]} for r in rows
            ],
            "max_abs_i_late_nA": max(abs(r["i_late_nA"]) for r in rows),
        })
        txt = ", ".join(f"{r['pad_v']:.3f}V:{r['i_late_nA']:.4g}nA" for r in rows)
        print(f"{rows[0]['tag']}: {txt}", flush=True)
    summary = {
        "script": "generator/char_ihp130_hiz.py",
        "method": "constant-bias transient per PAD point, PU_OK=0, i(vpad)",
        "cell_netlist": str(args.cell_netlist),
        "fractions_of_vddio": list(FRACTIONS),
        "points_v_nominal_tt": [round(2.5 * f, 3) for f in FRACTIONS],
        "sample_times_ns": [SAMPLE_EARLY_NS, SAMPLE_LATE_NS],
        "groups": summary_rows,
        "raw_runs": results,
    }
    (args.out_dir / "hiz" / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
