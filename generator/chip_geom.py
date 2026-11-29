#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Single source of truth for the GF180 SDRAM chip-top geometry.

AUTHORITATIVE GDS LAYER STACK (gf180mcuD 5LM, from the LVS deck
libs.tech/klayout/tech/lvs/rule_decks/layers_definitions.lvs — do NOT
"correct" these, they were cross-verified against the router output and
the 2026-11-29 antenna experiments):

    Metal1=34  Via1=35  Metal2=36  pad=37  Via2=38  Metal3=42
    Via3=40    Metal4=46  Via4=41  Metal5=81  (MetalTop=53, 6LM only)

Counter-intuitive facts that have already caused one bad-injection
incident: pad=37 sits between Metal2 and Via2 in NUMBER ONLY — it is the
bond-pad opening layer and must never carry routing; in the router's
pickle, shapes on 38/40 are VIA pads, the real Metal3/Metal4 wires are
42/46; Metal5 is 81, not 50.

Everything the deterministic router, the base-GDS assembly, the power
overlay, and the verification scripts need to agree on lives here.

VERIFIED TRANSFORM LAW (measured against the signed-off chip GDS,
all 30 pad tiles, 2026-11-28):

    die_point = R_ccw(orient)(raw_point) + P_def_um

  * raw_point : coordinate in the tile master GDS frame (gf180_pad_tile.gds)
  * R_ccw     : counter-clockwise rotation, N=0 W=90 S=180 E=270 degrees
  * P_def_um  : the DEF FIXED placement of the instance divided by 2000
                (DEF dbu = 2000/um); equals the pad-center position

The KLayout instance translation T in the chip GDS satisfies
T = P - R(shift) with shift=(66.5,65) — i.e. the chip embeds the
*normalized* tile copy.  For base-GDS assembly we instance the raw master
with translation P directly (equivalent result).

Coordinates are microns in the die frame unless suffixed otherwise.
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PCELL = os.path.join(ROOT, "sch", "pads", "gf180mcuD", "pcell")
CORE_LEF = os.path.join(ROOT, "flow", "runs", "gf180-as-7t3v3-sdram_phy_core",
                        "final", "lef", "sdram_phy_core.lef")

DIE = 1800.0
UM = 1000  # GDS dbu per um in this project

