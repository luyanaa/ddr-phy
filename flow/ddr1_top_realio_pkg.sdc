# SPDX-License-Identifier: Apache-2.0
# IHP130 DDR1 full-top (LiteDRAM controller + init + PHY) constraint set.
#
# This replaces the first bring-up set's two biggest placeholders:
# - sys_clk / ck / ck90 are now one synchronous 50/100/100 MHz family; only
#   the source-synchronous dqs_capture is asynchronous to the core.
# - I/O delays now carry the measured single-DQ pad + QFN48 package budget
#   from results/ihp130 (SS PEX), not a generic 0.5 ns placeholder.
#
# Still not a DDR1 signoff: the top has no pad ring/level shifters, the CK/CA
# pad is not extracted, and the 0.400 ns DQS-OE advance is a design budget.
set tCK 10.000
set tSYS 20.000
set tUNC_SETUP 0.200
set tUNC_HOLD 0.050
# Updated 0.068 -> 0.069 for the 1.68 mm QFN48 die re-extraction: package
# pin-to-pin skew 17.51 ps + board 31 ps + connector SSN 20 ps = 68.51 ps
# total (reports/ddr1/ihp130-qfn48-1680-20261226.md).
set CHANNEL_SKEW 0.069

# CK is the board clock; sys_clk is the half-rate controller clock and ck90
# is the 90-degree PHY clock. They are related, not asynchronous groups.
create_clock -name ck      -period $tCK  -waveform {0 5}   [get_ports ck]
create_clock -name sys_clk -period $tSYS -waveform {0 10}  [get_ports sys_clk]
create_clock -name ck90    -period $tCK  -waveform {2.5 7.5} [get_ports ck90]
create_clock -name dqs_capture -period $tCK -waveform {0 5} [get_ports dqs_capture]
create_generated_clock -name pad_ck   -source [get_ports ck] -divide_by 1         [get_ports pad_ck]
create_generated_clock -name pad_ck_n -source [get_ports ck] -divide_by 1 -invert [get_ports pad_ck_n]

set_propagated_clock [all_clocks]

# sg13g2 liberty has default_max_fanout = 8; SDC cannot relax it.  The two
# 16-load CTS roots are split into 2 x buf_8 by flow/patches/librelane-3.0.17-cts.patch.
# MAX_FANOUT_CONSTRAINT=16 is kept for synthesis only, not as a PNR signoff claim.
set_clock_uncertainty -setup $tUNC_SETUP [get_clocks {sys_clk ck ck90 dqs_capture pad_ck pad_ck_n}]
set_clock_uncertainty -hold  $tUNC_HOLD  [get_clocks {sys_clk ck ck90 dqs_capture pad_ck pad_ck_n}]
# Experimental package + estimated board skew (no DQS training).  Replaces
# the two base-uncertainty lines above at the same clocks.  This file is the
# harden baseline for ihp130-ddr1_top-v2; the 0.061/0.068 values remain
# un-signoff package/board placeholders (report section 5).
set_clock_uncertainty -setup [expr {$tUNC_SETUP + $CHANNEL_SKEW}] [get_clocks {sys_clk ck ck90 dqs_capture pad_ck pad_ck_n}]
set_clock_uncertainty -hold  [expr {$tUNC_HOLD  + $CHANNEL_SKEW}] [get_clocks {sys_clk ck ck90 dqs_capture pad_ck pad_ck_n}]
set_clock_groups -asynchronous -group {dqs_capture} \
                                 -group {sys_clk ck ck90 pad_ck pad_ck_n}

# Measured SG13G2 single-DQ pad, SS PEX (results/ihp130/sstl2-dq-route-eco):
#   TX rise/fall 1.865 / 2.201 ns; RX rise/fall 1.615 / 1.967 ns.
# Pad TX/RX updated to golden v2 (restructured 122.88um pad) PEX corners
# (reports/ddr1/ihp130-pad-restructure-20261224.md): slow = ss_low worst
# rise/fall, fast = ff_high best. QFN48 package flight updated to 0.066 ns
# worst-case for the 1.4 mm die rebalanced pinout (L/50 = 65.87 ps,
# reports/ddr1/ihp130-qfn48-replan-20261224.md); the old 0.061 budget was
# for the 2.4 mm coupon and is falsified by the replan.
set PAD_TX_SLOW 1.899
set PAD_TX_FAST 0.888
set PAD_RX_SLOW 1.615
set PAD_RX_FAST 0.901
set PKG_FLIGHT  0.066
set DQS_OE_ADVANCE 0.400

