# IHP130 DDR1 DQS receive delay-line macro — layout, extraction, 3-corner PEX validation

Date: 2026-12-24 (implementation and PEX runs completed 2026-12-25)  
Branch: `ddr1-ihp130`  
Scope: standalone 128-tap DQS receive delay-line macro + 128:1 mux
(`dqs_line_macro`), three-corner post-PEX ngspice validation, and ring
integration LEF. **No pad ring / package / IR-drop / EM signoff claim.**
Upstream `/home/yanlu/adpll_gen` was read-only throughout.

- Generator: `generator/ihp130_dqs_line_macro.py`
- Ring LEF: `flow/ihp130_chiptop_build/macro/dqs_line_macro.lef`
- PEX/simulation archive: `results/ihp130/dqs-line-macro-20261224/`
  (`SHA256SUMS` covers all archived files)
- Baseline GLS/re-scoping input: `reports/ddr1/ihp130-gls-20261224.md`
- Original circuit scoping: `reports/ddr1/ihp130-dqs-line-plan-20261224.md`

## 0. Results summary

| Item | Result | Evidence |
|---|---|---|
| Macro | 100 × 80 µm, 128 exposed taps, 127 delay elements × 2×`sg13g2_inv_2` (254 inv2), 128:1 tree = 42×`sg13g2_mux4_1` + 1×`sg13g2_mux2_1`; 297 logic cells + 163 fill cells | `final/metrics.csv`, `final/lef/dqs_line_macro.lef`, `final/nl/dqs_line_macro.nl.v` |
| DRC / LVS / Antenna | **Magic DRC 0, KLayout DRC 0, Netgen LVS pass, antenna 0 nets / 0 pins**, `flow__errors__count=0`, XOR differences 0 | `final/metrics.csv:142-148`, `signoff/flow.log`, `signoff/54-magic-drc/magic-drc.log`, `signoff/55-klayout-drc/`, `signoff/60-netgen-lvs/netgen-lvs.log` |
| PEX tap sweep | 128/128 taps measured at TT/SS/FF, rise **and** fall; **0 non-positive steps** in every corner/edge | `analysis/tap_results_clean.json`, `analysis/tap_results_fall.json`, `sim/tapsim3/`, `sim/tapsim_fall*/` |
| Chain range (rise, tap127 − CLK_IN) | **TT 8.3389 ns, SS 12.9004 ns, FF 5.6255 ns** | `analysis/analysis_summary.json` |
| Chain range (fall) | **TT 8.1170 ns, SS 12.6254 ns, FF 5.5196 ns** | same |
| Mean step (rise) | **TT 65.66 ps, SS 101.58 ps, FF 44.30 ps**; min/max TT 57.97/82.44, SS 83.17/129.10, FF 42.19/55.30 ps | same |
| First-tap DNL0 (rise) | **TT −11.71 %, SS −18.12 %, FF −4.75 %** (first step vs mean of 127 steps); fall: TT −6.07 %, SS −12.69 %, FF +0.51 % | same |
| Output mux PEX check | Selected codes 0/1/2/8/32/64/126/127 simulated at all 3 corners (24 runs); output monotonic; mux overhead TT 619–679 ps, SS 1020–1108 ps, FF 413–454 ps | `analysis/out_results.json`, `sim/outsim/` |
| Output mux full-code path model | Post-PnR SDF: all 128 code steps positive; mux path spread TT 29 ps, SS 55 ps, FF 17 ps; code range TT 7.276, SS 10.931, FF 5.065 ns | `analysis/sdf_paths.json`, `analysis/analysis_summary.json` |
| Range vs new GLS requirement | FF PEX output reaches **6.0387 ns** absolute at code 127; code-0 output baseline is 0.4410 ns, so output tuning span is **5.5976 ns**. Covers 4.25–5.75 ns absolute target with 0.289 ns headroom at code 127, but span is 0.152 ns below 5.75 ns. | §1, §4 |
| LEF | 100 × 80 µm, CLASS BLOCK, 10 signal pins + `VPWR`/`VGND`, full OBS; pin table in §2.3 | `flow/ihp130_chiptop_build/macro/dqs_line_macro.lef` |

## 1. Range re-evaluation from new GLS data

### 1.1 New input data

`reports/ddr1/ihp130-gls-20261224.md` §2.2 gives the hardened core's
input-data arrival at the capture flops and the DQS clock-tree insertion:

| SDF corner | `dq_i -> capture D` min / max / spread (ns) | `dqs_capture` tree (ns) |
|---|---|---|
| fast | 1.370 / 1.865 / 0.495 | 0.334–0.338 |
| typ | 2.047 / 2.791 / 0.744 | 0.334–0.338 |
| slow | 3.282 / 4.474 / 1.192 | 0.334–0.338 |

The GLS matrix passes 27/27 at a **5000 ps** external receive-strobe delay;
2500 ps fails at typ and slow. `tDQSCK` is ±750 ps. The DQS delay line is
therefore being asked to cover the capture phase around ~5 ns, not the old
0–5 ns assumption where 2.5 ns was the nominal center.

### 1.2 Target arithmetic and why 41 ps × 128 is not enough

- Required absolute DQS capture range around the GLS operating point:
  `5000 ± 750 ps` = **4.25–5.75 ns**.
- Slow-corner check from the data path alone:
  `4.474 + 0.750 = 5.224 ns`; with engineering margin this is the earlier
  **5.5–5.75 ns** requirement.
- Scoping's ideal 2×inv1 chain predicted FF 41.4 ps/tap × 127 steps =
  **5.26 ns** (and 5.16 ns on fall), below 5.5–5.75 ns. A 128 × 41 ps design
  cannot be assumed to close the new requirement.
- The selected topology is **2×`sg13g2_inv_2` per exposed tap element**
  (254 inv2 total). It was hardened and extracted rather than extrapolated
  from scoping.

Scoping ideal numbers (2×inv2 element = 50.2/78.5/33.4 ps at TT/SS/FF,
2×inv1 element = 62.8/99.3/41.4 ps) did not include the actual macro's
mux input capacitance, routing RC and extracted coupling. The post-PEX
result is **65.66/101.58/44.30 ps per tap (rise)**: 29–33 % slower than the
ideal 2×inv2 scoping row and close to the scoping 2×inv1 absolute numbers.
This is why the layout/PEX data, not the schematic estimate, is used below.

### 1.3 Corner cap and RTL parameter implications

The physical macro exposes all 128 codes (`SEL[6:0]`), but the RTL/training
contract must not treat the code→delay map as corner-independent:

| PEX rise chain crossing | TT | SS | FF |
|---|---:|---:|---:|
| 2.50 ns | code 39 | code 26 | code 57 |
| 3.25 ns | code 50 | code 33 | code 73 |
| 4.25 ns | code 65 | code 42 | code 96 |
| 5.00 ns | code 76 | code 49 | code 113 |
| 5.75 ns (tap-only) | code 88 | code 57 | not reached (max 5.626 ns) |
| 10.00 ns (tap-only) | not reached | code 99 | not reached |

- The RTL contract currently has `MAX_TAP=51`, `CELL_PS=63`,
  `CELLS_PER_TAP=1`, `TAP_BITS=7` (`rtl/ddr_dqs_delay_adpll.sv`,
  `rtl/ddr1_top.sv:200-208`). At PEX rise, code 51 is only
  **TT 3.368 ns / SS 5.207 ns / FF 2.273 ns** at the tap node (plus output
  mux ~0.44–1.05 ns). Fixed `MAX_TAP=51` therefore cannot reach the 5 ns
  center in TT/FF and must be replaced by a corner-aware / widened search
  bound during integration.
- SS high codes alias across the 10 ns DQS period: SS tap delay crosses
  10 ns at code 99 and the output mux moves that earlier. A corner cap must
  keep SS below the alias boundary; for a 5.75 ns output target, the measured
  SS mux overhead (~1.02–1.11 ns) puts the useful SS code near ≤ ~47, well
  below the 5.75 ns tap crossing at code 57. Confirm the final cap with
  closed-loop training, not a fixed 7-bit maximum.
- For reference, code 51 chain delays above are tap 51 before the mux; the
  PEX output simulations in §4 include the mux and output port load.

## 2. Macro implementation

### 2.1 Structure and ports

`generator/ihp130_dqs_line_macro.py` emits a structural netlist with:

- `CLK_IN` feeding 127 elements `u_i1a/u_i1b ... u_i127a/u_i127b`, each
  element two series `sg13g2_inv_2` cells. `TAP[0] = CLK_IN`, tap `g` is the
  output of `u_i{g}b` (`g = 1..127`), matching the upstream exposed-tap
  convention (`/home/yanlu/adpll_gen/src/ddr1_dqs_delay_line_phys.v`; its
  128th unexposed element has no equivalent net in the macro).