# ----------------------------------------------------------------------
# Instance placements (die frame, DEF/2000, measured-verified)
# ----------------------------------------------------------------------
CORE_X, CORE_Y = 762.985, 754.025
CORE_W, CORE_H = 274.035, 291.955
# ----------------------------------------------------------------------
# Inverter signal-access geometry (cell-local um, die = local + INV_X/Y).
#
# A single inverter CANNOT escape its M1 pins with plain via+pads: the A
# and Y strips sit 0.23 um apart in x (min space 0.28), and the power enc
# pads straddle the rails.  Proven unrouteable 2026-11-29 (every drop-pad
# variant shorted either A<->Y or signal<->power).
#
# The working geometry is an L-shaped "pillar" construction on Metal2:
#   * a small pad rectangle overlapping the M1 pin strip carries exactly
#     one Via1 (the M1 pin itself is the enclosure partner);
#   * a narrow bridge runs sideways out of the pin bay to a vertical
#     pillar column that spans the full cell height and protrudes north
#     and south into open cavity, where the router may land anywhere;
#   * A escapes WEST (x -0.76..-0.38), Y escapes EAST (x 2.50..2.87).
#   * the A and Y bridges occupy disjoint y rows so their shapes cannot
#     violate spacing against each other.
# The VDD enc tap moves west to x INV_X+0.50 (column x[0.02,0.98]); the
# west pillar clears it by 0.40 in x, and in y the enc pad rows
# [3.44,4.40] never overlap the pillar access rows.
# All coordinates are exact 5 nm multiples (dbu grid).
ENC_VDD_DX = 0.50   # VDD via/tap x offset from INV_X (was 0.30)
ENC_VSS_DX = 1.70   # VSS via/tap x offset from INV_X (unchanged)
# (cell-local um boxes x0,y0,x1,y1; all exact 5 nm multiples).
# A side: one bridge rectangle overlapping the A pin strip and reaching
# west into the pillar; the pillar is a full-height column protruding
# into open cavity at both ends.
ACC_A_BRIDGE = (-0.45, 1.80, 0.72, 2.10)   # M2: covers VIA_A, links pillar
ACC_A_PILLAR = (-0.76, -0.60, -0.38, 4.90)  # M2: west escape column
# Y side: bridge rows overlap the A rows only at a corner; the nearest
# corner spacing is dx=0.285 dy=0.20 -> 0.348 um > 0.28, so the two nets
# remain legal.  The bridge north edge is kept as LOW as V1.4a allows
# — but V1.4c (the upper-metal twin of V1.3d) additionally fires when an
# enclosure is < 0.04: at top 1.67 the north enclosure was only 0.02 and
# produced one V1.4c item (proven 2026-11-29).  Top 1.70 gives 0.05
# enclosure while the corner spacing to the dq_oe wire row stays
# sqrt(0.20^2+0.225^2)=0.301 and to the A bridge sqrt(0.285^2+0.10^2)
# =0.302, both >= 0.28 in exact deterministic geometry.
ACC_Y_BRIDGE = (1.005, 1.24, 2.65, 1.70)   # M2: covers VIA_Y, links pillar
ACC_Y_PILLAR = (2.50, -0.60, 2.87, 4.90)   # M2: east escape column
# via centers (local), each fully enclosed by its M1 pin strip (>=0.01)
# and by the M2 bridge rectangle (>=0.01, the exact V1.4a value):
#   VIA_A x[0.33,0.59]y[1.82,2.08] inside A pin x[0.205,0.775]y[1.59,2.125]
#   VIA_Y x[1.045,1.305]y[1.39,1.65] inside Y mid x[1.005,1.35]y[1.26,2.255]
#   x-enclosure 0.040 west / 0.045 east.  The y center is 1.52, not the
#   geometric center of the strip, because V1.3d's implementation keys on
#   via horizontal edges whose enclosure to a nearby parallel metal edge
#   is < 0.04 and then requires longitudinal adjacent-edge coverage.  At
#   y=1.41 the via bottom sat only 0.02 above the lower junction edge,
#   producing the two residual violations; at 1.52 the bottom enclosure
#   is 0.13 (trigger threshold 0.04, empirically 0.04 itself passes) while
#   the via top (1.65) stays low enough that the enclosing bridge need
#   not reach the routed dq_oe wire row above (see ACC_Y_BRIDGE comment).
VIA_A = (0.46, 1.95)
VIA_Y = (1.175, 1.52)

def inv_access_boxes():
    """Metal2 access rectangles of the dq_oe inverter in DIE coordinates
    as (x0,y0,x1,y1): the fixed shapes emitted for nets dq_oe (A side)
    and n_dq_oe (Y side)."""
    def shift(box):
        x0, y0, x1, y1 = box
        return (x0 + INV_X, y0 + INV_Y, x1 + INV_X, y1 + INV_Y)
    return {
        "A": [shift(ACC_A_BRIDGE), shift(ACC_A_PILLAR)],
        "Y": [shift(ACC_Y_BRIDGE), shift(ACC_Y_PILLAR)],
    }


# Inverter placement.  INV_Y=955 sits in the one large gap of the east
# pin corridor (no east-column pins between y 936.03 and 979.14): the
# original y=985.995 placed the cell and its power enc pads directly
# across the y 985.9..990.9 cmd_o[0]/cmd_o[4]/cmd_o[5]/dq_oe filament
# lanes, making LVS-clean routing geometrically impossible (proven
# 2026-11-29: every verify run showed signal metal overlapping the VDD
# enc pad at x[1041.84,1042.80] y[989.44,990.40]).  With the enc pads
# spanning [INV_Y-0.48, INV_Y+4.40] = [954.52, 959.40], the required
# 0.28 um clearance to both neighbouring filament lanes (edges at
# 936.025 and 979.145) holds with >17 um margin on both sides.
INV_X, INV_Y = 1042.020, 955.0

