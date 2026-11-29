# IHP130 PEX iteration toolkit

Methodology assets re-homed from the 2026-11-30 TM1/TM2 rewiring closure
(`reports/ddr1/ihp130-pex-rewire-closure-20261130.md`). Working outputs go to
`/tmp` (ephemeral); only these tools are versioned.

| tool | purpose |
|---|---|
| `pipeit.py` | shared pipeline constants/steps: KLayout layout gen -> flat DRC -> LVS -> Magic RC extraction -> PEX deck assembly (magic `res.ext` coordinates are in **5 nm units**; nodes are named after their lowest metal layer) |
| `pipe_probe.py` | full pipeline + tran-only probe run per netlist variant (~2.5 min/point) |
| `probe_runner.py` | tran-only probe runner with connectivity-derived internal node mapping — immune to layout renaming; the reliable measurement path (the ss_low DC bench does not converge on the big PEX netlist) |
| `mesh2.py` | effective-resistance solver on the extracted RC mesh (scipy sparse; a gmin leak to ground is required or floating islands make the matrix singular) |
| `mkvar.py` | parameterized sizing-variant builder — rewrites geometry fields of the **current** golden netlist in place, so it tracks golden drift; `DEFAULTS` is the 2026-11-30 converged point |

Environment requirements: the patched KLayout 0.30.12 at the nix store path
in `pipeit.py` (system 0.30.0 mis-reports LVS), Magic 8.3 via `xvfb-run`,
ngspice 44.2 with OSDI, Ciel SG13G2 `89d42ee6d2fd9b50b86a1aada6fee6673c3e6008`.

Usage example:

```sh
python3 tools/ihp130_pex/mkvar.py /tmp/variant.spice '{"drvh_w": 500}'
python3 tools/ihp130_pex/pipe_probe.py mytag /tmp/variant.spice
python3 -c "import sys; sys.path.insert(0,'tools/ihp130_pex'); \
  from mesh2 import analyze; import json; \
  print(json.dumps(analyze('/tmp/opencode/pipeit/mytag/sstl2_dq_pex.spice','mytag')))"
```
