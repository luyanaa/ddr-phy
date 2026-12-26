# IHP130 DDR1 chip assembly — core↔pad routing pass (2026-12-26)

Status: **global-route chip assembly + connectivity evidence**.  Detailed
route / DRC / LVS / PDN / EMIR are **not** signoff and were not completed.

Inputs (already validated, not re-derived):

- Hardened core: `flow/runs/ihp130-ddr1_top-v2/final/`
  (`nl/ddr1_top.nl.v`, 647.055 × 665.775 µm).
- Pad-ring GDS: `results/ihp130/padring-gds-20261225/ihp130_padring.gds`
  (1680 µm, 52 cells, DRC/LVS clean standalone).
- Pad / delay macro LEFs: `flow/ihp130_chiptop_build/macro/*.lef`.
- Floorplan draft: `flow/ihp130_chiptop_build/chiptop_floorplan_draft.def`
  (54 components: core + 52 pads + `dqs_line_macro`).

## 0. SDC 0.069 recheck (core only, no re-PnR)

Method: same `OpenROAD.STAPostPNR` corner script as the v3 recheck, on the
same final v2 core netlist + SPEF, with `CHANNEL_SKEW` updated from 0.068 to
0.069 ns in `flow/ddr1_top_realio_pkg.sdc`.  Raw logs:
`results/ihp130/chipasm-20261226/sta-0.069/`.

| Corner | v3 setup WNS (ns) | v4 (0.069) setup WNS (ns) | Δ setup (ns) | v3 hold WNS (ns) | v4 (0.069) hold WNS (ns) | Δ hold (ns) |
|---|---:|---:|---:|---:|---:|---:|
| `nom_fast_1p32V_m40C` | `+1.650761` | `+1.649761` | `-0.001000` | `+0.084637` | `+0.083637` | `-0.001000` |
| `nom_slow_1p08V_125C` | `+0.858701` | `+0.857701` | `-0.001000` | `+0.414882` | `+0.413882` | `-0.001000` |
| `nom_typ_1p20V_25C` | `+1.362384` | `+1.361384` | `-0.001000` | `+0.202429` | `+0.201429` | `-0.001000` |

All three corners still have **TNS = 0**, **setup/hold violation count = 0**,
and **max slew / fanout / cap violation count = 0**.  The 1 ps WNS shift is
exactly the 0.068→0.069 ns channel-skew bump.  **No new violations.**

## 1. Core abstract LEF

The hardened core already has a `magic-writelef` abstract at
`flow/runs/ihp130-ddr1_top-v2/final/lef/ddr1_top.lef` (161 pins).  For the
router we additionally generated an OpenROAD `write_abstract_lef` view of the
final core DEF and removed the OBS rectangles that overlap core pin shapes:

- `flow/ihp130_chiptop_build/macro/ddr1_top_abstract.lef`
- 161 pins, size 647.055 × 665.775 µm.

This is an integration abstract, not a signoff LEF.

## 2. Chip assembly netlist

`flow/ihp130_chiptop_build/emit_chip_asm.py` generates a linkable Verilog
netlist from the floorplan draft DEF and the ring metadata:

- `flow/ihp130_chiptop_build/ddr1_chip_asm.v` (source netlist)
- `flow/ihp130_chiptop_build/ddr1_chip_asm_flat.v` (Yosys-flat form used by
  OpenROAD `link_design`)

It instantiates:

- `ddr1_top` hardened core macro,
- 52 pad-cell macros from the 1680 µm ring (32 signal + 16 power + 4 corner),
- 1 `dqs_line_macro` DQS delay macro.

Board/system-side signals (`sys_clk`, `ck`, `ck90`, `rst`, `cmd_*`, `w_*`,
`r_*`, status outputs) are **not** routed in this pass and are left
unconnected in the core instance; they are not part of the core↔pad signal
set.  Pad macro `OE` / `PU_OK` are tied to the `vddio` power net as a
structural placeholder; a later batch should drive them from the real board
or wrapper logic.

