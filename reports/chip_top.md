# Chip-top assembly (1b) — GF180MCU SDRAM (revised 2026-11-29)

**Status: chip-top interconnect is built by a scripted deterministic router
on a placement-only base, with the power overlay drawn afterwards from the
same geometry source. Exact-geometry verification passes for all 62 routed
nets, the black-box top-level LVS reports **`Congratulations! Netlists match.`**
(re-verified after the final geometry fix, 2026-11-29 07:50),
and an independent metal-connectivity power audit reports CLEAN — no
power-domain bridging. Flat DRC is converged except for a small residue
split into (a) real architecture-level antenna exposure and (b) one tap-cell
geometry limitation; no fabricated “signoff” is claimed.**

> **Correction notice.** The previous revision of this report claimed the
> OpenROAD-routed interconnect was "verified clean" and that remaining
> residuals were density/antenna only. That claim was **false**: the merged
> chip GDS actually contained long cavity-crossing signal wires physically
> welded into the power mesh, plus a VDDIO–VSSIO strap bridge at pad 21
> (proven by `generator/audit_chip_power.py` negative control, which
> reproduces exactly those defects on the old merged GDS: 7 cavity
> long-lines inside power blobs + pad21 bridge → DEFECTIVE). OpenROAD's
> `DRT-0199 0 violations` only meant the *routing problem as presented to
> OpenROAD* was clean — it says nothing about what the downstream
> stream-out/merge steps physically produced, which is what silicon sees.
> The OpenROAD/stream-out path has therefore been abandoned for chip-top
> signal routing (user decision: scripted deterministic routing).

## Method — deterministic exact-occupancy routing

30 signal pads around a 1800×1800 µm die connect to the hardened
`sdram_phy_core` (274×292 µm). Pad pins sit at the ring periphery, core pins
at the core edge; routes cross the cavity. Instead of a production router,
the layout is assembled in four scripted passes sharing one geometry source
(`generator/chip_geom.py`):

1. **Base** (`emit_chip_base.py`) — the signed-off chip GDS stripped of all
   top-level shapes and via instances: exactly the 30 pad tiles + core macro
   + dq_oe inverter. Verified: 0 residual shapes, 32 kept instances.
2. **Route** (`emit_chip_route.py`) — exact-occupancy grid A* at 0.25 µm:
   every metal shape of the base plus the **complete power overlay**
   (identical geometry to what the merge pass draws later) is rasterized
   per layer with centerline-exclusion inflation (space + half-width +
   quantization guard); already-routed nets join the obstacle field.  Wire
   width 0.28 µm everywhere — the east core-pin column at 1.12 µm pitch is
   geometrically impossible for anything wider (0.28+0.28 fits exactly).
   Core pins receive **deterministic access filaments**: straight
   pin-width strips extending ~60 µm into the cavity — legal at any length
   because parallel same-width strips keep constant spacing — so the A*
   endpoints sit in open cavity and no transit wire ever needs to thread
   the pin comb.  Foreign pins/filaments are re-blocked per net;
   end-cap guards keep transit channels clear of cap protrusion zones.
3. **Merge** (`emit_chip_merge.py`) — draws exactly
   `chip_geom.overlay_boxes()`: perimeter VDDIO (M3) / VSSIO (M4) rings,
   right-edge taps, core/inverter power risers, via stacks.  Verifies the
   overlay intersects all 30 VDDIO and all 30 VSSIO pad straps.
4. **Fill/signoff** (`emit_chip_fill.py`, `emit_chip_lvs_view.py`,
   `sim/gf180_chip_top.sh`) — unchanged: seal ring + density fill, black-box
   LVS view (pin-only core/inverter/pad abstractions), flat DRC, black-box
   LVS.

Because the overlay is an obstacle *during* routing, signal wires can never
enter power metal; because the overlay is drawn *after* routing, no power
shape can ever weld onto a signal wire.  The original bridge mechanism is
removed structurally, not patched.

Connectivity intent (unchanged): `cmd/ck` pads drive OUT with OE_N tied to
VSSIO (per the schematic — the old flow left these floating, a defect);
`dq` pads use OUT/IN/OE_N; `dq_oe` core pin → inverter A; inverter Y →
`n_dq_oe` to all eight dq OE_N strips.

## Evidence

