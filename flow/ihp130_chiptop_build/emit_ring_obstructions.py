import pya
ly=pya.Layout(); ly.read('/home/yanlu/ddr-phy/results/ihp130/padring-gds-20261225/ihp130_padring.gds')
top=ly.top_cell()
layers=[('Metal1',(8,0)),('Metal2',(10,0)),('Metal3',(30,0)),('Metal4',(50,0)),('Metal5',(67,0)),('TopMetal1',(126,0))]
out=['# Auto-generated from results/ihp130/padring-gds-20261225/ihp130_padring.gds',
     '# Top-level ring metal (guard ring, TM2 rails, pad power branches).',
     '# Used as routing obstructions so signal routes do not short ring power metal.',
     '# Coordinates are die-origin microns (ring top shifted +840,+840).']
for name,(l,d) in layers:
    idx=ly.find_layer(l,d)
    if idx is None: continue
    boxes=[]
    for s in top.shapes(idx).each():
        b=s.bbox()
        if b.right-b.left < 50 or b.top-b.bottom < 50:  # < 0.05 um skip
            continue
        boxes.append((round(b.left/1000.0+840.0,3),round(b.bottom/1000.0+840.0,3),
                      round(b.right/1000.0+840.0,3),round(b.top/1000.0+840.0,3)))
    boxes=sorted(set(boxes))
    out.append(f'# {name}: {len(boxes)} boxes')
    for (x0,y0,x1,y1) in boxes:
        out.append(f'create_obstruction -region {{{x0:.3f} {y0:.3f} {x1:.3f} {y1:.3f}}} -layer {name}')
open('/tmp/opencode/ring_obstructions_all.tcl','w').write('\n'.join(out)+'\n')
print('written',len(out)-6,'obs')
