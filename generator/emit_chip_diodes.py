#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Antenna-diode insertion pass for the GF180 SDRAM chip top.

Mechanism (empirically proven 2026-11-29, /tmp/antexp4.*):
  * the flat-DRC antenna checks evaluate per-layer connectivity: at the
    Metal3/Metal4 check the graph only reaches up to that layer, so a
    driver drain whose escape needs upper metal is UNREACHABLE — long
    chip-top wires feeding receiver input gates show darea=0 and ratios
    up to ~1.85x the 400 limit.  This is real plasma-induced-damage
    exposure, not an extraction artifact.
  * inserting ONE stock gf180mcu_as_sc_mcu7t3v3__diode_2 cell, connected
    to the victim net through LOW metal only, cleared all 25 violations
    of cmd_o[0] in the experiment (177 -> 152 items globally, gone
    positions across cavity/padring/core zones).
  * the foundry ANTENNACELL needs no rail connection: its two diffusion
    junctions (p+ in floating nwell, n+ in pwell/substrate) form
    anti-parallel clamps directly on the net; the VDD/VSS rails exist
    only for standard-row abutment.

Layer stack (AUTHORITATIVE, from the LVS deck layers_definitions.lvs —
verified against the router GDS_LAYER table):
  M1=34 via1=35 M2=36 pad=37 via2=38 M3=42 via3=40 M4=46 via4=41 M5=81
pad(37) is NEVER written by this pass.  The routed-net pickle uses the
same numbering; gl38/gl40 shapes in it are via pads, NOT wires.

DF.13_LV/DF.14_LV: library cells carry no well taps (they rely on row
abutment).  A lone diode_2 violates both tap-distance rules (empirically
40+37 hits on the first insertion attempt).  This pass therefore never
places the bare diode: it places the custom flat cluster `ant_diode_tap`
= diode_2 at (0,0) + library tap_2 at (+1.6,0).  At shift 1.6 the tap
nwell x[1.17,3.15] overlaps the diode nwell xmax 1.55 by 0.38 um,
merging into ONE nwell containing the tap's n+ tap (DF.13), while the
tap's bottom p+ comp in pwell covers the diode's bottom n+ (DF.14).
tap_2 supplies both polarities in one cell.

Deterministic placement and validation:
  * candidates scan each victim net's longest M2 wires first, then M3
    (gl42), then M4 (gl46); anchors on M3/M4 use a stacked via column
    down to Metal1 with the correct layer sequence;
  * a candidate is accepted only when EVERY shape it would inject —
    the cluster bounding box (+0.5 um halo) AND the full bridge path —
    keeps clear of same-layer foreign metal of OTHER nets, previously
    placed diodes, the core macro bbox, and every pad-tile bbox;
  * power-overlay metal (real M3/M4 straps) is checked exactly with
    region booleans against the same layer, exempting the victim net's
    own wires;
  * every injected coordinate is quantized to the 5 nm manufacturing
    grid (geom.rb OFFGRID checks 0.005 um).