| check | result | artifact |
| --- | --- | --- |
| base assembly | 0 top shapes; 30 tiles + core + inverter; tile-internal dummy stripped (datatype 4), inverter retargeted to INV_Y=955 | `/tmp/chiptop_base.gds`, `emit_chip_base.py` self-check PASS |
| deterministic routing | **62/62 nets routed** (30 OUT + 8 IN + 8 dq_o + dq_oe + n_dq_oe + 22 OE_N ties) | `emit_chip_route.py` log |
| connectivity (exact geometry) | **62/62 nets fully connected, 0 problems**; missing nets are hard failures, not vacuous passes | `verify_chip_route.py` TOTAL: PASS |
| cross-net spacing (exact) | **0 violations** | `verify_chip_route.py` |
| signal vs power-overlay overlap | **0 violations** | `verify_chip_route.py` check 2b |
| via enclosure / via spacing | **0 / 0 violations** in exact-geometry router check | `verify_chip_route.py` |
| overlay ↔ straps | 30/30 VDDIO + 30/30 VSSIO intersected | `emit_chip_merge.py` |
| power audit (independent) | **CLEAN** — no cross-domain blobs, 0 cavity long-lines; negative control on the old merged GDS correctly reports DEFECTIVE | `audit_chip_power.py` |
| PU_OK/VDDIO/VSSIO patch ↔ trunk contact | **30/30 tiles hit, 0 misses** (empirical, all four rotations) | `/tmp/patch_audit.py` |
| black-box LVS | **PASS — `Congratulations! Netlists match.`** | `reports/gf180_chip_top_lvs.log`, `gf180_chip_top_lvs.lyrdb` |
| extracted vs schematic topology | 96/96 top nets compared by pin-aware incidence; only cosmetic naming differences remain (`VDD|VNW`, `VPW|VSS`, `VDD$1`/`VSS$1`) | `/tmp/lvs_pin_diff.py`, `reports/gf180_chip_top_extracted.spice` |
| flat DRC | **178 items total: 170 ANT.16_i_ANT.4 + 7 ANT.16_i_ANT.5 + 1 DF.13_LV, nothing else** — every geometric/density/fill family at zero | `reports/gf180_chip_top_drc.log`, `gf180_chip_top_drc.lyrdb` |

The power audit extracts connectivity blobs over Metal1–5 + Via1–4 by
seed-and-grow region booleans, independently of the router: the VDDIO blob
reaches all 30 VDDIO straps and touches zero VSSIO straps; the VSSIO blob is
symmetric; the blobs share no metal; no long thin cavity wires (the
signature of routed signal metal inside the power mesh) exist inside either
blob. Metal-only extraction cannot see through devices, so substrate
bridging remains the domain of full LVS — the signoff run is the authority.

## Current flat-DRC residue

The latest full flat-DRC state is intentionally reported as **residue**, not
as a hidden waiver:

* **ANT.16_i_ANT.4 / ANT.16_i_ANT.5** (170 + 7) — real antenna exposure.
  These are not extraction artifacts: the RDB values show small gate areas
  (about 1.68 µm² class), zero counted diode discharge (`DIODES_AREA=0`) on
  145 of the worst items, and ratios in the ~485–739 range against the 400
  limit.  Violation markers overlap the deterministic chip-top routes
  (cmd_o/ck_o/dq_o/dq_i/n_dq_oe).  The mechanism is the textbook one: long
  wires feeding receiver input gates have no discharge path when M3/M4 are
  plasma-etched, because driver-side diffusion only exists at M1 and the
  per-layer check is independent per etch step.  Repair options are the
  foundry-documented ones — jumper-style layer distribution in the router,
  or `gf180mcu_as_sc_mcu7t3v3__diode_2` insertion (1.12×3.92 µm ANTENNACELL,
  stock) — versus a documented waiver; this is a design decision, not a
  router defect.
* **DF.13_LV** — one well-tap proximity item on the standalone inverter.
  A single bare inverter cannot legally accept the required tap cell in the
  available geometry (proven geometrically); the correct fix is a future
  custom inverter+tap cluster or a placement/architecture change.
* **Cleared families (full flat deck, 2026-11-29 final):** DM*.3, DPF.x,
  DCF.x, density, M1.2a, M2.2a, V1.3d, V1.4a, V1.4c, PL.8, M*.4 — all zero.
  The complete full-deck total is **178 items: 170 ANT.16_i_ANT.4 +
  7 ANT.16_i_ANT.5 + 1 DF.13_LV, nothing else**.  The inverter via chain
  (V1.3d→V1.4a→V1.4c) was closed by deterministic geometry: VIA_Y center
  1.52 (bottom enclosure 0.13, trigger threshold 0.04) + ACC_Y_BRIDGE top
  1.70 (V1.4a needs 0.01, V1.4c needs 0.04; corner spacing to the dq_oe
  wire row 0.301 and to the A bridge 0.302, both >= 0.28).

## What was wrong before (for the record)

- OpenROAD detail-routed the interconnect correctly *as a DEF*, but the
  physical merge path (stream_out + power overlay) produced cavity-crossing
  signal wires inside the power mesh and a VDDIO–VSSIO bridge at pad 21.
  Reported "DRT 0 violations" was mistakenly treated as chip-level signoff
  evidence in the previous revision of this report.
- `cmd`/`ck` pad OE_N pins were left floating although the schematic ties
  them to VSSIO; the deterministic build routes the ties.
- East-column core pins (0.56 µm wide at 1.12 µm pitch) cannot be accessed
  by 0.4 µm wire: the old OpenROAD solution used 0.28 µm filaments, now
  adopted globally.

## Remaining work

1. Decide the antenna strategy: protection diodes/re-design versus a
   documented, risk-assessed waiver.  The current evidence says the
   violations are real, not DRC noise.
2. Resolve the single DF.13_LV inverter tap placement by a custom
   inverter+tap cluster or architecture change.
3. ESD qualification still needs TLP data — unchanged, `capability_report.md`
   stays NO_GO regardless of chip-top progress.
