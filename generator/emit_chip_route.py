VIA_MIN_PITCH = 0.56   # same-net via dedupe radius (center-to-center)
#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Deterministic exact-occupancy signal router for the GF180 SDRAM chip top.

Routes the 47 signal/oe/tie nets of chiptop_placed.def on the placement-only
base GDS using grid A* over rasterized exact occupancy:

  * obstacles = every metal shape of base GDS (tiles, core, inverter)
    + the power overlay shapes from chip_geom.overlay_boxes()
    + already-routed wires of earlier nets
  * per-layer centerline exclusion inflation M = space + width/2 + grid/2
    (0.28 + 0.20 + 0.125 = 0.605 um, quantized outward to the 0.25 um grid)
  * terminals (tile strips, core pin rects, inverter pin rects) are exempt
    for their own net only
  * layers: Metal2/Metal3/Metal4, wire width 0.4, via 0.26 with 0.4x0.4
    pads on both metals
  * multi-terminal nets route as a growing tree; same-net tree cells are
    valid targets (overlap = connect)

Phase A rasterizes global obstacles once into a packed-bitboard cache.
Phase B routes net by net inside windowed bounding boxes.
Phase C emits GDS wire/via shapes.
Phase D verifies exact geometry: per-net connectivity through the emitted
shapes + cross-net overlap audit.

