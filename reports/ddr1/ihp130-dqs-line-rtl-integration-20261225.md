# IHP130 DDR1 DQS delay-line RTL integration decision + macro functional wrapper

Date: 2026-12-25
Branch: `ddr1-ihp130`
Scope: RTL/spec integration for the 128-code `dqs_line_macro`
(`reports/ddr1/ihp130-dqs-line-macro-20261224.md`). **RTL functional
regression only; no PEX/physical signoff, no pad-ring change.**
`rtl/ddr1_ihp130_io.sv` instance is intentionally untouched (chip-top batch);
`generator/`, `flow/`, and ring files are untouched.

New/changed tracked files:
- `rtl/ddr_dqs_delay_adpll.sv` — `MAX_TAP` parameter (default full range) + saturation
- `rtl/ddr1_top.sv` — `MAX_TAP` parameter, trainer uses it, old hardcoded 51 removed
- `rtl/dqs_line_macro_wrap.sv` — synthesizable macro-interface wrapper
- `rtl/dqs_line_macro_pex_model.sv` — PEX-table functional model
- `specs/ddr1/ihp130-dqs-line.yaml` — capture/training budget + cap policy
- this report

Archive: `results/ihp130/dqs-line-rtl-20261225/` (logs, TBs, `SHA256SUMS`,
`environment.txt`, `commands.txt`).

## 0. Summary

| Item | Decision / result | Evidence |
|---|---|---|
| `MAX_TAP` final value | **127** for `TAP_BITS=7` (`(1 << TAP_BITS) - 1`), parameterized in both `ddr_dqs_delay_adpll` and `ddr1_top` | `rtl/ddr_dqs_delay_adpll.sv:57`, `rtl/ddr1_top.sv:16,217,241-242` |
| Old fixed 51 | Removed; PEX output at code 51 is TT **4.022 ns**, SS **6.269 ns**, FF **2.714 ns** — fails the 4.25–5.75 ns target at every corner | `training_budget_codes.txt`; §1 |
| Corner-adaptive cap | **Required in system**: SS **47**, TT **88**, FF **127**; default full 127 is FF-safe and required for FF, SS must be capped before training to avoid >10 ns alias | `specs/ddr1/ihp130-dqs-line.yaml`; §1.2 |
| Training budget | Target absolute 4.25–5.75 ns (5.0 ± 0.75 tDQSCK); code-0 macro baseline 0.441–1.062 ns included; symbol ranges cover all corners | `specs/ddr1/ihp130-dqs-line.yaml`; §2 |
| Functional wrapper | `dqs_line_macro_wrap` ports match LEF exactly (`CLK_IN/DQS_CAPTURE/SEL[6:0]/VPWR/VGND`); synthesis instantiates `dqs_line_macro`; sim model reproduces 128-code PEX rise table + code-0 mux baseline | `port_alignment.txt`; `model_vs_pex_output.txt`; `run_c{0,1,2}.log` |
| RTL regression | LiteDRAM 9-corner + training PASS; ihp130 pad loop TT 9/9 & SS 9/9 PASS; delay/train unit tests PASS; wrapper/model 3×128 PASS; Yosys elaboration PASS | §§4, `results/ihp130/dqs-line-rtl-20261225/` |
| FF span shortfall 0.152 ns | **Accept** (absolute FF max 6.039 ns covers 5.75 target with 0.289 ns headroom); no load-cell ECO now | §5 |

## 1. `MAX_TAP` decision and RTL changes

### 1.1 Why 51 is wrong for the hardened 128-code macro

Macro PEX (`tap_results_clean.json` + `out_results.json` code-0 baseline
TT 654 / SS 1062 / FF 441 ps = 0.44–1.06 ns):

| Corner | output at code 51 (approx) | target 4.25–5.75 ns? | code at 4.25 / 5.0 / 5.75 ns |
|---|---:|---|---|
| TT | 4.022 ns | no (below low edge) | 55 / 66 / 78 |
| SS | 6.269 ns | no (above high edge) | 32 / 39 / 46 |
| FF | 2.714 ns | no (far below) | 86 / 103 / 120 |

