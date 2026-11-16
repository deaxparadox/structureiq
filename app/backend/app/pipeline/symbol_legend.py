"""
PDF-vector symbol-legend hardware counter.

Some structural firms mark hardware locations (hold-downs, in the one real
case this was built against) on a plan with pure icon symbols and never
write the model name as text at each location -- only once, in an on-sheet
LEGEND ("DENOTES SIMP. HDU2 HOLDOWN", one row per model, each row pairing a
small vector icon with its label). Confirmed real case: 508 Via De La Paz's
real foundation plan (docs/pipeline-findings.md §41) -- neither OCR nor
Gemini vision can read a quantity that was never written as text, and full-
page vision counting undercounts badly even when told what to look for
(confirmed 8/22 on the most common model). The only way to get a real count
is to recognize the same vector-icon shape repeated across the sheet.

This module is self-calibrating per-document: it does not hardcode any
firm's shape, size, or CAD layer convention. It reads whatever legend a
given PDF page has, learns each entry's exact vector signature (stroke
operator pattern, or fill-piece count + aspect ratio when the icon has no
stroke outline), and uses that signature -- not a hardcoded one -- to scan
the rest of the page for matches. A page with no such legend returns {} and
changes nothing; existing OCR/Vision/schedule-table extraction still runs.

Requires PyMuPDF (fitz). Degrades to {} gracefully if unavailable.
"""
from __future__ import annotations

import math
import re

try:
    import fitz
    _FITZ_AVAILABLE = True
except ImportError:
    _FITZ_AVAILABLE = False

# "DENOTES SIMP. HDU2 HOLDOWN" / "DENOTES HDU4 HOLD-DOWN" / "... HOLD DOWN" --
# the hyphen/space is optional and, critically, "HOLDOWN" itself contracts to
# a single D (HOLD+OWN), not HOLD+DOWN -- a naive HOLD[\s-]?DOWN pattern
# silently matches nothing on the single most common spelling.
_LEGEND_PATTERN = re.compile(
    r"DENOTES\s+(?:SIMP\.?\s+)?([A-Z]{2,5}\d{1,3}[A-Z]?)\s+HOLD\s*-?\s*(?:DOWN|OWN)\b",
    re.IGNORECASE,
)

# How close two drawing items' rects must be (in PDF points) to be treated as
# pieces of the same icon/instance. Calibrated against the one real project
# this was validated on (icons ~6-16pt across); a gap this small only
# bridges pieces of one hand-drawn symbol, never two separate hold-downs.
_PIECE_GAP = 1.5

# Multi-fill icons (e.g. a 12-piece asterisk) cluster into instances with a
# looser gap than individual pieces sit apart from each other within one
# icon, but still far short of real-world hold-down spacing.
_INSTANCE_GAP = 10.0


def _ops(item: dict) -> list[str]:
    return [it[0] for it in item["items"]]


def _rects_overlap(r1, r2, pad: float = _PIECE_GAP) -> bool:
    return not (
        r1.x1 + pad < r2.x0 or r2.x1 + pad < r1.x0
        or r1.y1 + pad < r2.y0 or r2.y1 + pad < r1.y0
    )


def _union_rect(items: list[dict]):
    rect = items[0]["rect"]
    for it in items[1:]:
        rect = rect | it["rect"]
    return rect


def _find_legend_rows(page) -> list[dict]:
    """Return [{"model": str, "text_rect": Rect}] for every legend row found."""
    text = page.get_text("text")
    rows = []
    for m in _LEGEND_PATTERN.finditer(text):
        model = m.group(1).upper()
        hits = page.search_for(m.group(0))
        if hits:
            rows.append({"model": model, "text_rect": hits[0]})
    return rows


def _icon_group_for_row(all_drawings: list[dict], text_rect, max_dist: float = 250.0) -> list[dict]:
    """Find the vector-path group forming the icon next to one legend row.

    A legend row's icon sits *before* its label in reading order, not just
    "nearby" -- a euclidean-nearest search can latch onto an unrelated small
    mark that happens to sit closer to the text's far edge (confirmed real
    failure mode). Reading direction is inferred from the text rect's own
    aspect ratio (tall-narrow => reads top-to-bottom, icon sits above it;
    wide-short => reads left-to-right, icon sits to its left) and only
    candidates strictly before the text along that axis are considered.

    Among those, start from the single small, icon-sized drawing item
    closest to the legend text, then flood-fill outward to every other item
    within _PIECE_GAP of anything already collected -- this picks up every
    piece of a multi-piece icon (e.g. a 16-wedge filled circle) without
    reaching into a neighbouring legend row's icon, since different rows'
    icons are much farther apart than _PIECE_GAP.
    """
    vertical_text = text_rect.height > text_rect.width

    def gap_before_text(r):
        if vertical_text:
            if r.y1 > text_rect.y0:
                return None
            along = text_rect.y0 - r.y1
            cross = max(text_rect.x0 - r.x1, r.x0 - text_rect.x1, 0)
        else:
            if r.x1 > text_rect.x0:
                return None
            along = text_rect.x0 - r.x1
            cross = max(text_rect.y0 - r.y1, r.y0 - text_rect.y1, 0)
        return along + cross

    def icon_sized(d):
        r = d["rect"]
        return max(r.width, r.height) <= 25.0

    scored = []
    for d in all_drawings:
        if not icon_sized(d):
            continue
        g = gap_before_text(d["rect"])
        if g is not None and g <= max_dist:
            scored.append((g, d))
    if not scored:
        return []
    seed = min(scored, key=lambda t: t[0])[1]
    candidates = [d for _, d in scored]

    group = [seed]
    frontier = [seed]
    remaining = [d for d in candidates if d is not seed]
    while frontier and remaining:
        current = frontier.pop()
        still_remaining = []
        for d in remaining:
            if _rects_overlap(current["rect"], d["rect"]):
                group.append(d)
                frontier.append(d)
            else:
                still_remaining.append(d)
        remaining = still_remaining
    return group


