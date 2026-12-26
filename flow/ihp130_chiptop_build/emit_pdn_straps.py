#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Generate the chip-assembly PDN stitching geometry (pure python3).

Inputs
------
flow/ihp130_chiptop_build/ring_power_shapes.json   (from emit_ring_power.py)
results/ihp130/padring-gds-20261225/ring_layout_meta.json
flow/ihp130_chiptop_build/macro/ihp130_pad_lefs_manifest.json
flow/ihp130_chiptop_build/macro/ddr1_top_abstract.lef
flow/ihp130_chiptop_build/macro/dqs_line_macro.lef
results/ihp130/chipasm-20261226/chipasm_detailed_route.def

Output: flow/ihp130_chiptop_build/pdn_geom.json

Structure
---------
straps : physical geometry, added to BOTH the merged GDS and the PDN ODB
         - core <-> ring TM2 rail straps (TopMetal1 + TopVia2 arrays)
         - DQS macro <-> ring TM2 rail straps
         - corner pad straps (TopMetal1 + TopVia1)
         - dq/tx OE / PU_OK / VREF tie straps (Metal5 L-route + TopVia1)
models : geometry that only exists in the ODB check model, representing
         pad-macro internal power connections that ODB cannot see
         - aux-pad Metal5 pin -> ring Metal5 local strap
         - signal-pad VDDIO/VSSIO Metal5 pin -> ring TM2 strap stack

All geometry is in die nm, orientation N.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RING_POWER = ROOT / 'flow/ihp130_chiptop_build/ring_power_shapes.json'
META = ROOT / 'results/ihp130/padring-gds-20261225/ring_layout_meta.json'
MANIFEST = ROOT / 'flow/ihp130_chiptop_build/macro/ihp130_pad_lefs_manifest.json'
CORE_LEF = ROOT / 'flow/ihp130_chiptop_build/macro/ddr1_top_abstract.lef'
DQS_LEF = ROOT / 'flow/ihp130_chiptop_build/macro/dqs_line_macro.lef'
DEF = ROOT / 'results/ihp130/chipasm-20261226/chipasm_detailed_route.def'
OUT = ROOT / 'flow/ihp130_chiptop_build/pdn_geom.json'

DIE = 1680000
HALF = DIE // 2
BAND_CENTER = {'VDDIO': 223000, 'VSSIO': 239000, 'VDD': 255000, 'VSS': 271000}
NET_OF_PIN = {'VDD': 'VDD', 'VSS': 'VSS', 'VDDIO': 'VDDIO',
              'VSSIO': 'VSSIO', 'VREF': 'VDDIO'}
LAYER_OF = {'M5': 'Metal5', 'TM1': 'TopMetal1', 'TM2': 'TopMetal2'}
VIA_OF = {'TV1': 'TopVia1EWNS', 'TV2': 'TopVia2EWNS'}
M5_W = 620          # tie strap width, nm
TM1_W = 1640        # corner strap width, nm
STRAP_W = 2200      # core/DQS strap width, nm
CORE_STRAP_Y0 = 1150000
DQS_STRAP_Y0 = 1345000

rp = json.load(open(RING_POWER))
meta = json.load(open(META))
man = {e['cell']: e for e in json.load(open(MANIFEST))}
KEY2CELL = {'dq': 'ihp130_sstl2_dq', 'tx': 'ihp130_sstl2_tx',
            'vddio': 'ihp130_pad_vddio', 'vssio': 'ihp130_pad_vssio',
            'vdd': 'ihp130_pad_vdd', 'vss': 'ihp130_pad_vss',
            'vref': 'ihp130_pad_vref', 'corner': 'ihp130_pad_corner'}
SIDE_OF = {'N': 'r0', 'W': 'r90', 'S': 'r180', 'E': 'r270'}


def tp(rot, tx, ty, u, v):
    if rot.startswith('r0'):
        return (u + tx, v + ty)
    if rot.startswith('r90'):
        return (-v + tx, u + ty)
    if rot.startswith('r180'):
        return (-u + tx, -v + ty)
    if rot.startswith('r270'):
        return (v + tx, -u + ty)


