#!/usr/bin/env python3
"""Tran-only probe/ablation runner for PEX decks.

Builds the ss_low transient bench from char_ihp130_sstl2.transient_deck, adds
internal-node crossing measurements inside instance xtx/xrx, runs ngspice
directly (no dc/power benches), parses measures.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'generator'))
import yaml
from char_ihp130_sstl2 import transient_deck, model_lines, pdk_root, CASES
from emit_char_pad import SPECS

NODES = {
    'PG': 'a_n5708_23646.t76',
    'NG': 'a_20886_23576.t37',
    'DRIVER': 'a_n5776_23682.t77',
    'P1': 'a_156_18652.t6',
    'N_B': 'a_5132_13666.t12',
}


def derive_nodes(netlist):
    """Map flattened PEX nets by connectivity: rppd input = DRIVER, driver
    device gates = PG/NG, predriver gates = P1/N_B. Layout-independent."""
    import collections
    txt = open(netlist).read()
    lines = []
    for line in txt.splitlines():
        if line.startswith('+') and lines:
            lines[-1] += ' ' + line[1:]
        else:
            lines.append(line)
    devs = []
    rppd = None
    for line in lines:
        m = re.match(r'^(X\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(sg13_hv_[np]mos)\s+.*?w=([\d.]+)u\s+l=([\d.]+)u', line)
        if m:
            devs.append(dict(d=m.group(2), g=m.group(3), s=m.group(4),
                             model=m.group(6), w=float(m.group(7)), l=float(m.group(8))))
        m = re.match(r'^X\d+\s+(\S+)\s+(\S+)\s+(\S+)\s+rppd\s', line)
        if m and rppd is None:
            rppd = (m.group(1), m.group(2))
    if rppd is None:
        return dict(NODES)
    def base(n):
        return n.split('.')[0]
    driver_net = base(rppd[0])
    dn = [d for d in devs if base(d['d']) == driver_net and d['model'] == 'sg13_hv_nmos']
    dp = [d for d in devs if base(d['d']) == driver_net and d['model'] == 'sg13_hv_pmos']
    def rep(netbase, devlist, term):
        c = collections.Counter(d[term] for d in devlist if base(d[term]) == netbase)
        return c.most_common(1)[0][0] if c else netbase
    if not dn or not dp:
        return dict(NODES)
    ng = collections.Counter(base(d['g']) for d in dn).most_common(1)[0][0]
    pg = collections.Counter(base(d['g']) for d in dp).most_common(1)[0][0]
    out = {
        'DRIVER': rep(driver_net, dn + dp, 'd'),
        'NG': rep(ng, dn, 'g'),
        'PG': rep(pg, dp, 'g'),
    }
    pre_n = [d for d in devs if base(d['d']) == ng]
    pre_p = [d for d in devs if base(d['d']) == pg]
    if pre_n:
        nb = collections.Counter(base(d['g']) for d in pre_n).most_common(1)[0][0]
        out['N_B'] = rep(nb, pre_n, 'g')
    if pre_p:
        pb = collections.Counter(base(d['g']) for d in pre_p).most_common(1)[0][0]
        out['P1'] = rep(pb, pre_p, 'g')
    for k in ('P1', 'N_B'):
        out.setdefault(k, NODES[k])
    return out


def probe_measures(vdd, vddio, nodes=None):
    nodes = nodes or NODES
    ref = vddio / 2
    halfio = vddio / 2
    halfc = vdd / 2
    m = []
    # TX rising-data edge (data rises 14.0-14.3n; trig window td=13n)
    m.append(("pg_fall_r",   f"TRIG v(data) VAL={halfc} TD=13n RISE=1 TARG v(xtx.{nodes['PG']}) VAL={halfio} FALL=1"))
    m.append(("ng_fall_r",   f"TRIG v(data) VAL={halfc} TD=13n RISE=1 TARG v(xtx.{nodes['NG']}) VAL={halfio} FALL=1"))
    m.append(("p1_fall_r",   f"TRIG v(data) VAL={halfc} TD=13n RISE=1 TARG v(xtx.{nodes['P1']}) VAL={halfio} FALL=1"))
    m.append(("drv_rise_r",  f"TRIG v(data) VAL={halfc} TD=13n RISE=1 TARG v(xtx.{nodes['DRIVER']}) VAL={halfio} RISE=1"))
    m.append(("tx_rise_chk", f"TRIG v(data) VAL={halfc} TD=13n RISE=1 TARG v(pad_tx) VAL={ref+.31} RISE=1"))
    # TX falling-data edge (data falls 19.0-19.3n)
    m.append(("pg_rise_f",   f"TRIG v(data) VAL={halfc} TD=18n FALL=1 TARG v(xtx.{nodes['PG']}) VAL={halfio} RISE=1"))
    m.append(("ng_rise_f",   f"TRIG v(data) VAL={halfc} TD=18n FALL=1 TARG v(xtx.{nodes['NG']}) VAL={halfio} RISE=1"))
    m.append(("nb_rise_f",   f"TRIG v(data) VAL={halfc} TD=18n FALL=1 TARG v(xtx.{nodes['N_B']}) VAL={halfio} RISE=1"))
    m.append(("drv_fall_f",  f"TRIG v(data) VAL={halfc} TD=18n FALL=1 TARG v(xtx.{nodes['DRIVER']}) VAL={halfio} FALL=1"))
    m.append(("tx_fall_chk", f"TRIG v(data) VAL={halfc} TD=18n FALL=1 TARG v(pad_tx) VAL={ref-.31} FALL=1"))
    # RX rising pad edge
    m.append(("rxlvl_fall_r", f"TRIG v(pad_rx) VAL={ref} TD=3n RISE=1 TARG v(xrx.rx_level) VAL={halfc} FALL=1"))
    m.append(("rx_rise_chk",  f"TRIG v(pad_rx) VAL={ref} TD=3n RISE=1 TARG v(rx) VAL={.8*vdd} RISE=1"))
    # RX falling pad edge
    m.append(("rxlvl_rise_f", f"TRIG v(pad_rx) VAL={ref} TD=13n FALL=1 TARG v(xrx.rx_level) VAL={halfc} RISE=1"))
    m.append(("rx_fall_chk",  f"TRIG v(pad_rx) VAL={ref} TD=13n FALL=1 TARG v(rx) VAL={.2*vdd} FALL=1"))
    return [f".meas tran {n} {body}" for n, body in m], [n for n, _ in m]


def build_deck(netlist, work, pdk, dev):
    mos, res, temp, vdd, vddio = CASES['ss_low']
    header = f'''* probe ss_low
{model_lines(dev, pdk, f"mos_{mos}")}
.lib "{pdk / 'libs.tech/ngspice/models/cornerRES.lib'}" res_{res}
.include "{netlist}"
.temp {temp}
'''
    body, expected = transient_deck(vdd, vddio, 0.0)
    probes, probe_names = probe_measures(vdd, vddio, derive_nodes(netlist))
    text = header + ".options klu method=gear maxord=2\n" + body + "\n" + "\n".join(probes) + "\n.end\n"
    deck = work / 'probe.spice'
    deck.write_text(text)
    return deck, expected + probe_names


def run(netlist, tag, base='/tmp/opencode/probe'):
    dev = yaml.safe_load((SPECS / 'devices/ihp130.yaml').read_text())
    pdk = pdk_root(dev, None)
    work = Path(base) / tag
    work.mkdir(parents=True, exist_ok=True)
    setup = dev['char']['spiceinit'].replace('@root@', str(pdk))
    (work / '.spiceinit').write_text("set num_threads=1\n" + setup)
    deck, expected = build_deck(netlist, work, pdk, dev)
    r = subprocess.run(['ngspice', '-b', str(deck)], cwd=work,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=1200)
    text = r.stdout.decode(errors='replace')
    (work / 'ngspice.out').write_text(text)
    vals = {}
    for line in text.splitlines():
        m = re.match(r'^(\w+)\s+=\s+([-\d.eE+]+)', line)
        if m:
            vals[m.group(1)] = float(m.group(2))
    out = {k: vals.get(k) for k in expected}
    json.dump(out, open(work / 'probe_result.json', 'w'), indent=1)
    return out


if __name__ == '__main__':
    netlist, tag = sys.argv[1], sys.argv[2]
    res = run(netlist, tag)
    print(json.dumps(res, indent=1))