The old comment justified 51 from SS ~100 ps/code reaching one bit time.
With the real 2×`inv_2` PEX chain (65.7/101.6/44.3 ps mean step TT/SS/FF),
code 51 is only TT 3.368 ns / SS 5.207 ns / FF 2.273 ns at the tap node;
adding the mux baseline leaves TT/FF outside the GLS capture window.
Code 127 reaches absolute TT 8.958 ns / SS 13.921 ns / FF 6.039 ns.

### 1.2 Corner-adaptive observation cap

Yes, a corner-adaptive upper bound is still needed, but it is a **runtime
corner/strap cap**, not the RTL compile default:

| Corner | recommended `MAX_TAP` | why |
|---|---:|---|
| FF | **127** | absolute top 6.039 ns only reached near code 120–127; old 51 only ~2.7 ns |
| TT | **88** | output target 5.75 ns reached ~code 78; 88 keeps headroom while below 10 ns alias (full range 8.96 ns is alias-safe too) |
| SS | **47** | output target 5.75 ns reached ~code 46; tap delay crosses the 10 ns DQS period at code 99 (output alias earlier), and higher codes also exceed the target |

A single fixed small cap cannot serve all three corners. A fixed 127 default
is required so FF/TT can reach the target; **for SS, an uncapped sweep can
observe aliased windows above ~10 ns**, so integration must apply the SS cap
(or a later alias-rejection/training policy) before training. The mechanism
now is a parameter on `ddr1_top`/`ddr_dqs_delay_adpll` (named `MAX_TAP`,
default `(1 << TAP_BITS) - 1`; for 7-bit = 127); the previous reports'
`TRIM_SEL` corner-strap plan remains the final runtime source (G7 open).
The new spec records the recommended per-corner table.

### 1.3 RTL edits

- `rtl/ddr_dqs_delay_adpll.sv`:
  - added `parameter integer MAX_TAP = (1 << TAP_BITS) - 1` (at end of
    parameter list, default preserves legacy full range);
  - `MAX_TAP_CODE` saturates requests above the cap when selecting
    `select_tap` (prevents out-of-range index use; default full range is a
    no-op); parameter check `0 <= MAX_TAP < CODES`;
  - header updated to mention macro wrapper/PEX path and cap semantics.
- `rtl/ddr1_top.sv`:
  - added `parameter integer MAX_TAP = (1 << TAP_BITS) - 1` (appended after
    `TRAIN_ADDR` to preserve positional compatibility);
  - trainer instantiation now `.MAX_TAP(MAX_TAP)` instead of hardcoded 51;
  - `TRAIN_ENABLE=0` one-shot `DQS_TAP_CODE` is clamped to `MAX_TAP`;
  - existing callers (`ddr1_ihp130_io.sv`, `tb_ddr1_loop.sv`,
    `tb_ddr1_train.sv` with `TAP_BITS=4`) omit `MAX_TAP` -> default full
    range for their width, no port/API break.
- Backward compatibility verified by existing unit/trainer/loop regressions
  (§4). Note `tb_ddr1_train` (`TAP_BITS=4`) now sees default cap 15 instead
  of the previously truncated 51; it passes with `taps=17`/`taps=16` in the
  two modes.

## 2. Code-0 baseline + capture phase in the training budget

Written to `specs/ddr1/ihp130-dqs-line.yaml` (and referenced from wrapper/
model headers). Budget arithmetic:

- GLS capture target: `5.000 ± 0.750 ns` (tDQSCK) = **4.25–5.75 ns
  absolute at `DQS_CAPTURE`** (from `reports/ddr1/ihp130-gls-20261224.md`
  §2.2; GLS matrix passes 27/27 at 5000 ps).
- Core insertion (from the same GLS report): `dq_i -> capture D`
  fast **1.370–1.865 ns**, typ **2.047–2.791 ns**, slow **3.282–4.474 ns**;
  `dqs_capture` tree **0.334–0.338 ns**.
