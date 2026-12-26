#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Extract the authoritative pad-ring top-level power metal + via geometry.

Reads `ihp130_padring.gds` (top cell `ihp130_padring`, ring centred on 0,0),
takes the top-level Metal5 / TopMetal1 / TopMetal2 shapes and the TopVia1 /
TopVia2 via squares, builds a connectivity graph over them and labels every
shape with the power net of the TM2 rail band it is connected to.  The
result is `ring_power_shapes.json`, consumed by the chip-assembly PDN
stitching flow.

Run with: klayout -b -zz -r emit_ring_power.py
"""
import json
from collections import defaultdict
from pathlib import Path

import pya

ROOT = Path(__file__).resolve().parents[2]
RING = ROOT / 'results/ihp130/padring-gds-20261225/ihp130_padring.gds'
OUT = ROOT / 'flow/ihp130_chiptop_build/ring_power_shapes.json'
S = 840000
DIE = 1680000

ly = pya.Layout()
ly.read(str(RING))
top = ly.top_cell()


def get_boxes(layer):
    idx = ly.find_layer(*layer)
    if idx is None:
        return []
    return [(b.left + S, b.bottom + S, b.right + S, b.top + S)
            for s in top.shapes(idx).each()
            for b in (s.bbox(),)]


metal_layers = {'M5': (67, 0), 'TM1': (126, 0), 'TM2': (134, 0)}
via_layers = {'TV1': (125, 0), 'TV2': (133, 0)}
metal = {k: get_boxes(v) for k, v in metal_layers.items()}
vias = {k: get_boxes(v) for k, v in via_layers.items()}

node_info = []
by_layer = defaultdict(list)
for ml in ('M5', 'TM1', 'TM2'):
    for b in metal[ml]:
        by_layer[ml].append(len(node_info))
        node_info.append((ml, b))
for vl in ('TV1', 'TV2'):
    for b in vias[vl]:
        by_layer[vl].append(len(node_info))
        node_info.append((vl, b))

parent = list(range(len(node_info)))


def find(x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


def union(a, b):
    ra, rb = find(a), find(b)
    if ra != rb:
        parent[rb] = ra


def inter(a, b):
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


for ml in ('M5', 'TM1', 'TM2'):
    ids = by_layer[ml]
    for i in range(len(ids)):
        bi = node_info[ids[i]][1]
        for j in range(i + 1, len(ids)):
            if inter(bi, node_info[ids[j]][1]):
                union(ids[i], ids[j])
for vl, mls in (('TV1', ('M5', 'TM1')), ('TV2', ('TM1', 'TM2'))):
    for vid in by_layer[vl]:
        vb = node_info[vid][1]
        for ml in mls:
            for mid in by_layer[ml]:
                if inter(vb, node_info[mid][1]):
                    union(vid, mid)

BANDS = {'VDDIO': (218000, 228000), 'VSSIO': (234000, 244000),
         'VDD': (250000, 260000), 'VSS': (266000, 276000)}
rail_label = {}
for net, (r0, r1) in BANDS.items():
    rects = [(r0, r0, DIE - r0, r1), (r0, DIE - r1, DIE - r0, DIE - r0),
             (r0, r0, r1, DIE - r0), (DIE - r1, r0, DIE - r0, DIE - r0)]
    for mid in by_layer['TM2']:
        b = node_info[mid][1]
        for r in rects:
            if all(abs(b[i] - r[i]) <= 2 for i in range(4)):
                rail_label[mid] = net
root_label = {}
for nid, net in rail_label.items():
    r = find(nid)
    if r in root_label and root_label[r] != net:
        raise SystemExit(f'rail label conflict {root_label[r]} {net}')
    root_label[r] = net

nets = {n: {'metal': [], 'vias': []} for n in BANDS}
unlabeled = []
via_seen = set()
for nid, (layer, b) in enumerate(node_info):
    lab = root_label.get(find(nid))
    if lab is None:
        if layer in ('M5', 'TM1', 'TM2'):
            unlabeled.append((layer, int(b[0]), int(b[1]), int(b[2]), int(b[3])))
        continue
    if layer in ('M5', 'TM1', 'TM2'):
        nets[lab]['metal'].append([layer, int(b[0]), int(b[1]), int(b[2]), int(b[3])])
    else:
        cx = (b[0] + b[2]) // 2
        cy = (b[1] + b[3]) // 2
        key = (lab, layer, cx, cy)
        if key not in via_seen:
            via_seen.add(key)
            nets[lab]['vias'].append([layer, int(cx), int(cy)])

print('unlabeled metals:', len(unlabeled))
for u in unlabeled:
    print(' ', u)
for n in BANDS:
    m = nets[n]['metal']
    v = nets[n]['vias']
    print(n, 'metal', len(m), 'vias', len(v))
json.dump({'nets': nets, 'unlabeled_metal': unlabeled}, open(OUT, 'w'), indent=1)
print('wrote', OUT)