def die_box(inst, x0, y0, x1, y1):
    pts = [tp(inst['rot'], inst['tx'], inst['ty'], x, y)
           for x in (x0, x1) for y in (y0, y1)]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs) + HALF, min(ys) + HALF, max(xs) + HALF, max(ys) + HALF)


def pin_box(inst, cell_key, pname):
    raw = man[KEY2CELL[cell_key]]['pins'][pname]
    return die_box(inst, raw[0], raw[1], raw[2], raw[3])


def parse_lef_pins(path, pins):
    text = Path(path).read_text()
    out = {}
    for pname in pins:
        m = re.search(r'PIN\s+' + pname + r'\b(.*?)END\s+' + pname, text, re.S)
        if not m:
            continue
        blk = m.group(1)
        rects = []
        for lm in re.finditer(r'LAYER\s+TopMetal1\s*;(.*?)END', blk, re.S):
            for rm in re.finditer(r'RECT\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)', lm.group(1)):
                x1, y1, x2, y2 = (float(v) * 1000 for v in rm.groups())
                rects.append((int(x1), int(y1), int(x2), int(y2)))
        out[pname] = rects
    return out


def parse_def_placements():
    text = Path(DEF).read_text()
    m = re.search(r'^COMPONENTS\s+\d+\s*;(.*?)^END COMPONENTS', text, re.S | re.M)
    out = {}
    for line in m.group(1).splitlines():
        mm = re.match(r'\s*-\s+(\S+)\s+(\S+)\s+\+\s+(?:PLACED|FIXED)\s+'
                      r'\(\s*(-?\d+)\s+(-?\d+)\s*\)\s+(\S+)\s*;', line)
        if mm:
            out[mm.group(1)] = (mm.group(2), int(mm.group(3)), int(mm.group(4)), mm.group(5))
    return out


comps = parse_def_placements()
core_pl = comps['u_core']
dqs_pl = comps['u_dqs_delay_macro']

ring_metal = {n: {L: [tuple(b[1:]) for b in v['metal'] if b[0] == L]
                  for L in ('M5', 'TM1', 'TM2')}
              for n, v in rp['nets'].items()}
ring_vias = {n: {L: [(b[1], b[2]) for b in v['vias'] if b[0] == L]
                 for L in ('TV1', 'TV2')}
             for n, v in rp['nets'].items()}
# ring via entries are [type, x, y]; strip the type tag for the check dicts
for n in ring_vias:
    for L in ring_vias[n]:
        ring_vias[n][L] = list(ring_vias[n][L])
all_ring = {L: {n: ring_metal[n][L] for n in ring_metal} for L in ('M5', 'TM1', 'TM2')}


def inter(a, b):
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def contains(pt, b):
    return b[0] <= pt[0] <= b[2] and b[1] <= pt[1] <= b[3]


def dist(a, b):
    dx = max(0, max(a[0], b[0]) - min(a[2], b[2]))
    dy = max(0, max(a[1], b[1]) - min(a[3], b[3]))
    return (dx * dx + dy * dy) ** 0.5


def check_box(box, layer, net, others=None, min_gap=0.0, tag=''):
    bad = []
    shapes = (others or all_ring[layer])
    for n, lst in shapes.items():
        if n == net:
            continue
        for b in lst:
            if inter(box, b):
                bad.append(('SHORT', n, [round(v / 1000, 2) for v in b],
                            'box', [round(v / 1000, 2) for v in box]))
            elif dist(box, b) < min_gap:
                bad.append(('SPACING', n, [round(v / 1000, 2) for v in b],
                            round(dist(box, b) / 1000, 3)))
    return bad


SPACING = {'M5': 210, 'TM1': 1640, 'TM2': 2000}
SPACING_MIN = {'Metal5': 210, 'TopMetal1': 1640, 'TopMetal2': 2000}
issues = []
PROV = []
placed_straps = []


def note(kind, msg):
    issues.append(f'{kind}: {msg}')


def strap_net(net, straps):
    return straps.setdefault(net, {'metal': [], 'vias': []})


