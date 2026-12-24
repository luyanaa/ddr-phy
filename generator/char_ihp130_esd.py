#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""SPICE-level ESD stress consistency check on the IHP130 SSTL-2 DQ PEX deck.

Applies an HBM-shaped 2 kV / 1.5 kOhm pulse (10 ns linear rise, 150 ns
exponential decay, Thevenin source + 1.5 kOhm series resistor) to the three
paths required by docs/ESD_STRESS_PLAN.md:

  PAD -> VSSIO  (VDDIO rail floating: series upper diode + rail clamp path)
  PAD -> VSSIO  (VDDIO externally grounded: upper diode alone)
  PAD -> VDDIO  (upper diode)
  VDDIO -> VSSIO (rail-clamp path)

This is an evidence-level compact-model check, NOT qualification:
  * BSIM/compact models do not describe snapback or second breakdown;
  * "diodevdd_2kv/diodevss_2kv" are PDK cell names, not measured HBM grades;
  * the check only covers forward conduction / clamping levels.
"""

import argparse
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
V_HBM = 2000.0
R_HBM = 1500.0
T_RISE = 10e-9
TAU = 150e-9
T_STOP = 100e-9
SAMPLE_TIMES = (5e-9, 10e-9, 15e-9, 20e-9, 50e-9, 100e-9)

SCENARIOS = {
    "pad_to_vssio_floating": {
        "stress": "pad", "ground": ("vssio",),
        "grounded_ports": ("out", "oe", "in", "ref", "pu_ok", "vdd", "vss", "vssio"),
    },
    "pad_to_vssio_vddio_gnd": {
        "stress": "pad", "ground": ("vssio", "vddio"),
        "grounded_ports": ("out", "oe", "in", "ref", "pu_ok", "vdd", "vss", "vssio", "vddio"),
    },
    "pad_to_vddio": {
        "stress": "pad", "ground": ("vddio", "vssio"),
        "grounded_ports": ("out", "oe", "in", "ref", "pu_ok", "vdd", "vss", "vssio", "vddio"),
    },
    "vddio_to_vssio": {
        "stress": "vddio", "ground": ("vssio",),
        "grounded_ports": ("out", "oe", "in", "ref", "pu_ok", "vdd", "vss", "vssio", "pad"),
    },
}


def hbm_pwl(t_stop=T_STOP, dt=1e-9):
    pts = [(0.0, 0.0), (T_RISE, V_HBM)]
    t = T_RISE + dt
    while t <= t_stop + 1e-15:
        pts.append((t, V_HBM * math.exp(-(t - T_RISE) / TAU)))
        t += dt
    if pts[-1][0] < t_stop:
        pts.append((t_stop, V_HBM * math.exp(-(t_stop - T_RISE) / TAU)))
    return "PWL(" + " ".join(f"{t*1e9:.4f}n {v:.4f}" for t, v in pts) + ")"


def build_deck(cell, dev, pdk, mos, res, temp, vddio, corner, scenario):
    sc = SCENARIOS[scenario]
    lines = [
        f"* IHP130 SSTL-2 DQ ESD stress: {scenario}",
        model_lines(dev, pdk, f"mos_{mos}"),
        f'.lib "{pdk / MODEL / "cornerRES.lib"}" res_{res}',
        f'.include "{cell}"',
        f".temp {temp}",
    ]
    # Grounded ports (all at 0 V except the stressed terminal).
    node_of = {"out": "out", "oe": "oe", "in": "in", "ref": "ref",
               "pu_ok": "pu_ok", "vdd": "vdd", "vss": "vss",
               "vddio": "vddio", "vssio": "vssio", "pad": "pad"}
    for port in sc["grounded_ports"]:
        net = node_of[port]
        src = {"out": "VOUT", "oe": "VOE", "in": "VIN", "ref": "VREF",
               "pu_ok": "VPU", "vdd": "VDD", "vss": "VSS",
               "vddio": "VDDIO", "vssio": "VSSIO", "pad": "VPAD"}[port]
        lines.append(f"{src} {net} 0 0")
    if "vddio" not in sc["grounded_ports"]:
        # Intentionally floating VDDIO rail: only the on-pad diodes/substrate
        # diodes return current to VSSIO. No external rail clamp.
        pass
    lines.append(f"XDUT out oe in pad ref pu_ok vdd vss vddio vssio {SUBCKT}")
    # HBM source and series resistor after the instance (see hiz note on
    # OSDI initial-operating-point ordering).
    lines += [
        f"VHBM hbm 0 {hbm_pwl()}",
        f"RHBM hbm {node_of[sc['stress']]} {R_HBM:g}",
        ".options klu method=gear maxord=2 reltol=1e-2 abstol=1e-9 vntol=1e-4 itl4=100",
        f".tran 1n {T_STOP*1e9:.1f}n 0 1n",
        ".meas tran i_hbm_min MIN i(vhbm) FROM=0 TO=100n",
        ".meas tran i_hbm_max MAX i(vhbm) FROM=0 TO=100n",
    ]
    probe_nodes = [
        "pad", "vddio", "vssio",
        "xdut.dh_pad", "xdut.dh_vddio", "xdut.dh_vssio",
        "xdut.dl_pad", "xdut.dl_vddio",
    ]
    for node in probe_nodes:
        tag = node.replace(".", "_")
        lines.append(f".meas tran v_{tag}_max MAX v({node}) FROM=0 TO=100n")
        lines.append(f".meas tran v_{tag}_min MIN v({node}) FROM=0 TO=100n")
        for t in SAMPLE_TIMES:
            lines.append(f".meas tran v_{tag}_t{int(t*1e9)} FIND v({node}) AT={t*1e9:.0f}n")
    for t in SAMPLE_TIMES:
        lines.append(f".meas tran i_hbm_t{int(t*1e9)} FIND i(vhbm) AT={t*1e9:.0f}n")
    lines += [".end", ""]
    return "\n".join(lines), probe_nodes


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pdk-root")
    ap.add_argument("--cell-netlist", type=Path, default=DEFAULT_NETLIST)
    ap.add_argument("--out-dir", type=Path,
                    default=ROOT / "results/ihp130/pad-hiz-esd-20261224")
    ap.add_argument("--scenario", action="append", choices=list(SCENARIOS),
                    help="repeat to select scenarios; default all four")
    ap.add_argument("--corner", default="tt", choices=("tt", "ss_low", "ff_high"))
    args = ap.parse_args()
    dev = yaml.safe_load((SPECS / "devices/ihp130.yaml").read_text())
    pdk = pdk_root(dev, args.pdk_root)
    mos, res_corner, temp, _vdd, vddio = CASES[args.corner]
    args.out_dir.mkdir(parents=True, exist_ok=True)
    scenarios = args.scenario or list(SCENARIOS)
    results = []
    for scenario in scenarios:
        out = args.out_dir / "esd" / scenario
        out.mkdir(parents=True, exist_ok=True)
        deck_text, probe_nodes = build_deck(
            args.cell_netlist.resolve(), dev, pdk, mos, res_corner, temp, vddio,
            args.corner, scenario)
        deck = out / f"{scenario}.spice"
        deck.write_text(deck_text)
        setup = dev["char"]["spiceinit"].replace("@root@", str(pdk))
        (out / ".spiceinit").write_text("set num_threads=1\n" + setup)
        r = subprocess.run(
            ["ngspice", "-b", str(deck)], cwd=str(out), stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, timeout=1200,
        )
        text = r.stdout.decode(errors="replace")
        (out / "ngspice.out").write_text(text)
        if r.returncode != 0 or "run simulation(s) aborted" in text.lower():
            res = {"scenario": scenario, "corner": args.corner,
                   "error": text[-2000:]}
            results.append(res)
            print(f"{scenario}: ERROR {text[-300:]}", flush=True)
            continue
        vals = parse_measures(text)
        if "i_hbm_min" not in vals or not math.isfinite(vals["i_hbm_min"]):
            res = {"scenario": scenario, "corner": args.corner,
                   "error": f"missing measurements\n{text[-1500:]}"}
            results.append(res)
            print(f"{scenario}: ERROR missing measures", flush=True)
            continue
        samples = {}
        samples_i = {}
        for t in SAMPLE_TIMES:
            tk = int(t * 1e9)
            samples[tk] = {
                node.replace(".", "_"): vals.get(f"v_{node.replace('.', '_')}_t{tk}")
                for node in probe_nodes
            }
            samples_i[tk] = vals.get(f"i_hbm_t{tk}")
        maxima = {}
        minima = {}
        for node in probe_nodes:
            tag = node.replace(".", "_")
            maxima[node] = vals.get(f"v_{tag}_max")
            minima[node] = vals.get(f"v_{tag}_min")
        res = {
            "scenario": scenario, "corner": args.corner,
            "mos": mos, "res": res_corner, "temp_c": temp, "vddio": vddio,
            "hbm": {"v_open_v": V_HBM, "r_series_ohm": R_HBM,
                    "rise_ns": T_RISE * 1e9, "tau_ns": TAU * 1e9,
                    "t_stop_ns": T_STOP * 1e9},
            "i_hbm_min_a": vals.get("i_hbm_min"),
            "i_hbm_max_a": vals.get("i_hbm_max"),
            "maxima_v": maxima, "minima_v": minima, "samples_v": samples,
            "samples_i_a": samples_i,
        }
        (out / "result.json").write_text(json.dumps(res, indent=2) + "\n")
        results.append(res)
        imax = max(abs(vals.get("i_hbm_min") or 0), abs(vals.get("i_hbm_max") or 0))
        vpadmax = max(abs(maxima.get("pad") or 0), abs(minima.get("pad") or 0))
        print(f"{scenario}: |I_hbm|max={imax:.4g} A, "
              f"PAD range [{minima.get('pad')}, {maxima.get('pad')}] V", flush=True)
    (args.out_dir / "esd" / "summary.json").write_text(json.dumps({
        "script": "generator/char_ihp130_esd.py",
        "corner": args.corner,
        "method": "HBM-shaped PWL 2 kV / 1.5 kOhm Thevenin source, tran",
        "cell_netlist": str(args.cell_netlist),
        "results": results,
    }, indent=2) + "\n")
    return 1 if any("error" in r for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
