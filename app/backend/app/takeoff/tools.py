"""Tools exposed to the takeoff agent, plus the dispatcher.

Each tool returns (text, png_bytes_or_None). Coordinates are display-space
PDF points (see sheet.py). Tool results are kept compact: the model's context
is the scarce resource on 30-70 sheet plan sets.
"""
from __future__ import annotations

import json
import math
import re

import pymupdf
from pydantic import ValidationError

from .schema import Fact, ProjectSettings
from .sheet import Sheet, fmt_ft

_REGION = {
    "x0": {"type": "number"}, "y0": {"type": "number"},
    "x1": {"type": "number"}, "y1": {"type": "number"},
}


def _fn(name, desc, props, required):
    return {
        "type": "function", "name": name, "description": desc,
        "parameters": {"type": "object", "properties": props, "required": required, "additionalProperties": False},
        "strict": False,
    }


TOOLS = [
    _fn("view", "Render a region of a sheet as an image with a coordinate grid labelled in page points. Use a whole sheet first (omit region) to orient, then zoom: a region ~400-700pt wide is legible for callouts and symbols.",
        {"page": {"type": "integer"}, **_REGION,
         "marks": {"type": "array", "description": "Optional points to circle+label on the image (set-of-marks), e.g. symbol_census samples", "items": {"type": "array", "items": {}}}},
        ["page"]),
    _fn("read_text", "Exact text (from the PDF text layer) inside a region, with [x,y] of each line. Use for schedules, legends, notes, title blocks. Omit region for the whole sheet (may be long).",
        {"page": {"type": "integer"}, **_REGION, "max_chars": {"type": "integer"}}, ["page"]),
    _fn("find_text", "Regex search over the text layer of one sheet (page) or all sheets (page=0). Returns matches with coordinates. Case-insensitive.",
        {"page": {"type": "integer"}, "pattern": {"type": "string"}}, ["page", "pattern"]),
    _fn("member_lengths", "For every text label matching `pattern` on a sheet, list the long straight drawn lines running parallel to and alongside that label, with lengths in feet at the sheet scale. Beams/headers are drawn as a pair of parallel lines next to their label: the member length is usually the length of those lines. Optional layers filter (e.g. ['BEAM']); beam layers are often drawn as dashed fragments, so if the filtered call finds no lines, use the unfiltered result. Verify ambiguous ones visually.",
        {"page": {"type": "integer"}, "pattern": {"type": "string"}, "pts_per_ft": {"type": "number", "description": "Override scale (points per foot); default = scale annotation nearest the label"},
         "layers": {"type": "array", "items": {"type": "string"}}},
        ["page", "pattern"]),
    _fn("measure", "Distance between two points on a sheet, in feet, using the sheet scale (or pts_per_ft). For polylines pass several points: returns total length.",
        {"page": {"type": "integer"}, "points": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}}, "pts_per_ft": {"type": "number"}},
        ["page", "points"]),
    _fn("symbol_census", "Cluster small vector glyphs in a region (default whole sheet) and count identical ones. Pass layers (e.g. ['HOLDOWN']) to count only that CAD layer's glyphs (then unfilled glyphs count too). Plan symbols (hold-downs, posts, straps, anchor bolts) are identical vector glyphs, so this gives EXACT counts once you know which signature is which symbol. Identify signatures by viewing a few samples with `view(marks=...)` and comparing to the legend.",
        {"page": {"type": "integer"}, **_REGION, "max_size": {"type": "number"}, "layers": {"type": "array", "items": {"type": "string"}}}, ["page"]),
    _fn("plan_views", "Find the plan views on a sheet (region, title, scale, level hint) — use their regions for measure_walls.",
        {"page": {"type": "integer"}}, ["page"]),
    _fn("layers", "List the CAD layers present in a region of a vector sheet (from the PDF's optional content): segment count, drawn length (ft) and bbox per layer. Many CAD-exported plans keep layers like WALLS / NEW-WALL / BEAM / HOLDOWN / s-arrow / EXT-FOUN-LINE / BLOCKING — use them to target measurements and counts.",
        {"page": {"type": "integer"}, **_REGION, "pts_per_ft": {"type": "number"}}, ["page"]),
    _fn("measure_walls", "Measure wall centerline linear feet in ONE plan view (region), from the vector linework: picks the wall line style automatically, bridges door/window openings, closes the building outline and splits exterior vs interior per building. Accurate to ~±3% for exterior walls on vector plans. Returns an overlay image (exterior red, interior blue, bridged openings dashed) — CHECK it. Interior partitions are often NOT drawn on structural sheets: if the set has architectural floor plans, measure walls there too. Drawn thickness is only a hint of stud size; take stud sizes from notes/legend.",
        {"page": {"type": "integer"}, **_REGION, "pts_per_ft": {"type": "number"}, "opening_gap_ft": {"type": "number", "description": "max opening width to bridge (default 8)"}},
        ["page", "x0", "y0", "x1", "y1"]),
    _fn("record", "Record takeoff facts (append). Call as you go — one call per sheet/topic is fine. Each fact must cite page + evidence. Do NOT apply waste, bearing allowance or stock-length rounding: record what the plan shows.",
        {"facts": {"type": "array", "items": Fact.model_json_schema()}}, ["facts"]),
    _fn("delete_facts", "Delete previously recorded facts by id (use when you find a fact was wrong or double counted, then record the corrected fact). NEVER leave a superseded fact in place — every remaining fact is ordered.",
        {"ids": {"type": "array", "items": {"type": "integer"}}, "reason": {"type": "string"}}, ["ids", "reason"]),
    _fn("list_facts", "List recorded facts (id, kind, level, size, mark, qty/length/extent) — use to review for duplicates/gaps before finishing.",
        {"kind": {"type": "string", "description": "optional filter"}}, []),
    _fn("set_project", "Set/merge project-wide settings (levels, plate heights per level, grades, sill treatment, pitch, notes about assumptions/conflicts).",
        {"settings": ProjectSettings.model_json_schema()}, ["settings"]),
    _fn("finish", "Call when the takeoff is complete. Summarize coverage and the main uncertainties.",
        {"summary": {"type": "string"}}, ["summary"]),
]


