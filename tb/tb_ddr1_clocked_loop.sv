// SPDX-License-Identifier: Apache-2.0
// 1fs precision: the MCK half period for a 100 MHz DDR clock is 1666.67 ps
// (non-integer), and the DE3 output duty inherits the MCK high time exactly.
// Rounding it to integer ps gives a +/-1 ps DQS beat error that trips the
// DRAM model's +/-1 ps write-DQS grid check.
`timescale 1ps/1fs
`include "ddr1_timing.vh"
`default_nettype none
// Clock-chain integration variant of tb_ddr1_ihp130_loop: the PHY clocks
// come from the upstream adpll_gen DDR1_CLOCK_TOP inside ddr1_clocked_top,
// not from testbench ideal sources.
//
// BYPASS_MODE=1 (Phase A): EXT_CK/EXT_CK90/EXT_SYS_CLK are board clocks.
//   The testbench generates them with the same phase relationships the
//   legacy loop regression used (ck90 lags ck by T/4; sys rises aligned
//   to ck rises).  MCK_IN still runs (300 MHz) but the on-chip path is
//   irrelevant; pll_locked may drop without effect.
// BYPASS_MODE=0 (Phase B smoke): clocks come from MCK_IN through
//   DDR1_CLK_DE3 + DDR1_CK90_DLL.  Meaningful only at CK_PS=10000 (the
//   DE3 output is exactly MCK/3); the script gates it accordingly.
//   Behavioral DLL lock, not a silicon signoff.
module tb_ddr1_clocked_loop #(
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
    parameter integer BYPASS_MODE = 1,
    parameter integer PLL_STATIC = 1
);
    localparam integer CK_PS = `DDR1_TCK_PS;
    localparam integer STREAM = 16;
    localparam [22:0] BANK1 = 23'h000100, ROW1 = 23'h000400;

    // ---- clock sources -------------------------------------------------
    // MCK: 300 MHz master (Phase B source; free-runs in Phase A too).
    // Period must be EXACT: the DE3 output duty inherits the MCK high time,
    // and the DRAM model checks write-DQS edges against a uniform half-CK
    // grid at +/-1 ps.  1666.5 ps half period is exactly representable in
    // the 1 ps timescale (no integer truncation); use CK_PS/6 so the duty
    // stays exact at every swept CK period.
    reg mck = 0;
    always #(CK_PS/6.0) mck = ~mck;
    // Board clocks for Phase A: same relationships as the legacy loop TB
    // (ck90 lags ck by T/4, sys rises aligned with ck rises).
    reg ext_ck = 0;
    always #(CK_PS/2) ext_ck = ~ext_ck;
    wire ext_ck90;
    assign #(CK_PS/4) ext_ck90 = ext_ck;
    reg ext_sys = 0;
    always @(posedge ext_ck) ext_sys <= ~ext_sys;

    reg rst = 0;
    reg bypass = 0;
    reg pll_locked = 0;

    // DUT-internal sys clock reference for the native-port protocol.
    wire sys_clk;
    assign sys_clk = dut.sys_clk_i;

    reg cmd_valid = 0, cmd_we = 0;
    reg [22:0] cmd_addr = 0;
    reg [31:0] w_data = 0;
    reg [3:0] w_we = 0;
    wire cmd_ready, w_ready, r_valid;
    wire [31:0] r_data;
    integer offset_ps = 0;
    wire init_done;
    wire phy_locked, clk_err, phy_ready;
    wire [15:0] clk_dbg;

    wire pad_ck, cke, cs_n, ras_n, cas_n, we_n, dm;
    wire [12:0] a;
    wire [1:0] ba;
    wire dq_oe, dqs_o, dqs_oe, pad_dqs_oe, read_error, dfi_error;
    tri [7:0] PAD_DQ;
    tri PAD_DQS;

    ddr1_clocked_top #(
        .TRAIN_ENABLE(0), .PAD_TX_PS(PAD_TX_PS), .PAD_RX_PS(PAD_RX_PS),
        .PAD_OE_PS(PAD_OE_PS), .DQS_TAP_CODE(DQS_TAP_CODE),
        .DQS_LINE_CELL_PS(DQS_LINE_CELL_PS), .DQS_LINE_IMPL(DQS_LINE_IMPL),
        .DQ_TX_PS(DQ_TX_PS), .DQ_RX_PS(DQ_RX_PS), .DQ_OE_PS(DQ_OE_PS),
        .DQS_TX_PS(DQS_TX_PS), .DQS_RX_PS(DQS_RX_PS), .DQS_OE_PS(DQS_OE_PS)
    ) dut (
        .mck_in(mck), .pll_locked(pll_locked), .rst(rst),
        .ext_ck(ext_ck), .ext_ck90(ext_ck90), .ext_sys_clk(ext_sys),
        .bypass(bypass), .trim_sel(2'd0),
        .phy_locked(phy_locked), .clk_err(clk_err), .clk_dbg(clk_dbg),
        .init_done(init_done), .read_error(read_error), .dfi_error(dfi_error),
        .phy_ready(phy_ready),
        .cmd_valid(cmd_valid), .cmd_ready(cmd_ready), .cmd_we(cmd_we), .cmd_addr(cmd_addr),
        .w_ready(w_ready), .w_data(w_data), .w_we(w_we),
        .r_valid(r_valid), .r_data(r_data),
        .PAD_DQ(PAD_DQ), .PAD_DQS(PAD_DQS),
        .PAD_DM(dm), .PAD_CK(pad_ck), .PAD_CK_N(),
        .PAD_A(a), .PAD_BA(ba), .PAD_CKE(cke), .PAD_CS_N(cs_n),
        .PAD_RAS_N(ras_n), .PAD_CAS_N(cas_n), .PAD_WE_N(we_n),
        .VREF(1'b1), .PU_OK(1'b1), .DQ_OE(dq_oe), .DQS_OE(dqs_oe),
        .PAD_DQS_OE(pad_dqs_oe),
        .train_busy(), .train_failed(),
        .dqs_tap_valid(), .dqs_tap_value()
    );

    wire dram_dq_oe, dram_dqs_oe, dram_fault, dram_initialized;
    wire [7:0] dram_fault_code;
    ddr1_device_model dram (
        .ck(pad_ck), .cke(cke), .cs_n(cs_n), .ras_n(ras_n), .cas_n(cas_n),
        .we_n(we_n), .a(a), .ba(ba), .dq(PAD_DQ), .dm(dm), .dqs(PAD_DQS), .read_offset_ps(offset_ps),
        .read_dq_oe(dram_dq_oe), .read_dqs_oe(dram_dqs_oe),
        .fault(dram_fault), .fault_code(dram_fault_code), .initialized(dram_initialized)
    );
    wire timing_fault;
    wire [3:0] timing_fault_code;
    ddr1_timing_checker pin_timing (
        .ck(pad_ck), .cke(cke), .cs_n(cs_n), .ras_n(ras_n), .cas_n(cas_n),
        .we_n(we_n), .ba(ba), .a10(a[10]), .fault(timing_fault), .fault_code(timing_fault_code)
    );
    always @(posedge timing_fault) begin
        #1;
        $fatal(1, "DDR1 pin timing fault code=%0d at %0t", timing_fault_code, $time);
    end
    always @(dq_oe or dqs_oe or dram_dq_oe or dram_dqs_oe) begin
        if ((dq_oe && dram_dq_oe) || (dqs_oe && dram_dqs_oe))
            $fatal(1, "DDR1 host and DRAM outputs overlap at %0t", $time);
    end
    always @(posedge dram_fault) begin
        #1;
        $fatal(1, "DDR1 device fault code=%0d at %0t", dram_fault_code, $time);
    end

    integer pin_writes = 0, pin_reads = 0, pin_refreshes = 0;
    integer adjacent_writes = 0, adjacent_reads = 0;
    time wr_at [0:63];
    time last_read_at = 0;
    always @(posedge pad_ck) begin
        if (!rst && cke && !cs_n) begin
            case ({ras_n, cas_n, we_n})
                3'b100: begin
                    if (pin_writes != 0 && $time - wr_at[pin_writes-1] == `DDR1_SYS_PS)
                        adjacent_writes = adjacent_writes + 1;
                    wr_at[pin_writes] = $time;
                    pin_writes = pin_writes + 1;
                end
                3'b101: begin
                    if (last_read_at != 0 && $time - last_read_at == `DDR1_SYS_PS)
                        adjacent_reads = adjacent_reads + 1;
                    last_read_at = $time;
                    pin_reads = pin_reads + 1;
                end
                3'b001: pin_refreshes = pin_refreshes + 1;
                default: ;
            endcase
        end
    end

    // Independent native-to-pin scoreboard. A matching TX/RX permutation
    // cannot pass: check every actual DQ/DM beat before trusting readback.
    reg [31:0] expected_writes [0:63];
    reg [3:0] expected_wes [0:63];
    integer native_writes = 0, pin_beats = 0;
    reg [3:0] read_due = 0;
    reg expected_valid;
    always @(posedge sys_clk) begin
        if (!rst && init_done === 1'b0 && {cmd_ready, w_ready, r_valid} !== 3'b000)
            $fatal(1, "DDR1 Native interface exposed before initialization at %0t", $time);
        if (init_done) begin
            if (w_ready) begin
                expected_writes[native_writes] = w_data;
                expected_wes[native_writes] = w_we;
                native_writes = native_writes + 1;
            end
            expected_valid = read_due[3];
            read_due = {read_due[2:0], dut.u_io.u_top.dfi_rddata_en[1]};
            #1;
            if (read_error !== 1'b0 || dfi_error !== 1'b0)
                $fatal(1, "PHY fault read=%b DFI=%b at %0t", read_error, dfi_error, $time);
            if (dut.u_io.u_top.dfi_rddata_valid !== {2{expected_valid}})
                $fatal(1, "DFI read deadline expected=%b got=%b at %0t",
                       expected_valid, dut.u_io.u_top.dfi_rddata_valid, $time);
        end
    end

    time dq_changed_at = 0, dqs_sample_at = 0, dqs_enabled_at = 0;
    reg previous_dqs = 1'bz, first_strobe = 0;
    always @(PAD_DQ or dm or dq_oe) begin
        if (dqs_sample_at != 0 && $time - dqs_sample_at < `DDR1_T_DH_PS)
            $fatal(1, "DDR1 write tDH violated at %0t", $time);
        dq_changed_at = $time;
    end
    always @(posedge pad_dqs_oe) begin
        dqs_enabled_at = $time;
        first_strobe = 1;
    end
    always @(negedge pad_dqs_oe) begin
        if (!rst && dqs_sample_at != 0 &&
            (5*($time - dqs_sample_at) < 2*CK_PS || 5*($time - dqs_sample_at) > 3*CK_PS))
            $fatal(1, "DDR1 write postamble at %0t", $time);
    end
    always @(PAD_DQS) begin
        if (pad_dqs_oe && ((previous_dqs === 1'b0 && PAD_DQS === 1'b1) ||
                       (previous_dqs === 1'b1 && PAD_DQS === 1'b0))) begin
            if (first_strobe && ($time - dqs_enabled_at < CK_PS/4))
                $fatal(1, "DDR1 write preamble at %0t", $time);
            first_strobe = 0;
            if (pin_beats / 4 >= native_writes || !dq_oe)
                $fatal(1, "extra write beat or missing DQ drive at %0t", $time);
            if ((pin_beats % 4 == 0) && (pin_beats / 4 >= pin_writes ||
                $time - wr_at[pin_beats/4] < 3*CK_PS/4 || $time - wr_at[pin_beats/4] > 5*CK_PS/4))
                $fatal(1, "DDR1 write tDQSS violation at %0t", $time);
            if (PAD_DQ !== expected_writes[pin_beats/4][8*(pin_beats%4) +: 8] ||
                dm !== ~expected_wes[pin_beats/4][pin_beats%4])
                $fatal(1, "write beat %0d incorrect DQ=%h DM=%b", pin_beats, PAD_DQ, dm);
            if ($time - dq_changed_at < `DDR1_T_DS_PS) $fatal(1, "DDR1 write tDS violated at %0t", $time);
            dqs_sample_at = $time;
            pin_beats = pin_beats + 1;
        end
        previous_dqs = PAD_DQS;
    end

    task automatic issue(input wr, input [22:0] word_addr);
        @(negedge sys_clk);
        cmd_valid = 1; cmd_we = wr; cmd_addr = word_addr;
        do @(posedge sys_clk); while (cmd_ready !== 1'b1);
        #1; cmd_valid = 0;
    endtask
    task automatic data_write(input [31:0] value, input [3:0] enables);
        @(negedge sys_clk);
        w_data = value; w_we = enables;
        do @(posedge sys_clk); while (w_ready !== 1'b1);
    endtask
    task automatic expect_read(input [31:0] value);
        do @(posedge sys_clk); while (r_valid !== 1'b1);
        if (r_data !== value) $fatal(1, "native read got=%h expected=%h at %0t", r_data, value, $time);
    endtask
    task automatic write_word(input [22:0] word_addr, input [31:0] value, input [3:0] enables);
        fork
            issue(1, word_addr);
            data_write(value, enables);
        join
    endtask
    task automatic read_word(input [22:0] word_addr, input [31:0] value);
        fork
            issue(0, word_addr);
            expect_read(value);
        join
    endtask
    function automatic [31:0] pattern(input integer index);
        reg [7:0] k;
        begin
            k = 8'(13*index + 3);
            pattern = {k ^ 8'h39, k ^ 8'hc0, ~k, k};
        end
    endfunction

    integer refresh_before, read_corner = 0;
    time t_rel, t_lock;
    initial begin
        if ($value$plusargs("READ_CORNER=%d", read_corner) && (read_corner < -1 || read_corner > 1))
            $fatal(1, "READ_CORNER must be -1, 0 or 1");
        offset_ps = read_corner * `DDR1_T_DQSCK_PS;

        // BYPASS/PLL straps must be stable before the reset edge: the clock
        // chain commits BYPASS only while RST is asserted.
        bypass = BYPASS_MODE[0];
        pll_locked = PLL_STATIC[0];

        #20 rst = 1;
        #100000;   // 100 ns: many EXT/MCK cycles of reset, commit window
        rst = 0; t_rel = $time;

        // ---- clock-chain integration prechecks ----
        // Outputs must still be low well before the lock debounce can finish
        // (bypass: 8 EXT_SYS clocks = 8*2*CK_PS minimum; on-chip: DLL acquire).
        #(CK_PS*4);
        if (phy_locked !== 1'b0)
            $fatal(1, "clock chain: PHY_LOCKED asserted too early at %0t", $time);
        if (pad_ck !== 1'b0 && pad_ck !== 1'bx)
            $fatal(1, "clock chain: CK output not gated low before lock at %0t", $time);
        if (clk_err !== 1'b0)
            $fatal(1, "clock chain: ERR set with clean clocking at %0t", $time);

        wait (phy_locked === 1'b1);
        t_lock = $time - t_rel;
        if (t_lock > 200_000_000)
            $fatal(1, "clock chain: PHY_LOCKED after 200 us requirement (%0t ps)", t_lock);
        if (clk_dbg[13] !== BYPASS_MODE[0])
            $fatal(1, "clock chain: committed BYPASS=%b != strap %0d", clk_dbg[13], BYPASS_MODE);
        $display("CLKCHAIN lock_time_ps=%0d bypass=%0d dbg=%h", t_lock, BYPASS_MODE, clk_dbg);

        // Neither the Native port nor the memory may accept this during power-up.
        @(negedge sys_clk);
        cmd_valid = 1;
        repeat (4) @(negedge sys_clk);
        cmd_valid = 0;
        wait (init_done === 1'b1);
        #1;   // phy_ready follows init_done through combinational logic (deltas)
        if (phy_ready !== 1'b1)
            $fatal(1, "integration: init_done without phy_ready (clock chain gate) at %0t", $time);
        if (dram_initialized !== 1'b1) $fatal(1, "DDR1 device did not accept initialization");

        // Same open row, sustained writes and reads through the native port.
        fork
            for (integer i = 0; i < STREAM; i = i + 1) issue(1, 23'(i));
            for (integer i = 0; i < STREAM; i = i + 1) data_write(pattern(i), 4'hf);
        join
        fork
            for (integer i = 0; i < STREAM; i = i + 1) issue(0, 23'(i));
            for (integer i = 0; i < STREAM; i = i + 1) expect_read(pattern(i));
        join

        // READ-to-WRITE turnaround, a byte mask crossing both DFI phases,
        // and separate row/bank locations whose low column bits all match.
        write_word(0, 32'h88776655, 4'b0101);
        read_word(0, (pattern(0) & 32'hff00ff00) | 32'h00770055);
        write_word(BANK1, 32'h12345678, 4'hf);
        write_word(ROW1, 32'hd6702143, 4'hf);
        read_word(BANK1, 32'h12345678);
        read_word(ROW1, 32'hd6702143);
        read_word(1, pattern(1));

        refresh_before = pin_refreshes;
        wait (pin_refreshes > refresh_before);
        read_word(0, (pattern(0) & 32'hff00ff00) | 32'h00770055);
        repeat (5) @(negedge sys_clk);
        if (pin_writes != STREAM + 3 || pin_beats != 4*pin_writes ||
            pin_reads != STREAM + 5 || adjacent_writes < 4 || adjacent_reads < 4)
            $fatal(1, "coverage: writes=%0d beats=%0d reads=%0d adjacent=%0d/%0d",
                   pin_writes, pin_beats, pin_reads, adjacent_writes, adjacent_reads);

        // ---- clock-chain post-checks ----
        if (BYPASS_MODE) begin
            // Phase A: dropping pll_locked must not disturb clocks, lock or ERR.
            pll_locked = 1'b0;
            repeat (8) @(negedge sys_clk);
            if (phy_locked !== 1'b1 || clk_err !== 1'b0)
                $fatal(1, "Phase A: PLL drop disturbed bypass clocking at %0t", $time);
            // a read still completes with the PLL down
            read_word(0, (pattern(0) & 32'hff00ff00) | 32'h00770055);
            pll_locked = 1'b1;
            $display("CLKCHAIN bypass PLL-independence PASS");
        end else begin
            // Phase B smoke: PLL loss must fail closed — outputs low within
            // one CK, ERR sticky, core forced into reset.
            pll_locked = 1'b0;
            #(CK_PS + 1000);
            if (phy_locked !== 1'b0)
                $fatal(1, "Phase B: PHY_LOCKED did not drop on PLL loss at %0t", $time);
            if (clk_err !== 1'b1)
                $fatal(1, "Phase B: sticky ERR not set on PLL loss at %0t", $time);
            if (pad_ck !== 1'b0 || dut.sys_clk_i !== 1'b0)
                $fatal(1, "Phase B: clocks not stopped low on PLL loss (ck=%b sys=%b) at %0t",
                       pad_ck, dut.sys_clk_i, $time);
            if (init_done !== 1'b0)
                $fatal(1, "Phase B: core not reset by clock-chain error at %0t", $time);
            // outputs stay low even if the PLL returns (until RST)
            pll_locked = 1'b1;
            #300000;
            if (pad_ck !== 1'b0 || phy_locked !== 1'b0)
                $fatal(1, "Phase B: outputs resumed without RST after ERR at %0t", $time);
            // RST clears ERR and the chain relocks
            rst = 1;
            #100000;
            rst = 0;
            wait (phy_locked === 1'b1);
            if (clk_err !== 1'b0)
                $fatal(1, "Phase B: ERR not cleared by RST at %0t", $time);
            $display("CLKCHAIN phaseB fail-closed PASS");
        end

        $display("DDR1_LOOP_PASS ck=%0dps offset=%0dps writes=%0d reads=%0d adjacent=%0d/%0d refresh=%0d bypass=%0d",
                 CK_PS, offset_ps, pin_writes, pin_reads, adjacent_writes, adjacent_reads, pin_refreshes, BYPASS_MODE);
        $finish;
    end
    initial begin
        #1_000_000_000;
        $fatal(1, "DDR1 native loop timed out at %0t: writes=%0d beats=%0d reads=%0d",
               $time, pin_writes, pin_beats, pin_reads);
    end
endmodule
`default_nettype wire
