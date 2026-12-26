#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Rebalanced QFN48 pinout + geometric bondplan for the 1.4 mm die.

This replaces the IHP AMS template `run_bondplan.py` step for the 1.4 mm
ring-sized die, because the template/package-library GDS is not present in
this workspace.  The estimator uses the *same* two geometry conventions the
old run_bondplan.py report shows:

  * bondwire length = planar Euclidean distance from die PAD port to package
    lead bond site (validated: reproduces all 48 old lengths within 0.1 um);
  * wire-to-wire gap = minimum 2-D distance between wire center segments
    minus 25 um wire diameter (validated: reproduces the old 67.1 um min gap
    and all per-pin gap values);
  * lead skew = |wire direction angle - package-centre-to-lead radial angle|
    (validated: reproduces the old max 2.0 deg skew).

Package lead coordinates are frozen from
`results/ihp130/package/qfn48_coupon_result.md` (OP_QFN48).  Die pad port
coordinates come from the measured pad-cell GDS ports (PAD text positions):
  - DQ  : 122.88 x 209.10 um, PAD port 35.23 um from left, 1.60 um inside top
  - TX  : 122.88 x 164.60 um, PAD port 34.83 um from left, 1.60 um inside top
  - power/VREF: 50.0 um wide, port 36.20 um from left, 6.1-6.7 um inside top
  - corner: 95.20 um; pad gap 2.0 um; die side 1400.0 um
Cell local +x is opposite the pin-order direction when the outer edge faces
out of the die, so port offset from the pin-order start = width - port_x.

