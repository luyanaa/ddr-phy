#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Aux pad cells for the IHP130 DDR1 pad ring.

Builds compact power/ground pads, the board-VREF entry pad and the corner
cell.  Uses the same foundry-backed SG13G2 device masters and layer
geometry as generator/ihp130_dq_layout.py, with a simple stacked-row
router (M3 risers -> M4 channels -> M5 trunks -> M5/TM1 pad metal).

Cells:
  ihp130_pad_vddio / ihp130_pad_vssio  (VDDIO<->VSSIO active clamp + reverse diode)
  ihp130_pad_vdd   / ihp130_pad_vss    (VDD<->VSS 1.2 V-domain active clamp)
  ihp130_pad_vref                      (VREF entry: both pad diodes + rail clamp)
  ihp130_pad_corner                    (100 x 100 um four-rail L corner)
"""
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

import pya

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from ihp130_dq_layout import Drawing, METAL, VIA, TERMINALS, grid
from ihp130_dq_devices import build_devices

PDK = Path(os.environ.get(
    "IHP_PDK",
    os.path.expanduser("~/.ciel/ciel/ihp-sg13/versions/89d42ee6d2fd9b50b86a1aada6fee6673c3e6008/ihp-sg13g2"),
))

# Device keys: (model, total_w_um, l_um, ng)
HV = "sg13_hv_nmos"
HP = "sg13_hv_pmos"
LV = "sg13_lv_nmos"
LP = "sg13_lv_pmos"

RAILCLAMP_SPECS = [
    ("XRCLAMP", "rhigh", (0.8, 30.0, 1), ("VDDIO", "RC_NODE", "VSSIO")),
    ("XCCAP", HV, (34.0, 9.5, 1), ("VSSIO", "RC_NODE", "VSSIO", "VSSIO")),
    ("XIP", HP, (12.0, 0.45, 2), ("CLAMP_G", "RC_NODE", "VDDIO", "VDDIO")),
    ("XIN", HV, (6.0, 0.45, 2), ("CLAMP_G", "RC_NODE", "VSSIO", "VSSIO")),
    ("XCLAMPN", HV, (26.0, 0.45, 4), ("VDDIO", "CLAMP_G", "VSSIO", "VSSIO")),
]

# Core 1.2 V rail clamp uses HV (3.3 V-rated oxide) devices so a rail ESD
# excursion is not immediately across a 1.2 V thin oxide. The tradeoff is
# lower gate overdrive (inverter driven from the 1.2 V core rail), so the
# clamp NMOS is sized wider/longer to keep a useful on-conductance.
CORE_CLAMP_SPECS = [
    ("XRCLAMP_C", "rhigh", (0.8, 30.0, 1), ("VDD", "RC_NODE", "VSS")),
    ("XCCAP_C", HV, (30.0, 9.5, 1), ("VSS", "RC_NODE", "VSS", "VSS")),
    ("XIP_C", HP, (12.0, 0.45, 2), ("CLAMP_G", "RC_NODE", "VDD", "VDD")),
    ("XIN_C", HV, (6.0, 0.45, 2), ("CLAMP_G", "RC_NODE", "VSS", "VSS")),
    ("XCLAMPN_C", HV, (80.0, 0.45, 4), ("VDD", "CLAMP_G", "VSS", "VSS")),
]

REVERSE_DIODE = [
    # diodevss_2kv terminals (VDD, PAD, VSS); wire as reverse VSSIO->VDDIO diode.
    ("XDIODE", "diodevss_2kv", None, ("VDDIO", "VDDIO", "VSSIO")),
]


def key_of(model, dims):
    if model.startswith("diode"):
        return (model, 0.0, 0.0, 1)
    w, l, ng = dims
    return (model, float(w), float(l), int(ng))


def cells():
    vref_diodes = [
        ("XESDHI", "diodevdd_2kv", None, ("VDDIO", "VREF", "VSSIO")),
        ("XESDLO", "diodevss_2kv", None, ("VDDIO", "VREF", "VSSIO")),
    ]
    return {
        "ihp130_pad_vddio": dict(
            ports=["VDDIO", "VSSIO"], pad="VDDIO", ground="VSSIO",
            devices=REVERSE_DIODE + RAILCLAMP_SPECS),
        "ihp130_pad_vssio": dict(
            ports=["VDDIO", "VSSIO"], pad="VSSIO", ground="VSSIO",
            devices=REVERSE_DIODE + RAILCLAMP_SPECS),
        "ihp130_pad_vdd": dict(
            ports=["VDD", "VSS"], pad="VDD", ground="VSS",
            devices=CORE_CLAMP_SPECS),
        "ihp130_pad_vss": dict(
            ports=["VDD", "VSS"], pad="VSS", ground="VSS",
            devices=CORE_CLAMP_SPECS),
        "ihp130_pad_vref": dict(
            ports=["VREF", "VDDIO", "VSSIO"], pad="VREF", ground="VSSIO",
            devices=vref_diodes + RAILCLAMP_SPECS),
    }


NET_WIDTH = {
    "VDDIO": 2200, "VSSIO": 2800, "VDD": 1600, "VSS": 1600,
    "VREF": 1200, "RC_NODE": 600, "CLAMP_G": 600,
}


def channel_w(net):
    return NET_WIDTH.get(net, 700)


def alloc_trunks(nets, pad_net, core_left, core_right):
    # Pad-net trunk sits at the right with a reserved bond-pad column;
    # all other trunks stack from the left with generous spacing.
    pad_tx = grid(core_right - 9000)
    others = sorted((n for n in nets if n != pad_net),
                    key=lambda n: (-NET_WIDTH.get(n, 700), n))
    out = {pad_net: pad_tx}
    x = core_left + 1000
    for n in others:
        w = NET_WIDTH.get(n, 700)
        out[n] = grid(x + w // 2)
        x = grid(x + w + 700)
    left_guard = pad_tx - 8000 - 700
    if x > left_guard:
        raise ValueError(f"trunks do not fit left of pad metal: {x} > {left_guard}")
    return out

def mos_access(drawing, model, shape, dx, dy):
    """Non-heavy MOS access matching the golden pad device_access shape."""
    center = grid(dx + shape.cell.bbox().center().x)
    pins = {t: tuple((m, x + dx, y + dy) for m, x, y in ps)
            for t, ps in shape.ports.items()}
    pitch = 700
    slot = {t: center + int(i * pitch) for t, i in zip(("B", "D", "G", "S"), (-1.5, -.5, .5, 1.5))}
    access = {}
    m2 = drawing.layout.layer(METAL[2], 0)
    rails = tuple(pya.Region(shape.cell.begin_shapes_rec(m2)).merged().each())
    for term in ("G", "B"):
        x_out = slot[term]
        _, x, y = min(pins[term], key=lambda q: (abs(q[1] - x_out), q[1], q[2]))
        pt = pya.Point(x - dx, y - dy)
        b = next(r.bbox() for r in rails if r.inside(pt)).moved(dx, dy)
        drawing.box(METAL[2], min(b.left, x_out - 150), min(b.bottom, y - 150),
                    max(b.right, x_out + 150), max(b.top, y + 150))
        drawing.cut(2, x_out, y)
        access[term] = x_out, y, 200
    for t, direction in (("D", 1), ("S", -1)):
        y = pins[t][0][2] + direction * 300
        lo = min(slot[t], *(p[1] for p in pins[t]))
        hi = max(slot[t], *(p[1] for p in pins[t]))
        drawing.wire(2, lo, y, hi, y, 300, min_length=500)
        for level, x, _ in pins[t]:
            if level != 1:
                raise ValueError("expected M1 diffusion pickup")
            drawing.cut(1, x, y)
        drawing.cut_array(2, slot[t], y, 1, 1)
        access[t] = slot[t], y, 200
    return access


def lift_aux(drawing, pin):
    level, x, y = pin
    if level == 1:
        drawing.cut(1, x, y)
    drawing.wire(2, x, y, x, y, 300, min_length=500)
    drawing.cut(2, x, y)
    return x, y, 200


def resistor_access(drawing, shape, dx, dy):
    center = grid(dx + shape.cell.bbox().center().x)
    out = {}
    for term, off in zip(("R1", "R2", "B"), (-710, 0, 710)):
        level, x, y = shape.ports[term][0]
        x += dx
        y += dy
        xout = center + off
        if level == 1:
            drawing.cut(1, x, y)
        drawing.wire(2, x, y, xout, y, 300, min_length=500)
        drawing.cut(2, xout, y)
        out[term] = (xout, y, 200)
    return out


def device_access_aux(drawing, model, shape, dx, dy, term):
    if model.endswith("mos"):
        return mos_access(drawing, model, shape, dx, dy)[term]
    if model in ("rppd", "rhigh"):
        return resistor_access(drawing, shape, dx, dy)[term]
    level, x, y = shape.ports[term][0]
    return lift_aux(drawing, (level, x + dx, y + dy))


def build_cell(top_name, spec, out):
    devs = spec["devices"]
    ports = spec["ports"]
    # Normalise device records to (name, model, key, nets)
    records = []
    keys = set()
    for name, model, dims, nets in devs:
        key = key_of(model, dims)
        keys.add(key)
        records.append((name, model, key, nets))
    layout = pya.Layout()
    layout.dbu = 0.001
    top = layout.create_cell(top_name)
    shapes = build_devices(layout, out / "primitives", PDK, keys)
    drawing = Drawing(layout, top)

    # Core width fixed so guard+boundary yields 50.00 um total width:
    # guard adds 2*(3.9 + 0.7 + 0.2) = 9.6 um.
    core_left, core_right = 0, 40400
    y = 0
    placed = {}
    rows = []  # each row: list of placed device dicts + row_top/channel
    remaining = list(records)
    while remaining:
        row_devs = []
        used = 0
        gap = 2400
        take = []
        for rec in remaining:
            name, model, key, nets = rec
            b = shapes[key].cell.bbox()
            w = grid(b.right - b.left)
            need = w if not row_devs else w + gap
            if not row_devs or used + need <= (core_right - core_left) - 1000:
                take.append((rec, w))
                used += need
                row_devs.append(rec)
        if not take:
            raise ValueError("device wider than cell")
        # center row contents horizontally
        content_w = sum(w for _, w in take) + gap * (len(take) - 1)
        cursor = grid(core_left + (core_right - core_left - content_w) // 2)
        row_entries = []
        row_top = y
        for (name, model, key, nets), w in take:
            shape = shapes[key]
            bbox = shape.cell.bbox()
            dx = grid(cursor - bbox.left)
            dy = grid(y - bbox.bottom)
            top.insert(pya.CellInstArray(shape.cell.cell_index(), pya.Trans(dx, dy)))
            placed[name] = [bbox.left + dx, bbox.bottom + dy, bbox.right + dx, bbox.top + dy]
            row_entries.append((name, model, key, nets, shape, dx, dy))
            cursor = grid(cursor + w + gap)
            row_top = max(row_top, grid(dy + bbox.top))
        rows.append({"entries": row_entries, "top": row_top})
        remaining = [r for r in remaining if r not in row_devs]
        nets_in_row = []
        for name, model, key, nets, shape, dx, dy in row_entries:
            for n in nets:
                if n not in nets_in_row:
                    nets_in_row.append(n)
        y = row_top + 1440 + sum(channel_w(n) + 440 for n in nets_in_row) + 2500

    # Trunks: all nets that appear on devices or ports
    nets = []
    for _, _, _, ns in records:
        for n in ns:
            if n not in nets:
                nets.append(n)
    for p in ports:
        if p not in nets:
            nets.append(p)
    trunks = alloc_trunks(nets, spec["pad"], core_left, core_right)

    # Ensure trunks are unique and inside core
    assert len(set(trunks.values())) == len(trunks)

    trunk_min = {n: None for n in trunks}
    trunk_max = {n: None for n in trunks}

    # Route each row: per-net M4 channels above the row.
    for ri, row in enumerate(rows):
        chan_y = grid(row["top"] + 1440)
        net_pts = defaultdict(list)
        for name, model, key, nets, shape, dx, dy in row["entries"]:
            terms = TERMINALS[model]
            acc = {}
            for term, net in zip(terms, nets):
                x, ypin, rise_w = device_access_aux(drawing, model, shape, dx, dy, term)
                net_pts[net].append((x, ypin, rise_w))
        for net in net_pts:
            w = channel_w(net)
            y = chan_y + w // 2
            xs = []
            for x, ypin, rise_w in net_pts[net]:
                drawing.wire(3, x, ypin, x, y, rise_w)
                drawing.cut(3, x, y)
                xs.append(x)
            tx = trunks[net]
            xs.append(tx)
            drawing.wire(4, min(xs), y, max(xs), y, w, min_length=520)
            drawing.cut_array(4, tx, y, 3, 3)
            for yy in (y,):
                trunk_min[net] = yy if trunk_min[net] is None else min(trunk_min[net], yy)
                trunk_max[net] = yy if trunk_max[net] is None else max(trunk_max[net], yy)
            chan_y += w + 440
        y = row["top"] + 4000

    # Compute vertical stack extent and bond-pad metal above everything.
    base_top = max([r["top"] for r in rows] +
                   [v for v in trunk_max.values() if v is not None])
    pad_w = 16000
    pad_h = 16000
    pad_bot = grid(base_top + 2500)
    pad_top = grid(pad_bot + pad_h)
    gy0 = grid(-3900)
    gy1 = grid(pad_top + 3900)
    for net, tx in trunks.items():
        drawing.wire(5, tx, gy0, tx, gy1, NET_WIDTH.get(net, 700))
        trunk_min[net] = gy0
        trunk_max[net] = gy1

    # Bond-pad metal stack (M5 + TM1 + TM2) at the top, over the pad column.
    pad_tx = trunks[spec["pad"]]
    x0, x1 = pad_tx - pad_w // 2, pad_tx + pad_w // 2
    drawing.box(METAL[5], x0, pad_bot, x1, pad_top)
    drawing.box(METAL[6], x0, pad_bot, x1, pad_top)
    drawing.box(METAL[7], x0, pad_bot, x1, pad_top)
    for yy in range(grid(pad_bot + 1700), pad_top - 1500, 4200):
        drawing.tv1_array(pad_tx, yy, 4, 2)
        drawing.tv2_array(pad_tx, yy, 1, 1)

    # Port pins: pad at the top bond metal, other rails at the bottom edge.
    for p in ports:
        tx = trunks[p]
        if p == spec["pad"]:
            yy = grid(pad_top - 1200)
        else:
            yy = grid(gy0 + 1200)
        drawing.pin(p, tx, yy, NET_WIDTH.get(p, 700))

    # Guard ring around the 40.4 um core column; seal boundary gives 50.0 um.
    drawing.guard(grid(core_left - 3900), gy0, grid(core_right + 3900), gy1,
                  trunks[spec["ground"]])
    bbox = top.bbox()
    drawing.box(189, bbox.left - 200, bbox.bottom - 200, bbox.right + 200, bbox.top + 200)
    top.flatten(-1, True)
    layout.write(str(out / f"{top_name}.gds"))

    # CDL reference
    cdl = [f"* {top_name} CDL reference generated by ihp130_aux_pad_layout.py",
           f".SUBCKT {top_name} {' '.join(ports)}"]
    for name, model, key, nets in records:
        _, w, l, ng = key
        if model.endswith("mos"):
            cdl.append(f"M{name} {' '.join(nets)} {model} W={w:g}u L={l:g}u")
        elif model.startswith("diode"):
            cdl.append(f"D{name} {' '.join(nets)} {model} m=1")
        else:
            cdl.append(f"R{name} {' '.join(nets)} {model} w={w:g}u l={l:g}u")
    cdl.append(f".ENDS {top_name}")
    (out / f"{top_name}_lvs.spice").write_text("\n".join(cdl) + "\n")

    b = top.bbox()
    meta = {"top": top_name, "ports": ports, "pad": spec["pad"], "ground": spec["ground"],
            "bbox_um": [round(b.width() * layout.dbu, 3), round(b.height() * layout.dbu, 3)],
            "device_boxes_nm": placed,
            "trunks_nm": trunks}
    (out / f"{top_name}_metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
    return meta


def build_corner(out):
    """100 x 100 um corner: four nested M5 L-rails + continuous guard ring."""
    name = "ihp130_pad_corner"
    W, H = 100000, 100000
    layout = pya.Layout(); layout.dbu = 0.001
    top = layout.create_cell(name)
    drawing = Drawing(layout, top)
    # Four nested L rails on M5 (outer -> inner), joined at their corner.
    rails = [("VSSIO", 2800, 6000), ("VDDIO", 2200, 10800),
             ("VSS", 1600, 15000), ("VDD", 1600, 18500)]
    for net, width, off in rails:
        r = width // 2
        # horizontal arm along bottom edge and vertical arm along left edge
        drawing.box(METAL[5], off, H - off - width, W - 4000, H - off)
        drawing.box(METAL[5], off, 4000, off + width, H - off)
        # net labels at both arms (no electrical LVS run required for corner)
        top.shapes(layout.layer(METAL[5], 25)).insert(pya.Text(net, pya.Trans(off + r, H - off - r)))
        top.shapes(layout.layer(METAL[5], 25)).insert(pya.Text(net, pya.Trans(off + r, 6000)))
    # Guard ring rectangle (Activ/well/M1) with M1 contacts, inside the L rails.
    # Keep clear of rails: inner core box.
    drawing.guard(3600, 3600, W - 3000, H - 3000, 5200)
    bbox = top.bbox()
    drawing.box(189, bbox.left - 200, bbox.bottom - 200, bbox.right + 200, bbox.top + 200)
    top.flatten(-1, True)
    layout.write(str(out / f"{name}.gds"))
    b = top.bbox()
    meta = {"top": name, "ports": ["VSSIO", "VDDIO", "VSS", "VDD"],
            "bbox_um": [round(b.width() * layout.dbu, 3), round(b.height() * layout.dbu, 3)]}
    (out / f"{name}_metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
    return meta


def main():
    out = Path(os.environ.get("IHP_LAYOUT_OUT", "/tmp/opencode/auxpad")).resolve()
    out.mkdir(parents=True, exist_ok=True)
    which = sys.argv[1:] or (list(cells()) + ["ihp130_pad_corner"])
    result = {}
    for name in which:
        if name == "ihp130_pad_corner":
            result[name] = build_corner(out)
        else:
            result[name] = build_cell(name, cells()[name], out)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
