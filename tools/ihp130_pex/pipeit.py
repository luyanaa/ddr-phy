#!/usr/bin/env python3
"""Full pipeline iterator: netlist params -> GDS -> DRC/LVS -> Magic RC -> PEX deck -> char ss_low."""
import json, os, re, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
from mkvar import build, DEFAULTS

KL = '/nix/store/1whjbzm6gw6l4h0sjxdv92lyw7lq1ar8-klayout-0.30.12/bin/klayout'
PDK = os.path.expanduser('~/.ciel/ciel/ihp-sg13/versions/89d42ee6d2fd9b50b86a1aada6fee6673c3e6008/ihp-sg13g2')
TECH = f'{PDK}/libs.tech'

MAGIC_TPL = """gds read "%OUT%/%BASENAME%_rc.gds"
load %TOP%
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
ext2spice -o %BASENAME%_rc.spice
quit -noprompt
"""


def detect_variant(spice_path):
    """Derive the pad top subckt and file basename from a pad schematic."""
    subs = []
    for line in Path(spice_path).read_text().splitlines():
        words = line.split()
        if len(words) >= 2 and words[0].lower() == ".subckt":
            subs.append((words[1], set(words[2:])))
    for top, pins in reversed(subs):
        if top.startswith("ihp130_sstl2_") and {"PAD", "PU_OK"} <= pins:
            basename = top[len("ihp130_"):]
            return top, basename
    raise ValueError(f"no ihp130_sstl2_* pad top in {spice_path}: {[s[0] for s in subs]}")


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
        top, basename = detect_variant(out / 'cell.spice')
        env = dict(os.environ, IHP_PDK=PDK, IHP_LAYOUT_OUT=str(out), IHP_DQ_SCHEMATIC=str(out / 'cell.spice'),
                   IHP_TOP=top, IHP_BASENAME=basename)
        rc = sh([KL, '-b', '-r', str(ROOT / 'generator' / 'ihp130_dq_layout.py')], env=env, cwd=out)
        assert rc == 0 and (out / f'{basename}.gds').exists(), 'generator failed rc=%s' % rc
        gds = out / f'{basename}.gds'
        sh([KL, '-b', '-r', f'{TECH}/klayout/tech/drc/ihp-sg13g2.drc', '-rd', f'input={gds}', '-rd', f'report={out}/drc.lyrdb',
            '-rd', f'topcell={top}', '-rd', 'tables=main', '-rd', 'run_mode=flat', '-rd', 'threads=2'], env=env, cwd=out)
        import xml.etree.ElementTree as ET
        root = ET.parse(out / 'drc.lyrdb').getroot()
        items = root.find('items')
        res['ndrc'] = sum(int(i.findtext('multiplicity', '1')) for i in items.findall('item')) if items is not None else -1
        sh([KL, '-b', '-r', f'{TECH}/klayout/tech/lvs/sg13g2.lvs', '-rd', f'input={gds}',
            '-rd', f'schematic={out}/{basename}_lvs.spice',
            '-rd', f'target_netlist={out}/{basename}_extracted.cir', '-rd', f'report={out}/lvs.lvsdb',
            '-rd', f'topcell={top}', '-rd', 'run_mode=flat', '-rd', 'disable_tap_extraction=true', '-rd', 'combine_devices=true'], env=env, cwd=out)
        assert (out / f'{basename}_extracted.cir').exists(), 'lvs extract missing'
        tcl = MAGIC_TPL.replace('%OUT%', str(out)).replace('%BASENAME%', basename).replace('%TOP%', top)
        rc = sh(['xvfb-run', '-a', 'magic', '-d', 'X11', '-noconsole', '-rcfile', f'{TECH}/magic/ihp-sg13g2.magicrc'],
                stdin_data=tcl.encode(), env=env, cwd=out)
        assert rc == 0, 'magic rc=%s' % rc
        sh(['python3', str(ROOT / 'generator' / 'pex_ihp130_dq.py'), str(out)], env=env, cwd=out)
        assert (out / f'{basename}_pex.spice').exists(), 'pex asm failed'
        res['top'] = top
        res['basename'] = basename
        res['layout_elapsed'] = round(time.time() - t0, 1)
        t1 = time.time()
        char_script = 'char_ihp130_tx.py' if basename.endswith('_tx') else 'char_ihp130_sstl2.py'
        sh(['python3', str(ROOT / 'generator' / char_script), '--cell-netlist', str(out / f'{basename}_pex.spice'),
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
