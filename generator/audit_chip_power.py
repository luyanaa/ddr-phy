#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Independent metal-only power-domain audit of the merged chip top.

Seed-and-grow connectivity extraction over Metal1-5 + Via1-4 using region
booleans (KLayout C++ speed): start from a seed point on the VDDIO ring,
iteratively absorb touching metal on the same layer and climb vias, until
convergence.  Then answer:

  1. does the VDDIO blob reach every pad's VDDIO M3 strap?  (must: yes)
  2. does the VDDIO blob touch any pad's VSSIO M4 strap?   (must: no —
     that would be the power-merge bridge)
  3. symmetric questions for a VSSIO seed
  4. do the two final blobs intersect at all?              (must: no)
  5. does either blob contain long thin wire fragments deep inside the
     cavity (the original router-wire-in-power-net signature)?

Metal-only geometric connectivity: it cannot see through devices, so it
does not model substrate taps; it catches the wiring-class defects that
the deterministic router + overlay merge are responsible for.

Run:  klayout -b -r generator/audit_chip_power.py
"""
import os
import sys
import pya

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import chip_geom as cg

GDS = os.environ.get("CHIP_AUDIT_GDS", os.path.join(
    ROOT, "sch", "pads", "gf180mcuD", "pcell", "gf180mcu_sdram_chip_top.gds"))
TOP = "gf180mcu_sdram_chip_top"

METALS = [(34, 0, "Metal1"), (36, 0, "Metal2"), (42, 0, "Metal3"),
          (46, 0, "Metal4"), (81, 0, "Metal5")]
VIAS = [(35, 0, "Via1", "Metal1", "Metal2"), (38, 0, "Via2", "Metal2", "Metal3"),
        (40, 0, "Via3", "Metal3", "Metal4"), (41, 0, "Via4", "Metal4", "Metal5")]


def seed_box(cx, cy, half=0.5):
    return pya.Box(int((cx - half) * 1000), int((cy - half) * 1000),
                   int((cx + half) * 1000), int((cy + half) * 1000))


def grow(seed_layer, seed_reg, metals, vias):
    """BFS growth: cur[layer] regions; iterate until stable."""
    cur = {nm: pya.Region() for nm in metals}
    cur[seed_layer] = pya.Region()
    cur[seed_layer] += seed_reg
    cur[seed_layer] &= metals[seed_layer]
    # absorb everything touching on the same layer: metal blobs are
    # contiguous, so take the whole overlapping component iteratively.
    for it in range(60):
        changed = False
        # same-layer absorption: expand each layer's region to all shapes
        # interacting with current content
        for nm in metals:
            m = metals[nm]
            if cur[nm].is_empty():
                continue
            grown = m.interacting(cur[nm])
            if grown.area() != cur[nm].area():
                cur[nm] = grown
                changed = True
        # via climbing: via shapes touching current metal on either side
        # pull in the metal on the other side
        for vn, (lo, hi, vr) in vias.items():
            if vr.is_empty():
                continue
            for a, b in ((lo, hi), (hi, lo)):
                if cur[a].is_empty():
                    continue
                via_hit = vr.interacting(cur[a])
                if via_hit.is_empty():
                    continue
                pull = metals[b].interacting(via_hit)
                before = cur[b].area()
                cur[b] += pull
                cur[b].merge()
                if cur[b].area() != before:
                    changed = True
        if not changed:
            return cur, it + 1
    return cur, -1


def area_um2(r):
    return r.area() / 1e6


def overlaps_box(r, box):
    x0, y0, x1, y1 = box
    q = pya.Region(pya.Box(int(x0 * 1000), int(y0 * 1000),
                           int(x1 * 1000), int(y1 * 1000)))
    return (r & q).area() > 0


def blob_straps(cur):
    """Which pad straps does this blob touch?"""
    vddio = []
    vssio = []
    for pad in sorted(cg.PADS):
        ti = cg.tile_info(pad)
        for nm in metals_of(cur):
            if overlaps_box(cur[nm], ti["VDDIO_M3"]):
                vddio.append(pad)
                break
        for nm in metals_of(cur):
            if overlaps_box(cur[nm], ti["VSSIO_M4"]):
                vssio.append(pad)
                break
    return vddio, vssio


def metals_of(cur):
    return list(cur.keys())


def thin_fragments(cur):
    """Count long-thin pieces deep in the cavity."""
    out = []
    for nm, r in cur.items():
        for p in r.each():
            bb = p.bbox()
            w = bb.width() / 1000.0
            h = bb.height() / 1000.0
            if min(w, h) < 1.0 and max(w, h) > 100.0:
                cx = (bb.left + bb.right) / 2000.0
                cy = (bb.bottom + bb.top) / 2000.0
                if 211 < cx < 1590 and 211 < cy < 1590:
                    out.append((nm, bb.left / 1000.0, bb.bottom / 1000.0,
                                bb.right / 1000.0, bb.top / 1000.0))
    return out


def main():
    ly = pya.Layout()
    ly.read(GDS)
    top = ly.cell(TOP)
    metals = {}
    for num, dt, nm in METALS:
        li = ly.find_layer(num, dt)
        r = pya.Region()
        if li is not None and li >= 0:
            r = pya.Region(top.begin_shapes_rec(li))
        metals[nm] = r
        print("%-7s shapes area %.0f um2" % (nm, area_um2(r)))
    vias = {}
    for num, dt, nm, lo, hi in VIAS:
        li = ly.find_layer(num, dt)
        r = pya.Region()
        if li is not None and li >= 0:
            r = pya.Region(top.begin_shapes_rec(li))
        vias[nm] = (lo, hi, r)

    print()
    print("=== VDDIO blob (seed: ring bottom trunk x900 y30, Metal3) ===")
    vddio, iters = grow("Metal3", pya.Region(seed_box(900.0, 30.0)),
                        metals, vias)
    print("converged in %d iterations" % iters)
    for nm in metals:
        if not vddio[nm].is_empty():
            print("  %-7s %.0f um2" % (nm, area_um2(vddio[nm])))
    vd, vs = blob_straps(vddio)
    print("  reaches VDDIO straps of pads:", vd)
    print("  touches VSSIO straps of pads:", vs, "(must be empty)")

    print()
    print("=== VSSIO blob (seed: ring bottom trunk x900 y134, Metal4) ===")
    vssio, iters = grow("Metal4", pya.Region(seed_box(900.0, 134.0)),
                        metals, vias)
    print("converged in %d iterations" % iters)
    for nm in metals:
        if not vssio[nm].is_empty():
            print("  %-7s %.0f um2" % (nm, area_um2(vssio[nm])))
    sd, ss = blob_straps(vssio)
    print("  reaches VSSIO straps of pads:", ss)
    print("  touches VDDIO straps of pads:", sd, "(must be empty)")

    print()
    print("=== blob intersection ===")
    inter = 0
    for nm in metals:
        both = vddio[nm] & vssio[nm]
        if not both.is_empty():
            inter += 1
            bb = both.bbox()
            print("  SHARED METAL on %s: x[%.1f,%.1f] y[%.1f,%.1f]" %
                  (nm, bb.left / 1000.0, bb.right / 1000.0,
                   bb.bottom / 1000.0, bb.top / 1000.0))
    print("shared-metal layers:", inter, "(must be 0)")

    print()
    print("=== cavity wire signature ===")
    tf = thin_fragments({nm: vddio[nm] for nm in metals})
    tf += thin_fragments({nm: vssio[nm] for nm in metals})
    for nm, x0, y0, x1, y1 in tf[:8]:
        print("  thin fragment %s x[%.1f,%.1f] y[%.1f,%.1f]" %
              (nm, x0, x1, y0, y1))
    print("long-thin cavity pieces in power blobs:", len(tf), "(must be 0)")

    ok = (not vs and not sd and inter == 0 and len(tf) == 0
          and len(vd) == len(cg.PADS) and len(ss) == len(cg.PADS))
    print()
    print("POWER AUDIT:", "CLEAN" if ok else "DEFECTIVE")
    return 0 if ok else 1


rc = main()
if __name__ == "__main__":
    sys.exit(rc)
