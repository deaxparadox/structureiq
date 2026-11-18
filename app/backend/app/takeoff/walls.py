"""walls_v2 — deterministic wall linear-footage measurement from vector plan PDFs.

Self-contained (pymupdf, numpy, shapely; scipy only for find_plan_views).

Pipeline (see RESULTS.md for the evaluation):
  1. find_plan_views(page): view titles ("... PLAN" with a scale string) + clusters of
     vector ink assigned to the title below them; legend/notes/table clusters dropped.
  2. measure_walls(page, region, pts_per_ft):
     a. collect straight stroke segments in the region (display coords), dropping legend samples;
     b. pick the wall stroke *style* (OCG layer, width, colour): the style whose strokes pair up
        best as parallel faces 2.5"-12" apart (a layer literally named *WALL* wins if it pairs);
     c. merge near-coincident strokes into "faces" (CAD 'thick' lines are 2-3 strokes);
     d. greedy nearest-partner pairing of parallel faces -> wall pieces (centerline, thickness);
     e. union collinear pieces, bridge openings (doors/windows <= 8 ft for walls, <= 20 ft for
        the building outline) unless the gap is a recess/jog (both ends turn the same way);
     f. extend piece ends into perpendicular walls (recover half-thickness at L/T corners);
     g. building footprints = per-connected-component morphological closing (square SE,
        R=10 ft) of the wall strips, holes filled, inset by half a wall -> centerline ring;
        exterior LF = ring length (includes openings), interior LF = pieces off the ring.
  Thickness classes come from the *drawn* thickness, which includes finishes on architectural
  sheets and is often a drafting convention on structural sheets — treat as a hint.
"""
from __future__ import annotations

import collections
import math
import re

import numpy as np
import pymupdf

ANG_TOL = 0.6  # deg, parallelism tolerance
_SCALE_RE = re.compile(r"""(\d+\s+\d+/\d+|\d+(?:\s*/\s*\d+)?)\s*(?:"|''|”|IN\.?)\s*=\s*1\s*'?\s*-?\s*0?\s*"?""", re.I)
_TITLE_RE = re.compile(r"\b(FLOOR|FRAMING|FOUNDATION|ROOF|CEILING|LEVEL|GARAGE|ADU|BASEMENT)\b.*\bPLAN\b", re.I)
_TITLE_BAD = re.compile(r"PER PLAN|NOTES?\b|SEE |REFER|SITE|DEMO|REFLECTED|KEY|SUBMITTAL|ELECTRICAL|:$", re.I)
_LEGEND_RE = re.compile(r"DENOTES|LEGEND|^\(?[EN]\)?\s*WALL|WALL (TO|LEGEND)|\b2X\d+ WALL", re.I)


# ============================================================== text / scale
def _parse_scale(t: str) -> float | None:
    m = _SCALE_RE.search(t)
    if not m:
        return None
    s = re.sub(r"\s*/\s*", "/", m.group(1)).strip()

    def fr(x):
        if " " in x:
            a, b = x.split(None, 1)
            return float(a) + fr(b)
        if "/" in x:
            n, d = x.split("/")
            return float(n) / float(d)
        return float(x)

    v = fr(s)
    return v * 72.0 if 0 < v <= 3 else None


def _text_lines(page):
    m = page.rotation_matrix
    out = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            t = "".join(s["text"] for s in ln["spans"]).strip()
            if t:
                out.append((t, pymupdf.Rect(ln["bbox"]) * m, max(s["size"] for s in ln["spans"])))
    return out


