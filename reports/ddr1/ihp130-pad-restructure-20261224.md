# IHP130 DDR1 pad merge/restructure — batch 2 (DQ) + batch 3 (TX-only)

Date: 2026-12-24
Branch: `ddr1-ihp130`
Signoff: **false** (evidence-level PEX/probe/compact-model results only).

Commits:
- plan: `6dc2090` (`reports/ddr1/ihp130-pad-restructure-plan-20261224.md`)
- batch 2 DQ: `ff8a13b`
- batch 3 TX-only: final commit containing this report / TX schematic.

Raw archive: `results/ihp130/padring-restructure-20261224/`
(gitignored, persistent; `SHA256SUMS`, `md5sum.txt`, `summary.json`).
Updated golden DQ deck: `sch/pads/ihp130/sstl2_dq_pex_golden.spice`
(`md5 a18fe9abc3a7c89d559df486cc2db7e6`; also archived as
`results/ihp130/pad-golden-v2/`).

---

## 1. Width result

Measured from GDS / `layout_metadata.json` (golden v18 vs v2):

| Metric | Golden v18 | Restructured v2 | Delta |
|---|---:|---:|---:|
| DQ pad width (µm) | 142.76 | **122.88** | **−19.88 (−13.92 %)** |
| 32 signal pads total width (µm) | 4,568.3 | **3,932.2** | **−636.2 µm** (3.93 mm < 4.0 mm target) |
| DQ pad depth (µm) | 206.42 | 209.10 | +2.68 (clamp internal channels) |
| TX-only width (µm) | 142.76 | **122.88** | −19.88 |
| TX-only depth (µm) | 161.92 | 164.60 | +2.68 |

Width decomposition/decision: moving `XRDRIVER` (17.48 µm + 2.40 µm gap)
from the driver row into the ESD row reduced the driver-row span from
133.16 to 113.28 µm; guard/boundary remains 2×4.80 µm → 122.88 µm. The
ESD row has ample spare width and its height is set by the PDK diode
cells (37.05 µm), so clamp devices add no width; only the two new internal
clamp nets add 2.68 µm of channel height (depth).

---

## 2. ESD branch metal resistance (v18 vs v2)

`generator/ihp130_esd_metal.py` on PEX decks:

| Path | Golden v18 (Ω) | DQ v2 (Ω) | TX v2 (Ω) |
|---|---:|---:|---:|
| PAD → DH_PAD | 25.147 | **6.176** | 6.183 |
| DH_VDDIO → VDDIO | 25.608 | **7.506** | 7.177 |
| **positive total** | **50.755** | **13.682** | **13.360** |
| VSSIO → DH_VSSIO | 3.831 | **2.755** | 2.645 |
| DL_PAD → PAD | 24.793 | **6.116** | 6.125 |
| **negative total** | **28.624** | **8.871** | **8.770** |
| rppd → PAD | 12.994 | **11.280** | 11.286 |

Met plan targets: positive ≤15 Ω, negative ≤10 Ω, rppd→PAD ≤13 Ω
(actually improved). Root causes fixed:
- diode-terminal M3 risers widened 380 nm → 3.0 µm (XESDHI) / 2.0 µm
  (XESDLO);
- single via2 (9 Ω class) at diode terminals replaced with 4-cut via2
  array on an M2 landing;
- drive-row M4→M5 via4 arrays widened (3×3) for PAD; TM1 tap via4
  arrays 3×3; XRDRIVER 3.0 µm riser constrained to 2.3 µm to clear its
  own body terminal (3.0 µm shorted R2 to B in first attempt — caught by
  LVS and fixed);
- foreign-tap clearance added for TM1 trunks after the moved XRDRIVER
  exposed a PAD/DRIVER M5 overlap (caught by LVS and fixed).

---

## 3. Rail clamp selection and integration

Selection (analysis in plan): **distributed per-pad active RC-triggered
clamp** (`VDDIO→VSSIO`). ggNMOS rejected because the PDK/PSP models do
not describe snapback/second breakdown; diode strings rejected because
PDK diode cell dynamic+rs at 1.3 A cannot clamp at low voltage. The
active clamp follows the PDK `sg13g2_IOPadIOVdd` precedent
(`RCClampResistor` + `RCClampInverter` + `Clamp_N43N43D4R`, 190×4.4 µm =
836 µm total NMOS in the PDK cell).

Per-pad circuit (`ihp_sstl2_railclamp`, inside both DQ and TX schematics):
- `XRCLAMP` rhigh 0.8 µm × 30 µm (~51 kΩ typ) VDDIO→RC_NODE
- `XCCAP` HV NMOS MOS-cap 34 µm × 9.5 µm (ng=1) RC_NODE→VSSIO
- `XIP/XIN` HV inverter RC_NODE→CLAMP_G
- `XCLAMPN` HV NMOS 26 µm (l=0.45, ng=4) VDDIO→VSSIO gate=CLAMP_G

Distributed sizing rationale: 26 µm × 32 pads = **832 µm** clamp width,
matching the PDK 836 µm reference total, fitting inside the spare ESD-row
width with zero pad width/depth increase apart from 2.68 µm channel depth.

Integration checks (DQ v2 PEX):
- **Normal DC off**: with PU_OK=0, OE=0, PAD=0, VDDIO=2.5 V, tt 27 °C,
  VDDIO source current is −142.617 µA vs golden −142.657 µA (Δ = 0.04 µA,
  only clamp/resistor leakage; clamp is off; ~143 µA is existing RX bias).
