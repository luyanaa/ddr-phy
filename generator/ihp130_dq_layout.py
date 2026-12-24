# SPDX-License-Identifier: Apache-2.0
"""Build the SG13G2 DQ macro and its device-level LVS reference.

Run with KLayout's Python (pya). Geometry coordinates are integer nm; the
SG13G2 drawing grid is 5 nm. M1 is local device metal, M2 collects the
fingers, M3 escapes each terminal to its row's M4 channel, and M5 joins rows.
"""

import json
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import median

import pya

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from ihp130_dq_devices import build_devices

TOP = os.environ.get("IHP_TOP", "ihp130_sstl2_dq")
BASENAME = os.environ.get("IHP_BASENAME", "sstl2_dq")
SCHEMATIC = Path(os.environ.get(
    "IHP_DQ_SCHEMATIC",
    HERE.parent / "sch/pads/ihp130/sstl2_dq.spice",
)).resolve()
SCHEMATIC_PORTS = None
PORTS = None
PORT_EDGE_TOP = {"PAD", "VSSIO", "VDDIO"}
DRIVE_NETS = {"DRIVER", "PAD", "VDDIO", "VSSIO"}
HEAVY_NETS = {"DRIVER", "VDDIO", "VSSIO"}
DRIVE_ROWS = {"XDRVH", "XESDHI"}
RX_LOCAL = {"RX_LEVEL", "SENSE", "MIRROR", "DEC_B"}
WIDE_RISER = 1260
VIA_PITCH = 430
METAL = {1: 8, 2: 10, 3: 30, 4: 50, 5: 67, 6: 126, 7: 134}
VIA = {1: 19, 2: 29, 3: 49, 4: 66, 5: 125, 6: 133}
# Output-current nets in the driver row collect through a TopMetal1 overlay:
# M4 channel + via4 array + M5 pad + TopVia1 array + TM1 strap. TM1 is
# 18 mOhm/sq against 88 mOhm/sq on M1-M5, and TopVia1 carries far less
# resistance per square than the thin-metal vias.
TM1_NETS = {"DRIVER", "PAD"}
TM1_WIDTH = 2200
TV1_PITCH = 840
# Vertical trunks overlay in TopMetal2: orthogonal to the horizontal TM1
# channel straps, so crossings never short. M5 reaches TM2 through stacked
# TV1 + TM1 transition pad + TV2 stitches.
TM2_NETS = {"PAD", "VDDIO", "VSSIO"}
TM2_WIDTH = 2400
TV2_PITCH = 1960
TERMINALS = {
    **{f"sg13_{oxide}_{pol}mos": ("D", "G", "S", "B")
       for oxide in ("hv", "lv") for pol in ("n", "p")},
    "rhigh": ("R1", "R2", "B"),
    "rppd": ("R1", "R2", "B"),
    "diodevdd_2kv": ("VDD", "PAD", "VSS"),
    "diodevss_2kv": ("VDD", "PAD", "VSS"),
}
# Circuit-aware placement: keep the differential devices and the last
# predrivers beside their loads. Every instance must belong to one row.
ROWS = (
    ("XRDOWN", "XDOWN", "XRXB0", "XRXB1"),      # RX logic level shift (DQ only)
    ("XRBIAS", "XBIAS", "XTAIL", "XRP", "XRR", "XLP", "XLR", "XDET"),  # RX front end
    ("XDATA", "XOE"),                           # core-to-IO level shifters
    ("XUP", "XDN", "XGUARD", "XEN"),            # predriver gating
    ("XPPRE", "XPG", "XNG"),                    # output-stage gates
    ("XDRVH", "XDRVL"),                         # output driver (XRDRIVER moved to ESD row)
    ("XESDHI", "XESDLO", "XRDRIVER", "XCLAMP"), # PDK pad diodes + series R + rail clamp
)


@dataclass(frozen=True)
class Instance:
    path: tuple[str, ...]
    key: tuple[str, float, float, int]
    nets: tuple[str, ...]


def fields(tokens):
    args = []
    params = {}
    for tok in tokens:
        if "=" in tok:
            key, val = tok.split("=", 1)
            params[key.lower()] = val.lower()
        elif tok.lower() != "params:":
            args.append(tok)
    return args, params


def microns(text):
    match = re.fullmatch(r"(\d+(?:\.\d*)?|\.\d+)([un])", text)
    if not match:
        raise ValueError(f"expected a dimension with a u/n suffix, got {text!r}")
    return float(match[1]) / (1000 if match[2] == "n" else 1)


