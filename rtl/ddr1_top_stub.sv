// SPDX-License-Identifier: Apache-2.0
// Blackbox port declaration for the hardened ddr1_top core.
//
// Matches the hardened core in flow/runs/ihp130-ddr1_top-v2/final/
// (7-bit DQS tap bus, read_capture_busy gate).  The real implementation is
// the hardened stdcell netlist; this stub lets chip-top scaffolds elaborate
// without pulling the full core netlist/RTL.
`default_nettype none
(* blackbox *)
module ddr1_top #(
    parameter integer TRAIN_ENABLE = 0,
    parameter integer TAP_BITS = 7,
    parameter [22:0] TRAIN_ADDR = 23'h7fffff,
    parameter integer DQS_TAP_CODE = 9
) (
    input  wire        sys_clk, ck, ck90, rst,
    input  wire [0:0]  dqs_capture,
    output wire        init_done, read_error, dfi_error,
    output wire        phy_ready, train_busy, train_failed,
    input  wire [0:0]  dqs_tap_ready,
    output wire        read_capture_busy,
    output wire [0:0]  dqs_tap_valid,
    output wire [TAP_BITS-1:0] dqs_tap_value,
    input  wire        cmd_valid, cmd_we,
    input  wire [22:0] cmd_addr,
    output wire        cmd_ready,
    input  wire [31:0] w_data,
    input  wire [3:0]  w_we,
    output wire        w_ready,
    output wire        r_valid,
    output wire [31:0] r_data,
    output wire        pad_ck, pad_ck_n,
    output wire [12:0] a,
    output wire [1:0]  ba,
    output wire        cke, cs_n, ras_n, cas_n, we_n,
    input  wire [7:0]  dq_i,
    output wire [7:0]  dq_o,
    output wire        dq_oe, dm, dqs_o, dqs_oe
);
endmodule
`default_nettype wire
