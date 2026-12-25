# IHP130 DDR1 pad ring — full GDS assembly, ring DRC/LVS, TM2 rail resistance

Date: 2026-12-25  
Branch: `ddr1-ihp130`  
Scope: chip-top integration step 1 — full 1.68 mm class square pad ring with
32 signal pads, 16 power/ground/reference pads and 4 corners; ring-level DRC,
ring-level netgen LVS, metal connectivity and TM2 rail resistance.
**This is a ring-only object: no core, core-side signal routing, package,
ESD/IR/EM signoff, or tapeout claim.**

Tracked deliverables:
- `generator/ihp130_padring_gds.py`
- `reports/ddr1/ihp130-padring-gds-20261225.md`

Raw archive (`results/` is gitignored): `results/ihp130/padring-gds-20261225/`
(`ihp130_padring.gds`, DRC/LVS/connectivity logs, pin/transform metadata,
scripts, `SHA256SUMS`).

## 0. Result summary

| Item | Result | Evidence |
|---|---|---|
| Final die | **1680.0 × 1680.0 µm** (2.8224 mm²), square; pad PAD edges flush to die edge | `ring_layout_meta.json`, `ihp130_padring.gds` |
| Cell placement | 32 signal + 16 power + 4 corners = 52 instances; 12 pads/side; 2.0 µm internal gaps; **142.28 µm gap at both ends of every side** | generator + `ring_layout_meta.json` |
| Ring DRC | **0 violations** (KLayout 0.30.12 SG13G2 DRC, `tables=main`, flat) | `drc/drc.log`, `drc/drc.lyrdb`, `drc/summary.txt` |
| Ring netgen LVS | **`Circuits match uniquely`** — 1580 devices / 862 nets each, 21 symmetries | `lvs/netgen.log:242-243`, `lvs/netgen.rpt:87,132` |
| LVS qualification | Layout netlist was extracted by KLayout SG13G2; VSS/VSSIO are **common substrate** (p-substrate) and tied in the reference; 3-terminal ESD diodes / poly resistors are canonical 3-pin black-box subcircuits for netgen | `lvs/README` in archive, §3 |
| Metal power connectivity | **128/128** pad rail ports connected to their intended rail; VDDIO/VSSIO/VDD/VSS are **four electrically distinct metal nets**; all 33 PAD/VREF top nets distinct; guard ring tied to VSSIO | `connectivity/connectivity.log` |
| TM2 rails | Four continuous 10 µm-wide TM2 rectangular frames, 6 µm spacing, nested at 218/234/250/266 µm radial starts; stacked TV2/TM1/TV1/M5 transitions at all 16 corners | §2, LEF-less GDS |
| TM2 worst loaded path | **1.258 Ω** (VDD, East side, pin 36/A11) vs **1.391 Ω target**; farthest unloaded side point **1.287 Ω** | `connectivity/resistance_summary.json`, `connectivity/resistance.log` |
| 2.4 µm equivalent | worst loaded path ×(10/2.4) = **5.24 Ω** (consistent with the previous ~5.3–5.8 Ω estimate) | same |

No ring-level resistance violation: all loaded paths and all side-bus points
are below 1.391 Ω at 10 µm width; no bus widening or extra power-pad
placement was required.

## 1. Scope re-evaluation and die-size decision

The previous assembly feasibility assumed a 1.4 mm square with 95.2 µm corners,
2 µm pad gaps and a 1,209.04 µm pad run (0.56 µm slack). That calculation only
counted pad **widths** along the side. It did not account for the fact that
pad cells protrude **inward** by different amounts (DQ 209.1 µm, TX 164.6 µm,
VSSIO/VDDIO 94.64 µm, VSS/VDD 67.5 µm, VREF 123.78 µm, corner 95.2 µm), nor
for the radial branches from each pad to the power rails.

Attempts and observed failures:

1. **1.4 mm with 2 µm end gaps**: cells on perpendicular sides overlap near
   the corners (e.g. E-side A11 and N-side A12/A0 footprints), producing 662
   DRC markers (`CntB.a`, `Cnt.g*`, `CntB.a1`, `Act.b`, `NW.b`, `M1.b/e`,
   `TM1.b`, `TM2.a/b`, `TV1.c`). 1.4 mm cannot hold the 122.88 µm signal pads
   with depth-aware corner clearance.
