# IHP130 DDR1 chip-assembly PDN stitching (partial: vdd/vss only).
# The ring rails VDDIO/VSSIO are not geometrically stitched in this pass.
set PDK /home/yanlu/.ciel/ciel/ihp-sg13/versions/89d42ee6d2fd9b50b86a1aada6fee6673c3e6008/ihp-sg13g2
set ROOT /home/yanlu/ddr-phy
read_lef $PDK/libs.ref/sg13g2_stdcell/lef/sg13g2_tech.lef
read_lef $ROOT/flow/ihp130_chiptop_build/macro/ddr1_top_abstract.lef
read_lef $ROOT/flow/ihp130_chiptop_build/macro/dqs_line_macro.lef
foreach f {ihp130_sstl2_dq ihp130_sstl2_tx ihp130_pad_vddio ihp130_pad_vssio ihp130_pad_vdd ihp130_pad_vss ihp130_pad_vref ihp130_pad_corner} {
    read_lef $ROOT/flow/ihp130_chiptop_build/macro/$f.lef
}
read_verilog $ROOT/flow/ihp130_chiptop_build/ddr1_chip_asm_flat.v
link_design ihp130_chiptop_floorplan
read_def -floorplan_initialize $ROOT/flow/ihp130_chiptop_build/chiptop_floorplan_draft.def
set block [ord::get_db_block]
foreach inst [$block getInsts] { $inst setPlacementStatus FIRM }
foreach n [$block getNets] {
    set name [$n getName]
    if { $name eq "vdd" || $name eq "vddio" } {
        $n setSigType POWER
        $n setSpecial
    } elseif { $name eq "vss" || $name eq "vssio" } {
        $n setSigType GROUND
        $n setSpecial
    }
}
make_tracks
set_voltage_domain -name CORE -power vdd -ground vss
define_pdn_grid -name chip_grid -voltage_domain CORE -pins {TopMetal1 TopMetal2}
add_pdn_stripe -grid chip_grid -layer TopMetal1 -width 2 -pitch 100 -offset 20 -spacing 4 -nets {vdd vss}
add_pdn_stripe -grid chip_grid -layer TopMetal2 -width 2 -pitch 100 -offset 20 -spacing 4 -nets {vdd vss}
add_pdn_ring -grid chip_grid -layers {TopMetal1 TopMetal2} -widths {5 5} -spacings {2 2} -core_offsets {5 5} -connect_to_pad_layers Metal5 -nets {vdd vss} -add_connect -allow_out_of_die
pdngen
write_def $ROOT/results/ihp130/chipasm-20261226/chipasm_pdn.def
write_db $ROOT/results/ihp130/chipasm-20261226/chipasm_pdn.odb