- Macro line model: `line_delay(code) = code0_output_ps[corner] +
  tap_rise_ps[corner, code]`.
  Code-0 output baseline includes the output mux tree:
  **TT 0.654 ns, SS 1.062 ns, FF 0.441 ns** (PEX `out_results.json`).
- Resulting code ranges for the 4.25–5.75 ns target (from PEX tap table +
  code-0 baseline; ±1 code due to code-dependent mux overhead, full 128-code
  output variation ≤~46 ps in the model comparison):

| Corner | code0 base | code @ 4.25 ns | code @ 5.0 ns | code @ 5.75 ns |
|---|---:|---:|---:|---:|
| TT | 0.654 ns | 55 | 66 | 78 |
| SS | 1.062 ns | 32 | 39 | 46 |
| FF | 0.441 ns | 86 | 103 | 120 |

Thus the training search **must span at least 0–127** for FF/TT reach; SS
uses the capped 47 range. The functional model and spec both encode the
code-0 offset so target calculations do not assume `delay(code0)=0`.

## 3. Macro interface wrapper + PEX functional model

### 3.1 Files and modes

- `rtl/dqs_line_macro_wrap.sv`:
  - ports exactly mirror the ring LEF:
    `CLK_IN`, `DQS_CAPTURE`, `SEL[6:0]`, `VPWR`, `VGND`
    (`port_alignment.txt`: LEF vs wrapper true, no missing/extra);
  - default/synthesis elaborates `dqs_line_macro` macro instance; optional
    `-DDQS_LINE_MACRO_POWER_PINS` connects `VPWR/VGND` if the macro Verilog
    view exposes them (current macro NL is 3 signal pins, power is LEF/PDN);
  - `-DDQS_LINE_USE_PEX_MODEL` selects `dqs_line_macro_pex_model` for
    simulation, with `CORNER` 0=TT/1=SS/2=FF.
- `rtl/dqs_line_macro_pex_model.sv`:
  - 128-entry per-corner PEX tap rise tables from
    `results/ihp130/dqs-line-macro-20261224/analysis/tap_results_clean.json`;
  - code-0 mux baseline from `out_results.json` (TT 654 / SS 1062 / FF 441
    ps) added to the tap table; output is transport-delayed;
  - static low in stays low (initialized low); `VPWR/VGND` ports included
    for interface symmetry but not functionally modeled;
  - model vs the 8-code PEX output transients: **max |diff| = 45.7 ps**
    (`model_vs_pex_output.txt`); fall delay / code-dependent mux variation
    are not separately modeled (documented simulation-only model).

### 3.2 Wrapper/model validation

- All 128 codes × 3 corners: delay equals expected table on every rise;
  `DQS_LINE_MACRO_WRAP_PASS corner={0,1,2} codes=128`
  (`run_c{0,1,2}.log`, `compile_c{0,1,2}.log`, temporary TB archived under
  `results/ihp130/dqs-line-rtl-20261225/tb_dqs_line_macro_wrap.sv`).
- Static-low check passed; parameter validation included.
- Yosys wrapper synthesis/elaboration with macro stub (normal and
  `DQS_LINE_MACRO_POWER_PINS`): `Found and reported 0 problems`
  (`wrapper_yosys.log`).
- Yosys `ddr1_top` elaboration after RTL changes: `0 problems`
  (`yosys_top_elab.log`).
- Wrapper is **not** instantiated in `ddr1_ihp130_io.sv` in this task (as
  requested; chip-top batch owns the instance).

## 4. RTL regression (functional only)

