// SPDX-License-Identifier: Apache-2.0
// Blackbox view of the hardened IHP130 DQS delay macro.
//
// Port list matches flow/ihp130_chiptop_build/macro/dqs_line_macro.lef:
//   CLK_IN, DQS_CAPTURE, SEL[6:0], VPWR, VGND.
// VPWR/VGND are physical LEF pins; the chip-top PDN connects them and the
// RTL consumer leaves them unconnected (same convention as ddr1_top).
//
// The real implementation is the hardened macro GDS/LEF; there is no RTL
// body here so synthesis/linking treats the instance as a macro block.
`default_nettype none
(* blackbox *)
module dqs_line_macro (
    input  wire       CLK_IN,
    output wire       DQS_CAPTURE,
    input  wire [6:0] SEL,
    inout  wire       VPWR,
    inout  wire       VGND
);
endmodule
`default_nettype wire