2. **1.42 mm with only start-side extra gaps**: cell overlap was removed, but
   straight pad branches for the first/last pad of each side still went
   outside the finite TM2 side arms (20 branches had no target TM2) and 23
   branch pairs crossed on the same TM1 layer; floating vias and accidental
   same-layer branch merges appeared.
3. **Final: 1680.0 µm square**, with a symmetric **142.28 µm gap** between
   each corner cell and both adjacent pad runs (die = 2×95.2 + 1205.04 +
   2×142.28 = 1680.0 µm). The gaps are primarily **routing clearance**, not
   cell-pad clearance: with the largest TM2 frame radius (~271 µm) and the
   shallow corner pads, the start/last pad branches need this margin to land
   on real TM2 frames without crossing one another on TM1.
4. The final layout was checked with a geometric branch/bus scan
   (`scripts/scan2.py`): **all 128 rail branches hit a TM2 frame and 0
   branch-pair conflicts**; it also passes DRC0 and metal connectivity.

Consequence: **the 1.4 mm QFN48 bondplan/RLC/SI report
(`reports/ddr1/ihp130-qfn48-replan-20261224.md`) is stale for this GDS**
(die grew 1.4 → 1.68 mm, +20 %). Re-run bondplan/package RLC/SI for 1.68 mm
(or optimize corner routing with two-layer crossovers and a smaller
corner keep-out in a later iteration). This is an explicit unresolved item
below; the current die is the actual routed geometry result.

## 2. Ring GDS implementation

Generator: `generator/ihp130_padring_gds.py` (uses the frozen cell GDS from
`results/ihp130/padring-restructure-20261224/{dq,tx}/pipe/` and
`results/ihp130/padring-assembly-20261224/cells/`).

### 2.1 Pinout and placement

Pin order is taken from `reports/ddr1/qfn48_pinout_rebalanced.csv`
(8 signal + 4 power per side, pattern `PSSSPSSPSPSS`):

| Side | Pins 1→12 (slot order) | Power slots |
|---|---|---|
| W | VDD, CS#, RAS#, CAS#, VDDIO, CK, CK#, VSSIO, WE#, VSS, CKE, A0 | 1,5,8,10 |
| S | VDD, A1, A2, A3, VDDIO, A4, A5, VSSIO, A6, VSS, A7, A8 | 1,5,8,10 |
| E | VDD, A9, DQ4, DQ5, VDDIO, DQ6, DQ7, VSSIO, DM, VSS, A10, A11 | 1,5,8,10 |
| N | VSSIO, A12, DQ0, DQ1, VDDIO, DQ2, DQ3, VSSIO, DQS, VREF, BA0, BA1 | 1,5,8,10 |

- 9 full DQ pads (`DQ0–7`, `DQS`), 23 TX-only pads, 4 VDDIO, 5 VSSIO,
  3 VDD, 3 VSS, 1 VREF, 4 corners.
- Rotations: W R90, S R180, E R270, N R0; corner rotations NW R0 / SW R90 /
  SE R180 / NE R270.
- The outer cell edge (PAD side) is flush with the die boundary; the
  core-side pad ports face inward. The cell transforms are all recorded in
  `ring_layout_meta.json`.
- Canonical GDS strips leaf-cell pin/text datatypes (2/25) so flat LVS sees
  only the 37 top-level ports; `KEEP_LEAF_PINS=1` regenerates the same
  geometry with leaf labels retained for hierarchical use.

### 2.2 TM2 rails and corner transitions

Four **continuous 10 µm wide TM2 rectangular frames** are placed at radial
offsets from each die edge:

| Rail | radial band (µm from die edge) | width | spacing to next |
|---|---:|---:|---:|
| VDDIO | 218–228 | 10 µm | 6 µm |
| VSSIO | 234–244 | 10 µm | 6 µm |
| VDD | 250–260 | 10 µm | 6 µm |
| VSS | 266–276 | 10 µm | 6 µm |