## 3. Assembly / global route

OpenROAD script: `flow/ihp130_chiptop_build/chipasm_global_route.tcl`.

Steps performed:

1. Read tech LEF + core abstract LEF + `dqs_line_macro.lef` + the 8 pad-cell
   LEFs.
2. `read_verilog` the assembly netlist, `link_design ihp130_chiptop_floorplan`.
3. `read_def -floorplan_initialize` the floorplan draft (54 components).
4. Mark `vdd` / `vddio` as `POWER` and `vss` / `vssio` as `GROUND`, and set
   them `special` so the signal router does not try to route them.
5. `make_tracks`, `set_routing_layers -signal Metal1-TopMetal2`, and
   `set_macro_extension 2`.
6. `global_route -congestion_iterations 30 -allow_congestion -verbose`.
7. `write_def` / `write_db` the global-route result.

Result (from `chipasm_global_route.log`):

- **51 nets routed**, 696 vias, total wirelength 91425 µm.
- Final congestion: **0 overflow** on every layer
  (Metal1..TopMetal2 all 0 / 0 / 0).
- Global route runtime 4 s.
- Output: `results/ihp130/chipasm-20261226/chipasm_global_route.def`
  and `chipasm_global_route.odb`.

## 4. Core↔pad connectivity evidence

The same OpenROAD log dumps, for every net with core / pad / macro iterms,
how many of each are attached:

- **51 signal nets** total in the assembly netlist.
- **44 core↔pad signal nets** have both a core iterm and a pad iterm:
  `dq_i[0..7]`, `dq_o[0..7]`, `dq_oe`, `dm`, `dqs_o`, `dqs_oe`, `pad_ck`,
  `pad_ck_n`, `cke`, `cs_n`, `ras_n`, `cas_n`, `we_n`, `a[0..12]`,
  `ba[0..1]`.
- **4 core↔macro-only signal nets** connect the core to the DQS delay macro
  but not directly to a pad: `dqs_capture`, `dqs_tap_value[0..6]`.
- **1 pad↔macro-only signal net** connects the DQS pad receiver to the DQS
  delay macro input: `dqs_pad_in`.
- Power/reference nets are present in the netlist but were not routed:
  `vdd` (core + 42 pad + 1 macro iterms), `vss` (core + 10 pad + 1 macro),
  `vddio` (111 pad iterms), `vssio` (46 pad iterms).
- This is **connectivity evidence at the netlist/ODB level**, not a
  DRC/LVS signoff.  It does not prove the physical route is DRC-clean.

## 5. Detailed-route / DRC status

A `detailed_route` attempt is archived as
`results/ihp130/chipasm-20261226/chipasm_detailed_route_attempt.log`.  It
fails at the router's grid check:

```
[ERROR DRT-0416] Term OUT contains offgrid pin shape.
Pin shape ( 162740 24737 ) ( 163260 25257 ) is not a multiple of the
manufacturing grid 5.
```

Cause: the pad-cell LEFs expose pins on Metal5 at 1 nm-granularity
coordinates; after the ring orientations and placements, several absolute
pin shapes are not multiples of the 5 nm manufacturing grid, so
TritonRoute refuses to route them.

**Consequence**: no detailed route, no DRC report, no LVS.  This pass is
therefore **global-route + connectivity evidence only**.

## 6. PDN status

Power nets (`vdd`, `vss`, `vddio`, `vssio`) are connected in the netlist and
marked special, but **no PDN was generated or stitched**.  The ring rails and
the core PDN are not yet physically connected.  This is the next batch:

- generate a chip-level PDN that ties the ring rails to the core `VPWR` /
  `VGND` pins and the DQS macro `VPWR` / `VGND` pins,
- then run IR/EM analysis.

## 7. Archive

