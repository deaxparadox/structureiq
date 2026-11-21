"""Estimator rules: takeoff facts -> lumber-yard order (Ganahl format).

Every conversion an estimator does in their head lives here as plain code,
calibrated against Mel's Builders' real Ganahl orders (508 Via De La Paz,
2624 St George). Anything not read verbatim off the plans is flagged
estimated=True, with the rule that produced it in `basis`.
"""
from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import dataclass, field

from .schema import Fact, ProjectSettings

# --------------------------------------------------------------- conventions
SAWN_STOCK = [8, 10, 12, 14, 16, 18, 20, 22, 24]
JOIST_STOCK = SAWN_STOCK + [26, 28]
BEARING_FT = 0.25  # added to a drawn span before rounding up to stock (calibrated on 508: 8/9 PSLs exact)
PLATE_FACTOR = 3.5  # LF of plate stock per LF of wall: bottom + double top + blocking/waste (508 garage: 3.8, house 3-4)
STUD_PER_LF_PRECUT = 0.75  # @16" o.c. common studs as precuts
STUD_PER_LF_LONG = 0.20  # kings/trimmers/corners/backing as long stock
SILL_WASTE = 1.10
SHEATHING_WASTE = {"wall": 1.05, "roof": 1.15, "floor": 1.15}
PRECUT = {8: "92 1/4", 9: "104 5/8", 10: "116 1/4"}
HEADER_TABLE = {  # opening width (ft, <=) -> header size by wall stud width (CBC/typical engineer schedule)
    "2x6": [(3, "6x4"), (5, "6x6"), (8, "6x8"), (99, "6x12")],
    "2x4": [(3, "4x4"), (5, "4x6"), (8, "4x8"), (99, "4x12")],
}
BLOCKING_ALLOWANCE = 0.10  # of a level's wall-framing BF, as 16' stock of the level's main stud size (real: 508 ~20%, St George ~4%) — VERIFY with client
INTERIOR_PER_EXTERIOR = 1.5  # interior partitions ~1.4-1.7x exterior wall LF on 508 Via (real order); used only when partitions aren't drawn
HOLDOWN_POST = {"HDU2": "4x6", "HDU4": "4x6", "HDU5": "4x6", "HDU8": "6x6", "HDU11": "6x6", "HDU14": "6x6", "HDUE": "4x6"}
PLATES_FT = 0.375  # sole + double top plate (3 x 1 1/2") — a post or stud runs plate to plate
LONG_STUD_MIN_STOCK = 10  # kings/trimmers: 10' stock for 8-10' walls (real 508 orders: 2x6x10 / 2x4x10, never 12')
ACTUAL_THICKNESS = {"3/8": "11/32", "1/2": "15/32", "5/8": "19/32", "3/4": "23/32", "1 1/8": "1 1/8"}
MST_GAUGE = {"MST27": "12 GA", "MST37": "12 GA", "MST48": "12 GA", "MST60": "10 GA", "MST72": "10 GA"}
GROUND_RX = r"1ST|FIRST|LEVEL 1|GROUND|GARAGE|MAIN|ADU"
GARAGE_RX = r"GARAGE|SHED|CARPORT"


def sheet_thickness(spec: str | None) -> str | None:
    """Nominal panel thickness from a plan note -> the actual thickness a yard lists (1/2" -> 15/32)."""
    m = re.search(r"(\d+\s+\d+/\d+|\d+/\d+)", spec or "")
    if not m:
        return None
    t = re.sub(r"\s+", " ", m.group(1))
    return ACTUAL_THICKNESS.get(t, t)


def ply_item(use: str, sheet: str, thick: str | None, spec: str | None) -> tuple[str, str]:
    """(size, description) for a panel line, in the item names Ganahl uses on Mel's real orders."""
    t = thick or ("23/32" if use == "floor" else "15/32")
    size = f"{sheet} {t}" if sheet == "4 X 10" else f"{sheet} X {t}"
    s = (spec or "").upper()
    if "OSB" in s and "PLY" not in s:
        return size, f"OSB {t} {'T&G ' if use == 'floor' else ''}RATED SHEATHING"
    if use == "floor":
        return size, "CD STR 1 T&G PLY 48/24 EXP1" if t == "23/32" else f"CD STR 1 T&G PLY {t}"
    if use == "roof" and "CDX" in s:
        return size, "3 OR 4 PLY RATED 32/16" if t == "15/32" else f"CDX PLY {t}"
    if t == "15/32":
        return size, "CD STR 1 4-PLY 32/16 (TEN)" if sheet == "4 X 10" else "CD STR 1 5-PLY 32/16 EXP 1"
    return size, f"CD STR 1 PLY {t}"


@dataclass
class Line:
    section: str
    qty: float | None
    size: str
    length: str
    description: str
    footage: float = 0.0
    unit: str = "BF"  # BF | SF | EA | LF
    category: str = ""
    estimated: bool = False
    basis: str = ""
    sources: list = field(default_factory=list)


_IRC = None


