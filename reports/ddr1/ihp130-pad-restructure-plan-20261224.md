# IHP130 DDR1 pad — merge/restructure plan (width, ESD branch, rail clamp)

Date: 2026-12-24
Branch: `ddr1-ihp130`
Status: **architecture/plan; implementation follows in batches 2/3. signoff=false.**

Inputs/baselines:
- Golden DQ PEX deck: `sch/pads/ihp130/sstl2_dq_pex_golden.spice`
  (`md5 07a8e696...`, verified against v18 reference to <=1 fs).
- Golden GDS/geometry: `results/ihp130/pad-golden-v18/pipe/`
  (`layout_metadata.json`, `sstl2_dq.gds`).
- ESD/Hi-Z errata: `reports/ddr1/ihp130-pad-hiz-esd-20261224.md`
  (golden ESD metal: positive **50.755 Ω** = 25.147 + 25.608; negative
  **28.624 Ω** = 3.831 + 24.793; rppd→PAD = 12.994 Ω).
- Rewire pitfalls: `reports/ddr1/ihp130-pex-rewire-closure-20261130.md`
  (TM1/TM2 orthogonality, via landing geometry, tap/trunk clearance).

---

## 1. Width budget (measured from golden GDS)

Golden top bbox: `-16.73 .. 126.03 µm` = **142.76 µm wide**
(`results/ihp130/pad-golden-v18/pipe/layout_metadata.json`, device boxes).

| Component (X, golden) | Extent (µm) | Derivation |
|---|---:|---|
| XDRVH bank0 | 23.62 | 27 fingers (w400/ng80 split into 3 banks by `bank_devices`) |
| XDRVH bank1 | 23.62 | |
| XDRVH bank2 | 22.84 | |
| XDRVL bank0 | 16.80 | w144/ng36 split into 2 banks |
| XDRVL bank1 | 16.80 | |
| XRDRIVER | 17.48 | series rppd 16u/0.3u cell |
| Inter-device gaps | 5 × 2.40 = 12.00 | fixed 2.4 µm pitch in `compute_x_positions` |
| **Driver-row span** | **133.16** | `-11.93 .. 121.23 µm`; device cells 121.16 + 5 gaps |
| Guard ring / boundary | 2 × 4.80 = 9.60 | guard offset 3.9 + half-width 0.7 + seal box 0.2 each side |
| **Total bbox** | **142.76** | 133.16 + 9.60 |

Non-driver rows are shorter than the driver row (RX rows <= ~114 µm M4
channel extent; ESD row currently only 28.52 µm of device boxes), so the
driver row + guard ring defines the 142.76 µm width.

### Options considered and chosen

| Option | Width saved | Cost / risk | Decision |
|---|---:|---|---|
| Move **XRDRIVER (17.48 + 2.40 gap)** into the existing ESD row (which has spare width) | **19.88 µm** | PAD/DRIVER connection now routes via row TM1/TM2 straps; must re-check rppd→PAD ≤13 Ω and probe TX/RX delay | **CHOSEN** |
| Reduce inter-block gap 2.4→1.8 µm (4 gaps in new driver row) | up to 2.4 µm | well/implant spacing and channel routing margins; saves little | deferred |
| Reduce guard offset/width | ~1–2 µm/side | latch-up/substrate tie rules; risk; small | rejected for now |
| Narrow driver devices (`w400/144` → smaller) | 10–30 µm | changes swing/delay and skew; previous sizing study showed w300 collapses swing; requires full re-characterization | rejected for now |
| Re-arrange XDRVH/XDRVL into extra vertical rows | up to ~70 µm | large depth increase; die depth cost; complex routing | deferred |

Chosen result (predicted):
- Driver row = XDRVH group 74.88 + gap 2.40 + XDRVL group 36.00 = **113.28 µm**
- New bbox width = 113.28 + 9.60 = **122.88 µm/pad**
- 32 signal pads total width: `32 × 122.88 = 3,932.2 µm` (**3.932 mm**),
  under the 4.0 mm target; saving **636.2 µm** vs golden
  `32 × 142.76 = 4,568.3 µm` (**−13.9 %**).
- Ring feasibility impact: QFN48 16 power pads + 4 corners at PDK 80 µm /
  180 µm would be `3932 + 1280 + 720 = 5932 µm` → die side ≥1.48 mm
  (improved from 1.64 mm, still >1.3 mm); with custom 50 µm power pads and
  100 µm corners `3932 + 800 + 400 = 5132 µm` → ≥**1.28 mm**, so the width
  reduction makes a ~1.3 mm ring feasible if power/corner cells are also
  compacted. This is a pad-ring follow-up, not claimed solved here.