Each frame is a true rectangular annulus: the corner squares are included,
so vertical and horizontal arms are continuous without a narrow corner
pinch. Nested frames are separated by 6 µm (> the 5 µm `TM2.bR` wide-line
spacing rule). At every corner (4 rails × 4 corners = 16 sites) a
**2.4 × 2.4 µm M5 + TM1 transition stack with a single TV1 and a single TV2**
is placed at the corner centre, tying the TM2 corner square down through
TV2 → TM1 → TV1 → M5. This resolves the previous “corner only M5 L-rails”
gap: the corner now carries the full-width TM2 bus plus the TV1/TM1/TV2
transition structure. (The TM2 frame itself is also continuous through the
corner; the via stack is an additional M5/TM1 transition, not a sole bridge.)

### 2.3 Pad-to-rail branches

All 128 pad rail connections (32 signal pads × 3 + 16 power pads × 2) are
explicitly routed:

- signal `VDDIO`/`VSSIO`: extend the cell's TM2 strap down to a
  TV2→TM1 transition just outside the cell; route a 2.4 µm TM1 branch to the
  rail frame; TV2 at the rail.
- signal `VDD`: extend the M5 trunk; TV1→TM1 2.4 µm branch; TV2 at the rail.
- aux power pads: extend the M5 rail trunk; 2×2 TV1 array → 8 µm TM1 branch
  → 2×2 TV2 array at the rail target.
- VREF pad: M5 branches from the two clamp rails (VDDIO/VSSIO) to their
  frames; its VREF pad net is a separate top-level port `VREF` (not tied to
  the four power rails).
- Each power pad's designated rail port is a **feed** point; its clamp/ground
  port on the other rail is also connected.

No branch box crosses any pad cell footprint; all 128 branches land on the
intended rail band (verified geometrically and electrically in §4).

### 2.4 Guard ring

A continuous closed guard ring is added **inside** the power bus ring on the
inner core boundary (±540 µm, 24 µm inside the VSS frame inner edge):
continuous Activ/P+ (layers 1/14) + M1 frame with contacts, tied through a
full M1–M5 stack at top/bottom and a TV1/TM1/TV2 branch at the top to the
**VSSIO** rail. Connectivity check confirms the guard ring is on the VSSIO
net.

### 2.5 Top-level ports

The canonical GDS has 37 top-level ports:
`VDDIO`, `VSSIO`, `VDD`, `VSS`, 32 `PAD_<pin>` (e.g. `PAD_02`…`PAD_48` for
the 32 signal pads) and `VREF`. Core-side signal pins (`OUT`, `OE`, `IN`,
`PU_OK`, `VREF` on each pad) are physically present as cell ports but are
not routed in this ring-only step; their local nets are left open for the
next chip-top integration stage and are represented in the LVS reference as
per-instance local nets.

## 3. Ring-level DRC and LVS

### 3.1 DRC

- Tool: KLayout 0.30.12, SG13G2 `ihp-sg13g2.drc`, `tables=main`,
  `run_mode=flat`, 2 threads.
- Result: **0 violations** (`drc/drc.lyrdb` has zero items; `drc/drc.log`
  completed in 84.66 s; parsed summary `drc/summary.txt`).
- DRC root causes fixed during assembly:
  - cell-cell overlap at 1.4 mm due variable pad depth → die 1.68 mm and
    symmetric 142.28 µm corner gaps;
  - corner bus arm reach/branch collisions → full rectangular TM2 frames and
    larger corner gaps;
  - TM2 corner point-touch width/space and TV2 enclosure at old bridge →
    full-frame corner squares + 2.4 µm corner transition stacks;
  - top-level pin shape overhang at the die edge (`Pin.h`) → 1×1 µm top
    pin shapes inside the pad TM2 metal.

No DRC waiver was used. Only KLayout DRC was run on the ring (the individual
cells had prior KLayout DRC; Magic DRC was not rerun on the full ring).

### 3.2 Netgen LVS

Flow:
1. KLayout SG13G2 flat extraction from `ihp130_padring.gds` to
   `lvs/kl_flat_raw.cir` (1580 devices, 862 nets).