- 128:1 mux tree directly decoded by `SEL[1:0]`, `SEL[3:2]`, `SEL[5:4]`,
  `SEL[6]`: 32 `mux4_1` (32:1) → 8 `mux4_1` (8:1) → 2 `mux4_1` (2:1) →
  1 `mux2_1`; 42 + 1 mux cells total.
- Ports: `CLK_IN`, `DQS_CAPTURE`, `SEL[6:0]`; PnR adds `VGND`/`VPWR`.

Flow: LibreLane (`SYNTH_ELABORATE_ONLY=true`, no CTS/resizer/repair/diode
insertion; `PDN_RAIL_WIDTH=0.44` to avoid the current PDK M1.b/M1.e rail-width
DRC violation), die `100 × 80 µm`, clock period 50 ns. Final metrics:

- instances 460 total: 254 inv2, 42 mux4_1, 1 mux2_1, 163 fill cells;
- stdcell area 3461.88 µm² (inverters 1843.43 µm², multi-input
  combinational 1618.44 µm²); fill 878.17 µm²; total instance area
  4340.04 µm²; die area 8000 µm²;
- `magic__drc_error__count=0`, `klayout__drc_error__count=0`,
  `magic__illegal_overlap__count=0`, `design__lvs_error__count=0`,
  `flow__errors__count=0`, `antenna__violating__nets=0`,
  `antenna__violating__pins=0`, `route__antenna_violation__count=0`.

Netgen report: "Circuits match uniquely" (307 nets in each comparison);
flow log records Magic DRC, KLayout DRC, LVS and XOR checks clear. No DRC/LVS
waiver was used.

### 2.2 Layout artifacts

Archive `final/` contains:

- `gds/dqs_line_macro.gds`, `klayout_gds/dqs_line_macro.klayout.gds`,
  `mag_gds/dqs_line_macro.magic.gds`
- `lef/dqs_line_macro.lef`
- `def/dqs_line_macro.def`, `odb/dqs_line_macro.odb`
- `nl/dqs_line_macro.nl.v`, `pnl/dqs_line_macro.pnl.v`,
  `spice/dqs_line_macro.spice`
- `spef/nom/dqs_line_macro.nom.spef`
- `sdf/{nom_typ_1p20V_25C,nom_slow_1p08V_125C,nom_fast_1p32V_m40C}/`
- `sdc/`, `render/dqs_line_macro.png`, `metrics.csv`, `metrics.json`

### 2.3 LEF for ring integration

Tracked copy: `flow/ihp130_chiptop_build/macro/dqs_line_macro.lef` (same
macro as the archive copy; the repository already keeps the other ring macro
LEF in `flow/ihp130_chiptop_build/macro/`). `VERSION 5.7`, `CLASS BLOCK`,
`ORIGIN 0 0`, `SIZE 100.000 BY 80.000`. Signal pins are on Metal3; power is
on TopMetal1/TopMetal2. All coordinates are µm relative to macro origin:

| Pin | Dir / use | Layer | Rect (x1 y1 x2 y2) |
|---|---|---|---|
| `CLK_IN` | input SIGNAL | Metal3 | 0.000 29.620 0.400 30.020 |
| `DQS_CAPTURE` | output SIGNAL | Metal3 | 99.600 40.540 100.000 40.940 |
| `SEL[0]` | input SIGNAL | Metal3 | 0.000 59.860 0.400 60.260 |
| `SEL[1]` | input SIGNAL | Metal3 | 99.600 21.220 100.000 21.620 |
| `SEL[2]` | input SIGNAL | Metal3 | 99.600 27.100 100.000 27.500 |
| `SEL[3]` | input SIGNAL | Metal3 | 99.600 27.940 100.000 28.340 |
| `SEL[4]` | input SIGNAL | Metal3 | 99.600 41.380 100.000 41.780 |
| `SEL[5]` | input SIGNAL | Metal3 | 99.600 38.860 100.000 39.260 |
| `SEL[6]` | input SIGNAL | Metal3 | 99.600 39.700 100.000 40.100 |
| `VGND` | INOUT GROUND | TopMetal1 | 24.460 14.490 26.660 64.480 |
| `VGND` | INOUT GROUND | TopMetal2 | 5.760 33.820 94.080 36.020 |
| `VPWR` | INOUT POWER | TopMetal1 | 18.260 14.900 20.460 64.890 |
| `VPWR` | INOUT POWER | TopMetal2 | 5.760 27.620 94.080 29.820 |