def _overlay_walls(png: bytes, region: pymupdf.Rect, r: dict) -> bytes:
    import io

    from PIL import Image, ImageDraw
    img = Image.open(io.BytesIO(png)).convert("RGB")
    z = img.width / region.width
    dr = ImageDraw.Draw(img)
    for seg, det in zip(r["segments"], r["segments_detail"]):
        x0, y0, x1, y1 = [(v - (region.x0 if i % 2 == 0 else region.y0)) * z for i, v in enumerate(seg[:4])]
        color = (230, 0, 0) if det["ext"] else (0, 90, 230)
        dr.line([(x0, y0), (x1, y1)], fill=color, width=4 if not det["bridged_ft"] else 2)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


class ToolBox:
    def __init__(self, doc: pymupdf.Document, pages: list[int] | None = None):
        self.doc = doc
        self.sheets = {i + 1: Sheet(doc, i) for i in range(doc.page_count)}
        self.allowed = set(pages) if pages else set(self.sheets)
        self.facts: list[Fact] = []
        self.settings = ProjectSettings()
        self.finished: str | None = None
        self.calls = 0

    # -------------------------------------------------------------- helpers
    def _sheet(self, page: int) -> Sheet:
        if page not in self.sheets:
            raise ValueError(f"page {page} does not exist (1..{len(self.sheets)})")
        return self.sheets[page]

    @staticmethod
    def _region(a) -> pymupdf.Rect | None:
        if all(k in a and a[k] is not None for k in ("x0", "y0", "x1", "y1")):
            return pymupdf.Rect(a["x0"], a["y0"], a["x1"], a["y1"])
        return None

    def sheet_index(self) -> str:
        """Compact overview of every sheet, given to the model up front."""
        rows = []
        for n, s in self.sheets.items():
            if n not in self.allowed:
                continue
            ws = s.lines()
            # titles: the largest-font-ish / longest uppercase lines are a decent proxy; keep it cheap
            titles = [w.text for w in ws if re.search(r"(PLAN|FRAMING|FOUNDATION|SCHEDULE|NOTES|DETAILS?|SECTION|ELEVATION)", w.text) and len(w.text) < 60]
            sc = sorted({t for _, _, t in s.scales()})[:3]
            rows.append(f"p{n}: {s.size[0]:.0f}x{s.size[1]:.0f}pt, {s.text_chars()} chars text, scales={sc}, titles={list(dict.fromkeys(titles))[:8]}")
        return "\n".join(rows)

    # ------------------------------------------------------------- dispatch
    def call(self, name: str, args: dict) -> tuple[str, bytes | None]:
        self.calls += 1
        try:
            fn = getattr(self, f"t_{name}")
        except AttributeError:
            return f"ERROR: unknown tool {name}", None
        try:
            return fn(**args)
        except ValidationError as e:
            return f"ERROR: invalid arguments: {e.errors()[:5]}", None
        except Exception as e:  # tool errors go back to the model, not up the stack
            return f"ERROR: {type(e).__name__}: {e}", None

    def t_view(self, page, x0=None, y0=None, x1=None, y1=None, marks=None):
        s = self._sheet(page)
        region = self._region(dict(x0=x0, y0=y0, x1=x1, y1=y1))
        mk = []
        for i, m in enumerate(marks or []):
            if len(m) >= 2:
                mk.append((float(m[0]), float(m[1]), str(m[2]) if len(m) > 2 else str(i + 1)))
        png, meta = s.render(region, marks=mk)
        return json.dumps(meta), png

    def t_read_text(self, page, x0=None, y0=None, x1=None, y1=None, max_chars=12000):
        s = self._sheet(page)
        region = self._region(dict(x0=x0, y0=y0, x1=x1, y1=y1)) or s.page.rect
        txt = s.text_in(region)
        if not txt:
            return "(no text layer in this region — it may be scanned/raster; use view)", None
        return txt[: max_chars or 12000] + ("\n...(truncated)" if len(txt) > (max_chars or 12000) else ""), None

    def t_find_text(self, page, pattern):
        pages = [page] if page else sorted(self.allowed)
        out = []
        for p in pages:
            for w in self._sheet(p).find_text(pattern):
                out.append(f"p{p} [{w.rect.x0:.0f},{w.rect.y0:.0f},{w.rect.x1:.0f},{w.rect.y1:.0f}] {w.text}")
                if len(out) >= 300:
                    return "\n".join(out) + "\n...(300+ matches, narrow the pattern)", None
        return ("\n".join(out) or "no matches"), None

    def t_member_lengths(self, page, pattern, pts_per_ft=None, layers=None):
        s = self._sheet(page)
        out = []
        for w in s.find_text(pattern, limit=120):
            cx, cy = (w.rect.x0 + w.rect.x1) / 2, (w.rect.y0 + w.rect.y1) / 2
            scale = pts_per_ft or s.scale_near(cx, cy) or 18.0
            cands = s.lines_near_label(w, max_dist=max(20, 1.6 * scale), min_len=1.5 * scale, layers=layers)
            lens = []
            for d, lo, hi, L, wid, dashed in cands[:6]:
                lens.append(f"{fmt_ft(L / scale)} (d={d:.0f}pt, {lo:.0f}..{hi:.0f}{', dashed' if dashed else ''})")
            out.append(f"'{w.text}' @[{cx:.0f},{cy:.0f}] {'H' if w.rect.width >= w.rect.height else 'V'} scale={scale:g}pt/ft: " + ("; ".join(lens) or "no parallel lines found"))
        return ("\n".join(out) or "no labels match"), None

    def t_measure(self, page, points, pts_per_ft=None):
        s = self._sheet(page)
        if len(points) < 2:
            return "ERROR: need >= 2 points", None
        scale = pts_per_ft or s.scale_near(points[0][0], points[0][1]) or 18.0
        tot = sum(math.dist(points[i], points[i + 1]) for i in range(len(points) - 1))
        return f"{tot / scale:.2f} ft ({fmt_ft(tot / scale)}) at {scale:g} pt/ft", None

    def t_symbol_census(self, page, x0=None, y0=None, x1=None, y1=None, max_size=20, layers=None):
        s = self._sheet(page)
        res = s.symbol_census(self._region(dict(x0=x0, y0=y0, x1=x1, y1=y1)), max_size=max_size or 20, layers=layers)
        res = [b for b in res if not b["sig"].startswith("0x0")][:25]
        return json.dumps(res), None

    def t_plan_views(self, page):
        from .walls import find_plan_views
        views = find_plan_views(self._sheet(page).page)
        return json.dumps([{"region": [round(v) for v in x["region"]], "title": x["title"], "pts_per_ft": x["pts_per_ft"],
                            "level_hint": x.get("level_hint")} for x in views]) or "[]", None

    def t_layers(self, page, x0=None, y0=None, x1=None, y1=None, pts_per_ft=None):
        s = self._sheet(page)
        rows = s.layer_summary(self._region(dict(x0=x0, y0=y0, x1=x1, y1=y1)), pts_per_ft or 18.0)
        if len(rows) <= 1 and (not rows or rows[0]["layer"] == "(none)"):
            return "this sheet has no CAD layers (flattened PDF) — use line styles/visual checks instead", None
        return json.dumps(rows[:60]), None

    def t_measure_walls(self, page, x0, y0, x1, y1, pts_per_ft=None, opening_gap_ft=8.0):
        from .walls import measure_walls
        s = self._sheet(page)
        region = pymupdf.Rect(x0, y0, x1, y1)
        scale = pts_per_ft or s.scale_near((x0 + x1) / 2, (y0 + y1) / 2) or 18.0
        r = measure_walls(s.page, region, scale, opening_gap_ft=opening_gap_ft or 8.0)
        marks_png, _ = s.render(region)
        png = _overlay_walls(marks_png, region, r)
        out = {k: r[k] for k in ("totals", "lf_by_thickness", "notes", "pts_per_ft")}
        out["buildings"] = [{k: b[k] for k in ("ext_lf", "int_lf", "bbox", "size_ft")} for b in r["buildings"]]
        return json.dumps(out), png

    def t_record(self, facts):
        ok, bad, ids = 0, [], []
        for f in facts:
            try:
                fact = Fact.model_validate({**f, "id": None})
                self._next_id = getattr(self, "_next_id", 0) + 1
                fact.id = self._next_id
                self.facts.append(fact)
                ids.append(fact.id)
                ok += 1
            except ValidationError as e:
                bad.append(str(e.errors()[0])[:200])
        msg = f"recorded {ok} facts as ids {ids[0] if ids else '-'}..{ids[-1] if ids else '-'} (total {len(self.facts)})"
        if bad:
            msg += f"; {len(bad)} rejected: " + " | ".join(bad[:5])
        return msg, None

    def t_delete_facts(self, ids, reason=""):
        ids = set(int(i) for i in ids)
        before = len(self.facts)
        self.deleted = getattr(self, "deleted", []) + [f.model_dump() | {"_reason": reason} for f in self.facts if f.id in ids]
        self.facts = [f for f in self.facts if f.id not in ids]
        return f"deleted {before - len(self.facts)} facts (total {len(self.facts)})", None

    def t_list_facts(self, kind=None):
        rows = []
        for f in self.facts:
            if kind and f.kind != kind:
                continue
            rows.append(f"#{f.id} {f.kind} {f.level} {f.mark or ''} {f.size or f.model or ''} qty={f.qty:g} L={f.length_ft} ext={f.extent_ft} @{f.spacing_in} ply={f.ply} lf={f.lf} p{f.page}")
        return ("\n".join(rows) or "none")[:15000], None

    def t_set_project(self, settings):
        cur = self.settings.model_dump()
        for k, v in settings.items():
            if v in (None, [], {}):
                continue
            if isinstance(cur.get(k), dict) and isinstance(v, dict):
                cur[k].update(v)
            elif isinstance(cur.get(k), list) and isinstance(v, list):
                cur[k] = list(dict.fromkeys(cur[k] + v))
            else:
                cur[k] = v
        self.settings = ProjectSettings.model_validate(cur)
        return "ok: " + self.settings.model_dump_json(exclude_none=True)[:600], None

    def t_finish(self, summary):
        self.finished = summary
        return "done", None
