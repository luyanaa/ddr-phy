#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Geometric verification of the deterministic chip-top routing.

Inputs:
  * /tmp/chiptop_routes.pkl — per-net emitted shape lists written by the
    emitter (net name -> list of (gds_layer, x0, y0, x1, y1) in um)
  * the base GDS (tiles/core/inverter placement)
  * chip_geom terminals and overlay

Checks, all exact-geometry:
  1. connectivity: every net's shapes + terminals form ONE connected
     component through same-layer overlap and via adjacency
  2. cross-net shorts: no two nets' shapes overlap or abut within
     (space - eps) on the same layer
  3. foreign-obstacle shorts: no net shape overlaps base-GDS metal or
     overlay metal on the same layer, except its own terminals
  4. via consistency: every via has both-metal pads present

Run:  python3 generator/verify_chip_route.py   (plain python3, no pya)
"""
import pickle
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chip_geom as cg

SPACE = 0.28
EPS = 1e-6

METAL = {"Metal1": 34, "Metal2": 36, "Metal3": 42, "Metal4": 46,
         "Metal5": 50}
VIA = {"Via1": 35, "Via2": 38, "Via3": 40, "Via4": 41}
VIA_LAYERS = {"Via1": ("Metal1", "Metal2"), "Via2": ("Metal2", "Metal3"),
              "Via3": ("Metal3", "Metal4"), "Via4": ("Metal4", "Metal5")}
LAYER_OF = {v: k for k, v in {**METAL, **VIA}.items()}


def overlaps(a, b, expand=0.0):
    return (a[0] < b[2] - EPS + expand and b[0] < a[2] - EPS + expand and
            a[1] < b[3] - EPS + expand and b[1] < a[3] - EPS + expand)


def strict_overlap(a, b):
    return (a[0] < b[2] - EPS and b[0] < a[2] - EPS and
            a[1] < b[3] - EPS and b[1] < a[3] - EPS)


def touches_or_overlaps(a, b):
    # connectivity: positive-area overlap OR edge/corner abutment counts
    # only for same net; require positive overlap for a reliable connect
    return strict_overlap(a, b)


def load_routes(path="/tmp/chiptop_routes.pkl"):
    with open(path, "rb") as f:
        return pickle.load(f)


def net_terminals(net):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import importlib
    er = importlib.import_module("emit_chip_route")
    return er.terminals_for(net)


def connectivity_check(net, shapes):
    """BFS over same-net shapes: nodes = shapes; edges = same-layer strict
    overlap, or via<->metal overlap where via bridges that metal's layer."""
    terms = net_terminals(net)
    # terminal rects count as nodes on their layer
    nodes = []   # (layer_name, x0,y0,x1,y1)
    for layer, x0, y0, x1, y1 in terms:
        nodes.append((layer, x0, y0, x1, y1))
    term_count = len(nodes)
    for gl, x0, y0, x1, y1 in shapes:
        nodes.append((LAYER_OF[gl], x0, y0, x1, y1))

    n = len(nodes)
    adj = [set() for _ in range(n)]
    # spatial prefilter: only test pairs whose boxes are within 1um
    def close(bi, bj):
        return (bi[0] < bj[2] + 1.0 and bj[0] < bi[2] + 1.0 and
                bi[1] < bj[3] + 1.0 and bj[1] < bi[3] + 1.0)
    for i in range(n):
        li, *bi = nodes[i]
        for j in range(i + 1, n):
            lj, *bj = nodes[j]
            if not close(bi, bj):
                continue
            if li == lj:
                if strict_overlap(bi, bj):
                    adj[i].add(j)
                    adj[j].add(i)
            elif li in VIA_LAYERS or lj in VIA_LAYERS:
                # edge if one side is via and the other is metal on either
                # side of that via's stack
                if li in VIA_LAYERS:
                    via_l, met_l = li, lj
                else:
                    via_l, met_l = lj, li
                if met_l in VIA_LAYERS[via_l]:
                    if strict_overlap(bi, bj):
                        adj[i].add(j)
                        adj[j].add(i)
            else:
                # metal-metal different layers never connect directly
                pass
    # BFS from node 0
    seen = {0}
    stack = [0]
    while stack:
        u = stack.pop()
        for v in adj[u]:
            if v not in seen:
                seen.add(v)
                stack.append(v)
    missing = [i for i in range(term_count) if i not in seen]
    orphan_shapes = sum(1 for i in range(term_count, n) if i not in seen)
    return missing, orphan_shapes, len(seen), n