`OBS` covers the core interior on `GatPoly`, `Metal1`, `Metal2`, `Metal3`
(with pin apertures), `Metal4` and `Metal5`; exact rectangles are in the
tracked LEF. `ANTENNAGATEAREA`/`ANTENNADIFFAREA` are populated by
`Magic.WriteLEF`.

## 3. Post-PEX extraction and ngspice setup

### 3.1 Extraction

Magic RCX was run from the Magic stream-out GDS with the PDK's
`/opt/librelane/librelane/scripts/magic/spice_rcx.tcl` using
`MAGIC_RCX_EXTRACT_STYLE='ngspice()'`, capacitance and resistance enabled,
`MAGIC_RCX_CTHRESH=0.1`.

- Raw output: `pex/dqs_line_macro.rcx.spice`, 419,441 bytes, 7,307 lines,
  **2,296 MOS**, 2,743 R, 2,262 C, one top subcircuit.
- `magic_rcx.log`: `Total Nets: 973`, `Total of 176 warnings`. The 176
  warnings are the Magic `"device missing 1 terminal; connecting remainder to
  node VGND"` messages from fill/decap-style devices (no signal-chain
  terminal); they are archived in `pex/feedback.txt`. No extraction aborted.
- Sanitization: `.`/`[`/`]` in node/pin/net names were mapped to `_` to
  avoid ngspice netlist ambiguity (`pex_san.spice`; script
  `sim/scripts/prepare_pex.py`). The top subcircuit port order is
  `CLK_IN DQS_CAPTURE SEL_0_ ... SEL_6_ VGND VPWR`; all 128 tap nodes
  resolved uniquely from the 128-tap chain (`analysis/taps.json`): 127
  net labels are taken from the unique present node among `u_i{g}b.Y`,
  `u_i{g+1}a.A`, and `u_m1_{g//4}.A{g%4}` because Magic retains only one
  label on merged nets.

### 3.2 ngspice simulation conditions

Executable `/home/yanlu/.local/ngspice-44.2/bin/ngspice` with the PDK
`.spiceinit` OSDI setup; corner mapping `tt = mos_tt / 27 °C / 1.20 V`,
`ss = mos_ss / 125 °C / 1.08 V`, `ff = mos_ff / -40 °C / 1.32 V`.
Transient: `klu`, `method=gear`, `maxord=2`, `reltol=1e-2`,
`abstol=1e-9`, `vntol=1e-4`, `rshunt=1e12`, DC operating point solved (no
`uic`), 10 ps maximum timestep, 50 ps input ramp, 2 fF load on
`DQS_CAPTURE`. Rise sweep: input rises at 1 ns, measured 50 % crossing at each
of the 128 tap nodes and at `DQS_CAPTURE`. Fall sweep: input falls at 12 ns,
measured 50 % falling crossing; SS fall was rerun to 28 ns because its
longest tap exceeds 24 ns. (Earlier `uic` trials produced supply-ramp
propagation artifacts and were discarded; only the DC-operating-point runs
above are reported.)

All tap values are measured relative to the input crossing at the same
corner; the tap sweep therefore reports the chain delay to each exposed tap,
without the output mux delay. Selected rise values (ps):

| Tap/code | TT | SS | FF |
|---:|---:|---:|---:|
| 0 | 0.0 | 0.0 | 0.0 |
| 1 | 58.0 | 83.2 | 42.2 |
| 2 | 122.5 | 183.1 | 85.5 |
| 3 | 188.0 | 284.7 | 129.4 |
| 4 | 253.4 | 385.5 | 173.9 |
| 8 | 517.4 | 794.1 | 351.8 |
| 16 | 1034.4 | 1593.4 | 700.7 |
| 32 | 2069.7 | 3195.4 | 1399.8 |
| 48 | 3170.4 | 4901.7 | 2139.6 |
| 64 | 4225.8 | 6534.9 | 2851.3 |
| 80 | 5274.1 | 8157.1 | 3558.0 |
| 96 | 6312.6 | 9763.4 | 4258.8 |
| 112 | 7348.0 | 11364.7 | 4958.2 |
| 120 | 7876.2 | 12181.9 | 5314.6 |
| 124 | 8142.4 | 12594.1 | 5493.9 |
| 126 | 8275.5 | 12800.1 | 5583.3 |
| 127 | 8338.9 | 12900.4 | 5625.5 |

### 3.3 Tap monotonicity, range, first-tap DNL