All results are planning-level (signoff=false), not a 3-D EM extraction.
"""
import argparse
import csv
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LEADS = ROOT / "reports/ddr1/qfn48_op_leadframe_coords.csv"
OLD_BONDPLAN = ROOT / "results/ihp130/package/qfn48_coupon_result.md"

DIE_UM = 1400.0
CORNER_UM = 95.20
PAD_GAP_UM = 2.0
WIRE_UM = 25.0
# 8 signal + 4 power per side, pattern PSSSPSSPSPSS (power at slots 1,5,8,10).
# P was chosen over 12-slot S/P permutations for: >23 um min gap (no crossing),
# lowest max wire length (2937 um), balanced 2-3 signal runs between power pads.
PATTERN = "PSSSPSSPSPSS"

CELLS = {
    "dq":    {"width": 122.88, "port_x": 35.23, "inset": 1.60, "depth": 209.10},
    "tx":    {"width": 122.88, "port_x": 34.83, "inset": 1.60, "depth": 164.60},
    "vddio": {"width": 50.00, "port_x": 36.20, "inset": 6.70, "depth": 94.64},
    "vssio": {"width": 50.00, "port_x": 36.20, "inset": 6.70, "depth": 94.64},
    "vdd":   {"width": 50.00, "port_x": 36.20, "inset": 6.10, "depth": 67.50},
    "vss":   {"width": 50.00, "port_x": 36.20, "inset": 6.10, "depth": 67.50},
    "vref":  {"width": 50.00, "port_x": 36.20, "inset": 6.70, "depth": 123.78},
}

# (slot 1-based) -> net, per side in package pin order.
PINORDER = {
    "W": list(range(1, 13)),
    "S": list(range(13, 25)),
    "E": list(range(25, 37)),
    "N": list(range(37, 49)),
}
NETS = {
    "W": ["VDD", "CS#", "RAS#", "CAS#", "VDDIO", "CK", "CK#", "VSSIO",
          "WE#", "VSS", "CKE", "A0"],
    "S": ["VDD", "A1", "A2", "A3", "VDDIO", "A4", "A5", "VSSIO",
          "A6", "VSS", "A7", "A8"],
    "E": ["VDD", "A9", "DQ4", "DQ5", "VDDIO", "DQ6", "DQ7", "VSSIO",
          "DM", "VSS", "A10", "A11"],
    "N": ["VSSIO", "A12", "DQ0", "DQ1", "VDDIO", "DQ2", "DQ3", "VSSIO",
          "DQS", "VREF", "BA0", "BA1"],
}

POWER_NETS = {"VDDIO", "VSSIO", "VDD", "VSS", "VREF"}


def cell_of(net):
    if net in ("DQ0", "DQ1", "DQ2", "DQ3", "DQ4", "DQ5", "DQ6", "DQ7", "DQS"):
        return "dq"
    if net in POWER_NETS:
        return net.lower()
    return "tx"


def pad_name(side, slot):
    # Keep the old coupon W11..W0 / S0..S11 / E0..E11 / N11..N0 convention.
    if side in ("W", "N"):
        return f"{side}{11 - slot}"
    return f"{side}{slot}"


def parse_old_bondplan(path):
    path = Path(path)
    if path.suffix == ".csv":
        leads = {}
        with path.open() as f:
            for r in csv.DictReader(f):
                leads[int(r["pin"])] = {
                    "pkg_x_um": float(r["pkg_x_um"]),
                    "pkg_y_um": float(r["pkg_y_um"]),
                }
        if len(leads) != 48:
            raise SystemExit(f"expected 48 package leads in {path}, found {len(leads)}")
        return leads
    line_re = re.compile(
        r"\|\s*(\d+)\s*\|\s*([A-Za-z0-9_]+)\s*\|"
        r"\s*([-\d.]+)\s*/\s*([-\d.]+)\s*\|"
        r"\s*([-\d.]+)\s*/\s*([-\d.]+)\s*\|"
        r"\s*([\d.]+)\s*\|"
        r"\s*([-\d.]+)\s*\|\s*([-\d.]+)\s*\|\s*([-\d.]+)\s*\|"
    )
    leads = {}
    for line in Path(path).read_text().splitlines():
        m = line_re.match(line)
        if m:
            leads[int(m.group(1))] = {
                "pkg_x_um": float(m.group(5)),
                "pkg_y_um": float(m.group(6)),
            }
    if len(leads) != 48:
        raise SystemExit(f"expected 48 package leads in {path}, found {len(leads)}")
    return leads


def boundary():
    # Available inner side between corners; distribute slack plus the 2 um
    # corner-to-pad gap at both ends.
    between = DIE_UM - 2.0 * CORNER_UM
    run = sum(CELLS[cell_of(n)]["width"] for n in NETS["W"]) + PAD_GAP_UM * 13
    slack = between - run
    if slack < 0:
        raise SystemExit(f"pad run {run:.2f} exceeds available {between:.2f} um")
    # first cell start measured from the side centre, magnitude
    half_extent = DIE_UM / 2.0 - CORNER_UM - PAD_GAP_UM - slack / 2.0
    return run, slack, half_extent


def pad_xy(side, s, inset):
    """s = distance along pin-order direction from the first pad-cell start."""
    h = boundary()[2]
    if side == "W":  # start at +y (top), pin order goes -y; inward +x
        return (-DIE_UM / 2.0 + inset, h - s)
    if side == "S":  # start at -x (left), pin order +x; inward +y
        return (-h + s, -DIE_UM / 2.0 + inset)
    if side == "E":  # start at -y (bottom), pin order +y; inward -x
        return (DIE_UM / 2.0 - inset, -h + s)
    if side == "N":  # start at +x (right), pin order -x; inward -y
        return (h - s, DIE_UM / 2.0 - inset)
    raise ValueError(side)


def build_layout():
    rows = []
    for side in ("W", "S", "E", "N"):
        cursor = 0.0
        for slot0, (pin, net, typ) in enumerate(zip(PINORDER[side], NETS[side], PATTERN)):
            cell = cell_of(net)
            c = CELLS[cell]
            # local +x runs opposite the pin-order direction -> port offset
            # from the pin-order start of this cell.
            off = c["width"] - c["port_x"]
            x, y = pad_xy(side, cursor + off, c["inset"])
            kind = "power" if net in POWER_NETS else "signal"
            rows.append({
                "package": "qfn48",
                "pin": pin,
                "side": side,
                "slot": slot0 + 1,
                "pattern": typ,
                "bondplan_pad": pad_name(side, slot0),
                "net": net,
                "kind": kind,
                "cell": cell,
                "die_x_um": round(x, 2),
                "die_y_um": round(y, 2),
                "pad_s_um": round(cursor + off, 2),
                "cell_start_s_um": round(cursor, 2),
                "cell_width_um": c["width"],
            })
            cursor += c["width"] + PAD_GAP_UM
    return rows


def seg_dist(a, b, c, d):
    def pt_seg(p, a, b):
        vx, vy = b[0] - a[0], b[1] - a[1]
        wx, wy = p[0] - a[0], p[1] - a[1]
        L = vx * vx + vy * vy
        t = 0.0 if L == 0 else max(0.0, min(1.0, (wx * vx + wy * vy) / L))
        return math.hypot(p[0] - (a[0] + t * vx), p[1] - (a[1] + t * vy))

    def orient(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    o1, o2 = orient(a, b, c), orient(a, b, d)
    o3, o4 = orient(c, d, a), orient(c, d, b)
    if (o1 > 0) != (o2 > 0) and (o3 > 0) != (o4 > 0):
        return 0.0
    return min(pt_seg(a, c, d), pt_seg(b, c, d),
               pt_seg(c, a, b), pt_seg(d, a, b))


def audit(rows, leads):
    segs = []
    for r in rows:
        p0 = (r["die_x_um"], r["die_y_um"])
        q = leads[r["pin"]]
        p1 = (q["pkg_x_um"], q["pkg_y_um"])
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        r["pkg_x_um"] = p1[0]
        r["pkg_y_um"] = p1[1]
        r["wire_len_um"] = round(math.hypot(dx, dy), 1)
        ang = math.degrees(math.atan2(dy, dx))
        rad = math.degrees(math.atan2(p1[1], p1[0]))
        diff = (ang - rad + 180.0) % 360.0 - 180.0
        r["angle_deg"] = round(ang, 1)
        r["radial_deg"] = round(rad, 1)
        r["skew_deg"] = round(abs(diff), 1)
        segs.append((r, p0, p1))

    # per-wire min gap and crossings
    crossings = []
    for i in range(len(segs)):
        best = float("inf")
        for j in range(len(segs)):
            if i == j:
                continue
            d = seg_dist(segs[i][1], segs[i][2], segs[j][1], segs[j][2])
            if d == 0.0 and i < j:
                crossings.append((segs[i][0]["pin"], segs[j][0]["pin"]))
            gap = d - WIRE_UM
            if gap < best:
                best = gap
                segs[i][0]["nearest_pin"] = segs[j][0]["pin"]
        segs[i][0]["min_gap_um"] = round(best, 1)

    # dedupe crossings
    crossings = sorted(set(tuple(sorted(p)) for p in crossings))
    return crossings


def tm2_rail_distances(rows):
    """Worst along-side distance from any signal port to nearest same-side
    power pad carrying the rail (or to a side end when the rail is absent).
    Matches generator/ihp130_ring_assembly.py's first-order bus model."""
    out = {}
    side_len = sum(CELLS[cell_of(n)]["width"] for n in NETS["W"]) + PAD_GAP_UM * 13
    for side in ("W", "S", "E", "N"):
        side_rows = [r for r in rows if r["side"] == side]
        sig = [r for r in side_rows if r["kind"] == "signal"]
        rail = {}
        for rnet in ("VDDIO", "VSSIO", "VDD", "VSS"):
            feeds = [r["pad_s_um"] for r in side_rows
                     if r["net"] == rnet and r["kind"] == "power"]
            if feeds:
                worst = max(min(abs(r["pad_s_um"] - f) for f in feeds) for r in sig)
                mode = "side power pad"
            else:
                worst = max(min(r["pad_s_um"], side_len - r["pad_s_um"]) for r in sig)
                mode = "corner/adjacent-side bus"
            rail[rnet] = {
                "worst_distance_um": round(worst, 1),
                "r_2p4um_ohm": round(0.011 * worst / 2.4, 3),
                "r_10um_ohm": round(0.011 * worst / 10.0, 3),
                "feed": mode,
            }
        out[side] = rail
    return out