ESD row budget after move (top-level blocks, left-to-right):
`XESDHI 13.06 + 2.4 + XESDLO 13.06 + 2.4 + XRDRIVER 17.48 + 2.4 + XCLAMP`
= 50.8 µm before XCLAMP; available header width is 113.28 µm, so XCLAMP
device boxes + internal gaps must stay <= **62.5 µm** (expected ~25–35 µm;
clamp devices are placed in the existing 37.05 µm-tall ESD row, so no
depth increase if their cell height <=37 µm).

---

## 2. ESD branch metal resistance

### 2.1 Measured bottleneck (golden v18)

`generator/ihp130_esd_metal.py` on golden PEX (`generator/ihp130_esd_metal.py`,
archive `results/ihp130/pad-hiz-esd-v18-20261224/metal/`):

| segment | golden Ω | dominant resistor (from `.res.ext`) |
|---|---:|---|
| PAD → DH_PAD | 25.147 | `R364 = 23.316 Ω`: `DL_PAD`-side 380 nm-wide M3 riser, (1.8,166.4)→(1.8,189.3) ~23 µm |
| DH_VDDIO → VDDIO | 25.608 | `R1189 = 23.243 Ω`: XESDHI VDDIO riser (same 380 nm M3 structure) |
| **positive total** | **50.755** | |
| VSSIO → DH_VSSIO | 3.831 | parallel mesh path |
| DL_PAD → PAD | 24.793 | `R315 = 23.319 Ω`: XESDLO PAD riser (380 nm M3, ~23 µm) |
| **negative total** | **28.624** | |
| rppd → PAD | 12.994 | output driver path, unchanged |

Root cause: `device_access()` for diode terminals calls `lift()` which
returns `rise_width=380 nm`; the row loop draws a ~23 µm vertical M3 riser
at 380 nm (≈60 squares × IHP M3 sheet) plus a single via3 at the top.
The 2 kV/1.5 kΩ HBM peak current is `2000/1500 = 1.333 A`; **1 Ω = 1.33 V**
at peak. To stay inside the 3.3 V HV rating at full peak would require
<2.5 Ω *including the PDK diode dynamic/rs*, which the `diodevdd_2kv`
model (rs≈289.6/area35 ≈ 8.3 Ω equivalent + junction) cannot meet. The
intermediate metal-only targets are therefore explicitly **positive
≤15 Ω, negative ≤10 Ω**; this removes the ~23 Ω riser dominance but does
not make the compact-model ESD clamp 3.3 V-compliant. `esd_verified` stays
false; realistic qualification still needs TLP/HBM silicon or foundry data.

### 2.2 Rewire plan

- Widen the diode-terminal M3 risers (same x, from terminal y to row M4
  channel; no new layer crossings):
  - upper diode `diodevdd_2kv` (XESDHI) terminals at x≈1.8/6.98/11.27 µm
    have ≥4.29 µm pitch → set riser width **3.0 µm**.
  - lower diode `diodevss_2kv` (XESDLO) terminals at x≈17.26/19.695/22.40 µm
    have 2.435 µm minimum pitch → set riser width **2.0 µm** (remaining gap
    0.435 µm > M3.e 0.24 µm / M3.b 0.21 µm).
- Branch all wide risers (`rise_width >= WIDE_RISER`) to
  `cut_array(3, x, y, 3, 3)` (9 parallel via3s) instead of a single cut.
  The 3×3 array spans ±525 nm, inside the 1200/1960 nm M4 channels.
- Predicted (linear scale from 380 nm):
  - XESDHI risers 23.3 Ω × 380/3000 ≈ **2.95 Ω** each
  - XESDLO PAD riser 23.3 Ω × 380/2000 ≈ **4.43 Ω**
  - positive ≈ 2.95 + ~1.8 + 2.95 + ~2.4 ≈ **10–11 Ω** (target ≤15)
  - negative ≈ ~4.4 + ~1.5 + parallel VSSIO path ≈ **8–10 Ω** (target ≤10)
- Residual series segments outside the riser (via2/single local M2, M4
  channel) remain; measured mesh2 values will be recorded, not assumed.

Common rewire pitfalls remain in force: M3/M4/TM1/TM2 layer orthogonality,
via arrays must actually land on their target metal, keep TM1 notch/space
and tap/trunk clearance (`tap_via_clear`, `tap_clear`) unchanged.

---

## 3. Rail clamp (VDDIO↔VSSIO and VDD↔VSS)

### 3.1 Options

