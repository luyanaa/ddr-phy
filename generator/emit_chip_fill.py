# SPDX-License-Identifier: Apache-2.0
"""Density fill + seal ring post-pass for the GF180 SDRAM chip top.

Reads the routed chip-top GDS, draws the chip-level seal ring at the die
edge, then floods the empty interior with dummy-layer tiles on a regular
grid.  Dummy layers are distinct datatypes (x,4) so they never short signal
nets; DM.x / DCF.x / DPF.x spacing is honoured by grid pitch + keepout halo.

Method: build the full regular grid of dummy squares as a pya.Region, then
subtract every square that interacts with (a) drawn geometry + halo on the
same layer family, (b) the core block, (c) the seal ring band.  Region
boolean ops are far faster than per-polygon Python loops on a 1.8 mm die.

Run:  klayout -b -r generator/emit_chip_fill.py
"""
import os
import pya

HERE = os.path.dirname(os.path.abspath(__file__))
PCELL = os.path.join(HERE, "..", "sch", "pads", "gf180mcuD", "pcell")
IN_GDS = os.path.join(PCELL, "gf180mcu_sdram_chip_top.gds")
OUT_GDS = os.path.join(PCELL, "gf180mcu_sdram_chip_top_filled.gds")

UM = 1000
DIE = 1800.0
INNER = 210.16           # ring inner boundary
CORE_X = (DIE - 274.035) / 2.0
CORE_Y = (DIE - 291.955) / 2.0
CORE_W, CORE_H = 274.035, 291.955


def dbu(v):
    return int(round(v * UM))


def region_of(cell, li):
    """Flat region of the layer in top-cell coordinates.  Uses
    RecursiveShapeIterator with explicit instance transforms: plain
    begin_shapes_rec does not reliably produce top-frame geometry for
    nested instances on this KLayout build, which silently dropped the
    pad tiles' circuit metal from the fill keepouts."""
    if li is None:
        return pya.Region()
    r = pya.Region()
    it = pya.RecursiveShapeIterator(cell.layout(), cell, li)
    while not it.at_end():
        sh = it.shape()
        if sh.is_box():
            r.insert(sh.box.transformed(it.trans()))
        elif sh.is_path():
            r.insert(sh.path.polygon().transformed(it.trans()))
        elif sh.is_polygon():
            r.insert(sh.polygon.transformed(it.trans()))
        it.next()
    r.merge()
    return r