# Tile master raw-frame geometry (measured 2026-11-28 from
# gf180_pad_tile.gds, bbox (-66.5,-65,45.16,120.16)).
TILE_RAW_BBOX = (-66.5, -65.0, 45.16, 120.16)
STRIP_OUT = (-66.5, 54.5, -64.5, 120.16)      # Metal2, cavity end at +y
STRIP_OEN = (-63.5, 57.5, -61.5, 120.16)      # Metal2
STRIP_IN = (-10.75, -64.23, -8.82, -48.8)     # Metal2, die-edge side
VDDIO_M3_PIN = (-57.9, -65.0, -57.5, -39.6)   # Metal3 pin strap
VSSIO_M4_PIN = (31.0, 8.9, 36.5, 91.2)        # Metal4 vertical strap
                                               # (measured, supersedes
                                               # the earlier narrower box)

# Pad placements from chiptop_placed.def (x, y) in um (DEF/2000) + orient.
# Verified: instance translations in the chip GDS match P - R(shift)
# exactly for all four edges.
PADS = {
    # bottom edge (N / r0)
    1:  ("N", 330.0, 90.0),   2:  ("N", 520.0, 90.0),
    3:  ("N", 710.0, 90.0),   4:  ("N", 900.0, 90.0),
    5:  ("N", 1090.0, 90.0),  6:  ("N", 1280.0, 90.0),
    7:  ("N", 1470.0, 90.0),
    # right edge (W / r90 ccw)
    9:  ("W", 1710.0, 281.66),  10: ("W", 1710.0, 471.66),
    11: ("W", 1710.0, 661.66),  12: ("W", 1710.0, 851.66),
    13: ("W", 1710.0, 1041.66), 14: ("W", 1710.0, 1231.66),
    15: ("W", 1710.0, 1421.66),
    # top edge (S / r180)
    16: ("S", 1660.0, 1710.0), 17: ("S", 1470.0, 1710.0),
    18: ("S", 1280.0, 1710.0), 19: ("S", 1090.0, 1710.0),
    20: ("S", 900.0, 1710.0),  21: ("S", 710.0, 1710.0),
    22: ("S", 520.0, 1710.0),  23: ("S", 330.0, 1710.0),
    24: ("S", 140.0, 1710.0),
    # left edge (E / r270 ccw)
    25: ("E", 90.0, 1421.66),  26: ("E", 90.0, 1231.66),
    27: ("E", 90.0, 1041.66),  28: ("E", 90.0, 851.66),
    29: ("E", 90.0, 661.66),   30: ("E", 90.0, 471.66),
    31: ("E", 90.0, 281.66),
}