- `results/ihp130/chipasm-20261226/`
  - `sta-0.069/` (3-corner core STA recheck with 0.069 ns channel skew)
  - `ddr1_chip_asm.v`, `ddr1_chip_asm_flat.v`
  - `ddr1_top_abstract.lef`
  - `chipasm_global_route.def`, `chipasm_global_route.odb`
  - `chipasm_global_route.log`
  - `chipasm_detailed_route_attempt.log`
  - `README.md`, `SHA256SUMS`

Tracked changes in this pass:

- `flow/ddr1_top_realio_pkg.sdc` (`CHANNEL_SKEW` 0.068 → 0.069, validated).
- `flow/ihp130_chiptop_build/emit_chip_asm.py`
- `flow/ihp130_chiptop_build/ddr1_chip_asm.v`
- `flow/ihp130_chiptop_build/ddr1_chip_asm_flat.v`
- `flow/ihp130_chiptop_build/macro/ddr1_top_abstract.lef`
- `flow/ihp130_chiptop_build/chipasm_global_route.tcl`
- `flow/ihp130_chiptop_build/chipasm_detailed_route_attempt.tcl`
- this report.

---

# 2026-12-26 update — offgrid fix + detailed route + PDN attempt

## 8. Offgrid root cause and fix

The earlier `DRT-0416 Term OUT offgrid pin shape` was **not** a pad-LEF
coordinate problem.  The pad LEF pin/OBS coordinates are already on the
5 nm manufacturing grid.  The real cause was that the floorplan draft DEF
placed the ring cells at **micron-scaled coordinates** (e.g. `( 0 1584 )`
instead of `( 0 1584000 )`), so the absolute pin coordinates ended up off the
manufacturing grid by a few nm.

Fix: the floorplan DEF is now generated from the ring metadata with all
placement origins snapped to the 5 nm grid
(`flow/ihp130_chiptop_build/emit_chip_floorplan.py`).  After the fix the
detailed router no longer reports offgrid pin shapes:

```
[INFO DRT-0199]   Number of violations = 0.
```

## 9. Detailed route and DRC

`flow/ihp130_chiptop_build/chipasm_detailed_route.tcl` now completes:

- global route 51 nets, 0 overflow;
- detailed route **0 violations**
  (`[INFO DRT-0199]   Number of violations = 0.`);
- `chipasm_drc.rpt` is **empty (0 DRC errors)**;
- routed DEF/ODB archived:
  `results/ihp130/chipasm-20261226/chipasm_detailed_route.def` / `.odb`.

Antenna check (`check_antennas`) finds **1 net / 1 pin violation** on
`dqs_tap_value[6]` (Metal3 / Metal4 cumulative area ratio).  This is a
structural-pass antenna result, not a signoff; a later batch should add a
diode or re-route the net.

## 10. PDN stitching (partial)

`flow/ihp130_chiptop_build/chipasm_pdn.tcl` generates a PDN that stitches the
**core `vdd` / `vss` rails to the pad-cell `VDD` / `VSS` pins**:

- `define_pdn_grid -name chip_grid -voltage_domain CORE -pins {TopMetal1 TopMetal2}`
- TopMetal1 / TopMetal2 stripes for `vdd` / `vss`
- `add_pdn_ring ... -connect_to_pad_layers Metal5 -nets {vdd vss}`

Result: `chipasm_pdn.def` / `.odb` show `vdd` / `vss` connected to the core
`VPWR` / `VGND` pins and to the pad-cell `VDD` / `VSS` pins
(see `chipasm_pdn.def` lines ~1002-1023).

**Not done**: the `VDDIO` / `VSSIO` rails are still **not geometrically
stitched**; they exist only as netlist nets without PDN geometry.  OpenROAD's
`pdngen` does not currently let us define a second voltage domain for
`vddio`/`vssio` in this assembly, so they are left for a later batch.

## 11. IR / EM

`analyze_power_grid` was attempted on the partial PDN.  It fails with
`PSM-0069 Check connectivity failed on vdd` because the `VDDIO` / `VSSIO`
rails and some pad power pins are not yet connected by PDN geometry.  So
**no IR/EM numbers are reported**.  This is the next batch after the
`VDDIO`/`VSSIO` stitching is done.