def main():
    ly = pya.Layout()
    ly.read(IN_GDS)
    top = ly.cell("gf180mcu_sdram_chip_top") or ly.top_cell()

    layermap = {}
    for li in range(ly.layers()):
        inf = ly.get_info(li)
        layermap[(inf.layer, inf.datatype)] = li

    def L(ln, dt):
        if (ln, dt) in layermap:
            return layermap[(ln, dt)]
        return ly.layer(ln, dt)

    def find(ln, dt):
        return layermap.get((ln, dt))

    # --------------------------------------------------------------
    # 1. seal ring frames at the die edge.
    # --------------------------------------------------------------
    sw = 12.0

    def frame(ln, dt, inset_um, width_um):
        li = L(ln, dt)
        ins = dbu(inset_um)
        w = dbu(width_um)
        Wd = dbu(DIE)
        x0, y0, x1, y1 = ins, ins, Wd - ins, Wd - ins
        for b in (pya.Box(x0, y1 - w, x1, y1), pya.Box(x0, y0, x1, y0 + w),
                  pya.Box(x0, y0, x0 + w, y1), pya.Box(x1 - w, y0, x1, y1)):
            top.shapes(li).insert(b)

    frame(22, 0, 2.0, sw)        # Comp
    frame(31, 0, 1.9, sw + 0.2)  # Pplus: overlaps comp edges by >= 0.1
                                 # on both sides (PP.5di needs >= 0.02)
    for m in (34, 36, 42, 46, 81, 53):
        frame(m, 0, 2.0, sw)     # Metal1..MetalTop drawn
    print("seal ring drawn")

    # --------------------------------------------------------------
    # 2. density fill on the cavity minus keepouts.
    # --------------------------------------------------------------
    diebox = pya.Region(pya.Box(0, 0, dbu(DIE), dbu(DIE)))
    cavity = pya.Region(pya.Box(dbu(INNER), dbu(INNER),
                                dbu(DIE - INNER), dbu(DIE - INNER)))
    coreblk = pya.Region(pya.Box(dbu(CORE_X - 2), dbu(CORE_Y - 2),
                                 dbu(CORE_X + CORE_W + 2),
                                 dbu(CORE_Y + CORE_H + 2)))
    inner_clip = pya.Region(pya.Box(dbu(INNER - 5), dbu(INNER - 5),
                                    dbu(DIE - INNER + 5), dbu(DIE - INNER + 5)))
    sealband = diebox - inner_clip

    SPEC = [
        ((34, 0), (34, 4), 6.0, 7.0, 2.2, "Metal1"),
        ((36, 0), (36, 4), 6.0, 7.0, 2.2, "Metal2"),
        ((42, 0), (42, 4), 6.0, 7.0, 2.2, "Metal3"),
        ((46, 0), (46, 4), 6.0, 7.0, 2.2, "Metal4"),
        ((81, 0), (81, 4), 6.0, 7.0, 2.2, "Metal5"),
        ((53, 0), (53, 4), 6.0, 7.0, 2.2, "MetalTop"),
    ]

    def grid_region(tile, pitch, x0um=None, y0um=None, x1um=None, y1um=None):
        t = dbu(tile); p = dbu(pitch)
        x0 = dbu(INNER if x0um is None else x0um)
        y0 = dbu(INNER if y0um is None else y0um)
        x1 = dbu(DIE - INNER if x1um is None else x1um)
        y1 = dbu(DIE - INNER if y1um is None else y1um)
        reg = pya.Region()
        y = y0
        while y + t <= y1:
            x = x0
            while x + t <= x1:
                reg.insert(pya.Box(x, y, x + t, y + t))
                x += p
            y += p
        return reg

    for (dln, ddt), (mln, mdt), tile, pitch, halo, nm in SPEC:
        drawn = region_of(top, find(dln, ddt))
        keepout = drawn.sized(dbu(halo)) + coreblk + sealband
        keepout.merge()
        grid = grid_region(tile, pitch) & cavity
        bad = grid.interacting(keepout)
        # keep-or-drop WHOLE tiles: boolean subtraction would clip tiles
        # into slivers that hug circuit metal, which is exactly what
        # DM*.3 (dummy-to-circuit space 2.0 um) forbids - proven by the
        # 2026-11-29 DRC (102x DM3.3 / 45x DM2.3 with slivers at 0.14 um).
        good = grid.not_interacting(bad)
        # filter to full-inside tiles via bbox comparison
        cbb = cavity.bbox()
        filt = pya.Region()
        for poly in good.each():
            bb = poly.bbox()
            if bb.left >= cbb.left and bb.bottom >= cbb.bottom and \
               bb.right <= cbb.right and bb.top <= cbb.top:
                filt.insert(poly)
        good = filt
        mli = L(mln, mdt)
        cnt = 0
        for poly in good.each():
            top.shapes(mli).insert(poly)
            cnt += 1
        print(f"{nm}: {cnt} dummy tiles")


    # --------------------------------------------------------------
    # 3. decoupled comp/poly2 fill.  DCF.1a *requires* dummy COMP even in
    #    pad-ring gaps, while DPF.x imposes much larger resistor/pad/ndmy
    #    exclusions on dummy POLY2.  Coupling them into coincident tiles
    #    therefore makes legal comp fill impossible exactly where DCF.1a
    #    demands it (proven 2026-11-29: 31 DCF.1a gaps; separating comp
    #    fill predicts zero).  So:
    #      * comp dummy uses ONLY DCF keepouts (comp 3.5, poly2 1.5,
    #        wells, res_mk/ndmy/ind_mk 3.5/3.5/3.0).  No pad keepout:
    #        DCF.9 is guideline-only and DCF.1a itself excludes pad.
    #      * poly2 dummy is generated only on a SUBSET of comp tiles that
    #        independently satisfy all DPF keepouts (res_mk 19.7, pad 6.7,
    #        ndmy 29.7, wells, comp 3.2, circuit poly2 5.0, ind_mk 3).
    #      * the artificial core macro bbox keepout is removed: circuit
    #        COMP/POLY2 inside the macro already create the correct local
    #        halos, while the macro-boundary cavity must remain fillable.
    # --------------------------------------------------------------
    def layer_region(ln, dt):
        return region_of(top, find(ln, dt))

    def opt_region(ln, dt):
        li = find(ln, dt)
        if li is None:
            return pya.Region()
        return region_of(top, li)
    comp_drawn = layer_region(22, 0)
    poly2_drawn = layer_region(30, 0)
    ring_keep_comp = pya.Region()
    ring_keep_poly = pya.Region()
    region_cache = {}
    def rr(ln,dt):
        key=(ln,dt)
        if key not in region_cache:
            region_cache[key]=opt_region(ln,dt)
        return region_cache[key]
    for ln, dt, hc, hp in ((21, 0, 1.3, 1.0),    # nwell    DCF.6a / DPF.6a
                           (12, 0, 4.0, 2.0),   # dnwell   DCF.6b / DPF.6b
                           (204, 0, 1.3, 1.0),  # lvpwell  DCF.6c / DPF.6c
                           (55, 0, 1.3, 1.0),   # dualgate DCF.6d / DPF.6d
                           (110, 5, 3.5, 19.7), # res_mk   DCF.8a / DPF.8
                           (111, 5, 3.5, 29.7), # ndmy     DCF.11a / DPF.11
                           (151, 5, 3.0, 3.0),  # ind_mk   DCF.12 / DPF.14
                           ):
        r = rr(ln, dt)
        if not r.is_empty():
            ring_keep_comp += r.sized(dbu(hc))
            ring_keep_poly += r.sized(dbu(hp))
    padreg = rr(37,0)
    if not padreg.is_empty():
        ring_keep_poly += padreg.sized(dbu(6.7))  # DPF.9; no comp twin
    seal_edge = diebox - pya.Region(pya.Box(dbu(16.0), dbu(16.0),
                                            dbu(DIE - 16.0),
                                            dbu(DIE - 16.0)))
    comp_keep = (comp_drawn.sized(dbu(3.5)) + poly2_drawn.sized(dbu(1.5))
                 + seal_edge + ring_keep_comp)
    comp_keep.merge()
    comp_grid = grid_region(6.0, 7.9, x0um=14.0, y0um=14.0,
                            x1um=DIE - 14.0, y1um=DIE - 14.0)
    comp_bad = comp_grid.interacting(comp_keep)
    comp_pre = comp_grid.not_interacting(comp_bad)
    comp_good = pya.Region()
    dbb = diebox.bbox()
    edge = dbu(1.0)
    for poly in comp_pre.each():
        bb = poly.bbox()
        if bb.left >= dbb.left + edge and bb.bottom >= dbb.bottom + edge and            bb.right <= dbb.right - edge and bb.top <= dbb.top - edge:
            comp_good.insert(poly)
    # DPF-qualified subset of the SAME grid positions.  This preserves
    # DPF.1 (poly2 dummy covers comp dummy) exactly while allowing sparse
    # poly2 where its own exclusions are impossible.
    poly_keep = (comp_drawn.sized(dbu(3.2)) + poly2_drawn.sized(dbu(5.0))
                 + seal_edge + ring_keep_poly)
    poly_keep.merge()
    poly_bad = comp_grid.interacting(poly_keep)
    poly_pre = comp_grid.not_interacting(poly_bad)
    poly_good = comp_good & poly_pre
    comp_li = L(22, 4)
    poly_li = L(30, 4)
    ncomp = 0
    for poly in comp_good.each():
        top.shapes(comp_li).insert(poly)
        ncomp += 1
    npoly = 0
    for poly in poly_good.each():
        top.shapes(poly_li).insert(poly)
        npoly += 1
    print(f"Comp dummy: {ncomp} tiles; Poly2 dummy subset: {npoly} tiles")

    ly.write(OUT_GDS)
    print("wrote", OUT_GDS)


main()