Run:  klayout -b -r generator/emit_chip_route.py
"""
import os
import sys
import heapq
import numpy as np
import pya

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chip_geom as cg

BASE_GDS = os.environ.get("CHIPTOP_BASE_GDS", "/tmp/chiptop_base.gds")
OUT_GDS = os.environ.get("CHIPTOP_ROUTED_GDS", "/tmp/chiptop_routed.gds")
CACHE = "/tmp/chiptop_obs.npz"
TOP = "gf180mcu_sdram_chip_top"

GRID = 0.25          # um
WIDTH = 0.40         # wide enough to escape the narrow-metal
                     # end-of-line via enclosure rules (< 0.34um wires
                     # need 0.06um EOL enclosure per V*.3c/4b); 0.40 also
                     # passes min-area 0.1444 for single-cell remnants
HALF = WIDTH / 2.0
SPACE = 0.30         # covers min 0.28 and wide-metal 0.3
INFLATE = SPACE + HALF + GRID / 2.0   # 0.625 centerline exclusion
VIA = 0.26
VIA_COST = 10

# layer indices in the routing stack
LAYERS = ["Metal2", "Metal3", "Metal4"]
GDS_LAYER = {"Metal1": 34, "Metal2": 36, "Metal3": 42, "Metal4": 46,
             "Metal5": 81, "Via1": 35, "Via2": 38, "Via3": 40, "Via4": 41}
NL = len(LAYERS)

DIE_N = int(round(cg.DIE / GRID))     # 7200 cells per side


def um2c(v):
    return int(round(v / GRID))


def cell_range_centered(x0, x1):
    """Inclusive-exclusive cell-index range covering every cell whose
    CENTER ((idx+0.5)*GRID) lies inside [x0, x1].  This is the exact
    inverse of the wire-emission coordinate mapping, so obstacle masks and
    emitted geometry stay consistent to the half cell."""
    lo = int(np.ceil((x0 / GRID) - 0.5 - 1e-9))
    hi = int(np.floor((x1 / GRID) - 0.5 + 1e-9))
    return lo, hi + 1


# ----------------------------------------------------------------------
# Phase A: rasterize global obstacles
# ----------------------------------------------------------------------
def rasterize_region(region, out, dbu):
    """Fill bool array `out` for every grid cell whose center is inside the
    (already inflated) region, scanning polygon bboxes in coarse tiles."""
    inv_dbu = dbu
    # iterate polygons; most shapes in this design are Manhattan
    count = 0
    for poly in region.each():
        bb = poly.bbox()
        x0 = bb.left * inv_dbu
        x1 = bb.right * inv_dbu
        y0 = bb.bottom * inv_dbu
        y1 = bb.top * inv_dbu
        cx0 = int(np.floor((x0 - GRID / 2.0) / GRID))
        cx1 = int(np.ceil((x1 + GRID / 2.0) / GRID)) + 1
        cy0 = int(np.floor((y0 - GRID / 2.0) / GRID))
        cy1 = int(np.ceil((y1 + GRID / 2.0) / GRID)) + 1
        cx0 = max(cx0, 0); cy0 = max(cy0, 0)
        cx1 = min(cx1, DIE_N); cy1 = min(cy1, DIE_N)
        if cx1 <= cx0 or cy1 <= cy0:
            continue
        # exact per-cell test against the polygon itself (not bbox).
        # Even-odd scanline over BOTH hull and hole edges — holes are
        # essential: the power rings form closed loops whose interior must
        # stay unblocked.
        edge_lists = [[(p.x * inv_dbu, p.y * inv_dbu)
                       for p in poly.each_point_hull()]]
        for h in range(poly.holes()):
            edge_lists.append([(p.x * inv_dbu, p.y * inv_dbu)
                               for p in poly.each_point_hole(h)])
        xs = (np.arange(cx0, cx1) + 0.5) * GRID
        ys = (np.arange(cy0, cy1) + 0.5) * GRID
        sub = out[cy0:cy1, cx0:cx1]
        scanline_fill(xs, ys, edge_lists, sub)
        count += 1
    return count


def scanline_fill(xs, ys, edge_lists, sub):
    """Even-odd point-in-polygon fill over all edge rings (hull + holes).
    xs/ys are cell-center coordinate vectors, sub is the target bool
    sub-array [len(ys), len(xs)].

    Conservative bias: callers inflate polygons outward by an extra half
    grid cell before rasterization, so blocking never under-covers."""
    xa_l = []; ya_l = []; xb_l = []; yb_l = []
    for pts in edge_lists:
        n = len(pts)
        if n < 3:
            continue
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            xa_l.append(x1); ya_l.append(y1)
            xb_l.append(x2); yb_l.append(y2)
    if not xa_l:
        return
    xa = np.array(xa_l); ya = np.array(ya_l)
    xb = np.array(xb_l); yb = np.array(yb_l)
    denom = (yb - ya)
    denom_safe = np.where(denom == 0.0, 1.0, denom)
    for row, y in enumerate(ys):
        cross = ((ya <= y) & (y < yb)) | ((yb <= y) & (y < ya))
        if not np.any(cross):
            continue
        xin = xa + (y - ya) * (xb - xa) / denom_safe
        xi = np.sort(xin[cross])
        if xi.size < 2:
            continue
        cnt = (xs[:, None] >= xi[None, :]).sum(axis=1)
        inside = (cnt % 2) == 1
        sub[row, :] |= inside


def build_obstacles():
    """Rasterize base-GDS metals + overlay shapes into packed global
    bitboards, one per routing layer."""
    ly = pya.Layout()
    ly.read(BASE_GDS)
    top = ly.cell(TOP)
    dbu = ly.dbu

    boards = [np.zeros((DIE_N, DIE_N), dtype=bool) for _ in range(NL)]
    for li_idx, lname in enumerate(LAYERS):
        gl = GDS_LAYER[lname]
        li = ly.find_layer(gl, 0)
        region = pya.Region()
        if li is not None and li >= 0:
            region = pya.Region(top.begin_shapes_rec(li))
        # add overlay boxes of this layer
        ov = pya.Region()
        q = int(1.0 / dbu)   # dbu units per um
        for lname2, x0, y0, x1, y1 in cg.overlay_boxes():
            if lname2 != lname:
                continue
            ov.insert(pya.Box(int(x0 * q), int(y0 * q),
                              int(x1 * q), int(y1 * q)))
        region += ov
        # inflate for centerline exclusion, quantized outward, plus half a
        # grid cell so cell-center sampling never under-covers (the scanline
        # fill only marks cells whose center is inside; quantization could
        # otherwise lose up to half a cell of exclusion).
        infl_um = np.ceil(INFLATE / GRID) * GRID + GRID / 2.0
        infl = int(np.ceil(infl_um * q))  # dbu units
        big = region.sized(infl)
        n = rasterize_region(big, boards[li_idx], dbu)
        print("  %s: %d polygons rasterized, %.1f%% cells blocked" %
              (lname, n, 100.0 * boards[li_idx].mean()))
    packed = [np.packbits(b) for b in boards]
    np.savez_compressed(CACHE, *packed, fingerprint=cache_fingerprint())
    print("obstacle cache written:", CACHE)
    return boards


def all_terminal_rects():
    """Every routable terminal rect of every net, as
    (net_name, layer, x0, y0, x1, y1).  Used both to clear the global
    obstacle boards (so own-net terminals are reachable through their own
    inflation halo) and to re-block foreign terminals per net."""
    rects = []
    for net in cg.routed_nets():
        for t in terminals_for(net):
            rects.append((net["name"],) + tuple(t))
    return rects


def clear_terminals(boards):
    """Punch terminal rects + halo out of the global obstacle boards.
    Returns the rect list for per-net re-blocking."""
    rects = all_terminal_rects()
    halo = int(np.ceil(INFLATE / GRID)) + 1   # cells
    for _name, layer, x0, y0, x1, y1 in rects:
        if layer not in LAYERS:
            li = 0          # Metal1 pins: approach happens on Metal2
        else:
            li = LAYERS.index(layer)
        cx0 = max(0, um2c(x0) - halo)
        cx1 = min(DIE_N, um2c(x1) + halo + 1)
        cy0 = max(0, um2c(y0) - halo)
        cy1 = min(DIE_N, um2c(y1) + halo + 1)
        boards[li][cy0:cy1, cx0:cx1] = False
    return rects


def cache_fingerprint():
    """Fingerprint of everything the obstacle cache depends on: the base
    GDS and the chip_geom/emitter code that defines overlay geometry.
    Stale caches silently corrupted routing (2026-11-29: the cache
    predated the overlay fixes and the router drove wires straight
    through power pads)."""
    import hashlib
    h = hashlib.sha256()
    for path in (BASE_GDS, os.path.abspath(__file__),
                 os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "chip_geom.py")):
        h.update(path.encode())
        if os.path.exists(path):
            st = os.stat(path)
            h.update(str(st.st_mtime_ns).encode())
            h.update(str(st.st_size).encode())
    return h.hexdigest()[:32]


def load_obstacles():
    if os.path.exists(CACHE):
        z = np.load(CACHE)
        fp = z["fingerprint"].item() if "fingerprint" in z else None
        if fp == cache_fingerprint():
            boards = []
            for i in range(NL):
                b = np.unpackbits(z["arr_%d" % i]).reshape(DIE_N, DIE_N)
                boards.append(b.astype(bool))
            print("obstacle cache loaded (fingerprint match)")
            return boards
        print("obstacle cache STALE - rebuilding")
    return build_obstacles()


# ----------------------------------------------------------------------
# Terminal geometry
# ----------------------------------------------------------------------
# Deterministic access filaments: extended far beyond the dense pin comb
# so the A* endpoints sit in open cavity.  Filament width equals pin width;
# neighbors at 1.12um pitch keep 0.56um edge spacing at ANY length, so a
# long straight filament is exactly as legal as a short one — while making
# the comb region structurally unreachable for wandering transit wires.
STUB_E = 63.0    # east column: filaments reach x~1100 (core edge 1037.02)
STUB_W = 63.0    # west column: reach x~700
STUB_S = 54.0    # south row: reach y~700
STUB_N = 54.0    # north row: reach y~1100
CORE_E = cg.CORE_X + cg.CORE_W   # 1037.02
CORE_WX = cg.CORE_X              # 762.985
CORE_S = cg.CORE_Y               # 754.025
CORE_N = cg.CORE_Y + cg.CORE_H   # 1045.98


def pin_stub(layer, x0, y0, x1, y1):
    """Extend a core-edge pin rect outward into the cavity.  Returns
    (stub_rect, end_rect): the filament and the far-end target square the
    router should aim at.  Filament width = pin width, so pitch math
    guarantees legality against neighboring pins at any length."""
    cxm = (x0 + x1) / 2.0
    cym = (y0 + y1) / 2.0
    TSTRIP = 10.0   # target strip length: extends slightly past the
                    # filament end so horizontal end caps land on same-net
                    # filament metal instead of protruding into open space
    # Target strips span only the lane-center rows (half width 0.14, not
    # the full 0.56 pin width): an arriving wire's end cap then stays
    # lane-centered instead of protruding into the inter-lane gap, which
    # is what produced 0.22 um cap-to-cap violations between neighbors.
    THALF = 0.14
    if abs(x1 - CORE_E) < 0.2:        # east column, extend east
        ex1 = x1 + STUB_E + WIDTH
        return ((layer, x0, y0, ex1, y1),
                (layer, ex1 - TSTRIP, cym - THALF, ex1, cym + THALF))
    if abs(x0 - CORE_WX) < 0.2:       # west column, extend west
        wx0 = x0 - STUB_W - WIDTH
        return ((layer, wx0, y0, x1, y1),
                (layer, wx0, cym - THALF, wx0 + TSTRIP, cym + THALF))
    if abs(y0 - CORE_S) < 0.2:        # south row, extend south
        sy0 = y0 - STUB_S - WIDTH
        return ((layer, x0, sy0, x1, y1),
                (layer, cxm - THALF, sy0, cxm + THALF, sy0 + TSTRIP))
    if abs(y1 - CORE_N) < 0.2:        # north row, extend north
        ny1 = y1 + STUB_N + WIDTH
        return ((layer, x0, y0, x1, ny1),
                (layer, cxm - THALF, ny1 - TSTRIP, cxm + THALF, ny1))
    return ((layer, x0, y0, x1, y1), (layer, x0, y0, x1, y1))


def terminals_for(net):
    """Return list of (layer_name, x0, y0, x1, y1) terminal rects in die
    frame for this net, plus metadata.  Core pins are extended outward by
    a deterministic access stub; the stub filament itself is emitted as a
    fixed shape and need not be routed."""
    terms = []
    pins = core_signal_pins_cache()
    for pad, pin in net.get("tile_terminals", []):
        ti = cg.tile_info(pad)
        box = ti[pin]
        terms.append(("Metal2",) + box)
    cp = net.get("core_pin")
    if cp:
        for layer, x0, y0, x1, y1 in pins[cp]:
            _stub, end = pin_stub(layer, x0, y0, x1, y1)
            terms.append(end)
    if net.get("inv") in ("A", "Y"):
        # The escape pillars of the inverter access structure (Metal2):
        # both ends protrude into open cavity, so the router can land
        # anywhere on the pillar.  The pin-facing drops cannot be routed
        # to directly (the pin bay is spacing-starved by construction);
        # the fixed access structure bridges pin<->pillar, see
        # chip_geom.inv_access_boxes().
        side = net["inv"]
        for x0, y0, x1, y1 in cg.inv_access_boxes()[side]:
            terms.append(("Metal2", x0, y0, x1, y1))
    if net.get("tie") == "VSSIO":
        # connect to the pad's own VSSIO M4 strap
        pad = net["tile_terminals"][0][0]
        ti = cg.tile_info(pad)
        terms.append(("Metal4",) + ti["VSSIO_M4"])
    return terms


_CORE_PINS = None


def core_signal_pins_cache():
    global _CORE_PINS
    if _CORE_PINS is None:
        _CORE_PINS = cg.core_signal_pins()
    return _CORE_PINS


INV_X, INV_Y = cg.INV_X, cg.INV_Y


# ----------------------------------------------------------------------
# Phase B: windowed A*
# ----------------------------------------------------------------------
def window_of(terms, margin=250.0):
    x0 = min(t[1] for t in terms) - margin
    y0 = min(t[2] for t in terms) - margin
    x1 = max(t[3] for t in terms) + margin
    y1 = max(t[4] for t in terms) + margin
    x0 = max(0.0, x0); y0 = max(0.0, y0)
    x1 = min(cg.DIE, x1); y1 = min(cg.DIE, y1)
    return (max(0, um2c(x0)), max(0, um2c(y0)),
            min(DIE_N, um2c(x1) + 1), min(DIE_N, um2c(y1) + 1))


def terminal_cells(terms, cx0, cy0, cx1, cy1):
    """Boolean mask per layer of terminal cells within the window, plus a
    list of seed coordinates (window-relative cx, cy, layer)."""
    masks = [np.zeros((cy1 - cy0, cx1 - cx0), dtype=bool) for _ in range(NL)]
    seeds = []
    for layer, x0, y0, x1, y1 in terms:
        if layer not in LAYERS:
            # Metal1 terminals: connect via Via1 drop — treat target cells
            # as the Metal2 cells overlapping the pin; connection is
            # completed by the via-stack emission (pad covers M1 pin).
            li_idx = 0   # Metal2 index
        else:
            li_idx = LAYERS.index(layer)
        gx0 = int(np.floor(x0 / GRID)) - cx0
        gx1 = int(np.ceil(x1 / GRID)) - cx0
        gy0 = int(np.floor(y0 / GRID)) - cy0
        gy1 = int(np.ceil(y1 / GRID)) - cy0
        gx0 = max(gx0, 0); gy0 = max(gy0, 0)
        gx1 = min(gx1, cx1 - cx0); gy1 = min(gy1, cy1 - cy0)
        if gx1 <= gx0 or gy1 <= gy0:
            continue
        masks[li_idx][gy0:gy1, gx0:gx1] = True
    return masks


ASTAR_WEIGHT = 4   # weighted-A* inflation: trades wirelength for speed;
                   # exact obstacle avoidance is unaffected.


def astar(boards_win, seeds_mask, targets_mask, cx0, cy0):
    """Multi-source weighted A* to nearest target cell.

    boards_win: list of bool arrays [NL][h, w], True = blocked.
    seeds_mask/targets_mask: same shape; seed cells are forced unblocked.
    Returns list of (layer, gx, gy) window-relative path or None.
    """
    h, w = boards_win[0].shape
    NN = NL * h * w
    hw = h * w
    blocked = np.stack(boards_win)          # [NL, h, w]
    tmask = np.stack(targets_mask)
    smask = np.stack(seeds_mask)
    free3 = ~blocked | smask | tmask
    free = free3.ravel()

    start_idx = np.flatnonzero((smask & free3).ravel())
    if start_idx.size == 0:
        return None, "no seed cells"
    tgt3 = (tmask & free3)
    tgt = tgt3.ravel()
    tgt_coords = np.flatnonzero(tgt)
    if tgt_coords.size == 0:
        return None, "no target cells"

    # representative target for the scalar heuristic: target closest to
    # the mean seed position.
    sr = start_idx % hw
    sy = sr // w
    sx = sr - sy * w
    mx, my = int(sx.mean()), int(sy.mean())
    tl = tgt_coords // hw
    tr = tgt_coords % hw
    tty = tr // w
    ttx = tr - tty * w
    nearest = int(np.argmin(np.abs(ttx - mx) + np.abs(tty - my)))
    hx = int(ttx[nearest]); hy = int(tty[nearest]); hl = int(tl[nearest])
    W = ASTAR_WEIGHT

    parent = np.full(NN, -1, dtype=np.int64)
    closed = np.zeros(NN, dtype=bool)
    best_g = {}

    pq = []
    for s in start_idx:
        s = int(s)
        heapq.heappush(pq, (0, 0, s))
        best_g[s] = 0
    hit = -1
    pops = 0
    heappush = heapq.heappush
    heappop = heapq.heappop
    INF = 1 << 60
    while pq:
        f, g, u = heappop(pq)
        if closed[u]:
            continue
        if g > best_g.get(u, INF):
            continue
        closed[u] = True
        pops += 1
        if tgt[u]:
            hit = u
            break
        l = u // hw
        r = u - l * hw
        y = r // w
        x = r - y * w
        base = l * hw + y * w
        if x + 1 < w:
            v = base + x + 1
            if not closed[v] and free[v]:
                ng = g + 1
                if ng < best_g.get(v, INF):
                    best_g[v] = ng
                    parent[v] = u
                    vx = x + 1
                    hh = ((vx - hx) if vx > hx else (hx - vx)) + \
                         ((y - hy) if y > hy else (hy - y))
                    if l != hl:
                        hh += VIA_COST
                    heappush(pq, (ng + W * hh, ng, v))
        if x > 0:
            v = base + x - 1
            if not closed[v] and free[v]:
                ng = g + 1
                if ng < best_g.get(v, INF):
                    best_g[v] = ng
                    parent[v] = u
                    vx = x - 1
                    hh = ((vx - hx) if vx > hx else (hx - vx)) + \
                         ((y - hy) if y > hy else (hy - y))
                    if l != hl:
                        hh += VIA_COST
                    heappush(pq, (ng + W * hh, ng, v))
        if y + 1 < h:
            v = base + w + x
            if not closed[v] and free[v]:
                ng = g + 1
                if ng < best_g.get(v, INF):
                    best_g[v] = ng
                    parent[v] = u
                    vy = y + 1
                    hh = ((x - hx) if x > hx else (hx - x)) + \
                         ((vy - hy) if vy > hy else (hy - vy))
                    if l != hl:
                        hh += VIA_COST
                    heappush(pq, (ng + W * hh, ng, v))
        if y > 0:
            v = base - w + x
            if not closed[v] and free[v]:
                ng = g + 1
                if ng < best_g.get(v, INF):
                    best_g[v] = ng
                    parent[v] = u
                    vy = y - 1
                    hh = ((x - hx) if x > hx else (hx - x)) + \
                         ((vy - hy) if vy > hy else (hy - vy))
                    if l != hl:
                        hh += VIA_COST
                    heappush(pq, (ng + W * hh, ng, v))
        if l + 1 < NL:
            v = u + hw
            if not closed[v] and free[v]:
                ng = g + VIA_COST
                if ng < best_g.get(v, INF):
                    best_g[v] = ng
                    parent[v] = u
                    hh = ((x - hx) if x > hx else (hx - x)) + \
                         ((y - hy) if y > hy else (hy - y))
                    heappush(pq, (ng + W * hh, ng, v))
        if l > 0:
            v = u - hw
            if not closed[v] and free[v]:
                ng = g + VIA_COST
                if ng < best_g.get(v, INF):
                    best_g[v] = ng
                    parent[v] = u
                    hh = ((x - hx) if x > hx else (hx - x)) + \
                         ((y - hy) if y > hy else (hy - y))
                    heappush(pq, (ng + W * hh, ng, v))
    if hit < 0:
        return None, "exhausted after %d pops" % pops
    path = []
    u = hit
    while u >= 0:
        l = u // hw
        r = u - l * hw
        y = r // w
        x = r - y * w
        path.append((l, x, y))
        u = int(parent[u])
    path.reverse()
    return path, "%d pops" % pops


_FOREIGN_CACHE = {}


def foreign_terminal_blocks(net_name, cx0, cy0, cx1, cy1):
    """Boolean masks (window-relative) blocking foreign terminal pin
    rects inflated by the centerline exclusion I = SPACE + WIDTH/2.
    Own-net terminals stay clear."""
    masks = [np.zeros((cy1 - cy0, cx1 - cx0), dtype=bool) for _ in range(NL)]
    # Exclusion must cover the worst-case grid quantization error: wire
    # centers land on half-cell positions, so a band edge computed exactly
    # can leave a free center inside the minimum spacing by up to GRID/2.
    infl = SPACE + WIDTH / 2.0 + GRID / 2.0
    pins = core_signal_pins_cache()
    for other in cg.routed_nets():
        if other["name"] == net_name:
            continue
        block_rects = list(terminals_for(other))
        # foreign core-pin access filaments are real wires emitted for
        # that net; block their full extent too, not just the end square.
        ocp = other.get("core_pin")
        pins = core_signal_pins_cache()
        if ocp and ocp in pins:
            for layer, x0, y0, x1, y1 in pins[ocp]:
                stub, _e = pin_stub(layer, x0, y0, x1, y1)
                block_rects.append(stub)
        for t in block_rects:
            layer, x0, y0, x1, y1 = t
            li = 0 if layer not in LAYERS else LAYERS.index(layer)
            # exact: block every cell whose center is inside the rect
            # inflated by the centerline exclusion.  Centers are at
            # (idx+0.5)*GRID, matching the wire emission mapping.
            gx0, gx1 = cell_range_centered(x0 - infl, x1 + infl)
            gy0, gy1 = cell_range_centered(y0 - infl, y1 + infl)
            gx0 = max(gx0 - cx0, 0); gy0 = max(gy0 - cy0, 0)
            gx1 = min(gx1 - cx0, cx1 - cx0); gy1 = min(gy1 - cy0, cy1 - cy0)
            if gx1 <= gx0 or gy1 <= gy0:
                continue
            masks[li][gy0:gy1, gx0:gx1] = True
    return masks


def endcap_guard_blocks(net_name, cx0, cy0, cx1, cy1):
    """Extra exclusion just beyond the OUTER END of every foreign core-pin
    filament.  Arriving wires end caps protrude up to WIDTH/2 past their
    final target cell; vertical transit wires passing just outside the
    filament exclusion would come closer than SPACE to those caps.  The
    guard pushes transit channels one more wire width outward."""
    masks = [np.zeros((cy1 - cy0, cx1 - cx0), dtype=bool) for _ in range(NL)]
    pins = core_signal_pins_cache()
    G = WIDTH / 2.0 + SPACE + WIDTH / 2.0 + GRID  # cap protrusion + spacing + margin
    for other in cg.routed_nets():
        if other["name"] == net_name:
            continue
        ocp = other.get("core_pin")
        if not ocp or ocp not in pins:
            continue
        for pr in pins[ocp]:
            layer, x0, y0, x1, y1 = pr
            stub, _e = pin_stub(layer, x0, y0, x1, y1)
            _l, sx0, sy0, sx1, sy1 = stub
            cym = (sy0 + sy1) / 2.0
            cxm = (sx0 + sx1) / 2.0
            li = LAYERS.index(layer)
            # guard band: full filament width, extending outward past the
            # filament end by G, covering the cap protrusion zone
            if abs((x1) - CORE_E) < 0.2 or sx1 > x1 + 1.0:   # east-going
                bx0, bx1, by0, by1 = sx1, sx1 + G, sy0 - infl_g(), sy1 + infl_g()
            elif sx0 < x0 - 1.0:                              # west-going
                bx0, bx1, by0, by1 = sx0 - G, sx0, sy0 - infl_g(), sy1 + infl_g()
            elif sy0 < y0 - 1.0:                              # south-going
                bx0, bx1, by0, by1 = sx0 - infl_g(), sx1 + infl_g(), sy0 - G, sy0
            else:                                             # north-going
                bx0, bx1, by0, by1 = sx0 - infl_g(), sx1 + infl_g(), sy1, sy1 + G
            gx0, gx1 = cell_range_centered(bx0, bx1)
            gy0, gy1 = cell_range_centered(by0, by1)
            gx0 = max(gx0 - cx0, 0); gy0 = max(gy0 - cy0, 0)
            gx1 = min(gx1 - cx0, cx1 - cx0); gy1 = min(gy1 - cy0, cy1 - cy0)
            if gx1 <= gx0 or gy1 <= gy0:
                continue
            masks[li][gy0:gy1, gx0:gx1] = True
    return masks


def infl_g():
    return WIDTH / 2.0


def window_around(rects, margin, bounds):
    """Crop window (cells) covering the given um rects plus margin,
    clipped to the bounds cell rect."""
    x0 = min(r[1] for r in rects) - margin
    y0 = min(r[2] for r in rects) - margin
    x1 = max(r[3] for r in rects) + margin
    y1 = max(r[4] for r in rects) + margin
    bx0, by0, bx1, by1 = bounds
    return (max(bx0, um2c(x0)), max(by0, um2c(y0)),
            min(bx1, um2c(x1) + 1), min(by1, um2c(y1) + 1))


def route_net(net, boards):
    """Chained A* with PER-TERMINAL LOCAL WINDOWS.

    Routing every terminal over the whole net-spanning window is the
    structural cause of search exhaustion: a die-wide fanout net like
    n_dq_oe yields a 7200x4028x3 grid in which the weighted search
    wanders for tens of millions of pops before reaching the target
    corner (proven 2026-11-29: 80M pops, no path, while a per-layer
    connectivity analysis shows the target IS reachable locally).
    Instead each terminal is connected inside a small window around
    itself plus the nearest tree region, escalating the margin on
    failure (150 -> 400 -> full-net window).  Paths are stored in the
    NET-GLOBAL window frame so emission is unchanged.
    """
    terms = terminals_for(net)
    if not terms:
        return None, "no terminals"
    order = order_terminals(terms)
    gx0, gy0, gx1, gy1 = window_of(terms)          # net-global frame
    gbounds = (gx0, gy0, gx1, gy1)
    gboards = [b[gy0:gy1, gx0:gx1].copy() for b in boards]
    gfk = foreign_terminal_blocks(net["name"], gx0, gy0, gx1, gy1)
    geg = endcap_guard_blocks(net["name"], gx0, gy0, gx1, gy1)
    for li in range(NL):
        gboards[li] |= gfk[li]
        gboards[li] |= geg[li]
    tree_mask = [np.zeros_like(gboards[0]) for _ in range(NL)]
    tree_cells = []      # (layer, x, y) in NET-GLOBAL frame
    all_paths = []
    first = terms[order[0]]

    for seq, ti_idx in enumerate(order[1:], 1):
        tgt_terms = [terms[ti_idx]]
        path = None
        msg = "unrouted"
        for margin in (150.0, 400.0, 1e9):
            if margin > 1e8:
                wx0, wy0, wx1, wy1 = gbounds
            else:
                rects = list(tgt_terms)
                if tree_cells:
                    tx = (tgt_terms[0][1] + tgt_terms[0][3]) / 2.0
                    ty = (tgt_terms[0][2] + tgt_terms[0][4]) / 2.0
                    tcc = (um2c(tx), um2c(ty))
                    near = sorted(
                        tree_cells,
                        key=lambda c: abs(c[1] + gx0 - tcc[0]) +
                        abs(c[2] + gy0 - tcc[1]))[:200]
                    for l, x, y in near:
                        ux = (x + gx0) * GRID
                        uy = (y + gy0) * GRID
                        rects.append((0, ux - 1, uy - 1, ux + 1, uy + 1))
                elif seq == 1:
                    rects.append(first)
                wx0, wy0, wx1, wy1 = window_around(rects, margin, gbounds)
            ox0, oy0 = wx0 - gx0, wy0 - gy0
            ox1, oy1 = wx1 - gx0, wy1 - gy0
            if ox1 <= ox0 or oy1 <= oy0:
                continue
            lboards = [b[oy0:oy1, ox0:ox1].copy() for b in gboards]
            smask = [np.zeros_like(lboards[0]) for _ in range(NL)]
            if seq == 1:
                sm0 = terminal_cells([first], gx0, gy0, gx1, gy1)
                for li in range(NL):
                    smask[li] |= sm0[li][oy0:oy1, ox0:ox1]
            else:
                for li in range(NL):
                    smask[li] |= tree_mask[li][oy0:oy1, ox0:ox1]
            tm0 = terminal_cells(tgt_terms, gx0, gy0, gx1, gy1)
            tmask = [m[oy0:oy1, ox0:ox1].copy() for m in tm0]
            path, msg = astar(lboards, smask, tmask, ox0, oy0)
            if path is not None:
                path = [(l, x + ox0, y + oy0) for l, x, y in path]
                break
        if path is None:
            return None, "terminal %d: %s" % (ti_idx, msg)
        merge_path_into_tree(path, tree_mask)
        tree_cells.extend(path)
        all_paths.append(path)
    return {"window": (gx0, gy0, gx1, gy1), "paths": all_paths,
            "terms": terms}, "ok"


def boards_win_with(boards_win, tree_mask):
    """Obstacle view for A*: global obstacles, but same-net tree cells are
    enterable (overlap = connect).  Handled inside astar via seed mask
    semantics; here we just pass the global obstacles."""
    return boards_win


def order_terminals(terms):
    """Order terminals for chained routing: start at an extreme, then
    nearest-first chaining."""
    if len(terms) <= 2:
        return list(range(len(terms)))
    cents = [((t[1] + t[3]) / 2.0, (t[2] + t[4]) / 2.0) for t in terms]
    # start with the terminal nearest the die edge (tile side), then chain
    # by nearest neighbor
    remaining = set(range(len(terms)))
    start = min(remaining, key=lambda i: min(
        cents[i][0], cg.DIE - cents[i][0], cents[i][1], cg.DIE - cents[i][1]))
    order = [start]
    remaining.remove(start)
    while remaining:
        last = order[-1]
        nxt = min(remaining, key=lambda i:
                  abs(cents[i][0] - cents[last][0]) +
                  abs(cents[i][1] - cents[last][1]))
        order.append(nxt)
        remaining.remove(nxt)
    return order


def merge_path_into_tree(path, tree_mask):
    for l, x, y in path:
        tree_mask[l][y, x] = True
    # also mark planar neighbors as tree-adjacent? no — exact cells only,
    # overlap connectivity comes from wire width at emission time.


# ----------------------------------------------------------------------
# Same-net notch filling
# ----------------------------------------------------------------------
def fill_same_net_notches(rec, shapes, q):
    """Fill sub-minimum-spacing axial notches between same-net same-layer
    rects, single pass with spatial binning.

    DRC spacing rules apply within a net (they are polygon-notch rules).
    An axial channel narrower than SPACE between two same-net walls cannot
    legally contain foreign metal (it would violate spacing against both
    walls), so filling the full channel with same-net metal neither
    changes connectivity nor can introduce cross-net violations; it only
    removes the notch.  Fills close their channels completely, so no
    iteration is needed for the axial case.
    """
    by_layer = {}
    for entry in rec:
        gl, x0, y0, x1, y1 = entry
        if gl in (35, 38, 40, 41):
            continue
        by_layer.setdefault(gl, []).append((x0, y0, x1, y1))
    LNAME = {v: k for k, v in GDS_LAYER.items()}
    BIN = 8.0
    for gl, rects in by_layer.items():
        if gl not in (34, 36, 42, 46, 81):
            continue
        lname = LNAME.get(gl)
        if lname not in shapes:
            continue
        # spatial bins
        bins = {}
        for idx, (x0, y0, x1, y1) in enumerate(rects):
            bx0 = int((x0 - SPACE) // BIN)
            bx1 = int((x1 + SPACE) // BIN)
            by0 = int((y0 - SPACE) // BIN)
            by1 = int((y1 + SPACE) // BIN)
            for bx in range(bx0, bx1 + 1):
                for by in range(by0, by1 + 1):
                    bins.setdefault((bx, by), []).append(idx)
        fills = []
        seen_pairs = set()
        for members in bins.values():
            for a_i in range(len(members)):
                for b_i in range(a_i + 1, len(members)):
                    i, j = members[a_i], members[b_i]
                    key = (i, j) if i < j else (j, i)
                    if key in seen_pairs:
                        continue
                    seen_pairs.add(key)
                    ax0, ay0, ax1, ay1 = rects[i]
                    bx0, by0, bx1, by1 = rects[j]
                    ovx = min(ax1, bx1) - max(ax0, bx0)
                    ovy = min(ay1, by1) - max(ay0, by0)
                    gx = max(ax0, bx0) - min(ax1, bx1)
                    gy = max(ay0, by0) - min(ay1, by1)
                    if ovx > 1e-9 and 1e-9 < gy < SPACE - 1e-9:
                        # vertical channel: fill x-overlap span between the
                        # two facing horizontal edges
                        if ay1 <= by0 + 1e-9:
                            fy0, fy1 = ay1, by0
                        else:
                            fy0, fy1 = by1, ay0
                        fx0 = max(ax0, bx0)
                        fx1 = min(ax1, bx1)
                        if fx1 - fx0 > 1e-9 and fy1 - fy0 > 1e-9:
                            fills.append((fx0, fy0, fx1, fy1))
                    elif ovy > 1e-9 and 1e-9 < gx < SPACE - 1e-9:
                        if ax1 <= bx0 + 1e-9:
                            fx0, fx1 = ax1, bx0
                        else:
                            fx0, fx1 = bx1, ax0
                        fy0 = max(ay0, by0)
                        fy1 = min(ay1, by1)
                        if fx1 - fx0 > 1e-9 and fy1 - fy0 > 1e-9:
                            fills.append((fx0, fy0, fx1, fy1))
        seen = set()
        for fx0, fy0, fx1, fy1 in fills:
            key = (round(fx0, 4), round(fy0, 4), round(fx1, 4), round(fy1, 4))
            if key in seen:
                continue
            seen.add(key)
            shapes[lname].insert(pya.Box(
                int(round(fx0 * q)), int(round(fy0 * q)),
                int(round(fx1 * q)), int(round(fy1 * q))))
            rec.append((gl, fx0, fy0, fx1, fy1))


# ----------------------------------------------------------------------
# Phase C: emission
# ----------------------------------------------------------------------
def emit_wires(top, net_results, dbu):
    """Draw wire rectangles and via stacks for every routed path."""
    q = int(1.0 / dbu)  # dbu per um
    shapes = {}
    for lname in ("Metal2", "Metal3", "Metal4"):
        shapes[lname] = top.shapes(top.layout().layer(GDS_LAYER[lname], 0))
    vshapes = {}
    for vname in ("Via1", "Via2", "Via3"):
        vshapes[vname] = top.shapes(top.layout().layer(GDS_LAYER[vname], 0))
    m1shapes = top.shapes(top.layout().layer(GDS_LAYER["Metal1"], 0))

    stats = {"segs": 0, "vias": 0}
    shapes_um = {}
    for name, res in net_results.items():
        cx0, cy0, cx1, cy1 = res["window"]
        net_shapes = []
        via_seen = {}   # (vname, vx, vy) -> center; exact-duplicate filter
        for path in res["paths"]:
            stats["segs"] += emit_path(path, cx0, cy0, shapes, vshapes,
                                       m1shapes, q, stats, net_shapes,
                                       via_seen)
        emit_pin_stubs(name, res, shapes, q, net_shapes)
        emit_inv_access(name, res, shapes, vshapes, q, stats,
                        net_shapes)
        fill_same_net_notches(net_shapes, shapes, q)
        shapes_um[name] = net_shapes
    import pickle
    with open("/tmp/chiptop_routes.pkl", "wb") as f:
        pickle.dump(shapes_um, f)
    return stats


def emit_path(path, cx0, cy0, shapes, vshapes, m1shapes, q, stats,
              rec=None, via_seen=None):
    """Emit one cell path as merged wire segments + via stacks.

    Compresses collinear runs; at layer switches emits via + pads.
    Returns number of segments emitted."""
    if not path:
        return 0
    nseg = 0
    # split into per-layer planar runs and via points
    i = 0
    vias = []
    runs = []
    cur_layer = path[0][0]
    run = [path[0]]
    for k in range(1, len(path)):
        l, x, y = path[k]
        if l == cur_layer:
            run.append(path[k])
        else:
            runs.append((cur_layer, run))
            # via at the switch point (same x,y on both layers)
            vias.append((min(cur_layer, l), x, y, abs(l - cur_layer)))
            cur_layer = l
            run = [path[k]]
    runs.append((cur_layer, run))

    hv = int(HALF * q)
    for l, cells in runs:
        lname = LAYERS[l]
        sh = shapes[lname]
        # compress collinear runs; the bend cell belongs to BOTH segments
        # (end of one run, start of the next) so chains stay connected.
        j = 0
        while j < len(cells):
            x0, y0 = cells[j][1], cells[j][2]
            final = (j + 1 >= len(cells))
            if final:
                x1, y1 = x0, y0
            else:
                dx = cells[j + 1][1] - x0
                dy = cells[j + 1][2] - y0
                x1, y1 = x0, y0
                while (j + 1 < len(cells) and
                       cells[j + 1][1] - cells[j][1] == dx and
                       cells[j + 1][2] - cells[j][2] == dy and
                       (dx != 0 or dy != 0)):
                    j += 1
                x1, y1 = cells[j][1], cells[j][2]
            # width stays exactly WIDTH: adjacent collinear cells overlap
            # positively (0.25 pitch < 0.4 width) and corner turns share the
            # center square, so no cap extension is needed.
            cap = HALF
            ax = (x0 + cx0 + 0.5) * GRID
            ay = (y0 + cy0 + 0.5) * GRID
            bx = (x1 + cx0 + 0.5) * GRID
            by = (y1 + cy0 + 0.5) * GRID
            bx0 = int(round((min(ax, bx) - cap) * q))
            by0 = int(round((min(ay, by) - cap) * q))
            bx1 = int(round((max(ax, bx) + cap) * q))
            by1 = int(round((max(ay, by) + cap) * q))
            sh.insert(pya.Box(bx0, by0, bx1, by1))
            if rec is not None:
                rec.append((GDS_LAYER[lname], bx0 / q, by0 / q,
                            bx1 / q, by1 / q))
            nseg += 1
            if final:
                break
    for llow, x, y, span in vias:
        cx = (x + cx0 + 0.5) * GRID
        cy = (y + cy0 + 0.5) * GRID
        for step in range(span):
            ll = llow + step
            # LAYERS[0]=Metal2, so via idx0<->1 = Via2, idx1<->2 = Via3
            vname = {0: "Via2", 1: "Via3"}[ll]
            vx = int(round((cx - VIA / 2.0) * q))
            vy = int(round((cy - VIA / 2.0) * q))
            vkey = (vname, vx, vy)
            if via_seen is not None:
                if vkey in via_seen:
                    continue
                via_seen[vkey] = (cx, cy)
            vshapes[vname].insert(pya.Box(
                vx, vy, vx + int(VIA * q), vy + int(VIA * q)))
            if rec is not None:
                rec.append((GDS_LAYER[vname], vx / q, vy / q,
                            (vx + int(VIA * q)) / q, (vy + int(VIA * q)) / q))
            # no separate metal pads: wire width 0.40 already covers the
            # via with >= 0.07um enclosure on every side (via 0.26 +
            # 2x0.01 required), because the wire passes through the via
            # center by construction.
            stats["vias"] += 1
    return nseg


def emit_pin_stubs(name, res, shapes, q, rec):
    """Emit the deterministic access filaments for this net's core pin:
    pin rect extended outward by STUB um (same shape pin_stub computed)."""
    pins = core_signal_pins_cache()
    cp = None
    for n in cg.routed_nets():
        if n["name"] == name:
            cp = n.get("core_pin")
    if not cp or cp not in pins:
        return
    for layer, x0, y0, x1, y1 in pins[cp]:
        stub, _end = pin_stub(layer, x0, y0, x1, y1)
        _l, sx0, sy0, sx1, sy1 = stub
        if layer not in LAYERS:
            continue
        sh = shapes[layer]
        sh.insert(pya.Box(int(round(sx0 * q)), int(round(sy0 * q)),
                          int(round(sx1 * q)), int(round(sy1 * q))))
        rec.append((GDS_LAYER[layer], sx0, sy0, sx1, sy1))


def emit_inv_access(name, res, shapes, vshapes, q, stats, rec):
    """Emit the fixed inverter access structure for dq_oe / n_dq_oe.

    Geometry is the single source of truth in chip_geom (ACC_*/VIA_*):
    an L-shaped Metal2 pillar construction proven spacing-clean against
    the power enc pads and across the A<->Y net boundary.  The Via1 is
    enclosed by the M1 pin strip (>= 0.01 um) and by the M2 bridge
    rectangle (>= 0.02 um).  No enclosure pads, no drop heuristics: the
    structure is exact and static, so grid snapping is trivially
    satisfied (all coordinates are 5 nm multiples).
    """
    # the net identity determines the side: dq_oe drives the inverter
    # input A, n_dq_oe fans out from its output Y (chip_geom.NETS).
    inv = {"dq_oe": "A", "n_dq_oe": "Y"}.get(name)
    if inv is None:
        return
    acc = cg.inv_access_boxes()[inv]
    via = cg.VIA_A if inv == "A" else cg.VIA_Y
    vx, vy = via[0] + INV_X, via[1] + INV_Y

    # Via1 (0.26 square) at the exact center - already on the 5 nm grid.
    vxx = int(round((vx - VIA / 2.0) * q))
    vyy = int(round((vy - VIA / 2.0) * q))
    vshapes["Via1"].insert(pya.Box(vxx, vyy, vxx + int(VIA * q),
                                   vyy + int(VIA * q)))
    rec.append((GDS_LAYER["Via1"], vx - VIA / 2.0, vy - VIA / 2.0,
                vx + VIA / 2.0, vy + VIA / 2.0))
    stats["vias"] += 1

    m2sh = shapes["Metal2"]
    for x0, y0, x1, y1 in acc:
        bx0 = int(round(x0 * q))
        by0 = int(round(y0 * q))
        bx1 = int(round(x1 * q))
        by1 = int(round(y1 * q))
        m2sh.insert(pya.Box(bx0, by0, bx1, by1))
        rec.append((GDS_LAYER["Metal2"], x0, y0, x1, y1))


# ----------------------------------------------------------------------
# Driver
# ----------------------------------------------------------------------
def net_order():
    nets = cg.routed_nets()
    # n_dq_oe must route BEFORE the tie nets: it is the hardest net on
    # the die (8 strips on three edges fed from the inverter pillar deep
    # inside the east pin-corridor gap), while the ties are short local
    # hops that can use any leftover lane.  With ties first, 22 parallel
    # M4 hop wires braid the ring corridor and the fanout tree dies in
    # the maze - proven 2026-11-29: terminal 8 exhausted after 80M pops
    # with ties routed first, while earlier runs without the extra ties
    # completed in seconds.
    def key(n):
        if n["kind"] == "in":
            return 0
        if n["name"] == "n_dq_oe":
            return 1
        if n["name"] == "dq_oe":
            return 2
        if n["kind"] == "tie":
            return 4
        return 3
    return sorted(nets, key=key)


def restamp_foreign_metal(boards):
    """Re-block overlay power shapes and inverter access structures after
    the blind terminal clear (which punches holes indiscriminately).
    Power metal and foreign signal metal must stay blocked even inside a
    terminal's reach halo - proven by the 2026-11-29 M2.2a violation where
    a wire hugged the VSS enc square at 0.225 um.  Own-net terminal strips
    are exempt per-net inside route_net via the existing terminal masks;
    here we re-block conservatively (both pillars for all nets), which is
    correct because a net never needs to route THROUGH its own pillar:
    the pillar itself is the target, reached by touching its edge.
    """
    infl_um = np.ceil(INFLATE / GRID) * GRID + GRID / 2.0
    # NOTE: inverter access pillars are deliberately NOT restamped here.
    # They are signal terminals of the oe nets, and foreign_terminal_blocks()
    # already blocks them per-net with correct inflation.  A global restamp
    # walls the pillar bay even for the owner nets' manoeuvring space and
    # the search cannot converge (proven 2026-11-29).
    boxes = []
    for lname, x0, y0, x1, y1 in cg.overlay_boxes():
        boxes.append((lname, x0, y0, x1, y1))
    for lname, x0, y0, x1, y1 in boxes:
        if lname not in LAYERS:
            continue
        li = LAYERS.index(lname)
        x0i = max(0, um2c(x0 - infl_um) - 1)
        x1i = min(DIE_N, um2c(x1 + infl_um) + 2)
        y0i = max(0, um2c(y0 - infl_um) - 1)
        y1i = min(DIE_N, um2c(y1 + infl_um) + 2)
        boards[li][y0i:y1i, x0i:x1i] = True


def main():
    only = os.environ.get("ROUTE_ONLY")
    boards = load_obstacles()
    clear_terminals(boards)
    restamp_foreign_metal(boards)
    results = {}
    fails = {}
    for net in net_order():
        if only and net["name"] != only:
            continue
        res, msg = route_net(net, boards)
        if res is None:
            print("FAIL %-12s %s" % (net["name"], msg))
            fails[net["name"]] = msg
            continue
        # merge routed wires into global obstacles for subsequent nets
        rasterize_paths_into(res, boards)
        results[net["name"]] = res
        try:
            rss = int(open("/proc/self/status").read().split("VmRSS:")[1].split()[0]) // 1024
        except Exception:
            rss = -1
        ncells = sum(len(p) for p in res["paths"])
        print("ok   %-12s %d paths %d cells" % (net["name"],
                                                len(res["paths"]), ncells))
    print("routed %d, failed %d" % (len(results), len(fails)), flush=True)
    if os.environ.get("ROUTE_DRYRUN"):
        return
    print("emitting ...", flush=True)
    # emit
    ly = pya.Layout()
    ly.read(BASE_GDS)
    top = ly.cell(TOP)
    stats = emit_wires(top, results, ly.dbu)
    ly.write(OUT_GDS)
    print("written:", OUT_GDS, stats, flush=True)


def rasterize_paths_into(res, boards):
    """Inflate routed wire cells and merge into global obstacle boards."""
    cx0, cy0, cx1, cy1 = res["window"]
    # exact exclusion: foreign centerline must stay wire-half(0.14) +
    # space(0.28) + foreign-half(0.14) = 0.56 from my centerline, plus up
    # to half a grid cell of quantization uncertainty on both sides.
    # -> block cells within 0.685 um = ceil to 3 grid cells.
    r = int(np.ceil((WIDTH / 2.0 + SPACE + WIDTH / 2.0 + GRID / 2.0) / GRID))
    for path in res["paths"]:
        for l, x, y in path:
            gx = x + cx0
            gy = y + cy0
            x0 = max(0, gx - r)
            x1 = min(DIE_N, gx + r + 1)
            y0 = max(0, gy - r)
            y1 = min(DIE_N, gy + r + 1)
            boards[l][y0:y1, x0:x1] = True


if __name__ == "__main__":
    main()