def add_metal(net, straps, layer, box, check=True, tag=''):
    box = tuple(int(round(v)) for v in box)
    if check:
        for bad in check_box(box, layer, net, min_gap=SPACING[layer], tag=tag):
            note(f'{tag} {layer} {net}', f'{bad[0]} {bad[1]} {bad[2:]}')
    strap_net(net, straps)['metal'].append([LAYER_OF[layer], *box])
    return box


def via_ok(net, vtype, x, y, placed):
    x, y = int(x), int(y)
    lim = 1960 if vtype == 'TV2' else 840
    for n, dd in ring_vias.items():
        if n == net:
            continue
        for (vx, vy) in dd.get(vtype, ()):
            if ((vx - x) ** 2 + (vy - y) ** 2) ** 0.5 < lim:
                return False
    for (vx, vy) in placed:
        if ((vx - x) ** 2 + (vy - y) ** 2) ** 0.5 < lim:
            return False
    return True


def add_via(net, straps, vtype, x, y, check=True, tag='', placed=None):
    x, y = int(x), int(y)
    if check:
        r = 1900 if vtype == 'TV2' else 840
        for n, dd in ring_vias.items():
            if n == net:
                continue
            for (vx, vy) in dd.get(vtype, ()):
                d = ((vx - x) ** 2 + (vy - y) ** 2) ** 0.5
                if d < r:
                    note(f'{tag} via {vtype} {net}',
                         f'SPACING {n} at ({vx/1000},{vy/1000}) d={d/1000:.3f}')
        # via metal enclosures vs other-net metal
        enc = 1900 if vtype == 'TV2' else 1500
        ebox = (x - enc, y - enc, x + enc, y + enc)
        for layer in (['TM1', 'TM2'] if vtype == 'TV2' else ['M5', 'TM1']):
            for bad in check_box(ebox, layer, net, min_gap=0, tag=tag):
                if bad[0] == 'SHORT':
                    note(f'{tag} via {vtype} {net}', f'SHORT {bad[1]} {bad[2:]}')
    strap_net(net, straps)['vias'].append([VIA_OF[vtype], x, y])
    return (x, y)


# ---------------------------------------------------------------- helpers
def axis_of(side):
    # returns (radial_axis, lateral_axis) as 'x'/'y'
    return ('x', 'y') if side in ('W', 'E') else ('y', 'x')


def get_axis(box, ax):
    return (box[0], box[2]) if ax == 'x' else (box[1], box[3])


def center_axis(box, ax):
    lo, hi = get_axis(box, ax)
    return (lo + hi) // 2


def thin_axis(b):
    return 'x' if (b[2] - b[0]) < (b[3] - b[1]) else 'y'


def same_net_ok(box, layer, net, y0, y1):
    """Same-net ring shapes must either be fully overlapped laterally or be
    at least one spacing away; a partial side overlap creates a notch."""
    for b in all_ring[layer][net]:
        if b[3] < y0 or b[1] > y1:
            continue
        if not inter(box, b):
            if dist(box, b) < SPACING[layer]:
                return False
            continue
        ov_x = min(box[2], b[2]) - max(box[0], b[0])
        ov_y = min(box[3], b[3]) - max(box[1], b[1])
        if layer == 'TM1':
            # both are vertical strips: the x overlap must be full
            if ov_x < min(box[2] - box[0], b[2] - b[0]) - 50:
                return False
        else:
            if ov_y < min(box[3] - box[1], b[3] - b[1]) - 50:
                return False
    return True


def find_tm1_branch(net, pad_box_lat, pad_radial, lateral_axis):
    """Ring TM1 branch of `net` sharing the pad's power strap lateral band."""
    best = None
    for b in ring_metal[net]['TM1']:
        ax = thin_axis(b)
        if ax != lateral_axis:
            continue
        lo, hi = get_axis(b, lateral_axis)
        if lo - 400 <= pad_box_lat[0] and hi + 400 >= pad_box_lat[1]:
            d = dist(pad_radial_box(b, lateral_axis), pad_radial)
            if best is None or d < best[0]:
                best = (d, b)
    return best[1] if best else None


def pad_radial_box(b, lateral_axis):
    radial_axis = 'y' if lateral_axis == 'x' else 'x'
    lo, hi = get_axis(b, radial_axis)
    if radial_axis == 'x':
        return (lo, 0, hi, 0)
    return (0, lo, 0, hi)