- **ESD compact-model check** (`char_ihp130_esd.py`, tt, 2 kV/1.5 kΩ,
  `vddio_to_vssio`): VDDIO max **20.36 V** (v18 golden 29.31 V); still far
  above 3.3 V, so `esd_verified` remains **false** (compact model, no
  snapback/TLP/It2 claim; one scenario tt only). Clamp demonstrably turns
  on for fast VDDIO rise and lowers rail stress.

---

## 4. DRC / LVS / PEX

| Variant | DRC | LVS | PEX raw elements |
|---|---|---|---|
| DQ v2 (`ihp130_sstl2_dq`, 59 devices) | **0** | **Netlists match** | `{X:283, R:7738, C:2084}` |
| TX v2 (`ihp130_sstl2_tx`, 42 devices) | **0** | **Netlists match** | `{X:249, R:7330, C:1885}` |

PEX produced by existing KLayout DRC/LVS → Magic 8.3 → `pex_ihp130_dq.py`
pipeline. Raw logs/GDS/RC/netlists in
`results/ihp130/padring-restructure-20261224/{dq,tx}/`.

---

## 5. Three-corner validation (swing hard gate unchanged)

### DQ v2

| Corner | VOH (V) | VOL (V) | `tx_rise/fall` (ns, info) | `rx_rise/fall` (ns, info) | failures |
|---|---:|---:|---|---|---|
| ss_low | 1.647 | 0.650 | 1.788 / 1.899 | 1.402 / 1.615 | none |
| tt | 1.836 | 0.659 | 1.193 / 1.252 | 1.124 / 1.151 | none |
| ff_high | 2.016 | 0.684 | 0.888 / 0.920 | 0.936 / 0.901 | none |

SSTL-2 swing hard gate: ss_low limits VOH≥1.46 V / VOL≤0.84 V;
tt VOH≥1.56 / VOL≤0.94; ff_high VOH≥1.66 / VOL≤1.04 — all PASS.

SS_low `probe_runner` vs golden v18: `tx_rise` 1.788434 vs 1.765922 ns
(+22.5 ps), `tx_fall` 1.898683 vs 1.890796 (+7.9 ps), `rx_rise` +0.43 ps,
`rx_fall` +2.0 ps, `oe_off_h` +0.6 ps; `tx_low` 0.6504 vs 0.6325 V,
`tx_high` 1.6475 vs 1.6708 V. Swing remains comfortably inside the
window; delay change is informational per the retired 1.5 ns gate.

### TX-only v2 (DM/CK/A/BA/cmd)

| Corner | VOH (V) | VOL (V) | `tx_rise/fall` (ns, info) | failures |
|---|---:|---:|---|---|
| ss_low | 1.650 | 0.647 | 1.769 / 1.885 | none |
| tt | 1.839 | 0.655 | 1.180 / 1.242 | none |
| ff_high | 2.020 | 0.679 | 0.879 / 0.911 | none |

TX-only ESD metal matches DQ targets (`13.36 Ω / 8.77 Ω`, rppd→PAD
11.286 Ω). DM uses TX-only per user decision; at ss_low the TX-only char
TX delay is ~19/14 ps faster than the DQ v2 TX path — small vs the 2.0 ns
write per-side margin but recorded as a residual skew item.

---

## 6. Residual / unresolved

1. **ESD compliance is still not closed**: positive/negative metal targets
   met, but 1.333 A peak × 13.7 Ω is still ~18 V at the metal alone; the
   active clamp only reduced `vddio_to_vssio` 29.3→20.4 V in compact
   model. No TLP/HBM/It2, no snapback model, no foundry qualification;
   gate-oxide/rail stress over 3.3 V remains.
2. Distributed RC clamp validated only at DC-off + one tt ESD scenario;
   false-trigger across all corners / power-ramp rate is not exhaustively
   characterized. If distributed triggers prove problematic, fall back to
   ring-level centralized clamp.
3. Pad-ring assembly (VREF/power/corner/shared clamps), 1.3 mm QFN ring
   closure, and package RLC re-extraction remain next phase.
4. Core VDD↔VSS (1.2 V) clamp not added to signal pads (out of ESD path);
   must be on future power-pad/ring cell.
5. `TX-only` DM versus `DQ` TX path skew (~19 ps at ss_low) — acceptable
   for the 0.5 ns tDS/tDH budget now, but should be budgeted explicitly if
   TX-only sizing changes.

---

## 7. Traceability

- Plan: `reports/ddr1/ihp130-pad-restructure-plan-20261224.md` (`6dc2090`)
- Golden v2 archive: `results/ihp130/pad-golden-v2/` (`SHA256SUMS`)
- Combined archive: `results/ihp130/padring-restructure-20261224/`
  - `dq/` (same as pad-golden-v2: deck, probe, pipe, char 3 corners, ESD/mesh)
  - `tx/` (TX PEX deck, pipe, 3-corner char JSON, ESD metal/mesh)
  - `analysis/summary.json`, `analysis/tx_mesh2.json`,
    `analysis/dq_v2_esd_vddio_to_vssio_tt.json`, `analysis/v18_esd_metal.json`
  - `md5sum.txt`, `SHA256SUMS`
- Golden DQ deck authoritative file:
  `sch/pads/ihp130/sstl2_dq_pex_golden.spice`
  (`md5 a18fe9abc3a7c89d559df486cc2db7e6`)