def write_pinout_csv(rows, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["package", "pin", "side", "bondplan_pad", "net", "kind"])
        for r in rows:
            w.writerow([r["package"], r["pin"], r["side"],
                        r["bondplan_pad"], r["net"], r["kind"]])


def write_bondplan_md(rows, leads, crossings, out, die_um):
    lens = [r["wire_len_um"] for r in rows]
    gaps = [r["min_gap_um"] for r in rows]
    skews = [r["skew_deg"] for r in rows]
    lines = [
        f"# Bondplan Report - qfn48 rebalanced {die_um/1000:.2f} mm die v.0.1",
        "",
        "Geometric replan (`scripts/replan_qfn48.py`); `run_bondplan.py` and",
        "`EP_PACKAGES_08022018.gds` were unavailable in this workspace.",
        "Package lead coordinates are frozen from the OP_QFN48 coupon report;",
        "die pad coordinates are measured pad-cell PAD port positions.",
        "",
        "## Summary",
        "",
        "| | |",
        "|---|---|",
        "| Design | qfn48_pinout_rebalanced |",
        "| Package | OP_QFN48 |",
        f"| Die size | {die_um/1000:.2f} x {die_um/1000:.2f} mm |",
        "| Pad pitch / opening | 8 signal + 4 power per side (mixed-width ring) |",
        "| Bondwires | 48 (48 to leads, 0 exposed-pad downbonds) |",
        "| Wire width | 25 um |",
        f"| Wire length | {min(lens):.0f} .. {max(lens):.0f} um |",
        f"| Min wire-to-wire gap | {min(gaps):.0f} um |",
        f"| Max lead skew | {max(skews):.1f} deg |",
        f"| Wire crossings | {len(crossings)} |",
        "",
        "## Bond Table",
        "",
        "| Pin | Die pad | Die x/y (um) | Package x/y (um) | Length (um) | Angle (deg) | Skew (deg) | Min gap (um) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['pin']} | {r['bondplan_pad']} | "
            f"{r['die_x_um']:.1f} / {r['die_y_um']:.1f} | "
            f"{r['pkg_x_um']:.1f} / {r['pkg_y_um']:.1f} | "
            f"{r['wire_len_um']:.1f} | {r['angle_deg']:.1f} | "
            f"{r['skew_deg']:.1f} | {r['min_gap_um']:.1f} |"
        )
    out.write_text("\n".join(lines) + "\n")


