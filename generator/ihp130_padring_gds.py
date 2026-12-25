#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Assemble the IHP130 DDR1 pad-ring GDS (measured cells, 1.68 mm die).

The ring uses the rebalanced QFN48 pinout (8 signal + 4 power per side),
the measured DQ/TX/aux/corner cell GDS under results/ihp130/, continuous
10 um TM2 power/ground frames with stacked TV2/TM1/TV1 corner transitions,
a continuous top-level guard ring, and top-level TM2 pin labels.

Die is 1680 x 1680 um with a symmetric 142.28 um gap between each corner
cell and both adjacent pad runs; this is required so all pad-to-rail
branches land on the real TM2 frames without branch/branch crossings
(1.4 mm packing ignored the cell-depth / branch-reach conflicts).

Default output is results/ihp130/padring-gds-20261225/rebuild; pass an
output directory as argv[1].  Leaf-cell pin/text shapes are stripped by
default for clean flat LVS top ports (KEEP_LEAF_PINS=1 keeps them for
hierarchical extraction).
"""
import os
import sys
import json
import csv
from pathlib import Path
import pya

ROOT = Path(__file__).resolve().parent.parent
CELLS={
 'dq': ROOT/'results/ihp130/padring-restructure-20261224/dq/pipe/sstl2_dq.gds',
 'tx': ROOT/'results/ihp130/padring-restructure-20261224/tx/pipe/sstl2_tx.gds',
 'vddio': ROOT/'results/ihp130/padring-assembly-20261224/cells/ihp130_pad_vddio.gds',
 'vssio': ROOT/'results/ihp130/padring-assembly-20261224/cells/ihp130_pad_vssio.gds',
 'vdd': ROOT/'results/ihp130/padring-assembly-20261224/cells/ihp130_pad_vdd.gds',
 'vss': ROOT/'results/ihp130/padring-assembly-20261224/cells/ihp130_pad_vss.gds',
 'vref': ROOT/'results/ihp130/padring-assembly-20261224/cells/ihp130_pad_vref.gds',
 'corner': ROOT/'results/ihp130/padring-assembly-20261224/cells/ihp130_pad_corner.gds',
}
NAME={'dq':'ihp130_sstl2_dq','tx':'ihp130_sstl2_tx','vddio':'ihp130_pad_vddio','vssio':'ihp130_pad_vssio','vdd':'ihp130_pad_vdd','vss':'ihp130_pad_vss','vref':'ihp130_pad_vref','corner':'ihp130_pad_corner'}
DIE=1680000
HALF=840000
CORNER=95200
GAP=2000
# layer numbers from generator/ihp130_dq_layout.py
M1=8; M5=67; TM1=126; TM2=134; TV1=125; TV2=133; BND=189
# rail bands radial from die edge, nm
BANDS={'VDDIO':(218000,228000),'VSSIO':(234000,244000),'VDD':(250000,260000),'VSS':(266000,276000)}
ORDER=['VDDIO','VSSIO','VDD','VSS']

def read_pinout():
    import csv
    rows=[]
    with open(ROOT/'reports/ddr1/qfn48_pinout_rebalanced.csv') as f:
        for r in csv.DictReader(f):
            rows.append(r)
    sides={'W':[],'S':[],'E':[],'N':[]}
    for r in rows:
        sides[r['side']].append(r)
    for s in sides: sides[s].sort(key=lambda r:int(r['pin']))
    return sides

def cell_of(net):
    if net in ('DQ0','DQ1','DQ2','DQ3','DQ4','DQ5','DQ6','DQ7','DQS'): return 'dq'
    if net in ('VDDIO','VSSIO','VDD','VSS','VREF'): return net.lower()
    return 'tx'

def rot_of_side(side):
    return {'W':pya.Trans.R90,'S':pya.Trans.R180,'E':pya.Trans.R270,'N':pya.Trans.R0}[side]

def transform_point(rot, tx, ty, u, v):
    if rot==pya.Trans.R0: return (u+tx, v+ty)
    if rot==pya.Trans.R90: return (-v+tx, u+ty)
    if rot==pya.Trans.R180: return (-u+tx, -v+ty)
    if rot==pya.Trans.R270: return (v+tx, -u+ty)
    raise ValueError(rot)

def transformed_box(rot,tx,ty,x0,y0,x1,y1):
    pts=[transform_point(rot,tx,ty,x,y) for x in (x0,x1) for y in (y0,y1)]
    xs=[p[0] for p in pts]; ys=[p[1] for p in pts]
    return (min(xs),min(ys),max(xs),max(ys))

def add_box(top, layout, layer, box):
    x0,y0,x1,y1=[int(round(v)) for v in box]
    if x1<x0: x0,x1=x1,x0
    if y1<y0: y0,y1=y1,y0
    top.shapes(layout.layer(layer,0)).insert(pya.Box(x0,y0,x1,y1))

def add_box_dt(top, layout, layer, dt, box):
    x0,y0,x1,y1=[int(round(v)) for v in box]
    if x1<x0: x0,x1=x1,x0
    if y1<y0: y0,y1=y1,y0
    top.shapes(layout.layer(layer,dt)).insert(pya.Box(x0,y0,x1,y1))

def via_square(top,layout,layer,cx,cy,size):
    r=size//2
    add_box(top,layout,layer,(cx-r,cy-r,cx+r,cy+r))

def via_array(top,layout,layer,cx,cy,cols,rows,pitch,size):
    for c in range(cols):
        for r in range(rows):
            vx=cx + (2*c-cols+1)*pitch//2
            vy=cy + (2*r-rows+1)*pitch//2
            via_square(top,layout,layer,vx,vy,size)

def cell_pin_texts(cell, layout):
    texts=[]
    idx=layout.find_layer(M5,25)
    if idx is None: return texts
    for s in cell.shapes(idx).each():
        if s.is_text():
            texts.append((s.text_string, int(round(s.text_pos.x)), int(round(s.text_pos.y))))
    return texts

def text_for(cell, layout, net):
    for t in cell_pin_texts(cell,layout):
        if t[0]==net: return t
    return None

def boxes_on(layer_idx, cell):
    out=[]
    for s in cell.shapes(layer_idx).each():
        if s.is_box():
            b=s.box; out.append((b.left,b.bottom,b.right,b.top))
    return out

def main():
    out=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'results/ihp130/padring-gds-20261225/rebuild'
    out.mkdir(parents=True,exist_ok=True)
    layout=pya.Layout(); layout.dbu=0.001
    for key,path in CELLS.items():
        layout.read(str(path))
    top=layout.create_cell('ihp130_padring')
    sides=read_pinout()
    # cell bboxes (nm)
    bboxes={}
    for key,name in NAME.items():
        c=layout.cell(name); b=c.bbox(); bboxes[key]=(b.left,b.bottom,b.right,b.top)
    # side end gaps: 20 um at pin-order start, remainder at end (fixes corner depth overlap)
    widths={s:sum(bboxes[cell_of(r['net'])][2]-bboxes[cell_of(r['net'])][0] for r in sides[s]) for s in sides}
    run=max(widths.values())+GAP*11
    between=DIE-2*CORNER
    slack=between-run
    assert slack>=0, (between,run)
    GAP_START=142280
    h=HALF-CORNER-GAP_START
    gap_end=between-run-GAP_START
    insts=[]
    # corners
    corner_rots=[('NW',pya.Trans.R0),('SW',pya.Trans.R90),('SE',pya.Trans.R180),('NE',pya.Trans.R270)]
    cc=layout.cell(NAME['corner']); cb=cc.bbox(); bl,bb,br,bt=cb.left,cb.bottom,cb.right,cb.top
    for name,rot in corner_rots:
        if rot==pya.Trans.R0:
            tx,ty=-HALF-bl, HALF-bt
        elif rot==pya.Trans.R90:
            tx,ty=-HALF+bt, -HALF-bl
        elif rot==pya.Trans.R180:
            tx,ty=HALF+bl, -HALF+bt
        else: # R270
            tx,ty=HALF-bt, HALF+bl
        top.insert(pya.CellInstArray(cc.cell_index(), pya.Trans(rot, tx, ty)))
        insts.append(dict(kind='corner',side=name,cell='corner',net='',rot=rot,tx=tx,ty=ty))

    # pads
    for side in ['W','S','E','N']:
        cursor=0
        rot=rot_of_side(side)
        for r in sides[side]:
            net=r['net']; key=cell_of(net); cell=layout.cell(NAME[key])
            bl,bb,br,bt=bboxes[key]
            width=br-bl
            if side=='W':
                tx=-HALF+bt; ty=(h-cursor)-br
            elif side=='S':
                ty=-HALF+bt; tx=(-h+cursor)+br
            elif side=='E':
                tx=HALF-bt; ty=(-h+cursor)+br
            else: # N
                ty=HALF-bt; tx=(h-cursor)-br
            top.insert(pya.CellInstArray(cell.cell_index(), pya.Trans(rot,tx,ty)))
            insts.append(dict(kind='pad',side=side,pin=int(r['pin']),bondplan_pad=r['bondplan_pad'],net=net,
                              cell=key,rot=rot,tx=tx,ty=ty,width=width,cursor=cursor))
            cursor += width+GAP

    # TM2 ring buses: four nested full rectangular frames + corner via transition stacks
    ov=6000
    for net in ORDER:
        r0,r1=BANDS[net]
        Xo=HALF-r0; Xi=HALF-r1
        # continuous rectangular annulus (10 um wide) on TM2
        add_box(top,layout,TM2,(-Xo, Xi, Xo, Xo))      # north
        add_box(top,layout,TM2,(-Xo, -Xo, Xo, -Xi))    # south
        add_box(top,layout,TM2,(-Xo, -Xo, -Xi, Xo))    # west
        add_box(top,layout,TM2,(Xi, -Xo, Xo, Xo))      # east
        # corner stacked transition pads: TM2 corner <-> TV2 <-> TM1 <-> TV1 <-> M5
        cxmid=(Xi+Xo)//2
        for sx in (-1,1):
            for sy in (-1,1):
                cx=sx*cxmid; cy=sy*cxmid
                add_box(top,layout,M5,(cx-1200,cy-1200,cx+1200,cy+1200))
                add_box(top,layout,TM1,(cx-1200,cy-1200,cx+1200,cy+1200))
                via_square(top,layout,TV1,cx,cy,420)
                via_square(top,layout,TV2,cx,cy,900)

    # helper funcs
    def trans_point(rot,tx,ty,u,v):
        return transform_point(rot,tx,ty,u,v)
    def add_local_box(layer,inst,x0,y0,x1,y1):
        bx=transformed_box(inst['rot'],inst['tx'],inst['ty'],x0,y0,x1,y1)
        add_box(top,layout,layer,bx)
    def inward_vec(side):
        return {'W':(1,0),'E':(-1,0),'N':(0,-1),'S':(0,1)}[side]
    def target_point(side, P, net):
        r0,r1=BANDS[net]; center=(r0+r1)//2
        if side=='W': return (-HALF+center, P[1])
        if side=='E': return (HALF-center, P[1])
        if side=='N': return (P[0], HALF-center)
        if side=='S': return (P[0], -HALF+center)
    def add_branch_tm1(side,P,Q,width,start_margin,end_margin):
        iw=inward_vec(side)
        if iw[0]!=0:
            xs=sorted((P[0]+iw[0]*(-start_margin), Q[0]+iw[0]*end_margin))
            add_box(top,layout,TM1,(xs[0],P[1]-width//2,xs[1],P[1]+width//2))
        else:
            ys=sorted((P[1]+iw[1]*(-start_margin), Q[1]+iw[1]*end_margin))
            add_box(top,layout,TM1,(P[0]-width//2,ys[0],P[0]+width//2,ys[1]))
    def add_branch_m5(side,P,Q,width,start_margin,end_margin):
        iw=inward_vec(side)
        if iw[0]!=0:
            xs=sorted((P[0]+iw[0]*(-start_margin), Q[0]+iw[0]*end_margin))
            add_box(top,layout,M5,(xs[0],P[1]-width//2,xs[1],P[1]+width//2))
        else:
            ys=sorted((P[1]+iw[1]*(-start_margin), Q[1]+iw[1]*end_margin))
            add_box(top,layout,M5,(P[0]-width//2,ys[0],P[0]+width//2,ys[1]))
    # shape finders
    def texts(cell):
        return cell_pin_texts(cell,layout)
    def find_box_containing(cell, layer_idx, tx,ty, tallest=True):
        cand=[]
        for (x0,y0,x1,y1) in boxes_on(layer_idx,cell):
            if x0<=tx<=x1 and y0<=ty<=y1:
                cand.append((x0,y0,x1,y1))
        if not cand:
            # tolerate text slightly outside box (within 100nm)
            for (x0,y0,x1,y1) in boxes_on(layer_idx,cell):
                if x0-100<=tx<=x1+100 and y0-100<=ty<=y1+100:
                    cand.append((x0,y0,x1,y1))
        if not cand: return None
        return max(cand,key=lambda b:(b[3]-b[1], b[2]-b[0]))

    def connect_pad(inst):
        key=inst['cell']; cell=layout.cell(NAME[key]); bl,bb,br,bt=bboxes[key]
        side=inst['side']; net=inst['net']; rot=inst['rot']; tx=inst['tx']; ty=inst['ty']
        def tp(u,v): return trans_point(rot,tx,ty,u,v)
        if key in ('dq','tx'):
            # connect VDDIO/VSSIO via TM2 straps, VDD via M5
            for railnet in ('VDDIO','VSSIO'):
                t=text_for(cell,layout,railnet)
                if t is None: continue
                _,txt_x,txt_y=t
                shape=find_box_containing(cell,layout.find_layer(TM2,0),txt_x,txt_y)
                assert shape is not None,(key,railnet,t)
                x0,y0,x1,y1=shape
                xc=(x0+x1)//2
                vloc=bb-3000
                add_local_box(TM2,inst,x0,vloc-1200,x1,y1 if y1>y0 else y0+1) # extend upward to shape top? y1 top
                # Actually use bottom+1000 overlap, not to top to limit; but full same net okay? use bottom+1000
                # We already drew to y1; safe same net
                P=tp(xc,vloc); Q=target_point(side,P,railnet)
                via_square(top,layout,TV2,P[0],P[1],900)
                add_branch_tm1(side,P,Q,2400,1200,1200)
                via_square(top,layout,TV2,Q[0],Q[1],900)
            # VDD
            t=text_for(cell,layout,'VDD'); assert t,(key,'VDD')
            _,txt_x,txt_y=t
            shape=find_box_containing(cell,layout.find_layer(M5,0),txt_x,txt_y)
            assert shape is not None,(key,'VDD')
            x0,y0,x1,y1=shape; xc=(x0+x1)//2; vloc=bb-3000
            add_local_box(M5,inst,x0,vloc-1000,x1,y0+1000)
            P=tp(xc,vloc); Q=target_point(side,P,'VDD')
            via_square(top,layout,TV1,P[0],P[1],420)
            add_branch_tm1(side,P,Q,2400,1200,1200)
            via_square(top,layout,TV2,Q[0],Q[1],900)
        elif key=='vref':
            for railnet in ('VDDIO','VSSIO'):
                t=text_for(cell,layout,railnet); assert t,(key,railnet)
                _,txt_x,txt_y=t
                shape=find_box_containing(cell,layout.find_layer(M5,0),txt_x,txt_y)
                assert shape is not None,(key,railnet,t)
                x0,y0,x1,y1=shape; xc=(x0+x1)//2; w=x1-x0; vloc=bb-3000
                add_local_box(M5,inst,x0,vloc-1000,x1,y0+1000)
                P=tp(xc,vloc); Q=target_point(side,P,railnet)
                add_branch_m5(side,P,Q,w,1200,1200)
                via_square(top,layout,TV1,Q[0],Q[1],420)
                add_box(top,layout,TM1,(Q[0]-1200,Q[1]-1200,Q[0]+1200,Q[1]+1200))
                via_square(top,layout,TV2,Q[0],Q[1],900)
        else:
            # aux power pad: connect all its port nets except VREF on vref handled above
            ports={'vddio':('VDDIO','VSSIO'),'vssio':('VDDIO','VSSIO'),'vdd':('VDD','VSS'),'vss':('VDD','VSS')}[key]
            for railnet in ports:
                t=text_for(cell,layout,railnet); assert t,(key,railnet)
                _,txt_x,txt_y=t
                shape=find_box_containing(cell,layout.find_layer(M5,0),txt_x,txt_y)
                assert shape is not None,(key,railnet,t)
                x0,y0,x1,y1=shape; xc=(x0+x1)//2; vloc=bb-4000
                add_local_box(M5,inst,x0,vloc-1500,x1,y0+1000)
                P=tp(xc,vloc); Q=target_point(side,P,railnet)
                via_array(top,layout,TV1,P[0],P[1],2,2,840,420)
                add_branch_tm1(side,P,Q,8000,2200,2200)
                via_array(top,layout,TV2,Q[0],Q[1],2,2,1960,900)

    for inst in insts:
        if inst['kind']=='pad':
            connect_pad(inst)

    # continuous guard ring on inner side
    guard_line=540000
    gy=guard_line
    # call Drawing.guard-like geometry directly
    for layer,width in ((1,800),(14,1400),(M1,960)):
        r=width//2
        for (x0,y0,x1,y1) in [(-guard_line-r,-guard_line-r,guard_line+r,-guard_line+r),
                              (-guard_line-r,guard_line-r,guard_line+r,guard_line+r),
                              (-guard_line-r,-guard_line-r,-guard_line+r,guard_line+r),
                              (guard_line-r,-guard_line-r,guard_line+r,guard_line+r)]:
            add_box(top,layout,layer,(x0,y0,x1,y1))
    for x in range(-guard_line+500,guard_line-499,500):
        for y in (-guard_line,guard_line):
            add_box(top,layout,6,(x-80,y-80,x+80,y+80))
    for y in range(-guard_line+500,guard_line-499,500):
        for x in (-guard_line,guard_line):
            add_box(top,layout,6,(x-80,y-80,x+80,y+80))
    # tie guard ring to VSSIO bus at top center (x=0, y from guard_line to VSSIO bus center)
    y_bus=HALF-(BANDS['VSSIO'][0]+BANDS['VSSIO'][1])//2
    # guard tie M1->M2..M5 at top/bottom
    for y in (-guard_line,guard_line):
        for m in range(1,5):
            for dx in (-430,0,430):
                x=dx; add_box(top,layout,{1:19,2:29,3:49,4:66}[m],(x-95,y-95,x+95,y+95))
            # wires M2..M5
            layer_num={1:10,2:30,3:50,4:67}[m]
            add_box(top,layout,layer_num,(-430,y-215,430,y+215))
    # add TM1 branch from top guard tie M5 at (0,guard_line) to VSSIO bus
    P=(0,guard_line); Q=(0,y_bus)
    add_box(top,layout,M5,(-800,guard_line-800,800,guard_line+800))
    via_square(top,layout,TV1,0,guard_line,420)
    add_box(top,layout,TM1,(-1200,guard_line-1200,1200,y_bus+1200))
    via_square(top,layout,TV2,0,y_bus,900)

    # top-level prBoundary single polygon
    add_box(top,layout,BND,(-HALF,-HALF,HALF,HALF))
    # Top-level LVS pins/labels on TM2 (datatype 2 shapes + datatype 25 text)
    pin_layer=layout.layer(TM2,2); pin_text_layer=layout.layer(TM2,25)
    ports=[]
    for net in ORDER:
        r0,r1=BANDS[net]; c=(r0+r1)//2
        x,y=0, HALF-c
        add_box_dt(top,layout,TM2,2,(x-2000,y-2000,x+2000,y+2000))
        top.shapes(pin_text_layer).insert(pya.Text(net,pya.Trans(x,y)))
        ports.append(net)
    # signal PAD ports on bond-pad TM2, and VREF pad port
    for inst in insts:
        if inst['kind']!='pad': continue
        key=inst['cell']; net=inst['net']
        if key in ('dq','tx'):
            t=text_for(layout.cell(NAME[key]),layout,'PAD'); assert t,(key,'PAD')
            _,tx,ty=t
            gx,gy=trans_point(inst['rot'],inst['tx'],inst['ty'],tx,ty)
            port=f"PAD_{inst['pin']:02d}"
            add_box_dt(top,layout,TM2,2,(gx-500,gy-500,gx+500,gy+500))
            top.shapes(pin_text_layer).insert(pya.Text(port,pya.Trans(gx,gy)))
            ports.append(port)
    # VREF board-reference pad port (N pin46)
    for inst in insts:
        if inst['kind']=='pad' and inst['cell']=='vref':
            t=text_for(layout.cell(NAME['vref']),layout,'VREF'); assert t
            _,tx,ty=t
            gx,gy=trans_point(inst['rot'],inst['tx'],inst['ty'],tx,ty)
            add_box_dt(top,layout,TM2,2,(gx-500,gy-500,gx+500,gy+500))
            top.shapes(pin_text_layer).insert(pya.Text('VREF',pya.Trans(gx,gy)))
            ports.append('VREF')
    # replace old pin labels on M5 (already absent in this edit path)

    # Strip leaf-cell pin/text datatypes for flat LVS; keep for hierarchical netgen flow.
    if os.environ.get('KEEP_LEAF_PINS') != '1':
        for cell in layout.each_cell():
            if cell.name == 'ihp130_padring': continue
            for li in layout.layer_infos():
                if li.datatype in (2,25):
                    idx=layout.find_layer(li.layer,li.datatype)
                    if idx is not None: cell.shapes(idx).clear()

    gds=out/'ihp130_padring.gds'
    layout.write(str(gds))
    meta=dict(die_nm=DIE,die_um=DIE/1000.0,slack_nm=slack,gap_start_nm=142280,gap_end_nm=gap_end,h_nm=h,bands=BANDS,
              guard_line_nm=guard_line,ports=ports,
              instances=[{k:(int(v) if isinstance(v,(int,)) else v) for k,v in inst.items() if k!='rot'} | {'rot':str(inst['rot'])} for inst in insts])
    (out/'ring_layout_meta.json').write_text(json.dumps(meta,indent=2)+'\n')
    print(json.dumps(dict(gds=str(gds),die_um=DIE/1000.0,slack_nm=slack,h_nm=h,insts=len(insts))))

if __name__=='__main__':
    main()