## 12. Updated archive

- `results/ihp130/chipasm-20261226/`
  - `chipasm_detailed_route.def` / `.odb`
  - `chipasm_detailed_route.log`
  - `chipasm_drc.rpt` (empty = 0 DRC)
  - `chipasm_antenna.rpt`
  - `chipasm_pdn.def` / `.odb` / `.log`
  - `chipasm_global_route.def` / `.odb` / `.log`
  - `sta-0.069/`
  - `README.md`, `SHA256SUMS`

Tracked changes in this update:

- `flow/ihp130_chiptop_build/emit_chip_floorplan.py` (new floorplan DEF
  generator with 5 nm grid snapping)
- `flow/ihp130_chiptop_build/chiptop_floorplan_draft.def` (regenerated)
- `flow/ihp130_chiptop_build/chipasm_detailed_route.tcl` (new)
- `flow/ihp130_chiptop_build/chipasm_pdn.tcl` (new)
- this report.

---

# 2026-12-26 update 2 — antenna fixed, top-level GDS DRC, IR/EM attempt

## 13. Antenna fix

The earlier single `dqs_tap_value[6]` antenna violation was closed by
inserting the IHP SG13G2 antenna cell `sg13g2_antennanp` into the core
area and re-routing:

- `flow/ihp130_chiptop_build/chipasm_detailed_route.tcl` now creates rows over
  the core area (`make_rows -core_area {300.0 300.0 1380.0 1380.0}`),
  runs `global_route`, `repair_antennas sg13g2_antennanp`, then
  `detailed_route` and `check_antennas`.

Result:

```
[INFO ANT-0002] Found 0 net violations.
[INFO ANT-0001] Found 0 pin violations.
```

The antenna diodes are placed inside the guard-ring gap between the
guard ring and the DQ pad edge (`chipasm_detailed_route.def` contains two
`sg13g2_antennanp` instances).

## 14. Top-level GDS DRC (assembly)

The assembly detailed-route DEF was streamed out to GDS and run through
KLayout SG13G2 DRC (`main` deck, no recommended rules):

- input: `results/ihp130/chipasm-20261226/chipasm_detailed_route.klayout.gds`
- top cell: `ihp130_chiptop_floorplan`
- report: `results/ihp130/chipasm-20261226/klayout_drc/chipasm_drc.lyrdb`
- summary: `klayout_drc/chipasm_drc_summary.json`

**14487 DRC items** total, dominated by contact/gate spacing rules
(`Cnt.b 6738`, `CntB.a 1953`, `CntB.h1 1442`, `CntB.a1 1253`, `Cnt.g1 576`,
`Cnt.g2 446`, `V1.b 628`, `Cnt.d 539`, etc.).

This is **not** a signoff and is dominated by pad-cell GDS geometry and
routing interactions; the standalone pad-ring GDS is DRC-clean.  A later
batch must merge the pad-ring GDS directly into the assembly or trim the
pad-cell GDS to reduce these.

## 15. IR / EM attempt

`analyze_power_grid -net vdd -source_type FULL` on the partial PDN still
fails with

```
[ERROR PSM-0069] Check connectivity failed on vdd.
```

because many pad-cell `VDD`/`VSS` pins and the DQS macro `VPWR`/`VGND` pins
are not yet connected by PDN geometry.  Therefore **no IR/EM numbers are
reported**.

## 16. What was not done (updated boundary)

- `VDDIO` / `VSSIO` PDN stitching is still not geometrically complete.
  OpenROAD's `pdngen` does not support a second voltage domain in this
  macro-only assembly; the pad-ring GDS must be merged into the assembly or
  a manual Metal5/TM2 strap must be created.
- Full-chip LVS is not done.  The assembly has pad macros + core macro and
  no flat netlist to compare against.
- No EM/IR signoff numbers.

## 17. Updated archive