# CK/CA use the TX-only pad variant; updated to golden v2 restructure PEX
# (ss_low rise/fall 1.769/1.885 ns worst; ff_high best 0.879 ns).
set CA_PAD_TX_SLOW 1.885
set CA_PAD_TX_FAST 0.879
set CA_TX_MAX [expr {$CA_PAD_TX_SLOW + $PKG_FLIGHT}]
set CA_TX_MIN [expr {$CA_PAD_TX_FAST + $PKG_FLIGHT}]

set ca_ports [get_ports {a[*] ba[*] cke cs_n ras_n cas_n we_n}]
set_output_delay -clock pad_ck -max $CA_TX_MAX $ca_ports
set_output_delay -clock pad_ck -min $CA_TX_MIN $ca_ports

# DQ/DM/OE use the measured DQ pad. DQS is deliberately 0.400 ns later so
# the DQ write data/OE leads the DQS edge at the package pin.
set dq_ports [get_ports {dq_o[*] dm dq_oe}]
set_output_delay -clock ck90 -max [expr {$PAD_TX_SLOW + $PKG_FLIGHT}] $dq_ports
set_output_delay -clock ck90 -min [expr {$PAD_TX_FAST + $PKG_FLIGHT}] $dq_ports

set dqs_ports [get_ports {dqs_o dqs_oe}]
set_output_delay -clock ck -max [expr {$PAD_TX_SLOW + $PKG_FLIGHT + $DQS_OE_ADVANCE}] $dqs_ports
set_output_delay -clock ck -min [expr {$PAD_TX_FAST + $PKG_FLIGHT + $DQS_OE_ADVANCE}] $dqs_ports

# Read data reaches the PHY before the delayed DQS capture strobe by the
# DQS-OE advance; the resulting input delays are negative by design.
set dq_in_ports [get_ports {dq_i[*]}]
set_input_delay -clock dqs_capture -max [expr {$PAD_RX_SLOW - $PAD_TX_SLOW - $DQS_OE_ADVANCE}] $dq_in_ports
set_input_delay -clock dqs_capture -min [expr {$PAD_RX_FAST - $PAD_TX_FAST - $DQS_OE_ADVANCE}] $dq_in_ports

# System-side control/data ports. The board/SoC budget is not characterized yet;
# 0.5 ns is a placeholder that at least keeps these ports from being unconstrained.
set sys_in_ports [get_ports {cmd_valid cmd_we cmd_addr[*] w_data[*] w_we[*]}]
set_input_delay -clock sys_clk -max 0.500 $sys_in_ports
set_input_delay -clock sys_clk -min 0.000 $sys_in_ports

# dqs_tap_value is the 7-bit TAP_BITS=7 code bus on the current ddr1_top;
# the wildcard also matches the old 4-bit bus.  read_capture_busy is the new
# top-level status output (read-capture/slot-busy gate for delay updates).
set sys_out_ports [get_ports {init_done read_error dfi_error phy_ready train_busy train_failed read_capture_busy cmd_ready w_ready r_valid r_data[*] dqs_tap_valid dqs_tap_value[*]}]
set_output_delay -clock sys_clk -max 0.500 $sys_out_ports
set_output_delay -clock sys_clk -min 0.000 $sys_out_ports

# CK outputs are generated clocks; annotate them as zero-delay clock outputs.
set_output_delay -clock ck -max 0.000 [get_ports {pad_ck pad_ck_n}]
set_output_delay -clock ck -min 0.000 [get_ports {pad_ck pad_ck_n}]

# rst and dqs_tap_ready still get an annotation so check_setup is clean;
# they are false-pathed below.
set_input_delay -clock sys_clk -max 0.500 [get_ports {rst dqs_tap_ready}]
set_input_delay -clock sys_clk -min 0.000 [get_ports {rst dqs_tap_ready}]

# rst is an asynchronous cold reset; do not create a clock for it.
set_false_path -from [get_ports rst]

# DQS tap bus (7-bit value + valid + ready) is a static/async control
# interface to the external AD-PLL delay line; the delay-line RTL itself is
# outside ddr1_top (instantiated in the behavioral ddr1_ihp130_io wrapper).
set_false_path -from [get_ports dqs_tap_ready]
set_false_path -to [get_ports {dqs_tap_valid dqs_tap_value[*]}]
