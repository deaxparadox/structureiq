"""Native-CAD (DWG/DXF) hardware counting. Separate from the PDF pipeline —
wired into the web app's upload path via app/pipeline/dwg_worker.py (2026-11-02);
this module is the geometry-count step validated in
docs/hardware-quantity-problem-explained.md section 5.

Only holdowns are handled: they're the one hardware category that sits on a
clean, dedicated CAD layer in the real files tested (see that doc). Hangers/
straps have no equivalent clean layer yet -- not implemented, don't guess.

Per-model breakdown (2026-09-25): checked against a real material order for
508 Via De La Paz (HDU2x22/HDU4x8/HDU8x2/HDU11x4) and found the HOLDOWN layer
draws each size with a DIFFERENT shape, not just a generic circle:
  - circle            -> HDU2  (field count matched the real order exactly: 22)
  - 6-point polyline   -> HDU4  (matched exactly: 8)
  - block insert       -> HDU11 (matched exactly: 4, distinguished from the
                          legend's own example insert by a different X/Y scale)
HDU8 wasn't detectable at all on this layer -- the real order splits house vs.
detached-garage material, and this DWG appears to be a single-sheet (house
only) file, so the missing 2 units are plausibly out of this file's scope.

Shape->model mapping is read from EACH FILE'S OWN legend text (2026-11-12
fix), not a hardcoded global table. A hardcoded `{"hex": "HDU4", ...}`
table was tried first (inferred from the one real order above) and was
confirmed wrong on a second real project (St George, same firm) that
draws its legend the same way but assigns the hex shape to HDU5, not
HDU4 -- the firm's drafting convention fixes which SHAPE means "a
holdown", not which MODEL a given shape represents; that varies per
job and must be read from the job's own legend every time.
"""
import math
import re
import shutil
import subprocess
from pathlib import Path

import ezdxf

HOLDOWN_LAYER = "HOLDOWN"
_LEGEND_MODEL_RE = re.compile(r"\b(HDU\d+)\b", re.I)