def instances():
    circuits = {}
    active = None
    for line in SCHEMATIC.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("*"):
            continue
        tokens = line.split()
        if tokens[0].lower() == ".subckt":
            pins, params = fields(tokens[2:])
            active = []
            circuits[tokens[1].lower()] = (pins, params, active)
        elif tokens[0].lower() == ".ends" and active is not None:
            active = None
        elif active is not None and tokens[0].upper().startswith("X"):
            args, params = fields(tokens[1:])
            active.append((tokens[0], args[:-1], args[-1].lower(), params))
        else:
            raise ValueError(f"unsupported schematic record: {line!r}")

    def expand(model, path, nets, overrides):
        pins, defaults, calls = circuits[model]
        if len(pins) != len(nets) or not overrides.keys() <= defaults.keys():
            raise ValueError(f"wrong subcircuit pins/parameters at {path}")
        mapped = dict(zip(pins, nets))
        defaults = defaults | overrides
        for name, nodes, called, raw in calls:
            here = (*path, name)
            args = tuple(mapped.get(n, "_".join((*path, n))) for n in nodes)
            params = {p: defaults[v[1:-1]] if v.startswith("{") else v for p, v in raw.items()}
            if called in circuits:
                yield from expand(called, here, args, params)
            else:
                if len(args) != len(TERMINALS[called]) or params.keys() - {"w", "l", "ng"}:
                    raise ValueError(f"wrong device pins/parameters at {here}")
                key = (called, microns(params["w"]), microns(params["l"]), int(params.get("ng", "1"))) \
                    if params else (called, 0., 0., 1)
                yield Instance(here, key, args)

    global SCHEMATIC_PORTS, PORTS
    SCHEMATIC_PORTS = circuits[TOP][0]
    if not {"OUT", "OE", "PAD", "PU_OK", "VDD", "VSS", "VDDIO", "VSSIO"} <= set(SCHEMATIC_PORTS):
        raise ValueError(f"{TOP} schematic is missing the common pad contract: {SCHEMATIC_PORTS}")
    PORTS = [p for p in SCHEMATIC_PORTS if p != "VSS"]
    # The original fixture connects VSS and VSSIO together. Expose their
    # actual common substrate return, not two implicitly shorted LVS pins.
    return list(expand(TOP, (), ["VSSIO" if p == "VSS" else p for p in SCHEMATIC_PORTS], {}))


def physical_fingers(devices):
    """Split fractional finger widths without changing total channel width."""
    for dev in devices:
        model, width, length, fingers = dev.key
        if not model.endswith("mos"):
            yield dev
            continue
        # Magic draws a centered channel: both edges are on the 5 nm grid.
        slots, remainder = divmod(round(width * 100), fingers)
        if not remainder:
            yield dev
            continue
        groups = ((slots, fingers - remainder), (slots + 1, remainder))
        for i, (finger_width, count) in enumerate(groups):
            yield Instance((*dev.path, f"grid{i}"),
                           (model, finger_width * count / 100, length, count),
                           dev.nets)


def bank_devices(devices, max_fingers=30):
    """Split a wide MOS into parallel banks before physical placement.

    The schematic keeps one W/L device; the layout uses 2-3 banks so each
    gate/source/drain has its own local pickup. KLayout LVS combines the
    parallel banks back to the schematic device.
    """
    for dev in devices:
        model, width, length, fingers = dev.key
        if not model.endswith("mos") or fingers <= max_fingers:
            yield dev
            continue
        banks = (fingers + max_fingers - 1) // max_fingers
        base, remainder = divmod(fingers, banks)
        for i in range(banks):
            n = base + (1 if i < remainder else 0)
            yield Instance((*dev.path, f"bank{i}"),
                           (model, width * n / fingers, length, n),
                           dev.nets)


def cdl_reference(devices):
    text = [f"* {TOP} schematic flattened to SG13G2 LVS device syntax.",
            "* VSS and VSSIO share the physical VSSIO port.",
            f".SUBCKT {TOP} {' '.join(PORTS)}"]
    for dev in devices:
        model, width, length, _ = dev.key
        if model.endswith("mos"):
            kind, opts = "M", f"W={width:g}u L={length:g}u"
        elif model.startswith("diode"):
            kind, opts = "D", "m=1"
        else:
            kind, opts = "R", f"w={width:g}u l={length:g}u m=1"
        text.append(f"{kind}{'_'.join(dev.path)} {' '.join(dev.nets)} {model} {opts}")
    return "\n".join([*text, f".ENDS {TOP}", ""])


def grid(n):
    return 5 * round(n / 5)


def wide(net):
    return {"VSSIO": 2800, "VDDIO": 2200, "VDD": 1200, "PAD": 1200, "DRIVER": 1800,
            "PG": 900, "NG": 900, "P_B": 600, "N_B": 600, "P1": 520, "EN": 520}.get(net, 520)


def channel_width(net, drive_row):
    if drive_row and net in HEAVY_NETS:
        return 1960
    if drive_row and net == "PAD":
        return 1200
    return min(1100, wide(net))


