#!/usr/bin/env python3
"""First-order package + board SI timing budget for DDR1.

Reads a per-pin QFN package RLC JSON and adds an explicit FR4 board estimate.
This is a planning budget, not IBIS/3D-EM/SSN signoff.
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_QFN = ROOT / "reports/ddr1/qfn48_pkg_rlc.json"
DEFAULT_OUT = ROOT / "reports/ddr1/pkg_si_budget.json"

# Board assumptions, to be replaced by the real stack-up / length table.
BOARD = {
    "stackup": "4-layer FR4, 50 ohm microstrip",
    "trace_len_mm": 25.0,
    "eps_eff": 3.4,
    "tpd_ps_per_mm": 6.2,
    "length_mismatch_mm_max": 5.0,
    "connector_ssn_ps": 20.0,
}


def budget(pkg):
    pins = pkg["pins"]
    flights = [p["t_l_over_50_ps"] for p in pins]
    lc = [((p["l_total_nh"] * 1e-9) * (p["c_total_pf"] * 1e-12)) ** 0.5 * 1e12
          for p in pins]
    board_flight = BOARD["trace_len_mm"] * BOARD["tpd_ps_per_mm"]
    board_skew = BOARD["length_mismatch_mm_max"] * BOARD["tpd_ps_per_mm"]
    pkg_skew = max(flights) - min(flights)
    total_skew = pkg_skew + board_skew + BOARD["connector_ssn_ps"]
    return {
        "package": {
            "l_nh": [min(p["l_total_nh"] for p in pins),
                     max(p["l_total_nh"] for p in pins)],
            "r_ohm": [min(p["r_total_ohm"] for p in pins),
                      max(p["r_total_ohm"] for p in pins)],
            "c_pf": max(p["c_total_pf"] for p in pins),
            "flight_l_over_50_ps": [min(flights), max(flights)],
            "flight_sqrt_lc_ps": [min(lc), max(lc)],
            "pin_to_pin_flight_skew_ps": pkg_skew,
        },
        "board": BOARD | {
            "flight_ps": board_flight,
            "length_mismatch_skew_ps": board_skew,
        },
        "channel_budget": {
            "absolute_flight_ps": max(flights) + board_flight,
            "matched_flight_cancels": True,
            "skew_terms_ps": {
                "package_pin_to_pin": pkg_skew,
                "board_length_mismatch": board_skew,
                "connector_ssn": BOARD["connector_ssn_ps"],
            },
            "total_skew_ps": total_skew,
            "fraction_ui_133mhz": total_skew / 7500.0,
            "fraction_ui_166mhz": total_skew / 6000.0,
        },
        "sdc_recommendation": {
            "pkg_flight_ns": round(max(flights) / 1000.0, 3),
            "channel_skew_ns": round(total_skew / 1000.0, 3),
            "note": "add channel_skew to read/write uncertainty unless DQS training removes it",
        },
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rlc", type=Path, default=DEFAULT_QFN)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--sdc-pkg-flight-ns", type=float, default=0.061)
    ap.add_argument("--sdc-channel-skew-ns", type=float, default=0.068)
    ap.add_argument("--baseline-rlc", type=Path, default=None)
    args = ap.parse_args()

    pkg = json.loads(args.rlc.read_text())
    out = budget(pkg)
    src = args.rlc.relative_to(ROOT) if args.rlc.is_relative_to(ROOT) else args.rlc
    out["meta"] = {
        "source": str(src),
        "model": "first-order package RLC + estimated FR4 board; not IBIS/3D EM",
        "signoff": False,
    }
    new_flight_ns = round(out["package"]["flight_l_over_50_ps"][1] / 1000.0, 3)
    new_skew_ns = round(out["channel_budget"]["total_skew_ps"] / 1000.0, 3)
    out["sdc_comparison"] = {
        "sdc_pkg_flight_ns": args.sdc_pkg_flight_ns,
        "sdc_channel_skew_ns": args.sdc_channel_skew_ns,
        "budget_pkg_flight_ns": new_flight_ns,
        "pkg_flight_delta_ns": round(new_flight_ns - args.sdc_pkg_flight_ns, 3),
        "pkg_flight_margin_ns": round(args.sdc_pkg_flight_ns - new_flight_ns, 3),
        "pkg_flight_holds": new_flight_ns <= args.sdc_pkg_flight_ns,
        "budget_channel_skew_ns": new_skew_ns,
        "channel_skew_delta_ns": round(new_skew_ns - args.sdc_channel_skew_ns, 3),
        "channel_skew_margin_ns": round(args.sdc_channel_skew_ns - new_skew_ns, 3),
        "channel_skew_holds": new_skew_ns <= args.sdc_channel_skew_ns,
        "note": "comparison uses worst-case package L/50 flight and total channel skew",
    }
    if args.baseline_rlc:
        base_pkg = json.loads(args.baseline_rlc.read_text())
        base = budget(base_pkg)
        bsrc = (args.baseline_rlc.relative_to(ROOT)
                if args.baseline_rlc.is_relative_to(ROOT) else args.baseline_rlc)
        out["baseline_comparison"] = {
            "baseline_source": str(bsrc),
            "baseline_package_l_nh": base["package"]["l_nh"],
            "baseline_package_r_ohm": base["package"]["r_ohm"],
            "baseline_package_flight_ps": base["package"]["flight_l_over_50_ps"],
            "baseline_pin_to_pin_skew_ps": base["package"]["pin_to_pin_flight_skew_ps"],
            "delta_l_max_nh": round(out["package"]["l_nh"][1] - base["package"]["l_nh"][1], 4),
            "delta_r_max_ohm": round(out["package"]["r_ohm"][1] - base["package"]["r_ohm"][1], 5),
            "delta_flight_max_ps": round(out["package"]["flight_l_over_50_ps"][1] - base["package"]["flight_l_over_50_ps"][1], 2),
            "delta_pin_to_pin_skew_ps": round(out["package"]["pin_to_pin_flight_skew_ps"] - base["package"]["pin_to_pin_flight_skew_ps"], 2),
            "delta_total_skew_ps": round(out["channel_budget"]["total_skew_ps"] - base["channel_budget"]["total_skew_ps"], 2),
        }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