def irc_max_span(kind: str, size: str | None, spacing_in: float | None) -> float | None:
    """Prescriptive IRC max span (ft) for a joist/rafter, or None if not tabulated."""
    global _IRC
    if _IRC is None:
        import json
        from pathlib import Path
        _IRC = json.loads((Path(__file__).parent / "data" / "irc_spans.json").read_text())
    p = parse_size(size)
    table = _IRC.get(kind)
    if not table or not p or not spacing_in:
        return None
    row = table.get(f"{int(p[0])}x{int(p[1])}")
    if not row:
        return None
    sp = min(row, key=lambda k: abs(float(k) - spacing_in))
    return row[sp]


# ------------------------------------------------------------------ helpers
_NUM = r"(\d+(?:\.\d+)?(?:\s+\d+/\d+)?|\d+/\d+)"


def _num(s: str) -> float:
    s = s.strip()
    if " " in s:
        a, b = s.split(None, 1)
        return float(a) + _num(b)
    if "/" in s:
        n, d = s.split("/")
        return float(n) / float(d)
    return float(s)


def parse_size(size: str | None) -> tuple[float, float] | None:
    """'6x10' / '6 X 10' / '5 1/4x11 7/8' / '5.25X11.25' -> (thick, width) as written."""
    if not size:
        return None
    m = re.search(_NUM + r"\s*[xX×]\s*" + _NUM, size)
    if not m:
        return None
    return _num(m.group(1)), _num(m.group(2))


def norm_size(size: str | None) -> str:
    """'6x10' -> '6 X 10'. Smaller dimension first, the way a yard lists stock:
    a header schedule's '6x4' (6" wall width x 4" deep) is the 4 X 6 the yard sells."""
    p = parse_size(size)
    if not p:
        return (size or "").upper()
    p = tuple(sorted(p))
    def f(v):
        whole = int(v)
        frac = v - whole
        for den in (2, 4, 8, 16):
            if abs(frac * den - round(frac * den)) < 1e-3 and frac:
                return f"{whole} {round(frac * den)}/{den}" if whole else f"{round(frac * den)}/{den}"
        return f"{whole}" if not frac else f"{v:g}"
    return f"{f(p[0])} X {f(p[1])}"


def is_engineered(f: Fact) -> bool:
    t = f"{f.material or ''} {f.size or ''} {f.mark or ''}".upper()
    return bool(re.search(r"PSL|PARALLAM|LVL|MICROLLAM|LSL|TIMBERSTRAND|GLB|GLULAM", t)) or (
        (p := parse_size(f.size)) is not None and (p[0] % 1 or p[1] % 1)
    )


def eng_desc(f: Fact) -> str:
    t = f"{f.material or ''} {f.size or ''} {f.mark or ''}".upper()
    if "LVL" in t or "MICROLLAM" in t:
        return "MICROLLAM 2.0E"
    if "LSL" in t or "TIMBERSTRAND" in t:
        return "TIMBERSTRAND LSL 1.55E"
    if "GLB" in t or "GLULAM" in t:
        return "GLULAM 24F-V4"
    return "PARALLAM 2.2E"


def stock_len(ft: float, stock=SAWN_STOCK) -> int:
    for s in stock:
        if s >= ft - 1e-6:
            return s
    return int(math.ceil(ft / 2) * 2)


def bf(qty: float, size: str, length_ft: float) -> float:
    p = parse_size(size)
    if not p:
        return 0.0
    return qty * p[0] * p[1] * length_ft / 12


def grade_for(size: str, use: str) -> str:
    """Grades as they appear on Mel's Builders' real Ganahl orders (508 Via, St George):
    6x and heavier #1; 4x beams 12"+ deep #1; other 4x (headers, posts, 4x8/4x10) #2;
    2x4 STD & BTR; other dimension lumber #2 & BTR."""
    p = tuple(sorted(parse_size(size) or (2, 6)))
    if p[0] >= 6 and use in ("post", "beam", "header"):
        return "#1 & BTR DF S4S"
    if p[0] >= 4 and use in ("post", "beam", "header"):
        return "#1 & BTR DF S4S" if (use == "beam" and p[1] >= 12) else "#2 & BTR DF S4S"
    if p == (2, 4):
        return "STD & BTR DF S4S"
    return "#2 & BTR DF S4S"


def best_cut(lengths: list[float]) -> list[tuple[int, int]]:
    """Cheapest way to buy short cut pieces: each on its own stock length, or gang-cut
    from one stock length. Least total LF wins; ties go to the shorter stock (a lone
    6'-7" header is an 8', two 6'-5" + 4'-4" beams come out of one 12')."""
    best = None
    individual: dict[int, int] = defaultdict(int)
    for L in lengths:
        individual[stock_len(L)] += 1
    options = [sorted(individual.items())] + [[(S, pack(lengths, S))] for S in SAWN_STOCK if S >= max(lengths)]
    for opt in options:
        key = (sum(S * n for S, n in opt), sum(n for _, n in opt), max(S for S, _ in opt))
        if best is None or key < best[0]:
            best = (key, opt)
    return best[1]


MAX_SAWN_FT = SAWN_STOCK[-1]
# order lines from these categories are the same yard item when size/length/grade match -> one line
SAME_ITEM = {"ceiling_joist": "roof", "rafter": "roof", "floor_joist": "floor", "rim": "floor",
             "ridge": "member", "hip_valley": "member", "ledger": "member", "beam": "member", "header": "member",
             "stud": "stud", "stud_long": "stud"}

