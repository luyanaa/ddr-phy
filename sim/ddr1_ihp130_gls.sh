#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# SDF-annotated gate-level (GLS) regression for the hardened IHP130 ddr1_top.
#
# DUT : flow/runs/ihp130-ddr1_top-v2/final/nl/ddr1_top.nl.v (flattened core)
# SDF : final/sdf/{nom_fast_1p32V_m40C,nom_slow_1p08V_125C,nom_typ_1p20V_25C}
# TB  : tb/tb_ddr1_loop_gls.sv + sim/ddr1_device_model.sv (core pin boundary,
#       same traffic/scoreboards as the RTL loop regression).
#
# Toolchain: Icarus Verilog 12 (`iverilog -gspecify`, `$sdf_annotate`).
# Icarus does not implement $setuphold/$recrem/$width timing checks, and the
# PDK Verilog model drives its flop inputs through the delayed_* nets created
# by those checks.  This script therefore derives a temporary functional+path
# model from the PDK file: timing-check calls are removed and
# assign delayed_X = X is added.  Module path delays are still present in
# specify blocks and ARE annotated from SDF (IOPATH + INTERCONNECT).  Timing
# checks / notifier behavior are NOT modeled; see
# reports/ddr1/ihp130-gls-20261224.md for the honest limits.
#
# Env overrides:
#   IHP_PDK                  PDK root (default current machine version)
#   GLS_NETLIST              post-PnR netlist
#   GLS_SDF_ROOT             root containing the three corner directories
#   GLS_SDF_CORNERS          default "fast slow typ"
#   GLS_CKS                  default "10000 11000 12000"
#   GLS_READ_CORNERS         default "-1 0 1"  (tDQSCK offset sign/magnitude)
#   GLS_CAPTURE_DELAY_PS     default 5000      (external DQS delay; see report)
#   GLS_JOBS                 parallel vvp runs (default 4)
#   GLS_TIMEOUT              per-run timeout seconds (default 900)
#   GLS_LOG_DIR              optional directory for compile/run logs + summary
#   GLS_WORK                 optional scratch directory (kept on failure)
set -eu
cd "$(dirname "$0")/.."

python=${PYTHON:-python3}
if ! "$python" -c 'import migen, litex' 2>/dev/null; then
    echo 'Install migen==0.9.2 and litex==2024.12 in the PYTHON environment.' >&2
    exit 1
fi
export PYTHONDONTWRITEBYTECODE=1

IHP_PDK=${IHP_PDK:-$HOME/.ciel/ciel/ihp-sg13/versions/89d42ee6d2fd9b50b86a1aada6fee6673c3e6008/ihp-sg13g2}
PDK_V=$IHP_PDK/libs.ref/sg13g2_stdcell/verilog
NL=${GLS_NETLIST:-flow/runs/ihp130-ddr1_top-v2/final/nl/ddr1_top.nl.v}
SDF_ROOT=${GLS_SDF_ROOT:-flow/runs/ihp130-ddr1_top-v2/final/sdf}
SDF_CORNERS=${GLS_SDF_CORNERS:-"fast slow typ"}
GLS_CKS=${GLS_CKS:-"10000 11000 12000"}
READ_CORNERS=${GLS_READ_CORNERS:-"-1 0 1"}
CAP_DELAY=${GLS_CAPTURE_DELAY_PS:-5000}
JOBS=${GLS_JOBS:-4}
TMO=${GLS_TIMEOUT:-900}
LOG_DIR=${GLS_LOG_DIR:-}

for f in "$NL" "$PDK_V/sg13g2_stdcell.v" "$PDK_V/sg13g2_udp.v"; do
    [ -f "$f" ] || { echo "missing required input: $f" >&2; exit 2; }
done
SDF_ROOT=$(cd "$SDF_ROOT" && pwd)
NL=$(cd "$(dirname "$NL")" && pwd)/$(basename "$NL")

sdf_for() {
    case "$1" in
        fast) echo "$SDF_ROOT/nom_fast_1p32V_m40C/ddr1_top__nom_fast_1p32V_m40C.sdf" ;;
        slow) echo "$SDF_ROOT/nom_slow_1p08V_125C/ddr1_top__nom_slow_1p08V_125C.sdf" ;;
        typ)  echo "$SDF_ROOT/nom_typ_1p20V_25C/ddr1_top__nom_typ_1p20V_25C.sdf" ;;
        *) echo "unknown SDF corner: $1" >&2; exit 2 ;;
    esac
}

if [ -n "${GLS_WORK:-}" ]; then
    WORK=$GLS_WORK
    mkdir -p "$WORK"
    KEEP_WORK=1
