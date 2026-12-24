#!/bin/sh
# Generate the CK=10 ns DDR1 bundle used by the IHP130 full-top harden.
set -eu
cd "$(dirname "$0")/.."
PYTHON=${PYTHON:-python3}
OUT=${1:-flow/runs/ddr1_top_build}
mkdir -p "$OUT"
"$PYTHON" generator/emit_ddr1.py "$OUT" --ck-period-ps 10000

# Upstream adpll_gen DQS delay-line physical RTL (read-only source, copied
# into the bundle so the harden inputs are self-contained).  The simulated
# IO wrapper uses ddr1_dqs_delay_line_phys.v via ddr_dqs_delay_adpll.sv; the
# consumer-side wrapper DDR1_DQS_DELAY is kept alongside as the upstream
# reference wrapper.  Testbenches are deliberately not copied.
ADPLL_GEN=${ADPLL_GEN:-/home/yanlu/adpll_gen}
for f in ddr1_dqs_delay.v ddr1_dqs_delay_line_phys.v; do
    cp "$ADPLL_GEN/src/$f" "$OUT/$f"
done