| Option | Mechanism | Pros | Cons / evidence | Decision |
|---|---|---|---|---|
| **ggNMOS** (gf180 precedent 160 µm) | grounded-gate HV NMOS; snapback | compact, standard ESD | PDK/PSP models describe neither snapback nor second breakdown; gf180/ics55 is STUDY_ONLY; a DC/transient SPICE "pass" would be meaningless, ESD stress model cannot verify | **rejected** (no model-validatable claim) |
| **Diode string** | series `diodevdd/vss_2kv` cells | uses existing PDK diode cells; simple | each cell at 1.3 A has model rs + junction drop (~1 V + ~8 Ω for area 35); 3–5 series gives >15–40 V; normal 2.5 V leakage/trigger; not a low-R clamp | **rejected** |
| **Active RC-triggered clamp** | RC detector + inverter + large HV NMOS clamp between rails | PDK `sg13g2_IOPadIOVdd` uses exactly this (`RCClampResistor` ~126 kΩ, `RCClampInverter`, `Clamp_N43N43D4R` 190×4.4 µm = 836 µm NMOS); gate-driven channel, PSP-validatable, off at DC | needs RC cap, inverter, clamp area; false-trigger/power-ramp check; clamp MOS has no snapback model but acts in channel conduction | **CHOSEN** (distributed per pad, see below) |

### 3.2 Distributed per-pad vs ring-level centralized

- PDK reference clamp width is `190 × 4.4 µm = 836 µm` NMOS.
- Distributed **26 µm per pad** × 32 pads = **832 µm** total, matching the
  PDK reference total width without a dedicated huge cell.
- The clamp devices fit in the **already-spare width/depth of the ESD row**
  (~62 µm free after XRDRIVER move; ESD row height 37 µm set by the PDK
  diode cells), so **no pad width/depth increase**. A centralized 836 µm
  clamp cell would need its own ring footprint and long rail distribution;
  distributed clamps put ~26 µm of shunt next to each pad's local ESD
  diode/trunk, reducing rail IR in the ESD event.
- Cost/risk of distributed: 32 RC detectors/inverters and clamp gate
  leakage/cap on VDDIO/VSSIO; false-trigger risk during fast supply ramp.
  Mitigation: RC time constant ≥ ~100 ns (rhigh 1360 Ω/sq, w0.8/l25 ≈42 kΩ
  typ at TT; MOS-cap gate ≳1–2 pF), DC gate held at VSSIO through the
  inverter (PMOS on, NMOS off) so clamp is off at 2.5 V; SS/FF corners still
  checked. If the distributed trigger misbehaves in PEX, fall back to a
  single ring-level clamp cell (documented as residual).
- Proposed per-pad topology (uses only generator-supported MOS/res):
  `rhigh VDDIO→RC_NODE`, MOS capacitor (HV NMOS D=S=B=VSSIO, G=RC_NODE),
  HV inverter RC_NODE→CLAMP_G, clamp HV NMOS VDDIO→VSSIO with G=CLAMP_G.
  DC: RC_NODE=VDDIO → CLAMP_G=VSSIO → clamp off. Fast VDDIO rise: RC_NODE
  lags → inverter output high → clamp on for ~RC; then turns off.
  Clamp device/riser marked "heavy" (wide diffusion/via3/riser) for low
  conduction drop. This can only reduce VDDIO↔VSSIO stress; it adds no
  signal PAD path.
- **VDD↔VSS (core 1.2 V)**: signal-pad ESD diodes reference only
  VDDIO/VSSIO, so the per-signal-pad clamp does not address VDD↔VSS. A
  dedicated core-rail clamp belongs on the future power-pad/ring cell
  (LV devices, 1.2 V domain) and is deferred; adding a 1.2 V clamp inside
  signal pads would add useless capacitance and mis-coordinate domains.

---

## 4. Risk register / validation gates

| Change | Risk | Gate before accept |
|---|---|---|
| XRDRIVER moved to ESD row | DRIVER/PAD path resistance may rise; output timing shifts | DRC 0, LVS match, Magic PEX, `mesh2` rppd→PAD ≤13 Ω class, ss_low probe tx/rx/oe vs v18, tt/ff_high swing |
| Wider diode M3 risers | M3 spacing/notch DRC; extra capacitance on PAD/VDDIO/VSSIO may shift probe | DRC 0; `ihp130_esd_metal.py` positive ≤15 Ω / negative ≤10 Ω; probe swing still passes VREF±310 mV |
| Distributed RC clamp | false trigger / leakage / cap on rails; extra devices vs LVS; clamp gate layout DRC | DRC 0, LVS match; normal DC clamp off check (VDDIO=2.3–2.7 V, CLAMP_G low); PEX probe unchanged; optionally HBM stress check |
| TX-only sync | DM/DQ TX skew; width must stay ≤122.88 µm | same DRC/LVS/PEX/probe triangle; compare width/depth with DQ |
| Golden PEX replacement | downstream ESD/Hi-Z uses new deck | new PEX archived + md5; old golden kept in history; report the new values |

Batch 2 (DQ) and batch 3 (TX-only) each get their own commit and raw-data
archive. No signoff claim; clamp/ESD compact-model limitations remain.
