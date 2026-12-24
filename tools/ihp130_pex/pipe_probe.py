#!/usr/bin/env python3
"""pipeit layout stages + tran-only probe characterization."""
import sys, json, time, subprocess, os, io, shutil
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import pipeit

def run(name, spice_src, corner='ss_low'):
    ROOT = pipeit.ROOT
    t0=time.time()
    out=Path('/tmp/opencode/pipeit')/name
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    shutil.copy(spice_src, out/'cell.spice')
    top, basename = pipeit.detect_variant(out/'cell.spice')
    logf=open(out/'pipe.log','w')
    env=dict(os.environ, IHP_PDK=pipeit.PDK, IHP_LAYOUT_OUT=str(out), IHP_DQ_SCHEMATIC=str(out/'cell.spice'),
             IHP_TOP=top, IHP_BASENAME=basename)
    def sh(cmd, stdin_data=None):
        r=subprocess.run(cmd, input=stdin_data, stdout=logf, stderr=subprocess.STDOUT, env=env, cwd=out)
        return r.returncode
    res={'name':name,'top':top,'basename':basename}
    rc=sh([pipeit.KL,'-b','-r',str(ROOT / 'generator' / 'ihp130_dq_layout.py')])
    assert rc==0, 'gen failed'
    gds=out/f'{basename}.gds'
    sh([pipeit.KL,'-b','-r',f'{pipeit.TECH}/klayout/tech/drc/ihp-sg13g2.drc','-rd',f'input={gds}','-rd',f'report={out}/drc.lyrdb','-rd',f'topcell={top}','-rd','tables=main','-rd','run_mode=flat','-rd','threads=2'])
    import xml.etree.ElementTree as ET
    root=ET.parse(out/'drc.lyrdb').getroot()
    items=root.find('items')
    res['ndrc']=sum(int(i.findtext('multiplicity','1')) for i in items.findall('item')) if items is not None else -1
    sh([pipeit.KL,'-b','-r',f'{pipeit.TECH}/klayout/tech/lvs/sg13g2.lvs','-rd',f'input={gds}','-rd',f'schematic={out}/{basename}_lvs.spice','-rd',f'target_netlist={out}/{basename}_extracted.cir','-rd',f'report={out}/lvs.lvsdb','-rd',f'topcell={top}','-rd','run_mode=flat','-rd','disable_tap_extraction=true','-rd','combine_devices=true'])
    assert (out/f'{basename}_extracted.cir').exists(), 'lvs missing'
    tcl=pipeit.MAGIC_TPL.replace('%OUT%',str(out)).replace('%BASENAME%',basename).replace('%TOP%',top)
    rc=sh(['xvfb-run','-a','magic','-d','X11','-noconsole','-rcfile',f'{pipeit.TECH}/magic/ihp-sg13g2.magicrc'], stdin_data=tcl.encode())
    assert rc==0, 'magic failed'
    sh(['python3',str(ROOT / 'generator' / 'pex_ihp130_dq.py'),str(out)])
    assert (out/f'{basename}_pex.spice').exists(), 'pex asm failed'
    res['layout_elapsed']=round(time.time()-t0,1)
    logf.close()
    logf=open(out/'pipe.log','a')
    # characterization: TX variant runs PEX char on the three requested corners
    if basename.endswith('_tx'):
        cases={}
        for c in ('ss_low','tt','ff_high'):
            sh(['python3',str(ROOT / 'generator' / 'char_ihp130_tx.py'),'--cell-netlist',str(out/f'{basename}_pex.spice'),
                '--case',c,'--output',str(out/f'pex_char_{c}.json')])
            cases[c]=json.loads((out/f'pex_char_{c}.json').read_text())
        res['char_cases']=cases
        return res
    # probe run
    sys.path.insert(0, str(Path(__file__).parent))
    import probe_runner
    r=probe_runner.run(str(out/f'{basename}_pex.spice'), f'{name}_probe')
    res['probe']=r
    res['elapsed']=round(time.time()-t0,1)
    return res

if __name__=='__main__':
    r=run(sys.argv[1], sys.argv[2])
    if 'probe' not in r:
        print(json.dumps(r, indent=1))
        raise SystemExit(0)
    keys=('rx_rise','rx_fall','tx_rise','tx_fall','oe_on_l','oe_on_h','oe_off_l','oe_off_h','tx_low','tx_high','tx_io_peak','pg_fall_r','ng_fall_r','pg_rise_f','ng_rise_f','drv_rise_r','drv_fall_f','p1_fall_r','nb_rise_f','rxlvl_fall_r','rxlvl_rise_f')
    p=r.pop('probe')
    print(json.dumps({**r, **{k:(round(v*1e9,3) if isinstance(v,(int,float)) and abs(v)<1e-6 else v) for k,v in p.items() if k in keys}}, indent=1))
