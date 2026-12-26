#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Generate abstract LEF views for the IHP130 DDR1 pad-ring leaf cells.

Reads the measured DQ/TX/aux/corner cell GDS used by
generator/ihp130_padring_gds.py and emits one BLOCK LEF per cell:

- SIZE is the measured cell bounding box.
- PIN geometry uses the M5 (layer 67) shapes that carry the same-name
  pin text (datatype 25).  Coordinates are normalized to the cell bbox
  lower-left so LEF origin is 0 0.
- OBS blocks Metal1..Metal4 over the cell; Metal5 is left routable so the
  abstract keeps the existing M5 pin escapes visible.  This is a structural
  integration abstract, not a signoff LEF.

Usage:
  klayout -b -zz -r generator/emit_ihp130_pad_lefs.py \
      -rd out=/tmp/lefs
"""
import json
from pathlib import Path
import pya

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'flow/ihp130_chiptop_build/macro'
if 'out' in globals():
    OUT = Path(globals()['out'])

CELLS = {
    'dq':     (ROOT/'results/ihp130/padring-restructure-20261224/dq/pipe/sstl2_dq.gds', 'ihp130_sstl2_dq'),
    'tx':     (ROOT/'results/ihp130/padring-restructure-20261224/tx/pipe/sstl2_tx.gds', 'ihp130_sstl2_tx'),
    'vddio':  (ROOT/'results/ihp130/padring-assembly-20261224/cells/ihp130_pad_vddio.gds', 'ihp130_pad_vddio'),
    'vssio':  (ROOT/'results/ihp130/padring-assembly-20261224/cells/ihp130_pad_vssio.gds', 'ihp130_pad_vssio'),
    'vdd':    (ROOT/'results/ihp130/padring-assembly-20261224/cells/ihp130_pad_vdd.gds', 'ihp130_pad_vdd'),
    'vss':    (ROOT/'results/ihp130/padring-assembly-20261224/cells/ihp130_pad_vss.gds', 'ihp130_pad_vss'),
    'vref':   (ROOT/'results/ihp130/padring-assembly-20261224/cells/ihp130_pad_vref.gds', 'ihp130_pad_vref'),
    'corner': (ROOT/'results/ihp130/padring-assembly-20261224/cells/ihp130_pad_corner.gds', 'ihp130_pad_corner'),
}
DIRECTION = {
    'PAD':    ('INOUT', 'SIGNAL'),
    'IN':     ('OUTPUT', 'SIGNAL'),
    'OUT':    ('INPUT', 'SIGNAL'),
    'OE':     ('INPUT', 'SIGNAL'),
    'PU_OK':  ('INPUT', 'SIGNAL'),
    'VREF':   ('INPUT', 'SIGNAL'),
    'VDD':    ('INOUT', 'POWER'),
    'VSS':    ('INOUT', 'GROUND'),
    'VDDIO':  ('INOUT', 'POWER'),
    'VSSIO':  ('INOUT', 'GROUND'),
}

def normalize(rect, bbox):
    x0, y0, x1, y1 = rect
    ox, oy = bbox[0], bbox[1]
    return (x0-ox, y0-oy, x1-ox, y1-oy)

def pin_rects(cell, layout):
    pin_idx = layout.find_layer(67, 25)
    sh_idx = layout.find_layer(67, 0)
    pins = {}
    for s in cell.shapes(pin_idx).each():
        if not s.is_text(): continue
        net = s.text_string
        tx, ty = s.text_pos.x, s.text_pos.y
        cand = []
        for sh in cell.shapes(sh_idx).each():
            bb = sh.box if sh.is_box() else sh.polygon.bbox()
            if bb.left-300 <= tx <= bb.right+300 and bb.bottom-300 <= ty <= bb.top+300:
                cand.append((bb.left, bb.bottom, bb.right, bb.top))
        if not cand: continue
        # Prefer the smallest shape that still contains the text: this is the
        # local pad/port landing, not the long rail trunk.
        rect = min(cand, key=lambda r: (r[2]-r[0])*(r[3]-r[1]))
        if net not in pins or (rect[2]-rect[0])*(rect[3]-rect[1]) < \
                (pins[net][2]-pins[net][0])*(pins[net][3]-pins[net][1]):
            pins[net] = rect
    return pins

def fmt(x):
    return f"{x:.3f}"

def lef_for(cell_name, bbox, pins):
    w = (bbox[2]-bbox[0]) / 1000.0
    h = (bbox[3]-bbox[1]) / 1000.0
    lines = [
        "VERSION 5.8 ;",
        "BUSBITCHARS \"[]\" ;",
        "DIVIDERCHAR \"/\" ;",
        f"MACRO {cell_name}",
        "  CLASS BLOCK ;",
        f"  FOREIGN {cell_name} ;",
        "  ORIGIN 0.000 0.000 ;",
        f"  SIZE {fmt(w)} BY {fmt(h)} ;",
    ]
    for net in sorted(pins):
        direction, use = DIRECTION.get(net, ('INOUT', 'SIGNAL'))
        r = normalize(pins[net], bbox)
        x0, y0, x1, y1 = [v / 1000.0 for v in r]
        lines.extend([
            f"  PIN {net}",
            f"    DIRECTION {direction} ;",
            f"    USE {use} ;",
            "    PORT",
            "      LAYER Metal5 ;",
            f"        RECT {fmt(x0)} {fmt(y0)} {fmt(x1)} {fmt(y1)} ;",
            "    END",
            f"  END {net}",
        ])
    lines.extend([
        "  OBS",
        f"    LAYER Metal1 ; RECT 0.000 0.000 {fmt(w)} {fmt(h)} ;",
        f"    LAYER Metal2 ; RECT 0.000 0.000 {fmt(w)} {fmt(h)} ;",
        f"    LAYER Metal3 ; RECT 0.000 0.000 {fmt(w)} {fmt(h)} ;",
        f"    LAYER Metal4 ; RECT 0.000 0.000 {fmt(w)} {fmt(h)} ;",
        "  END",
        f"END {cell_name}",
        "END LIBRARY",
    ])
    return "\n".join(lines) + "\n"

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = []
    for key, (path, name) in CELLS.items():
        layout = pya.Layout(); layout.dbu = 0.001
        layout.read(str(path))
        cell = layout.cell(name)
        if cell is None:
            raise RuntimeError(f"{path}: missing top cell {name}")
        bb = cell.bbox()
        pins = pin_rects(cell, layout)
        text = lef_for(name, (bb.left, bb.bottom, bb.right, bb.top), pins)
        target = OUT / f"{name}.lef"
        target.write_text(text, encoding='utf8')
        manifest.append({'cell': name, 'source': str(path), 'lef': str(target),
                         'bbox_nm': [bb.left, bb.bottom, bb.right, bb.top],
                         'size_um': [bb.width()*layout.dbu, bb.height()*layout.dbu],
                         'pins': {net: list(rect) for net, rect in sorted(pins.items())}})
        print(f"wrote {target}", flush=True)
    (OUT / 'ihp130_pad_lefs_manifest.json').write_text(
        json.dumps(manifest, indent=2) + "\n", encoding='utf8')

main()