2. KLayout flat extraction merges the shared p-substrate net into
   `VSS|VSSIO`; post-processing renames it to `VSS` (`kl_flat_fixed.cir`).
3. A flat reference is generated from the existing per-cell CDL files
   (`ref_flat_substrate.spice`) with the same top-level port order/names
   and VSSIO tied to VSS (common-substrate convention). The nine identical
   reverse rail diodes in the VDDIO/VSSIO pads are combined as one `m=9`
   device to match KLayout's combine-devices extraction.
4. Because KLayout's 3-terminal diode/resistor syntax and pin order are not
   understood by the PDK netgen setup (which has no 3-terminal diode model
   definitions), both layout and reference 3-terminal `R`/`D` statements
   are normalized to canonical 3-pin black-box `X` subcircuits
   (`lvs/convert3.py`; `rhigh`/`rppd` pin orientation canonicalized by rail
   and PAD side).
5. Netgen 1.5.325 with `ihp-sg13g2_setup.tcl`:

```
Circuit 1 contains 1580 devices, Circuit 2 contains 1580 devices.
Circuit 1 contains 862 nets,    Circuit 2 contains 862 nets.
Final result: Circuits match uniquely.
```

Evidence: `lvs/netgen.log:238-243`, `lvs/netgen.rpt:87,132`,
`lvs/summary.txt`.

**Important LVS qualification / unresolved physical issue:** the ring
**metal** rails are four independent nets (§4), but the pad-cell family ties
both VSS and VSSIO to the common p-substrate through p+ guard/tap contacts.
KLayout/Magic extraction both merge VSS and VSSIO into one substrate net.
The netgen match above therefore proves all 48 instances, 1580 devices and
862 nets against a **common-substrate reference** (VSSIO = VSS), not strict
four-rail isolation at the device level. Strict separation of VSS and VSSIO
would require well/isolated-substrate changes to the cell family (e.g.
deep-NWell/PWell isolation) or accepting a common ground in the package
pinout. This is not solvable in the metal-only ring assembly and is reported
as an unresolved integration issue.

### 3.3 Metal connectivity check

Independent of well/device extraction, a KLayout `LayoutToNetlist` metal-only
graph over M1–M5, TM1, TM2, V1–V4, TV1, TV2 on the canonical GDS verifies:

- four rail nets are pairwise distinct (no metal short VDDIO/VSSIO/VDD/VSS);
- all **128/128** pad rail branches connect the pad's port to the intended
  rail net;
- all **32 PAD_xx + VREF** top-level nets are distinct and not shorted to
  any rail;
- the continuous guard ring is on the VSSIO net.

Result in `connectivity/connectivity.log`: `failures 0`, all distinct checks
`True`.

## 4. TM2 rail resistance from actual ring geometry

Method: each rail is the actual 10 µm wide TM2 rectangular frame centreline
(nested at the radial bands above); feed points are the actual power-pad
connections with `pad net == rail`; load points are the actual branch target
points on that rail (signal pads, plus clamp-port loads for VSS). Paths are
the shortest distances along the closed frame loop (passing through corner
squares), with connection stub offsets included; sheet resistance
**0.011 Ω/sq** (IHP SG13G2 `res_extraction.lvs`) and width **10 µm**, so
`R = 0.011 × L_um / 10` Ω. This is a 2-D sheet/centre-line estimate, not a
3-D field-solver extraction; branch metal and via resistance are not part of
the TM2 bus number.

| Rail | Feeds | W worst (µm / Ω) | S worst (µm / Ω) | E worst (µm / Ω) | N worst (µm / Ω) | Max loaded | Max side point |
|---|---:|---:|---:|---:|---:|---:|---:|
| VDDIO | 4 | 577 / **0.635** | 577 / **0.635** | 577 / **0.635** | 577 / **0.635** | **0.635 Ω** | 0.677 Ω |
| VSSIO | 5 | 564 / **0.621** | 564 / **0.621** | 564 / **0.621** | 393 / **0.432** | **0.621 Ω** | 0.660 Ω |
| VDD | 3 | 540 / **0.594** | 540 / **0.594** | 1144 / **1.258** | 1064 / **1.170** | **1.258 Ω** | 1.287 Ω |
| VSS | 3 | 876 / **0.963**\* | 262 / **0.289**\* | 262 / **0.289**\* | no local load; 1136 / **1.250**† | **0.963 Ω** | 1.250 Ω |