# Net connectivity from chiptop_placed.def NETS (authoritative).
#   sig -> list of (pad, pin) endpoints on tiles.
# ck uses pad4 OUT; cmd use OUT; dq use OUT/IN/OE_N.
PAD_NETS = {
    "ck_o":      [(4, "OUT")],
    "cmd_o[11]": [(1, "OUT")],  "cmd_o[12]": [(2, "OUT")],
    "cmd_o[13]": [(3, "OUT")],  "cmd_o[14]": [(5, "OUT")],
    "cmd_o[15]": [(6, "OUT")],  "cmd_o[16]": [(7, "OUT")],
    "cmd_o[20]": [(17, "OUT")], "cmd_o[19]": [(18, "OUT")],
    "cmd_o[18]": [(19, "OUT")], "cmd_o[17]": [(20, "OUT")],
    "cmd_o[10]": [(21, "OUT")], "cmd_o[9]":  [(22, "OUT")],
    "cmd_o[8]":  [(23, "OUT")], "cmd_o[7]":  [(24, "OUT")],
    "cmd_o[6]":  [(25, "OUT")], "cmd_o[5]":  [(26, "OUT")],
    "cmd_o[4]":  [(27, "OUT")], "cmd_o[3]":  [(28, "OUT")],
    "cmd_o[2]":  [(29, "OUT")], "cmd_o[1]":  [(30, "OUT")],
    "cmd_o[0]":  [(31, "OUT")],
    "dq_o[0]": [(9, "OUT")],  "dq_o[1]": [(10, "OUT")],
    "dq_o[2]": [(11, "OUT")], "dq_o[3]": [(12, "OUT")],
    "dq_o[4]": [(13, "OUT")], "dq_o[5]": [(14, "OUT")],
    "dq_o[6]": [(15, "OUT")], "dq_o[7]": [(16, "OUT")],
    "dq_i[0]": [(9, "IN")],  "dq_i[1]": [(10, "IN")],
    "dq_i[2]": [(11, "IN")], "dq_i[3]": [(12, "IN")],
    "dq_i[4]": [(13, "IN")], "dq_i[5]": [(14, "IN")],
    "dq_i[6]": [(15, "IN")], "dq_i[7]": [(16, "IN")],
    "n_dq_oe": [(9, "OE_N"), (10, "OE_N"), (11, "OE_N"), (12, "OE_N"),
                (13, "OE_N"), (14, "OE_N"), (15, "OE_N"), (16, "OE_N")],
}
# Pads 1..7 are cmd/ck drivers: OE_N must be tied to VSSIO (schematic:
# always-on drivers; the old flow left OE_N floating — a defect).
# every pad whose ONLY tile usage is OUT is an always-on cmd/ck driver:
# its OE_N must tie to VSSIO (RTL OE_N=1'b0).  Derived from PAD_NETS so
# the set can never drift out of sync.
def _drv_pads():
    usage = {}
    for sig, terms in PAD_NETS.items():
        for pad, pin in terms:
            usage.setdefault(pad, set()).add(pin)
    return sorted(p for p, u in usage.items() if u == {"OUT"})

CMD_CK_OEN_PADS = _drv_pads()
# dq_oe: core pin dq_oe -> inverter A; inverter Y -> n_dq_oe net.

ORIENT_ROT = {"N": 0, "W": 90, "S": 180, "E": 270}
SIDE_OF = {"N": "B", "W": "R", "S": "T", "E": "L"}


def _rot(p, deg):
    x, y = p
    if deg == 0:
        return (x, y)
    if deg == 90:
        return (-y, x)
    if deg == 180:
        return (-x, -y)
    if deg == 270:
        return (y, -x)
    raise ValueError(deg)


def _xform_impl(raw_box, rotdeg, px, py):
    pts = []
    for corner in ((raw_box[0], raw_box[1]), (raw_box[2], raw_box[3])):
        rx, ry = _rot(corner, rotdeg)
        pts.append((rx + px, ry + py))
    (xa, ya), (xb, yb) = pts
    return (min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb))


def tile_info(pad):
    """Geometry of a pad tile in die coordinates.

    Returns dict with bbox/OUT/OE_N/IN/VDDIO_M3/VSSIO_M4 boxes plus
    placement metadata.  `access` is the cavity-side endpoint of the
    OUT/OE_N strips; `in_access` the die-edge-side endpoint of IN.
    """
    orient, px, py = PADS[pad]
    rot = ORIENT_ROT[orient]
    side = SIDE_OF[orient]
    out = {}

    def xf(box):
        return _xform_impl(box, rot, px, py)

    out["index"] = pad
    out["orient"] = orient
    out["side"] = side
    out["pad_center"] = (px, py)
    out["bbox"] = xf(TILE_RAW_BBOX)
    out["OUT"] = xf(STRIP_OUT)
    out["OE_N"] = xf(STRIP_OEN)
    out["IN"] = xf(STRIP_IN)
    out["VDDIO_M3"] = xf(VDDIO_M3_PIN)
    out["VSSIO_M4"] = xf(VSSIO_M4_PIN)

    # cavity-side access end of the OUT/OE_N strips: the strips' +y raw end
    # maps to the cavity-facing edge of the tile.
    raw_end = (-65.5, 120.16)          # OUT strip center x, cavity end y
    raw_end_oen = (-62.5, 120.16)
    ax = _rot(raw_end, rot)
    bx = _rot(raw_end_oen, rot)
    out["OUT_access"] = (ax[0] + px, ax[1] + py)
    out["OEN_access"] = (bx[0] + px, bx[1] + py)
    # IN strip cavity-facing end: raw IN runs y[-64.23,-48.8]; its +y end
    # (-9.785,-48.8) is the end nearer the cavity.
    iraw = (-9.785, -48.8)
    ir = _rot(iraw, rot)
    out["IN_access"] = (ir[0] + px, ir[1] + py)
    return out