| Regression | Result | Evidence |
|---|---|---|
| `sh sim/ddr1.sh` (LiteDRAM RTL, 3 CK × 3 tDQSCK = 9 corners + trainer active/fail) | **PASS**: 9 `DDR1_LOOP_PASS`, 2 `DDR1_TRAIN_PASS` (`active taps=17`, `fail taps=16`) | `ddr1_litedram_9corner.log:2..24` |
| `sim/ddr1_ihp130.sh`, `PAD_PROFILE=tt` (pad boundary) | **PASS 9/9** | `ddr1_ihp130_pad_tt.log` (9 PASS lines) |
| `sim/ddr1_ihp130.sh`, `PAD_PROFILE=ss` | **PASS 9/9** | `ddr1_ihp130_pad_ss.log` (9 PASS lines) |
| `sim/ddr_dqs_delay_adpll.sh` | **PASS** `DDR_DQS_DELAY_ADPLL_PASS` | `dqs_delay_adpll.log` |
| `sim/ddr_dqs_train.sh` | **PASS** `DDR_DQS_TRAIN_PASS` | `dqs_train.log` |
| MAX_TAP saturation unit test (`MAX_TAP=2`, request code 3 -> 200 ps at 100 ps/tap) | **PASS** `DQS_DELAY_MAX_TAP_SAT_PASS delay_ps=200` | `run_max_tap_sat.log` |
| Wrapper/model per-corner 128-code test | **PASS** 3/3 corners | `run_c{0,1,2}.log` |

Environment caveat: `/grid/adpll_gen` is absent on this machine; the two
existing scripts (`sim/ddr1_ihp130.sh`, `sim/ddr_dqs_delay_adpll.sh`) hardcode
`/grid/adpll_gen/src/...`. They were run from temporary copies with that path
substituted to the read-only upstream `/home/yanlu/adpll_gen` (same
`ddr1_dqs_delay_line_phys.v`, sha256 `a2371d87...`). Repo sim scripts were
not modified (scope). `sim/ddr1.sh` ran directly unchanged.

This is **RTL functional regression, not PEX/physical signoff**. The wrapper
functional model is not wired into the existing pad loop in this batch; the
existing loop exercises the old `ddr_dqs_delay_adpll` + adpll_gen line and
confirms the RTL parameter change did not regress it.

## 5. FF span shortfall (0.152 ns) — disposition

Facts from macro report: FF usable output span code0→code127 is **5.5976 ns**
vs the 5.75 ns span target (short **0.152 ns**), but FF **absolute** output
at code127 is **6.0387 ns**, covering the 5.75 ns absolute target with
**0.289 ns** headroom, and code0 baseline is 0.441 ns (accounted in the
budget above).

**Recommendation: accept the 0.152 ns span shortfall for this integration.**
The binding requirement is absolute capture phase 4.25–5.75 ns, not span
measured from zero; the code-0 baseline consumes part of the span, and the
FF absolute top still covers 5.75 ns. Adding load cells to stretch span would
require a new layout/PEX round and risks the SS 200 ps step limit (current
worst step 129.1 ps, max/avg 1.27) for no target-coverage gain. Revisit only
if the 5.75 ns target grows or a guaranteed minimum *span* (independent of
baseline) becomes a hard spec; in that case add a small load/cap ECO and
recheck all-corner PEX monotonicity/step.

## 6. Unresolved

1. **Corner cap is not automatic**: RTL now exposes `MAX_TAP` (default 127),
   but no `TRIM_SEL` strap or corner detector exists yet. An SS run with the
   default 127 can see aliased capture windows above the 10 ns DQS period
   (tap alias onset code ~99; output earlier). Chip-top must supply the SS
   cap (47; TT 88; FF 127) or training needs alias-rejection.
2. **No chip-top instance yet**: `rtl/ddr1_ihp130_io.sv` still uses
   `ddr_dqs_delay_adpll`/adpll_gen line; wiring `dqs_line_macro_wrap` into
   the chip top, power/LEF connection, and rerunning harden STA/SDF remains
   the next batch.
3. **Functional model limits**: rise table + uniform code-0 mux baseline
   (≤45.7 ps vs 8 PEX output codes); fall delay asymmetry, full 128-code PEX
   output transients, and SPICE-vs-SDF 20–29 % correlation remain open as
   documented in the macro report.
4. **RTL regression scripts** have stale `/grid/adpll_gen` hardcoding in
   `sim/ddr1_ihp130.sh` / `sim/ddr_dqs_delay_adpll.sh` (observed here);
   not changed due task scope, should be normalized to the `/home/yanlu`
   upstream path or env-overridable later.
5. No physical signoff/IR/EM/ESD claim; this report only states RTL
   functional behavior and PEX-table phase budgeting.