def dwg_to_dxf(dwg_path: str | Path, out_dir: str | Path) -> Path:
    """Convert a DWG to DXF via the ODA File Converter, run headless under Xvfb.
    Requires `odafileconverter` (apt) and `xvfb-run` installed on the host --
    both are installed in the backend Docker image (see Dockerfile)."""
    if shutil.which("xvfb-run") is None or shutil.which("ODAFileConverter") is None:
        raise RuntimeError(
            "xvfb-run and/or ODAFileConverter not found on PATH. Install ODA File "
            "Converter (https://www.opendesign.com/guestfiles/oda_file_converter) "
            "and `apt install xvfb`."
        )
    dwg_path = Path(dwg_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    in_dir = out_dir / "_dwg_in"
    in_dir.mkdir(exist_ok=True)
    staged = in_dir / dwg_path.name
    shutil.copy(dwg_path, staged)

    subprocess.run(
        ["xvfb-run", "-a", "ODAFileConverter", str(in_dir), str(out_dir), "ACAD2018", "DXF", "0", "1"],
        check=True, capture_output=True, timeout=300,
    )
    dxf_path = out_dir / (dwg_path.stem + ".dxf")
    if not dxf_path.exists():
        raise RuntimeError(f"ODA File Converter did not produce {dxf_path}")
    return dxf_path


def _holdown_legend_anchor(msp) -> tuple[float, float] | None:
    """Centroid of every '...HOLDOWN' legend text position, used as the single
    reference point to tell a shape's legend-example instance apart from its
    real field-placed instances (the legend example sits close to this point;
    field markers are scattered across the whole plan, far from it)."""
    positions = []
    for e in msp:
        if e.dxftype() == "TEXT":
            text, pos = e.dxf.text, e.dxf.insert
        elif e.dxftype() == "MTEXT":
            text, pos = e.plain_text(), e.dxf.insert
        else:
            continue
        if "HOLDOWN" in text.upper():
            positions.append((pos.x, pos.y))
    if not positions:
        return None
    return (sum(p[0] for p in positions) / len(positions), sum(p[1] for p in positions) / len(positions))


LEGEND_PROXIMITY_UNITS = 150


def _split_field_from_legend(positions: list[tuple[float, float]], anchor: tuple[float, float]) -> int:
    """How many of these same-shape instances are real field markers, excluding
    the legend's own example. Verified on 508 Via De La Paz across all three
    shapes: the legend example sits 60-90 units from the anchor; every real
    field marker is 240+ units away -- comfortably separated by this fixed
    threshold (a ratio-based gap check was tried first and wrongly failed on
    the circle group, where the gap is only ~3.5x, not the >5x seen on the
    other two shapes -- a fixed distance is what the real data actually
    supports, not a ratio).
    # ponytail: assumes exactly one legend example per shape, within this
    # radius of the legend text cluster, and no real field marker that close.
    # Re-verify against a real order if a future file's numbers look off.
    """
    return sum(1 for p in positions if math.dist(p, anchor) >= LEGEND_PROXIMITY_UNITS)


def _lwpolyline_centroid(e) -> tuple[float, float]:
    pts = list(e.get_points("xy"))
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def _legend_rows(msp) -> list[tuple[tuple[float, float], str | None]]:
    """Every '...HOLDOWN' legend line as (text position, model name). model
    name is None when the line's text has no HDU-model token -- kept in
    the list (not dropped) so a shape whose OWN row is this one gets
    correctly recognised as unresolved, rather than matching a different,
    more distant row that happens to be parseable (see
    test_shape_with_no_matching_legend_text_is_excluded_with_a_warning_not_guessed)."""
    rows = []
    for e in msp:
        if e.dxftype() == "TEXT":
            text, pos = e.dxf.text, e.dxf.insert
        elif e.dxftype() == "MTEXT":
            text, pos = e.plain_text(), e.dxf.insert
        else:
            continue
        if "HOLDOWN" not in text.upper():
            continue
        m = _LEGEND_MODEL_RE.search(text.upper())
        rows.append(((pos.x, pos.y), m.group(1) if m else None))
    return rows


def _shape_model_for_file(
    shape_positions: dict[str, list[tuple[float, float]]],
    anchor: tuple[float, float],
    legend_rows: list[tuple[tuple[float, float], str | None]],
) -> dict[str, str]:
    """Resolve each shape category to its real model name for THIS file:
    find the shape's own legend-example instance (nearest the aggregate
    anchor, within the same radius _split_field_from_legend uses to tell
    a legend example apart from field markers), then pair it with its
    nearest legend ROW -- a real legend is a table of (symbol, text)
    rows, so the closest row to a given shape's symbol is that row's own
    label. Only resolves the shape if that nearest row actually parsed a
    model name; a shape whose own row didn't parse is left out of the
    mapping rather than matching some other, more distant row that did.
    A shape with no legend example nearby, or no legend rows at all, is
    also left out -- the caller must treat that as unresolved, never
    guess a label for it.
    """
    mapping = {}
    if not legend_rows:
        return mapping
    for shape, positions in shape_positions.items():
        legend_examples = [p for p in positions if math.dist(p, anchor) < LEGEND_PROXIMITY_UNITS]
        if not legend_examples:
            continue
        example = legend_examples[0]
        _, model = min(legend_rows, key=lambda row: math.dist(row[0], example))
        if model:
            mapping[shape] = model
    return mapping


def count_holdown_markers(doc) -> dict:
    """Count field-placed holdown markers on an already-opened ezdxf Drawing,
    broken down by model -- the model name for each shape is read from
    this file's own legend text (see module docstring and
    _shape_model_for_file), not a hardcoded shape->model table."""
    msp = doc.modelspace()
    on_layer = [e for e in msp if e.dxf.layer.upper() == HOLDOWN_LAYER]
    circles = [e for e in on_layer if e.dxftype() == "CIRCLE"]
    hexes = [e for e in on_layer if e.dxftype() == "LWPOLYLINE" and len(list(e.get_points("xy"))) == 6]
    inserts = [e for e in on_layer if e.dxftype() == "INSERT"]

    if not circles and not hexes and not inserts:
        return {"by_model": {}, "total": 0, "layer": HOLDOWN_LAYER, "estimated": False}

    anchor = _holdown_legend_anchor(msp)
    if anchor is None:
        # Can't separate a shape's legend example from its field markers
        # without a legend to measure against -- don't guess which is which.
        raw_total = len(circles) + len(hexes) + len(inserts)
        return {
            "by_model": {}, "total": raw_total, "layer": HOLDOWN_LAYER, "estimated": False,
            "note": "no HOLDOWN legend text found -- cannot separate legend icon(s) from field markers",
        }

    shape_positions = {
        "circle": [(c.dxf.center.x, c.dxf.center.y) for c in circles],
        "hex": [_lwpolyline_centroid(e) for e in hexes],
        "block_insert": [(i.dxf.insert.x, i.dxf.insert.y) for i in inserts],
    }
    legend_rows = _legend_rows(msp)
    shape_model_map = _shape_model_for_file(shape_positions, anchor, legend_rows)

    by_model: dict[str, int] = {}
    unresolved_shapes = []
    for shape, positions in shape_positions.items():
        count = _split_field_from_legend(positions, anchor)
        if not count:
            continue
        model = shape_model_map.get(shape)
        if model is None:
            unresolved_shapes.append(shape)
            continue
        by_model[model] = by_model.get(model, 0) + count

    result = {"by_model": by_model, "total": sum(by_model.values()), "layer": HOLDOWN_LAYER, "estimated": False}
    if unresolved_shapes:
        result["warning"] = (
            f"could not match this file's own legend text to a model name for shape(s): "
            f"{', '.join(unresolved_shapes)} -- their field markers are excluded from "
            "by_model/total, not guessed"
        )
    return result


def analyze_dwg_holdowns(dwg_path: str | Path, work_dir: str | Path) -> dict:
    """Convenience entry point: DWG -> DXF -> holdown count."""
    dxf_path = dwg_to_dxf(dwg_path, work_dir)
    doc = ezdxf.readfile(dxf_path)
    return count_holdown_markers(doc)


SHEAR_TEXT_PREFIX = "SHEAR-TEXT"
# Matches the engineer-authored LEN attribute text, e.g. L=7'-0" -> (7, 0).
# Tolerates the real files' occasional missing '/" (e.g. L=5-10").
_LEN_RE = re.compile(r"L=(\d+)[\x27\"-]+(\d+)")


def analyze_shear_wall_lf(doc) -> dict:
    """Exact shear-wall linear footage: sum of the engineer-authored `LEN`
    attribute (e.g. `L=7'-0"`) off every SHEAR-TEXT1/2/3 block insert. `LEN`
    is already feet-inches text -- no $INSUNITS/drawing-unit conversion is
    needed, unlike the geometry this function used to sum (see module history:
    the original approach summed S-SHEAR-WALL LWPOLYLINE perimeters, which
    are closed ~1.5"-wide rectangles -- summing all 4 sides roughly doubled
    the real wall length. Replaced 2026-11-02 after final review.)

    An insert whose LEN is blank (tagged `##=HFX` on both real files -- a
    different, non-length-bearing callout category) is excluded from the
    sum: not counted as 0, not an error. An insert whose LEN is present but
    doesn't match the expected format is also excluded (never guess a
    length -- CLAUDE.md rule 5) and always flagged with a warning naming how
    many inserts were skipped -- even when most of the file parsed fine, a
    silently-dropped insert would otherwise make an undercounted total_lf
    look like a complete, exact number.
    """
    msp = doc.modelspace()
    inserts = [
        e for e in msp
        if e.dxftype() == "INSERT" and e.dxf.name.upper().startswith(SHEAR_TEXT_PREFIX)
    ]

    total_in = 0
    segment_count = 0
    unparseable_count = 0
    for ins in inserts:
        len_text = ""
        for attrib in ins.attribs:
            if attrib.dxf.tag.upper() == "LEN":
                len_text = (attrib.dxf.text or "").strip()
                break
        if not len_text:
            continue  # blank LEN (##=HFX on both real files) -- not length-bearing, not an error
        match = _LEN_RE.search(len_text)
        if not match:
            unparseable_count += 1
            continue
        feet, inches = int(match.group(1)), int(match.group(2))
        total_in += feet * 12 + inches
        segment_count += 1

    warning = None
    if unparseable_count:
        warning = (
            f"{unparseable_count} SHEAR-TEXT insert(s) had a LEN value in an unrecognized "
            "format and were excluded -- total_lf may be an undercount, check LEN attribute format"
        )

    return {
        "total_lf": round(total_in / 12, 1), "segment_count": segment_count,
        "estimated": False, "warning": warning,
    }


def analyze_dwg_quantities(dwg_path: str | Path, work_dir: str | Path) -> dict:
    """Single entry point for DWG uploads: one DWG -> DXF conversion, all geometry counts."""
    dxf_path = dwg_to_dxf(dwg_path, work_dir)
    doc = ezdxf.readfile(dxf_path)
    return {"holdowns": count_holdown_markers(doc), "shear_wall": analyze_shear_wall_lf(doc)}


def holdowns_to_hardware_list(by_model: dict[str, int]) -> list[dict]:
    """Convert analyze_dwg_holdowns()['by_model'] to the raw_json hardware shape."""
    return [{"model": m, "qty": q} for m, q in sorted(by_model.items())]
