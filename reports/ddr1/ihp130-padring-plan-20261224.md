# IHP130 DDR1 pad-ring plan — phase 1 scoping + TX-only variant

Date: 2026-12-24
Branch: `ddr1-ihp130`
Base commit: `c1a7457`
Status: **scoping + one implemented variant; signoff=false.** No tapeout,
ESD/HBM, package, or full-ring signoff claim is made.

Raw data, logs, GDS/netlists and checksums:
`results/ihp130/padring-tx-20261224/` (gitignored, persistent; see
`SHA256SUMS` there). Key evidence is also summarized below.

---

## 1. Complete pin inventory and electrical classes

Full x8 DDR1 (`MT46V32M8-75E`, `specs/ddr1/mt46v32m8-75e.yaml`: 13 row, 10
column, 4 bank, 8 DQ, CL2, 10 ns CK / 200 MT/s) needs **32 signal pads**:

| Class | Count | Direction | Pad variant needed | VREF RX? | Drive / slope requirement | RTL / model evidence |
|---|---:|---|---|---|---|---|
| DQ[7:0] | 8 | Bidirectional (TX write, RX read) | Full DQ macro (`ihp130_sstl2_dq`) | **Yes** (PAD vs VREF receiver) | SSTL-2 output; golden 400/144 µm driver + 16 µm rppd series, 50 Ω to VTT in bench; 5 pF bench load; not an IBIS/JEDEC drive/slope signoff | `rtl/ddr1_phy.sv:29-30` (`dq_o`, `dq_i`); `rtl/ddr1_ihp130_io.sv:46` (`inout PAD_DQ`), `:104-110` (VREF + DQ_I); golden RX comparator `sch/pads/ihp130/sstl2_dq.spice:43-44` (`XRP` PAD vs `XRR` VREF) |
| DQS | 1 | **Bidirectional** (write strobe TX; read strobe RX) | **Full DQ macro** (TX + VREF RX); no DQS# in DDR1 | **Yes** in the current pad contract (single-ended strobe, VREF-referenced receiver) | Same TX driver as DQ; forwarded write DQS, also DRAM-driven read DQS | `rtl/ddr1_phy.sv:31-32` (`dqs_o`, `dqs_oe`, `dqs_capture`), `:133-134` (TX strobe), `:160-166` (`dqs_capture` into read capture); `rtl/ddr1_ihp130_io.sv:47` (`inout PAD_DQS`), `:114-120` (uses full DQ model with `.VREF(VREF)` and `.DQ_I(dqs_pad_i)`), `:198-207` (delay line consumes returned pad); DRAM model `sim/ddr1_device_model.sv:23` (`inout dqs`), `:76-79` (tri-state read drive), `:179-185` (read DQS pattern), `:338-356` (write DQS sampling) |
| DM | 1 | Output only (PHY→DRAM) | **TX-only** (`ihp130_sstl2_tx`) | No | Same TX timing group as DQ; OE tied high in wrapper but granular enable is internal to DQ group (`dm[lane] = edge_payload[8] && edge_payload[9]`, same `edge_payload` as `dq_o`) | `rtl/ddr1_phy.sv:31` (`dm` output), `:111-117` (same `ddr_edge_out` as DQ TX); `rtl/ddr1_ihp130_io.sv:48` (`output PAD_DM`), `:122-127` (`DQ_I()` unconnected, `.DQ_OE(1'b1)`) |
| CK, CK# | 2 | Output only | **TX-only** | No | Same TX pad cell; CK is continuous 100 MHz; no input path | `rtl/ddr1_phy.sv:25` (`output pad_ck, pad_ck_n`), `:40-41`; `rtl/ddr1_ihp130_io.sv:49-50` (`output PAD_CK`, `PAD_CK_N`), `:129-141` (`.DQ_OE(1'b1)`, `.DQ_I()`) |
| A[12:0] | 13 | Output only | **TX-only** | No | Same TX pad cell; CA launch from DFI | `rtl/ddr1_phy.sv:26` (`output reg [12:0] a`), `:69-73`; `rtl/ddr1_ihp130_io.sv:51` (`output PAD_A`), `:143-151` (`.DQ_OE(1'b1)`, `.DQ_I()`) |
| BA[1:0] | 2 | Output only | **TX-only** | No | Same TX pad cell | `rtl/ddr1_phy.sv:27` (`output reg [1:0] ba`), `:69-73`; `rtl/ddr1_ihp130_io.sv:52` (`output PAD_BA`), `:152-159` |
| CKE, CS#, RAS#, CAS#, WE# | 5 | Output only | **TX-only** | No | Same TX pad cell; command pins | `rtl/ddr1_phy.sv:28` (`output reg ras_n, cas_n, we_n, cs_n, cke`), `:69-73`; `rtl/ddr1_ihp130_io.sv:53-57` (`output PAD_CKE/CS_N/RAS_N/CAS_N/WE_N`), `:162-191` (`.DQ_OE(1'b1)`, `.DQ_I()`) |
| **Signal subtotal** | **32** | | 9 full DQ (8 DQ + DQS) + 23 TX-only (2 CK +13 A +2 BA +5 cmd + DM) | 9 need VREF | | |
| VREF | 1 (min) | Input reference / analog entry pad | Dedicated clamp-only VREF pad (or local source pad) | N/A (is the reference) | Distributed VREF; no driver; must carry low-current reference with ESD/clamp only | `rtl/ddr1_ihp130_io.sv:58` (`input VREF`); `sch/pads/ihp130/sstl2_dq.spice` header comment "VREF is the distributed board reference, after its separate entry pad"; `sch/pads/ihp130/sstl2_vref.spice` is an un-laid-out optional local source schematic |
| VDDIO / VSSIO | 2+ (QFN48 uses 4 VDDIO + 5 VSSIO) | Power / ground | Power pad + rail clamp | No | I/O rail (2.5 V SSTL-2 operating point; golden bench 2.3–2.7 V). Must carry TX + ESD currents | Macro ports `VDDIO`, `VSSIO`; golden `XESDHI/XESDLO` connect to PAD/VDDIO/VSSIO (`sstl2_dq.spice:71-74`); QFN48 pinout `reports/ddr1/qfn48_pinout.csv` |
| VDD / VSS | 1+ each (QFN48 uses 3 VDD + 3 VSS) | Core power / ground | Power pad + rail clamp | No | Core 1.2 V rail; level shifter reference | Macro ports `VDD`, `VSS`; `specs/pads/devices/ihp130.yaml` core 1.2 V / vddio 3.3 V (design target here 2.5 V SSTL-2 per `specs/ddr1/ihp130-sstl2.yaml`) |
| PU_OK | internal global | Supervisor input | Shared pad-ring/control net (not a DRAM pin) | No | 2.5 V supervisor; must be low until both supplies valid | `rtl/ddr1_ihp130_io.sv:59`; `sstl2_dq.spice` header comment; `XGUARD`/`XDET` use `PU_OK` |