SECTION_RANK = ["sill_plate", "wall_plate", "stud_precut", "stud", "stud_long", "header", "beam", "beam_engineered",
                "ridge", "hip_valley", "ledger", "post", "floor_joist", "i_joist", "rim", "ceiling_joist", "rafter",
                "sheathing_floor", "sheathing_wall", "sheathing_roof", "fascia/trim", "blocking"]


def pack(lengths: list[float], stock: int) -> int:
    """First-fit-decreasing: how many `stock`-ft pieces cover these cut lengths."""
    bins: list[float] = []
    for L in sorted(lengths, reverse=True):
        for i, used in enumerate(bins):
            if used + L <= stock:
                bins[i] += L
                break
        else:
            bins.append(L)
    return len(bins)


def slope_factor(pitch: str | None) -> float:
    m = re.match(r"\s*(\d+(?:\.\d+)?)\s*[:/]\s*12", pitch or "")
    rise = float(m.group(1)) if m else 4.0
    return math.sqrt(1 + (rise / 12) ** 2)


# ------------------------------------------------------------------ builder
class OrderBuilder:
    def __init__(self, facts: list[Fact], settings: ProjectSettings, interior_stud: dict | None = None):
        self.s = settings
        self.lines: list[Line] = []
        self.warnings: list[str] = []
        self.interior_stud = {k.upper(): v for k, v in (interior_stud or {}).items()}
        levels = list(dict.fromkeys([lv.upper() for lv in settings.levels] + [f.level.upper() for f in facts]))
        # Lumber yards don't have a FOUNDATION section: the PT sill and hold-down posts go on
        # the ground floor's section (first lines of '1ST FLOOR' on the real 508 order).
        ground = next((lv for lv in levels if lv != "FOUNDATION" and re.search(r"1ST|FIRST|GROUND|MAIN|LEVEL 1", lv)), None) or next(
            (lv for lv in levels if lv != "FOUNDATION" and not re.search(r"ROOF|HARDWARE", lv)), None)
        if ground:
            facts = [f.model_copy(update={"level": ground}) if f.level.upper() == "FOUNDATION" else f for f in facts]
            levels = [lv for lv in levels if lv != "FOUNDATION"]
        self.facts = facts
        self.levels = levels

    def add(self, **kw):
        ln = Line(**kw)
        try:
            if ln.length and float(str(ln.length).split()[0]) <= 0:
                return
        except ValueError:
            pass
        if ln.qty is not None and ln.qty <= 0:
            return
        if ln.unit in ("BF", "LF") and not parse_size(ln.size.split("-")[0]) and not re.search(r"TJI|\d", ln.size):
            return
        if ln.unit == "BF" and ln.qty and not ln.footage:
            try:
                ln.footage = round(bf(ln.qty, ln.size, float(re.match(r"[\d.]+", str(ln.length)).group())), 0)
            except (AttributeError, ValueError):
                pass
        self.lines.append(ln)

    def height(self, level: str) -> float:
        h = self.s.plate_height_ft
        return h.get(level) or h.get(level.upper()) or next(iter(h.values()), 9.0)

    def build(self) -> list[Line]:
        by_kind = defaultdict(list)
        for f in self.facts:
            by_kind[f.kind].append(f)
        self._members(by_kind)
        self._repetitive(by_kind)
        self._walls(by_kind)
        self._wall_posts(by_kind)
        self._posts(by_kind)
        self._sheathing(by_kind)
        self._hardware(by_kind)
        self._blocking_allowance(by_kind)
        # Section order as on the real orders: the house levels, its HARDYFRAMES, then the
        # detached garage levels and the garage's HARDYFRAMES, then hardware.
        tail = [lv for lv in self.levels if re.match(r"HARDWARE", lv)]
        body = [lv for lv in self.levels if lv not in tail]
        house = [lv for lv in body if not re.search(GARAGE_RX, lv)]
        garage = [lv for lv in body if re.search(GARAGE_RX, lv)]
        sections = house + ["HARDYFRAMES"] + garage + ["GARAGE HARDYFRAMES"] + tail
        order = {lv: i for i, lv in enumerate(sections)}
        rank = {c: i for i, c in enumerate(SECTION_RANK)}
        self._merge_lf_lines()
        # within a section: sill first, then plates, studs, headers/beams, posts, joists, sheathing, blocking
        self.lines.sort(key=lambda l: (order.get(l.section, 99), rank.get(l.category, len(rank))))
        return self.lines

    def _merge_lf_lines(self):
        """One line per yard item and section: LF lines of the same item add their LF (a sill re-sized by the
        estimator joins the existing 2x6 sill); piece lines of the same size/length/grade add their pieces
        (ceiling joists and rafters that are both 2 X 10 14' are one item to the yard)."""
        merged: dict[tuple, Line] = {}
        out = []
        for ln in self.lines:
            lf_line = ln.qty is None and ln.unit == "BF" and str(ln.length).isdigit()
            piece = ln.qty is not None and ln.unit == "BF" and ln.category in SAME_ITEM
            if not (lf_line or piece):
                out.append(ln)
                continue
            k = (ln.section, ln.size, ln.description, "LF" if lf_line else ln.length, ln.category if lf_line else SAME_ITEM[ln.category])
            if k in merged:
                m = merged[k]
                if lf_line:
                    m.length = str(int(m.length) + int(ln.length))
                else:
                    m.qty += ln.qty
                m.footage = round((m.footage or 0) + (ln.footage or 0))
                m.basis = f"{m.basis}; {ln.basis}"
                m.sources = list(dict.fromkeys(m.sources + ln.sources))
                m.estimated = m.estimated or ln.estimated
            else:
                merged[k] = ln
                out.append(ln)
        self.lines = out

    def _stud_mix(self, by_kind) -> dict[str, float]:
        """level -> share of its wall LF framed with 2x6 or wider studs."""
        wide, total = defaultdict(float), defaultdict(float)
        for f in by_kind.get("wall", []):
            p = parse_size(f.size or "2x6")
            if f.lf and p and (f.height_ft or 8) >= 5:  # cripple walls don't hold posts
                total[f.level.upper()] += f.lf
                if min(p) >= 2 and max(p) >= 6:
                    wide[f.level.upper()] += f.lf
        return {lv: wide[lv] / t for lv, t in total.items() if t}

    # posts drawn on the plans (shear-wall ends, beam bearing, king posts)
    def _wall_posts(self, by_kind):
        mix = self._stud_mix(by_kind)
        agg = defaultdict(list)
        for f in by_kind.get("post", []):
            lv = f.level.upper()
            if not parse_size(f.size):
                self.warnings.append(f"NOT ORDERED — post {f.mark or ''} on p{f.page} ({f.level}): size not found on the plans — add manually")
                continue
            # a post runs sole plate to top plates, like a stud: no beam bearing allowance
            L = stock_len(f.length_ft) if f.length_ft else stock_len(self.height(lv) - PLATES_FT)
            n = int(f.qty or 1) * (f.ply or 1)
            size = norm_size(f.size)
            share = mix.get(lv, 0.0)
            if size == "4 X 4" and share > 0 and not re.search(r"KING", f.mark or "", re.I):
                # '4x4 post U.N.O.' in a 2x6 wall is framed as a 4x6 so it's flush with the wall
                n6 = round(n * share)
                agg[(lv, "4 X 6", L)] += [f] * n6
                agg[(lv, "4 X 4", L)] += [f] * (n - n6)
            else:
                agg[(lv, size, L)] += [f] * n
        for (lv, size, L), fs in agg.items():
            if not fs:
                continue
            wide = size == "4 X 6" and any(norm_size(f.size) == "4 X 4" for f in fs)
            self.add(section=lv, qty=len(fs), size=size, length=str(L), description=grade_for(size, "post"),
                     category="post", estimated=any(f.method != "read" for f in fs) or wide,
                     basis=("4x4 posts in 2x6 walls ordered as 4x6 (flush), split by the level's 2x6/2x4 wall LF; " if wide else "")
                     + "cut to stud height (plate height - 3 plates), next stock length",
                     sources=sorted({_src(f) for f in fs})[:10])

    # beams, headers, ridges, ledgers ...
    def _members(self, by_kind):
        groups = defaultdict(list)  # (level, size, desc, engineered) -> [(len, fact)]
        generic_headers = defaultdict(list)
        for kind in ("beam", "header", "ridge", "hip_valley", "ledger"):
            for f in by_kind.get(kind, []):
                lv = f.level.upper()
                if kind == "header" and not parse_size(f.size):
                    generic_headers[lv].append(f)
                    continue
                if not parse_size(f.size) or not f.length_ft:
                    # never drop silently: an un-sized member is a missing order line
                    self.warnings.append(f"NOT ORDERED — {kind} {f.mark or ''} on p{f.page} ({f.level}): "
                                         f"{'size' if not parse_size(f.size) else 'length'} not found on the plans — add manually")
                    continue
                eng = is_engineered(f)
                desc = eng_desc(f) if eng else grade_for(f.size, "header" if kind == "header" else "beam")
                for _ in range(int(f.qty or 1) * (f.ply or 1)):
                    groups[(lv, f.size, desc, eng, kind)].append((f.length_ft, f))
        for (lv, size, desc, eng, kind), items in groups.items():
            if eng:
                cnt = defaultdict(list)
                for L, f in items:
                    cnt[math.ceil(L + BEARING_FT - 1e-6)].append(f)
                for L, fs in sorted(cnt.items()):
                    self.add(section=lv, qty=len(fs), size=size.upper().replace("X", "x"), length=str(L), description=desc,
                             footage=round(bf(len(fs), size, L)), category="beam_engineered",
                             estimated=any(f.method != "read" for f in fs), basis="drawn span + 3\" bearing, next whole ft",
                             sources=[_src(f) for f in fs])
            else:
                long_, short = [], []
                for L, f in items:
                    (short if L + BEARING_FT <= 7 else long_).append((L, f))
                cnt = defaultdict(list)
                for L, f in long_:
                    # longer than the longest sawn stock (e.g. a 40' ridge board): spliced from k pieces
                    k = math.ceil((L + BEARING_FT) / MAX_SAWN_FT)
                    for _ in range(k):
                        cnt[stock_len(L / k + BEARING_FT)].append(f)
                if short:  # short pieces of one size: cut each from its own stock or gang-cut, whichever wastes least
                    for S, n in best_cut([L + BEARING_FT for L, _ in short]):
                        self.add(section=lv, qty=n, size=norm_size(size), length=str(S), description=desc, category=kind,
                                 estimated=True, basis=f"{len(short)} short {kind}(s) + bearing, cut from {S}' stock (least waste)",
                                 sources=[_src(f) for _, f in short])
                for L, fs in sorted(cnt.items()):
                    if fs:
                        self.add(section=lv, qty=len(fs), size=norm_size(size), length=str(L), description=desc,
                                 category=kind, estimated=any(f.method != "read" for f in fs),
                                 basis="drawn span + bearing, next even stock length", sources=[_src(f) for f in fs])
        # generic HDR openings sized from the header table by wall width
        for lv, fs in generic_headers.items():
            bucket = defaultdict(list)
            for f in fs:
                width = f.length_ft or 3.0
                stud = "2x4" if re.search(r"2\s*x\s*4", f.evidence or "", re.I) else "2x6"
                size = next(sz for lim, sz in HEADER_TABLE[stud] if width <= lim)
                for _ in range(int(f.qty or 1)):
                    bucket[size].append((width + 0.5, f))
            for size, items in bucket.items():
                n = pack([L for L, _ in items], 16)
                self.add(section=lv, qty=n, size=norm_size(size), length="16", description=grade_for(size, "header"),
                         category="header", estimated=True,
                         basis=f"{len(items)} generic HDR openings sized by header table, gang-cut from 16' stock",
                         sources=[_src(f) for _, f in items])

    # joists / rafters / ceiling joists
    def _repetitive(self, by_kind):
        agg = defaultdict(lambda: [0, []])
        for kind in ("floor_joist", "ceiling_joist", "rafter", "i_joist", "blocking", "rim"):
            for f in by_kind.get(kind, []):
                lv = f.level.upper()
                if kind in ("rim", "blocking") and f.lf and not f.qty:
                    agg[(lv, f.size or "2x12", "LF", kind)][0] += f.lf
                    agg[(lv, f.size or "2x12", "LF", kind)][1].append(f)
                    continue
                if not f.size:
                    self.warnings.append(f"NOT ORDERED — {kind} bay on p{f.page} ({f.level}): member size not found — add manually")
                    continue
                # Plausibility vs IRC span tables (catches swapped span/bay-width and mis-measured spans)
                mx = irc_max_span(kind, f.size, f.spacing_in)
                run = f.length_ft or 0
                if mx and run > 1.2 * mx and not f.varying_length:
                    if f.extent_ft and f.extent_ft <= 1.2 * mx:
                        width = f.extent_ft
                        f = f.model_copy(update={"length_ft": width, "extent_ft": run})
                        self.warnings.append(f"p{f.page} {f.level} {f.size} {kind}: recorded span {run:.1f}' exceeds IRC max {mx:.1f}' but recorded bay width {width:.1f}' fits — treated as swapped (span {width:.1f}', bay {run:.1f}')")
                    else:
                        self.warnings.append(f"p{f.page} {f.level} {f.size} @{f.spacing_in:g}\" {kind}: span {run:.1f}' exceeds IRC prescriptive max {mx:.1f}' — verify (engineered design or measurement error)")
                if f.extent_ft and f.spacing_in:
                    n = math.ceil(f.extent_ft * 12 / f.spacing_in) + 1
                else:
                    n = int(f.qty or 0)
                n *= f.ply or 1
                if f.varying_length:  # tapered jacks: two cut from one full-length piece
                    n = math.ceil(n / 2)
                if not n:
                    continue
                L = f.length_ft or 0
                if kind == "rafter":
                    L = L * slope_factor(f.pitch or self.s.roof_pitch)
                stock = stock_len(L + BEARING_FT, JOIST_STOCK) if L else 16
                agg[(lv, f.size, stock, kind)][0] += n
                agg[(lv, f.size, stock, kind)][1].append(f)
        for (lv, size, stock, kind), (n, fs) in agg.items():
            if stock == "LF":
                self.add(section=lv, qty=None, size=norm_size(size), length=str(round(n * 1.1)), description=grade_for(size, kind) + " (LF)",
                         footage=round(bf(1, size, n * 1.1)), category=kind, estimated=True, basis="LF +10%", sources=[_src(f) for f in fs])
                continue
            tji = re.search(r"TJI|I-?JOIST", f"{size} {fs[0].material or ''}", re.I)
            self.add(section=lv, qty=n, size=size if tji else norm_size(size), length=str(stock),
                     description=(fs[0].material or "TJI") if tji else grade_for(size, kind), category=kind, estimated=True,
                     basis="bay extent / spacing + 1 (x ply); span" + (" x slope" if kind == "rafter" else "") + " -> stock",
                     sources=[_src(f) for f in fs])

    # walls -> sill, plates, precut studs, long studs
    def _walls(self, by_kind):
        walls = defaultdict(lambda: defaultdict(float))  # level -> stud size -> lf
        heights = {}
        srcs = defaultdict(list)
        for f in by_kind.get("wall", []):
            lv = f.level.upper()
            stud = norm_size(f.size or "2x6")
            if not f.lf:
                continue
            walls[lv][stud] += f.lf
            if f.height_ft:
                heights[lv] = f.height_ft
            srcs[lv].append(_src(f))
        # interior allowance for levels whose partitions aren't drawn anywhere in the set
        ext_lf = defaultdict(float)
        int_lf = defaultdict(float)
        for f in by_kind.get("wall", []):
            if f.lf:
                (ext_lf if f.exterior else int_lf)[f.level.upper()] += f.lf
        # Decided from the measurements, not the agent's opinion (it misjudged this on
        # 508 Via): habitable floors have more interior partition LF than exterior LF,
        # so interior < exterior means the partitions aren't drawn in this set.
        for lv in list(ext_lf):
            habitable = not re.search(r"GARAGE|SHED|CARPORT|ADU GARAGE", lv)
            if habitable and int_lf[lv] < ext_lf[lv] and (self.s.scope or "new") != "remodel":
                add = INTERIOR_PER_EXTERIOR * ext_lf[lv] - int_lf[lv]
                if add > 1:
                    walls[lv][norm_size(self.interior_stud.get(lv, "2x4"))] += add
                    srcs[lv].append(f"interior allowance {add:.0f} LF (partitions not drawn; {INTERIOR_PER_EXTERIOR}x exterior)")
        for lv, by_size in walls.items():
            h = round(heights.get(lv) or self.height(lv))
            for stud, lf in by_size.items():
                plate_desc = grade_for(stud, "plate") + " 60% 16'+"
                self.add(section=lv, qty=None, size=stud, length=str(round(lf * PLATE_FACTOR)), description=plate_desc,
                         footage=round(bf(1, stud, lf * PLATE_FACTOR)), unit="BF", category="wall_plate", estimated=True,
                         basis=f"{lf:.0f} LF wall x {PLATE_FACTOR} (bottom + double top + blocking)", sources=srcs[lv])
                spacing = self.s.stud_spacing_in or 16
                n = math.ceil(lf * STUD_PER_LF_PRECUT * 16 / spacing)
                pre = PRECUT.get(h)
                if pre:
                    # precuts are a #2 item for 2x4 and 2x6 alike ('2 X 4-116 1/4  #2 DF S4S' on the real orders)
                    self.add(section=lv, qty=n, size=f"{stud}-{pre}", length=str(h).zfill(2),
                             description="#2 DF S4S", footage=round(bf(n, stud, h)),
                             category="stud_precut", estimated=True, basis=f"{lf:.0f} LF x {STUD_PER_LF_PRECUT}/LF @ {h}' plate", sources=srcs[lv])
                else:
                    self.add(section=lv, qty=n, size=stud, length=str(stock_len(h)), description=grade_for(stud, "stud"),
                             category="stud", estimated=True, basis=f"{lf:.0f} LF x {STUD_PER_LF_PRECUT}/LF, no precut for {h}' plate",
                             sources=srcs[lv])
                m = math.ceil(lf * STUD_PER_LF_LONG)
                long_len = stock_len(max(h, LONG_STUD_MIN_STOCK)) if h >= 7 else stock_len(h)  # cripple walls: short stock
                self.add(section=lv, qty=m, size=stud, length=str(long_len), description=grade_for(stud, "stud"),
                         category="stud_long", estimated=True, basis=f"kings/trimmers/corners {STUD_PER_LF_LONG}/LF, full stud height", sources=srcs[lv])
        for f in by_kind.get("fascia", []):
            if f.lf:
                size = norm_size(f.size or "2x8")
                lf = round(f.lf * 1.1)
                mat = (f.material or "").upper()
                # plans usually just say '2X FASCIA'; both real Mel's orders use Windsor One primed fascia
                generic = not mat or re.fullmatch(r"(DF|D\.?F\.?)?\s*#?\s*[12]?\s*(&\s*BTR)?|FASCIA|2\s*X\s*FASCIA", mat.strip()) is not None
                desc = f"WINDSOR ONE {size} S1S2E" if generic else mat
                self.add(section=f.level.upper(), qty=None, size=size, length=str(lf), description=desc,
                         footage=round(bf(1, size, lf)), category="fascia/trim", estimated=True,
                         basis=f"{f.lf:.0f} LF eave+rake +10%" + ("; Windsor One primed fascia as on Mel's real orders — verify" if generic else ""),
                         sources=[_src(f)])
        # Sill floor: every ground-level exterior wall sits on a treated sill, so the sill
        # LF can't be less than the measured ground-level exterior wall LF.
        ground = [lv for lv in ext_lf if re.search(r"1ST|FIRST|LEVEL 1|GROUND|GARAGE|MAIN|ADU", lv)] or list(ext_lf)[:1]
        sill_have = defaultdict(float)
        for f in by_kind.get("other", []):
            if (f.mark or "").upper().startswith("SILL") and f.lf:
                sill_have[f.level.upper()] += f.lf
        sill_have_total = sum(sill_have.values())
        ground_ext = sum(ext_lf[lv] for lv in ground)
        if ground_ext > sill_have_total + 1:
            for lv in ground:
                if ext_lf[lv] <= 0:
                    continue
                short = (ground_ext - sill_have_total) * ext_lf[lv] / ground_ext
                self.add(section=lv, qty=None, size="2 X 6", length=str(round(short * SILL_WASTE)),
                         description="#2 BTR DF BORATE TRTD .17", footage=round(bf(1, "2x6", short * SILL_WASTE)),
                         category="sill_plate", estimated=True,
                         basis=f"sill floor: ground-level exterior walls {ground_ext:.0f} LF vs {sill_have_total:.0f} LF recorded sill", sources=[f"exterior walls {lv}"])
        for f in by_kind.get("other", []):
            if "3X STUD" in (f.mark or "").upper() and f.qty and parse_size(f.size):
                h = self.height(f.level.upper())
                self.add(section=f.level.upper(), qty=math.ceil(f.qty), size=norm_size(f.size), length=str(stock_len(h)),
                         description=grade_for(f.size, "stud"), category="stud_long", estimated=f.method != "counted",
                         basis="3x studs at shear panel edges", sources=[_src(f)])
            if (f.mark or "").upper().startswith("SILL") and f.lf:
                size = norm_size(f.size or "2x6")
                lf = round(f.lf * SILL_WASTE)
                self.add(section=f.level.upper(), qty=None, size=size, length=str(lf),
                         description=f"#2 BTR DF BORATE TRTD .17" if "BROWN" not in (f.material or "").upper() else "#2 DF BROWN .15CAC",
                         footage=round(bf(1, size, lf)), category="sill_plate", estimated=f.method != "read",
                         basis=f"{f.lf:.0f} LF sill +10%", sources=[_src(f)])

    # one full-height #1 post per hold-down, sized by the hold-down
    def _posts(self, by_kind):
        agg = defaultdict(list)
        for f in by_kind.get("holdown", []):
            m = re.match(r"(HDUE?\d*)", (f.model or f.mark or "").upper().replace("-", ""))
            key = m.group(1) if m else ""
            size = next((v for k, v in HOLDOWN_POST.items() if key.startswith(k) and (len(key) == len(k) or k == key)), None) or HOLDOWN_POST.get(key, "4x6")
            lv = f.level.upper()
            for _ in range(int(f.qty or 1)):
                agg[(lv, size, stock_len(self.height(lv)))].append(f)
        for (lv, size, L), fs in agg.items():
            self.add(section=lv, qty=len(fs), size=norm_size(size), length=str(L), description="#1 & BTR DF S4S",
                     category="post", estimated=True, basis="one full-height post per hold-down, sized by hold-down",
                     sources=sorted({_src(f) for f in fs})[:10])

    def _blocking_allowance(self, by_kind):
        have = defaultdict(float)  # blocking the agent recorded explicitly, per level
        for ln in self.lines:
            if ln.category == "blocking":
                have[ln.section] += ln.footage or 0
        wall_bf = defaultdict(lambda: defaultdict(float))
        for ln in self.lines:
            if ln.category in ("wall_plate", "stud_precut", "stud_long", "stud"):
                stud = ln.size.split("-")[0]
                wall_bf[ln.section][stud] += ln.footage or 0
        for lv, by_size in wall_bf.items():
            total = sum(by_size.values())
            stud = max(by_size, key=by_size.get)
            p = parse_size(stud)
            if not p or total <= 0:
                continue
            need = BLOCKING_ALLOWANCE * total - have[lv]
            if need <= 0:
                continue
            n = math.ceil(need / bf(1, stud, 16))
            self.add(section=lv, qty=n, size=norm_size(stud), length="16", description=grade_for(stud, "blocking") + " (BLOCKING/MISC)",
                     category="blocking", estimated=True,
                     basis=f"allowance {BLOCKING_ALLOWANCE:.0%} of wall framing BF — blocking, backing, fire blocks; verify")

    def _sheathing(self, by_kind):
        # Exterior walls are fully sheathed (SoCal practice, matches the real orders):
        # exterior wall LF x plate height, 4x10 sheets for 10' walls. Agent-recorded wall
        # sheathing facts are interior shear walls (or gables) and are added on top.
        wall_spec = next((f.material for f in by_kind.get("sheathing", []) if f.material and not re.search(r"ROOF|FLOOR|T&G|23/32|3/4", f"{f.level} {f.mark or ''} {f.material}", re.I)), None)
        ext = defaultdict(float)
        for f in by_kind.get("wall", []):
            if f.exterior and f.lf:
                ext[(f.level.upper(), round(f.height_ft or self.height(f.level.upper())))] += f.lf
        for (lv, h), lf in ext.items():
            sheet_sf = 40 if h == 10 else 32
            n = math.ceil(lf * h * SHEATHING_WASTE["wall"] / sheet_sf)
            size, desc = ply_item("wall", "4 X 10" if h == 10 else "4 X 8", sheet_thickness(wall_spec), wall_spec)
            self.add(section=lv, qty=n, size=size, length="", description=desc, footage=n * sheet_sf, unit="SF",
                     category="sheathing_wall", estimated=True,
                     basis=f"{lf:.0f} LF exterior wall x {h}' (all exterior walls sheathed) +5%; plan spec: {wall_spec or 'not stated — 15/32 STR I assumed'}",
                     sources=[f"exterior walls {lv}"])
        for f in by_kind.get("sheathing", []):
            text = f"{f.level} {f.mark or ''} {f.evidence}".upper()
            use = "roof" if ("ROOF" in f"{f.level} {f.mark or ''}".upper() and "GABLE" not in text) else (
                "floor" if re.search(r"FLOOR|SUBFLOOR|T&G|23/32|3/4", f"{f.mark or ''} {f.material or ''}", re.I) else "wall")
            if use == "wall" and "EXTERIOR" in text and "INTERIOR" not in text:
                continue  # exterior walls already sheathed above
            area = f.area_sqft or ((f.lf or 0) * (f.height_ft or self.height(f.level.upper())))
            if not area:
                continue
            if use == "roof":
                area *= slope_factor(f.pitch or self.s.roof_pitch)
            h = f.height_ft or 0
            sheet = "4 X 10" if (use == "wall" and round(h) == 10) else "4 X 8"
            n = math.ceil(area * SHEATHING_WASTE[use] / (40 if sheet == "4 X 10" else 32))
            spec = f.material or f.size
            size, desc = ply_item(use, sheet, sheet_thickness(spec), spec)
            self.add(section=f.level.upper(), qty=n, size=size, length="", description=desc,
                     footage=n * (40 if sheet == "4 X 10" else 32), unit="SF", category=f"sheathing_{use}", estimated=True,
                     basis=f"{area:.0f} SF x {SHEATHING_WASTE[use]} waste / sheet; plan spec: {spec or 'not stated'}", sources=[_src(f)])

    def _hardware(self, by_kind):
        agg = defaultdict(list)
        for kind in ("holdown", "strap", "hanger", "clip", "post_base", "post_cap", "anchor", "shear_panel"):
            for f in by_kind.get(kind, []):
                model = (f.model or f.mark or "").upper().strip()
                if not model:
                    continue
                agg[(f.level.upper() if kind == "shear_panel" else "HARDWARE", model, kind)].append(f)
        templates = defaultdict(lambda: [0, False, []])  # frame width -> [qty, estimated, sources]
        for (sec, model, kind), fs in agg.items():
            qty = sum(f.qty or 0 for f in fs)
            if not qty:
                continue
            est = any(f.method not in ("read", "counted") for f in fs)
            hfx = re.match(r"HFX-?(\d+)X(\d+)", model.replace(" ", ""))
            if kind == "shear_panel" and hfx:
                # Ganahl lists Hardy Frames in their own section: '3 | 24" X 10' | HFX2410 HARDYFRAME'
                w, h = int(hfx.group(1)), int(hfx.group(2))
                hsec = "GARAGE HARDYFRAMES" if re.search(GARAGE_RX, sec) else "HARDYFRAMES"
                self.add(section=hsec, qty=math.ceil(qty), size=f"{w}\" X {h}'", length="", description=f"HFX{w:02d}{h:02d} HARDYFRAME",
                         unit="EA", category="hardware_shear_panel", estimated=est, basis="; ".join(sorted({f.method for f in fs})),
                         sources=[_src(f) for f in fs][:10])
                t = templates[w]
                t[0] += math.ceil(qty)
                t[1] = t[1] or est
                t[2] += [_src(f) for f in fs]
                continue
            if sec == "HARDWARE" and all(f.method in ("derived", "assumed") for f in fs):
                sec = "HARDWARE - TYP. (VERIFY)"
            prefix = "" if re.match(r"HFX|HARDY", model) else "SST: "
            gauge = MST_GAUGE.get(model) if re.fullmatch(r"MST\d+", model) else None
            self.add(section=sec, qty=math.ceil(qty), size="", length="", description=prefix + model + (f" {gauge}" if gauge else ""),
                     unit="EA", category=f"hardware_{kind}", estimated=est,
                     basis="; ".join(sorted({f.method for f in fs})), sources=[_src(f) for f in fs][:10])
        for w, (q, est, srcs) in sorted(templates.items(), reverse=True):
            # every Hardy Frame needs its anchor-bolt template for the foundation pour (on the real 508 hardware order)
            self.add(section="HARDWARE", qty=q, size=f"{w}\"", length="", description=f"HFXT{w} HARDYFRAME TEMPLATE", unit="EA",
                     category="hardware_template", estimated=est, basis="one anchor template per Hardy Frame of this width",
                     sources=srcs[:10])


def _src(f: Fact) -> str:
    return f"p{f.page}{f' {f.mark}' if f.mark else ''}"


def build_order(facts: list[Fact], settings: ProjectSettings, warnings: list | None = None,
                interior_stud: dict | None = None) -> list[Line]:
    """interior_stud: level -> stud size for that level's interior partitions (user correction)."""
    extra = [x for x in ("HARDWARE", "HARDWARE - TYP. (VERIFY)") if x not in settings.levels]
    settings = settings.model_copy(update={"levels": settings.levels + extra})
    b = OrderBuilder(facts, settings, interior_stud)
    lines = b.build()
    if warnings is not None:
        warnings.extend(b.warnings)
    return lines
