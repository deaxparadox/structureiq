"""Sheet-level primitives for the takeoff engine.

Everything here works in *display space*: PDF points (1/72") of the page as
it is shown on screen (after /Rotate is applied), origin top-left. All tools
the LLM sees use these coordinates, so whatever it reads off a gridded crop
can be passed straight back into measure/count/text tools.

Deterministic, no network. The LLM agent (agent.py) wraps these as tools.
"""
from __future__ import annotations

import base64
import collections
import io
import math
import re
from dataclasses import dataclass, field

import pymupdf
from PIL import Image, ImageDraw, ImageFont

# Max pixels on the long edge of any image we hand to a model. Larger images
# get downscaled by the providers anyway; keep crops sharp by cropping, not
# by sending whole 36x24" sheets.
MAX_IMAGE_PX = 2048

_SCALE_RE = re.compile(
    r"""(\d+(?:\s*/\s*\d+)?|\d+\s+\d+/\d+)\s*(?:"|''|”|IN\.?)\s*=\s*1\s*'?\s*-?\s*0?\s*"?""",
    re.I,
)


def _frac(s: str) -> float:
    s = s.strip()
    if " " in s:  # "1 1/2"
        a, b = s.split(None, 1)
        return float(a) + _frac(b)
    if "/" in s:
        n, d = s.split("/")
        return float(n) / float(d)
    return float(s)


def parse_scale(text: str) -> float | None:
    """'1/4" = 1'-0"' -> points per foot (18.0). None if not a scale string."""
    m = _SCALE_RE.search(text)
    if not m:
        return None
    inches_per_ft = _frac(re.sub(r"\s*/\s*", "/", m.group(1)))
    if inches_per_ft <= 0 or inches_per_ft > 3:
        return None
    return inches_per_ft * 72.0


def fmt_ft(feet: float) -> str:
    f = int(feet)
    inch = round((feet - f) * 12)
    if inch == 12:
        f, inch = f + 1, 0
    return f"{f}'-{inch}\""


@dataclass
class Word:
    text: str
    rect: pymupdf.Rect