### 1.1 DQS direction / receiver findings (explicit)

1. **DQS is bidirectional in DDR1.** `ddr1_phy.sv` generates `dqs_o/dqs_oe`
   (`:31`, `:133-134`) and consumes `dqs_capture` (`:32`, `:163`). The DRAM
   model declares `inout dqs` (`sim/ddr1_device_model.sv:23`), drives it on
   reads (`:76-79`, `:179-185`), and samples it on writes (`:338-356`).
2. **DQS is single-ended, not a differential pair.** There is only one
   `PAD_DQS` (`rtl/ddr1_ihp130_io.sv:47`) and one `dqs` wire in the model.
   There is no DQS# in this DDR1 interface.
3. **The current DQS receiver is VREF-referenced.** The wrapper instantiates
   the full DQ model for `PAD_DQS` with `.VREF(VREF)` and `.DQ_I(dqs_pad_i)`
   (`ddr1_ihp130_io.sv:114-120`), and the golden pad receiver is a PAD-vs-VREF
   NMOS pair (`sstl2_dq.spice:43-44`). The behavioral DRAM model drives read
   DQS as 0/1 rails (`ddr1_device_model.sv:182-185`), but that is a digital
   abstraction; the physical SSTL-2 input still uses the VREF receiver.
   Therefore the DQS pad variant is **electrically the full DQ pad** (TX +
   RX + VREF), not a TX-only or plain CMOS-input pad.
