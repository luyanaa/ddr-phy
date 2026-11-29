#!/usr/bin/env python3
"""Full pipeline iterator: netlist params -> GDS -> DRC/LVS -> Magic RC -> PEX deck -> char ss_low."""
import json, os, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from mkvar import build, DEFAULTS

KL = '/nix/store/1whjbzm6gw6l4h0sjxdv92lyw7lq1ar8-klayout-0.30.12/bin/klayout'
PDK = os.path.expanduser('~/.ciel/ciel/ihp-sg13/versions/89d42ee6d2fd9b50b86a1aada6fee6673c3e6008/ihp-sg13g2')
TECH = f'{PDK}/libs.tech'

MAGIC_TPL = """gds read "%OUT%/sstl2_dq_rc.gds"
load ihp130_sstl2_dq
select top cell
extract style ngspice()
extresist threshold 0
extresist minresist 0
extresist mindelay 0
extresist simplify off
extract do resistance
extract all
ext2spice scale off
ext2spice cthresh 0
ext2spice rthresh 0
ext2spice extresist on
ext2spice subcircuit top on
ext2spice hierarchy on
ext2spice short resistor
ext2spice -o sstl2_dq_rc.spice
quit -noprompt
"""


def run(name, overrides, corner='ss_low', base='/tmp/opencode/pipeit'):
    t0 = time.time()
    out = Path(base) / name
    out.mkdir(parents=True, exist_ok=True)
    res = dict(name=name)
    logf = open(out / 'pipe.log', 'w')

    def sh(cmd, stdin_data=None, **kw):
        r = subprocess.run(cmd, input=stdin_data, stdout=logf, stderr=subprocess.STDOUT, **kw)
        return r.returncode

    try:
        p = dict(DEFAULTS)
        p.update(overrides)
        build(str(out / 'cell.spice'), p)
        env = dict(os.environ, IHP_PDK=PDK, IHP_LAYOUT_OUT=str(out), IHP_DQ_SCHEMATIC=str(out / 'cell.spice'))
        rc = sh([KL, '-b', '-r', '/grid/ddr-phy/generator/ihp130_dq_layout.py'], env=env, cwd=out)
        assert rc == 0 and (out / 'sstl2_dq.gds').exists(), 'generator failed rc=%s' % rc
        gds = out / 'sstl2_dq.gds'
        sh([KL, '-b', '-r', f'{TECH}/klayout/tech/drc/ihp-sg13g2.drc', '-rd', f'input={gds}', '-rd', f'report={out}/drc.lyrdb',
            '-rd', 'topcell=ihp130_sstl2_dq', '-rd', 'tables=main', '-rd', 'run_mode=flat', '-rd', 'threads=2'], env=env, cwd=out)
        import xml.etree.ElementTree as ET
        root = ET.parse(out / 'drc.lyrdb').getroot()
        items = root.find('items')
        res['ndrc'] = sum(int(i.findtext('multiplicity', '1')) for i in items.findall('item')) if items is not None else -1
        sh([KL, '-b', '-r', f'{TECH}/klayout/tech/lvs/sg13g2.lvs', '-rd', f'input={gds}', '-rd', f'schematic={out}/sstl2_dq_lvs.spice',
            '-rd', f'target_netlist={out}/sstl2_dq_extracted.cir', '-rd', f'report={out}/lvs.lvsdb',
            '-rd', 'topcell=ihp130_sstl2_dq', '-rd', 'run_mode=flat', '-rd', 'disable_tap_extraction=true', '-rd', 'combine_devices=true'], env=env, cwd=out)
        assert (out / 'sstl2_dq_extracted.cir').exists(), 'lvs extract missing'
        tcl = MAGIC_TPL.replace('%OUT%', str(out))
        rc = sh(['xvfb-run', '-a', 'magic', '-d', 'X11', '-noconsole', '-rcfile', f'{TECH}/magic/ihp-sg13g2.magicrc'],
                stdin_data=tcl.encode(), env=env, cwd=out)
        assert rc == 0, 'magic rc=%s' % rc
        sh(['python3', '/grid/ddr-phy/generator/pex_ihp130_dq.py', str(out)], env=env, cwd=out)
        assert (out / 'sstl2_dq_pex.spice').exists(), 'pex asm failed'
        res['layout_elapsed'] = round(time.time() - t0, 1)
        t1 = time.time()
        sh(['python3', '/grid/ddr-phy/generator/char_ihp130_sstl2.py', '--cell-netlist', str(out / 'sstl2_dq_pex.spice'),
            '--case', corner, '--output', str(out / 'pex_char.json')], env=env, cwd=out)
        res['char_elapsed'] = round(time.time() - t1, 1)
        d = json.load(open(out / 'pex_char.json'))
        c = d['cases'][corner]
        m = c['measurements_si']

        def g(k):
            v = m.get(k)
            return round(v * 1e9, 3) if isinstance(v, (int, float)) else None

        res.update(rx_rise=g('rx_rise'), rx_fall=g('rx_fall'), tx_rise=g('tx_rise'), tx_fall=g('tx_fall'),
                   oe_on_l=g('oe_on_l'), oe_on_h=g('oe_on_h'),
                   tx_low=round(m.get('tx_low', -9), 3), tx_high=round(m.get('tx_high', -9), 3),
                   fails=len(c.get('failures') or {}),
                   failkeys=','.join(sorted((c.get('failures') or {}).keys())[:5]))
    except Exception as e:
        res['error'] = str(e)[:200]
    res['elapsed'] = round(time.time() - t0, 1)
    logf.close()
    return res


if __name__ == '__main__':
    overrides = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    r = run(sys.argv[1], overrides)
    print(json.dumps(r))
