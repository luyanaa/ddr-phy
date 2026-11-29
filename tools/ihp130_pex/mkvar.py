from pathlib import Path
#!/usr/bin/env python3
"""Parameterized DQ variant builder — replaces explicit device lines in golden."""
import sys, json, re

def build(out, p):
    """Render a sizing variant from the CURRENT golden netlist.

    Device lines are located by instance name and their geometry fields are
    rewritten in place, so the tool tracks golden drift instead of pinning a
    historical baseline. p keys: drvh_w/ng, drvl_w/ng, rppd_w/l, xppre_*,
    xpg_*, xng_*, xup_*, xdn_*, ls_cinv_*, ls_nmos_*, ls_pmos_w, xrdown_l,
    xdown_w, xrxb_*, xbias_w, xrp_w, xlp_w, xrbias_l.
    """
    golden = open(str(Path(__file__).resolve().parents[2] / 'sch' / 'pads' / 'ihp130' / 'sstl2_dq.spice')).read()

    def sub(line_prefix, pattern, repl):
        nonlocal golden
        lines = golden.splitlines()
        hits = [i for i, ln in enumerate(lines) if ln.startswith(line_prefix)]
        assert len(hits) == 1, f"line not unique/found: {line_prefix} ({len(hits)})"
        lines[hits[0]] = re.sub(pattern, repl, lines[hits[0]])
        golden = "\n".join(lines) + "\n"

    sub("XDRVH DRIVER", r"w=[\d.]+u l=0.40u ng=\d+", f"w={p['drvh_w']}u l=0.40u ng={p['drvh_ng']}")
    sub("XDRVL DRIVER", r"w=[\d.]+u l=0.45u ng=\d+", f"w={p['drvl_w']}u l=0.45u ng={p['drvl_ng']}")
    sub("XRDRIVER DRIVER", r"w=[\d.]+u l=[\d.]+u", f"w={p['rppd_w']}u l={p['rppd_l']}u")
    sub("XPPRE P_B", r"wn=[\d.]+u wp=[\d.]+u fingers=\d+", f"wn={p['xppre_wn']}u wp={p['xppre_wp']}u fingers={p['xppre_f']}")
    sub("XPG P1", r"wn=[\d.]+u wp=[\d.]+u fingers=\d+", f"wn={p['xpg_wn']}u wp={p['xpg_wp']}u fingers={p['xpg_f']}")
    sub("XNG N_B", r"wn=[\d.]+u wp=[\d.]+u fingers=\d+", f"wn={p['xng_wn']}u wp={p['xng_wp']}u fingers={p['xng_f']}")
    sub("XRP MIRROR", r"w=[\d.]+u l=0.55u", f"w={p['xrp_w']}u l=0.55u")
    sub("XRR SENSE", r"w=[\d.]+u l=0.55u", f"w={p['xrp_w']}u l=0.55u")
    sub("XLP MIRROR", r"w=[\d.]+u l=0.55u", f"w={p['xlp_w']}u l=0.55u")
    sub("XLR SENSE", r"w=[\d.]+u l=0.55u", f"w={p['xlp_w']}u l=0.55u")
    sub("XRBIAS VDDIO", r"l=[\d.]+u", f"l={p['xrbias_l']}u")
    sub("XRDOWN VDD", r"l=[\d.]+u", f"l={p['xrdown_l']}u")
    sub("XDOWN RX_LEVEL", r"w=[\d.]+u l=0.45u", f"w={p['xdown_w']}u l=0.45u")
    sub("XRXB0 RX_LEVEL", r"wn=[\d.]+u wp=[\d.]+u", f"wn={p['xrxb_wn']}u wp={p['xrxb_wp']}u")
    sub("XBIAS BIAS", r"w=[\d.]+u l=0.65u", f"w={p['xbias_w']}u l=0.65u")
    sub("XTAIL TAIL", r"w=[\d.]+u l=0.65u", f"w={p['xbias_w']}u l=0.65u")
    open(out, 'w').write(golden)

DEFAULTS = dict(
    drvh_w=400, drvh_ng=80, drvl_w=144, drvl_ng=36, rppd_w=16, rppd_l=0.3,
    xppre_wn=11, xppre_wp=25, xppre_f=4, xpg_wn=44, xpg_wp=40, xpg_f=8,
    xng_wn=24, xng_wp=58, xng_f=6, xup_wn=10, xup_wp=8, xdn_wn=8, xdn_wp=9.6,
    ls_cinv_wn=5, ls_cinv_wp=15, ls_nmos_w=40, ls_nmos_ng=10, ls_pmos_w=5,
    xrdown_l=5, xdown_w=10, xrxb_wn=6, xrxb_wp=12, xbias_w=6, xrp_w=10, xlp_w=8, xrbias_l=8,
)

if __name__=='__main__':
    cfg=json.loads(sys.argv[2]) if len(sys.argv)>2 else {}
    p=dict(DEFAULTS); p.update(cfg)
    build(sys.argv[1], p)
    print('built', sys.argv[1])