else
    WORK=$(mktemp -d)
    KEEP_WORK=0
fi
trap '[ "$KEEP_WORK" -eq 1 ] || rm -rf "$WORK"' EXIT

if [ -n "$LOG_DIR" ]; then
    mkdir -p "$LOG_DIR"
    LOGS=$(cd "$LOG_DIR" && pwd)
else
    LOGS=$WORK/logs
    mkdir -p "$LOGS"
fi

# Derive an Icarus-compatible stdcell model without touching the PDK.
"$python" - "$PDK_V/sg13g2_stdcell.v" "$WORK/sg13g2_stdcell_gls.v" <<'PY'
import re
import sys

src = open(sys.argv[1]).read()
# Icarus does not support timing-check system tasks; the PDK flop models use
# their delayed_* outputs as the functional D/CLK/RESET inputs.
src = re.sub(r'\$(setuphold|recrem|width)\s*\([^;]*;\s*', '', src)
out = []
for chunk in re.split(r'(?=^module\s)', src, flags=re.M):
    if chunk.startswith('module'):
        names = sorted(set(re.findall(r'\bdelayed_([A-Za-z0-9_]+)\b', chunk)))
        assigns = '\n'.join(f'\tassign delayed_{n} = {n};' for n in names)
        idx = chunk.rfind('endmodule')
        chunk = chunk[:idx] + assigns + '\n' + chunk[idx:]
    out.append(chunk)
open(sys.argv[2], 'w').write(''.join(out))
PY

for ck in $GLS_CKS; do
    mkdir -p "$WORK/ck$ck"
    if ! "$python" generator/emit_ddr1.py "$WORK/ck$ck" --ck-period-ps "$ck" >/dev/null; then
        echo "emit_ddr1 failed at CK=$ck" >&2
        exit 1
    fi
done

for corner in $SDF_CORNERS; do
    sdf=$(sdf_for "$corner")
    [ -f "$sdf" ] || { echo "missing SDF: $sdf" >&2; exit 2; }
    for ck in $GLS_CKS; do
        tol=$((ck / 4))
        vvp="$WORK/gls_${corner}_ck${ck}.vvp"
        clog="$LOGS/compile_${corner}_ck${ck}.log"
        if ! iverilog -g2012 -gspecify -T typ -I "$WORK/ck$ck" -s tb_ddr1_loop_gls \
            -Ptb_ddr1_loop_gls.WRITE_DQS_TOL_PS="$tol" \
            -Ptb_ddr1_loop_gls.DQS_CAPTURE_DELAY_PS="$CAP_DELAY" \
            -DSDF_FILE="\"$sdf\"" -o "$vvp" \
            "$PDK_V/sg13g2_udp.v" "$WORK/sg13g2_stdcell_gls.v" "$NL" \
            tb/tb_ddr1_loop_gls.sv sim/ddr1_device_model.sv \
            sim/ddr1_timing_checker.sv >"$clog" 2>&1; then
            echo "iverilog failed $corner CK=$ck (see $clog)" >&2
            exit 1
        fi
    done
done

SUMMARY=$LOGS/summary.txt
: > "$SUMMARY"
JOBS_FILE=$WORK/jobs.txt
: > "$JOBS_FILE"
for corner in $SDF_CORNERS; do
    for ck in $GLS_CKS; do
        for r in $READ_CORNERS; do
            echo "$corner $ck $r" >> "$JOBS_FILE"
        done
    done
done

export WORK LOGS TMO
xargs -n3 -P "$JOBS" sh -c '
    corner=$1; ck=$2; r=$3
    log="$LOGS/gls_${corner}_ck${ck}_r${r}.log"
    if timeout "$TMO" vvp "$WORK/gls_${corner}_ck${ck}.vvp" "+READ_CORNER=$r" \
        >"$log" 2>&1 && grep -q "^DDR1_LOOP_PASS" "$log"; then
        echo "PASS $corner ck=$ck corner=$r $(grep "^DDR1_LOOP_PASS" "$log")"
    else
        echo "FAIL $corner ck=$ck corner=$r $(tail -3 "$log" | tr "\n" " ")"
    fi
' _ <"$JOBS_FILE" >> "$SUMMARY"

cat "$SUMMARY"
if grep -q '^FAIL' "$SUMMARY"; then
    KEEP_WORK=1
    exit 1
fi
echo "GLS_MATRIX_PASS $(grep -c '^PASS' "$SUMMARY") runs capture_delay_ps=$CAP_DELAY"
