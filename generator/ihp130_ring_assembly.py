#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""QFN48 pad-ring assembly feasibility from measured cell sizes.

Not a full GDS ring: computes side requirements, die-size lower bounds,
QFN48 pinout mapping and centre-rail (TM2) resistance accumulation.
"""
import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "results/ihp130/padring-assembly-20261224"

# Physical cell dimensions (um) measured from generated metadata.
DEFAULT_CELLS = {
    "dq": {"width": 122.88, "depth": 209.10},
    "tx": {"width": 122.88, "depth": 164.60},
    "vddio": {"width": 50.0, "depth": 94.64},
    "vssio": {"width": 50.0, "depth": 94.64},
    "vdd": {"width": 50.0, "depth": 67.50},
    "vss": {"width": 50.0, "depth": 67.50},
    "vref": {"width": 50.0, "depth": 123.78},
    "corner": {"width": 95.20, "depth": 95.20},
}
PAD_GAP_UM = 2.0           # assumed pad-to-pad / corner-to-pad gap
CORE_W_UM = 645.61         # existing ddr1 core rectangle from packaging report
CORE_H_UM = 664.33
TM2_SHEET_OHM_SQ = 0.011   # IHP SG13G2 TopMetal2 (res_extraction.lvs)
TM2_BUS_WIDTHS_UM = (2.4, 10.0)


def pad_cell(net):
    if net in ("DQ0", "DQ1", "DQ2", "DQ3", "DQ4", "DQ5", "DQ6", "DQ7", "DQS"):
        return "dq"
    if net in ("DM", "CK", "CK#", "CKE", "CS#", "RAS#", "CAS#", "WE#") or net.startswith("A") or net.startswith("BA"):
        return "tx"
    return {"VDDIO": "vddio", "VSSIO": "vssio", "VDD": "vdd", "VSS": "vss", "VREF": "vref"}[net]


def side_layout(nets, cells, gap):
    width = sum(cells[pad_cell(n)]["width"] for n in nets) + gap * (len(nets) + 1)
    depth = max(cells[pad_cell(n)]["depth"] for n in nets)
    return width, depth, pad_cell


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pinout", type=Path, default=ROOT / "reports/ddr1/qfn48_pinout.csv")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()
    cells = DEFAULT_CELLS
    rows = list(csv.DictReader(args.pinout.open()))
    by_side = {s: [] for s in ("W", "S", "E", "N")}
    for r in rows:
        by_side[r["side"]].append((int(r["pin"]), r["net"]))
    for s in by_side:
        by_side[s].sort()

    out = {"cells_um": cells, "pad_gap_um": PAD_GAP_UM, "fixed_qfn48": {}, "rebalanced": {}}

    # Fixed QFN48 side assignment.
    fixed = {}
    max_side = 0
    for s in ("W", "S", "E", "N"):
        nets = [n for _, n in by_side[s]]
        w, depth, kinds = side_layout(nets, cells, PAD_GAP_UM)
        die_need = w + 2 * cells["corner"]["width"]
        max_side = max(max_side, die_need)
        fixed[s] = {"pins": [{"pin": p, "net": n, "cell": pad_cell(n)} for p, n in by_side[s]],
                    "signal_count": sum(1 for n in nets if pad_cell(n) in ("dq", "tx")),
                    "power_count": sum(1 for n in nets if pad_cell(n) not in ("dq", "tx")),
                    "pad_width_um": round(w, 2), "max_depth_um": round(depth, 2),
                    "die_side_needed_um": round(die_need, 2),
                    "has_vddio_pad": "VDDIO" in nets, "has_vssio_pad": "VSSIO" in nets,
                    "has_vdd_pad": "VDD" in nets, "has_vss_pad": "VSS" in nets}
    out["fixed_qfn48"] = {"sides": fixed, "die_side_lower_bound_um": round(max_side, 2)}

    # Depth-only bound with the existing core rectangle and per-side max depth.
    depth_w = CORE_W_UM + fixed["W"]["max_depth_um"] + fixed["E"]["max_depth_um"]
    depth_h = CORE_H_UM + fixed["N"]["max_depth_um"] + fixed["S"]["max_depth_um"]
    out["depth_core_bound_um"] = {"width": round(depth_w, 2), "height": round(depth_h, 2)}

    # Rebalanced mapping draft: 8 signals + 4 power per side (32 + 16).
    signals = ["CK", "CK#", "CKE", "CS#", "RAS#", "CAS#", "WE#",
               "A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10", "A11", "A12",
               "BA0", "BA1",
               "DQ0", "DQ1", "DQ2", "DQ3", "DQS", "DQ4", "DQ5", "DQ6", "DQ7", "DM"]
    power = ["VDDIO", "VDDIO", "VDDIO", "VDDIO", "VSSIO", "VSSIO", "VSSIO", "VSSIO", "VSSIO",
             "VDD", "VDD", "VDD", "VSS", "VSS", "VSS", "VREF"]
    balanced = {"W": [], "S": [], "E": [], "N": []}
    for i in range(8):
        balanced["W"].append(signals[i * 4 + 0])
        balanced["S"].append(signals[i * 4 + 1])
        balanced["E"].append(signals[i * 4 + 2])
        balanced["N"].append(signals[i * 4 + 3])
    for i in range(4):
        balanced["W"].append(power[i * 4 + 0])
        balanced["S"].append(power[i * 4 + 1])
        balanced["E"].append(power[i * 4 + 2])
        balanced["N"].append(power[i * 4 + 3])
    reb = {}
    max_reb = 0
    for s in ("W", "S", "E", "N"):
        w, depth, kinds = side_layout(balanced[s], cells, PAD_GAP_UM)
        die_need = w + 2 * cells["corner"]["width"]
        max_reb = max(max_reb, die_need)
        reb[s] = {"nets": balanced[s], "pad_width_um": round(w, 2),
                  "max_depth_um": round(depth, 2), "die_side_needed_um": round(die_need, 2),
                  "has_vddio_pad": "VDDIO" in balanced[s], "has_vssio_pad": "VSSIO" in balanced[s],
                  "has_vdd_pad": "VDD" in balanced[s], "has_vss_pad": "VSS" in balanced[s]}
    out["rebalanced"] = {"sides": reb, "die_side_lower_bound_um": round(max_reb, 2),
                         "note": "requires package pinout re-assignment; 8 signal + 4 power per side"}

    # Maximum signal width that still fits a 1.30 mm die with balanced sides.
    budget = 1300.0 - 2 * cells["corner"]["width"] - PAD_GAP_UM * 13 - 4 * cells["vddio"]["width"]
    out["signal_width_fit_1300um_balanced_um"] = round(budget / 8, 2)

    # TM2 ring-bus resistance accumulation (assume one perimeter bus per rail).
    # For each side, worst signal pad distance to nearest side power pad on same
    # rail; if the side has no pad for a rail, distance from a side end/corner.
    bus = {}
    for w_um in TM2_BUS_WIDTHS_UM:
        per_side = {}
        for s in ("W", "S", "E", "N"):
            nets = [n for _, n in by_side[s]]
            widths = [cells[pad_cell(n)]["width"] for n in nets]
            side_len = sum(widths) + PAD_GAP_UM * (len(widths) + 1)
            pos = PAD_GAP_UM
            centres = []
            for n, w in zip(nets, widths):
                centres.append((pos + w / 2, n))
                pos += w + PAD_GAP_UM
            rail = {}
            for rail_net in ("VDDIO", "VSSIO", "VDD", "VSS"):
                feeds = [x for x, n in centres if n == rail_net]
                if feeds:
                    worst = max(min(abs(x - f) for f in feeds) for x, n in centres)
                    mode = "side power pad"
                else:
                    # nearest feed assumed at side ends via corner bus
                    worst = max(min(x, side_len - x) for x, _ in centres)
                    mode = "corner/adjacent side (no local pad)"
                r = TM2_SHEET_OHM_SQ * (worst / w_um)
                rail[rail_net] = {"worst_distance_um": round(worst, 1),
                                  "R_ohm": round(r, 3), "feed": mode}
            per_side[s] = rail
        bus[f"{w_um}um"] = {"sheet_ohm_sq": TM2_SHEET_OHM_SQ, "sides": per_side}
    out["tm2_bus_resistance"] = bus

    # Pad-pitch compatibility with the old QFN48 coupon (114 um pitch).
    out["qfn48_coupon_pitch_check"] = {
        "old_coupon_pad_pitch_um": 114.0,
        "signal_cell_width_um": cells["tx"]["width"],
        "min_pitch_with_gap_um": cells["tx"]["width"] + PAD_GAP_UM,
        "compatible": (cells["tx"]["width"] + PAD_GAP_UM) <= 114.0,
    }

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "ring_feasibility.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