4. DM is output-only (`ddr1_ihp130_io.sv:48`, `:122-127`) even though it is
   timed from the same `edge_payload` as DQ (`ddr1_phy.sv:111-117`).
   Electrically it can use the TX-only macro; if a later phase resizes the
   TX-only macro, DM must stay matched to the DQ TX path to preserve the
   DQ/DM write skew budget.

Drive/slope target note: the repository records SSTL-2 Class I/II design
values 7.6 / 15.2 mA as a *design specification, not foundry data*
(`specs/pads/foundry_data.yaml:141`). The existing bench is 50 Ω to VTT +
5 pF; measured peak TX current in this run is ~15.4/22.1/30.1 mA at
ss_low/tt/ff_high (see §3). This is a witness, not JEDEC/IBIS slope signoff.

---

## 2. Pad variant matrix

Area numbers below are from the **current generator** (`generator/ihp130_dq_layout.py`)
on 2026-12-24. Note: the 2026-11-28 packaging report quoted
`125.67 × 206.91 µm`; regenerating the current golden at `c1a7457` gives
`142.76 × 206.42 µm` (the TM1/TM2 rewiring and current routing widened the
macro; `reports/ddr1/ihp130-speed-emir-package-20261128.md:19,206,251`
should be treated as a pre-rewire packaging abstract until re-emitted).

| Variant | Electrical subset | Kept / removed from golden | Devices (expanded) | Layout / area | Covers |
|---|---|---|---:|---|---|
| **DQ full** (`ihp130_sstl2_dq`) | TX + VREF receiver + ESD | All golden: TX chain (`XDATA`, `XOE`, `XGUARD`, `XEN`, `XUP`, `XDN`, `XPPRE`, `XPG`, `XNG`, `XDRVH`, `XDRVL`, `XRDRIVER`), RX chain (`XRBIAS`, `XBIAS`, `XTAIL`, `XRP`, `XRR`, `XLP`, `XLR`, `XDET`, `XRDOWN`, `XDOWN`, `XRXB0`, `XRXB1`), `XESDHI`, `XESDLO`. Ports: `OUT OE IN PAD VREF PU_OK VDD VSS VDDIO VSSIO` | 54 | Exact measured `142.76 × 206.42 µm` = **29,469 µm²** | 8 DQ + **1 DQS = 9 pads** |
| **TX-only** (`ihp130_sstl2_tx`) | TX + ESD; no RX, no VREF, no `IN` | Removed: `XRBIAS`, `XBIAS`, `XTAIL`, `XRP`, `XRR`, `XLP`, `XLR`, `XDET` (4 internal devices), `XRDOWN`, `XDOWN`, `XRXB0` (2), `XRXB1` (2) = **17 devices** and ports `IN`, `VREF`. Kept: the 12 TX top-level blocks + 2 ESD diodes = **37 devices**. Ports: `OUT OE PAD PU_OK VDD VSS VDDIO VSSIO` | 37 | Exact measured `142.76 × 161.92 µm` = **23,116 µm²**; height **−44.50 µm (−21.56%)**, width unchanged | CK/CK#, A[12:0], BA[1:0], 5 cmd, DM = **23 pads** |
| **DQS bidirectional** | Same full DQ electrical contract | Reuse **DQ full** layout; no separate transistor subset. If a physical DQS variant is wanted later, only the cell name/OE pin naming differs; RX/VREF and TX must remain | 54 | Same as DQ full = **29,469 µm²** | 1 pad (included in the 9 DQ-family count) |
| **VREF pad** (board-reference entry) | Clamp-only passive pad (no driver, no RX) | Custom subset: keep `XESDHI/XESDLO` + rail/guard/trunk; remove all TX and RX rows. **Not built in phase 1.** Engineering estimate from the ESD-only slice of the current generator: ~45–55 µm wide × ~50–60 µm deep ≈ **2.5–3.3k µm²** (needs layout). Alternative: PDK `sg13g2_IOPadAnalog` is `80 × 180 µm` = **14,400 µm²**, but is a 3.3 V library cell with no SSTL-2/VREF characterization | ~2 diodes | Estimate above; unbuilt | 1+ pad |
| **Optional on-die VREF source** | `sstl2_vref.spice` schematic only | Resistor divider + HV diff pair + 40×40 µm MIM (~2.4 pF). Not laid out; ported as analog | — | Cap alone 1,600 µm²; order **3–5k µm²** with devices/rails; unbuilt | 1 per die (or external board VREF) |
| **Power/ground, corner, clamp** | Power pad + rail ESD/clamp | PDK `sg13g2_io` cells are 3.3 V, `80 × 180 µm` signal/power pads, `180 × 180 µm` corner, fillers `1/2/5/10/20/50 × 180 µm`. See §2.1 for what exists and what is missing | — | PDK power pad 14,400 µm² each; corner 32,400 µm² each; **height (180 µm) does not match current macro (161.92/206.42 µm)** | VDDIO/VSSIO/VDD/VSS, corners, clamps |