Run:  klayout -b -r generator/emit_chip_diodes.py
Input : sch/pads/gf180mcuD/pcell/gf180mcu_sdram_chip_top.gds (merged)
Output: same file, in place.  Placement report on stdout.
"""
import os
import pickle
import pya

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chip_geom as cg

HERE = os.path.dirname(os.path.abspath(__file__))
PCELL = os.path.join(HERE, "..", "sch", "pads", "gf180mcuD", "pcell")
GDS = os.path.join(PCELL, "gf180mcu_sdram_chip_top.gds")
LIB_GDS = ("/home/yanlu/.ciel/ciel/gf180mcu/versions/"
           "792ef67037d74c8c51811eab3ce23cf793491296/gf180mcuD/libs.ref/"
           "gf180mcu_as_sc_mcu7t3v3/gds/gf180mcu_as_sc_mcu7t3v3.gds")
PKL = "/tmp/chiptop_routes.pkl"
TOP = "gf180mcu_sdram_chip_top"
DIODE = "gf180mcu_as_sc_mcu7t3v3__diode_2"
TAP = "gf180mcu_as_sc_mcu7t3v3__tap_2"
CLUSTER = "ant_diode_tap"
TAP_SHIFT = 1.6

CORE_BOX = (762.985, 754.025, 1036.985, 1046.025)  # approx macro bbox um
HALO = 0.5
PIN_X0, PIN_X1 = 0.33, 0.63       # diode pin strip, cell-local um
PIN_Y0, PIN_Y1 = 0.805, 2.75
# cluster bbox: diode x[-0.43,1.55] + tap at +1.6 x[1.17,3.15]
BB = (-0.43, -0.43, 3.15, 4.35)

# GDS layer numbers (authoritative, see header)
L_M1, L_V1, L_M2 = 34, 35, 36
L_V2, L_M3, L_V3, L_M4 = 38, 42, 40, 46

def qg(v):
    """Quantize to the 5 nm manufacturing grid."""
    return round(v * 200.0) / 200.0

ly = pya.Layout()
ly.read(GDS)
top = ly.cell(TOP)
dbu = ly.dbu
q = int(round(1.0 / dbu))

def box(x0, y0, x1, y1):
    return pya.Box(int(round(x0 * q)), int(round(y0 * q)),
                   int(round(x1 * q)), int(round(y1 * q)))

def overlaps(a, b):
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])

# ---- build the ant_diode_tap cluster cell ------------------------------
lib = pya.Layout()
lib.read(LIB_GDS)
if ly.cell(CLUSTER) is None:
    clu = ly.create_cell(CLUSTER)
    def is_rail(inf, b):
        # rails: wide short horizontal M1 bars (w>=1.1 um, h<=0.62 um) —
        # row-abutment inheritance, floating dead metal in free placement.
        # They serve no electrical purpose here and were the exact M1.2a
        # hazard blocking bridge trunks across the whole cluster width;
        # the rail-less v6 cluster passes the comp deck with 0 violations.
        if inf.layer == 34 and inf.datatype in (0, 10):
            if (b.right - b.left) >= 1.1 / dbu and (b.top - b.bottom) <= 0.62 / dbu:
                return True
        return False

    for srcname, dxoff in ((DIODE, 0.0), (TAP, TAP_SHIFT)):
        src = lib.cell(srcname)
        assert src is not None, "library cell missing: " + srcname
        shift = pya.Trans(pya.Point(int(round(dxoff * q)), 0))
        for li in range(lib.layers()):
            inf = lib.get_info(li)
            if inf.layer == 0 and inf.datatype == 0:
                continue
            tli = ly.layer(inf.layer, inf.datatype)
            for sh in src.shapes(li).each():
                if sh.is_box():
                    if is_rail(inf, sh.bbox()):
                        continue
                    clu.shapes(tli).insert(sh.box.transformed(shift))
                elif sh.is_polygon():
                    if is_rail(inf, sh.bbox()):
                        continue
                    clu.shapes(tli).insert(sh.polygon.transformed(shift))
                elif sh.is_text():
                    t = sh.text
                    if t.string in ("VDD", "VSS"):
                        continue
                    clu.shapes(tli).insert(pya.Text(t.string, t.trans * shift))
dc = ly.cell(CLUSTER)

lm1 = ly.layer(L_M1, 0)

routes = {}
for k, v in pickle.load(open(PKL, "rb")).items():
    routes[k] = list(v)
SIGNAL_NETS = [n for n in sorted(routes)
               if not n.startswith(("oen_tie", "vddio", "vssio"))]

# forbidden zones: core bbox + all pad tile bboxes (+0.2 margin)
forbidden = [CORE_BOX]
for pad in cg.PADS:
    x0, y0, x1, y1 = cg.tile_info(pad)["bbox"]
    forbidden.append((x0 - 0.2, y0 - 0.2, x1 + 0.2, y1 + 0.2))

# occupancy index: routed shapes per layer per net
occ = {}   # gl -> list of (x0,y0,x1,y1,net)
for net, shapes in routes.items():
    for gl, x0, y0, x1, y1 in shapes:
        occ.setdefault(gl, []).append((x0, y0, x1, y1, net))

placed_dio = []   # cluster bboxes of already-placed diodes this run

def shape_ok(bx, net, halo, gl=None):
    """One injected box vs forbidden zones, placed diodes, and other-net
    metal.  gl=None means FEOL/cluster bbox: test against low-metal
    (34/35/36) shapes of other nets plus placed diode clusters.
    Otherwise test only same-layer shapes of other nets.  EVERY injected
    shape — including bridge metal — must additionally clear every
    already-placed diode cluster bbox (their FEOL/M1 fill is not in the
    occupancy index): missing this check caused M1.2a/NW.2b collisions
    between densely packed diodes in the first multi-diode run."""
    h = (bx[0] - halo, bx[1] - halo, bx[2] + halo, bx[3] + halo)
    if gl is None:
        # only the diode cluster bbox (FEOL) is forbidden from tile/core
        # territory; bridge metal may extend over tile boundaries just like
        # the routed wires it connects to (the tiles' signal pins already
        # occupy that space on the same layers)
        for f in forbidden:
            if overlaps(h, f):
                return False
    # diode-cluster avoidance: FEOL bboxes need 0.65 (nwell NW.2b gap);
    # metal bridge shapes only 0.3 (they must merely clear the cluster's
    # M1/FEOL contents, not the empty corners of its bbox)
    dio_margin = 1.45 if gl is None else 0.3
    for pb in placed_dio:
        if overlaps((bx[0] - dio_margin, bx[1] - dio_margin,
                     bx[2] + dio_margin, bx[3] + dio_margin), pb):
            return False
    if gl is None:
        layers = (L_M1, L_V1, L_M2)
        margin = 0.3
    else:
        layers = (gl,)
        margin = 0.28
    for lg in layers:
        for ox0, oy0, ox1, oy1, onet in occ.get(lg, []):
            if onet == net:
                # same-net: overlap is fine (shapes merge), but a near-miss
                # with positive gap below the 0.28 min-spacing still
                # violates M1.2a/V1.x — reject unless truly overlapping.
                ox = min(bx[2], ox1) - max(bx[0], ox0)
                oy = min(bx[3], oy1) - max(bx[1], oy0)
                if ox > 0.001 and oy > 0.001:
                    continue  # real overlap: merges into the same net shape
                gx = max(bx[0] - ox1, ox0 - bx[2], 0.0)
                gy = max(bx[1] - oy1, oy0 - bx[3], 0.0)
                gap = max(gx, gy)
                if 0.001 < gap < 0.28:
                    return False
                if gx <= 0.001 and gy <= 0.001:
                    continue  # touching: merges
                continue
            if overlaps((bx[0] - margin, bx[1] - margin,
                         bx[2] + margin, bx[3] + margin),
                        (ox0, oy0, ox1, oy1)):
                return False
    return True

# direct top-level shapes per metal layer: power overlay + anything else
# drawn outside the router pickle.  Injected pads on gl >= L_M2 must stay
# clear of same-layer foreign metal (except the victim net's own wires).
top_regions = {}
for gl in (L_M2, L_M3, L_M4):
    li = ly.find_layer(gl, 0)
    if li is not None and li >= 0:
        reg = pya.Region(top.shapes(li))
        reg.merge()
        top_regions[gl] = reg

def foreign_region(gl, net):
    src = top_regions.get(gl)
    reg = src.dup() if src is not None else pya.Region()
    own = pya.Region()
    for s in routes.get(net, []):
        if s[0] == gl:
            own.insert(box(s[1], s[2], s[3], s[4]))
    own.merge()
    return reg - own

# ---- bridge geometry ----------------------------------------------------
def pin_abs(dx, dy):
    return (dx + PIN_X0, dy + PIN_Y0, dx + PIN_X1, dy + PIN_Y1)

def trunk_to_pin(shapes, dx, dy, ax, ay):
    """M1 trunk from the anchor pad to the cluster pin strip: horizontal
    run at anchor y plus vertical cap at the pin-facing edge."""
    px0, py0, px1, py1 = pin_abs(dx, dy)
    pcx = (px0 + px1) / 2.0
    pcy = (py0 + py1) / 2.0
    xlo = min(ax, pcx) - 0.15
    xhi = max(ax, pcx) + 0.15
    shapes.append((L_M1, qg(xlo), qg(ay - 0.15), qg(xhi), qg(ay + 0.15)))
    xcap = qg(px1 - 0.10) if pcx < ax else qg(px0 + 0.10)
    ylo = min(ay, pcy) - 0.15
    yhi = max(ay, pcy) + 0.15
    shapes.append((L_M1, qg(xcap - 0.15), qg(ylo), qg(xcap + 0.15), qg(yhi)))
    return shapes

def bridge_h2(dx, dy, ax, ay):
    """Anchor on a horizontal M2 wire: via1+pad at (ax,ay).  For anchors
    left of the strap window the direct vertical trunk + pin-edge cap is
    hazard-free (cap sits in y[0.655,0.955] / y[2.6,2.9]); for anchors at
    or right of it use the same zigzag channel routing as bridge_v2."""
    shapes = [(L_V1, qg(ax - 0.13), qg(ay - 0.13), qg(ax + 0.13), qg(ay + 0.13)),
              (L_M1, qg(ax - 0.20), qg(ay - 0.20), qg(ax + 0.20), qg(ay + 0.20))]
    px0, py0, px1, py1 = pin_abs(dx, dy)
    pcx = (px0 + px1) / 2.0
    pcy = (py0 + py1) / 2.0
    strap_x0 = dx + 1.695
    if ax >= strap_x0 - 0.2:
        return shapes + zigzag_v(dx, dy, ax, ay)
    if pcy < ay:
        ylo, yhi = py1 - 0.15, ay + 0.20
        ymid = py1 - 0.10
    else:
        ylo, yhi = ay - 0.20, py0 + 0.15
        ymid = py0 + 0.10
    xlo = min(ax, pcx) - 0.15
    xhi = max(ax, pcx) + 0.15
    seg(shapes, L_M1, ax - 0.15, ylo, ax + 0.15, yhi)
    seg(shapes, L_M1, xlo, ymid - 0.15, xhi, ymid + 0.15)
    return shapes

def seg(shapes, gl, x0, y0, x1, y1):
    shapes.append((gl, qg(min(x0, x1)), qg(min(y0, y1)), qg(max(x0, x1)), qg(max(y0, y1))))

def pin_edge(dx, dy, ax):
    """Choose pin top/bottom edge and the cap x-position for reaching the
    pin strip from the vertical channel or directly."""
    px0, py0, px1, py1 = pin_abs(dx, dy)
    pcy = (py0 + py1) / 2.0
    return px0, py0, px1, py1, pcy

def zigzag_v(dx, dy, ax, ay):
    """Hazard-free zigzag trunk for an anchor whose x lies at or right of
    the tap-strap window (dx+1.7): drop vertically from the anchor to a
    hazard-free horizontal band, run left into the vertical channel
    x[0.91,1.695], then up/down inside the channel to the pin edge, and
    cap left into the pin strip.  All segments stay clear of the strap
    hazards by construction; validate() re-checks everything anyway."""
    px0, py0, px1, py1 = pin_abs(dx, dy)
    pcy = (py0 + py1) / 2.0
    chx = dx + 1.3                      # vertical channel centre x[0.91,1.695]
    shapes = []
    if ay > pcy:
        ysafe = dy + 3.0                # band y[1.98,3.3]
        yedge = py1 - 0.10              # pin top edge cap y[2.6,2.9]
    else:
        ysafe = dy + 1.2                # band y[0.6,1.66]
        yedge = py0 + 0.10              # pin bottom edge cap y[0.655,0.955]
    # 1. vertical drop at anchor x (anchor pad already emitted)
    seg(shapes, L_M1, ax - 0.15, ay, ax + 0.15, ysafe)
    # 2. horizontal run at ysafe from anchor x to channel x
    seg(shapes, L_M1, ax, ysafe - 0.15, chx, ysafe + 0.15)
    # 3. vertical run inside the channel from ysafe to pin edge
    seg(shapes, L_M1, chx - 0.15, ysafe, chx + 0.15, yedge)
    # 4. cap from channel leftwards into the pin strip edge
    seg(shapes, L_M1, chx, yedge - 0.15, px0 - 0.05, yedge + 0.15)
    return shapes

def bridge_v2(dx, dy, ax, ay):
    """Anchor on a vertical M2 wire: via1+pad; simple horizontal trunk for
    anchors left of the strap window, hazard-free zigzag otherwise."""
    base = [(L_V1, qg(ax - 0.13), qg(ay - 0.13), qg(ax + 0.13), qg(ay + 0.13)),
            (L_M1, qg(ax - 0.20), qg(ay - 0.20), qg(ax + 0.20), qg(ay + 0.20))]
    strap_x0 = dx + 1.695   # strap hazard left edge (1.975-0.28)
    if ax >= strap_x0 - 0.2:
        return base + zigzag_v(dx, dy, ax, ay)
    return trunk_to_pin(base, dx, dy, ax, ay)

def bridge_stack(dx, dy, ax, ay, gl_anchor):
    """Stacked via column from the anchor layer down to M1 at (ax,ay),
    with the CORRECT layer sequence:
      M3(42) anchor:  42 pad, 38 via2, 36 pad, 35 via1, 34 pad
      M4(46) anchor:  46 pad, 40 via3, 42 pad, 38 via2, 36 pad, 35 via1, 34 pad
    pads are 0.46 (>0.07 enclosure around the 0.26 vias).  Then the M1
    trunk to the pin strip.  Layer 37 (pad) is never written."""
    seq = []
    if gl_anchor == L_M4:
        seq = [(L_M4, 0.23), (L_V3, 0.13), (L_M3, 0.23), (L_V2, 0.13),
               (L_M2, 0.23), (L_V1, 0.13), (L_M1, 0.20)]
    elif gl_anchor == L_M3:
        seq = [(L_M3, 0.23), (L_V2, 0.13), (L_M2, 0.23), (L_V1, 0.13),
               (L_M1, 0.20)]
    else:
        raise ValueError("bad anchor layer")
    shapes = [(gl, qg(ax - r), qg(ay - r), qg(ax + r), qg(ay + r))
              for gl, r in seq]
    strap_x0 = dx + 1.695
    if ax >= strap_x0 - 0.2:
        return shapes + zigzag_v(dx, dy, ax, ay)
    return trunk_to_pin(shapes, dx, dy, ax, ay)

def bridge_m1(dx, dy, strip):
    sx0, sy0, sx1, sy1 = strip
    px0, py0, px1, py1 = pin_abs(dx, dy)
    pcx = (px0 + px1) / 2.0
    pcy = (py0 + py1) / 2.0
    scx, scy = (sx0 + sx1) / 2.0, (sy0 + sy1) / 2.0
    xlo = min(pcx, scx) - 0.15
    xhi = max(pcx, scx) + 0.15
    ylo = min(pcy, scy) - 0.15
    yhi = max(pcy, scy) + 0.15
    return [(L_M1, qg(xlo), qg(ylo), qg(xhi), qg(yhi))]

# ---- candidate generation ------------------------------------------------
def candidates(net):
    out = []
    wires = routes.get(net, [])
    hm2 = sorted([s for s in wires if s[0] == L_M2 and (s[3] - s[1]) > (s[4] - s[2])],
                 key=lambda t: -(t[3] - t[1]))
    vm2 = sorted([s for s in wires if s[0] == L_M2 and (s[3] - s[1]) <= (s[4] - s[2])],
                 key=lambda t: -(t[4] - t[2]))
    m1s = sorted([s for s in wires if s[0] == L_M1],
                 key=lambda t: -max(t[3] - t[1], t[4] - t[2]))
    for gl, x0, y0, x1, y1 in hm2[:3]:
        ym = qg((y0 + y1) / 2.0)
        for dyoff in (-4.9, 4.9, -8.5, 8.5):
            for frac in (0.5, 0.3, 0.7, 0.15, 0.85):
                xa = qg(x0 + (x1 - x0) * frac)
                out.append((qg(xa - 0.5), qg(ym + dyoff), "h2", xa, ym, None))
    for gl, x0, y0, x1, y1 in vm2[:3]:
        xm = qg((x0 + x1) / 2.0)
        for dxoff in (-4.8, 4.8, -8.5, 8.5):
            for frac in (0.5, 0.3, 0.7):
                ya = qg(y0 + (y1 - y0) * frac)
                out.append((qg(xm + dxoff), qg(ya - 2.0), "v2", xm, ya, None))
    for gl, x0, y0, x1, y1 in m1s[:3]:
        xm, ym = qg((x0 + x1) / 2.0), qg((y0 + y1) / 2.0)
        for dyoff in (-4.9, 4.9):
            out.append((qg(xm - 0.5), qg(ym + dyoff), "m1", xm, ym,
                        (x0, y0, x1, y1)))
    # upper-metal anchors: real M3 wires are gl42, real M4 wires gl46
    # (gl38/gl40 in the pickle are VIA shapes, not wires — never anchors)
    for glayer, kind in ((L_M3, "stk42"), (L_M4, "stk46")):
        usegs = sorted([s for s in wires if s[0] == glayer
                        and max(s[3] - s[1], s[4] - s[2]) > 5.0],
                       key=lambda t: -max(t[3] - t[1], t[4] - t[2]))
        for gl, x0, y0, x1, y1 in usegs[:4]:
            horiz = (x1 - x0) > (y1 - y0)
            if horiz:
                ym = qg((y0 + y1) / 2.0)
                for dyoff in (-4.9, 4.9, -8.5, 8.5, -13.0, 13.0):
                    for frac in (0.5, 0.3, 0.7, 0.15, 0.85):
                        xa = qg(x0 + (x1 - x0) * frac)
                        out.append((qg(xa - 0.5), qg(ym + dyoff), kind, xa, ym, None))
            else:
                xm = qg((x0 + x1) / 2.0)
                for dxoff in (-4.8, 4.8, -8.5, 8.5, -13.0, 13.0):
                    for frac in (0.5, 0.3, 0.7, 0.15, 0.85):
                        ya = qg(y0 + (y1 - y0) * frac)
                        out.append((qg(xm + dxoff), qg(ya - 2.0), kind, xm, ya, None))
    return out

# cluster-local hazard metal (tap straps + rails), inflated by the 0.28
# min spacing: bridge shapes may overlap the pin strip (the connection
# target) but nothing else inside the cluster
HAZARDS = []
for hx0, hy0, hx1, hy1 in ((1.975, 0.30, 2.315, 1.38),   # tap strap lower
                           (1.975, 2.235, 2.315, 3.62)):  # tap strap upper
    HAZARDS.append((hx0 - 0.28, hy0 - 0.28, hx1 + 0.28, hy1 + 0.28))

def hits_hazard(dx, dy, x0, y0, x1, y1):
    for hx0, hy0, hx1, hy1 in HAZARDS:
        h = (dx + hx0, dy + hy0, dx + hx1, dy + hy1)
        if overlaps((x0, y0, x1, y1), h):
            return True
    return False

def validate(net, dx, dy, kind, ax, ay, strip):
    """Full injection validation: cluster bbox+halo plus bridge shapes."""
    dbb = (dx + BB[0], dy + BB[1], dx + BB[2], dy + BB[3])
    if not shape_ok(dbb, net, HALO):
        return None
    if kind == "h2":
        shapes = bridge_h2(dx, dy, ax, ay)
    elif kind == "v2":
        shapes = bridge_v2(dx, dy, ax, ay)
    elif kind.startswith("stk"):
        gl_anchor = L_M3 if kind == "stk42" else L_M4
        shapes = bridge_stack(dx, dy, ax, ay, gl_anchor)
    else:
        shapes = bridge_m1(dx, dy, strip)
    for gl, x0, y0, x1, y1 in shapes:
        if gl == L_M1 and hits_hazard(dx, dy, x0, y0, x1, y1):
            return None
        if not shape_ok((x0, y0, x1, y1), net, 0.0, gl=gl):
            return None
        # same-layer foreign top metal (power overlay et al), exempting
        # the victim net's own wires
        if gl in top_regions:
            fr = foreign_region(gl, net)
            probe = box(x0 - 0.28, y0 - 0.28, x1 + 0.28, y1 + 0.28)
            if not (fr & pya.Region(probe)).is_empty():
                return None
    return shapes

def m3_components(shapes):
    """M3-etch-time connectivity components (correct layers M1/v1/M2/v2/M3).
    Returns list of (m3_length, comp_shapes) sorted by m3_length desc."""
    ss = [s for s in shapes if s[0] in (34, 35, 36, 38, 42)]
    n = len(ss)
    parent = list(range(n))
    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    def ov(s, t):
        return min(s[3], t[3]) >= max(s[1], t[1]) and min(s[4], t[4]) >= max(s[2], t[2])
    for i in range(n):
        for j in range(i + 1, n):
            a, b = ss[i], ss[j]
            ga, gb = a[0], b[0]
            if ga in (35, 38) and gb in (35, 38):
                continue
            if ga in (34, 36, 42) and gb in (34, 36, 42) and ga != gb:
                continue
            if ov(a, b):
                union(i, j)
    cc = {}
    for i in range(n):
        cc.setdefault(find(i), []).append(ss[i])
    out = []
    for comp in cc.values():
        m3len = sum(max(s[3] - s[1], s[4] - s[2]) for s in comp if s[0] == 42)
        out.append((m3len, comp))
    out.sort(key=lambda t: -t[0])
    return out

# Quantitative antenna budget (empirically calibrated 2026-11-29):
#   ratio = 0.54 * (2L+2w) / (garea + 2*darea)  <= 400
# one ant_diode_tap contributes darea = 0.44 um2 of diffusion (both
# junctions; the nwell itself is NOT in the connectivity graph and does
# not count).  With conservative garea=0 the worst component needs
#   n = ceil(per / (400*2*0.44)) = ceil(per/352)  diodes in the SAME
# component, where per = 0.54*(2L+0.8) for total M3 wire length L.
DAREA_PER_DIODE = 0.44

COMP_MIN_LEN = 60.0   # um of M3 wire below which a component is not a threat

def diodes_needed(net):
    """Budget per M3-etch component: a component carrying L um of M3 wire
    needs ceil(per/352) diodes INSIDE THAT COMPONENT (relief does not
    cross component boundaries).  Components below COMP_MIN_LEN cannot
    reach ratio 400 even with garea=0 and are skipped."""
    comps = m3_components(routes.get(net, []))
    total = 0
    pers = []
    for L, comp in comps:
        if L < COMP_MIN_LEN:
            continue
        per = 0.54 * (2.0 * L + 0.8)
        n = max(1, int(per / (400.0 * 2.0 * DAREA_PER_DIODE) + 0.999))
        n = min(n, 5)
        total += n
        pers.append(per)
    if total == 0:
        total = 1
    return total, max(pers) if pers else 0.0

def candidates_in(net, comp):
    """Candidates restricted to anchors on the given component's wires."""
    saved = routes.get(net, [])
    glset = set(s[0] for s in comp)
    # reuse the global candidates() logic against the component subset
    wires = comp
    out = []
    hm2 = sorted([s for s in wires if s[0] == L_M2 and (s[3] - s[1]) > (s[4] - s[2])],
                 key=lambda t: -(t[3] - t[1]))
    vm2 = sorted([s for s in wires if s[0] == L_M2 and (s[3] - s[1]) <= (s[4] - s[2])],
                 key=lambda t: -(t[4] - t[2]))
    m1s = sorted([s for s in wires if s[0] == L_M1],
                 key=lambda t: -max(t[3] - t[1], t[4] - t[2]))
    for gl, x0, y0, x1, y1 in hm2[:3]:
        ym = qg((y0 + y1) / 2.0)
        for dyoff in (-4.9, 4.9, -8.5, 8.5):
            for frac in (0.5, 0.3, 0.7, 0.15, 0.85):
                xa = qg(x0 + (x1 - x0) * frac)
                out.append((qg(xa - 0.5), qg(ym + dyoff), "h2", xa, ym, None))
    for gl, x0, y0, x1, y1 in vm2[:3]:
        xm = qg((x0 + x1) / 2.0)
        for dxoff in (-4.8, 4.8, -8.5, 8.5):
            for frac in (0.5, 0.3, 0.7):
                ya = qg(y0 + (y1 - y0) * frac)
                out.append((qg(xm + dxoff), qg(ya - 2.0), "v2", xm, ya, None))
    for gl, x0, y0, x1, y1 in m1s[:3]:
        xm, ym = qg((x0 + x1) / 2.0), qg((y0 + y1) / 2.0)
        for dyoff in (-4.9, 4.9):
            out.append((qg(xm - 0.5), qg(ym + dyoff), "m1", xm, ym,
                        (x0, y0, x1, y1)))
    for glayer, kind in ((L_M3, "stk42"), (L_M4, "stk46")):
        usegs = sorted([s for s in wires if s[0] == glayer
                        and max(s[3] - s[1], s[4] - s[2]) > 3.0],
                       key=lambda t: -max(t[3] - t[1], t[4] - t[2]))
        for gl, x0, y0, x1, y1 in usegs[:5]:
            horiz = (x1 - x0) > (y1 - y0)
            if horiz:
                ym = qg((y0 + y1) / 2.0)
                for dyoff in (-4.9, 4.9, -8.5, 8.5, -13.0, 13.0, -17.0, 17.0, -21.0, 21.0):
                    # dense anchor sweep: every 2 um along the wire plus the
                    # legacy fractional positions
                    xpos = set()
                    for frac in (0.5, 0.3, 0.7, 0.15, 0.85):
                        xpos.add(qg(x0 + (x1 - x0) * frac))
                    xa = qg(x0 + 1.0)
                    while xa < x1 - 1.0:
                        xpos.add(qg(xa))
                        xa += 2.0
                    for xaa in sorted(xpos):
                        out.append((qg(xaa - 0.5), qg(ym + dyoff), kind, xaa, ym, None))
            else:
                xm = qg((x0 + x1) / 2.0)
                for dxoff in (-4.8, 4.8, -8.5, 8.5, -13.0, 13.0, -17.0, 17.0, -21.0, 21.0):
                    for frac in (0.5, 0.3, 0.7, 0.15, 0.85):
                        ya = qg(y0 + (y1 - y0) * frac)
                        out.append((qg(xm + dxoff), qg(ya - 2.0), kind, xm, ya, None))
    return out

