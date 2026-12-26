# IHP130 DDR1 chip-assembly detailed route + antenna check (structural pass).
set PDK /home/yanlu/.ciel/ciel/ihp-sg13/versions/89d42ee6d2fd9b50b86a1aada6fee6673c3e6008/ihp-sg13g2
set ROOT /home/yanlu/ddr-phy
read_lef $PDK/libs.ref/sg13g2_stdcell/lef/sg13g2_tech.lef
read_lef $PDK/libs.ref/sg13g2_stdcell/lef/sg13g2_stdcell.lef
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
make_rows -core_area {300.0 300.0 1380.0 1380.0} -site CoreSite
# Ring top-level power metal is not in the ODB; add it as routing
# obstructions so signal routes never short ring power geometry.
source $ROOT/flow/ihp130_chiptop_build/ring_obstructions.tcl
set_routing_layers -signal Metal1-Metal5 -clock Metal1-Metal5
set_macro_extension 2
set_thread_count 4
global_route -congestion_iterations 30 -allow_congestion -verbose
repair_antennas sg13g2_antennanp -iterations 4 -diode_only -ratio_margin 10
 detailed_route -droute_end_iter 64 -or_seed 42 -verbose 1 -output_drc $ROOT/results/ihp130/chipasm-20261226/chipasm_drc.rpt
write_def $ROOT/results/ihp130/chipasm-20261226/chipasm_detailed_route.def
write_db $ROOT/results/ihp130/chipasm-20261226/chipasm_detailed_route.odb
puts "ANTENNA_START"
check_antennas -verbose -report_file $ROOT/results/ihp130/chipasm-20261226/chipasm_antenna.rpt
puts "ANTENNA_DONE"
