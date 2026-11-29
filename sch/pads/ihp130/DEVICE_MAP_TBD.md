# ihp130

~~Device map is not yet bound (status: TBD).~~ **Superseded 2026-11-30.**

The device map is bound in `specs/pads/devices/ihp130.yaml` (sg13_hv/lv
MOS, diodevdd_2kv/diodevss_2kv, rppd/rhigh; model includes verified against
the local Ciel SG13G2 snapshot, Apache-2.0). The DDR1 SSTL-2 DQ cell
`sstl2_dq.spice` is characterized at the schematic level across 7 PVT
corners and layout/PEX-verified (DRC 0, LVS match) — see
`reports/ddr1/ihp130-pex-rewire-closure-20261130.md` and
`docs/PAD_GENERATOR.md` §IHP SG13G2. This file is retained only as a
historical pointer; the backend verdict remains NO_GO in
`reports/capability_report.md` pending PLL integration, phase-B assembly
and ESD qualification.
