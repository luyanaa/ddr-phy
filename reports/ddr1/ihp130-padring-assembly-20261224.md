# IHP130 DDR1 pad ring assembly units (phase 3)

Date: 2026-12-24
Branch: `ddr1-ihp130`
Status: **cells implemented + DRC/LVS verified; ring feasibility calculated;
signoff=false.**

Archive: `results/ihp130/padring-assembly-20261224/` (`SHA256SUMS`,
`cells/`, `signal/`, `ring/ring_feasibility.json`, `vref/vref_decision.json`).

---

## 1. Power / ground / VREF / corner cells

Generator: `generator/ihp130_aux_pad_layout.py` (same foundry-backed
SG13G2 device masters as v2 pad; M3 risers → M4 channels → M5 trunks;
M5/TM1/TM2 bond-pad metal stack; guard ring + layer-189 boundary).
All dimensions are measured metadata bboxes.

| Cell | Ports | Width × depth (µm) | Devices | DRC | LVS |
|---|---|---:|---|---|---|
| `ihp130_pad_vddio` | VDDIO, VSSIO | **50.0 × 94.64** | reverse diode `diodevss_2kv` + v2 RC rail clamp (5 devices) | **0** | **match** |
| `ihp130_pad_vssio` | VDDIO, VSSIO | **50.0 × 94.64** | same rail clamp + reverse diode | **0** | **match** |
| `ihp130_pad_vdd` | VDD, VSS | **50.0 × 67.50** | 1.2 V-core rail clamp (HV-device RC clamp, 5 devices) | **0** | **match** |
| `ihp130_pad_vss` | VDD, VSS | **50.0 × 67.50** | same core rail clamp | **0** | **match** |
| `ihp130_pad_vref` | VREF, VDDIO, VSSIO | **50.0 × 123.78** | 2 pad diodes (`diodevdd_2kv`+`diodevss_2kv`) + v2 RC rail clamp; no driver/RX | **0** | **match** |
| `ihp130_pad_corner` | 4 rail L-shapes (labels VDDIO/VSSIO/VDD/VSS) | **95.2 × 95.2** | no devices; 4 nested M5 L-rails + guard ring | **0** | n/a (DRC only) |

Width target ≤50 µm met for all five pad cells. Bond-pad metal is a
16 × 16 µm M5/TM1/TM2 stack over the pad-net trunk, stitched with
TV1/TV2; the corner is a four-rail nested M5 L with guard ring.

### 1.1 VDDIO/VSSIO pad clamp

Reuses the v2 distributed `RCLAMP`/`CCAP`/inverter/`CLAMPN` (26 µm clamp
NMOS) design plus a reverse `diodevss_2kv` across VDDIO/VSSIO. The 16
power/ground pins in QFN48 map to 4 VDDIO + 5 VSSIO + 3 VDD + 3 VSS;
the same cell family covers all of them.

### 1.2 VDD↔VSS core 1.2 V clamp — design tradeoff

The core-rail clamp uses **HV (3.3 V-rated) devices** even though it sits
on the 1.2 V rail: a rail ESD excursion must not appear directly across a
thin 1.2 V oxide, and HV devices retain 3.3 V-rated drain/oxide margins.
The cost is lower 1.2 V gate overdrive, so the clamp NMOS is sized larger
(80 µm total width, ng=4) and the RC/MOS-cap detector uses HV devices.

Schematic bench at tt/27 °C/VDD=1.2 V (20 ns transient, PEX not run for
aux cells): DC-off current `i(vdd) = −4.99 pA` — far below the earlier
LV-device trial (74 nA at the same bias). The design is a functional/
layout-verified clamp cell; no ESD/TLP qualification is claimed.

---

## 2. VREF decision and implementation

Quantitative comparison (`vref/vref_decision.json`):

| | **Board VREF + clamp-only entry pad** | **On-die `ihp130_sstl2_vref`** |
|---|---|---|
| Implemented? | **Yes** — `ihp130_pad_vref`, 50 × 123.78 µm (6,189 µm²) | schematic only (`sch/pads/ihp130/sstl2_vref.spice`) |
| Area | 6,189 µm² pad cell; no on-chip source | estimated **~3,500–5,000 µm²** (MIM 40×40 = 1,600 µm² alone) + still needs VREF pin/bypass entry; no layout/PEX; `cap_cmim` not supported by current dq device builder |
| Static current | none added (pad clamp DC off; diode leakage pA–nA) | **−296.3 µA** from VDDIO at tt/2.5 V (measured DC op) ≈ 0.74 mW |
| DC accuracy | external reference budget | 1.242174 V vs 1.25 V ideal → **−7.83 mV (−0.63 %)** at tt nominal; no mismatch/PVT/PEX data |
| PSRR / noise | board-referred; needs external bypass/distribution | not established: AC small-signal simulation gave no usable data; VDDIO ripple couples via divider/bias; resistor/MOS noise unquantified |
| Complexity | low: pad only, already DRC0/LVS match | high: cap_cmim PCell/extraction, startup/stability (Miller cap), mismatch/PVT/PSRR closure |

**Recommendation and implemented choice: board-level VREF with the
clamp-only entry pad** (`ihp130_pad_vref`: two pad ESD diodes to
VDDIO/VSSIO + v2 rail clamp, no drive/RX; DRC 0, LVS match, 50 × 123.78
µm). Reasons: it matches the existing system assumption
(`sstl2_dq.spice`: VREF is distributed board reference after separate
entry pad), adds no 296 µA quiescent current or unverified analog IP, and
avoids cap_cmim layout/extraction and PSRR/noise closure. On-die source
remains a documented future option if board VREF is unavailable.