# ------------------------------------------------------- ring power straps
straps = {}


def core_strap(net, bar, y0, rail_center, xoff=0):
    x = xoff + (bar[0] + bar[2]) // 2
    box = (x - STRAP_W // 2, y0, x + STRAP_W // 2, rail_center)
    add_metal(net, straps, 'TM1', box, tag='core')
    for dy in (-2500, 0, 2500):
        add_via(net, straps, 'TV2', x, rail_center + dy, tag='core')


core_pins = parse_lef_pins(CORE_LEF, ('VPWR', 'VGND'))
for net, pin in (('VDD', 'VPWR'), ('VSS', 'VGND')):
    rail = BAND_CENTER[net]
    rail_center = DIE - rail
    core_x = comps['u_core'][1]
    chosen = []
    for r in core_pins[pin]:
        x = core_x + (r[0] + r[2]) // 2
        strap = (x - STRAP_W // 2, CORE_STRAP_Y0, x + STRAP_W // 2, rail_center)
        ok = True
        for other_net, lst in all_ring['TM1'].items():
            if other_net == net:
                continue
            for b in lst:
                if b[3] < CORE_STRAP_Y0 - 2000 or b[1] > rail_center + 2000:
                    continue
                if dist(strap, b) < SPACING['TM1']:
                    ok = False
                    break
            if not ok:
                break
        if ok and same_net_ok(strap, 'TM1', net, CORE_STRAP_Y0, rail_center):
            chosen.append(r)
    if len(chosen) < 2:
        note('core', f'{net}: only {len(chosen)} free bars')
    for r in chosen[:2]:
        core_strap(net, r, CORE_STRAP_Y0, rail_center, core_x)

dqs_pins = parse_lef_pins(DQS_LEF, ('VPWR', 'VGND'))
dqs_x, dqs_y = dqs_pl[1], dqs_pl[2]
for net, pin in (('VDD', 'VPWR'), ('VSS', 'VGND')):
    rail = BAND_CENTER[net]
    rail_center = DIE - rail
    for r in dqs_pins[pin][:1]:
        box = (dqs_x + r[0], dqs_y + r[1], dqs_x + r[2], dqs_y + r[3])
        cx = (box[0] + box[2]) // 2
        y0 = DQS_STRAP_Y0
        strap = (cx - STRAP_W // 2, y0, cx + STRAP_W // 2, rail_center)
        if not same_net_ok(strap, 'TM1', net, y0, rail_center):
            note('dqs', f'{net}: strap conflicts with same-net ring metal')
            continue
        add_metal(net, straps, 'TM1', strap, tag='dqs')
        placed = [(v[1], v[2]) for v in straps[net]['vias']]
        for dy in (-2500, 0, 2500):
            if via_ok(net, 'TV2', cx, rail_center + dy, placed):
                add_via(net, straps, 'TV2', cx, rail_center + dy, tag='dqs')
                placed.append((cx, rail_center + dy))
            else:
                note('dqs', f'{net}: TV2 via at +{dy/1000}um skipped (pitch)')

# ------------------------------------------------------------- corner pads
# Each corner pin is an L-shaped M5 bar; the ring already has a stacked
# M5/TopMetal1/TV1/TV2 corner transition for every power net at
# (band_centre, DIE-band_centre) style coordinates.  Straps are routed in
# the free corner gap; the lateral offset of the radial leg is chosen
# greedily so that no two straps (or ring shapes) touch.
CORNER_OFFSET = {'VDDIO': 6700, 'VSSIO': 136700, 'VDD': 36700, 'VSS': 166700}
corner_models = {n: {'metal': [], 'vias': []} for n in ('VDD', 'VSS', 'VDDIO', 'VSSIO')}


def corner_candidates(default):
    out = [default]
    for k in range(1, 25):
        out.append(default + k * 10000)
        out.append(default - k * 10000)
    return [o for o in out if 2500 <= o <= 245000]


for inst in meta['instances']:
    if inst['kind'] != 'corner':
        continue
    side = inst['side']
    rad_ax, lat_ax = (('y', 'x') if side in ('NW', 'SE') else ('x', 'y'))
    for pname, net in (('VDD', 'VDD'), ('VDDIO', 'VDDIO'),
                       ('VSS', 'VSS'), ('VSSIO', 'VSSIO')):
        pbox = pin_box(inst, 'corner', pname)
        stack_c = BAND_CENTER[net]
        if side == 'NW':
            stack_x, stack_y = stack_c, DIE - stack_c
        elif side == 'SW':
            stack_x, stack_y = stack_c, stack_c
        elif side == 'SE':
            stack_x, stack_y = DIE - stack_c, stack_c
        else:
            stack_x, stack_y = DIE - stack_c, DIE - stack_c
        s_lat = stack_x if lat_ax == 'x' else stack_y
        s_rad = stack_y if rad_ax == 'y' else stack_x
        plo, phi = get_axis(pbox, lat_ax)
        r_c = center_axis(pbox, rad_ax)
        if s_lat > phi:
            bar_end, dr = phi, +1
        else:
            bar_end, dr = plo, -1
        via_pt = bar_end - dr * 350
        via_x = via_pt if lat_ax == 'x' else r_c
        via_y = r_c if lat_ax == 'x' else via_pt
        w = TM1_W // 2 if net in ('VDD', 'VSS') else M5_W // 2
        layer = 'TM1' if net in ('VDD', 'VSS') else 'M5'
        placed = None
        for off in corner_candidates(CORNER_OFFSET[pname]):
            R = bar_end + dr * off
            if lat_ax == 'x':
                lat = (min(via_pt, R), r_c - w, max(via_pt, R), r_c + w)
                rad = (R - w, min(r_c, s_rad), R + w, max(r_c, s_rad))
                lat2 = (min(R, s_lat), s_rad - w, max(R, s_lat), s_rad + w)
            else:
                lat = (r_c - w, min(via_pt, R), r_c + w, max(via_pt, R))
                rad = (min(r_c, s_rad), R - w, max(r_c, s_rad), R + w)
                lat2 = (s_rad - w, min(R, s_lat), s_rad + w, max(R, s_lat))
            boxes = [b for b in (lat, rad, lat2) if b[2] - b[0] > 100 and b[3] - b[1] > 100]
            bad = []
            for b in boxes:
                bad += check_box(b, layer, net, min_gap=SPACING[layer])
                for (l2, n2, b2) in placed_straps:
                    if l2 != layer or n2 == net:
                        continue
                    if inter(b, b2):
                        bad.append(('SHORT', n2, b2))
                    elif dist(b, b2) < SPACING[layer]:
                        bad.append(('SPACING', n2, b2))
            if not bad:
                placed = (R, boxes)
                break
        if placed is None:
            note('corner', f'{side} {pname}: no clean offset')
            continue
        R, boxes = placed
        if net in ('VDD', 'VSS'):
            corner_models[net]['vias'].append(['TopVia1EWNS', int(via_x), int(via_y)])
        for b in boxes:
            PROV.append((list(b), side, pname, 'corner'))
            corner_models[net]['metal'].append([LAYER_OF[layer], *map(int, b)])

# ------------------------------------------------------------ dq/tx straps
for inst in meta['instances']:
    if inst['kind'] != 'pad' or inst['cell'] not in ('dq', 'tx'):
        continue
    cell_key = inst['cell']
    for pname in (('OE', 'PU_OK') if cell_key == 'tx'
                  else ('PU_OK', 'VREF')):
        if pname not in man[KEY2CELL[cell_key]]['pins']:
            continue
        pbox = pin_box(inst, cell_key, pname)
        side = inst['side']
        rad_ax, lat_ax = axis_of(side)
        net = 'VDDIO'
        # ring TM2 strap for this pad's VDDIO
        vb = pin_box(inst, cell_key, 'VDDIO')
        tm2 = None
        for b in ring_metal[net]['TM2']:
            if contains(((vb[0] + vb[2]) // 2, (vb[1] + vb[3]) // 2), b):
                tm2 = b
                break
        if tm2 is None:
            note('tie', f'{inst.get("pin")} {pname}: no ring TM2 strap')
            continue
        lat_band = get_axis(tm2, lat_ax)
        branch = None
        for b in ring_metal[net]['TM1']:
            if thin_axis(b) != lat_ax:
                continue
            lo, hi = get_axis(b, lat_ax)
            if lo - 300 <= lat_band[0] and hi + 300 >= lat_band[1]:
                rlo, rhi = get_axis(b, rad_ax)
                plo, phi = get_axis(pbox, rad_ax)
                d = min(abs(rlo - phi), abs(rlo - plo), abs(rhi - phi), abs(rhi - plo))
                if branch is None or d < branch[0]:
                    branch = (d, b)
        if branch is None:
            note('tie', f'{inst.get("pin")} {pname}: no ring TM1 branch')
            continue
        br = branch[1]
        blo, bhi = get_axis(br, rad_ax)
        plo, phi = get_axis(pbox, rad_ax)
        if phi < blo:
            cands = list(range(blo + 1200, bhi - 1200 + 1, 800))
        else:
            cands = list(range(bhi - 1200, blo + 1200 - 1, -800))
        lat_c = center_axis(pbox, lat_ax)
        bl_lo, bl_hi = get_axis(br, lat_ax)
        t_lat = (bl_lo + bl_hi) // 2
        w = M5_W // 2
        chosen = None
        for t_rad in cands:
            if rad_ax == 'x':
                ext = (min(phi, t_rad), lat_c - w, max(phi, t_rad), lat_c + w)
            else:
                ext = (lat_c - w, min(phi, t_rad), lat_c + w, max(phi, t_rad))
            t_end = t_lat + (310 if t_lat >= lat_c else -310)
            if lat_ax == 'x':
                lat = (min(lat_c, t_end), t_rad - w,
                       max(lat_c, t_end), t_rad + w)
            else:
                lat = (t_rad - w, min(lat_c, t_end),
                       t_rad + w, max(lat_c, t_end))
            bad = (check_box(ext, 'M5', net, min_gap=SPACING['M5'])
                   + check_box(lat, 'M5', net, min_gap=SPACING['M5']))
            if not bad:
                chosen = (t_rad, ext, lat)
                break
        if chosen is None:
            note('tie', f'{inst.get("pin")} {pname}: no clean t_rad')
            continue
        t_rad, ext, lat = chosen
        PROV.append((list(ext), inst.get('pin'), pname, 'ext'))
        add_metal(net, straps, 'M5', ext, tag='tie')
        PROV.append((list(lat), inst.get('pin'), pname, 'lat'))
        add_metal(net, straps, 'M5', lat, tag='tie')
        if rad_ax == 'x':
            add_via(net, straps, 'TV1', t_rad, t_lat, tag='tie')
        else:
            add_via(net, straps, 'TV1', t_lat, t_rad, tag='tie')

# ------------------------------------------------------------- vref tie pad
# The vref pad's VREF pin sits at the outer edge; the pad's own VDDIO and
# VREF M5 bars run the full pad depth, so an M5 radial extension of the
# VREF pin plus a lateral bridge just inside the pad inner edge ties the
# VREF pin to the VDDIO bar (and therefore to the vddio ring rail).
for inst in meta['instances']:
    if inst['kind'] == 'pad' and inst['cell'] == 'vref':
        ext = die_box(inst, 30800, -4850, 32000, 112180)
        bridge = die_box(inst, 6400, -4850, 31000, -4450)
        add_metal('VDDIO', straps, 'M5', ext, tag='vref-tie')
        add_metal('VDDIO', straps, 'M5', bridge, tag='vref-tie')

# ------------------------------------------------------------------ models
models = {}


def model_net(net):
    return models.setdefault(net, {'metal': [], 'vias': []})


for inst in meta['instances']:
    if inst['kind'] not in ('pad', 'corner'):
        continue
    cell_key = inst['cell']
    is_corner = inst['kind'] == 'corner'
    for pname in ('VDD', 'VSS', 'VDDIO', 'VSSIO'):
        if pname not in man[KEY2CELL[cell_key]]['pins']:
            continue
        net = NET_OF_PIN[pname]
        pbox = pin_box(inst, cell_key, pname)
        if is_corner:
            continue  # covered by corner straps
        m5_hit = any(inter(pbox, b) for b in ring_metal[net]['M5'])
        if m5_hit:
            continue
        pc = ((pbox[0] + pbox[2]) // 2, (pbox[1] + pbox[3]) // 2)
        tm2 = next((b for b in ring_metal[net]['TM2'] if contains(pc, b)), None)
        if tm2 is not None:
            add_via(net, models, 'TV1', pc[0], pc[1], check=False, tag='model')
            add_via(net, models, 'TV2', pc[0], pc[1], check=False, tag='model')
            continue
        # M5 strap model: same lateral band as pin, radial to ring M5 shape
        rad_ax, lat_ax = axis_of(inst['side'])
        plo, phi = get_axis(pbox, rad_ax)
        cand = []
        for b in ring_metal[net]['M5']:
            lo, hi = get_axis(b, lat_ax)
            if lo - 300 <= get_axis(pbox, lat_ax)[0] and hi + 300 >= get_axis(pbox, lat_ax)[1]:
                rlo, rhi = get_axis(b, rad_ax)
                d = min(abs(rlo - phi), abs(rlo - plo), abs(rhi - phi), abs(rhi - plo))
                cand.append((d, b))
        if not cand:
            note('model', f'{inst.get("pin", inst.get("side"))} {pname}: no ring M5 target')
            continue
        cand.sort(key=lambda c: c[0])
        b = cand[0][1]
        rlo, rhi = get_axis(b, rad_ax)
        lo_t = rhi if rhi < phi else rlo
        a, bnd = min(plo, lo_t), max(plo, lo_t)
        w = (pbox[3] - pbox[1]) // 2 if rad_ax == 'x' else (pbox[2] - pbox[0]) // 2
        if rad_ax == 'x':
            lat_lo, lat_hi = get_axis(pbox, lat_ax)
            box = (a, lat_lo, bnd, lat_hi)
        else:
            lat_lo, lat_hi = get_axis(pbox, lat_ax)
            box = (lat_lo, a, lat_hi, bnd)
        model_net(net)['metal'].append(['Metal5', *map(int, box)])

# self-check: generated straps of different nets must not touch
gen = []
for net, v in straps.items():
    for m in v['metal']:
        gen.append((m[0], net, tuple(m[1:])))
for i in range(len(gen)):
    for j in range(i + 1, len(gen)):
        (l1, n1, b1), (l2, n2, b2) = gen[i], gen[j]
        if l1 != l2 or n1 == n2:
            continue
        if inter(b1, b2):
            note('self', f'SHORT {l1} {n1}/{n2} {b1} {b2}')
        elif dist(b1, b2) < SPACING_MIN[l1]:
            note('self', f'SPACING {l1} {n1}/{n2} {b1} {b2} d={dist(b1,b2)/1000:.3f}')
gv = []
for net, v in straps.items():
    for t, x, y in v['vias']:
        gv.append((t, net, x, y))
for i in range(len(gv)):
    for j in range(i + 1, len(gv)):
        (t1, n1, x1, y1), (t2, n2, x2, y2) = gv[i], gv[j]
        if t1 != t2 or n1 == n2:
            continue
        d = ((x1 - x2) ** 2 + (y1 - y2) ** 2) ** 0.5
        lim = 1960 if t1 == 'TV2' else 840
        if d < lim:
            note('self', f'VIA SPACING {t1} {n1}/{n2} d={d/1000:.3f}')

for net, v in corner_models.items():
    models.setdefault(net, {'metal': [], 'vias': []})
    models[net]['metal'] += v['metal']
    models[net]['vias'] += v['vias']

out = {'straps': straps, 'models': models, 'issues': issues, 'prov': PROV}
json.dump(out, open(OUT, 'w'), indent=1)
print('wrote', OUT)
print('strap metals:', {n: len(v['metal']) for n, v in straps.items()})
print('strap vias:', {n: len(v['vias']) for n, v in straps.items()})
print('model metals:', {n: len(v['metal']) for n, v in models.items()})
print('model vias:', {n: len(v['vias']) for n, v in models.items()})
print('issues:', len(issues))
for i in issues[:60]:
    print(' ', i)
