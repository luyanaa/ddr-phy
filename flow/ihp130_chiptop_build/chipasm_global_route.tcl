# IHP130 DDR1 chip-assembly global route (structural pass).
# Reads the abstract core LEF + pad/macro LEFs, links the assembly netlist,
# applies the floorplan draft placement, marks power nets special, and runs
# global_route with congestion allowance.  This is NOT a detailed-route /
# DRC signoff.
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
set_routing_layers -signal Metal1-TopMetal2 -clock Metal1-TopMetal2
set_macro_extension 2
set_thread_count 4
puts "GRT_START"
global_route -congestion_iterations 30 -allow_congestion -verbose
puts "GRT_DONE"
write_def $ROOT/results/ihp130/chipasm-20261226/chipasm_global_route.def
write_db $ROOT/results/ihp130/chipasm-20261226/chipasm_global_route.odb
puts "CONNECTIVITY_START"
foreach n [$block getNets] {
    set name [$n getName]
    set core 0
    set pad 0
    set macro 0
    foreach it [$n getITerms] {
        set inst [$it getInst]
        set master [[$inst getMaster] getName]
        if { $master eq "ddr1_top" } { incr core }
        if { [string match "ihp130_*" $master] } { incr pad }
        if { $master eq "dqs_line_macro" } { incr macro }
    }
    if { $core > 0 || $pad > 0 || $macro > 0 } {
        puts "NET $name core=$core pad=$pad macro=$macro"
    }
}
puts "CONNECTIVITY_DONE"