---

## 3. Ring assembly feasibility (QFN48, actual cell sizes)

Script: `generator/ihp130_ring_assembly.py`;
result: `results/ihp130/padring-assembly-20261224/ring/ring_feasibility.json`.
Assumptions: pad-to-pad/corner gap **2.0 µm**; corner cell 95.2 µm;
existing core rectangle 645.61 × 664.33 µm (packaging report) for the
depth bound only. Old QFN48 coupon pad pitch 114 µm is **not compatible**
with the 122.88 µm signal cell (`min pitch 124.88 µm`) — the old coupon
bondplan/RLC must be re-extracted if this pad family is used.

### 3.1 Fixed QFN48 pinout sides (`reports/ddr1/qfn48_pinout.csv`)

| Side | Signal pads | Power/ref pads | Pad-run width (µm) | Die side needed = run + 2×corner (µm) |
|---|---:|---:|---:|---:|
| W | 7 (CK/CK#/CKE/CS#/RAS#/CAS#/WE#) | 5 (VDDIO,VSSIO,VREF,VSS,VDD) | 1,136.16 | 1,326.56 |
| S | 12 (A0–A11) | 0 | 1,500.56 | **1,690.96** |
| E | 3 (A12,BA0,BA1) | 9 (power) | 844.64 | 1,035.04 |
| N | 10 (DQ0–7,DQS,DM) | 2 (VSSIO,VDDIO) | 1,354.80 | 1,545.20 |

**Fixed-pinout ring lower bound: 1,690.96 µm square** (S side with 12
signal pads is the binding side). Depth-only bound with existing core is
only 974.81 × 1,038.03 µm, so perimeter dominates. This is above the
1.28–1.3 mm target.

### 3.2 Rebalanced mapping draft (package pinout change required)

Assign **8 signal + 4 power per side** (32 signal + 16 power total; e.g.
W: CK,RAS#,A1,A5,A9,BA0,DQ2,DQ5 + VDDIO/VSSIO/VSSIO/VSS; S:
CK#,CAS#,A2,A6,A10,BA1,DQ3,DQ6 + VDDIO/VSSIO/VDD/VSS; E:
CKE,WE#,A3,A7,A11,DQ0,DQS,DQ7 + VDDIO/VSSIO/VDD/VSS; N:
CS#,A0,A4,A8,A12,DQ1,DQ4,DM + VDDIO/VSSIO/VDD/VREF):
- each side pad run = `8×122.88 + 4×50 + 13×2.0 = 1,209.04 µm`
- die side lower bound = `1,209.04 + 2×95.2 = 1,399.44 µm`

Still **≥1.40 mm**, not 1.3 mm. At 1.30 mm die with 2 µm gaps and
95.2 µm corners, maximum signal pad width is **110.45 µm** (current
122.88 µm must shrink ~10 %, or corners shrink, or 1.4–1.7 mm die is
accepted). The 1.28–1.3 mm goal is therefore **not closed** with the
current 122.88 µm signal pad: next options are (a) 1.4–1.7 mm die +
new QFN48/QFN64 bondplan/RLC, (b) shrink signal cell width to ≤110 µm
(with timing/ESD re-validation), (c) shrink corner cell.

### 3.3 TM2 rail continuity and resistance accumulation

TM2 sheet = 0.011 Ω/sq. Ring-level TM2 bus is assumed continuous around
the perimeter; power pads/corner stitch orthogonal segments via
TV1/TM1/TV2 transitions. Worst pad distance to the nearest same-side
supply pad and bus resistance (fixed QFN48 pinout):

| Side / rail | Worst distance (µm) | R at 2.4 µm TM2 bus (Ω) | R at 10 µm TM2 bus (Ω) |
|---|---:|---:|---:|
| W worst (VDD) | 1,045.7 | 4.793 | 1.150 |
| S (no local power pad) | 687.8 | 3.153 | 0.757 |
| E worst (VSS) | 494.2 | 2.265 | 0.544 |
| N worst (VDDIO) | 1,264.4 | **5.795** | **1.391** |

At the 2.4 µm signal-pad TM2 trunk width, accumulated rail R reaches
~5.8 Ω worst (N side); a 10 µm ring bus cuts that to ~1.4 Ω. The ring
should add a ≥10 µm TM2 perimeter bus (or more power pads near long
signal runs, especially N side where VDD/VSS have no local pad). The
corner cell currently provides DRC-clean M5 L-rails; the full-ring TM2
bus + TV1/TM1/TV2 transition vias at corners is a next-phase assembly
item (not yet generated/DRC'd as a full ring).

---

## 4. Verification status / unresolved

- Power/VREF cells: DRC 0 + LVS match; corner: DRC 0 (no LVS requirement).
- No full ring GDS / ring-level DRC/LVS/PEX was generated; ring math is
  cell-size/geometry-level only.
- Corner TM2 continuity/vias not implemented in corner cell (M5 L-rail
  only; ring TM2 bus transition still needs assembly).
- Board VREF recommendation rests on measured 296 µA / −7.8 mV on-die
  source data and missing AC/PSRR data; if board VREF is unavailable,
  on-die source needs cap_cmim layout + PSRR/mismatch closure.
- Core clamp uses HV devices; no ESD stress simulation on the 1.2 V core
  pad cell yet (normal DC-off only).
- QFN48 pinout rebalance changes package net assignment; old 114 µm-pitch
  coupon is obsolete for this pad width.
