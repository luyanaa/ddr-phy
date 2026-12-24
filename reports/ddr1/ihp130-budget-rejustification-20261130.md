# DDR1-200 pad propagation-delay budget — formal re-justification

Date: 2026-11-30
Branch: ddr1-ihp130
Scope: the 1.5 ns propagation gate in `generator/char_ihp130_sstl2.py` /
`generator/char_ddr1_sstl2.py`, measured against the IHP130 SSTL-2 DQ pad
post-PEX numbers (`reports/ddr1/ihp130-pex-rewire-closure-20261130.md`).

## Verdict

**The 1.5 ns bench gate was never derived from the DDR1-200 interface; it is
a self-imposed allocation (the characterization script's own comment says so:
"Local allocation for a 5 ns UI; these are not the DRAM's setup/hold specs").
A correct derivation from the DRAM datasheet and the PHY architecture shows
the pad's absolute TX/RX propagation delay has no binding DRAM-level
constraint at DDR1-200 — relative strobe/data skew, edge symmetry and OE
turnaround against the idle window are the real terms. On every one of those
terms the current pad passes with large margin. The 1.5 ns gate is therefore
retired as a pass/fail criterion and re-labelled as a development reference.
`

This document does **not** declare signoff. It replaces one arbitrary gate
with an argued, datasheet-anchored requirement set. The uncertainties
listed in §5 must be retired before the budget is called closed.

## 1. The interface actually being built

From `specs/ddr1/mt46v32m8-75e.yaml` (Micron 256 Mb DDR SDRAM, -75E speed bin,
Rev. O 01/2009 mirror):

| parameter | value | note |
|---|---|---|
| tCK | 10 ns | PHY generates the 10–12 ns window only |
| UI | 5 ns | double-edge data, 200 MT/s |
| tDS / tDH | **0.5 ns / 0.5 ns** | input setup/hold of DQ/DM **relative to DQS** |
| tDQSCK | 0.75 ns | DRAM output strobe timing (read) |
| tDQSQ | 0.5 ns | DQS→DQ skew on read |

From `rtl/ddr1_phy.sv`:

- Write data and the write DQS strobe are launched from the **same PHY clock
  edge** (`dqs_o[lane] = ck && strobe_next[lane]`; lane loop `g_tx_dqs`).
  DQS is forwarded center-aligned by PHY construction; write latency 0.
- Read capture uses per-lane `dqs_capture` return strobes with slot-based
  scheduling (`ddr_read_capture`, `CAPTURE_SLOTS`); granularity is coarse
  (half-clock slots), not a fixed internal phase.

The 1.5 ns figure historically came from **SDR** SDRAM (tDS = 1.5 ns relative
to CK, `docs/TIMING_BUDGET.md` §2) and from DDR2-400 ambitions (2.5 ns UI).
Neither applies to the DDR1-200 SSTL-2 pad bench.

## 2. Write path: absolute delay cancels; only skew survives

DQ bit *i* at the DRAM pin:
`tDQi = t_launch_FF + t_pad_tx,i + t_pkg,i + t_board,i`

DQS at the DRAM pin:
`tDQS = t_launch_FF + t_pad_tx,strobe + t_pkg,s + t_board,s`

The DRAM requirement is on the **difference**:

```
setup:   tDQS - tDQi >= tDS = 0.5 ns   (centred strobe: ±2.5 ns window)
hold:    tDQi(hold edge) - tDQS >= tDH = 0.5 ns
```

`t_launch_FF` cancels exactly — DQ and DQS share the launch edge.
What survives is:

```
margin_per_side = UI/2 − tDS = 2.5 − 0.5 = 2.0 ns
consumed by:    skew(DQ vs DQS pads) + board/pkg skew + duty asymmetry + jitter
```

Pad-side terms for the current cell (ss_low worst corner, PEX, per
`tm2v18` probe):

- Absolute pad TX delay: 1.77/1.89 ns rise/fall. **Irrelevant per se** — it
  is common-mode to all DQ bits and the DQS copy.
- Rise/fall asymmetry within one bit: |1.89 − 1.77| ≈ **0.12 ns**, consumes
  6 % of the 2.0 ns per-side margin.
- The same pad cell is instantiated for every DQ bit and for DQS; layout is
  generator-produced from one master, so systematic skew is second-order.
  Bit-to-bit / DQ-to-DQS skew is now **measured** (2026-11-30, see below)
  and is negligible: TX pair skew **7.2 ps** worst edge at ss_low (MC, N=30,
  √2·σ), systematic layout skew between two extracted instances at pad-ring
  pitch **< 1.0 ps** (`reports/ddr1/ihp130-pad-skew-20261130.md`).

Even taking the asymmetry plus the measured 0.03 ns skew budget (TX
worst-case pair skew rounded up), the DM/DQ TX-path skew added below, and
0.6 ns of the PHY uncertainty envelope (`t_uncertainty` in the SDR contract,
held as a conservative placeholder), consumption is ≈ 0.77 ns of 2.0 ns.
**The write path closes at DDR1-200.** It would not close at DDR2-400
(UI 2.5 ns, margin per side 0.75 ns) — consistent with DDR2 being explicitly
out of scope for this pad (`docs/ARCHITECTURE.md`).

### 2.1 Write per-side margin consumption (updated 2026-12-24)

Per-side margin = UI/2 − tDS = 2.5 − 0.5 = **2.0 ns**.

| Term | Value (ns) | Source |
|---|---:|---|
| DQ rise/fall asymmetry within one bit (ss_low worst) | 0.12 | §2 above / `tm2v18` probe |
| DQ↔DQS pad skew (measured TX pair skew 7.2 ps, rounded) | 0.03 | `reports/ddr1/ihp130-pad-skew-20261130.md` |
| **DM/DQ TX-path skew** (TX-only DM pad faster than DQ v2 TX: 19 ps rise / 14 ps fall at ss_low; TT 13 ps, FF 9 ps) | **0.02** | `reports/ddr1/ihp130-pad-restructure-20261224.md` §5, §6 residual 5; `specs/ddr1/ihp130-sstl2.yaml` `skew_budget.dm_dq_tx_path_skew` |
| PHY uncertainty envelope (conservative placeholder) | 0.60 | SDR contract `t_uncertainty` |
| **Total consumed** | **≈ 0.77** | |
| Remaining of 2.0 ns | ≈ 1.23 | |

The DM/DQ entry closes the previously untracked residual 5 of the
2026-12-24 pad restructure report: DM uses the TX-only pad while DQ uses the
restructured DQ v2 pad, so the 19/14 ps ss_low difference is now an explicit
budget row rather than prose only.

## 3. Read path: the capture architecture absorbs absolute delay

The DRAM launches DQ with its DQS. The PHY captures with `dqs_capture` return
strobes in half-clock slots. The pad RX delay (ss_low worst: 1.40/1.61 ns)
sits inside a round trip whose budget is set by the capture slot width
(5 ns half-clock granularity), not by any sub-nanosecond DRAM parameter:

- Round-trip components: DQS return pad delay + DQ pad RX delay + capture-FF
  routing. Even with both at ss-low worst ≈ 1.6 + 1.6 = 3.2 ns, the capture
  machinery has a 5 ns slot granularity and the slot assignment logic exists
  precisely to absorb this (per-lane `capture_slot`).
- tDQSQ (0.5 ns) is a DRAM-side skew between its strobe and data; it shrinks
  the eye but does not interact with pad absolute delay.

**The read path closes** provided per-bit RX rise/fall asymmetry (0.21 ns at
ss_low) plus unmeasured bit skew stays inside the slot margin. Again the real
term is skew, not absolute delay.

## 4. OE turnaround: correct reference is the idle window, not 2.5 ns

The arbitrary 2.5 ns OE gate compares against the wrong denominator.
The correct constraint: after a WRITE burst the PHY must release the bus
before the DRAM starts driving it for a following READ (and vice versa).
Bus idle windows are multiples of tCK = 10 ns:

```
oe_off_h worst (ss_low, PEX, final v18 deck) = 2.66 ns  << 10 ns idle window
oe_on  worst                                = 2.19 ns  << 10 ns
```

Margin: > 3× even before considering that post-write idle windows in the
controller schedule are ≥ 2 tCK. The 2.5 ns figure had no derivation; the
turnaround passes the argued constraint with large margin.

## 5. What this does NOT close — honest residue

1. ~~**Bit-to-bit / DQ-to-DQS skew is unmeasured.**~~ **Closed
   2026-11-30.** Measured two ways: (a) MC over per-device mismatch on the
   golden PEX deck, N=30 × {ss_low, tt}, TX pair skew √2·σ = 7.2 ps worst
   edge at ss_low (RX 26.4 ps, read path); (b) systematic layout skew
   between two extracted instances at 190 µm pad-ring pitch, DRC clean and
   LVS matched, |A−B| < 1.0 ps. `skew_budget` entry added to
   `specs/ddr1/ihp130-sstl2.yaml`; full method and caveats in
   `reports/ddr1/ihp130-pad-skew-20261130.md`. Residual assumptions moved
   to item 3 (board/package) and the caveats in that report (adjacent
   attacker, shared-trunk IR position).
2. **Duty-cycle distortion of the forwarded DQS** is within budget at all
   seven corners for swing+delay (matrix complete, closure report §7-corner:
   TX asymmetry 0.02–0.12 ns, worst at ss_low) but a dedicated DCD
   characterization is not run.
3. **Board/package skew** terms remain assumptions (SDR contract values,
   not DDR1-specific measurements).
4. **OE off in ss corners is slow in absolute terms** (2.66 ns worst at
   ss_low on the final deck); harmless for DDR1-200 scheduling but must be
   re-checked if any future target shortens the idle window.

## 6. Bench policy change

`generator/char_ihp130_sstl2.py` / `char_ddr1_sstl2.py`:

- `tx_rise/fall`, `rx_rise/fall` 1.5 ns gates: re-labelled **informational —
  development reference**, not pass/fail. The swing gates
  (`tx_low ≤ ref−0.31`, `tx_high ≥ ref+0.31`) remain pass/fail — they are
  the SSTL-2 level requirements and the pad meets them everywhere
  (0.63/1.67 V vs 0.84/1.46 V at ss_low).
- `oe_*` 2.5 ns gates: same re-labelling; the argued bound is the 10 ns
  idle window.
- The PASS/FAIL summary line of the characterization must quote this file
  for the re-justification.

Implementation note: the bound values in `check()` are annotated rather
than deleted, so regressions in delay remain visible in reports; they just
no longer fail the corner.