Coverage identity: **9 full DQ** (8 DQ + DQS) + **23 TX-only** (CK/CK# + 13 A +
2 BA + 5 cmd + DM) = **32 signal pads**.

Why TX-only width did not shrink: width is set by the output-driver row
(`XDRVH` 400 µm / `XDRVL` 144 µm / `XRDRIVER` / banks) plus TM2 trunks and
guard ring. Removing the receiver deletes two rows at the bottom, reducing
**depth** (ring-to-core dimension) by 44.5 µm, but the driver/gate row spans
still define the horizontal extent. Width reduction needs a phase-2 driver /
metal-layout rework (or a narrower driver sizing study, which changes TX
delay/skew and must be re-characterized).

### 2.1 PDK `sg13g2_io` inventory — verified from `~/.ciel`

PDK root verified:
`~/.ciel/ciel/ihp-sg13/versions/89d42ee6d2fd9b50b86a1aada6fee6673c3e6008/ihp-sg13g2`

From `libs.ref/sg13g2_io/doc/sg13g2_io.celllist` and
`libs.ref/sg13g2_io/lef/sg13g2_io.lef`:

- Cells present (all 3.3 V IO library, core 1.2 V; no SSTL/VREF/ODT cell):
  `sg13g2_Corner`, `Filler200/400/1000/2000/4000/10000`,
  `IOPadIn`, `IOPadOut4mA/16mA/30mA`,
  `IOPadTriOut4mA/16mA/30mA`,
  `IOPadInOut4mA/16mA/30mA`,
  `IOPadAnalog`, `IOPadVss`, `IOPadVdd`, `IOPadIOVss`, `IOPadIOVdd`.
- Sizes: all signal/power/analog pads are **80 × 180 µm**; `Corner` is
  **180 × 180 µm**; fillers are several widths × 180 µm.
- `IOPadAnalog` has `pad`, `padres`, `vdd`, `vss`, `iovdd`, `iovss`; it is an
  inout analog pad, not a VREF receiver.