# ----------------------------------------------------------------------
# Core macro pins, parsed from the signoff LEF (macro frame) and shifted
# into the die frame.
# ----------------------------------------------------------------------
def core_signal_pins(path=CORE_LEF):
    text = open(path).read()
    pins = {}
    for m in re.finditer(r"PIN (\S+)\s*\n(.*?)\n  END \1", text, re.S):
        name, body = m.group(1), m.group(2)
        if name in ("VDD", "VSS"):
            continue
        rects = []
        for layer, x0, y0, x1, y1 in re.findall(
                r"LAYER (\S+) ;\s*\n\s*RECT ([\d.]+) ([\d.]+) ([\d.]+) ([\d.]+)",
                body):
            x0, y0, x1, y1 = map(float, (x0, y0, x1, y1))
            rects.append((layer, x0 + CORE_X, y0 + CORE_Y,
                          x1 + CORE_X, y1 + CORE_Y))
        if rects:
            pins[name] = rects
    return pins


# ----------------------------------------------------------------------
# Power overlay shapes (post-route, drawn by the merge pass).
# The router treats every one of these as an obstacle; the merge pass draws
# exactly the same boxes.  ONE source, no parity drift.
# ----------------------------------------------------------------------
def overlay_ring_segments():
    """Perimeter power ring wire segments (centerline x0,y0,x1,y1)."""
    vdd = [
        (30.0, 30.0, 1780.0, 30.0),
        (30.0, 1765.0, 1780.0, 1765.0),
        (30.0, 30.0, 30.0, 1765.0),
        (1780.0, 30.0, 1780.0, 1765.0),
    ]
    # Right-edge VDDIO taps: from each right pad's M3 strap west edge to
    # the trunk.  Strap position computed from verified tile geometry.
    for pad in range(9, 16):
        info = tile_info(pad)
        sx0, sy0, sx1, sy1 = info["VDDIO_M3"]
        y = (sy0 + sy1) / 2.0
        vdd.append((sx0, y, 1780.0, y))
    vss = [
        (38.0, 134.0, 1762.0, 134.0),
        (38.0, 1666.0, 1762.0, 1666.0),
        (134.0, 134.0, 134.0, 1666.0),
        (1666.0, 134.0, 1666.0, 1666.0),
    ]
    return vdd, vss


def segment_boxes(x0, y0, x1, y1, width):
    half = width / 2.0
    if abs(x0 - x1) < 1e-9:
        return (x0 - half, min(y0, y1), x0 + half, max(y0, y1))
    if abs(y0 - y1) < 1e-9:
        return (min(x0, x1), y0 - half, max(x0, x1), y0 + half)
    raise ValueError("non-Manhattan overlay segment")


