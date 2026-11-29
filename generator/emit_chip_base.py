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

# retarget the dq_oe inverter to the chip_geom placement
inv_dbu = int(1.0 / ly.dbu)  # dbu units per um (1000)
nfix = 0
for inst in top.each_inst():
    nm = ly.cell(inst.cell_index).name.split("$")[0]
    if nm == "gf180mcu_as_sc_mcu7t3v3__inv_2":
        inst.trans = pya.Trans(pya.Point(int(round(cg.INV_X * inv_dbu)),
                                         int(round(cg.INV_Y * inv_dbu))))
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
assert insts.get("gf180mcu_as_sc_mcu7t3v3__inv_2") == 1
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
