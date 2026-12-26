# IHP130 DDR1 chip-assembly PDN physical stitching + check_power_grid.
# Builds the four power nets in the ODB from:
#   * the authoritative pad-ring top-level power metal / via stacks
#     (results/ihp130/padring-gds-20261225/ihp130_padring.gds, via
#     emit_ring_power.py -> ring_power_shapes.json -> pdn_geom.tcl),
#   * core <-> ring TM2 rail straps (TopMetal1 + TopVia2 arrays),
#   * DQS macro <-> ring TM2 rail straps,
#   * corner pad straps (Metal5 / TopMetal1),
#   * dq/tx OE / PU_OK / VREF tie straps to the pad's VDDIO net,
#   * ODB-only models of the pad-macro internal power connections
#     (aux-pad M5 pin -> ring M5 local strap; signal-pad VDDIO/VSSIO
#     M5 pin -> ring TM2 strap stack).
set PDK /home/yanlu/.ciel/ciel/ihp-sg13/versions/89d42ee6d2fd9b50b86a1aada6fee6673c3e6008/ihp-sg13g2
set ROOT /home/yanlu/ddr-phy
read_lef $PDK/libs.ref/sg13g2_stdcell/lef/sg13g2_tech.lef
read_lef $PDK/libs.ref/sg13g2_stdcell/lef/sg13g2_stdcell.lef
read_lef $ROOT/flow/ihp130_chiptop_build/macro/ddr1_top_abstract.lef
read_lef $ROOT/flow/ihp130_chiptop_build/macro/dqs_line_macro.lef
foreach f {ihp130_sstl2_dq ihp130_sstl2_tx ihp130_pad_vddio ihp130_pad_vssio ihp130_pad_vdd ihp130_pad_vss ihp130_pad_vref ihp130_pad_corner} {
    read_lef $ROOT/flow/ihp130_chiptop_build/macro/$f.lef
}
read_db $ROOT/results/ihp130/chipasm-20261226/chipasm_detailed_route.odb
source $ROOT/flow/ihp130_chiptop_build/pdn_geom.tcl

set block [ord::get_db_block]
set tech [ord::get_db_tech]
foreach n [$block getNets] {
    set name [$n getName]
    if {$name eq "vdd" || $name eq "vddio"} {
        $n setSigType POWER
        $n setSpecial
    } elseif {$name eq "vss" || $name eq "vssio"} {
        $n setSigType GROUND
        $n setSpecial
    }
}
set layers {}
foreach l {Metal5 TopMetal1 TopMetal2} {
    lappend layers $l [$tech findLayer $l]
}
set vias {}
foreach v {TopVia1EWNS TopVia2EWNS} {
    lappend vias $v [$tech findVia $v]
}
proc get_layer {name} {
    global layers
    foreach {n obj} $layers { if {$n eq $name} { return $obj } }
    error "unknown layer $name"
}
proc get_via {name} {
    global vias
    foreach {n obj} $vias { if {$n eq $name} { return $obj } }
    error "unknown via $name"
}

set nmade 0
foreach section {RING STRAP MODEL} {
    for {set i 0} {$i < 4} {incr i} {
        set net [lindex {vdd vss vddio vssio} $i]
        set n [lindex {VDD VSS VDDIO VSSIO} $i]
        set mkey [format {PDN_%s_M(%s)} $section $n]
        set vkey [format {PDN_%s_V(%s)} $section $n]
        if {![info exists $mkey]} { continue }
        set netobj [$block findNet $net]
        if {$netobj eq "NULL"} { error "no net $net" }
        set sw [odb::dbSWire_create $netobj ROUTED]
        foreach item [set $mkey] {
            set lname [lindex $item 0]
            set x1 [lindex $item 1]
            set y1 [lindex $item 2]
            set x2 [lindex $item 3]
            set y2 [lindex $item 4]
            odb::dbSBox_create $sw [get_layer $lname] $x1 $y1 $x2 $y2 STRIPE
            incr nmade
        }
        if {[info exists $vkey]} {
            foreach item [set $vkey] {
                set vname [lindex $item 0]
                set x [lindex $item 1]
                set y [lindex $item 2]
                odb::dbSBox_create $sw [get_via $vname] $x $y STRIPE
                incr nmade
            }
        }
        puts "PDN $section $net: sWire shapes added"
    }
}
puts "PDN total sBoxes created: $nmade"
write_db $ROOT/results/ihp130/chipasm-20261226/chipasm_pdn.odb
write_def $ROOT/results/ihp130/chipasm-20261226/chipasm_pdn.def

puts "CHECK_START"
foreach net {vdd vss vddio vssio} {
    puts "=== check_power_grid $net ==="
    if {[catch {check_power_grid -net $net -dont_require_terminals -error_file $ROOT/results/ihp130/chipasm-20261226/chipasm_psn_$net.rpt} msg]} {
        puts "PSM_FAIL $net: $msg"
    } else {
        puts "PSM_OK $net"
    }
}
puts "CHECK_DONE"