class Drawing:
    def __init__(self, layout, top):
        self.layout, self.top = layout, top
        self.rc_labels = {}

    def box(self, number, x0, y0, x1, y1, dtype=0):
        self.top.shapes(self.layout.layer(number, dtype)).insert(pya.Box(x0, y0, x1, y1))

    def wire(self, metal, x0, y0, x1, y1, width, min_length=0):
        assert x0 == x1 or y0 == y1, "non-Manhattan route"
        r = width // 2
        xa, xb = sorted((x0, x1))
        ya, yb = sorted((y0, y1))
        if ya == yb:
            stretch = max(0, (min_length - (xb - xa) - width + 9) // 10 * 5)
            xa, xb = xa - stretch, xb + stretch
        self.box(METAL[metal], xa - r, ya - r, xb + r, yb + r)

    def cut(self, metal, x, y):
        self.box(VIA[metal], x - 95, y - 95, x + 95, y + 95)

    def cut_array(self, metal, x, y, columns, rows):
        for c in range(columns):
            for r in range(rows):
                self.cut(metal, x + (2*c - columns + 1) * VIA_PITCH // 2,
                         y + (2*r - rows + 1) * VIA_PITCH // 2)

    def tv1_array(self, x, y, columns, rows):
        """TopVia1 is a fixed 420 nm square at 840 nm minimum pitch, and the
        surrounding TopMetal1 must enclose it by 420 nm on every side."""
        r = 210
        for c in range(columns):
            for rr in range(rows):
                cx = x + (2*c - columns + 1) * TV1_PITCH // 2
                cy = y + (2*rr - rows + 1) * TV1_PITCH // 2
                self.box(VIA[5], cx - r, cy - r, cx + r, cy + r)

    def tv2_array(self, x, y, columns, rows):
        """TopVia2 is a fixed 900 nm square at 1960 nm minimum pitch, with
        500 nm enclosure in both TopMetal layers."""
        r = 450
        for c in range(columns):
            for rr in range(rows):
                cx = x + (2*c - columns + 1) * TV2_PITCH // 2
                cy = y + (2*rr - rows + 1) * TV2_PITCH // 2
                self.box(VIA[6], cx - r, cy - r, cx + r, cy + r)

    def probe(self, net, metal, x, y):
        if net in self.rc_labels:
            raise ValueError(f"duplicate RC probe {net}")
        self.rc_labels[net] = (x, y, metal)

    def pin(self, net, x, y, width):
        layer = METAL[5]
        r = width // 2
        self.wire(5, x, y, x, y, width)
        self.box(layer, x - r, y - r, x + r, y + r, 2)
        self.top.shapes(self.layout.layer(layer, 25)).insert(pya.Text(net, pya.Trans(x, y)))

    def guard(self, left, bottom, right, top, ground_x):
        # Continuous contacted p+ outside the device wells. No connection is
        # inferred from its name; the ground drop is real at both ends.
        for layer, width in ((1, 800), (14, 1400), (8, 960)):
            r = width // 2
            self.box(layer, left - r, bottom - r, right + r, bottom + r)
            self.box(layer, left - r, top - r, right + r, top + r)
            self.box(layer, left - r, bottom - r, left + r, top + r)
            self.box(layer, right - r, bottom - r, right + r, top + r)
        for x in range(left + 500, right - 499, 500):
            for y in (bottom, top):
                self.box(6, x - 80, y - 80, x + 80, y + 80)
        for y in range(bottom + 500, top - 499, 500):
            for x in (left, right):
                self.box(6, x - 80, y - 80, x + 80, y + 80)
        for y in (bottom, top):
            for m in range(1, 5):
                for dx in (-430, 0, 430):
                    self.cut(m, ground_x + dx, y)
                self.wire(m + 1, ground_x - 430, y, ground_x + 430, y, 430)


def pick(pins, x):
    return min(pins, key=lambda p: (abs(p[1] - x), p[1], p[2]))


def lift(drawing, pin, x_out):
    level, x, y = pin
    if level == 1:
        drawing.cut(1, x, y)
    drawing.wire(2, x, y, x_out, y, 300, min_length=500)
    drawing.cut(2, x_out, y)
    return x_out, y, 380


def lift_driver_resistor(drawing, pins, center):
    """Collect current along each native M1 terminal with multiple cuts."""
    access = {}
    for term, direction in (("R1", -1), ("R2", 1)):
        _, x, y = pins[term][0]
        x_out = center + direction * 2350
        # The compact resistor has closely spaced terminals in Y. Parallel
        # pickups are along X and the broad landing opens only on its side.
        pickup = x + direction * 1360
        drawing.wire(2, pickup, y, x_out, y, 380)
        drawing.cut_array(1, pickup, y, 5, 1)
        drawing.wire(2, x_out, y, x_out + direction * VIA_PITCH, y, 860)
        drawing.cut_array(2, x_out, y, 2, 2)
        # XRDRIVER now sits in the tall ESD row; a 3.0 um M3 riser keeps
        # the output series path from degrading past the 13 ohm target.
        access[term] = x_out, y, 2300
    access["B"] = lift(drawing, pins["B"][0], center + 710)
    return access


def device_access(drawing, dev, shape, dx, dy):
    model = dev.key[0]
    pins = {t: tuple((m, x + dx, y + dy) for m, x, y in ps) for t, ps in shape.ports.items()}
    center = grid(dx + shape.cell.bbox().center().x)
    if model.endswith("mos"):
        heavy = dev.path[0] in ("XDRVH", "XDRVL") or "XCLAMPN" in dev.path
        pitch = 1440 if heavy else 700
        slot = {t: center + int(i * pitch) for t, i in zip(("B", "D", "G", "S"), (-1.5, -.5, .5, 1.5))}
        # The PDK M2 rail has small jogs around via enclosures. Extend
        # the whole rail to the pickup, not a narrow tongue into a jog.
        m2 = drawing.layout.layer(METAL[2], 0)
        rails = tuple(pya.Region(shape.cell.begin_shapes_rec(m2)).merged().each())
        access = {}
        for term in ("G", "B"):
            x_out = slot[term]
            _, x, y = pick(pins[term], x_out)
            pt = pya.Point(x - dx, y - dy)
            b = next(r.bbox() for r in rails if r.inside(pt)).moved(dx, dy)
            if heavy and term == "G":
                # Keep the gate pickup inside the S/D rail gap, but spread
                # it along X and use three vias plus a 700 nm M3 riser.
                # A full-width M2 gate bus violates M2.b against the 1.44 um
                # source/drain rails; this is the DRC-clean compromise.
                drawing.box(METAL[2], min(b.left, x_out - 500), min(b.bottom, y - 150),
                            max(b.right, x_out + 500), max(b.top, y + 150))
                drawing.cut_array(2, x_out, y, 3, 1)
                access[term] = x_out, y, 700
            else:
                drawing.box(METAL[2], min(b.left, x_out - 150), min(b.bottom, y - 150),
                            max(b.right, x_out + 150), max(b.top, y + 150))
                drawing.cut(2, x_out, y)
                access[term] = x_out, y, 380
        for t, direction in (("D", 1), ("S", -1)):
            width, riser = (1440, WIDE_RISER) if heavy else (300, 380)
            y = pins[t][0][2] + direction * (1080 if heavy else 300)
            lo = min(slot[t], *(p[1] for p in pins[t]))
            hi = max(slot[t], *(p[1] for p in pins[t]))
            drawing.wire(2, lo, y, hi, y, width, min_length=500)
            for level, x, _ in pins[t]:
                if level != 1:
                    raise ValueError(f"expected M1 diffusion pickup on {dev.path}")
                for offset in ((-510, 0, 510) if heavy else (0,)):
                    drawing.cut(1, x, y + offset)
            drawing.cut_array(2, slot[t], y, 3 if heavy else 1, 3 if heavy else 1)
            access[t] = slot[t], y, riser
        return access
    if model.startswith("diode"):
        tag = "DH" if model == "diodevdd_2kv" else "DL"
        # Low-resistance ESD risers: upper diode terminals have >=4.29 um
        # pitch (3.0 um riser), lower diode terminals 2.435 um (2.0 um riser).
        riser = 3000 if model == "diodevdd_2kv" else 2000
        access = {}
        for term, net in zip(TERMINALS[model], dev.nets):
            level, x, y = pins[term][0]
            drawing.probe(f"{tag}_{net}", level, x, y)
            if level == 1:
                drawing.cut(1, x, y)
            # Lower one single via2 (9 ohm) into a 4-cut parallel array
            # (2.25 ohm) with an explicit M2 landing inside the terminal pitch.
            drawing.box(METAL[2], x - 900, y - 250, x + 900, y + 250)
            drawing.cut_array(2, x, y, 4, 1)
            access[term] = x, y, riser
        return access
    if dev.path[0] == "XRDRIVER":
        return lift_driver_resistor(drawing, pins, center)
    return {t: lift(drawing, pins[t][0], center + offset)
            for t, offset in zip(("R1", "R2", "B"), (-710, 0, 710))}


def physical_layout(devices):
    by_block = defaultdict(list)
    for dev in devices:
        by_block[dev.path[0]].append(dev)
    names = [name for row in ROWS for name in row]
    if len(names) != len(set(names)) or not set(by_block) <= set(names):
        raise ValueError("physical rows do not cover the schematic blocks: "
                         f"expected subset of {sorted(set(names))}, got {sorted(by_block)}")
    optional = {"XCLAMP"}
    rows = []
    for row in ROWS:
        present = [name for name in row if name in by_block]
        if not present:
            continue
        missing = [name for name in row if name not in by_block]
        if any(name not in optional for name in missing):
            raise ValueError(f"partial physical row is not supported: {row} missing {missing}")
        rows.append([dev for name in row if name in by_block for dev in by_block[name]])
    return rows


def compute_x_positions(rows, shapes):
    """Place local predrivers over their loads instead of left-aligning every row."""
    widths = {dev: shapes[dev.key].cell.bbox().width() for row in rows for dev in row}
    positions = {}

    def sequence(row, start=0):
        cursor = start
        for dev in row:
            positions[dev] = grid(cursor)
            cursor = grid(cursor + widths[dev] + 2400)
        return cursor

    def block_bounds(row, name):
        xs = [positions[d] for d in row if d.path[0] == name]
        ws = [widths[d] for d in row if d.path[0] == name]
        return min(xs), max(x + w for x, w in zip(xs, ws))

    def row_of(name):
        for row in rows:
            if any(d.path[0] == name for d in row):
                return row
        return None

    tx_row = row_of("XDATA")
    gate_row = row_of("XUP")
    predrv_row = row_of("XPPRE")
    drv_row = row_of("XDRVH")
    esd_row = row_of("XESDHI")
    rx_det_row = row_of("XDET")
    rx_out_row = row_of("XDOWN")

    # Plain left-to-right chains: TX level shifters, predriver gating, ESD,
    # and (on the full DQ variant only) the RX front-end row.
    for row in (rx_det_row, tx_row, gate_row, esd_row):
        if row is not None:
            sequence(row)

    # Predriver baseline: XPPRE, XPG, XNG; keep XPG over XDRVH.
    sequence(predrv_row)
    xpg_left, xpg_right = block_bounds(predrv_row, "XPG")
    xpg_center = (xpg_left + xpg_right) / 2

    # Driver row: banks sit side by side. Each bank has its own gate bus, and
    # no bank has to route through the bank above it.
    xdrvh = [d for d in drv_row if d.path[0] == "XDRVH"]
    xdrvh_width = sum(widths[d] for d in xdrvh) + 2400 * (len(xdrvh) - 1)
    cursor = grid(xpg_center - xdrvh_width / 2)
    xdrvl_center = None
    for name in ("XDRVH", "XDRVL"):
        group = [d for d in drv_row if d.path[0] == name]
        start = cursor
        for d in group:
            positions[d] = cursor
            cursor = grid(cursor + widths[d] + 2400)
        if name == "XDRVL" and group:
            xdrvl_center = (start + cursor - 2400) / 2

    # XNG sits directly under XDRVL, not at the far left of its row.
    xng_left, xng_right = block_bounds(predrv_row, "XNG")
    if xdrvl_center is not None:
        shift = grid(xdrvl_center - (xng_left + xng_right) / 2)
        for d in predrv_row:
            if d.path[0] == "XNG":
                positions[d] = grid(positions[d] + shift)

    # RX rows (DQ variant only): XDOWN directly under XDET; XRDOWN to its left.
    if rx_out_row is not None and rx_det_row is not None:
        sequence(rx_out_row)
        xdet_left, xdet_right = block_bounds(rx_det_row, "XDET")
        xdet_center = (xdet_left + xdet_right) / 2
        xdown = [d for d in rx_out_row if d.path[0] == "XDOWN"]
        xrdown = [d for d in rx_out_row if d.path[0] == "XRDOWN"]
        wdown = max(widths[d] for d in xdown)
        pos = grid(xdet_center - wdown / 2)
        for d in xdown:
            positions[d] = pos
        if xrdown:
            wrdown = max(widths[d] for d in xrdown)
            pos = grid(pos - 2400 - wrdown)
            for d in xrdown:
                positions[d] = pos
    return positions


def allocate_trunks(pad_rows, drive_tap_rows):
    tracks = defaultdict(list)
    for row, pins in enumerate(pad_rows):
        for net, pts in pins.items():
            tracks[net].append((row, [p[0] for p in pts]))
    result = {}
    spacing = 400
    priority = {"PAD": 4, "PG": 3, "NG": 3, "DEC_B": 3,
                "P_B": 2, "N_B": 2, "P1": 2, "EN": 2}
    def eff_width(net):
        # TM2 trunk overlays need the TopMetal2 width plus its 2 um spacing,
        # which dominates the thin-metal trunk widths.
        return max(wide(net), TM2_WIDTH if net in TM2_NETS else 0)

    def eff_space(a, b):
        return 2000 if a in TM2_NETS and b in TM2_NETS else spacing

    # Taps on output nets rise from every row-5 riser into the TM1 straps as
    # 1680 nm wide vertical M5 straps. Trunks crossing the driver rows must
    # keep half-trunk + half-tap + 440 nm clearance from each tap centre;
    # shifting the trunk is free, shifting the tap breaks its via4 landing.
    tap_xs_by_net = defaultdict(list)
    for pins in pad_rows:
        for net2, pts in pins.items():
            if net2 in TM1_NETS:
                tap_xs_by_net[net2].extend(x for x, _, _ in pts)
    all_tap_xs = sorted(x for xs in tap_xs_by_net.values() for x in xs)
    tap_xs = all_tap_xs

    def tap_clear(net, x):
        need = wide(net) // 2 + 840 + 460
        return all(abs(x - tx) >= need for tx in tap_xs)

    def foreign_tap_clear(net, x):
        need = wide(net) // 2 + 840 + 460
        for net2, xs in tap_xs_by_net.items():
            if net2 == net:
                continue
            if any(abs(x - tx) < need for tx in xs):
                return False
        return True

    def tap_via_clear(x):
        # The 3-column TM1 tap array spans tx +/- 430 nm; a trunk via4 at x
        # must either coincide with a tap column or clear it by the 410 nm
        # V4 centre-to-centre pitch implied by 0.19 um width + 0.22 um space.
        for tx in all_tap_xs:
            for c in (tx - VIA_PITCH, tx, tx + VIA_PITCH):
                d = abs(x - c)
                if 5 < d < 410:
                    return False
        return True

    for net, rows in sorted(tracks.items(),
                            key=lambda kv: (-priority.get(kv[0], 0), -wide(kv[0]),
                                            -len(kv[1]), kv[0])):
        if len(rows) == 1 and net not in PORTS:
            continue
        x0 = grid(median(x for _, xs in rows for x in xs) / 100) * 100
        used = result.items()
        for step in range(0, 2000):
            dx = ((step + 1) // 2) * 100 * (1 if step % 2 else -1)
            x = x0 + dx
            if (all(abs(x - old_x) >= (eff_width(net) + eff_width(old)) // 2 + eff_space(net, old)
                    for old, old_x in used)
                    and ((foreign_tap_clear(net, x) and tap_via_clear(x))
                         if net in TM1_NETS else tap_clear(net, x))):
                result[net] = x
                break
        else:
            raise RuntimeError(f"no M5 track for {net}")
    return result


def build(out, pdk):
    devices = instances()
    drawn = list(physical_fingers(bank_devices(devices)))
    layout = pya.Layout()
    layout.dbu = .001
    top = layout.create_cell(TOP)
    shapes = build_devices(layout, out / "primitives", pdk, {dev.key for dev in drawn})
    drawing = Drawing(layout, top)
    pin_rows = []
    channel_y = []
    drive_rows = []
    placed = {}
    rows = physical_layout(drawn)
    row_of_block = {dev.path[0]: ri for ri, row in enumerate(rows) for dev in row}
    xpos = compute_x_positions(rows, shapes)
    base_y = 0
    for row in rows:
        drive_row = row[0].path[0] in DRIVE_ROWS
        drive_rows.append(drive_row)
        row_top = base_y
        landings = defaultdict(list)
        for dev in row:
            shape = shapes[dev.key]
            bbox = shape.cell.bbox()
            dx = grid(xpos[dev] - bbox.left)
            dy = grid(base_y - bbox.bottom)
            top.insert(pya.CellInstArray(shape.cell.cell_index(), pya.Trans(dx, dy)))
            placed[".".join(dev.path)] = [bbox.left + dx, bbox.bottom + dy, bbox.right + dx, bbox.top + dy]
            access = device_access(drawing, dev, shape, dx, dy)
            for terminal, net in zip(TERMINALS[dev.key[0]], dev.nets):
                landings[net].append(access[terminal])
            row_top = max(row_top, grid(dy + bbox.top))
        pin_rows.append(landings)
        channel_y.append(row_top + 1440)
        base_y = row_top + 3800 + sum(channel_width(n, drive_row) + 440 for n in landings)
        if drive_row:
            base_y += sum(TM1_WIDTH + 1680 for n in landings if n in TM1_NETS)

    trunks = allocate_trunks(pin_rows, {row_of_block["XDRVH"]})
    trunk_ys = defaultdict(list)
    tm1_channels = defaultdict(list)
    tm1_tap_xs = defaultdict(list)
    for i, landings in enumerate(pin_rows):
        y0 = channel_y[i]
        # Keep the receiver's high-impedance nets just above their pickups
        # instead of sending them up long risers beyond the tall resistors.
        local_y = max((ypin for net in RX_LOCAL & landings.keys()
                       for _, ypin, _ in landings[net]), default=0) + 700
        for net, points in landings.items():
            width = channel_width(net, drive_rows[i])
            y = y0 + width // 2
            if net in RX_LOCAL:
                y = local_y
                local_y += width + 440
            xs = [x for x, _, _ in points]
            for x, ypin, rise_width in points:
                drawing.wire(3, x, ypin, x, y, rise_width)
                if rise_width >= WIDE_RISER:
                    drawing.cut_array(3, x, y, 3, 3)
                else:
                    drawing.cut(3, x, y)
            if net in trunks:
                x = trunks[net]
                xs.append(x)
                # If the M5 trunk overlaps an M5 TM1 tap strap on this row,
                # the tap via4 array already joins M4 channel to M5; adding a
                # second via array at the trunk x would violate V4 spacing.
                near_tap = (net in TM1_NETS and drive_rows[i] and
                            any(abs(x - px) <= wide(net) // 2 + 840
                                for px, _, _ in points))
                if not near_tap:
                    if drive_rows[i] and (net in HEAVY_NETS or net == "PAD"):
                        drawing.cut_array(4, x, y, 3, 3)
                    else:
                        drawing.cut_array(4, x, y, 1, 2 if width >= 900 else 1)
                trunk_ys[net].append(y)
            drawing.wire(4, min(xs), y, max(xs), y, width, min_length=520)
            if net == "RX_LEVEL" and "RX_LEVEL" not in drawing.rc_labels:
                drawing.probe("RX_LEVEL", 4, xs[0], y)
            y0 += width + 440
            if drive_rows[i] and net in TM1_NETS:
                # Low-resistance TopMetal1 overlay for the output current
                # path: parallel via4/TopVia1 stacks tap every riser up from
                # the M4 channel into a wide TM1 strap. The thin-metal path
                # stays in place as a redundant mesh leg.
                tm1_y = y0 + TM1_WIDTH // 2
                xlo, xhi = min(xs), max(xs)
                # Merge taps whose vertical M5 straps would sit closer than
                # the 440 nm Metal5 spacing: overlapping or adjacent straps
                # are unioned into a single wider strap with one via array.
                # Taps too close to a FOREIGN trunk are nudged sideways on
                # their own side of the trunk (never across its centre, which
                # would reorder taps and merge them into trunk-spanning
                # shorts).
                half = 840
                merged = []
                for x, ypin, rise_width in sorted(points):
                    if merged and x - merged[-1][1] < half * 2 + 440:
                        merged[-1][1] = x
                    else:
                        merged.append([x, x])
                for x, ypin, rise_width in points:
                    drawing.cut_array(4, x, y, 3, 3)
                for xa, xb in merged:
                    xc = (xa + xb) // 2
                    xr = half + (xb - xa) // 2
                    yb = min(y, tm1_y) - 730
                    yt = max(y, tm1_y) + 730
                    drawing.box(METAL[5], xc - xr, yb, xc + xr, yt)
                    ncol = max(1, min(4, (xr * 2 - 840) // TV1_PITCH + 1))
                    drawing.tv1_array(xc, tm1_y, ncol, 2)
                    drawing.box(METAL[6], xc - max(TM1_WIDTH // 2, xr), tm1_y - TM1_WIDTH // 2,
                                xc + max(TM1_WIDTH // 2, xr), tm1_y + TM1_WIDTH // 2)
                drawing.box(METAL[6], xlo - TM1_WIDTH // 2, tm1_y - TM1_WIDTH // 2,
                            xhi + TM1_WIDTH // 2, tm1_y + TM1_WIDTH // 2)
                if net in trunks:
                    xt = trunks[net]
                    drawing.box(METAL[6], xt - TM1_WIDTH // 2, tm1_y - TM1_WIDTH // 2,
                                xt + TM1_WIDTH // 2, tm1_y + TM1_WIDTH // 2)
                    if not (xlo - TM1_WIDTH // 2 <= xt <= xhi + TM1_WIDTH // 2):
                        xlo2, xhi2 = min(xlo, xt), max(xhi, xt)
                        drawing.box(METAL[6], xlo2 - TM1_WIDTH // 2, tm1_y - TM1_WIDTH // 2,
                                    xhi2 + TM1_WIDTH // 2, tm1_y + TM1_WIDTH // 2)
                tm1_channels.setdefault(net, []).append(tm1_y)
                tm1_tap_xs.setdefault(net, []).extend(x for x, _, _ in points)
                y0 += TM1_WIDTH + 1680

    yb, yt = -3300, base_y + 900
    for net, x in trunks.items():
        ends = trunk_ys[net][:]
        if net in PORTS:
            y = yt if net in PORT_EDGE_TOP else yb
            ends.append(y)
            drawing.pin(net, x, y, wide(net))
        if net == "VSSIO":
            ends.append(yb)
        if net == "PAD" and "PAD" in trunk_ys:
            # Only the top TX/ESD strap carries 20 mA. On the full DQ variant
            # the branch down to the XRP gate is a high-impedance receiver
            # node; keep it thin. A TX-only macro has no RX branch.
            low = min(ends)
            candidates = [y for y in trunk_ys[net]
                          if y <= channel_y[row_of_block["XDRVH"]] + 2000]
            split = max(candidates) if candidates else low
            drawing.wire(5, x, low, x, split, 520)
            drawing.wire(5, x, split, x, max(ends), 1200)
        else:
            drawing.wire(5, x, min(ends), x, max(ends), wide(net))
        if net in TM2_NETS:
            # Vertical TopMetal2 strap stitched onto the M5 trunk every few
            # microns through a TV1 + TM1 pad + TV2 transition stack. The M5
            # trunk alone is tens of ohms end to end on the 20 mA path; TM2
            # is 11 mOhm/sq against 88 mOhm/sq for M5.
            heavy_bottom = (split if net == "PAD" and "PAD" in trunk_ys else min(ends))
            ylo, yhi = heavy_bottom, max(ends)
            hw2 = TM2_WIDTH // 2
            if yhi - ylo > 6000:
                drawing.box(METAL[7], x - hw2, ylo - hw2, x + hw2, yhi + hw2)
                # Per-stitch TM1 transition islands: single TV1 (M5->TM1)
                # plus single TV2 (TM1->TM2). A continuous TM1 strap cannot
                # cross foreign horizontal TM1 channel straps, and paired
                # TV1s force pads so tall their vertical gaps violate the
                # 1640 nm TM1 spacing. Islands are 2400 x 2100 at 4200 pitch.
                # TM1.b is a notch rule applying even to same-net shapes: a
                # transition island can never sit within 2.74 um of ANY strap
                # band edge (its own net's included, since islands do not
                # merge with the strap). Stitch windows must clear every
                # recorded channel strap for every net.
                all_straps = [sy for sys_ in tm1_channels.values() for sy in sys_]
                own_straps = tm1_channels.get(net, [])
                step = 4200
                ph = 1050  # half-height: encloses the single TV1 by exactly 420 nm
                margin = ph + TM1_WIDTH // 2 + 1740
                stitch_ys = []
                for yy in range(grid(ylo + 2400), int(yhi - 1900), step):
                    # Islands near a FOREIGN strap still violate the notch
                    # rule; islands overlapping the trunk's OWN strap merge
                    # into it, so snap those stitches onto the strap centre.
                    snap = next((sy for sy in own_straps if abs(yy - sy) < margin), None)
                    if snap is not None:
                        stitch_ys.append(snap)
                        continue
                    if any(abs(yy - sy) < margin for sy in all_straps):
                        continue
                    stitch_ys.append(yy)
                tap_xs = tm1_tap_xs.get(net, [])
                for yy in sorted(set(stitch_ys)):
                    # TV1 only where no channel tap array already lands on
                    # this trunk x: overlapping TopVia1 squares from the two
                    # arrays violate the 420 nm minimum spacing.
                    has_tap = any(abs(x - tx) < 1350 for tx in tap_xs)
                    if not has_tap:
                        drawing.tv1_array(x, yy, 1, 1)
                    drawing.box(METAL[6], x - hw2, yy - ph, x + hw2, yy + ph)
                    drawing.tv2_array(x, yy, 1, 1)
    box = top.bbox()
    drawing.guard(grid(box.left - 3900), yb, grid(box.right + 3900), yt, trunks["VSSIO"])
    box = top.bbox()
    drawing.box(189, box.left - 200, box.bottom - 200, box.right + 200, box.top + 200)

    (out / f"{BASENAME}_lvs.spice").write_text(cdl_reference(devices))
    top.flatten(-1, True)
    layout.write(str(out / f"{BASENAME}.gds"))
    # Same mask geometry, with additional extraction-only terminal
    # markers. Magic uses explicit pin boxes to retain the RC tap nodes.
    for net, (x, y, m) in drawing.rc_labels.items():
        drawing.box(METAL[m], x - 40, y - 40, x + 40, y + 40, 2)
        top.shapes(layout.layer(METAL[m], 25)).insert(pya.Text(net, pya.Trans(x, y)))
    layout.write(str(out / f"{BASENAME}_rc.gds"))
    bounds = top.bbox()
    info = {"top": TOP, "devices": len(devices), "ports": PORTS, "common_return": "VSSIO",
            "bbox_um": [bounds.width() * layout.dbu, bounds.height() * layout.dbu],
            "device_boxes_nm": placed, "rc_labels": drawing.rc_labels}
    (out / "layout_metadata.json").write_text(json.dumps(info, indent=2) + "\n")
    print(json.dumps(info))


if __name__ == "__main__":
    build(Path(os.environ["IHP_LAYOUT_OUT"]).resolve(), Path(os.environ["IHP_PDK"]).resolve())