def overlay_boxes():
    """All power-overlay shapes as (layer, x0, y0, x1, y1) boxes."""
    out = []
    vdd, vss = overlay_ring_segments()
    for x0, y0, x1, y1 in vdd:
        out.append(("Metal3",) + segment_boxes(x0, y0, x1, y1, 4.0))
    for x0, y0, x1, y1 in vss:
        out.append(("Metal4",) + segment_boxes(x0, y0, x1, y1, 4.0))

    # core<->inverter power overlay (same shapes the merge pass draws).
    core_top_strap_y = CORE_Y + 274.7
    vdd_cx = CORE_X + 176.64
    vss_cx = CORE_X + 179.94
    vdd_ix = INV_X + ENC_VDD_DX
    vdd_iy = INV_Y + 3.92
    vss_ix = INV_X + ENC_VSS_DX
    vss_iy = INV_Y + 0.00
    vdd_bar_y = 1050.0
    vss_tr_y = 1047.5
    w = 0.44
    out.append(("Metal4",) + segment_boxes(vdd_cx, core_top_strap_y - 0.2,
                                            vdd_cx, vdd_bar_y, w))
    out.append(("Metal4",) + segment_boxes(vdd_cx, vdd_bar_y,
                                            vdd_ix, vdd_bar_y, w))
    out.append(("Metal4",) + segment_boxes(vdd_ix, vdd_bar_y,
                                            vdd_ix, vdd_iy, w))
    out.append(("Metal4",) + segment_boxes(vss_cx, core_top_strap_y - 0.2,
                                            vss_cx, vss_tr_y, w))
    out.append(("Metal5",) + segment_boxes(vss_cx, vss_tr_y,
                                            vss_ix, vss_tr_y, w))
    out.append(("Metal4",) + segment_boxes(vss_ix, vss_tr_y,
                                            vss_ix, vss_iy, w))
    enc = 0.48
    for vx, vy in ((vdd_ix, vdd_iy), (vss_ix, vss_iy),
                   (vss_cx, vss_tr_y), (vss_ix, vss_tr_y)):
        out.append(("Metal4", vx - enc, vy - enc, vx + enc, vy + enc))
        out.append(("Metal5", vx - enc, vy - enc, vx + enc, vy + enc))
    # Metal2/Metal3 enc squares only: the Via1's Metal1 enclosure is the
    # inverter rail itself (the via sits deep inside it), so a Metal1 enc
    # square is redundant - and it provably violated M1.2a (0.23 um) against
    # the cell's own Y strips at 0.05 um, since it protrudes past the rail
    # into the pin bay.  M2/M3 squares are still needed as via landings;
    # they live on layers the inverter pins do not use.
    for vx, vy in ((vdd_ix, vdd_iy), (vss_ix, vss_iy)):
        for ln in ("Metal2", "Metal3"):
            out.append((ln, vx - enc, vy - enc, vx + enc, vy + enc))
    return out


def routed_nets():
    """The full deterministic-routing net list.

    Returns list of dicts: name, tile_terminals [(pad,pin)], core_pin
    (or 'INV_A'/'INV_Y'/tie info), kind in {out,in,oe,tie}.
    """
    nets = []
    for sig, terms in sorted(PAD_NETS.items()):
        if sig == "n_dq_oe":
            nets.append({"name": sig, "tile_terminals": terms,
                         "core_pin": None, "inv": "Y", "kind": "oe"})
        elif sig.endswith("]") and "_i[" in sig:
            nets.append({"name": sig, "tile_terminals": terms,
                         "core_pin": sig, "kind": "in"})
        else:
            core = "ck_o" if sig == "ck_o" else sig
            nets.append({"name": sig, "tile_terminals": terms,
                         "core_pin": core, "kind": "out"})
    nets.append({"name": "dq_oe", "tile_terminals": [],
                 "core_pin": "dq_oe", "inv": "A", "kind": "oe"})
    for pad in CMD_CK_OEN_PADS:
        nets.append({"name": "oen_tie_p%d" % pad,
                     "tile_terminals": [(pad, "OE_N")],
                     "core_pin": None, "tie": "VSSIO", "kind": "tie"})
    return nets


if __name__ == "__main__":
    # smoke: verified predictions vs measured strip positions
    for pad, expect in (
            (9, (1589.84, 215.16, 1655.5, 217.16)),   # right, r90
            (1, (263.5, 144.5, 265.5, 210.16)),       # bottom, r0
            ):
        ti = tile_info(pad)
        got = tuple(round(v, 2) for v in ti["OUT"])
        print("pad %d OUT strip %s expect %s %s" %
              (pad, got, expect, "MATCH" if
               all(abs(a - b) < 0.02 for a, b in zip(got, expect)) else "DIFF"))
    pins = core_signal_pins()
    print("core signal pins:", len(pins))
    print("routed nets:", len(routed_nets()))
    print("overlay boxes:", len(overlay_boxes()))