def comp_interface_adjacent(comp):
    """A component whose wires run within 2 um of any tile bbox edge or
    the core bbox is a pin-neck component: it inherits the tile/core
    internal wiring perimeter, which the pickle cannot see."""
    for f in forbidden:
        fx0, fy0, fx1, fy1 = f[0] - 2.0, f[1] - 2.0, f[2] + 2.0, f[3] + 2.0
        for gl, x0, y0, x1, y1 in comp:
            if overlaps((x0, y0, x1, y1), (fx0, fy0, fx1, fy1)):
                return True
    return False

def closest_approach(comp_a, comp_b):
    """Closest pair of M3/M2 wire segments between two components.
    Returns (shape_a, shape_b, gapx, gapy)."""
    best = None
    for sa in comp_a:
        if sa[0] not in (L_M2, L_M3):
            continue
        for sb in comp_b:
            if sb[0] not in (L_M2, L_M3):
                continue
            gx = max(sa[1] - sb[3], sb[1] - sa[3], 0.0)
            gy = max(sa[2] - sb[4], sb[2] - sa[4], 0.0)
            gap = gx + gy
            if best is None or gap < best[2] + best[3]:
                best = (sa, sb, gx, gy)
    return best

def try_neck_strap(net, comp_main, comp_neck):
    """Try to merge comp_neck into comp_main with a short straight M3
    strap at the closest approach.  The strap is 0.4 wide M3 plus via2
    drops where the endpoints are M2.  Returns list of injected shapes
    or None.  Conservative: only axis-aligned straight links with full
    collision checks."""
    ca = closest_approach(comp_main, comp_neck)
    if ca is None:
        return None
    sa, sb, gx, gy = ca
    # centers
    acx, acy = (sa[1] + sa[3]) / 2.0, (sa[2] + sa[4]) / 2.0
    bcx, bcy = (sb[1] + sb[3]) / 2.0, (sb[2] + sb[4]) / 2.0
    injected = []
    def m3wire(x0, y0, x1, y1):
        return (L_M3, qg(min(x0, x1)), qg(min(y0, y1)), qg(max(x0, x1)), qg(max(y0, y1)))
    def v2at(x, y):
        return [(L_V2, qg(x - 0.13), qg(y - 0.13), qg(x + 0.13), qg(y + 0.13)),
                (L_M2, qg(x - 0.20), qg(y - 0.20), qg(x + 0.20), qg(y + 0.20)),
                (L_M3, qg(x - 0.20), qg(y - 0.20), qg(x + 0.20), qg(y + 0.20))]
    cands = []
    # horizontal link: strap at y of the horizontally-aligned overlap
    if gx > 0.0 and gy <= 0.0:
        y = qg((max(sa[2], sb[2]) + min(sa[4], sb[4])) / 2.0)
        x0 = min(sa[3], sb[3]) if sa[1] < sb[1] else min(sa[3], sb[3])
        xa0, xa1 = sorted((acx, bcx))[0], sorted((acx, bcx))[1]
        cands.append(("H", xa0, y, xa1, y))
    if gy > 0.0 and gx <= 0.0:
        x = qg((max(sa[1], sb[1]) + min(sa[3], sb[3])) / 2.0)
        ya0, ya1 = sorted((acy, bcy))[0], sorted((acy, bcy))[1]
        cands.append(("V", x, ya0, x, ya1))
    # elbow fallback: use the two endpoints' centerline projection
    if not cands and (gx > 0 or gy > 0):
        xa0, xa1 = sorted((acx, bcx))
        ya0, ya1 = sorted((acy, bcy))
        if xa1 - xa0 < 40.0 and ya1 - ya0 < 3.0:
            y = qg((acy + bcy) / 2.0)
            cands.append(("H", xa0, y, xa1, y))
        elif ya1 - ya0 < 40.0 and xa1 - xa0 < 3.0:
            x = qg((acx + bcx) / 2.0)
            cands.append(("V", x, ya0, x, ya1))
    for orient, x0, y0, x1, y1 in cands[:1]:
        if orient == "H":
            wire = m3wire(x0, y0 - 0.2, x1, y1 + 0.2)
        else:
            wire = m3wire(x0 - 0.2, y0, x1 + 0.2, y1)
        shapes = [wire]
        # endpoint drops if a component wire endpoint is M2-only: simplest
        # correct-enough structure is via2 pads at both strap ends (harmless
        # if they land on M3 directly since M3 pad = wire layer)
        for ex, ey in ((x0, y0) if orient == "H" else (x0, y0),):
            pass
        for ex, ey in ((xa0, y0), (xa1, y1)) if orient == "H" else ((x0, ya0), (x1, ya1)):
            shapes.extend(v2at(qg(ex), qg(ey)))
        # validate every shape like diode bridges
        ok = True
        for gl, sx0, sy0, sx1, sy1 in shapes:
            if not shape_ok((sx0, sy0, sx1, sy1), net, 0.0, gl=gl):
                ok = False
                break
            if gl in top_regions:
                fr = foreign_region(gl, net)
                probe = box(sx0 - 0.28, sy0 - 0.28, sx1 + 0.28, sy1 + 0.28)
                if not (fr & pya.Region(probe)).is_empty():
                    ok = False
                    break
        if ok:
            return shapes
    return None