# ============================================================== segments
def _segments(page):
    """Straight stroke segments in display coords with style attributes."""
    m = page.rotation_matrix
    out = []
    for d in page.get_drawings():
        if d.get("color") is None:      # fill-only paths: not stroked wall faces
            continue
        dashed = bool(d.get("dashes")) and d.get("dashes") not in ("[] 0", "[] 0.0")
        key = (d.get("layer") or "", round(d.get("width") or 0, 2), tuple(round(c, 2) for c in d["color"]))

        def add(a, b):
            out.append((a.x, a.y, b.x, b.y, key, dashed))

        for it in d["items"]:
            if it[0] == "l":
                add(it[1] * m, it[2] * m)
            elif it[0] == "re":
                r = it[1] * m
                P = [pymupdf.Point(r.x0, r.y0), pymupdf.Point(r.x1, r.y0), pymupdf.Point(r.x1, r.y1), pymupdf.Point(r.x0, r.y1)]
                for i in range(4):
                    add(P[i], P[(i + 1) % 4])
            elif it[0] == "qu":
                q = it[1]
                P = [q.ul * m, q.ur * m, q.lr * m, q.ll * m]
                for i in range(4):
                    add(P[i], P[(i + 1) % 4])
    return out


def _line_params(x0, y0, x1, y1):
    th = math.degrees(math.atan2(y1 - y0, x1 - x0)) % 180.0
    if th > 180 - ANG_TOL:
        th -= 180
    r = math.radians(th)
    ux, uy = math.cos(r), math.sin(r)
    c = -uy * x0 + ux * y0
    t0, t1 = ux * x0 + uy * y0, ux * x1 + uy * y1
    return th, c, min(t0, t1), max(t0, t1)


def _union(iv, gap=0.0):
    out = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _subtract(iv, cut):
    out = []
    for a, b in iv:
        cur = a
        for c0, c1 in cut:
            if c1 <= cur or c0 >= b:
                continue
            if c0 > cur:
                out.append([cur, c0])
            cur = max(cur, c1)
        if cur < b:
            out.append([cur, b])
    return out


def _intersect(A, B):
    out, i, j = [], 0, 0
    while i < len(A) and j < len(B):
        a, b = max(A[i][0], B[j][0]), min(A[i][1], B[j][1])
        if b > a:
            out.append([a, b])
        if A[i][1] < B[j][1]:
            i += 1
        else:
            j += 1
    return out


def _faces(lines, ctol=1.25, min_len=2.0):
    lines = sorted((l for l in lines if l[3] - l[2] >= min_len), key=lambda l: l[0])
    groups = []
    for l in lines:
        if groups and l[0] - groups[-1][-1][0] <= ANG_TOL:
            groups[-1].append(l)
        else:
            groups.append([l])
    faces = []
    for g in groups:
        g.sort(key=lambda l: l[1])
        cl = []
        for l in g:
            if cl and l[1] - cl[-1][-1][1] <= ctol:
                cl[-1].append(l)
            else:
                cl.append([l])
        for c in cl:
            w = [l[3] - l[2] for l in c]
            faces.append((sum(l[0] * x for l, x in zip(c, w)) / sum(w),
                          sum(l[1] * x for l, x in zip(c, w)) / sum(w),
                          _union([[l[2], l[3]] for l in c], gap=0.6)))
    return faces


def _pair(faces, ppf, tmin_in=2.5, tmax_in=12.0, min_piece_ft=0.75):
    order = sorted(range(len(faces)), key=lambda i: (faces[i][0], faces[i][1]))
    cands = []
    for ii, i in enumerate(order):
        f = faces[i]
        for j in order[ii + 1:]:
            g = faces[j]
            if g[0] - f[0] > ANG_TOL:
                break
            d = abs(g[1] - f[1]) / ppf * 12
            if d < tmin_in or d > tmax_in:
                continue
            ov = [iv for iv in _intersect(f[2], g[2]) if iv[1] - iv[0] >= min_piece_ft * ppf * 0.5]
            if ov:
                cands.append((d, i, j, ov))
    cands.sort(key=lambda c: c[0])
    claimed = collections.defaultdict(list)
    pieces = []
    for d, i, j, ov in cands:
        rem = _subtract(_subtract(ov, _union(claimed[i])), _union(claimed[j]))
        rem = [iv for iv in rem if iv[1] - iv[0] >= min_piece_ft * ppf]
        if not rem:
            continue
        claimed[i] += rem
        claimed[j] += rem
        for a, b in rem:
            pieces.append(dict(th=(faces[i][0] + faces[j][0]) / 2, c=(faces[i][1] + faces[j][1]) / 2, t=d, a=a, b=b))
    return pieces