- `results/ihp130/chipasm-20261226/`
  - `chipasm_detailed_route.def` / `.odb` / `.log`
  - `chipasm_detailed_route.klayout.gds`
  - `chipasm_drc.rpt` (empty = 0 DRC)
  - `chipasm_antenna.rpt` (0 violations)
  - `chipasm_pdn.def` / `.odb` / `.log`
  - `chipasm_global_route.def` / `.odb` / `.log`
  - `klayout_drc/chipasm_drc.lyrdb` / `chipasm_drc_summary.json` / `chipasm_drc.log`
  - `sta-0.069/`
  - `README.md`, `SHA256SUMS`

---

# 2026-12-26 update 3 — assembly GDS rebuild, flat DRC 0, PDN physical stitching

## 18. Root cause of the 14487 GDS-DRC hits and the rebuild

The 14487 hits were **real geometry violations caused by an assembly bug**,
not design defects:

* every pad LEF is *rebased* by its own `bbox_nm[:2]` relative to the raw
  pad GDS (`LEF = raw − bbox_min`, see
  `flow/ihp130_chiptop_build/macro/ihp130_pad_lefs_manifest.json`);
* the LibreLane `stream_out.py` flow replayed the **raw pad GDS at DEF
  placements**, so every pad was shifted by its own `bbox_min`
  (−16.73 µm, −4.9 µm for r0 DQ/TX, rotated values for the other sides);
  adjacent pads overlapped by ≈ 9.9 µm and 14486 of the 14487 hits fell in
  14 pad-overlap windows (`Cnt.b 6738`, `CntB.a 1953`, …).  The archived
  GDS was also stale (missing the two `sg13g2_antennanp` diodes and losing
  the ring top-level shapes because every macro had been replaced by an
  empty "dummy" cell, see `chipasm_streamout.log`).

### Rebuild (`flow/ihp130_chiptop_build/build_chipasm_gds.py`)

Chosen path: **ring-native GDS merge** (not re-origin-ing every pad GDS).

1. `results/ihp130/padring-gds-20261225/ihp130_padring.gds` is the
   authoritative ring: its top cell already contains all 52 pad cells, the
   guard ring, the four TM2 rails, all pad power branches, TM2 pins and
   labels at ring-native coordinates.  The top cell is copied into the
   assembly and shifted by **+840 µm / +840 µm** so the die is 0..1680 µm.
2. `ddr1_top.gds` (v2, 647.055 × 665.775 µm) and `dqs_line_macro.gds`
   are overlaid as full cell trees at their DEF placements.
3. The detailed-route DEF is streamed to a **route-only GDS**
   (`chipasm_route_only.klayout.gds`, macro cells left empty) and that
   cell is overlaid at the die origin — this adds the top-level wires and
   vias without re-instantiating any pad GDS.
4. The two `sg13g2_antennanp` diodes placed by `repair_antennas` are taken
   from the core GDS cell library and placed at the DEF coordinates.

The raw pad GDS is **never** replayed at DEF placements, so the
LEF↔GDS rebase error cannot occur.

### Detailed-route update

* `chipasm_detailed_route.tcl` now adds the ring top-level metal as
  **routing obstructions** (`flow/ihp130_chiptop_build/ring_obstructions.tcl`,
  generated by `emit_ring_obstructions.py`) and restricts signal routing to
  `Metal1-Metal5`, so signal wires can no longer short the ring power
  branches on Metal5 (the five 1.2 µm² M5 overlaps found by the oracle) or
  cross the ring TM1 branches.  It also moves the DQS macro **inside the
  guard-ring top margin** (`y = 1285 µm`): at the previous placement
  (y = 1385 µm) the macro's TopMetal2 VPWR/VGND straps overlapped the VSS
  and VDD rails of the ring by 1.38 µm / 1.02 µm.
* Reroute result: **0 DRC violations**, **0 antenna violations**
  (`chipasm_detailed_route.log`, `chipasm_antenna.rpt`); the dq_oe M5
  same-net notch is gone (the reroute now uses a single y at the pad pin).