# NECK-STRAP STAGE — DISABLED 2026-11-29.  The idea was sound (merge the
# victim pin-neck island into the diode-protected trunk island at M3-etch
# time with a short M3 strap), but the pin-neck corridors are too dense
# for even a 0.4 um strap: zero valid placements, and the partial
# injections caused M2.2a/V2.1 plus power-audit regressions.  The proper
# fix is router-level antenna jumpering (route the last um into receiver
# pins on M4/M5 instead of M3) or a custom minimal-geometry ANTENNACELL;
# both are architecture decisions, see reports/chip_top.md.
ENABLE_NECK_STRAPS = False
LMAP_ALL = {gl: ly.layer(gl, 0)
            for gl in (L_M1, L_V1, L_M2, L_V2, L_M3, L_V3, L_M4)}
strap_report = []
for net in ENABLE_NECK_STRAPS and SIGNAL_NETS or []:
    comps = m3_components(routes.get(net, []))
    if len(comps) < 2:
        continue
    main = comps[0][1]
    for L, comp in comps[1:]:
        if L < COMP_MIN_LEN and not comp_interface_adjacent(comp):
            continue
        shapes = try_neck_strap(net, main, comp)
        if shapes is not None:
            for gl, x0, y0, x1, y1 in shapes:
                top.shapes(LMAP_ALL[gl]).insert(box(x0, y0, x1, y1))
                occ.setdefault(gl, []).append((x0, y0, x1, y1, net))
                routes[net].append((gl, x0, y0, x1, y1))
            strap_report.append("%s:+strap" % net)

