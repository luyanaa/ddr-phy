# IHP130 DDR1 chip-top integration — structural pass (2026-12-26)

Status: **structural / elaboration / floorplan-feasibility pass only**.
No PnR/PDN/EMIR/GLS/physical signal routing is claimed.  The ring and the
hardened core are used as hard macros; a later batch must do real
core-to-pad routing, PDN and signoff.

Inputs (already validated, not re-derived here):

- Ring GDS: `results/ihp130/padring-gds-20261225/ihp130_padring.gds`
  (die 1680 × 1680 µm, 52 cells = 32 signal + 16 power + 4 corner;
  DRC 0 / LVS clean standalone).
- Hardened core: `flow/runs/ihp130-ddr1_top-v2/final/`
  (`nl/ddr1_top.nl.v`, 647.055 × 665.775 µm LEF).
- Delay macro: `flow/ihp130_chiptop_build/macro/dqs_line_macro.lef`
  (100 × 80 µm) + `rtl/dqs_line_macro_wrap.sv`.
- Existing behavioral IO wrapper: `rtl/ddr1_ihp130_io.sv`.

## 1. Pad-cell LEF abstraction

Generated abstract LEFs for all eight ring leaf cells used by the ring GDS:

| LEF | source GDS | size (µm) | pins |
|---|---|---:|---|
| `ihp130_sstl2_dq.lef` | `padring-restructure-20261224/dq/pipe/sstl2_dq.gds` | 122.88 × 209.10 | IN, OE, OUT, PAD, PU_OK, VDD, VDDIO, VREF, VSSIO |
| `ihp130_sstl2_tx.lef` | `padring-restructure-20261224/tx/pipe/sstl2_tx.gds` | 122.88 × 164.60 | OE, OUT, PAD, PU_OK, VDD, VDDIO, VSSIO |
| `ihp130_pad_vddio.lef` | `padring-assembly-20261224/cells/ihp130_pad_vddio.gds` | 50.00 × 94.64 | VDDIO, VSSIO |
| `ihp130_pad_vssio.lef` | `padring-assembly-20261224/cells/ihp130_pad_vssio.gds` | 50.00 × 94.64 | VDDIO, VSSIO |
| `ihp130_pad_vdd.lef` | `padring-assembly-20261224/cells/ihp130_pad_vdd.gds` | 50.00 × 67.50 | VDD, VSS |
| `ihp130_pad_vss.lef` | `padring-assembly-20261224/cells/ihp130_pad_vss.gds` | 50.00 × 67.50 | VDD, VSS |
| `ihp130_pad_vref.lef` | `padring-assembly-20261224/cells/ihp130_pad_vref.gds` | 50.00 × 123.78 | VDDIO, VREF, VSSIO |
| `ihp130_pad_corner.lef` | `padring-assembly-20261224/cells/ihp130_pad_corner.gds` | 95.20 × 95.20 | VDD, VDDIO, VSS, VSSIO |

- 8 cells / 31 pins total.
- LEF `SIZE` is the measured cell bbox; `PIN` geometry uses the M5 shapes
  that carry the matching pin text (Metal5 datatype 25) and is normalized
  to the cell lower-left so LEF origin is 0 0.
- `OBS` blocks Metal1..Metal4 over the cell; Metal5 is left routable so the
  existing M5 pin escapes stay visible.  This is an integration abstract,
  not a signoff LEF (no antenna/ESD/latch-up/latch-up-ring rules yet).
- Generator: `generator/emit_ihp130_pad_lefs.py` (KLayout batch script).
- Manifest: `flow/ihp130_chiptop_build/macro/ihp130_pad_lefs_manifest.json`.

## 2. Floorplan feasibility (1680 µm ring vs core + macro)

- Ring pad-cell core-facing opening: **1306.3 × 1306.3 µm**
  (x/y from −675.4 to +630.9 µm in ring coordinates).
- Guard ring (top-level) sits at ±540 µm from the die centre, so the
  effective core window is a **1080 × 1080 µm** box.
- Hardened core `ddr1_top` is 647.055 × 665.775 µm, i.e. it fits inside the
  guard-ring window with **216.47 µm x / 207.11 µm y margin per side**.
- DQS delay macro is 100 × 80 µm.  The DQ pad core-facing edge on the DQS
  side is at y = 630.9 µm from the ring centre, so the usable gap between
  the guard ring and that edge is 90.9 µm.  The macro fits with
  **5.0 µm guard-ring margin / 5.9 µm pad-edge margin**.
- Conclusion: the current die size is sufficient; **no die resize needed**.
  The core can stay centred and the delay macro can sit just inside the
  guard ring, directly below the DQS pad.

A floorplan draft DEF was generated from
`results/ihp130/padring-gds-20261225/ring_layout_meta.json` using the ring
cell transforms and the measured cell bboxes:

- `flow/ihp130_chiptop_build/chiptop_floorplan_draft.def`
  (design `ihp130_chiptop_floorplan`, 54 components: 52 ring cells +
  hardened `ddr1_top` + `dqs_line_macro`).
- Core placement: lower-left (516.472, 507.112) µm, centred in the
  guard-ring window.