def _endpoints(p):
    r = math.radians(p["th"])
    ux, uy, nx, ny = math.cos(r), math.sin(r), -math.sin(r), math.cos(r)
    return ((ux * p["a"] + nx * p["c"], uy * p["a"] + ny * p["c"]),
            (ux * p["b"] + nx * p["c"], uy * p["b"] + ny * p["c"]))


def _collinear_groups(pieces, ctol_pt=2.0):
    lines = []
    for p in sorted(pieces, key=lambda p: (round(p["th"]), p["c"])):
        for L in lines:
            q = L[0]
            if abs(q["th"] - p["th"]) <= 1.0 and abs(q["c"] - p["c"]) <= ctol_pt:
                L.append(p)
                break
        else:
            lines.append([p])
    return lines


def _merge(pieces, ppf, ttol_in=2.0):
    out = []
    for L in _collinear_groups(pieces):
        # split by thickness family
        fams = []
        for p in L:
            for F in fams:
                if abs(F[0]["t"] - p["t"]) <= ttol_in:
                    F.append(p)
                    break
            else:
                fams.append([p])
        for F in fams:
            w = sum(p["b"] - p["a"] for p in F)
            th = sum(p["th"] * (p["b"] - p["a"]) for p in F) / w
            c = sum(p["c"] * (p["b"] - p["a"]) for p in F) / w
            t = sum(p["t"] * (p["b"] - p["a"]) for p in F) / w
            for a, b in _union([[p["a"], p["b"]] for p in F]):
                out.append(dict(th=th, c=c, t=t, a=a, b=b, bridged=0.0))
    return out


def _perp_sides(pieces, p, pt, reach):
    r = math.radians(p["th"])
    nx, ny = -math.sin(r), math.cos(r)
    sides = set()
    for q in pieces:
        if abs(((q["th"] - p["th"]) % 180) - 90) > 3:
            continue
        Q0, Q1 = _endpoints(q)
        for E, F in ((Q0, Q1), (Q1, Q0)):
            if math.hypot(E[0] - pt[0], E[1] - pt[1]) <= reach:
                sides.add(1 if (F[0] - E[0]) * nx + (F[1] - E[1]) * ny > 0 else -1)
    return sides


def _bridge(pieces, ppf, max_gap_ft, ttol_in=2.5):
    out = []
    for L in _collinear_groups(pieces):
        L.sort(key=lambda p: p["a"])
        cur = dict(L[0])
        for p in L[1:]:
            g = p["a"] - cur["b"]
            if g <= 0:
                cur["b"] = max(cur["b"], p["b"])
                continue
            ok = g <= max_gap_ft * ppf and abs(p["t"] - cur["t"]) <= ttol_in
            if ok and g > 3 * ppf:
                reach = max(cur["t"], p["t"]) / 12 * ppf + 0.75 * ppf
                s1 = _perp_sides(pieces, cur, _endpoints(cur)[1], reach)
                s2 = _perp_sides(pieces, p, _endpoints(p)[0], reach)
                if s1 & s2:
                    ok = False  # recess / jog, not an opening
            if ok:
                w = (cur["b"] - cur["a"]) + (p["b"] - p["a"])
                cur["t"] = (cur["t"] * (cur["b"] - cur["a"]) + p["t"] * (p["b"] - p["a"])) / w
                cur["bridged"] = cur.get("bridged", 0) + g + p.get("bridged", 0)
                cur["b"] = p["b"]
            else:
                out.append(cur)
                cur = dict(p)
        out.append(cur)
    return out


