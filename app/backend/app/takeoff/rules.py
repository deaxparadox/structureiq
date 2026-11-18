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
    p = parse_size(size)
    if not p:
        return (size or "").upper()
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
    p = parse_size(size) or (2, 6)
    if use in ("post", "beam", "header") and p[0] >= 4:
        return "#1 & BTR DF S4S"
    if p == (2, 4) or (p[0] == 2 and p[1] == 4):
        return "STD & BTR DF S4S"
    return "#2 & BTR DF S4S"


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
    def __init__(self, facts: list[Fact], settings: ProjectSettings):
        self.facts = facts
        self.s = settings
        self.lines: list[Line] = []
        self.warnings: list[str] = []
        self.levels = list(dict.fromkeys(settings.levels + [f.level.upper() for f in facts]))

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
        self._posts(by_kind)
        self._sheathing(by_kind)
        self._hardware(by_kind)
        self._blocking_allowance(by_kind)
        order = {lv: i for i, lv in enumerate(self.levels)}
        self.lines.sort(key=lambda l: order.get(l.section, 99))
        return self.lines

    # beams, headers, ridges, ledgers ...
    def _members(self, by_kind):
        groups = defaultdict(list)  # (level, size, desc, engineered) -> [(len, fact)]
        generic_headers = defaultdict(list)
        for kind in ("beam", "header", "ridge", "hip_valley", "ledger", "post"):
            for f in by_kind.get(kind, []):
                lv = f.level.upper()
                if kind == "header" and not parse_size(f.size):
                    generic_headers[lv].append(f)
                    continue
                if kind == "post" and not f.length_ft:
                    f = f.model_copy(update={"length_ft": self.height(lv)})
                if not parse_size(f.size) or not f.length_ft:
                    # never drop silently: an un-sized member is a missing order line
                    self.warnings.append(f"NOT ORDERED — {kind} {f.mark or ''} on p{f.page} ({f.level}): "
                                         f"{'size' if not parse_size(f.size) else 'length'} not found on the plans — add manually")
                    continue
                eng = is_engineered(f)
                desc = eng_desc(f) if eng else grade_for(f.size, "post" if kind == "post" else "beam")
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
                    cnt[stock_len(L + BEARING_FT)].append(f)
                if short:  # gang-cut short pieces of one size out of 12' stock
                    n = pack([L + BEARING_FT for L, _ in short], 12)
                    self.add(section=lv, qty=n, size=norm_size(size), length="12", description=desc, category=kind,
                             estimated=True, basis=f"{len(short)} short {kind}s gang-cut from 12' stock",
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
                    walls[lv]["2 X 4"] += add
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
                    self.add(section=lv, qty=n, size=f"{stud}-{pre}", length=str(h).zfill(2),
                             description=grade_for(stud, "stud").replace("& BTR ", ""), footage=round(bf(n, stud, h)),
                             category="stud_precut", estimated=True, basis=f"{lf:.0f} LF x {STUD_PER_LF_PRECUT}/LF @ {h}' plate", sources=srcs[lv])
                else:
                    self.add(section=lv, qty=n, size=stud, length=str(stock_len(h)), description=grade_for(stud, "stud"),
                             category="stud", estimated=True, basis=f"{lf:.0f} LF x {STUD_PER_LF_PRECUT}/LF, no precut for {h}' plate",
                             sources=srcs[lv])
                m = math.ceil(lf * STUD_PER_LF_LONG)
                self.add(section=lv, qty=m, size=stud, length=str(stock_len(h + 2)), description=grade_for(stud, "stud"),
                         category="stud_long", estimated=True, basis=f"kings/trimmers/corners {STUD_PER_LF_LONG}/LF", sources=srcs[lv])
        for f in by_kind.get("fascia", []):
            if f.lf:
                size = norm_size(f.size or "2x8")
                lf = round(f.lf * 1.1)
                self.add(section=f.level.upper(), qty=None, size=size, length=str(lf), description=(f.material or "FASCIA").upper(),
                         footage=round(bf(1, size, lf)), category="fascia/trim", estimated=True, basis=f"{f.lf:.0f} LF eave+rake +10%", sources=[_src(f)])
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
            self.add(section=lv, qty=n, size="4 X 10" if h == 10 else "4 X 8", length="",
                     description=(wall_spec or "15/32 STRUCT I PLYWOOD (EXTERIOR WALLS)").upper(), footage=n * sheet_sf, unit="SF",
                     category="sheathing_wall", estimated=True, basis=f"{lf:.0f} LF exterior wall x {h}' (all exterior walls sheathed) +5%",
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
            thick = re.search(r"\d+/\d+", f.material or f.size or "")
            self.add(section=f.level.upper(), qty=n, size=f"{sheet}{' X ' + thick.group() if thick else ''}", length="",
                     description=(f.material or f"{use} sheathing").upper(), footage=n * (40 if sheet == "4 X 10" else 32), unit="SF",
                     category=f"sheathing_{use}", estimated=True,
                     basis=f"{area:.0f} SF x {SHEATHING_WASTE[use]} waste / sheet", sources=[_src(f)])

    def _hardware(self, by_kind):
        agg = defaultdict(list)
        for kind in ("holdown", "strap", "hanger", "clip", "post_base", "post_cap", "anchor", "shear_panel"):
            for f in by_kind.get(kind, []):
                model = (f.model or f.mark or "").upper().strip()
                if not model:
                    continue
                agg[(f.level.upper() if kind == "shear_panel" else "HARDWARE", model, kind)].append(f)
        for (sec, model, kind), fs in agg.items():
            qty = sum(f.qty or 0 for f in fs)
            if not qty:
                continue
            if sec == "HARDWARE" and all(f.method in ("derived", "assumed") for f in fs):
                sec = "HARDWARE - TYP. (VERIFY)"
            prefix = "" if re.match(r"HFX|HARDY", model) else "SST: "
            self.add(section=sec, qty=math.ceil(qty), size="", length="", description=prefix + model, unit="EA",
                     category=f"hardware_{kind}", estimated=any(f.method not in ("read", "counted") for f in fs),
                     basis="; ".join(sorted({f.method for f in fs})), sources=[_src(f) for f in fs][:10])


def _src(f: Fact) -> str:
    return f"p{f.page}{f' {f.mark}' if f.mark else ''}"


def build_order(facts: list[Fact], settings: ProjectSettings, warnings: list | None = None) -> list[Line]:
    extra = [x for x in ("HARDWARE", "HARDWARE - TYP. (VERIFY)") if x not in settings.levels]
    settings = settings.model_copy(update={"levels": settings.levels + extra})
    b = OrderBuilder(facts, settings)
    lines = b.build()
    if warnings is not None:
        warnings.extend(b.warnings)
    return lines
