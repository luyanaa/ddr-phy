#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Generate the IHP130 DDR1 chip-assembly floorplan DEF.

Reads the ring layout metadata (52 cell transforms) and emits a DEF with
all placements snapped to the 5 nm manufacturing grid.  Coordinates are in
LEF/DEF database units (1 um = 1000 DBU).
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
META = ROOT / 'results/ihp130/padring-gds-20261225/ring_layout_meta.json'
OUT = ROOT / 'flow/ihp130_chiptop_build/chiptop_floorplan_draft.def'

CELLS = {
    'dq':     (-16730, -4900, 106150, 204200),
    'tx':     (-16730, -4900, 106150, 159700),
    'vddio':  (-4800,  -5500, 45200,  89140),
    'vssio':  (-4800,  -5500, 45200,  89140),
    'vdd':    (-4800,  -4900, 45200,  62600),
    'vss':    (-4800,  -4900, 45200,  62600),
    'vref':   (-4800,  -5500, 45200,  118280),
    'corner': (2700,   2700,  97900,  97900),
}
MASTER = {
    'dq': 'ihp130_sstl2_dq', 'tx': 'ihp130_sstl2_tx',
    'vddio': 'ihp130_pad_vddio', 'vssio': 'ihp130_pad_vssio',
    'vdd': 'ihp130_pad_vdd', 'vss': 'ihp130_pad_vss',
    'vref': 'ihp130_pad_vref', 'corner': 'ihp130_pad_corner',
}
ORIENT = {'r0': 'N', 'r90': 'W', 'r180': 'S', 'r270': 'E'}

def transform_point(rot, tx, ty, u, v):
    if rot.startswith('r0'):   return (u + tx, v + ty)
    if rot.startswith('r90'):  return (-v + tx, u + ty)
    if rot.startswith('r180'): return (-u + tx, -v + ty)
    if rot.startswith('r270'): return (v + tx, -u + ty)
    raise ValueError(rot)

def bbox_of(inst):
    rot = inst['rot']; tx = inst['tx']; ty = inst['ty']
    b = CELLS[inst['cell']]
    pts = [transform_point(rot, tx, ty, x, y) for x in (b[0], b[2]) for y in (b[1], b[3])]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)

def snap5(nm):
    return int(round(nm / 5.0)) * 5

def main():
    meta = json.loads(META.read_text())
    lines = []
    A = lines.append
    A('VERSION 5.8 ;')
    A('DESIGN ihp130_chiptop_floorplan ;')
    A('UNITS DISTANCE MICRONS 1000 ;')
    A('DIEAREA ( 0 0 ) ( 1680000 1680000 ) ;')
    A(f'COMPONENTS {len(meta["instances"]) + 2} ;')
    for inst in meta['instances']:
        x0, y0, x1, y1 = bbox_of(inst)
        # ring coordinates are centred on the die; shift to die origin.
        x0 += 840000; y0 += 840000; x1 += 840000; y1 += 840000
        sx, sy = snap5(x0), snap5(y0)
        name = (f"u_corner_{inst['side']}" if inst['kind'] == 'corner'
                else f"u_pad_{inst['pin']:02d}")
        master = MASTER[inst['cell']]
        A(f'    - {name} {master} + PLACED ( {sx} {sy} ) {ORIENT[inst["rot"].split()[0]]} ;')
    # hardened core, centred in the guard-ring window.
    core_w, core_h = 647055, 665775
    core_x = snap5((1680000 - core_w) / 2)
    core_y = snap5((1680000 - core_h) / 2)
    A(f'    - u_core ddr1_top + PLACED ( {core_x} {core_y} ) N ;')
    # DQS delay macro sits inside the guard-ring top margin, under the DQS
    # pad.  It cannot sit between the guard ring (y=1380) and the pad inner
    # edge (y~1471): the four TM2 power rails occupy y=1404..1462 and the
    # macro's TM2 VPWR/VGND straps would short to the wrong rails.
    A('    - u_dqs_delay_macro dqs_line_macro + PLACED ( 551365 1285000 ) N ;')
    A('END COMPONENTS')
    A('END DESIGN')
    OUT.write_text('\n'.join(lines) + '\n')
    print(f'wrote {OUT} ({len(lines)} lines)')

if __name__ == '__main__':
    main()