def summarize(rows, crossings):
    by_net = {r["net"]: r for r in rows}
    lens = [r["wire_len_um"] for r in rows]
    sig_lens = [r["wire_len_um"] for r in rows if r["kind"] == "signal"]
    dq_group = ["DQ0", "DQ1", "DQ2", "DQ3", "DQ4", "DQ5", "DQ6", "DQ7", "DQS", "DM"]
    dq_lens = {n: by_net[n]["wire_len_um"] for n in dq_group}
    dqs = by_net["DQS"]["wire_len_um"]
    dq_dqs_max = max(abs(v - dqs) for n, v in dq_lens.items() if n != "DQS")
    return {
        "wire_len_um": [min(lens), max(lens)],
        "signal_wire_len_um": [min(sig_lens), max(sig_lens)],
        "min_gap_um": min(r["min_gap_um"] for r in rows),
        "max_skew_deg": max(r["skew_deg"] for r in rows),
        "crossings": len(crossings),
        "dq_group_len_um": dq_lens,
        "dq_group_span_um": round(max(dq_lens.values()) - min(dq_lens.values()), 1),
        "dq_dqs_max_diff_um": round(dq_dqs_max, 1),
        "ck_ckn_diff_um": round(abs(by_net["CK"]["wire_len_um"] - by_net["CK#"]['wire_len_um']), 1),
    }


def main():
    global DIE_UM
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--die-um", type=float, default=DIE_UM)
    ap.add_argument("--old-bondplan", type=Path, default=DEFAULT_LEADS)
    ap.add_argument("--pinout-out", type=Path,
                    default=ROOT / "reports/ddr1/qfn48_pinout_rebalanced.csv")
    ap.add_argument("--bondplan-out", type=Path,
                    default=ROOT / "reports/ddr1/qfn48_bondplan_rebalanced.md")
    ap.add_argument("--json-out", type=Path, default=None)
    args = ap.parse_args()

    DIE_UM = args.die_um
    leads = parse_old_bondplan(args.old_bondplan)
    rows = build_layout()
    crossings = audit(rows, leads)

    # Sanity checks
    for side in ("W", "S", "E", "N"):
        sig = sum(1 for r in rows if r["side"] == side and r["kind"] == "signal")
        pwr = sum(1 for r in rows if r["side"] == side and r["kind"] == "power")
        assert sig == 8 and pwr == 4, (side, sig, pwr)
    counts = {}
    for r in rows:
        if r["kind"] == "power":
            counts[r["net"]] = counts.get(r["net"], 0) + 1
    assert counts == {"VDDIO": 4, "VSSIO": 5, "VDD": 3, "VSS": 3, "VREF": 1}, counts
    assert len({r["net"] for r in rows if r["kind"] == "signal"}) == 32
    if crossings:
        raise SystemExit(f"wire crossings detected: {crossings}")

    write_pinout_csv(rows, args.pinout_out)
    args.bondplan_out.parent.mkdir(parents=True, exist_ok=True)
    write_bondplan_md(rows, leads, crossings, args.bondplan_out, args.die_um)

    run, slack, half = boundary()
    summary = summarize(rows, crossings)
    tm2 = tm2_rail_distances(rows)
    data = {
        "meta": {
            "method": "2-D geometric estimator validated against old run_bondplan output",
            "template_run_bondplan_available": False,
            "package": "OP_QFN48",
            "die_size_um": args.die_um,
            "corner_um": CORNER_UM,
            "pad_gap_um": PAD_GAP_UM,
            "wire_diameter_um": WIRE_UM,
            "pattern": PATTERN,
            "pad_run_um": round(run, 2),
            "slack_um": round(slack, 2),
            "side_half_extent_um": round(half, 2),
            "lead_source": str(args.old_bondplan),
            "cell_geometry": CELLS,
            "signoff": False,
        },
        "summary": summary,
        "tm2_rail_service": tm2,
        "pins": rows,
    }
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(data, indent=2) + "\n")
    print(json.dumps({"summary": summary, "slack_um": slack,
                      "pinout": str(args.pinout_out),
                      "bondplan": str(args.bondplan_out)}, indent=2))


if __name__ == "__main__":
    main()