\* VSS has no signal-pad connection (signal cells return to VSSIO); its
loads are the clamp-port VSS connections on the VDD power pads (pins 1, 13,
25). † No VSS pad or load is placed on the N side; the frame is still
continuous around the ring, and the farthest N-side frame point from the
nearest VSS feed is included as a coverage figure.

Comparison with target: the specified target at 10 µm is ~1.391 Ω
(= 0.011 × 1264.4 / 10, the old fixed-pinout worst N-side VDDIO case). The
actual worst **loaded** path is **1.258 Ω** (VDD East, pin 36/A11, 1,143.5 µm
path), and the worst unloaded side-frame point is **1.287 Ω**; both are
below **1.391 Ω**. At the old 2.4 µm signal-trunk width the same geometry
would be **5.24 Ω** loaded (×10/2.4), in line with the prior ~5.3–5.8 Ω
warning; the 10 µm ring bus is effective. No additional power pads or wider
bus are required for the ring-only target. VDD is the limiting rail because
it has only three feeds (pins 1/13/25); if chip-level core current later
requires more margin, add a VDD feed on the N side (or widen the VDD frame
to >11 µm), not change VDDIO/VSSIO.

## 5. Unresolved / next steps

1. **Die size**: actual 1680 µm square vs 1.4 mm target. Required because of
   pad-depth corner overlap and branch reach/non-crossing. QFN48 bondplan
   and package RLC/SI must be re-run for 1.68 mm (wire lengths grow roughly
   with the larger die; the previous `PKG_FLIGHT=0.066 ns` and lead skew
   assumptions are stale). A future optimization could use two-layer
   corner crossovers and/or a smaller signal-cell pad width to recover area,
   followed by full DRC/LVS re-run.
2. **VSS/VSSIO substrate coupling**: p-substrate ties VSS and VSSIO in this
   cell family; metal rails are independent but full device-level four-rail
   isolation is not achieved. Either treat VSS/VSSIO as common ground in the
   package/board plan or redesign guards/wells for isolated domains;
   netgen LVS match is under the common-substrate convention.
3. **Netgen black-box normalization**: ESD diodes `diodevdd_2kv` /
   `diodevss_2kv` and 3-terminal `rhigh`/`rppd` are represented as canonical
   3-pin black-box subcircuits in netgen because the PDK netgen setup lacks
   those 3-terminal models; their device-level layout polarity was already
   checked by the individual-cell LVS reports. A strict transistor/diode
   parameter-level netgen run would need PDK netgen models for them.
4. **Ring-only boundary**: core-side signal/VREF ports (`OUT`, `OE`, `IN`,
   `PU_OK`, DQ `VREF`, etc.) are not routed to core; this is the next
   chip-top integration step. No chip core or package is included.
5. No full-ring PEX/IR-drop/EM/SI, no Monte-Carlo/mismatch, no ESD TLP
   qualification, and no Magic DRC-only/second-tool cross-check on the full
   ring. The TM2 resistance is sheet-resistance/geometry based, not a full
   finite-element extraction; branch/via resistance is additional.

## 6. Commits and archive

Tracked commits (this task):
- `generator/ihp130_padring_gds.py`
- `reports/ddr1/ihp130-padring-gds-20261225.md`

Archive `results/ihp130/padring-gds-20261225/` (`SHA256SUMS` over all files):
- `ihp130_padring.gds` (canonical ring GDS, 3.79 MB)
- `ring_layout_meta.json`
- `drc/` (`drc.log`, `drc.lyrdb`, `summary.txt`, `command.txt`)
- `lvs/` (KLayout flat extracted netlist, reference, normalized netgen
  netlists, `netgen.log`, `netgen.rpt`, `netgen_run.tcl`, `summary.txt`)
- `connectivity/` (`connectivity.log`, `resistance.log`,
  `resistance_summary.json`)
- `scripts/` (generator copy + geometry/connectivity/LVS/resistance scripts)
- `README.md`, `SHA256SUMS`
