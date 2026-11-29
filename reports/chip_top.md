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

## Current flat-DRC residue (2026-11-29, post antenna-diode insertion)

The full flat deck reports **3 items, all ANT.16_i_ANT.4, nothing else** —
down from the 178-item baseline (170 ANT.4 + 7 ANT.5 + 1 DF.13_LV) of the
pre-insertion chip.  Every other family — DF.13/DF.14, CUP.2, M1.2a, M2.2a,
NW.2b, OFFGRID, the entire V1/V2/V3 via family, density — is exactly zero.

### Antenna repair: what was done and why it works

The mechanism was pinned down experimentally before any fix was attempted
(single-diode experiment on cmd_o[0]: 25 violations cleared by one stock
ANTENNACELL, positions across cavity/padring/core zones):

* the antenna deck evaluates connectivity **per metal layer at that layer's
  etch step**: at the Metal3 check the graph reaches only up to M3, so a
  driver drain whose escape needs M4/M5 is unreachable — the island feeding
  a receiver input gate has `DIODES_AREA=0` even though silicon is fully
  wired.  This is real plasma-induced-damage exposure, not an artifact.
* the relief budget is `ratio = 0.54·(2L+2w) / (garea + mf·darea) ≤ 400`
  with `mf=2` for thin gates; crucially **the nwell does not count** — only
  contact-connected n+/p+ diffusion does — so one stock `diode_2` instance
  contributes `darea = 0.44 µm²`, and long trunks need 1–5 parallel diodes
  **inside the same etch-time connectivity component**.
* `gf180mcu_as_sc_mcu7t3v3__diode_2` needs no rail connection: its
  anti-parallel junctions (p+ in floating nwell, n+ in psub) clamp the net
  directly; the rails exist only for row abutment.

`generator/emit_chip_diodes.py` implements this deterministically:

* **128 instances** of a custom `ant_diode_tap` cluster across 39 nets.
  The cluster is the stock diode_2 plus a library tap_2 at +1.6 µm, whose
  nwell overlaps the diode nwell by 0.38 µm into ONE merged nwell — required
  because DF.13_LV measures tap distance *through contiguous nwell*
  (separate wells can never satisfy it), and library cells carry no taps at
  all (DF.13/DF.14 fired 40+37 times on the first bare-diode attempt).
  The cluster standalone passes the comp deck with 0 violations.
* **per-component budgeting**: each net is decomposed into M3-etch-time
  connectivity components (correct GF180 5LM layer stack: M1=34 via1=35
  M2=36 pad=37 via2=38 **M3=42** via3=40 M4=46 via4=41 M5=81 — see
  `chip_geom.py` header; the router pickle uses the same numbering and
  gl38/40 entries are *via pads*, not wires).  Every component with
  ≥60 µm of M3 wire, every largest component, and every component adjacent
  to a tile/core pin boundary receives `ceil(per/352)` diodes (cap 5).
* bridges drop via stacked columns to M1 with 0.46 µm pads (0.07+
  enclosure, satisfies V*.3x/4x on both sides), zigzag-routed through the
  tap-free corridors of the cluster, validated against same-layer foreign
  metal (exact region booleans for the power overlay), tile/core bboxes,
  previously placed diodes (1.45 µm bbox margin covering NW.2b=1.4), and
  same-net near-misses (M1.2a applies regardless of net).

### The 3 remaining items — one island, honest residue

All 3 items share identical values (`per=414.5, ratio=622`) at
(x772–857, y930–934): **one connectivity island** feeding input gates of
the dq tile column.  It is a *pin-neck component*: its chip-level M3 wiring
is a ~300×3 µm filament corridor hard against the core's west wall, yet it
inherits the tile-internal M3 perimeter, so it violates at ratio 622 while
being geometrically too dense to host even one 3.6×4.8 µm diode cluster
(186/150 candidates rejected in a no-diode world — the corridor simply has
no 4×5 µm hole).  This is **not** a placement-scanner deficiency; it is an
architecture limitation:

* the correct fix is **router-level antenna jumpering** — carry the last
  few µm into receiver input pins on M4/M5 so the victim gates never sit
  in an M3-etch island at all (the standard industry technique), or
* a custom minimal-geometry ANTENNACELL (small n+/psub junction without
  the stock cell's tall dual-junction layout), which needs its own
  verification and is a design-change decision,
* an M3 neck-strap merging the victim island into the protected trunk
  island was implemented and **rejected**: the corridor admits no strap
  either, and partial injections caused M2.2a/V2.1 regressions (code
  retained, disabled, in `emit_chip_diodes.py`).

Until one of those is decided, the residue is real plasma-charging exposure
on one island affecting (at most) a few receiver gates of dq_i[5]/dq_i[7]
and must not be silently waived.

### DF.13_LV inverter — resolved

`dqoe_inv_tap` (inverter + tap_2 at +3.0 µm, merged nwell, rail-bridged)
replaced the bare inverter in `emit_chip_base.py`; it passes the comp deck
standalone with 0 violations and contributes zero items to the chip DRC.

### Layer-mapping incident (for the record)

The first diode-injection run (482 items) traced to a wrong layer map in
the insertion pass — gl38/40/42 were treated as M3/M4/M5 when they are
via2/via3/M3 in GF180 5LM, and pad=37 (the bond-pad opening) received
spurious shapes, which also fabricated 104 CUP.2 items.  After correction
all of those families returned exactly zero.  The authoritative stack is
now documented in `chip_geom.py` and the emitter header.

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

1. Close the last antenna island (3 items, dq tile pin-neck): decide
   between router-level M4/M5 jumpering into receiver pins versus a custom
   minimal ANTENNACELL.  Both are design decisions, not scanner tweaks.
2. ESD qualification still needs TLP data — unchanged, `capability_report.md`
   stays NO_GO regardless of chip-top progress.
