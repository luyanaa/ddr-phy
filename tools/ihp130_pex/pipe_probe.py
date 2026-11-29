#!/usr/bin/env python3
"""pipeit layout stages + tran-only probe characterization."""
import sys, json, time, subprocess, os, io, shutil
sys.path.insert(0, str(Path(__file__).parent))
import pipeit
from pathlib import Path

def run(name, spice_src, corner='ss_low'):
    t0=time.time()
    out=Path('/tmp/opencode/pipeit')/name
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    shutil.copy(spice_src, out/'cell.spice')
    logf=open(out/'pipe.log','w')
    env=dict(os.environ, IHP_PDK=pipeit.PDK, IHP_LAYOUT_OUT=str(out), IHP_DQ_SCHEMATIC=str(out/'cell.spice'))
    def sh(cmd, stdin_data=None):
        r=subprocess.run(cmd, input=stdin_data, stdout=logf, stderr=subprocess.STDOUT, env=env, cwd=out)
        return r.returncode
    res={'name':name}
    rc=sh([pipeit.KL,'-b','-r',str(Path(__file__).resolve().parents[2] / 'generator' / 'ihp130_dq_layout.py')])
    assert rc==0, 'gen failed'
    gds=out/'sstl2_dq.gds'
    sh([pipeit.KL,'-b','-r',f'{pipeit.TECH}/klayout/tech/drc/ihp-sg13g2.drc','-rd',f'input={gds}','-rd',f'report={out}/drc.lyrdb','-rd','topcell=ihp130_sstl2_dq','-rd','tables=main','-rd','run_mode=flat','-rd','threads=2'])
    import xml.etree.ElementTree as ET
    root=ET.parse(out/'drc.lyrdb').getroot()
    items=root.find('items')
    res['ndrc']=sum(int(i.findtext('multiplicity','1')) for i in items.findall('item')) if items is not None else -1
    sh([pipeit.KL,'-b','-r',f'{pipeit.TECH}/klayout/tech/lvs/sg13g2.lvs','-rd',f'input={gds}','-rd',f'schematic={out}/sstl2_dq_lvs.spice','-rd',f'target_netlist={out}/sstl2_dq_extracted.cir','-rd',f'report={out}/lvs.lvsdb','-rd','topcell=ihp130_sstl2_dq','-rd','run_mode=flat','-rd','disable_tap_extraction=true','-rd','combine_devices=true'])
    assert (out/'sstl2_dq_extracted.cir').exists(), 'lvs missing'
    tcl=pipeit.MAGIC_TPL.replace('%OUT%',str(out))
    rc=sh(['xvfb-run','-a','magic','-d','X11','-noconsole','-rcfile',f'{pipeit.TECH}/magic/ihp-sg13g2.magicrc'], stdin_data=tcl.encode())
    assert rc==0, 'magic failed'
    sh(['python3','/grid/ddr-phy/generator/pex_ihp130_dq.py',str(out)])
    assert (out/'sstl2_dq_pex.spice').exists(), 'pex asm failed'
    res['layout_elapsed']=round(time.time()-t0,1)
    logf.close()
    # probe run
    sys.path.insert(0, str(Path(__file__).parent))
    import probe_runner
    r=probe_runner.run(str(out/'sstl2_dq_pex.spice'), f'{name}_probe')
    res['probe']=r
    res['elapsed']=round(time.time()-t0,1)
    return res

if __name__=='__main__':
    r=run(sys.argv[1], sys.argv[2])
    keys=('rx_rise','rx_fall','tx_rise','tx_fall','oe_on_l','oe_on_h','oe_off_l','oe_off_h','tx_low','tx_high','tx_io_peak','pg_fall_r','ng_fall_r','pg_rise_f','ng_rise_f','drv_rise_r','drv_fall_f','p1_fall_r','nb_rise_f','rxlvl_fall_r','rxlvl_rise_f')
    p=r.pop('probe')
    print(json.dumps({**r, **{k:(round(v*1e9,3) if isinstance(v,(int,float)) and abs(v)<1e-6 else v) for k,v in p.items() if k in keys}}, indent=1))
