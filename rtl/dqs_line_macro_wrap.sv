// SPDX-License-Identifier: Apache-2.0
// IHP130 DQS receive delay-line macro wrapper.
//
// Port list matches the ring macro LEF (flow/ihp130_chiptop_build/macro/
// dqs_line_macro.lef): CLK_IN, DQS_CAPTURE, SEL[6:0], VPWR, VGND.
//
// Synthesis / chip-top integration:
//   Instantiates the hardened `dqs_line_macro` block (3 signal pins; its
//   VPWR/VGND are physical LEF pins connected by the top-level PDN).  If the
//   macro Verilog view is generated with power pins, define
//   DQS_LINE_MACRO_POWER_PINS to connect them explicitly.
//
// Functional simulation / phase planning:
//   Compile with -DDQS_LINE_USE_PEX_MODEL and include
//   rtl/dqs_line_macro_pex_model.sv.  The wrapper then selects the PEX-table
//   behavioral model instead of the physical macro; CORNER selects TT/SS/FF.
//   This model is not a timing-signoff model (see its header).
//
// The consumer (read-capture wrapper / chip-top) owns the update-idle gating
// and settle handshake; SEL must only change while the read path is idle.
`default_nettype none
module dqs_line_macro_wrap #(
    // Only used when DQS_LINE_USE_PEX_MODEL is defined: 0=TT, 1=SS, 2=FF.
    parameter integer CORNER = 0
) (
    input  wire       CLK_IN,
    output wire       DQS_CAPTURE,
    input  wire [6:0] SEL,
    inout  wire       VPWR,
    inout  wire       VGND
);
`ifdef DQS_LINE_USE_PEX_MODEL
    dqs_line_macro_pex_model #(.CORNER(CORNER)) u_model (
        .CLK_IN(CLK_IN), .DQS_CAPTURE(DQS_CAPTURE), .SEL(SEL),
        .VPWR(VPWR), .VGND(VGND)
    );
`else
`ifdef DQS_LINE_MACRO_POWER_PINS
    dqs_line_macro u_macro (
        .CLK_IN(CLK_IN), .DQS_CAPTURE(DQS_CAPTURE), .SEL(SEL),
        .VPWR(VPWR), .VGND(VGND)
    );
`else
    dqs_line_macro u_macro (
        .CLK_IN(CLK_IN), .DQS_CAPTURE(DQS_CAPTURE), .SEL(SEL)
    );
`endif
`endif
endmodule
`default_nettype wire
