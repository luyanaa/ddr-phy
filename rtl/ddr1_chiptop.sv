// SPDX-License-Identifier: Apache-2.0
// Structural IHP130 DDR1 chip-top scaffold.
//
// This is the integration skeleton for the hardened digital core
// (`ddr1_top`, hardened as `flow/runs/ihp130-ddr1_top-v2/final/`) inside the
// 1680 um IHP130 pad ring
// (`results/ihp130/padring-gds-20261225/ihp130_padring.gds`, 52 cells:
// 32 signal + 16 power + 4 corner).
//
// What this file is and is not:
//   * It is a structural/elaboration scaffold: the ring and the DQS delay
//     macro are referenced as hard-macro blocks (`ihp130_padring`,
//     `dqs_line_macro`), and the real IO wrapper is instantiated once.
//   * It is not a PnR/PDN/EMIR/GLS signoff; it does not claim physical
//     connectivity of the ring to the core beyond the port-name mapping.
//   * The ring GDS already DRC/LVS-clears standalone; this scaffold only
//     maps the ring's top-level PAD_xx ports to the wrapper's named pad
//     nets.  A later pass must route the wrapper pad models / real pad
//     macros to the ring core-side signal pins.
//
// Port mapping (rebalanced QFN48 pinout, reports/ddr1/
// qfn48_pinout_rebalanced.csv):
//   DQ0..DQ7  -> PAD_39/40/42/43/27/28/30/31
//   DQS       -> PAD_45, DM -> PAD_33
//   CK/CK#    -> PAD_06/PAD_07
//   CKE/CS#/RAS#/CAS#/WE# -> PAD_11/02/03/04/09
//   A0..A12   -> PAD_12/14/15/16/18/19/21/23/24/26/35/36/38
//   BA0/BA1   -> PAD_47/PAD_48
//   VREF      -> ring VREF port (N pin 46)
//   VDDIO/VSSIO/VDD/VSS -> the four ring rails
`default_nettype none
module ddr1_chiptop (
    input  wire        sys_clk, ck, ck90, rst,
    output wire        init_done, read_error, dfi_error,
    output wire        phy_ready, train_busy, train_failed,
    input  wire [0:0]  dqs_tap_ready,
    output wire [0:0]  dqs_tap_valid,
    output wire [6:0]  dqs_tap_value,

    input  wire        cmd_valid, cmd_we,
    input  wire [22:0] cmd_addr,
    output wire        cmd_ready,
    input  wire [31:0] w_data,
    input  wire [3:0]  w_we,
    output wire        w_ready,
    output wire        r_valid,
    output wire [31:0] r_data,

    // Ring / board boundary.  The ring macro owns the physical pads; the
    // wrapper's behavioral pad models are the co-simulation boundary and
    // are not yet replaced by real pad macros.
    inout  wire        VDDIO, VSSIO, VDD, VSS, VREF,
    inout  wire [7:0]  PAD_DQ,
    inout  wire        PAD_DQS,
    inout  wire        PAD_DM,
    inout  wire        PAD_CK,
    inout  wire        PAD_CK_N,
    inout  wire [12:0] PAD_A,
    inout  wire [1:0]  PAD_BA,
    inout  wire        PAD_CKE,
    inout  wire        PAD_CS_N,
    inout  wire        PAD_RAS_N,
    inout  wire        PAD_CAS_N,
    inout  wire        PAD_WE_N,
    input  wire        PU_OK,
    output wire        DQ_OE,
    output wire        DQS_OE,
    output wire        PAD_DQS_OE
);

    // Hard pad ring: 1680 um, 52 cells, DRC/LVS clean standalone.
    ihp130_padring u_ring (
        .VDDIO(VDDIO), .VSSIO(VSSIO), .VDD(VDD), .VSS(VSS), .VREF(VREF),
        .PAD_02(PAD_CS_N),
        .PAD_03(PAD_RAS_N),
        .PAD_04(PAD_CAS_N),
        .PAD_06(PAD_CK),
        .PAD_07(PAD_CK_N),
        .PAD_09(PAD_WE_N),
        .PAD_11(PAD_CKE),
        .PAD_12(PAD_A[0]),
        .PAD_14(PAD_A[1]),
        .PAD_15(PAD_A[2]),
        .PAD_16(PAD_A[3]),
        .PAD_18(PAD_A[4]),
        .PAD_19(PAD_A[5]),
        .PAD_21(PAD_A[6]),
        .PAD_23(PAD_A[7]),
        .PAD_24(PAD_A[8]),
        .PAD_26(PAD_A[9]),
        .PAD_27(PAD_DQ[4]),
        .PAD_28(PAD_DQ[5]),
        .PAD_30(PAD_DQ[6]),
        .PAD_31(PAD_DQ[7]),
        .PAD_33(PAD_DM),
        .PAD_35(PAD_A[10]),
        .PAD_36(PAD_A[11]),
        .PAD_38(PAD_A[12]),
        .PAD_39(PAD_DQ[0]),
        .PAD_40(PAD_DQ[1]),
        .PAD_42(PAD_DQ[2]),
        .PAD_43(PAD_DQ[3]),
        .PAD_45(PAD_DQS),
        .PAD_47(PAD_BA[0]),
        .PAD_48(PAD_BA[1])
    );

    // Real IO wrapper: hardened core + DQS delay macro (inside the wrapper)
    // + behavioral pad boundary.  One x8 lane = one DQS delay macro.
    ddr1_ihp130_io #(
        .TRAIN_ENABLE(0),
        .TAP_BITS(7),
        .TRAIN_ADDR(23'h7fffff),
        .DQS_TAP_CODE(9)
    ) u_io (
        .sys_clk(sys_clk), .ck(ck), .ck90(ck90), .rst(rst),
        .init_done(init_done), .read_error(read_error), .dfi_error(dfi_error),
        .phy_ready(phy_ready), .train_busy(train_busy), .train_failed(train_failed),
        .dqs_tap_ready(dqs_tap_ready),
        .dqs_tap_valid(dqs_tap_valid),
        .dqs_tap_value(dqs_tap_value),
        .cmd_valid(cmd_valid), .cmd_we(cmd_we), .cmd_addr(cmd_addr),
        .cmd_ready(cmd_ready),
        .w_data(w_data), .w_we(w_we), .w_ready(w_ready),
        .r_valid(r_valid), .r_data(r_data),
        .PAD_DQ(PAD_DQ),
        .PAD_DQS(PAD_DQS),
        .PAD_DM(PAD_DM),
        .PAD_CK(PAD_CK),
        .PAD_CK_N(PAD_CK_N),
        .PAD_A(PAD_A),
        .PAD_BA(PAD_BA),
        .PAD_CKE(PAD_CKE),
        .PAD_CS_N(PAD_CS_N),
        .PAD_RAS_N(PAD_RAS_N),
        .PAD_CAS_N(PAD_CAS_N),
        .PAD_WE_N(PAD_WE_N),
        .VREF(VREF),
        .PU_OK(PU_OK),
        .DQ_OE(DQ_OE),
        .DQS_OE(DQS_OE),
        .PAD_DQS_OE(PAD_DQS_OE)
    );
endmodule
`default_nettype wire
