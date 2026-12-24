#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Generate and (optionally) harden the 128-tap DDR1 DQS delay-line macro.

Structural stdcell netlist:
  127 delay elements x 2 x sg13g2_inv_2  (tap 0 = CLK_IN, tap g = after g elements)
  128:1 mux tree: 32 + 8 + 2 = 42 x sg13g2_mux4_1, 1 x sg13g2_mux2_1
Ports: CLK_IN, DQS_CAPTURE, SEL[6:0] (plus power VPWR/VGND from PnR).

LibreLane config: structural netlist is preserved with
SYNTH_ELABORATE_ONLY=true; resizer/CTS/diode steps off so the chain is not
modified; PDN_RAIL_WIDTH=0.44 matches the repository's IHP130 harden fix.
"""
import argparse
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = Path("/tmp/opencode/dqsline_macro_gen")


def write_verilog(out: Path, cell: str) -> Path:
    L = [
        "`default_nettype none",
        "module dqs_line_macro (",
        "    input  wire       CLK_IN,",
        "    input  wire [6:0] SEL,",
        "    output wire       DQS_CAPTURE",
        ");",
        "    wire [127:1] tap;",
    ]
    prev = "CLK_IN"
    for g in range(1, 128):
        mid = f"mid_{g}"
        L.append(f"    wire {mid};")
        L.append(f"    {cell} u_i{g}a (.A({prev}), .Y({mid}));")
        L.append(f"    {cell} u_i{g}b (.A({mid}), .Y(tap[{g}]));")
        prev = f"tap[{g}]"
    L += ["    wire [31:0] m1;", "    wire [7:0] m2;", "    wire [1:0] m3;"]

    def tap(i):
        return "CLK_IN" if i == 0 else f"tap[{i}]"

    for i in range(32):
        L.append(
            f"    sg13g2_mux4_1 u_m1_{i} (.A0({tap(4*i)}), .A1({tap(4*i+1)}), "
            f".A2({tap(4*i+2)}), .A3({tap(4*i+3)}), .S0(SEL[0]), .S1(SEL[1]), .X(m1[{i}]));"
        )
    for i in range(8):
        L.append(
            f"    sg13g2_mux4_1 u_m2_{i} (.A0(m1[{4*i}]), .A1(m1[{4*i+1}]), "
            f".A2(m1[{4*i+2}]), .A3(m1[{4*i+3}]), .S0(SEL[2]), .S1(SEL[3]), .X(m2[{i}]));"
        )
    for i in range(2):
        L.append(
            f"    sg13g2_mux4_1 u_m3_{i} (.A0(m2[{4*i}]), .A1(m2[{4*i+1}]), "
            f".A2(m2[{4*i+2}]), .A3(m2[{4*i+3}]), .S0(SEL[4]), .S1(SEL[5]), .X(m3[{i}]));"
        )
    L += [
        "    sg13g2_mux2_1 u_m4 (.A0(m3[0]), .A1(m3[1]), .S(SEL[6]), .X(DQS_CAPTURE));",
        "endmodule",
        "`default_nettype wire",
        "",
    ]
    p = out / "dqs_line_macro.v"
    p.write_text("\n".join(L))
    return p


def write_config(out: Path, die=(0, 0, 100, 80), clock_period=50) -> Path:
    cfg = {
        "DESIGN_NAME": "dqs_line_macro",
        "VERILOG_FILES": ["dir::dqs_line_macro.v"],
        "CLOCK_PORT": "CLK_IN",
        "CLOCK_PERIOD": clock_period,
        "FP_SIZING": "absolute",
        "DIE_AREA": list(die),
        "SYNTH_ELABORATE_ONLY": True,
        "RUN_CTS": False,
        "RUN_LINTER": False,
        "DESIGN_REPAIR_BUFFER_INPUT_PORTS": False,
        "DESIGN_REPAIR_BUFFER_OUTPUT_PORTS": False,
        "DESIGN_REPAIR_REMOVE_BUFFERS": False,
        "MAX_FANOUT_CONSTRAINT": 0,
        "RUN_HEURISTIC_DIODE_INSERTION": False,
        "RUN_POST_GPL_DESIGN_REPAIR": False,
        "RUN_POST_GRT_DESIGN_REPAIR": False,
        "RUN_POST_CTS_RESIZER_TIMING": False,
        "RUN_POST_GRT_RESIZER_TIMING": False,
        "RUN_ANTENNA_REPAIR": False,
        "RUN_IRDROP_REPORT": False,
        "RUN_MCSTA": False,
        "PDN_RAIL_WIDTH": 0.44,
    }
    p = out / "config.json"
    p.write_text(json.dumps(cfg, indent=2) + "\n")
    return p


def pdk_root():
    base = Path(os.path.expanduser("~/.ciel/ciel/ihp-sg13/versions"))
    vers = sorted(p.name for p in base.iterdir())
    return base / vers[-1] / "ihp-sg13g2"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--cell", default="sg13g2_inv_2")
    ap.add_argument("--run-tag", default="dqsline")
    ap.add_argument("--run", action="store_true")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    v = write_verilog(args.out, args.cell)
    c = write_config(args.out)
    print(json.dumps({"verilog": str(v), "config": str(c), "cell": args.cell}, indent=2))
    if args.run:
        pdk = pdk_root()
        cmd = (
            f"unset ALL_PROXY all_proxy; librelane {c} --manual-pdk "
            f"--pdk-root '{pdk.parent}' --pdk ihp-sg13g2 --scl sg13g2_stdcell "
            f"--run-tag {args.run_tag}"
        )
        raise SystemExit(subprocess.call(["nix-shell", "/opt/librelane", "--run", cmd], cwd=args.out))


if __name__ == "__main__":
    main()