def _signature(group: list[dict]) -> dict | None:
    """Distill a vector-icon group into a comparable, firm-agnostic signature."""
    strokes = [d for d in group if d["type"] == "s"]
    fills = [d for d in group if d["type"] in ("f", "fs")]
    if strokes:
        biggest = max(strokes, key=lambda d: len(d["items"]))
        ops = _ops(biggest)
        if len(ops) < 3:
            return None
        if all(o == "c" for o in ops):
            kind = "curve_stroke"
        elif all(o == "l" for o in ops):
            kind = "line_stroke"
        else:
            return None
        ref_rect = biggest["rect"]
        return {
            "kind": kind,
            "point_count": len(ops),
            "fill_piece_count": len(fills),
            "max_dim": max(ref_rect.width, ref_rect.height),
        }
    if fills:
        rect = _union_rect(fills)
        if rect.width <= 0 or rect.height <= 0:
            return None
        point_counts = {len(_ops(f)) for f in fills}
        return {
            "kind": "fill_only",
            "piece_count": len(fills),
            "point_count": max(point_counts) if len(point_counts) == 1 else None,
            "area": rect.width * rect.height,
        }
    return None


def _scan_for_signature(all_drawings: list[dict], signature: dict, exclude_rects: list) -> list:
    """Return the list of instance rects on the page matching `signature`,
    excluding anything inside one of `exclude_rects` (every legend row's own
    reference icon, not just this signature's -- a different row's icon can
    otherwise coincidentally match this signature too, e.g. two icons built
    from same-sized 6-point fill pieces)."""
    def excluded(rect) -> bool:
        return any(_rects_overlap(rect, ex, pad=0.0) for ex in exclude_rects)

    if signature["kind"] in ("curve_stroke", "line_stroke"):
        want_curve = signature["kind"] == "curve_stroke"
        want_count = signature["point_count"]
        want_fill_pieces = signature["fill_piece_count"]
        max_dim = signature["max_dim"]
        all_fills = [d for d in all_drawings if d["type"] in ("f", "fs")]
        instances = []
        for d in all_drawings:
            if d["type"] != "s":
                continue
            r = d["rect"]
            if not (max_dim / 4.0 <= max(r.width, r.height) <= max_dim * 4.0):
                continue
            ops = _ops(d)
            if len(ops) != want_count:
                continue
            is_curve = all(o == "c" for o in ops)
            is_line = all(o == "l" for o in ops)
            if want_curve and not is_curve:
                continue
            if not want_curve and not is_line:
                continue
            # The stroke's own point-count can coincidentally match something
            # unrelated elsewhere on the sheet (a callout bubble, a hatch
            # tick) -- confirmed real false positives. Requiring a similar
            # number of adjacent fill pieces as the reference icon (its
            # topology, not its absolute size, which real instances often
            # differ from) is what actually discriminates the real symbol.
            nearby_fills = sum(1 for f in all_fills if _rects_overlap(d["rect"], f["rect"]))
            if want_fill_pieces > 0:
                lo, hi = want_fill_pieces * 0.5, want_fill_pieces * 1.5
                if not (lo <= nearby_fills <= hi):
                    continue
            elif nearby_fills > 0:
                continue
            if not excluded(d["rect"]):
                instances.append(d["rect"])
        return instances

    # fill_only: first remove every fill already explained by a stroke-based
    # match anywhere on the page (a circle/arrow's own filled interior),
    # then classify what's left by piece count + aspect ratio.
    stroke_claimed_rects = []
    for d in all_drawings:
        if d["type"] != "s":
            continue
        ops = _ops(d)
        if len(ops) >= 3 and (all(o == "c" for o in ops) or all(o == "l" for o in ops)):
            stroke_claimed_rects.append(d["rect"])

    def claimed_by_stroke(rect) -> bool:
        return any(_rects_overlap(rect, sr) for sr in stroke_claimed_rects)

    free_fills = [
        d for d in all_drawings
        if d["type"] in ("f", "fs") and not claimed_by_stroke(d["rect"])
    ]

    ref_count = signature["piece_count"]
    ref_point_count = signature["point_count"]
    ref_area = signature["area"]

    if ref_count <= 2:
        # Single/near-single filled polygon per instance (e.g. a diamond) --
        # no clustering needed, just a direct per-item match. Real instances
        # confirmed on 508 Via De La Paz differ from the legend's own icon
        # in exact proportions (overlap with nearby ink on the real plan
        # distorts the bounding box -- aspect ratio is not reliable), so
        # this matches on the path's point-count (its topology, stable
        # across scale/distortion) + a generous area tolerance instead.
        instances = []
        for d in free_fills:
            r = d["rect"]
            if r.width <= 0 or r.height <= 0:
                continue
            if ref_point_count is not None and len(_ops(d)) != ref_point_count:
                continue
            aspect = r.width / r.height
            if not (0.2 <= aspect <= 5.0):
                continue  # excludes degenerate slivers (a wall/dimension line)
            area = r.width * r.height
            if 0.25 <= area / ref_area <= 4.0 and not excluded(r):
                instances.append(r)
        return instances

    # Multi-piece fill icon (e.g. a 12-piece asterisk) -- cluster remaining
    # free fills by proximity, keep clusters whose piece count is close to
    # the reference icon's own piece count.
    clusters: list[dict] = []
    for d in free_fills:
        r = d["rect"]
        cx, cy = (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2
        placed = False
        for cl in clusters:
            if math.hypot(cl["cx"] - cx, cl["cy"] - cy) < _INSTANCE_GAP:
                cl["items"].append(d)
                n = len(cl["items"])
                cl["cx"] = (cl["cx"] * (n - 1) + cx) / n
                cl["cy"] = (cl["cy"] * (n - 1) + cy) / n
                placed = True
                break
        if not placed:
            clusters.append({"items": [d], "cx": cx, "cy": cy})

    instances = []
    for cl in clusters:
        n = len(cl["items"])
        if abs(n - ref_count) / ref_count > 0.35:
            continue
        rect = _union_rect(cl["items"])
        area = rect.width * rect.height
        # Piece count alone isn't enough: several small, unrelated marks
        # (dimension ticks) can coincidentally cluster into a group whose
        # SIZE of this cluster -- a real instance's overall footprint
        # should be comparable to the reference icon's, not a scatter of
        # tiny marks loosely within _INSTANCE_GAP of each other.
        if 0.25 <= area / ref_area <= 4.0 and not excluded(rect):
            instances.append(rect)
    return instances


def extract_symbol_legend_counts(pdf_path: str, page_indices: list[int]) -> dict[str, dict]:
    """Scan the given 0-based page indices for a symbol legend and, if found,
    return {model: {"qty": int, "qty_source": "pdf_symbol_vector", "estimated": True}}.

    Returns {} if PyMuPDF is unavailable, no legend is found, or any error
    occurs -- never raises, never fabricates a count for a model whose
    legend row wasn't found."""
    if not _FITZ_AVAILABLE:
        return {}
    try:
        doc = fitz.open(pdf_path)
    except Exception:
        return {}

    try:
        results: dict[str, dict] = {}
        for page_index in page_indices:
            if page_index < 0 or page_index >= len(doc):
                continue
            page = doc[page_index]
            page.set_rotation(0)  # pdfium/fitz text & drawing coordinate frames
                                   # only agree with each other once rotation
                                   # is normalised -- see docs/pipeline-findings.md §41
            rows = _find_legend_rows(page)
            if not rows:
                continue
            all_drawings = page.get_drawings()

            # Resolve every row's icon group first, so each row's scan can
            # exclude every OTHER row's reference icon too, not just its own
            # -- two different models' legend icons can share a piece
            # signature (e.g. both built from same-sized 6-point fills).
            parsed_rows = []
            for row in rows:
                if row["model"] in results:
                    continue  # first page defining a model wins
                icon_group = _icon_group_for_row(all_drawings, row["text_rect"])
                if not icon_group:
                    continue
                signature = _signature(icon_group)
                if signature is None:
                    continue
                parsed_rows.append({
                    "model": row["model"],
                    "signature": signature,
                    "exclude_rect": _union_rect(icon_group),
                })

            all_exclude_rects = [pr["exclude_rect"] for pr in parsed_rows]
            for pr in parsed_rows:
                instances = _scan_for_signature(all_drawings, pr["signature"], all_exclude_rects)
                if instances:
                    results[pr["model"]] = {
                        "qty": len(instances),
                        "qty_source": "pdf_symbol_vector",
                        "estimated": True,
                    }
        return results
    except Exception:
        return {}
    finally:
        doc.close()