- DQS macro placement: lower-left (551.365, 1385.000) µm, orientation N,
  aligned under the DQS pad.
- OpenROAD read-back: `read_def` created 54 components / 463 component
  terminals and printed all placements (see archived log).  **This is not a
  DRC or connectivity claim.**

Feasibility numbers are in
`results/ihp130/chiptop-20261226/floorplan_feasibility.json`.

## 3. Real IO wrapper update

`rtl/ddr1_ihp130_io.sv` now instantiates the hardened DQS delay macro
instead of the previous adpll_gen behavioral line:

```systemverilog
dqs_line_macro_wrap #(.CORNER(0)) u_dqs_delay (
    .CLK_IN(dqs_pad_i),
    .DQS_CAPTURE(dqs_capture_int),
    .SEL(dqs_tap_value)
);
```

- `update_idle` is still computed from `read_capture_busy`, `dqs_oe` and
  `dq_oe`; the wrapper owns the update/settle contract.
- The macro wrapper has **no `tap_ready` port**, so the one-shot acknowledge
  used by `ddr1_top` is produced in the wrapper as
  `dqs_tap_ready_line = update_idle && dqs_tap_valid`.  This is the same
  one-shot semantics the core expects; it is not a macro-level
  settle/ack protocol and is recorded as a boundary item.
- The previous `dqs_tap_error` wire was removed because the macro has no
  error port.  `DQS_LINE_CELL_PS` / `DQS_LINE_IMPL` parameters are kept for
  API compatibility with `rtl/ddr1_clocked_top.sv` but are unused on the
  macro path.
- The rest of the wrapper (behavioral SSTL-2 pad models, core hookup) is
  unchanged.

## 4. Chip-top netlist scaffold

New files:

- `rtl/ddr1_chiptop.sv` — structural chip-top scaffold:
  - instantiates `ihp130_padring` (hard ring macro) and maps its 37
    top-level ports to the named pad nets used by the wrapper,
  - instantiates `ddr1_ihp130_io` (which contains `ddr1_top` and the DQS
    delay macro) once,
  - exposes the ring/board boundary (`VDDIO/VSSIO/VDD/VSS/VREF`,
    `PAD_DQ[7:0]`, `PAD_DQS`, `PAD_DM`, `PAD_CK`, `PAD_CK_N`, `PAD_A[12:0]`,
    `PAD_BA[1:0]`, `PAD_CKE`, `PAD_CS_N`, `PAD_RAS_N`, `PAD_CAS_N`,
    `PAD_WE_N`, `PU_OK`).
- `rtl/dqs_line_macro_stub.sv` — blackbox view of the hardened
  `dqs_line_macro` macro (ports match the LEF).
- `rtl/ihp130_padring.sv` — blackbox view of the 1680 µm ring (ports match
  the ring GDS top-level port list).
- `rtl/ddr1_top_stub.sv` — blackbox view of the hardened core with the
  current 7-bit tap port and `read_capture_busy`.

Elaboration evidence (Yosys 0.52, local tool):

```
read_verilog -sv rtl/ddr1_chiptop.sv rtl/ddr1_ihp130_io.sv \
             rtl/ddr1_top_stub.sv rtl/ihp130_sstl2_dq_model.sv \
             rtl/dqs_line_macro_wrap.sv rtl/dqs_line_macro_stub.sv \
             rtl/ihp130_padring.sv
hierarchy -check -top ddr1_chiptop
proc
check -assert
```

Result: **0 problems** (`yosys_elab.log`, `yosys_rc.txt = 0`).

## 5. What was not done (honest boundary)

- No physical core-to-pad routing yet.  The chip-top scaffold maps ring
  `PAD_xx` top-level ports to wrapper pad nets by name; the real
  connection has to be made from the pad-cell core-side pins
  (`IN/OUT/OE/PU_OK/VREF/...`) to the core/netlist, not from the die-edge
  `PAD` ports.
- No LibreLane/OpenROAD full chip assembly/PnR.  Only the floorplan draft
  DEF was read back by OpenROAD; no DRC, LVS, connectivity, PDN, EMIR or
  timing was run on the assembled chip.
- No ring-to-core connectivity check beyond the port-name mapping; ring
  DRC/LVS remains the standalone result from the 2026-12-25 report.
- No ring/core PDN stitching, no power/ground rail resistance check on the
  assembled chip, no package/bondplan rework.

## 6. Archive and commit

- Archive: `results/ihp130/chiptop-20261226/`
  (`SHA256SUMS`, pad-cell LEFs + manifest, floorplan draft DEF,
  floorplan feasibility JSON, elaboration log, OpenROAD DEF read log,
  README).
- Tracked changes in this pass:
  - `rtl/ddr1_chiptop.sv`, `rtl/dqs_line_macro_stub.sv`,
    `rtl/ihp130_padring.sv`, `rtl/ddr1_top_stub.sv`
  - `rtl/ddr1_ihp130_io.sv` (delay macro swap only)
  - `generator/emit_ihp130_pad_lefs.py` (LEF extractor)
  - generated LEFs in `flow/ihp130_chiptop_build/macro/`
  - `flow/ihp130_chiptop_build/chiptop_floorplan_draft.def`
  - this report.