- ESD/clamp content exists inside the PDK IO cells (see
  `libs.ref/sg13g2_io/cdl/sg13g2_io.cdl`):
  - pad cell clamps e.g. `sg13g2_Clamp_N43N43D4R` (line 65),
    `Clamp_P15N15D` (527), `Clamp_N15N15D` (541), `Clamp_P8N8D` (652),
    `Clamp_N8N8D` (666), `Clamp_P20N0D` (837), `Clamp_N20N0D` (851),
    `Clamp_P2N2D` (459), `Clamp_N2N2D` (446), plus `DCNDiode`/`DCPDiode`;
  - `IOPadIOVdd`/`IOPadIOVss` contain the rail-clamp structure
    `Clamp_N43N43D4R` + `RCClampResistor` + `RCClampInverter`
    (`sg13g2_io.cdl:51-75, 301-330`).
- **Missing / must be custom or qualified:**
  1. No 2.5 V SSTL-2 cell, no VREF-threshold receiver, no SSTL-2
     drive/slope-qualified cell in `sg13g2_io`;
  2. No VREF entry pad (use a custom clamp-only pad or adapt `IOPadAnalog`,
     which is 3.3 V / 80×180 µm);
  3. No power/clamp cell matching our macro height (`161.92` or `206.42 µm`
     vs PDK `180 µm`), and no standalone shared clamp cell in the celllist
     (the clamps are sub-blocks embedded in IOPad cells/open cells, not
     listed library cells);
  4. Shared rail clamp / ESD network for the full ring must be added and
     qualified. The current pad only has per-pad PDK `diodevdd_2kv` /
     `diodevss_2kv` (`sstl2_dq.spice:71-74` comment explicitly says not
     HBM/CDM or rail-clamp qualified). A separate clamp between VDDIO↔VSSIO
     and VDD↔VSS, and latch-up ring continuity, is still open.
  5. PDK IO power/corner/filler cells can be reused as physical building
     blocks **only** after height/pitch adaptation and 2.5 V-SSTL-2 review;
     they are not drop-in compatible with the current 161.92/206.42 µm
     macros or the 80 µm power cell width assumptions.

---

## 3. TX-only implementation and verification (phase 1 deliverable)

### 3.1 Implementation

- New schematic: `sch/pads/ihp130/sstl2_tx.spice` — derived from golden
  `sch/pads/ihp130/sstl2_dq.spice`; removes the 17 RX-chain devices listed in
  §2 and the `IN`/`VREF` ports; keeps TX chain + `XESDHI/XESDLO` unchanged in
  sizing.
- Layout generator extended (`generator/ihp130_dq_layout.py`):
  `IHP_TOP`, `IHP_BASENAME`, dynamic schematic pin contract/rows, TX-only
  row handling, tap-clear for TM1/TM2 vias (fixes 1 M5.b + 4 V4 DRC markers
  that appeared when RX rows were removed), while preserving the golden DQ
  GDS geometry (verified: DQ geometry signature identical to pre-change).
- `generator/pex_ihp130_dq.py` generalized to derive top/pins from the
  schematic/netlist, with optional `RX_LEVEL` probe (present for DQ, absent
  for TX).
- `tools/ihp130_pex/pipeit.py` and `pipe_probe.py` re-homed from stale
  `/grid` paths to repo-relative paths and made variant-aware; TX runs the
  same generator → KLayout flat DRC → KLayout LVS → Magic RC extraction →
  PEX assembly pipeline.
- New `generator/char_ihp130_tx.py`: PEX netlist TX transient bench at
  `ss_low` / `tt` / `ff_high`, 50 Ω to VTT, 5 pF load, same PWL stimulus as
  the DQ bench. Hard gate = SSTL-2 swing window (VOH ≥ VREF+310 mV,
  VOL ≤ VREF−310 mV); delays are informational per
  `reports/ddr1/ihp130-budget-rejustification-20261130.md`.

Note on environment: the migrated machine did not have an `ngspice`
binary or a 44.2 build with OSDI/KLU. A local ngspice 44.2 was built in
`~/.local/ngspice-44.2` (`--enable-osdi --enable-klu`) for these runs; the
archived logs identify the exact tool. This is a tool-environment fact, not
a repository change.

