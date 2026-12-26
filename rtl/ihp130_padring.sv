// SPDX-License-Identifier: Apache-2.0
// Blackbox view of the 1680 um IHP130 DDR1 pad ring.
//
// Source GDS: results/ihp130/padring-gds-20261225/ihp130_padring.gds
// (die 1680 x 1680 um, 32 signal + 16 power pads + 4 corner cells, 10 um
// TM2 power/ground frames; VSS/VSSIO share the p-substrate).
//
// The port list is the ring GDS top-level port list from
// results/ihp130/padring-gds-20261225/ring_layout_meta.json.  PAD_xx names
// follow the rebalanced QFN48 pin numbering (reports/ddr1/
// qfn48_pinout_rebalanced.csv); the net name of each PAD_xx is in the
// pinout table.  VDDIO/VSSIO/VDD/VSS/VREF are the four ring rails plus the
// board-reference pad.
//
// This is an integration stub, not synthesizable logic: the real ring is
// the hardened pad-ring GDS.  Synthesis/linking should treat it as a macro
// block.
`default_nettype none
(* blackbox *)
module ihp130_padring (
    inout wire        VDDIO,
    inout wire        VSSIO,
    inout wire        VDD,
    inout wire        VSS,
    inout wire        VREF,
    inout wire        PAD_02,
    inout wire        PAD_03,
    inout wire        PAD_04,
    inout wire        PAD_06,
    inout wire        PAD_07,
    inout wire        PAD_09,
    inout wire        PAD_11,
    inout wire        PAD_12,
    inout wire        PAD_14,
    inout wire        PAD_15,
    inout wire        PAD_16,
    inout wire        PAD_18,
    inout wire        PAD_19,
    inout wire        PAD_21,
    inout wire        PAD_23,
    inout wire        PAD_24,
    inout wire        PAD_26,
    inout wire        PAD_27,
    inout wire        PAD_28,
    inout wire        PAD_30,
    inout wire        PAD_31,
    inout wire        PAD_33,
    inout wire        PAD_35,
    inout wire        PAD_36,
    inout wire        PAD_38,
    inout wire        PAD_39,
    inout wire        PAD_40,
    inout wire        PAD_42,
    inout wire        PAD_43,
    inout wire        PAD_45,
    inout wire        PAD_47,
    inout wire        PAD_48
);
endmodule
`default_nettype wire
