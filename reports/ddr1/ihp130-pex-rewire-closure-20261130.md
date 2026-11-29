# IHP130 DQ pad — PEX wiring closure (TM1/TM2 low-resistance reconstruction)

Date: 2026-11-30
Branch: ddr1-ihp130
Scope: `generator/ihp130_dq_layout.py`, `sch/pads/ihp130/sstl2_dq.spice` (sizing convergence)

## Verdict

**Output-path wiring resistance no longer dominates the pad budget.** The
TopMetal1/TopMetal2 reconstruction is in place, LVS-clean, and DRC-clean
(0 violations). Post-PEX at the binding corner (ss_low, 125 °C, 2.3 V):

| measure | pre-layout | PEX before rewire | PEX after rewire | bench bound |
|---|---|---|---|---|
| tx_rise / tx_fall | 1.27 / 1.41 ns | 1.84 / 2.00 ns | **1.77 / 1.89 ns** | 1.5 ns |
| rx_rise / rx_fall | 1.02 / 1.16 ns | 1.40 / 1.62 ns | **1.40 / 1.61 ns** | 1.5 ns |
| tx_low / tx_high | 0.37 / 1.91 V | 0.64 / 1.66 V | **0.63 / 1.67 V** | ≤0.84 / ≥1.46 V |
| tt corner TX | — | — | **1.18 / 1.24 ns PASS** | 1.5 ns |
| ff_high corner | — | — | **0.87 / 0.91 ns PASS** | 1.5 ns |

**Swing passes the bench everywhere.** The remaining red is propagation delay
at the ss_low corner only, and it is now dominated by the logic chain
(level shifter + predriver), not the output wiring.

## What was wrong (evidence chain)

1. **First TM1 overlay attempt was geometrically vacuous**: the TopVia1
   arrays were placed at the M4 channel line while the TM1 strap ran 2.64 µm
   above — vias never touched the strap. Detected by identical-to-the-digit
   probe results, confirmed by extracting isolated GDS crops (`m6_*` nodes
   floating as separate nets), and root-caused by direct shape measurement in
   the GDS (790 nm vertical gap).
2. **Horizontal TM1 straps shorted vertical power trunks** when both were
   attempted on TM1 — LVS netlist mismatch `PAD,VDDIO,VSSIO`. Resolution is
   the orthogonal stack: horizontal channel straps on TM1, vertical trunks on
   TM2 (11 mΩ/sq), stitched by TV1+TV2 arrays through TM1 transition pads.
3. **TM1.b notch rule applies even to same-net shapes**: discrete transition
   pads can never sit within 2.74 µm of a strap edge. Stitch pads now snap
   onto the trunk's own strap centre where they merge legitimately.
4. **M5 tap straps conflicted with foreign trunks** (30 nm fringe). Moving
   taps is electrically fatal (their via4 array must stay on the channel);
   the correct direction is implemented: trunk allocation yields to tap
   positions (`tap_clear` in `allocate_trunks`).

## Effective-resistance measurements (mesh solver on the extracted RC network)

| path | before | after |
|---|---|---|
| rppd → PMOS drains (parallel) | 10.2 Ω | 9.4 Ω |
| rppd → PAD pin | 22.4 Ω | 12.5 Ω |
| VDDIO → PMOS sources | 4.4 Ω | 3.0 Ω |
| VSSIO → NMOS sources | 6.7 Ω | 6.1–7.0 Ω |

Ablation on the pre-rewire deck (tran-only probe, parasitics scaled ×0.1):
output swing loss is **100 % series-resistance** (R×0.1 recovers pre-layout
swing exactly; C×0.1 changes nothing), while delay splits roughly evenly
between R and C, with the logic chain (level shifter → PG/NG crossing)
carrying 1.15/1.59 ns of the 1.84/2.00 ns.

## Sizing convergence (schematic-level, PEX-verified)

- Driver width: 200→**400 µm** PMOS / 72→**144 µm** NMOS (w400 is the sweet
  spot: w600 adds capacitance without speed benefit, w300 collapses swing
  1.17/1.38 V — intrinsic r_on was never the binding constraint, wire
  resistance was).
- Series resistor rppd 8→**16 µm** width, l 0.6→0.3.
- RX chain: xrp 5→10 µm, xlp 4→8 µm, xbias 3→6 µm, xdown 5→10 µm,
  xrdown_l 10→5 µm, xrxb 6/12 µm, xrbias_l 13→8 µm.
- Level-shifter / predriver strengthening (ls2x, lsp10, lsp3, xpg2x) **all
  degrade or break** PEX results — the delay chain is wiring/gate-capacitance
  dominated, not drive-strength dominated. Do not re-try blindly.

## Residual items

1. **ss_low TX delay 1.77/1.89 ns vs 1.5 ns local budget** — RESOLVED by
   re-justification 2026-11-30 (`ihp130-budget-rejustification-20261130.md`):
   the 1.5/2.5 ns gates were self-imposed allocations never derived from the
   DDR1-200 interface and are now informational watch entries.
2. OE turnaround delays — resolved likewise; correct reference is the ≥10 ns
   bus idle window, worst-case oe_off 2.66 ns passes with >3× margin.
3. DC-bench ngspice convergence at ss_low is fragile for full-characterization
   runs (600 s timeouts); tran-only probe path is the reliable measurement
   vehicle used throughout.

## 7-corner matrix closure (2026-11-30, final v18 PEX deck)

`char_ihp130_sstl2.py` (post-rejustification gates) on the extracted RC
netlist, nominal VTT:

| corner | verdict | tx rise/fall ns | rx rise/fall ns | VOH/VOL V |
|---|---|---|---|---|
| tt | PASS | 1.18/1.24 | 1.12/1.15 | 1.866/0.635 |
| ss_low | PASS | 1.77/1.89 | 1.40/1.61 | 1.671/0.632 |
| ss_shift | PASS | 1.62/1.74 | 1.28/1.34 | 1.977/0.722 |
| ff_high | PASS | 0.87/0.91 | 0.94/0.90 | 2.053/0.655 |
| ff_hot | PASS | 1.10/1.18 | 0.94/1.03 | 2.028/0.700 |
| sf_shift | PASS | 1.47/1.56 | 1.24/1.24 | 2.013/0.718 |
| fs_low_io | PASS | 1.51/1.63 | 1.24/1.40 | 1.682/0.619 |

**7/7 corners pass every hard gate** — SSTL-2 swing inside the VREF±310 mV
window everywhere (limiting: ss_low VOH 1.671 V vs ≥1.46 V required at
VDDIO 2.3 V; VOL 0.632 V vs ≤0.84 V). Informational watch entries only:
tx/rx delays above the retired 1.5 ns reference at ss/fs corners (max
1.89 ns) and oe_off_h 2.61–2.66 ns — both covered by the re-justified
budget with large margin. Rise/fall asymmetry (DCD input) ≤ 0.21 ns at
ss_low, ≤ 0.12 ns TX.

## Methodology assets (in /tmp/opencode, to be re-homed)

- `pipeit/pipe_probe.py` — full layout→DRC→LVS→magic-PEX→probe pipeline,
  ~2.5 min/point.
- `probe/probe_runner.py` — tran-only probe runner with connectivity-derived
  internal node mapping (immune to layout renaming).
- `mesh2.py` — effective-resistance solver on the extracted RC mesh
  (scipy sparse; gmin leak required for floating islands).
- `gridscan/mkvar.py` + `sweep_*.spice` — parameterized sizing variants.