def _extend(pieces, ppf, tol_pt=3.0):
    out = []
    for p in pieces:
        p = dict(p)
        r = math.radians(p["th"])
        ux, uy, pnx, pny = math.cos(r), math.sin(r), -math.sin(r), math.cos(r)
        for end in ("a", "b"):
            best = None
            for q in pieces:
                if abs(((q["th"] - p["th"]) % 180) - 90) > 3:
                    continue
                rq = math.radians(q["th"])
                qux, quy, qnx, qny = math.cos(rq), math.sin(rq), -math.sin(rq), math.cos(rq)
                den = qnx * ux + qny * uy
                if abs(den) < 1e-6:
                    continue
                t_hit = (q["c"] - (qnx * pnx + qny * pny) * p["c"]) / den
                dist = (t_hit - p[end]) if end == "b" else (p[end] - t_hit)
                reach = (q["t"] + p["t"]) / 24 * ppf + tol_pt
                if not (0 < dist <= reach):
                    continue
                hx, hy = t_hit * ux + p["c"] * pnx, t_hit * uy + p["c"] * pny
                tq = qux * hx + quy * hy
                if q["a"] - reach <= tq <= q["b"] + reach and (best is None or dist < best[0]):
                    best = (dist, t_hit)
            if best:
                p[end] = best[1]
        out.append(p)
    return out


def _footprints(pieces, ppf, R_ft=10.0, link_ft=2.0):
    from shapely.geometry import LineString, Polygon
    from shapely.ops import unary_union
    if not pieces:
        return []
    strips = [LineString(_endpoints(p)).buffer(max(p["t"], 3) / 24 * ppf, cap_style=2, join_style=2) for p in pieces]
    grown = unary_union([s.buffer(link_ft * ppf / 2) for s in strips])
    comps = [grown] if grown.geom_type == "Polygon" else list(grown.geoms)
    R = R_ft * ppf
    half_t = float(np.median([p["t"] for p in pieces])) / 24 * ppf
    cands = []
    for comp in comps:
        mine = unary_union([s for s in strips if s.intersects(comp)])
        c = mine.buffer(R, join_style=2).buffer(-R, join_style=2)
        for pg in ([c] if c.geom_type == "Polygon" else list(c.geoms)):
            P = Polygon(pg.exterior)
            x0, y0, x1, y1 = P.bounds
            if min(x1 - x0, y1 - y0) < 6 * ppf or P.area < 80 * ppf * ppf:
                continue
            if mine.intersection(P).area > 0.6 * P.area:   # a lone wall/sliver, not an enclosure
                continue
            cands.append(P)
    cands.sort(key=lambda p: -p.area)
    keep = []
    for P in cands:
        if not any(K.intersection(P).area > 0.5 * P.area for K in keep):
            keep.append(P)
    out = []
    for P in keep:
        sh = P.buffer(-half_t, join_style=2)
        out += [sh] if sh.geom_type == "Polygon" else list(sh.geoms)
    return [o for o in out if o.area > (6 * ppf) ** 2]


def nominal_stud(t_in: float) -> str:
    """Drawn wall thickness -> nominal stud guess. Architectural plans usually include ~1/2"
    finish per side (2x4 -> ~4.5", 2x6 -> ~6.5"); structural plans are often drafted at a
    fixed symbolic thickness. Treat as a hint; override with sheet notes."""
    if t_in < 5.25:
        return "2x4"
    if t_in < 7.75:
        return "2x6"
    if t_in < 9.75:
        return "2x8_or_double"
    return "other"


# ============================================================== style choice
def _style_rank(segs, ppf):
    by = collections.defaultdict(list)
    for x0, y0, x1, y1, key, dashed in segs:
        if not dashed:
            by[key].append((x0, y0, x1, y1))
    rows = []
    for key, v in by.items():
        if sum(math.hypot(s[2] - s[0], s[3] - s[1]) for s in v) / ppf < 15:
            continue
        faces = _faces([_line_params(*s) for s in v])
        pcs = _pair(faces, ppf, min_piece_ft=1.0)
        pl = sum(p["b"] - p["a"] for p in pcs) / ppf
        fl = sum(b - a for f in faces for a, b in f[2]) / ppf
        rows.append(dict(key=key, pair_lf=pl, frac=2 * pl / max(fl, 1e-6)))
    rows.sort(key=lambda r: -r["pair_lf"])
    return rows


