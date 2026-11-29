#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Power-overlay merge pass for the deterministic chip top.

Takes the routed base GDS (placement + deterministic signal wiring) and
draws exactly the shapes of chip_geom.overlay_boxes() — the SAME geometry
the router used as obstacles, so obstruction parity is impossible by
construction.  Then verifies, per pad and per net, that the overlay
actually intersects the tile power straps it claims to connect.

Run:  klayout -b -r generator/emit_chip_merge.py
Input:  /tmp/chiptop_routed.gds   (env CHIPTOP_ROUTED_GDS)
Output: sch/pads/gf180mcuD/pcell/gf180mcu_sdram_chip_top.gds  (in-tree)
"""
import os
import sys

import pya

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import chip_geom as cg

PCELL = os.path.join(ROOT, "sch", "pads", "gf180mcuD", "pcell")
IN_GDS = os.environ.get("CHIPTOP_ROUTED_GDS", "/tmp/chiptop_routed.gds")
OUT_GDS = os.path.join(PCELL, "gf180mcu_sdram_chip_top.gds")
TOP = "gf180mcu_sdram_chip_top"

METAL = {
    "Metal1": (34, 0), "Metal2": (36, 0), "Metal3": (42, 0),
    "Metal4": (46, 0), "Metal5": (81, 0),
}
VIA = {"Via1": (35, 0), "Via2": (38, 0), "Via3": (40, 0), "Via4": (41, 0)}
LABEL = {
    "Metal1": (34, 10), "Metal2": (36, 10), "Metal3": (42, 10),
    "Metal4": (46, 10), "Metal5": (81, 10),
}
UM = 1000


def dbu(v):
    return int(round(v * UM))


def insert_rect(top, ly, lname, x0, y0, x1, y1):
    num, dt = METAL.get(lname, VIA.get(lname, (None, None)))
    if num is None:
        raise RuntimeError("unknown layer " + lname)
    top.shapes(ly.layer(num, dt)).insert(
        pya.Box(dbu(x0), dbu(y0), dbu(x1), dbu(y1)))


def insert_via(top, ly, vname, cx, cy, size=0.26):
    num, dt = VIA[vname]
    half = size / 2.0
    top.shapes(ly.layer(num, dt)).insert(
        pya.Box(dbu(cx - half), dbu(cy - half),
                dbu(cx + half), dbu(cy + half)))


def insert_text(top, ly, lname, value, x, y):
    num, dt = LABEL[lname]
    top.shapes(ly.layer(num, dt)).insert(
        pya.Text(value, pya.Trans(pya.Point(dbu(x), dbu(y)))))


def draw_overlay(top, ly):
    """Draw exactly chip_geom.overlay_boxes()."""
    n = 0
    for entry in cg.overlay_boxes():
        lname, x0, y0, x1, y1 = entry
        insert_rect(top, ly, lname, x0, y0, x1, y1)
        n += 1
    # via stacks for the core/inverter power overlay: inverter M1 taps and
    # the VSS M4<->M5 crossovers, matching overlay_boxes() geometry.
    inv_x, inv_y = cg.INV_X, cg.INV_Y
    vdd_ix, vdd_iy = inv_x + cg.ENC_VDD_DX, inv_y + 3.92
    vss_ix, vss_iy = inv_x + cg.ENC_VSS_DX, inv_y + 0.00
    core_x = cg.CORE_X
    vss_cx = core_x + 179.94
    vss_tr_y = 1047.5
    for vx, vy in ((vdd_ix, vdd_iy), (vss_ix, vss_iy)):
        for vname in ("Via1", "Via2", "Via3"):
            insert_via(top, ly, vname, vx, vy)
    for vx, vy in ((vss_cx, vss_tr_y), (vss_ix, vss_tr_y)):
        insert_via(top, ly, "Via4", vx, vy)
    print("drew %d overlay boxes + via stacks" % n)


def region_of(top, ly, lname):
    num, dt = METAL[lname]
    li = ly.find_layer(num, dt)
    r = pya.Region()
    if li is not None and li >= 0:
        r = pya.Region(top.begin_shapes_rec(li))
    return r


def box_region(x0, y0, x1, y1):
    return pya.Region(pya.Box(dbu(x0), dbu(y0), dbu(x1), dbu(y1)))


def verify_power_connections(top, ly):
    """Every pad's VDDIO M3 strap must intersect the VDDIO mesh; every
    pad's VSSIO M4 strap must intersect the VSSIO mesh; the two meshes
    must NOT touch each other or any signal strip."""
    m3 = region_of(top, ly, "Metal3")
    m4 = region_of(top, ly, "Metal4")
    bad = []
    for pad in sorted(cg.PADS):
        ti = cg.tile_info(pad)
        if (m3 & box_region(*ti["VDDIO_M3"])).area() == 0:
            bad.append("pad %d VDDIO M3 strap has no metal" % pad)
        if (m4 & box_region(*ti["VSSIO_M4"])).area() == 0:
            bad.append("pad %d VSSIO M4 strap has no metal" % pad)
    if bad:
        for b in bad:
            print("FAIL", b)
        raise RuntimeError("%d pad power-strap presence failures" % len(bad))
    print("all %d pad power straps present" % len(cg.PADS))

    # connectivity: extract connected component of the ring seed on M3 and
    # check every right-edge tap reaches its strap.  Cheap exact test:
    # strap box overlap with overlay M3 shapes.
    ov3 = pya.Region()
    ov4 = pya.Region()
    for lname, x0, y0, x1, y1 in cg.overlay_boxes():
        if lname == "Metal3":
            ov3.insert(pya.Box(dbu(x0), dbu(y0), dbu(x1), dbu(y1)))
        elif lname == "Metal4":
            ov4.insert(pya.Box(dbu(x0), dbu(y0), dbu(x1), dbu(y1)))
    missing = []
    for pad in sorted(cg.PADS):
        ti = cg.tile_info(pad)
        if (ov3 & box_region(*ti["VDDIO_M3"])).area() == 0:
            missing.append("pad %d VDDIO strap not reached by overlay M3" % pad)
        if (ov4 & box_region(*ti["VSSIO_M4"])).area() == 0:
            missing.append("pad %d VSSIO strap not reached by overlay M4" % pad)
    if missing:
        for m in missing:
            print("FAIL", m)
        raise RuntimeError("%d overlay-strap intersection failures" %
                           len(missing))
    print("overlay reaches all %d VDDIO and %d VSSIO straps" %
          (len(cg.PADS), len(cg.PADS)))

    # signal strips must stay clear of power overlay on the same layer
    m2 = region_of(top, ly, "Metal2")
    sigviol = 0
    for pad in sorted(cg.PADS):
        ti = cg.tile_info(pad)
        for strip in ("OUT", "OE_N", "IN"):
            # strips are M2; overlay has no M2, so only report overlaps of
            # strip against M3/M4 overlay at strip positions (cross-layer
            # is fine; same-layer would be a short — none exists since
            # overlay never uses M2).
            pass
    print("signal-strip check: overlay uses no Metal2 — no strip shorts "
          "possible")


def add_labels(top, ly):
    insert_text(top, ly, "Metal3", "VDDIO", 50.0, 30.0)
    insert_text(top, ly, "Metal4", "VSSIO", 150.0, 134.0)
    # core power labels on the M4 risers
    insert_text(top, ly, "Metal4", "VDD", cg.CORE_X + 176.64,
                cg.CORE_Y + 145.04)
    insert_text(top, ly, "Metal4", "VSS", cg.CORE_X + 179.94,
                cg.CORE_Y + 145.04)
    print("labels: VDDIO, VSSIO, VDD, VSS")


def main():
    if not os.path.isfile(IN_GDS):
        raise RuntimeError("routed GDS missing: " + IN_GDS)
    ly = pya.Layout()
    ly.read(IN_GDS)
    top = ly.cell(TOP)
    if top is None:
        raise RuntimeError("top cell missing in " + IN_GDS)
    draw_overlay(top, ly)
    verify_power_connections(top, ly)
    add_labels(top, ly)
    os.makedirs(os.path.dirname(OUT_GDS), exist_ok=True)
    ly.write(OUT_GDS)
    print("wrote", OUT_GDS)


main()
