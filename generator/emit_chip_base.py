#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Assemble the placement-only chip-top base GDS.

Takes the signed-off chip GDS, strips every direct top-level shape
(old OpenROAD signal routing, power mesh, fill, pin texts) and every
VIA array instance, keeping exactly the 30 pad tiles + core macro +
dq_oe inverter.  The deterministic router then draws signal wiring on
this clean canvas, and the merge pass draws the power overlay from
chip_geom.overlay_boxes().
"""
import sys
import pya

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
print("PASS")
