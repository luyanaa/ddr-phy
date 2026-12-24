# IHP130 DDR1 golden v18 PEX deck — rebuild and verification

Date: 2026-12-24
Branch: `ddr1-ihp130`
Base: `44b12bd` (includes earlier pad-ring work `8af9b6a`)
Status: **rebuilt and probe-verified; signoff=false.**

## 1. Why this was needed

The 2026-11-30 v18 golden deck (`md5 099eccfa9ce310f456800e4956005dc7`)
existed only under `/tmp/opencode/pipeit/tm2v18/` and was lost in the
machine migration. The deck committed under
`results/ihp130/sstl2-dq-route-eco/sstl2_dq_pex.spice`
(`md5 d6a095618ff24ffeeea44e44a5723ced`) is the **pre-TM1/TM2-rewire**
deck. Lane B's power-up Hi-Z + ESD report accidentally used that old deck,
which is why its ESD metal resistance (50.9 Ω / 28.9 Ω forward/negative)
contradicted the post-rewire rppd→PAD value (~12.5 Ω). Downstream ESD/Hi-Z
and pad-ring measurements must be re-run/updated against the rebuilt
golden deck below.

## 2. Reconstruction

Inputs: committed `sch/pads/ihp130/sstl2_dq.spice` (golden),
`generator/ihp130_dq_layout.py` (with `IHP_TOP`/`IHP_BASENAME`
parameterization from `8af9b6a`; DQ output geometry verified identical to
the pre-parameterization generator / archived
`results/ihp130/padring-tx-20261224/dq_baseline/sstl2_dq.gds`),
KLayout 0.30.12, Magic 8.3 (revision 685), PDK
`ihp-sg13/89d42ee6...`, ngspice 44.2 with OSDI/KLU
(`~/.local/ngspice-44.2`).

Pipeline (same `pipeit` stages, `tools/ihp130_pex/pipe_probe.py`):

1. generator → `sstl2_dq.gds` / `sstl2_dq_rc.gds` / `sstl2_dq_lvs.spice`
2. KLayout flat SG13G2 DRC → **ndrc = 0** (`pipe/drc.lyrdb`)
3. KLayout SG13G2 LVS → **`INFO : Congratulations! Netlists match.`**
   (`pipe/pipe.log`, `pipe/lvs.lvsdb`)
4. Magic RC extraction → `pipe/sstl2_dq_rc.spice`
5. `generator/pex_ihp130_dq.py` → `sstl2_dq_pex.spice`
   - raw elements: `{X: 273, R: 7282, C: 2007}`
   - reductions: `short_aliases: 1`, 3 capacitive-only nodes folded

Rebuilt deck: **`md5 07a8e696b74e471cca63e33a51ac86a1`**.

## 3. Probe verification (core criterion)

Run: `tools/ihp130_pex/probe_runner.py` on the rebuilt deck at `ss_low`
(ss / wcs / 125 °C / VDD 1.08 V / VDDIO 2.30 V, 50 Ω to VTT, 5 pF),
same bench as the archived reference
`results/ihp130/pad-rewire-raw-20261130/tm2v18_probe_probe_result.json`.

| metric | rebuilt | v18 reference | Δ | verdict |
|---|---:|---:|---:|---|
| tx_rise | 1.765922 ns | 1.765922 ns | 0.0 fs | PASS |
| tx_fall | 1.890796 ns | 1.890797 ns | −1.0 fs | PASS |
| rx_rise | 1.401409 ns | 1.401409 ns | 0.0 fs | PASS |
| rx_fall | 1.612576 ns | 1.612576 ns | 0.0 fs | PASS |
| oe_off_h | 2.658145 ns | 2.658144 ns | +1.0 fs | PASS |
| tx_low | 0.6324828 V | 0.6324829 V | −0.1 µV | PASS |
| tx_high | 1.670822 V | 1.670822 V | 0 V | PASS |

Additional matching measurements: `oe_on_l`, `oe_on_h`, `oe_off_l`,
`tx_io_peak`, `guard_off_h/l`, `rx_level_min`, and the internal-node
crossings all reproduce the reference to the last printed digit.
The task criterion is ≤10 ps; observed worst difference is **1 fs**, i.e.
one digit of ngspice's printed precision. **Verdict: PASS.**