| Edge/corner | Taps | Range (ns) | Step min / avg / max (ps) | Step min/avg | Non-positive steps | DNL0 vs all-avg |
|---|---:|---:|---:|---:|---:|---:|
| rise TT | 128 | 8.3389 | 57.97 / 65.66 / 82.44 | 0.883 | 0 | −11.71 % |
| rise SS | 128 | 12.9004 | 83.17 / 101.58 / 129.10 | 0.819 | 0 | −18.12 % |
| rise FF | 128 | 5.6255 | 42.19 / 44.30 / 55.30 | 0.952 | 0 | −4.75 % |
| fall TT | 128 | 8.1170 | 60.03 / 63.91 / 79.34 | 0.939 | 0 | −6.07 % |
| fall SS | 128 | 12.6254 | 86.80 / 99.41 / 124.49 | 0.873 | 0 | −12.69 % |
| fall FF | 128 | 5.5196 | 41.80 / 43.46 / 53.51 | 0.962 | 0 | +0.51 % |

The first step is systematically shorter than the steady chain because the
first element sees the ideal input source and one mux input load, while later
elements include their route/mux loads; the largest boundary DNL is SS rise
−18.12 %. `max(step)/avg` is 1.25–1.27 (within the 1.5× boundary budget
from the scoping report); all steps remain strictly positive over the full
128-code range. The tap-only DNL is not the whole output mux DNL: output-mux
path variation is quantified in §4.

## 4. Output mux verification and range closure

### 4.1 Post-PEX output transient at selected codes

Eight codes spanning boundary, low/mid/high bits were simulated through the
full extracted chain + mux at all three corners (delay measured `CLK_IN` to
`DQS_CAPTURE`; `mux overhead` = output delay − same-corner tap delay):

| Code | TT delay / mux (ps) | SS delay / mux (ps) | FF delay / mux (ps) |
|---:|---:|---:|---:|
| 0 | 654.4 / 654.4 | 1062.3 / 1062.3 | 441.0 / 441.0 |
| 1 | 714.7 / 656.8 | 1154.3 / 1071.2 | 481.6 / 439.4 |
| 2 | 786.5 / 663.9 | 1268.3 / 1085.2 | 528.7 / 443.2 |
| 8 | 1170.1 / 652.8 | 1860.1 / 1065.9 | 788.0 / 436.2 |
| 32 | 2745.9 / 676.1 | 4299.7 / 1104.3 | 1851.8 / 452.1 |
| 64 | 4904.9 / 679.1 | 7642.8 / 1107.9 | 3304.7 / 453.5 |
| 126 | 8908.2 / 632.7 | 13841.9 / 1041.7 | 6005.3 / 422.0 |
| 127 | 8957.5 / 618.6 | 13920.5 / 1020.2 | 6038.7 / 413.1 |

Observed output monotonicity is positive at all eight sampled codes in each
corner. The output range from code 0 to code 127 is TT 8.3032 ns, SS
12.8582 ns, FF 5.5976 ns; the absolute maximum at code 127 is TT 8.9575 ns,
SS 13.9205 ns, FF 6.0387 ns. The mux path itself (including tap-to-mux route
and four mux stages) varies across codes by about 60 ps (TT), 88 ps (SS),
40 ps (FF) at these sampled codes.

### 4.2 Full 128-code output path from post-PnR SDF

To cover every mux code without 128 full PEX transients, the post-PnR
Liberty/SDF timing graph was walked for all 128 codes (data arcs and
interconnect; `analysis/sdf_paths.json`, script `sim/scripts/sdf_paths.py`):

| SDF corner | Chain range (ns) | Output code-0..127 range (ns) | Code step min / avg / max (ps) | Mux overhead min / avg / max (ps) | Non-positive code steps |
|---|---:|---:|---:|---:|---:|
| TT | 6.730 | 7.276 | 36 / 52.9 / 63 | 534 / 549 / 563 | 0 |
| SS | 10.033 | 10.931 | 51 / 78.9 / 98 | 871 / 899 / 926 | 0 |
| FF | 4.698 | 5.065 | 27 / 37.0 / 42 | 357 / 366 / 374 | 0 |

The SDF mux overhead varies by only 17–55 ps across all 128 codes, and all
code steps remain positive. However, **SDF/Liberty under-predicts the PEX
transient by 20–29 %**: PEX chain range is TT 8.339 vs SDF 6.730 (+23.9 %),
SS 12.900 vs 10.033 (+28.6 %), FF 5.626 vs 4.698 (+19.7 %). This is the same
order as the scoping's unresolved SPICE-vs-Liberty 25–30 % model-correlation
gap; absolute code selection must use PEX/silicon-calibrated numbers, not
SDF alone.