### 3.2 DRC / LVS / PEX status (TX-only)

Raw files: `results/ihp130/padring-tx-20261224/raw/tx_pipe/`

- **DRC: 0 violations** (`drc.lyrdb`, KLayout flat SG13G2 DRC, top
  `ihp130_sstl2_tx`).
- **LVS: match** — `pipe.log`: `INFO : Congratulations! Netlists match.`
  (KLayout SG13G2 LVS against generated `sstl2_tx_lvs.spice`).
- **Magic RC extraction / PEX**: `sstl2_tx_rc.spice`,
  `sstl2_tx_pex.spice` (Magic 8.3; PEX log: raw elements `{X:239, R:6698,
  C:1796}`, `short_aliases:1`, one capacitive-only node reduced).
- **Netlist PEX header**: `.subckt ihp130_sstl2_tx OUT OE PAD PU_OK VDD VSS VDDIO VSSIO`
  (VSS is the merged substrate/substrate-return port, as in golden DQ).

### 3.3 PEX triangle (TX-only, 50 Ω to VTT, 5 pF)

| Corner | MOS / RES / T | VDD / VDDIO | VOH (V) | VOL (V) | SWING gate VOH≥ref+0.31 / VOL≤ref−0.31 | tx_rise / tx_fall (ns, informational) | OE on / off (ns, informational) | failures |
|---|---|---:|---:|---:|---|---|---|---|
| `ss_low` | ss / wcs / 125 °C | 1.08 / 2.30 | 1.671 | 0.631 | **PASS** (ref 1.15; limits 1.46 / 0.84) | 1.758 / 1.878 | 2.117 / 2.128; 2.335 / 2.645 | none |
| `tt` | tt / typ / 27 °C | 1.20 / 2.50 | 1.867 | 0.633 | **PASS** (ref 1.25; limits 1.56 / 0.94) | 1.171 / 1.235 | 1.386 / 1.416; 1.803 / 2.040 | none |
| `ff_high` | ff / bcs / −40 °C | 1.32 / 2.70 | 2.053 | 0.652 | **PASS** (ref 1.35; limits 1.66 / 1.04) | 0.869 / 0.904 | 0.985 / 1.017; 1.535 / 1.733 | none |

Additional measured values: `tx_enable_high` = 1.671 / 1.867 / 2.053 V;
`tx_io_peak` = −15.35 / −22.13 / −30.08 mA (supply-current witness).
These numbers closely reproduce the DQ golden TX path (e.g. ss_low DQ
documented 1.67/0.632 V, 1.77/1.89 ns), as expected because the TX subset
is unchanged.

### 3.4 Area comparison

| Macro | bbox W × H (µm) | Area (µm²) | Expanded devices |
|---|---:|---:|---:|
| DQ full (`ihp130_sstl2_dq`) | 142.76 × 206.42 | 29,469 | 54 |
| TX-only (`ihp130_sstl2_tx`) | 142.76 × 161.92 | 23,116 | 37 |
| **delta** | width 0, height **−44.50 (−21.56%)** | **−6,353 (−21.56%)** | −17 |

Machine-readable copy: `results/ihp130/padring-tx-20261224/area_comparison.json`.
No timing/sizing compromise: TX driver, predriver, series resistor and ESD
diodes are identical to golden.

---

## 4. QFN48 / QFN64 / QFN40 constraints re-linked

Source facts: `reports/ddr1/qfn40-qfn48-package-study.md`,
`docs/PACKAGE_PADFRAME_PLAN.md`, `reports/ddr1/qfn48_pinout.csv`.

- QFN24/28/32 cannot carry 32 signals + rails. QFN40 is minimum (39 used + 1
  NC) but its 40-lead coupon still has a −25 µm bond-wire gap warning
  (pins 29/30) and a 2.0 mm die coupon. QFN48 is clean: 32 signal + 16
  power/ground (4 VDDIO, 5 VSSIO, 3 VDD, 3 VSS, 1 VREF) in a 2.4 mm die
  coupon, min gap +67 µm, max lead skew 2.0°. QFN64 has an IHP example
  bonding plan but no project bondplan/RLC yet.