### Flat DRC

```
klayout -b -zz -r <PDK>/libs.tech/klayout/tech/drc/ihp-sg13g2.drc \
  -rd input=chipasm_detailed_route.merged.gds \
  -rd report=klayout_drc_flat/chipasm_drc.lyrdb \
  -rd topcell=ihp130_chiptop_floorplan \
  -rd tables=main -rd run_mode=flat -rd threads=4
```

* pre-PDN merged GDS: **0 violations** (2440 s run, `klayout_drc_flat/`).
* final merged GDS (ring + core + DQS + detailed route + PDN straps +
  antenna diodes): **0 violations** (`klayout_drc_flat/chipasm_drc.log`,
  2425 s run).

## 19. PDN physical stitching (Task B)

`pdngen` cannot express the four independent ring rails, so the stitching
is generated geometrically:

* `emit_ring_power.py` labels every ring top-level Metal5 / TopMetal1 /
  TopMetal2 shape and every TopVia1/TopVia2 square with its power net
  (union-find over the via stacks, seeded from the four TM2 rail frames)
  → `ring_power_shapes.json` (780 metal shapes, 470 via stacks; one
  shape — the bottom guard-ring tie at (840, 300) — is unlabeled because
  it reaches VSSIO through the Metal1 guard ring and is not needed for the
  PDN model).
* `emit_pdn_straps.py` generates (`pdn_geom.json` / `pdn_geom.tcl`):
  - **core ↔ ring**: two TopMetal1 straps per net from core VPWR/VGND bars
    up to the matching ring TM2 rail band, each with a 1×3 TopVia2 array
    (`TopVia2EWNS`) inside the rail.
  - **DQS ↔ ring**: one TopMetal1 strap + TopVia2 array per net from the
    DQS macro VPWR/VGND TopMetal1 pins to the matching rail.
  - **corner pads**: per net, an ODB-only model strap from the corner pin
    bar to the ring's own stacked corner transition (16 pins).  A physical
    version was tried first: the corner straps collide with the pad
    cells' *internal* TopMetal1 power rails (e.g. the E-side pad internal
    TM1 bar at x 1604.4–1606.6 crosses the NE corner strap corridor), so
    they are kept in the ODB model only and the physical corner tie is
    left as an open item.
  - **dq/tx OE / PU_OK / VREF tie straps** (64 pins): the assembly netlist
    ties these pins to `vddio`, but the pad macros leave them floating.
    Each pin gets a Metal5 L-route plus one `TopVia1EWNS` landing on the
    pad's own ring VDDIO TopMetal1 branch.
  - **vref pad**: Metal5 radial extension of the VREF pin plus a lateral
    bridge inside the pad inner edge tying the VREF pin to the pad's VDDIO
    bar.
  - **ODB-only models** of the pad-macro internal power connections that
    ODB cannot see: aux-pad Metal5 pin → ring Metal5 local strap
    (6/6/10/10 shapes) and signal-pad VDDIO/VSSIO Metal5 pin → ring TM2
    strap via stack (`TopVia1EWNS` + `TopVia2EWNS`, 32+32).
  All generated geometry is checked against the ring shapes and against
  itself (short + spacing, TM1 ≥ 1.64 µm, TM2 ≥ 2.0 µm, M5 ≥ 0.21 µm,
  via-cut pitch ≥ 1.96 µm / 0.84 µm): **0 issues**.
* `chipasm_pdn_stitch.tcl` loads the routed ODB, marks the four nets
  special and adds ring shapes + straps + models as `dbSWire`/`dbSBox`
  (1213 shapes) → `chipasm_pdn.odb` / `chipasm_pdn.def`.

### Verification

* `check_power_grid -net <net> -dont_require_terminals` for all four nets:

```
PSM_OK vdd
PSM_OK vss
PSM_OK vddio
PSM_OK vssio
```

