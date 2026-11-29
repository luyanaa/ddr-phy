#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Assemble the placement-only chip-top base GDS.

Takes the signed-off chip GDS, strips every direct top-level shape
(old OpenROAD signal routing, power mesh, fill, pin texts) and every
VIA array instance, keeping exactly the 30 pad tiles + core macro +
dq_oe inverter.  The deterministic router then draws signal wiring on
this clean canvas, and the merge pass draws the power overlay from
chip_geom.overlay_boxes().

Additional normalizations:
  * the dq_oe inverter is retargeted to chip_geom.INV_X/INV_Y (the
    signed-off chip placed it inside the east pin-corridor filament
    band, geometrically incompatible with the access structure);
  * all dummy fill (datatypes 4 on comp/poly2/metals) is stripped from
    the pad tile hierarchy: the tiles were density-filled standalone,
    but the deterministic router legally threads wires through the tile
    channels, so every neighbouring tile-internal dummy shape is a
    DM*.3 violation-in-waiting that no keepout can prevent (the tile
    masters are fixed).  Dummy fill is regenerated chip-level by
    emit_chip_fill.py where the circuit metal is actually known.
"""
import os
import sys
import pya

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chip_geom as cg

SRC = "sch/pads/gf180mcuD/pcell/gf180mcu_sdram_chip_top.gds"
DST = sys.argv[1] if len(sys.argv) > 1 else "/tmp/chiptop_base.gds"
TOP = "gf180mcu_sdram_chip_top"
KEEP = ("gf180_pad_tile", "sdram_phy_core", "gf180mcu_as_sc_mcu7t3v3__inv_2")

ly = pya.Layout()
ly.read(SRC)
top = ly.cell(TOP)

# drop all direct shapes in the top cell
for li in list(ly.layer_indexes()):
    top.shapes(li).clear()

# drop all instances except the keep set
drop = []
for inst in top.each_inst():
    nm = ly.cell(inst.cell_index).name.split("$")[0]
    if nm not in KEEP:
        drop.append(inst)
for inst in drop:
    inst.delete()

# strip dummy fill (datatype 4) throughout the pad tile hierarchy
DUMMY = set()
for li in range(ly.layers()):
    inf = ly.get_info(li)
    if inf.datatype == 4 and inf.layer in (22, 30, 34, 36, 42, 46, 81, 53):
        DUMMY.add(li)


def strip_tree(cell):
    for li in DUMMY:
        cell.shapes(li).clear()
    for inst in cell.each_inst():
        strip_tree(ly.cell(inst.cell_index))


for inst in top.each_inst():
    nm = ly.cell(inst.cell_index).name.split("$")[0]
    if nm == "gf180_pad_tile":
        strip_tree(ly.cell(inst.cell_index))

# retarget the dq_oe inverter to the chip_geom placement, replacing the
# bare library inverter with the custom dqoe_inv_tap cluster cell.
#
# DF.13_LV context: library standard cells carry no well tap (they rely
# on abutted taps in rows); the isolated inverter can never satisfy the
# 20 um nwell-tap rule.  The cluster appends the library tap_2 cell at
# +3.0 um horizontal shift: the tap nwell x[2.57,4.55] overlaps the
# inverter nwell xmax 2.67 by 0.10 um, merging into ONE nwell with the
# n+ tap inside it (1.26 um from the inverter PMOS comp).  Rail gaps are
# bridged with two Metal1 strips x[2.24,3.00] on the VSS/VDD rail rows.
# Validated standalone against the full comp deck: 0 violations
# (2026-11-29, /tmp/dqoe_inv_tap_test.lyrdb).
inv_dbu = int(1.0 / ly.dbu)  # dbu units per um (1000)
LIB_GDS = ("/home/yanlu/.ciel/ciel/gf180mcu/versions/"
           "792ef67037d74c8c51811eab3ce23cf793491296/gf180mcuD/libs.ref/"
           "gf180mcu_as_sc_mcu7t3v3/gds/gf180mcu_as_sc_mcu7t3v3.gds")
lib = pya.Layout()
lib.read(LIB_GDS)
tap_src = lib.cell("gf180mcu_as_sc_mcu7t3v3__tap_2")
assert tap_src is not None, "library tap_2 missing"

inv_cell = ly.cell("gf180mcu_as_sc_mcu7t3v3__inv_2")
assert inv_cell is not None
clu = ly.create_cell("dqoe_inv_tap")

def copy_shapes(src_cell, src_layout, dx_um, dy_um):
    """Copy every shape of src_cell into the cluster at a um offset."""
    shift = pya.Trans(pya.Point(int(round(dx_um * inv_dbu)),
                                int(round(dy_um * inv_dbu))))
    for li in range(src_layout.layers()):
        inf = src_layout.get_info(li)
        if inf.layer == 0 and inf.datatype == 0:
            continue
        tli = ly.layer(inf.layer, inf.datatype)
        for sh in src_cell.shapes(li).each():
            if sh.is_box():
                clu.shapes(tli).insert(sh.box.transformed(shift))
            elif sh.is_polygon():
                clu.shapes(tli).insert(sh.polygon.transformed(shift))
            elif sh.is_path():
                clu.shapes(tli).insert(sh.path.transformed(shift))
            elif sh.is_text():
                t = sh.text
                clu.shapes(tli).insert(pya.Text(t.string, t.trans * shift))

copy_shapes(inv_cell, ly, 0.0, 0.0)
copy_shapes(tap_src, lib, 3.0, 0.0)
m1i = ly.layer(34, 0)
for y0, y1 in ((-0.30, 0.30), (3.62, 4.22)):
    clu.shapes(m1i).insert(pya.Box(int(round(2.24 * inv_dbu)),
                                   int(round(y0 * inv_dbu)),
                                   int(round(3.00 * inv_dbu)),
                                   int(round(y1 * inv_dbu))))

nfix = 0
for inst in top.each_inst():
    nm = ly.cell(inst.cell_index).name.split("$")[0]
    if nm == "gf180mcu_as_sc_mcu7t3v3__inv_2":
        inst.cell_inst = pya.CellInstArray(
            clu.cell_index(),
            pya.Trans(pya.Point(int(round(cg.INV_X * inv_dbu)),
                                int(round(cg.INV_Y * inv_dbu)))))
        nfix += 1
assert nfix == 1, "inverter instance not found"

# prune now-unused cells (VIA arrays etc.) but keep the hierarchy of keeps
ly.cleanup()

ly.write(DST)

# verify
ly2 = pya.Layout()
ly2.read(DST)
t2 = ly2.cell(TOP)
nshapes = sum(1 for li in ly2.layer_indexes() for _ in t2.shapes(li).each())
insts = {}
for inst in t2.each_inst():
    nm = ly2.cell(inst.cell_index).name.split("$")[0]
    insts[nm] = insts.get(nm, 0) + 1
print("base GDS:", DST)
print("direct shapes:", nshapes, "(expect 0)")
print("instances:", insts, "(expect 30 tiles + core + inv)")
assert nshapes == 0
assert insts.get("gf180_pad_tile") == 30
assert insts.get("sdram_phy_core") == 1
assert insts.get("dqoe_inv_tap") == 1
# no dummy datatype shapes left in the tile hierarchy
ndum = 0
for inst in t2.each_inst():
    nm = ly2.cell(inst.cell_index).name.split("$")[0]
    if nm != "gf180_pad_tile":
        continue
    for li in ly2.layer_indexes():
        inf = ly2.get_info(li)
        if inf.datatype == 4:
            for _ in ly2.cell(inst.cell_index).shapes(li).each():
                ndum += 1
print("tile-master dummy shapes:", ndum, "(expect 0)")
assert ndum == 0
print("PASS")