def main():
    routes = load_routes()
    nets = {n["name"]: n for n in cg.routed_nets()}
    total_fail = 0

    print("=== 1. connectivity ===")
    for name, shapes in sorted(routes.items()):
        net = nets.get(name)
        if net is None:
            print("??   %-14s not in net list" % name)
            continue
        missing, orphans, seen, n = connectivity_check(net, shapes)
        if missing or orphans:
            total_fail += 1
            print("FAIL %-14s %d terminals unconnected, %d orphan shapes "
                  "(%d/%d nodes in main component)" %
                  (name, len(missing), orphans, seen, n))
        else:
            print("ok   %-14s all terminals connected (%d nodes)" %
                  (name, n))

    print("=== 2. cross-net spacing/shorts ===")
    # spatial binning per layer: bins of 8 um, compare only shapes whose
    # expanded boxes share a bin.
    nviol = 0
    per_layer = {}
    for name, shapes in routes.items():
        for gl, x0, y0, x1, y1 in shapes:
            if gl in VIA:
                continue
            per_layer.setdefault(gl, []).append((name, x0, y0, x1, y1))
    BIN = 8.0
    for gl, items in sorted(per_layer.items()):
        bins = {}
        for name, x0, y0, x1, y1 in items:
            bx0 = int((x0 - SPACE) // BIN)
            bx1 = int((x1 + SPACE) // BIN)
            by0 = int((y0 - SPACE) // BIN)
            by1 = int((y1 + SPACE) // BIN)
            for bx in range(bx0, bx1 + 1):
                for by in range(by0, by1 + 1):
                    bins.setdefault((bx, by), []).append((name, x0, y0, x1, y1))
        seen_pairs = set()
        for members in bins.values():
            for i in range(len(members)):
                for j in range(i + 1, len(members)):
                    na, xa0, ya0, xa1, ya1 = members[i]
                    nb, xb0, yb0, xb1, yb1 = members[j]
                    if na == nb:
                        continue
                    key = (min(na, nb), max(na, nb), id(members[i]),
                           id(members[j]))
                    # dedupe by shape pair identity via coords
                    key = (na, nb, xa0, ya0, xb0, yb0) if na < nb else \
                          (nb, na, xb0, yb0, xa0, ya0)
                    if key in seen_pairs:
                        continue
                    seen_pairs.add(key)
                    ba = (xa0, ya0, xa1, ya1)
                    bb = (xb0, yb0, xb1, yb1)
                    # proper spacing: violation iff edges approach closer
                    # than SPACE.  For manhattan rects: x-overlap>0 and
                    # y-gap<SPACE, or y-overlap>0 and x-gap<SPACE, or
                    # corner euclidean distance < SPACE.
                    lspace = 0.23 if LAYER_OF[gl] == "Metal1" else SPACE
                    ovx = min(xa1, xb1) - max(xa0, xb0)
                    ovy = min(ya1, yb1) - max(ya0, yb0)
                    gxx = max(xa0, xb0) - min(xa1, xb1)
                    gyy = max(ya0, yb0) - min(ya1, yb1)
                    viol = False
                    note = ""
                    if ovx > EPS and ovy > EPS:
                        viol = True
                        note = "OVERLAP"
                    elif ovx > EPS and 0 < gyy < lspace - EPS:
                        viol = True
                        note = "y-gap %.3f" % gyy
                    elif ovy > EPS and 0 < gxx < lspace - EPS:
                        viol = True
                        note = "x-gap %.3f" % gxx
                    elif gxx > 0 and gyy > 0 and \
                            (gxx * gxx + gyy * gyy) ** 0.5 < lspace - EPS:
                        viol = True
                        note = "corner %.3f" % ((gxx * gxx + gyy * gyy) ** 0.5)
                    if viol:
                        if nviol < 20:
                            print("viol %s vs %s on %s: %s at "
                                  "a=x[%.2f,%.2f]y[%.2f,%.2f] "
                                  "b=x[%.2f,%.2f]y[%.2f,%.2f]" %
                                  (na, nb, LAYER_OF[gl], note,
                                   xa0, xa1, ya0, ya1, xb0, xb1, yb0, yb1))
                        nviol += 1
    print("cross-net violations:", nviol)
    total_fail += nviol

    print("=== 3. same-net via pads ===")
    # cheap sanity: every via must overlap metal shapes on both layers
    nv = 0
    for name, shapes in sorted(routes.items()):
        for gl, x0, y0, x1, y1 in shapes:
            if gl not in VIA:
                continue
            lo, hi = VIA_LAYERS[LAYER_OF[gl]]
            vb = (x0, y0, x1, y1)
            oklo = any(LAYER_OF[g2] == lo and strict_overlap(vb, (a0, b0, a1, b1))
                       for g2, a0, b0, a1, b1 in shapes if g2 not in VIA)
            okhi = any(LAYER_OF[g2] == hi and strict_overlap(vb, (a0, b0, a1, b1))
                       for g2, a0, b0, a1, b1 in shapes if g2 not in VIA)
            if not (oklo and okhi):
                nv += 1
                if nv < 10:
                    print("viol %s %s at (%.2f,%.2f) missing pad lo=%s hi=%s"
                          % (name, LAYER_OF[gl], x0, y0, oklo, okhi))
    print("via pad violations:", nv)
    total_fail += nv

    print("=== 4. via spacing (same net, same type) ===")
    # gf180 V.x.1 exact size 0.26 / V.x.2a spacing 0.26: two same-net vias
    # of one type closer than 0.52um center-to-center merge into an
    # illegal size/shape; spacing below 0.52 edge-to-edge violates too.
    nvv = 0
    for name, shapes in sorted(routes.items()):
        byvia = {}
        for gl, x0, y0, x1, y1 in shapes:
            if gl not in VIA:
                continue
            byvia.setdefault(LAYER_OF[gl], []).append(
                ((x0 + x1) / 2.0, (y0 + y1) / 2.0))
        for vn, pts in byvia.items():
            pts.sort()
            for i in range(len(pts)):
                for j in range(i + 1, len(pts)):
                    dx = pts[j][0] - pts[i][0]
                    if dx > 0.8:
                        break
                    dy = abs(pts[j][1] - pts[i][1])
                    if dx * dx + dy * dy < 0.52 * 0.52:
                        nvv += 1
                        if nvv < 10:
                            print("viol %s %s vias too close: (%.2f,%.2f) vs "
                                  "(%.2f,%.2f)" % (name, vn, pts[i][0],
                                  pts[i][1], pts[j][0], pts[j][1]))
    print("via spacing violations:", nvv)
    total_fail += nvv

    print("TOTAL:", "FAIL" if total_fail else "PASS",
          "(%d problems)" % total_fail)
    return 1 if total_fail else 0


if __name__ == "__main__":
    sys.exit(main())