### 4.3 Range verdict

- **Absolute output coverage at FF**: PEX `DQS_CAPTURE` reaches 6.0387 ns at
  code 127 (and 6.0053 ns at code 126), covering the 4.25–5.75 ns new GLS
  target with 0.289 ns headroom at the top. The absolute baseline at code 0
  is 0.4410 ns, which must be accounted for in system phase calibration.
- **Usable output tuning span**: 5.5976 ns (code 127 − code 0) at FF, 5.5 ns
  lower bound met; 0.152 ns short of a 5.75 ns span. Rise chain range at FF
  is 5.6255 ns and fall chain range 5.5196 ns.
- **Step limit**: rise mean 101.58 ps at SS (< 200 ps); worst step 129.10 ps
  (rise SS), max/avg 1.27 (< 1.5). All corners/edges are monotonic.
- **Corner cap**: SS must be capped well below its 12.9 ns full range to
  avoid the 10 ns DQS period alias (tap delay crosses 10 ns at code 99), and
  the fixed RTL `MAX_TAP=51` is too narrow for the 5 ns center in TT/FF.
  Recommended integration change: corner-adaptive `MAX_TAP`/training code
  cap (TT useful ~≤88 chain codes; SS ~≤47 for the 5.75 ns output window and
  definitely < ~88 to stay under the 10 ns alias; FF up to 127). If a
  **5.75 ns minimum tuning span** is mandatory rather than absolute maximum,
  this macro is 0.152 ns short; a small load/cap or cell-delay increase would
  be needed, followed by rechecking the 200 ps SS step limit.

## 5. Limitations and open items

1. **Model correlation**: PEX transient vs post-PnR SDF differs 20–29 %
   (PEX slower); scoping already flagged 25–30 % SPICE/Liberty differences.
   No single model is signoff-grade until the Liberty/OpenSTA and extracted
   transistor-level correlation is closed.
2. **Output-code coverage**: full PEX transient output was run for 8 codes
   per corner; all 128 taps were run as tap nodes (rise+fall). Full 128-code
   output monotonicity is from the post-PnR SDF path model, not 128 PEX
   transient runs. A production signoff should run the full 128-code PEX
   sweep (preferably with a faster/reduced extraction or event-driven model).
3. **Extraction warnings**: 176 Magic warnings on fill/decap-style devices
   were accepted by RCX and archived; no independent foundry extraction
   comparison or 3D field solver was performed. No pad-ring, package, IR-drop,
   EM, Monte-Carlo mismatch, supply-noise or aggressor-coupling simulation.
4. **RTL contract**: `rtl/ddr_dqs_delay_adpll.sv` / `rtl/ddr1_top.sv` still
   carry `CELLS_PER_TAP=1`, `CELL_PS=63`, `MAX_TAP=51`; these were not edited
   in this macro task. Integration must update/adapt the search bound and
   corner cap as above; `CELL_PS=63` is close to the new PEX TT mean 65.66 ps
   but does not describe SS/FF or code-0 baseline.
5. **Code-0 offset and span**: `DQS_CAPTURE` at code 0 is not 0 ns; it is
   0.44–1.06 ns at the PEX corners due to the output mux tree. The usable
   span and absolute maximum are both reported above because they answer
   different system-budget questions.

## 6. Reproduction and archive

Archive `results/ihp130/dqs-line-macro-20261224/`:

- `final/` — LibreLane final GDS/LEF/SPEF/SDF/SPICE/netlist/metrics/render.
- `signoff/` — flow log, DRC/LVS/antenna/XOR logs and checker configs.
- `pex/` — raw `dqs_line_macro.rcx.spice`, sanitized `pex_san.spice`,
  `taps.json`, Magic RCX log/feedback, extracted `.ext`/`.res.ext`, config
  and generated structural Verilog.
- `sim/` — ngspice decks, logs, waveform data for tap rise/fall and selected
  output codes; reproduction scripts in `sim/scripts/`.
- `analysis/` — `tap_results_clean.json`, `tap_results_fall.json`,
  `out_results.json`, `sdf_paths.json`, `analysis_summary.json`.
- `SHA256SUMS` — SHA-256 over every archived file except `SHA256SUMS`.

Key reproduction commands are recorded in `sim/scripts/prepare_pex.py`,
`run_taps3.py`, `run_taps_fall.py`, `run_taps_fall_ss.py`, `run_out.py`,
`sdf_paths.py`, `summarize.py`, and `generator/ihp130_dqs_line_macro.py`.