def _pick_styles(rows):
    if not rows:
        return []
    named = [r for r in rows if re.search(r"WALL", r["key"][0], re.I) and not re.search(r"SHEAR|HATCH", r["key"][0], re.I)
             and r["frac"] > 0.2 and r["pair_lf"] > 20]
    if named:
        return [named[0]["key"]]
    best = rows[0]["pair_lf"]
    return [r["key"] for r in rows if r["pair_lf"] >= 0.5 * best and r["frac"] >= 0.25] or [rows[0]["key"]]


# ============================================================== public API
def measure_walls(page: pymupdf.Page, region: pymupdf.Rect | None, pts_per_ft: float,
                  opening_gap_ft: float = 8.0, outline_gap_ft: float = 20.0,
                  styles: list | None = None) -> dict:
    """Measure wall centerline LF inside `region` (display coords) of a vector plan page."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    ppf = pts_per_ft
    region = pymupdf.Rect(region) if region is not None else page.rect
    lz = [pymupdf.Rect(r.x0 - 170, r.y0 - 14, r.x0 + 4, r.y1 + 14) for t, r, _ in _text_lines(page) if _LEGEND_RE.search(t)]
    segs = []
    for s in _segments(page):
        x0, y0, x1, y1 = s[:4]
        if not (region.contains(pymupdf.Point(x0, y0)) and region.contains(pymupdf.Point(x1, y1))):
            continue
        mid = pymupdf.Point((x0 + x1) / 2, (y0 + y1) / 2)
        if any(z.contains(mid) for z in lz):
            continue
        segs.append(s)
    notes = []
    rank = _style_rank(segs, ppf)
    keys = styles or _pick_styles(rank)
    if not keys:
        return dict(lf_by_thickness={}, segments=[], region=list(region), notes=["no paired wall strokes found"])
    W = [s for s in segs if s[4] in keys and not s[5]]
    raw = _pair(_faces([_line_params(*s[:4]) for s in W]), ppf)
    merged = _merge(raw, ppf)
    drawn_lf = sum(p["b"] - p["a"] for p in merged) / ppf
    walls = _extend(_bridge(merged, ppf, opening_gap_ft), ppf)         # what gets framed
    outline = _extend(_bridge(merged, ppf, outline_gap_ft), ppf)       # for the building outline
    fps = _footprints(outline, ppf)
    ring = unary_union([f.exterior.buffer(4) for f in fps]) if fps else None

    lf = lambda p: (p["b"] - p["a"]) / ppf
    for p in walls + outline:
        ln = LineString(_endpoints(p))
        p["ext"] = bool(ring is not None and ln.length > 0 and ln.intersection(ring).length > 0.6 * ln.length)
        p["bldg"] = next((k for k, f in enumerate(fps) if f.buffer(p["t"] / 24 * ppf + 6).contains(ln)), -1)

    buildings = []
    by_t = collections.defaultdict(lambda: collections.Counter())
    for k, f in enumerate(fps):
        ext_ring = f.exterior.length / ppf
        ext_p = [p for p in outline if p["ext"] and p["bldg"] == k]
        share = collections.Counter()
        for p in ext_p:
            share[nominal_stud(p["t"])] += lf(p)
        tot_share = sum(share.values()) or 1.0
        for cls, v in share.items():
            by_t[cls]["ext"] += ext_ring * v / tot_share
        int_p = [p for p in walls if not p["ext"] and p["bldg"] == k]
        for p in int_p:
            by_t[nominal_stud(p["t"])]["int"] += lf(p)
        x0, y0, x1, y1 = f.bounds
        buildings.append(dict(ext_lf=round(ext_ring, 1), int_lf=round(sum(lf(p) for p in int_p), 1),
                              bbox=[round(v, 1) for v in (x0, y0, x1, y1)],
                              size_ft=[round((x1 - x0) / ppf, 1), round((y1 - y0) / ppf, 1)],
                              ring=[[round(x, 1), round(y, 1)] for x, y in f.exterior.coords]))
    stray = [p for p in walls if p["bldg"] == -1 and not p["ext"]]
    for p in stray:
        by_t[nominal_stud(p["t"])]["int"] += lf(p)
    lf_by = {}
    for cls, c in by_t.items():
        lf_by[cls] = dict(ext=round(c["ext"], 1), int=round(c["int"], 1), total=round(c["ext"] + c["int"], 1))
    ext_total = sum(b["ext_lf"] for b in buildings)
    int_total = sum(c["int"] for c in by_t.values())

    hist = collections.Counter()
    for p in walls:
        hist[round(p["t"] * 2) / 2] += lf(p)
    if not fps:
        notes.append("no closed building outline found: ext/int split unavailable, all LF reported as int")
    if len({nominal_stud(t) for t, v in hist.items() if v > 0.1 * max(drawn_lf, 1)}) == 1:
        notes.append("drawn wall thickness is ~uniform: stud size can't be told from geometry; use sheet notes")
    gaps = sum(p.get("bridged", 0) for p in walls) / ppf
    if drawn_lf and gaps > 0.35 * drawn_lf:
        notes.append(f"{gaps:.0f} LF of the total is bridged openings (>35%): check the outline")
    return dict(
        lf_by_thickness=lf_by,
        totals=dict(ext=round(ext_total, 1), int=round(int_total, 1), total=round(ext_total + int_total, 1),
                    drawn_only=round(drawn_lf, 1), bridged_openings=round(gaps, 1)),
        buildings=buildings,
        segments=[[round(v, 1) for v in (*_endpoints(p)[0], *_endpoints(p)[1])] + [round(p["t"], 2)] for p in walls],
        segments_detail=[dict(ext=p["ext"], bldg=p["bldg"], bridged_ft=round(p.get("bridged", 0) / ppf, 1),
                              nominal=nominal_stud(p["t"])) for p in walls],
        drawn_thickness_hist_in={k: round(v, 1) for k, v in sorted(hist.items()) if v >= 1},
        wall_style=[list(k) for k in keys],
        style_ranking=[dict(key=list(r["key"]), pair_lf=round(r["pair_lf"], 1), frac=round(r["frac"], 2)) for r in rank[:5]],
        region=[round(v, 1) for v in region],
        pts_per_ft=ppf,
        notes=notes,
    )


def _blobs(page, segs, zoom=0.25, grow_pt=8):
    from PIL import Image, ImageDraw
    from scipy import ndimage
    W, H = page.rect.width, page.rect.height
    img = Image.new("L", (int(W * zoom) + 1, int(H * zoom) + 1), 0)
    d = ImageDraw.Draw(img)
    for x0, y0, x1, y1, *_ in segs:
        if math.hypot(x1 - x0, y1 - y0) > 0.35 * min(W, H):   # sheet frame / borders
            continue
        d.line([x0 * zoom, y0 * zoom, x1 * zoom, y1 * zoom], fill=255, width=1)
    for t, r, _ in _text_lines(page):
        d.rectangle([r.x0 * zoom, r.y0 * zoom, r.x1 * zoom, r.y1 * zoom], fill=255)
    k = max(1, int(grow_pt * zoom))
    lab, _ = ndimage.label(ndimage.binary_dilation(np.array(img) > 0, structure=np.ones((2 * k + 1, 2 * k + 1))))
    return [pymupdf.Rect(sl[1].start / zoom, sl[0].start / zoom, sl[1].stop / zoom, sl[0].stop / zoom)
            for sl in ndimage.find_objects(lab)]


def level_hint(title: str) -> str | None:
    """Which floor's walls a plan view shows (framing plans show the walls *below*)."""
    t = title.upper()
    if "FOUNDATION" in t:
        return "1st floor walls (bearing on foundation)"
    m = re.search(r"(\d)(?:ST|ND|RD|TH)\s+FLOOR\s+FRAMING|(\bSECOND|\bTHIRD)\s+FLOOR\s+FRAMING", t)
    if m:
        n = int(m.group(1)) if m.group(1) else {"SECOND": 2, "THIRD": 3}[m.group(2).strip()]
        return f"floor {n - 1} walls (below the floor {n} framing)"
    if "ROOF" in t and "FRAMING" in t:
        return "top-storey walls (below the roof framing)"
    m = re.search(r"(FIRST|SECOND|THIRD|\d(?:ST|ND|RD|TH))\s+FLOOR\s+PLAN", t)
    if m:
        return f"{m.group(1).lower()} floor walls"
    return None