`mesh2.py` on the rebuilt deck: `R_rppdout_to_pad = 12.99 Ω`,
`R_rppd_to_drvp = 9.58 Ω`, `R_rppd_to_drvn = 10.10 Ω`,
`R_vddio_to_srcp = 4.04 Ω`, `R_vssio_to_srcn = 6.44 Ω`. This is the
post-rewire magnitude (~13 Ω), not the pre-rewire ~50 Ω; the report's
"~12.5 Ω" is consistent within extraction/rounding.

### 3.1 probe_runner `.meas` newline bug fixed

`tools/ihp130_pex/probe_runner.py` concatenated `transient_deck()`'s last
`.meas` line directly with the first probe `.meas` line (missing newline),
which made `rx_level_max` and `pg_fall_r` missing/null in the archived v18
reference. A newline was inserted between the transient body and probe
block. Core metrics are unchanged; those two fields now measure normally
(`rx_level_max = 1.117592 V`, `pg_fall_r = 1.498049 ns`).

## 4. Why the deck md5 is not the historical `099ecc...` (diagnosed)

The rebuilt deck is **not byte-identical** to the lost v18 file, although
its electrical response matches in every probed metric. Root cause verified
diagnostically: **Magic 8.3 `extresist` does not produce a deterministic
RC-subdivision/ordering on byte-identical GDS**.

Evidence (`diagnostics/magic_nondeterminism.json` in the archive): four
Magic runs from identical `sstl2_dq_rc.gds` geometry/text produced:

| run | Magic RC lines | PEX raw R / C | RC md5 |
|---|---:|---:|---|
| original c1a7457 generator GDS | 9541 | 7262 / 2000 | `3a5855e1…` |
| rebuilt goldenv18 | 9568 | 7282 / 2007 | `dc94dadd…` |
| magdet1 (same GDS rerun) | 9603 | 7315 / 2009 | `d45e2e2f…` |
| magdet2 (same GDS rerun) | 9539 | 7259 / 2001 | `8941b491…` |

All four produce identical `mesh2` effective resistances (9.58 / 10.10 /
4.04 / 6.44 / 12.99 Ω). The geometry itself is stable: the generator's
merged-region signature and metadata equal the archived pre-change DQ
baseline. The historical `099eccfa...` hash therefore pins one particular
Magic decomposition, not a reproducible electrical artifact; the new
golden deck records a concrete reproducible **electrical** witness
(probe table) plus a documented concrete file hash.

## 5. Permanent archive and tracked authoritative copy

- Git-ignored persistent archive:
  `results/ihp130/pad-golden-v18/`
  - `sstl2_dq_pex.spice`
  - `pipe/` (GDS, RC, LVS/DRC logs, pipe.log, metadata)
  - `probe/` (probe.spice, probe_result.json, ngspice.out)
  - `verification.json`, `diagnostics/magic_nondeterminism.json`
  - `md5sum.txt`, `README.md`, `SHA256SUMS`
- **Git-tracked authoritative deck**:
  `sch/pads/ihp130/sstl2_dq_pex_golden.spice`
  (`md5 07a8e696b74e471cca63e33a51ac86a1`)

Rationale for tracking the 425 KB PEX deck in git: the repository already
tracks PEX/extracted SPICE evidence (e.g. `reports/gf180_*_pex.spice`,
`reports/gf180_chip_top_truth_extracted.spice`, 1.9 MB), while `results/`
is git-ignored. The golden deck is the base for downstream pad/PEX
measurements and must not depend on `/tmp`; tracking it next to the pad
schematics makes it recoverable with the repo.

`specs/ddr1/ihp130-sstl2.yaml` `golden_netlist_md5` is updated to the new
authoritative deck and points at the tracked path, with the historical
`099ecc...` noted in this report.

## 6. Downstream action

- Lane B / ESD / Hi-Z and any future pad-pad/ring measurements: use
  `sch/pads/ihp130/sstl2_dq_pex_golden.spice` (or archive copy), **not**
  `results/ihp130/sstl2-dq-route-eco/sstl2_dq_pex.spice`.
- Do not use historical md5 `099eccfa...` as a byte-equality gate; use the
  probe reference table (+ `verification.json`) as the electrical gate.