(`chipasm_pdn_stitch.log`; no `chipasm_psn_*.rpt` files are produced —
there are no PSM-0025/0038/0039/0069 hits left.)

* GDS-side cross-check `verify_pdn_connectivity.py`
  (`pdn_connectivity_verify.log`): flat KLayout extraction of the merged
  GDS, **142 physical power pins** probed (pads, core VPWR/VGND, DQS
  VPWR/VGND) — **0 failures**, and the four rail clusters are distinct
  (`VDDIO 35 / VSSIO 52 / VDD 381 / VSS 374`).  The **16 corner pins**
  are connected only through the ODB model (see above) and are reported
  separately by the script.

### Report correction (§10)

§10 of the previous update claimed `vdd`/`vss` were "connected to the core
VPWR/VGND pins and to the pad-cell VDD/VSS pins".  That was true only in
the *netlist*: `pdngen`'s stripes had **no geometric intersection** with
any power pin (PSM-0038/0039/0069 on every net, PSM-0025 on `vddio`/
`vssio`).  The claim is withdrawn; this update replaces it with the
physical stitching above.

## 20. Archive update

`results/ihp130/chipasm-20261226/`

* `chipasm_detailed_route.def/.odb/.log` — reroute with ring obstructions,
  0 DRC, 0 antenna.
* `chipasm_route_only.klayout.gds` + `chipasm_route_only_streamout.log`.
* `chipasm_detailed_route.merged.gds` — the rebuilt assembly GDS.
* `klayout_drc_flat/` — flat main-deck DRC report/log/summary.
* `chipasm_pdn.odb` / `chipasm_pdn.def` / `chipasm_pdn_stitch.log` —
  stitched PDN ODB and `check_power_grid` results.
* `pdn_connectivity_verify.log` — GDS-side connectivity cross-check.
* `SHA256SUMS`.

Tracked scripts added/updated:

* `flow/ihp130_chiptop_build/build_chipasm_gds.py` — assembly GDS merge.
* `flow/ihp130_chiptop_build/emit_ring_obstructions.py` +
  `ring_obstructions.tcl` — ring metal as routing obstructions.
* `flow/ihp130_chiptop_build/emit_chip_floorplan.py` — DQS macro moved
  inside the guard-ring top margin.
* `flow/ihp130_chiptop_build/emit_ring_power.py` +
  `ring_power_shapes.json` — ring power-net extraction.
* `flow/ihp130_chiptop_build/emit_pdn_straps.py` + `pdn_geom.json` +
  `pdn_geom.tcl` — strap / model generation.
* `flow/ihp130_chiptop_build/chipasm_pdn_stitch.tcl` — ODB stitching +
  `check_power_grid`.
* `flow/ihp130_chiptop_build/verify_pdn_connectivity.py` — GDS
  connectivity cross-check.
* `flow/ihp130_chiptop_build/chipasm_detailed_route.tcl` — obstructions +
  Metal1-Metal5 routing.

## 21. Remaining open items

* Full-chip flat LVS is still not done (pad macros + core macro).
* IR / EM numbers are not extracted; `analyze_power_grid` can now run on
  the stitched ODB but is out of scope for this batch.
* The dq/tx OE / PU_OK / VREF pins are now *physically* tied to `vddio`
  with straps inside the pad inner-edge region; a cleaner long-term fix
  would tie them inside the pad macros themselves.
* The 16 corner-pad power pins are tied only through the ODB check model;
  a physical corner tie must avoid the pad cells' internal TopMetal1
  rails and is left for the next batch.
* Flat DRC after adding the straps: **0 violations**.  The first
  post-strap DRC showed 30 TM1/TV2 hits (core strap partially overlapping
  a same-net ring branch, corner straps crossing pad-internal TM1, one
  TV2 pitch hit); the strap generator now self-checks same-net
  partial-overlaps/notches and via pitch against the ring cuts, the
  corner straps were moved to the ODB model, and the final DRC is clean.
