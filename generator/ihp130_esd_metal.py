#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Conductor-only effective resistance check on a PEX deck.

Uses the resistor mesh from the PEX deck (MOS channels and diode junctions
excluded), same method as tools/ihp130_pex/mesh2.py. Reports the ESD path
segments and the post-rewire rppd->PAD metric (~13 ohm on golden v18).
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools/ihp130_pex"))
from mesh2 import load_deck, build_solver, reff_parallel  # noqa: E402

DEFAULT_NETLIST = ROOT / "sch/pads/ihp130/sstl2_dq_pex_golden.spice"
ESD_PAIRS = (
    ("pad_to_upper", "PAD", "DH_PAD"),
    ("upper_to_vddio", "DH_VDDIO", "VDDIO"),
    ("lower_to_pad", "DL_PAD", "PAD"),
    ("vssio_to_lower", "VSSIO", "DH_VSSIO"),
)


def analyze(path):
    resistors, _mos, rppd = load_deck(str(path))
    G, idx = build_solver(resistors)
    out = {"netlist": str(path), "pairs_ohm": {}}
    missing = []
    for name, a, b in ESD_PAIRS:
        if a not in idx or b not in idx:
            missing.append([name, a, b])
            continue
        out["pairs_ohm"][name] = round(reff_parallel(G, idx, a, [b]), 3)
    out["missing"] = missing
    p = out["pairs_ohm"]
    if "pad_to_upper" in p and "upper_to_vddio" in p:
        out["positive_total_ohm"] = round(p["pad_to_upper"] + p["upper_to_vddio"], 3)
    if "vssio_to_lower" in p and "lower_to_pad" in p:
        out["negative_total_ohm"] = round(p["vssio_to_lower"] + p["lower_to_pad"], 3)
    if rppd:
        out["rppd_pairs"] = list(rppd)
        if rppd[1] in idx and "PAD" in idx:
            out["rppd_out_to_pad_ohm"] = round(reff_parallel(G, idx, rppd[1], ["PAD"]), 3)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cell-netlist", type=Path, default=DEFAULT_NETLIST)
    ap.add_argument("--output", type=Path)
    args = ap.parse_args()
    result = analyze(args.cell_netlist.resolve())
    text = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text)
    print(text, end="")


if __name__ == "__main__":
    main()
