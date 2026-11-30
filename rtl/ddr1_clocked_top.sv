// SPDX-License-Identifier: Apache-2.0
// DDR1 x8 chip-level top: upstream adpll_gen DDR1_CLOCK_TOP clock chain
// integrated with the IHP130 pad-boundary PHY (ddr1_ihp130_io).
//
// Phase A / Phase B usage (docs/ADPLL_DDR1_REQUIREMENTS.md section 0):
//   * Phase A (default, first silicon): BYPASS=1 committed during RST, the
//     board supplies EXT_CK/EXT_CK90/EXT_SYS_CLK; the PLL may be absent or
//     unlocked.  PHY_LOCKED is then the bypass-lock debounce of the EXT
//     clock presence, PLL-independent.
//   * Phase B: BYPASS=0 committed during RST; clocks come from MCK_IN
//     (300 MHz ADPLL integer path) through DDR1_CLK_DE3 + DDR1_CK90_DLL.
//     BLOCKED upstream: the ADPLL control loop does not hold persistent
//     lock at the DDR1 operating point (docs/ADPLL_DDR1_FCW3_CLOSURE_20261130.md).
//
// Clock-loss semantics.  DDR1_CLOCK_TOP fails closed: any loss drops all
// three output clocks LOW and sets sticky ERR.  The digital core runs on
// those clocks, so a frozen clock means frozen logic — in-circuit recovery
// is impossible; the only recovery path is the external RST (which is also
// what clears ERR).  Integration policy:
//   * rst_core = rst | CLK_ERR  — on a sticky clock-chain error the core is
//     forced into reset immediately, so no state machine can strand a
//     half-finished burst at the pins.  This reset edge is asynchronous and
//     fires even though the core clocks are stopped (all ddr1_* resets are
//     async).
//   * phy_ready is gated with PHY_LOCKED so the native interface never
//     accepts or advertises completion while the clock chain is down.
//   * PHY_LOCKED loss WITHOUT ERR (Phase A: EXT clock never started or
//     stopped without an error condition) freezes the core in place.  Data
//     in flight is lost; treat as fatal at system level.
//
// NOTE: DDR1_CLOCK_TOP.RST must NOT include CLK_ERR — ERR is sticky until
// RST inside the clock top; OR-ing it back would create a clear/set
// oscillation.  Only the core sees rst_core.
`default_nettype none
module ddr1_clocked_top #(
    parameter integer TRAIN_ENABLE = 0,
    parameter integer TAP_BITS = 7,
    parameter [22:0] TRAIN_ADDR = 23'h7fffff,
    parameter integer PAD_TX_PS = 1300,
    parameter integer PAD_RX_PS = 1300,
    parameter integer PAD_OE_PS = 1500,
    parameter integer DQS_TAP_CODE = 9,
    parameter integer DQS_LINE_CELL_PS = 63,
    parameter integer DQS_LINE_IMPL = 0,
    parameter integer DQ_TX_PS = -1,
    parameter integer DQ_RX_PS = -1,
    parameter integer DQ_OE_PS = -1,
    parameter integer DQS_TX_PS = -1,
    parameter integer DQS_RX_PS = -1,
    parameter integer DQS_OE_PS = -1,
    // Clock-chain configuration (upstream DDR1_CLOCK_TOP parameters).
    // NOTE: upstream also declares BYPASS_EN but never uses it — the bypass
    // mux exists unconditionally — so it is not re-exposed here.
    parameter integer LOCK_DBC_CY   = 8,
    parameter integer CK90_MON_N    = 3,
    parameter integer TRIM_STRAP_EN = 0
) (
    // Clock-chain control.  BYPASS is committed only while rst is asserted.
    input  wire        mck_in,        // 300 MHz master (Phase B; may idle in Phase A)
    input  wire        pll_locked,    // upstream ADPLL lock status (Phase B)
    input  wire        ext_ck, ext_ck90, ext_sys_clk,
    input  wire        bypass,
    input  wire [1:0]  trim_sel,      // corner strap: 0=TT, 1=SS, 2=FF
    input  wire        rst,           // async reset, active high (system + chain)
    output wire        phy_locked,    // clock chain outputs valid
    output wire        clk_err,       // sticky clock-chain error (clears on rst only)
    output wire [15:0] clk_dbg,

    // Status
    output wire        init_done, read_error, dfi_error,
    output wire        phy_ready, train_busy, train_failed,
    output wire [0:0]  dqs_tap_valid,
    output wire [TAP_BITS-1:0] dqs_tap_value,

    // Native port
    input  wire        cmd_valid, cmd_we,
    input  wire [22:0] cmd_addr,
    output wire        cmd_ready,
    input  wire [31:0] w_data,
    input  wire [3:0]  w_we,
    output wire        w_ready,
    output wire        r_valid,
    output wire [31:0] r_data,

    // IHP130 pad boundary
    inout  wire [7:0]  PAD_DQ,
    inout  wire        PAD_DQS,
    output wire        PAD_DM,
    output wire        PAD_CK,
    output wire        PAD_CK_N,
    output wire [12:0] PAD_A,
    output wire [1:0]  PAD_BA,
    output wire        PAD_CKE,
    output wire        PAD_CS_N,
    output wire        PAD_RAS_N,
    output wire        PAD_CAS_N,
    output wire        PAD_WE_N,
    input  wire        VREF,
    input  wire        PU_OK,
    output wire        DQ_OE,
    output wire        DQS_OE,
    output wire        PAD_DQS_OE
);
    wire ck_phy, ck_phy_n, ck90_phy, sys_clk_i;
    wire io_phy_ready;
    wire rst_core = rst | clk_err;

    DDR1_CLOCK_TOP #(
        .USE_DLL90(1),
        .LOCK_DBC_CY(LOCK_DBC_CY), .CK90_MON_N(CK90_MON_N),
        .TRIM_STRAP_EN(TRIM_STRAP_EN)
    ) u_clock_top (
        .MCK_IN(mck_in), .PLL_LOCKED(pll_locked), .RST(rst),
        .EXT_CK(ext_ck), .EXT_CK90(ext_ck90), .EXT_SYS_CLK(ext_sys_clk),
        .BYPASS(bypass), .TRIM_SEL(trim_sel),
        .CK_PHY(ck_phy), .CK_PHY_N(ck_phy_n), .CK90_PHY(ck90_phy),
        .SYS_CLK(sys_clk_i),
        .PHY_LOCKED(phy_locked), .ERR(clk_err), .DBG(clk_dbg)
    );

    ddr1_ihp130_io #(
        .TRAIN_ENABLE(TRAIN_ENABLE), .TAP_BITS(TAP_BITS), .TRAIN_ADDR(TRAIN_ADDR),
        .PAD_TX_PS(PAD_TX_PS), .PAD_RX_PS(PAD_RX_PS), .PAD_OE_PS(PAD_OE_PS),
        .DQS_TAP_CODE(DQS_TAP_CODE), .DQS_LINE_CELL_PS(DQS_LINE_CELL_PS),
        .DQS_LINE_IMPL(DQS_LINE_IMPL),
        .DQ_TX_PS(DQ_TX_PS), .DQ_RX_PS(DQ_RX_PS), .DQ_OE_PS(DQ_OE_PS),
        .DQS_TX_PS(DQS_TX_PS), .DQS_RX_PS(DQS_RX_PS), .DQS_OE_PS(DQS_OE_PS)
    ) u_io (
        .sys_clk(sys_clk_i), .ck(ck_phy), .ck90(ck90_phy), .rst(rst_core),
        .init_done(init_done), .read_error(read_error), .dfi_error(dfi_error),
        .phy_ready(io_phy_ready), .train_busy(train_busy), .train_failed(train_failed),
        .dqs_tap_ready(1'b0),
        .dqs_tap_valid(dqs_tap_valid), .dqs_tap_value(dqs_tap_value),
        .cmd_valid(cmd_valid), .cmd_we(cmd_we), .cmd_addr(cmd_addr),
        .cmd_ready(cmd_ready), .w_data(w_data), .w_we(w_we),
        .w_ready(w_ready), .r_valid(r_valid), .r_data(r_data),
        .PAD_DQ(PAD_DQ), .PAD_DQS(PAD_DQS), .PAD_DM(PAD_DM),
        .PAD_CK(PAD_CK), .PAD_CK_N(PAD_CK_N),
        .PAD_A(PAD_A), .PAD_BA(PAD_BA), .PAD_CKE(PAD_CKE), .PAD_CS_N(PAD_CS_N),
        .PAD_RAS_N(PAD_RAS_N), .PAD_CAS_N(PAD_CAS_N), .PAD_WE_N(PAD_WE_N),
        .VREF(VREF), .PU_OK(PU_OK),
        .DQ_OE(DQ_OE), .DQS_OE(DQS_OE), .PAD_DQS_OE(PAD_DQS_OE)
    );

    // The native interface is only open while the clock chain is valid.
    // io_phy_ready already gates cmd_ready/w_ready/r_valid inside ddr1_top;
    // this gate covers the externally visible ready/valid pair.
    assign phy_ready = io_phy_ready & phy_locked;
endmodule
`default_nettype wire