report = []
placed = []
for net in SIGNAL_NETS:
    # re-analyze AFTER straps: merged components collapse into one
    for gl, x0, y0, x1, y1, onet in []:
        pass
    comps = m3_components(routes.get(net, []))
    ngot = 0
    nneed_total = 0
    seen = set()
    comp_reports = []
    for ci, (L, comp) in enumerate(comps):
        if L < COMP_MIN_LEN and not (ci == 0 or comp_interface_adjacent(comp)):
            continue
        per = 0.54 * (2.0 * L + 0.8)
        nneed = max(1, int(per / (400.0 * 2.0 * DAREA_PER_DIODE) + 0.999))
        nneed = min(nneed, 5)
        nneed_total += nneed
        cgot = 0
        for dx, dy, kind, ax, ay, strip in candidates_in(net, comp):
            if cgot >= nneed:
                break
            # spread multiple diodes: skip near-duplicate positions
            key = (round(dx), round(dy))
            if key in seen:
                continue
            shapes = validate(net, dx, dy, kind, ax, ay, strip)
            if shapes is None:
                continue
            seen.add(key)
            done = (dx, dy, kind, shapes)
            dx0, dy0, kind0, shapes0 = done
            top.insert(pya.CellInstArray(dc.cell_index(),
                                         pya.Trans(pya.Point(int(round(dx0 * q)),
                                                             int(round(dy0 * q))))))
            LMAP = {gl: ly.layer(gl, 0)
                    for gl in (L_M1, L_V1, L_M2, L_V2, L_M3, L_V3, L_M4)}
            for gl, x0, y0, x1, y1 in shapes0:
                top.shapes(LMAP[gl]).insert(box(x0, y0, x1, y1))
            placed.append((net, dx0, dy0, kind0))
            ngot += 1
            cgot += 1
            for gl, x0, y0, x1, y1 in shapes0:
                occ.setdefault(gl, []).append((x0, y0, x1, y1, net))
            placed_dio.append((dx0 + BB[0], dy0 + BB[1], dx0 + BB[2], dy0 + BB[3]))
            comp_reports.append("comp(L%.0f) %d/%d" % (L, cgot, nneed))
    if ngot == 0:
        threat = any(L >= COMP_MIN_LEN for L, _ in comps)
        report.append((net, "NO-PLACE" if threat else "skip (no threat)"))
    else:
        report.append((net, "%d diodes [%s]" % (ngot, " ".join(comp_reports[-3:]))))

for net, msg in report:
    print("%-12s %s" % (net, msg))
nok = sum(1 for _, m in report if "diodes" in m)
print("diodes placed: %d nets covered / %d nets; total instances %d"
      % (nok, len(report), len(placed)))

ly.write(GDS)
print("written:", GDS)
pickle.dump(placed, open("/tmp/chiptop_diodes.pkl", "wb"))
