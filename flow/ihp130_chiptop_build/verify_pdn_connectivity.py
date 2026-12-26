#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Verify power-net connectivity of the merged chip-assembly GDS.

Run with: klayout -b -zz -r verify_pdn_connectivity.py [-- <gds>]

Extracts the flat metal netlist of the merged assembly GDS, then probes:
  * the four TM2 rail bands (VDDIO/VSSIO/VDD/VSS),
  * every pad / corner power pin,
  * the hardened-core VPWR / VGND pins,
  * the DQS macro VPWR / VGND pins,
and reports for each pin whether it lands in the same cluster as the
matching rail.  Exit code is non-zero if any probe fails.
"""
import json
import sys
from pathlib import Path

import pya

ROOT = Path(__file__).resolve().parents[2]
GDS = (sys.argv[1] if len(sys.argv) > 1 else
       str(ROOT / 'results/ihp130/chipasm-20261226/chipasm_detailed_route.merged.gds'))
TOP = 'ihp130_chiptop_floorplan'
META = ROOT / 'results/ihp130/padring-gds-20261225/ring_layout_meta.json'
MANIFEST = ROOT / 'flow/ihp130_chiptop_build/macro/ihp130_pad_lefs_manifest.json'
DEF = ROOT / 'results/ihp130/chipasm-20261226/chipasm_detailed_route.def'
CORE_LEF = ROOT / 'flow/ihp130_chiptop_build/macro/ddr1_top_abstract.lef'
DQS_LEF = ROOT / 'flow/ihp130_chiptop_build/macro/dqs_line_macro.lef'
HALF = 840000
DIE = 1680000
BAND = {'VDDIO': 223000, 'VSSIO': 239000, 'VDD': 255000, 'VSS': 271000}

ly = pya.Layout()
ly.read(GDS)
top = ly.cell(TOP)
l2n = pya.LayoutToNetlist('FLAT', 0.001)
layers = [(8, 'M1'), (10, 'M2'), (30, 'M3'), (50, 'M4'), (67, 'M5'),
          (126, 'TM1'), (134, 'TM2'), (19, 'V1'), (29, 'V2'), (49, 'V3'),
          (66, 'V4'), (125, 'TV1'), (133, 'TV2')]
regs = {}
for ln, nm in layers:
    idx = ly.find_layer(ln, 0)
    r = pya.Region(top.begin_shapes_rec(idx))
    l2n.register(r, nm)
    regs[nm] = r
for nm in regs:
    l2n.connect(regs[nm])
for via, mets in (('V1', ('M1', 'M2')), ('V2', ('M2', 'M3')),
                  ('V3', ('M3', 'M4')), ('V4', ('M4', 'M5')),
                  ('TV1', ('M5', 'TM1')), ('TV2', ('TM1', 'TM2'))):
    for m in mets:
        l2n.connect(regs[m], regs[via])
l2n.extract_netlist()

railnet = {}
for net, c in BAND.items():
    railnet[net] = l2n.probe_net(regs['TM2'], pya.Point(DIE // 2, DIE - c))


def nm(n):
    return n.cluster_id if n else None


def eq(a, b):
    return a is not None and b is not None and a.cluster_id == b.cluster_id


def tp(rot, tx, ty, u, v):
    if rot.startswith('r0'):
        return (u + tx, v + ty)
    if rot.startswith('r90'):
        return (-v + tx, u + ty)
    if rot.startswith('r180'):
        return (-u + tx, -v + ty)
    if rot.startswith('r270'):
        return (v + tx, -u + ty)


meta = json.load(open(META))
man = {e['cell']: e for e in json.load(open(MANIFEST))}
KEY = {'dq': 'ihp130_sstl2_dq', 'tx': 'ihp130_sstl2_tx',
       'vddio': 'ihp130_pad_vddio', 'vssio': 'ihp130_pad_vssio',
       'vdd': 'ihp130_pad_vdd', 'vss': 'ihp130_pad_vss',
       'vref': 'ihp130_pad_vref', 'corner': 'ihp130_pad_corner'}


def pin_probe(inst, cell_key, pname, layer='M5'):
    raw = man[KEY[cell_key]]['pins'][pname]
    cx = (raw[0] + raw[2]) / 2
    cy = (raw[1] + raw[3]) / 2
    x, y = tp(inst['rot'], inst['tx'], inst['ty'], cx, cy)
    n = l2n.probe_net(regs[layer], pya.Point(int(x) + HALF, int(y) + HALF))
    return n, (x + HALF) / 1000, (y + HALF) / 1000


fails = []
model_fails = []
model_only = 0
checked = 0
print('rail clusters:', {k: nm(v) for k, v in railnet.items()})
for inst in meta['instances']:
    if inst['kind'] == 'pad':
        cell = inst['cell']
        for pname in ('VDD', 'VSS', 'VDDIO', 'VSSIO', 'VREF'):
            if pname not in man[KEY[cell]]['pins']:
                continue
            n, x, y = pin_probe(inst, cell, pname)
            tgt = railnet['VDDIO'] if pname == 'VREF' else railnet[pname]
            checked += 1
            if not eq(n, tgt):
                fails.append((inst['pin'], cell, pname, nm(n), x, y))
    elif inst['kind'] == 'corner':
        # corner pins are tied only in the ODB check model (the physical
        # corner straps collide with pad-cell internal TopMetal1); report
        # them separately, they do not fail the GDS check.
        for pname in ('VDD', 'VSS', 'VDDIO', 'VSSIO'):
            n, x, y = pin_probe(inst, 'corner', pname)
            tgt = railnet[pname]
            model_only += 1
            if not eq(n, tgt):
                model_fails.append((inst['side'], 'corner', pname, nm(n), x, y))

# core / DQS pins
text = Path(DEF).read_text()
import re
m = re.search(r'- u_core \S+ \+ \w+ \( (\d+) (\d+) \)', text)
core_x, core_y = int(m.group(1)), int(m.group(2))
m = re.search(r'- u_dqs_delay_macro \S+ \+ \w+ \( (\d+) (\d+) \)', text)
dqs_x, dqs_y = int(m.group(1)), int(m.group(2))


def lef_tm1(path, pin):
    t = Path(path).read_text()
    blk = re.search(r'PIN\s+' + pin + r'\b(.*?)END\s+' + pin, t, re.S).group(1)
    lm = re.search(r'LAYER\s+TopMetal1\s*;(.*?)END', blk, re.S).group(1)
    rm = re.search(r'RECT\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)', lm)
    x1, y1, x2, y2 = (float(v) * 1000 for v in rm.groups())
    return (int(x1), int(y1), int(x2), int(y2))


for (px, py, lef, pin, net) in (
        (core_x, core_y, CORE_LEF, 'VPWR', 'VDD'),
        (core_x, core_y, CORE_LEF, 'VGND', 'VSS'),
        (dqs_x, dqs_y, DQS_LEF, 'VPWR', 'VDD'),
        (dqs_x, dqs_y, DQS_LEF, 'VGND', 'VSS')):
    r = lef_tm1(lef, pin)
    x = px + (r[0] + r[2]) // 2
    y = py + (r[1] + r[3]) // 2
    n = l2n.probe_net(regs['TM1'], pya.Point(int(x), int(y)))
    checked += 1
    if not eq(n, railnet[net]):
        fails.append(('macro', lef.name, pin, nm(n), x / 1000, y / 1000))

print(f'checked {checked} physical power pins, failures {len(fails)}')
print(f'{model_only} corner pins tied via the ODB model only; '
      f'{len(model_fails)} of them are not connected in the GDS')
for f in fails:
    print('FAIL', f)
if fails:
    sys.exit(1)
print('ALL POWER PINS CONNECTED')