- Current macro **width along the ring is 142.76 µm** (DQ and TX-only are
  the same width). 32 signal pads alone consume:
  `32 × 142.76 = 4,568.3 µm` of perimeter. A 1.3 mm square die has only
  `4 × 1.3 = 5.2 mm` perimeter, leaving 0.632 mm for corners and power.
  This is worse than the old 125.67 µm report figure (`32 × 125.67 =
  4,021 µm`).
- QFN48 needs 16 power/reference pads. Using PDK-width 80 µm power pads and
  PDK 180 µm corners as a bound:
  `4,568.3 + 16×80 + 4×180 = 6,568 µm` → square die side ≥ **1.64 mm**
  before bond-pad pitch/guard/route margins. Even a custom 50 µm power pad
  + 100 µm corners scenario is `4,568 + 800 + 400 = 5,768 µm` → ≥ **1.44 mm**.
  QFN40 (7 power pads) with 80 µm pads/180 µm corners is
  `4,568 + 560 + 720 = 5,848 µm` → ≥ **1.46 mm**.
  Therefore **a 1.3 mm single-ring die does not close with the current
  142.76 µm macro width**, even before power-pad clamp width and corner
  rules. Phase 2 must either (a) reduce pad width (driver-row / layout
  rework), (b) go to a larger die (QFN48 7×7 can physically host it), or
  (c) use a non-single-ring/inner power arrangement — all need new
  bondplan/RLC extraction.
- Depth effect: TX-only saves 44.5 µm of pad depth on every side where
  TX-only macros sit (A/BA/control side); DQ/DQS remain 206.42 µm deep. A
  larger die (≥1.5–1.65 mm) with QFN48 will lengthen bond wires versus the
  2.4 mm coupon; the 2.4 mm QFN48 coupon RLC (2.19–3.04 nH, 0.108–0.142 Ω,
  44–61 ps L/R bound) must be re-extracted for the final die/pinout.
- Any frozen pinout should preserve the QFN48 grouping that already matches
  the RTL: CK/CK#/CKE/CS#/RAS#/CAS#/WE# on W, A/BA on S/E, DQ/DQS/DM on N,
  with VREF on W next to the VDDIO/VSSIO lead.

---

## 5. Phase 2 recommendations (not done here)

1. **Build the VREF pad** (custom clamp-only pad, or justify/adapt
   `sg13g2_IOPadAnalog`), and decide board VREF vs on-die `sstl2_vref`
   source; lay out and characterize whichever is chosen.
2. **Build the power/corner/clamp ring**: height/pitch-compatible power pads
   for VDD/VSS/VDDIO/VSSIO, corner cells, fillers, shared rail clamps
   (VDDIO↔VSSIO, VDD↔VSS), and a documented latch-up/ESD network; either
   adapt PDK `sg13g2_io` cells with explicit 2.5 V review or draw custom
   cells. Do not treat the existing per-pad diodes as HBM/CDM signoff.
3. **DQS/DQ reuse and ring assembly**: assemble 9 DQ/DQS + 23 TX-only +
   VREF + power/corners into a generator-driven ring, run flat DRC/LVS and
   ring-level parasitics; the TX-only macro can be reused by name/parameter.
4. **Width/pitch reduction** is the real perimeter gate: study a narrower
   driver row/TM2 trunk footprint, or accept a ≥1.45–1.65 mm die and
   re-extract QFN48/QFN64 package RLC/bondplan. Re-check DM against DQ TX
   skew if TX-only sizing is changed.
5. **Qualification gaps remain**: the TX-only PEX triangle is 3 points
   (ss_low, tt, ff_high) and not a JEDEC SSTL-2 slope/IBIS or ESD/HBM
   qualification; the 7-corner DQ matrix and skew report remain the
   reference for the DQ family.