def find_plan_views(page: pymupdf.Page) -> list[dict]:
    """[{region, title, pts_per_ft, level_hint}] for each plan view on the sheet."""
    tl = _text_lines(page)
    W, H = page.rect.width, page.rect.height
    scales = [(_parse_scale(t), r) for t, r, _ in tl if _parse_scale(t)]
    titles = []
    for t, r, sz in tl:
        if len(t) > 45 or _TITLE_BAD.search(t) or not _TITLE_RE.search(t):
            continue
        best = None
        for s, sr in scales:
            dy, dx = sr.y0 - r.y0, abs((sr.x0 + sr.x1) / 2 - (r.x0 + r.x1) / 2)
            if -5 <= dy <= 70 and dx < 400:
                d = dy + 0.2 * dx
            elif abs(sr.y0 - r.y0) < 15:          # title bar with scale far left on same baseline
                d = 200 + 0.05 * abs(sr.x0 - r.x0)
            else:
                continue
            if best is None or d < best[0]:
                best = (d, s)
        if best:
            titles.append(dict(title=t, rect=r, size=sz, pts_per_ft=best[1]))
    if not titles:
        return []
    mx = max(t["size"] for t in titles)
    ded = []
    for t in titles:
        if t["size"] >= 0.7 * mx and not any(abs(t["rect"].y0 - u["rect"].y0) < 5 and abs(t["rect"].x0 - u["rect"].x0) < 5 for u in ded):
            ded.append(t)
    titles = ded
    segs = _segments(page)
    lz = [pymupdf.Rect(r.x0 - 160, r.y0 - 12, r.x1, r.y1 + 12) for t, r, _ in tl if _LEGEND_RE.search(t)]
    assigned = collections.defaultdict(list)
    for r in _blobs(page, segs):
        if r.width > 0.9 * W or r.height > 0.9 * H or r.get_area() < 3600:
            continue
        cand = []
        for k, t in enumerate(titles):
            tr = t["rect"]
            dy = tr.y0 - r.y1
            if dy < -30 or dy > 0.8 * H or r.x1 < tr.x0 - 900 or r.x0 > tr.x1 + 300:
                continue
            cand.append((dy + 0.3 * abs((r.x0 + r.x1) / 2 - (tr.x0 + tr.x1) / 2), k))
        if not cand:
            continue
        inside = [(x, rr) for x, rr, _ in tl if r.contains(rr)]
        if sum(len(x) for x, _ in inside) / (r.get_area() / 1e4) > 25:          # notes / tables
            continue
        if any(re.search(r"LEGEND|DENOTES|SCHEDULE", x, re.I) for x, _ in inside):
            continue
        if sum((r & z).get_area() for z in lz if r.intersects(z)) > 0.3 * r.get_area():
            continue
        assigned[min(cand)[1]].append(r)
    out = []
    for k, t in enumerate(titles):
        rs = assigned.get(k)
        if not rs:
            continue
        reg = pymupdf.Rect(rs[0])
        for r in rs[1:]:
            reg |= r
        out.append(dict(region=reg, title=t["title"], pts_per_ft=t["pts_per_ft"], level_hint=level_hint(t["title"])))
    return out


if __name__ == "__main__":
    import json, sys
    doc = pymupdf.open(sys.argv[1])
    for pno in map(int, sys.argv[2:]):
        pg = doc[pno - 1]
        for v in find_plan_views(pg):
            r = measure_walls(pg, v["region"], v["pts_per_ft"])
            print(json.dumps(dict(page=pno, title=v["title"], level=v["level_hint"], totals=r["totals"],
                                  lf_by_thickness=r["lf_by_thickness"],
                                  buildings=[{k: b[k] for k in ("ext_lf", "int_lf", "size_ft")} for b in r["buildings"]],
                                  hist=r["drawn_thickness_hist_in"], style=r["wall_style"], notes=r["notes"])))