@dataclass
class Sheet:
    """One PDF page, preprocessed for takeoff tools."""

    doc: pymupdf.Document
    index: int  # 0-based
    _lines: list[Word] | None = field(default=None, repr=False)
    _segs: list | None = field(default=None, repr=False)

    @property
    def page(self) -> pymupdf.Page:
        return self.doc[self.index]

    @property
    def size(self) -> tuple[float, float]:
        r = self.page.rect  # already rotated
        return r.width, r.height

    # ------------------------------------------------------------------ text
    def lines(self) -> list[Word]:
        """Text lines (spans joined) with display-space bboxes."""
        if self._lines is None:
            m = self.page.rotation_matrix
            out = []
            for b in self.page.get_text("dict")["blocks"]:
                for ln in b.get("lines", []):
                    t = "".join(s["text"] for s in ln["spans"]).strip()
                    if t:
                        out.append(Word(t, pymupdf.Rect(ln["bbox"]) * m))
            self._lines = out
        return self._lines

    def text_chars(self) -> int:
        return sum(len(w.text) for w in self.lines())

    def find_text(self, pattern: str, region: pymupdf.Rect | None = None, limit: int = 200) -> list[Word]:
        rx = re.compile(pattern, re.I)
        out = []
        for w in self.lines():
            if region is not None and not region.intersects(w.rect):
                continue
            if rx.search(w.text):
                out.append(w)
                if len(out) >= limit:
                    break
        return out

    def text_in(self, region: pymupdf.Rect) -> str:
        """Reading-order-ish text dump of a region (top-to-bottom, left-to-right)."""
        ws = [w for w in self.lines() if region.intersects(w.rect)]
        ws.sort(key=lambda w: (round(w.rect.y0 / 4), w.rect.x0))
        return "\n".join(f"[{w.rect.x0:.0f},{w.rect.y0:.0f}] {w.text}" for w in ws)

    def scales(self) -> list[tuple[float, pymupdf.Rect, str]]:
        """All scale annotations on the sheet: (pts_per_ft, bbox, text)."""
        out = []
        for w in self.lines():
            s = parse_scale(w.text)
            if s:
                out.append((s, w.rect, w.text))
        return out

    def scale_near(self, x: float, y: float) -> float | None:
        """Scale annotation closest *below* a point (view titles sit under views);
        falls back to the most common scale on the sheet."""
        sc = self.scales()
        if not sc:
            return None
        below = [s for s in sc if s[1].y0 >= y - 20]
        pool = below or sc
        best = min(pool, key=lambda s: math.hypot((s[1].x0 + s[1].x1) / 2 - x, s[1].y0 - y))
        common = collections.Counter(round(s[0], 3) for s in sc).most_common(1)[0][0]
        return best[0] if below else common

    # --------------------------------------------------------------- vectors
    def segments(self):
        """Straight segments: (x0,y0,x1,y1,length_pt,stroke_width,dashed)."""
        if self._segs is None:
            m = self.page.rotation_matrix
            out = []
            by_layer = collections.defaultdict(list)
            for d in self.page.get_drawings():
                w = d.get("width") or 0.0
                dashed = bool(d.get("dashes")) and d.get("dashes") not in ("[] 0", "[] 0.0")
                layer = d.get("layer") or ""
                for it in d["items"]:
                    if it[0] in ("l", "c"):  # curves: chord is good enough for lengths of arcs drawn as beziers
                        a, b = it[1] * m, it[-1] * m
                        segs = [(a.x, a.y, b.x, b.y)]
                    elif it[0] == "re":
                        r = it[1] * m
                        segs = [(r.x0, r.y0, r.x1, r.y0), (r.x1, r.y0, r.x1, r.y1),
                                (r.x0, r.y1, r.x1, r.y1), (r.x0, r.y0, r.x0, r.y1)]
                    elif it[0] == "qu":
                        q = it[1] * m
                        segs = [(q.ul.x, q.ul.y, q.ur.x, q.ur.y), (q.ur.x, q.ur.y, q.lr.x, q.lr.y),
                                (q.lr.x, q.lr.y, q.ll.x, q.ll.y), (q.ll.x, q.ll.y, q.ul.x, q.ul.y)]
                    else:
                        continue
                    for (x0, y0, x1, y1) in segs:
                        seg = (x0, y0, x1, y1, math.hypot(x1 - x0, y1 - y0), w, dashed)
                        out.append(seg)
                        by_layer[layer].append(seg)
            self._segs = out
            self._by_layer = dict(by_layer)
        return self._segs

    def layer_segments(self, layers: list[str] | None) -> list:
        """Segments restricted to CAD layers (PDF optional-content names, case-insensitive
        substring match). None = all segments."""
        self.segments()
        if not layers:
            return self._segs
        want = [l.lower() for l in layers]
        out = []
        for name, segs in self._by_layer.items():
            if any(w == name.lower() or w in name.lower() for w in want):
                out += segs
        return out

    def layer_summary(self, region: pymupdf.Rect | None = None, pts_per_ft: float = 18.0) -> list[dict]:
        """Per CAD layer: segment count, total drawn length (ft at pts_per_ft) and bbox,
        inside region. Layers exported from CAD (WALLS, BEAM, HOLDOWN, s-arrow...) let
        quantities be measured from exactly the right linework."""
        self.segments()
        rows = []
        for name, segs in self._by_layer.items():
            sel = [s for s in segs if region is None or (region.contains(pymupdf.Point(s[0], s[1])) and region.contains(pymupdf.Point(s[2], s[3])))]
            if not sel:
                continue
            xs = [v for s in sel for v in (s[0], s[2])]
            ys = [v for s in sel for v in (s[1], s[3])]
            rows.append({"layer": name or "(none)", "segments": len(sel), "length_ft": round(sum(s[4] for s in sel) / pts_per_ft, 1),
                         "bbox": [round(min(xs)), round(min(ys)), round(max(xs)), round(max(ys))]})
        rows.sort(key=lambda r: -r["segments"])
        return rows

    def lines_near_label(self, label: Word, max_dist: float = 30, min_len: float = 30, layers: list[str] | None = None):
        """Long straight lines running parallel to a member label and passing
        alongside it — the member a label names is usually drawn right there.
        Returns [(dist, start, end, length_pt, width, dashed)] nearest first."""
        r = label.rect
        horiz = r.width >= r.height
        cx, cy = (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2
        out = []
        for x0, y0, x1, y1, L, w, dashed in self.layer_segments(layers):
            if L < min_len:
                continue
            if horiz and abs(y0 - y1) < 1:
                lo, hi = sorted((x0, x1))
                d = abs(y0 - cy)
                if lo - 5 <= cx <= hi + 5 and d < max_dist:
                    out.append((round(d, 1), round(lo, 1), round(hi, 1), round(L, 1), round(w, 2), dashed))
            elif not horiz and abs(x0 - x1) < 1:
                lo, hi = sorted((y0, y1))
                d = abs(x0 - cx)
                if lo - 5 <= cy <= hi + 5 and d < max_dist:
                    out.append((round(d, 1), round(lo, 1), round(hi, 1), round(L, 1), round(w, 2), dashed))
        return sorted(set(out))

    def wall_census(self, region: pymupdf.Rect, pts_per_ft: float, min_len_ft: float = 1.0, layers: list[str] | None = None) -> dict:
        """Estimate wall linear footage inside a region by pairing parallel,
        overlapping, solid straight lines whose separation matches a stud wall
        thickness (2x4 = 3.5", 2x6 = 5.5", 2x8 = 7.25"). Noisy (±15-20%):
        dimension lines, footings and beams can pair too — treat as an
        estimate and sanity-check against the drawing."""
        H, V = [], []
        min_len = min_len_ft * pts_per_ft
        for x0, y0, x1, y1, L, w, dashed in self.layer_segments(layers):
            if dashed or L < min_len:
                continue
            if not (region.contains(pymupdf.Point(x0, y0)) and region.contains(pymupdf.Point(x1, y1))):
                continue
            if abs(y0 - y1) < 0.5:
                H.append((round(y0, 1), round(min(x0, x1), 1), round(max(x0, x1), 1)))
            elif abs(x0 - x1) < 0.5:
                V.append((round(x0, 1), round(min(y0, y1), 1), round(max(y0, y1), 1)))
        classes = {"2x4": (3.0, 4.75), "2x6": (4.75, 7.0), "2x8": (7.0, 8.0)}  # drawn thickness varies by drafter
        res = collections.Counter()
        for group in (H, V):
            group = sorted(set(group))
            for i, (c1, l1, h1) in enumerate(group):
                for c2, l2, h2 in group[i + 1:]:
                    d_in = (c2 - c1) / pts_per_ft * 12
                    if d_in > 8:
                        break
                    ov = min(h1, h2) - max(l1, l2)
                    if ov < min_len:
                        continue
                    for k, (lo, hi) in classes.items():
                        if lo <= d_in <= hi:
                            res[k] += ov / pts_per_ft
        return {k: round(v, 1) for k, v in res.items()}

    def symbol_census(self, region: pymupdf.Rect | None = None, max_size: float = 20, gap: float = 3, layers: list[str] | None = None):
        """Group small *filled* vector shapes into glyph clusters and bucket them
        by (w,h,parts) signature. Plan symbols (hold-downs, posts, straps) are
        drawn as identical filled glyphs, so identical signatures = same symbol.
        Returns [{sig, count, samples:[(x,y)...]}] most frequent first."""
        m = self.page.rotation_matrix
        rs = []
        want = [l.lower() for l in layers] if layers else None
        for d in self.page.get_drawings():
            if want and not any(w in (d.get("layer") or "").lower() for w in want):
                continue
            if d.get("fill") is None and not want:
                continue
            r = d["rect"] * m
            if r.width > max_size or r.height > max_size:
                continue
            if region is not None and not region.contains(r):
                continue
            rs.append(pymupdf.Rect(r))
        clusters: list[dict] = []
        for r in rs:
            grown = pymupdf.Rect(r.x0 - gap, r.y0 - gap, r.x1 + gap, r.y1 + gap)
            hits = [c for c in clusters if c["r"].intersects(grown)]
            if hits:
                base = hits[0]
                base["r"] |= r
                base["n"] += 1
                for h in hits[1:]:
                    base["r"] |= h["r"]
                    base["n"] += h["n"]
                    clusters.remove(h)
            else:
                clusters.append({"r": pymupdf.Rect(r), "n": 1})
        buckets = collections.defaultdict(list)
        for c in clusters:
            r = c["r"]
            sig = (round(r.width), round(r.height), c["n"])
            buckets[sig].append((round((r.x0 + r.x1) / 2), round((r.y0 + r.y1) / 2)))
        out = [
            {"sig": f"{w}x{h}pt/{n}parts", "count": len(v), "samples": v[:60]}
            for (w, h, n), v in buckets.items()
        ]
        out.sort(key=lambda b: -b["count"])
        return out

    # ---------------------------------------------------------------- images
    def render(
        self,
        region: pymupdf.Rect | None = None,
        max_px: int = MAX_IMAGE_PX,
        grid_ft: float | None = None,
        pts_per_ft: float | None = None,
        marks: list[tuple[float, float, str]] | None = None,
    ) -> tuple[bytes, dict]:
        """Render a region to PNG, downscaled so the long edge <= max_px.

        Overlays a coordinate grid labelled in *display-space points* (so the
        model can point at things) — every ~100pt by default, or every
        `grid_ft` feet when a scale is known. `marks` draws numbered dots at
        given points (set-of-marks prompting)."""
        page = self.page
        full = page.rect
        region = (region or full) & full
        if region.is_empty:
            raise ValueError("empty region")
        zoom = min(max_px / region.width, max_px / region.height, 300 / 72)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=region, alpha=False)
        img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
        draw = ImageDraw.Draw(img)
        try:
            font = ImageFont.load_default(size=max(12, int(img.width / 110)))
        except TypeError:  # older Pillow
            font = ImageFont.load_default()
        step = (grid_ft * pts_per_ft) if (grid_ft and pts_per_ft) else _nice_step(region)
        if step:
            k0 = math.ceil(region.x0 / step)
            while k0 * step < region.x1:
                x = (k0 * step - region.x0) * zoom
                draw.line([(x, 0), (x, img.height)], fill=(255, 60, 60), width=1)
                draw.text((x + 2, 2), f"{k0 * step:.0f}", fill=(220, 0, 0), font=font)
                k0 += 1
            k0 = math.ceil(region.y0 / step)
            while k0 * step < region.y1:
                y = (k0 * step - region.y0) * zoom
                draw.line([(0, y), (img.width, y)], fill=(60, 60, 255), width=1)
                draw.text((2, y + 2), f"{k0 * step:.0f}", fill=(0, 0, 220), font=font)
                k0 += 1
        for (mx, my, label) in marks or []:
            px, py = (mx - region.x0) * zoom, (my - region.y0) * zoom
            rad = max(6, img.width // 250)
            draw.ellipse([px - rad, py - rad, px + rad, py + rad], outline=(255, 0, 255), width=2)
            draw.text((px + rad + 1, py - rad), label, fill=(200, 0, 200), font=font)
        buf = io.BytesIO()
        img.save(buf, "PNG", optimize=True)
        meta = {
            "page": self.index + 1,
            "region": [round(v, 1) for v in region],
            "px": [img.width, img.height],
            "px_per_pt": round(zoom, 3),
            "grid_step_pt": round(step, 1) if step else None,
        }
        return buf.getvalue(), meta


def _nice_step(region: pymupdf.Rect) -> float:
    span = max(region.width, region.height)
    for s in (10, 25, 50, 100, 200, 250, 500):
        if span / s <= 14:
            return s
    return 500


def png_b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def open_pdf(path: str) -> pymupdf.Document:
    return pymupdf.open(path)
