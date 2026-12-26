#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Build the IHP130 DDR1 chip-assembly GDS in a single coordinate frame.

Merge strategy (chosen after root-cause analysis of the 14k pad-overlap DRC):

  * The authoritative pad-ring GDS (`ihp130_padring.gds`, top cell
    `ihp130_padring`, centred at 0,0) is the ring source.  It already has
    every pad cell, guard ring, the four TM2 power rails, pad power
    branches, TM2 pins and top-level labels at ring-native coordinates.
    Its top cell is shifted by +840 um so the die becomes 0..1680 um.
  * The hardened core GDS (`ddr1_top.gds`, v2 647.055 x 665.775 um) and the
    DQS line macro GDS are overlaid as full cell trees at their final DEF
    placements.
  * The detailed-route DEF is streamed to a route-only GDS (macro cells
    left empty) and that cell is overlaid at the die origin; this adds the
    top-level wires, vias and boundaries, without re-instantiating any pad
    GDS.
  * The `sg13g2_antennanp` antenna diodes placed by `repair_antennas` are
    taken from the core GDS cell library and placed at the DEF coordinates.

The old LibreLane `stream_out.py` flow replayed raw pad GDS cell shapes at
DEF placements.  Pad LEF coordinates are rebased by `bbox_min` relative to
the raw pad GDS, so every pad was shifted by its own `bbox_min` and
adjacent pads overlapped by ~9.9 um, producing ~14.5k false DRC hits.
This script never replays the raw pad GDS at DEF placements.
"""
import argparse
import json
import re
from pathlib import Path

import pya

ROOT = Path(__file__).resolve().parents[2]

DEFAULT_RING = ROOT / 'results/ihp130/padring-gds-20261225/ihp130_padring.gds'
DEFAULT_CORE = ROOT / 'flow/runs/ihp130-ddr1_top-v2/final/gds/ddr1_top.gds'
DEFAULT_DQS = ROOT / 'results/ihp130/dqs-line-macro-20261224/final/gds/dqs_line_macro.gds'
DEFAULT_ROUTE = ROOT / 'results/ihp130/chipasm-20261226/chipasm_route_only.klayout.gds'
DEFAULT_DEF = ROOT / 'results/ihp130/chipasm-20261226/chipasm_detailed_route.def'
DEFAULT_PDN = ROOT / 'flow/ihp130_chiptop_build/pdn_geom.json'
DEFAULT_OUT = ROOT / 'results/ihp130/chipasm-20261226/chipasm_detailed_route.merged.gds'

RING_SHIFT_NM = 840000
TOP_NAME = 'ihp130_chiptop_floorplan'

ORIENT = {
    'N': pya.Trans.R0,
    'S': pya.Trans.R180,
    'W': pya.Trans.R90,
    'E': pya.Trans.R270,
    'FS': pya.Trans.M0,   # mirror about X axis (flipped south)
}


def parse_components(def_path):
    """Return {inst_name: (master, x_nm, y_nm, orient)} from the DEF."""
    text = Path(def_path).read_text()
    m = re.search(r'^COMPONENTS\s+\d+\s*;(.*?)^END COMPONENTS', text,
                  re.S | re.M)
    if not m:
        raise RuntimeError(f'no COMPONENTS section in {def_path}')
    out = {}
    for line in m.group(1).splitlines():
        mm = re.match(
            r'\s*-\s+(\S+)\s+(\S+)\s+\+\s+(?:PLACED|FIXED)\s+'
            r'\(\s*(-?\d+)\s+(-?\d+)\s*\)\s+(\S+)\s*;', line)
        if mm:
            name, master, x, y, orient = mm.groups()
            out[name] = (master, int(x), int(y), orient)
    return out


def load_prefixed(path, prefix):
    ly = pya.Layout()
    ly.read(str(path))
    for cell in ly.each_cell():
        cell.name = prefix + cell.name
    return ly


def copy_tree(out, src_ly, dst_name, inst_name, trans):
    src_top = src_ly.top_cell()
    cell = out.create_cell(inst_name)
    cell.copy_tree(src_top)
    return cell, trans


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ring', default=str(DEFAULT_RING))
    ap.add_argument('--core', default=str(DEFAULT_CORE))
    ap.add_argument('--dqs', default=str(DEFAULT_DQS))
    ap.add_argument('--route', default=str(DEFAULT_ROUTE))
    ap.add_argument('--def-file', default=str(DEFAULT_DEF))
    ap.add_argument('--pdn', default=str(DEFAULT_PDN))
    ap.add_argument('--out', default=str(DEFAULT_OUT))
    args = ap.parse_args()

    comps = parse_components(args.def_file)
    core_inst = comps['u_core']
    dqs_inst = comps['u_dqs_delay_macro']
    ant_insts = {k: v for k, v in comps.items() if k.startswith('ANTENNA_')}

    out = pya.Layout()
    out.dbu = 0.001
    top = out.create_cell(TOP_NAME)

    # 1) authoritative pad ring, shifted so the die is 0..1680 um
    ring_ly = load_prefixed(args.ring, 'r_')
    ring_cell = out.create_cell('ring_top')
    ring_cell.copy_tree(ring_ly.top_cell())
    top.insert(pya.CellInstArray(
        ring_cell.cell_index(), pya.Trans(RING_SHIFT_NM, RING_SHIFT_NM)))

    # 2) hardened core macro
    core_ly = load_prefixed(args.core, 'c_')
    core_cell = out.create_cell('core_top')
    core_cell.copy_tree(core_ly.top_cell())
    _, cx, cy, co = core_inst
    assert co == 'N', (core_inst, 'unexpected core orientation')
    top.insert(pya.CellInstArray(
        core_cell.cell_index(), pya.Trans(cx, cy)))

    # 3) DQS delay-line macro
    dqs_ly = load_prefixed(args.dqs, 'd_')
    dqs_cell = out.create_cell('dqs_top')
    dqs_cell.copy_tree(dqs_ly.top_cell())
    _, dx, dy, do = dqs_inst
    assert do == 'N', (dqs_inst, 'unexpected DQS macro orientation')
    top.insert(pya.CellInstArray(
        dqs_cell.cell_index(), pya.Trans(dx, dy)))

    # 4) detailed-route top-level wires/vias (route-only GDS, macros empty)
    route_ly = load_prefixed(args.route, 'rt_')
    route_cell = out.create_cell('route_top')
    route_cell.copy_tree(route_ly.top_cell())
    top.insert(pya.CellInstArray(
        route_cell.cell_index(), pya.Trans(0, 0)))

    # 5) antenna diodes placed by repair_antennas (cell from core tree)
    ant_cell = out.cell('c_sg13g2_antennanp')
    if ant_cell is None:
        raise RuntimeError('sg13g2_antennanp not present in core GDS')
    for name, (master, x, y, orient) in sorted(ant_insts.items()):
        assert master == 'sg13g2_antennanp', (name, master)
        tr = pya.Trans(ORIENT[orient], x, y)
        top.insert(pya.CellInstArray(ant_cell.cell_index(), tr))

    # 6) PDN stitching straps (TopMetal1/Metal5 + TopVia1/TopVia2)
    pdn = json.load(open(args.pdn)) if Path(args.pdn).exists() else None
    if pdn:
        gds_layers = {'Metal5': 67, 'TopMetal1': 126, 'TopMetal2': 134}
        via_layers = {'TopVia1EWNS': (125, 420), 'TopVia2EWNS': (133, 900)}
        n_metal = n_via = 0
        for section in ('straps',):
            for net, v in pdn.get(section, {}).items():
                for layer, x1, y1, x2, y2 in v['metal']:
                    idx = out.find_layer(gds_layers[layer], 0)
                    top.shapes(idx).insert(pya.Box(x1, y1, x2, y2))
                    n_metal += 1
                for vtype, x, y in v['vias']:
                    l, sz = via_layers[vtype]
                    idx = out.find_layer(l, 0)
                    r = sz // 2
                    top.shapes(idx).insert(pya.Box(x - r, y - r, x + r, y + r))
                    n_via += 1
        print(f'PDN straps: {n_metal} metal boxes, {n_via} vias')

    out.write(str(args.out))
    b = top.bbox()
    print(f'wrote {args.out}')
    print(f'top cell {TOP_NAME} bbox um: '
          f'{b.left * out.dbu:.3f} {b.bottom * out.dbu:.3f} '
          f'{b.right * out.dbu:.3f} {b.top * out.dbu:.3f}')
    print(f'antenna diodes: {sorted(ant_insts)}')


if __name__ == '__main__':
    main()
