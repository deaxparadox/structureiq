import math
import re
from collections import Counter

from app.pipeline.hardware import (
    extraction_confirmed_models,
    is_real_model,
    normalise_model,
    redistribute_hw_phases,
)
from app.pipeline.quantities import estimate_quantities

_HARDWARE_PHASE_TO_LABEL = {
    "foundation": "FOUNDATION", "floor_framing": "FLOOR FRAMING",
    "wall_framing": "WALL FRAMING", "roof_framing": "ROOF FRAMING",
    "general": "GENERAL / CONNECTIONS",
}

_ENGINEERED_KEYWORDS = ("TJI", "PARALLAM", "MICROLLAM", "LVL", "GLULAM", "GLB", "GLU-LAM",
                        "I-JOIST", "I JOIST", "PSL", "LSL", "TIMBERSTRAND", "BCI")

_NOMINAL_SIZE_RE = re.compile(r'(\d+(?:\.\d+)?)\s*[xX]\s*(\d+(?:\.\d+)?)')

# Real lumber_specs entries are almost always unique full sentences of
# code-citation general notes (e.g. "ALL TIMBER DESIGN... PER 2025 CBC"), not
# short repeated grade labels -- picking the literal "most common" string
# among them returns an arbitrary, unrelated sentence. This extracts just the
# species+grade phrase from whichever sentence actually states it.
_GRADE_RE = re.compile(
    r'(DOUGLAS FIR-LARCH|DOUG(?:LAS)? FIR|HEM-FIR|HEM FIR|SOUTHERN PINE|SPF|SPRUCE-PINE-FIR)'
    r'[^.]{0,40}?(NO\.\s*\d|#\d|STUD GRADE|CONSTRUCTION GRADE|SELECT STRUCTURAL)'
    r'(?:[^.]{0,20}?OR BETTER)?',
    re.IGNORECASE,
)


def _is_engineered(size: str) -> bool:
    size_upper = size.upper()
    return any(kw in size_upper for kw in _ENGINEERED_KEYWORDS)


def _board_footage(size: str, length_ft: float, qty: int) -> int | None:
    # Sawn nominal dimensional-lumber sizes are always whole numbers -- a
    # fraction means an engineered product, even one not on the keyword list
    # (e.g. "3 1/2 X 11 7/8 PSL"), and must never get a fabricated footage.
    if "/" in size or _is_engineered(size):
        return None
    match = _NOMINAL_SIZE_RE.search(size)
    if not match:
        return None
    thickness_in, width_in = float(match.group(1)), float(match.group(2))
    return round(qty * thickness_in * width_in * length_ft / 12)


def _round_to_stock_length(span_ft: float) -> int:
    """0 means "no real span extracted" — stays 0, never a fabricated minimum."""
    if span_ft <= 0:
        return 0
    return max(2, math.ceil(span_ft / 2) * 2)


def _project_grade_description(lumber_specs: list[str]) -> str:
    candidates = []
    for s in lumber_specs:
        if not s or not isinstance(s, str):
            continue
        match = _GRADE_RE.search(s)
        if match:
            candidates.append(match.group(0).strip().upper())
    counts = Counter(candidates)
    return counts.most_common(1)[0][0] if counts else ""


def _lumber_line_description(item: dict, grade: str) -> str:
    """estimate_wall_framing() tags each item with wall_type ("Exterior"/
    "Interior"); estimate_rafters()/estimate_beams() tag theirs with a plain
    member_label ("Rafters"/"Beams"). Without a label, grade alone is all
    there is to show; losing wall_type left the project's two biggest lumber
    lines (ext/int studs) with no description at all when grade also failed
    to match (found validating against a real project, 2026-11-11)."""
    wall_type = item.get("wall_type")
    if wall_type:
        label = f"{wall_type} Wall Studs"
    else:
        label = item.get("member_label")
    if not label:
        return grade
    return f"{label} — {grade}" if grade else label


def _dimensional_lumber_line(item: dict, length_ft: float, grade: str) -> dict:
    """Build a line for a dimensional/sawn lumber item (joist, stud, beam, etc).
    length_ft of 0 means no real span/height was extracted -- length and footage
    stay blank rather than showing a fabricated value (CLAUDE.md Rule 5)."""
    size = item.get("size", "")
    qty = item.get("estimated_qty", 0)
    estimated = item.get("estimated", True)
    description = _lumber_line_description(item, grade)
    if length_ft <= 0:
        return {"qty": qty, "size": size, "length": None, "description": description,
                "footage": None, "estimated": estimated}
    footage = _board_footage(size, length_ft, qty)
    return {"qty": qty, "size": size, "length": int(length_ft), "description": description,
            "footage": footage, "estimated": estimated}


def _sheet_sqft(size: str) -> int:
    """Plywood/sheet-goods area from its size string (e.g. "4x8" -> 32, "4x10"
    -> 40) -- falls back to the standard 32 sqft/sheet only when unparseable."""
    match = _NOMINAL_SIZE_RE.search(size)
    if not match:
        return 32
    return round(float(match.group(1)) * float(match.group(2)))


def build_order_list(data: dict) -> dict:
    # Respect saved quantities when present -- a DWG-only project deliberately
    # saves estimated=False with every list empty (dwg_worker.py) so no
    # invented lumber appears; always recomputing would silently discard that.
    # Mirrors generator.py's own fallback exactly.
    qty = data.get("quantities") or estimate_quantities(data)
    grade = _project_grade_description(data.get("lumber_specs", []))

    working: dict[str, list[dict]] = {
        "FOUNDATION": [], "FLOOR FRAMING": [], "WALL FRAMING": [], "ROOF FRAMING": [],
        "GENERAL / CONNECTIONS": [],
    }
    board_ftg_by_section: dict[str, int] = {k: 0 for k in working}

    for item in qty.get("floor_framing", []):
        length_ft = _round_to_stock_length(item.get("span_ft", 0) or 0)
        line = _dimensional_lumber_line(item, length_ft, grade)
        working["FLOOR FRAMING"].append(line)
        if line["footage"]:
            board_ftg_by_section["FLOOR FRAMING"] += line["footage"]

    for item in qty.get("wall_framing", []):
        length_ft = item.get("stud_length_ft", 0) or 0
        line = _dimensional_lumber_line(item, length_ft, grade)
        working["WALL FRAMING"].append(line)
        if line["footage"]:
            board_ftg_by_section["WALL FRAMING"] += line["footage"]

    for item in qty.get("beams", []):
        length_ft = _round_to_stock_length(item.get("span_ft", 0) or 0)
        line = _dimensional_lumber_line(item, length_ft, grade)
        working["FLOOR FRAMING"].append(line)
        if line["footage"]:
            board_ftg_by_section["FLOOR FRAMING"] += line["footage"]

    for item in qty.get("rafters", []):
        length_ft = _round_to_stock_length(item.get("span_ft", 0) or 0)
        line = _dimensional_lumber_line(item, length_ft, grade)
        working["ROOF FRAMING"].append(line)
        if line["footage"]:
            board_ftg_by_section["ROOF FRAMING"] += line["footage"]

    square_ftg_by_section: dict[str, int] = {k: 0 for k in working}
    _PLYWOOD_SECTION_BY_PREFIX = (
        ("Subfloor", "FLOOR FRAMING"),
        ("Wall sheathing", "WALL FRAMING"),
        ("Roof sheathing", "ROOF FRAMING"),
    )
    for item in qty.get("plywood", []):
        description = item.get("description", "")
        section = next((s for prefix, s in _PLYWOOD_SECTION_BY_PREFIX if description.startswith(prefix)), None)
        if section is None:
            continue
        size = item.get("size", "")
        footage = item.get("estimated_qty", 0) * _sheet_sqft(size)
        working[section].append({"qty": item.get("estimated_qty", 0), "size": size,
                                  "length": None, "description": description, "footage": footage,
                                  "estimated": item.get("estimated", True)})
        square_ftg_by_section[section] += footage

    # Calculated hanger hardware (qty["hardware"], 15% waste -- confirmed by
    # Melvin 2026-08-20): a core line in a real lumber-yard order, e.g.
    # LUS210 x410 in the gold-standard EST618017 order (procurement_format.md).
    # estimate_hanger_hardware() intentionally sums floor+roof counts for the
    # same model into one entry with no field saying which phase(s) contributed
    # (see its own docstring) -- GENERAL / CONNECTIONS is the honest bucket,
    # not a guessed floor/roof split from note text.
    # Skip any model already counted below from real plan extraction
    # (hardware_by_phase) -- qty["hardware"] is a sqft/LF-derived formula
    # estimate for the same physical part, and showing both as separate
    # lines with different quantities and no cross-reference is a confirmed
    # real bug (508 Via De La Paz's A35: 170 here vs 9 from extraction;
    # docs/pipeline-findings.md §37).
    _confirmed = extraction_confirmed_models(data.get("hardware_by_phase", {}))
    for item in qty.get("hardware", []):
        hanger = item.get("hanger", "")
        if not hanger or normalise_model(hanger) in _confirmed:
            continue
        working["GENERAL / CONNECTIONS"].append({
            "qty": item.get("estimated_qty", 0), "size": item.get("size", ""), "length": None,
            "description": f"SST: {hanger}", "footage": None,
            "estimated": item.get("estimated", True),
        })

    for phase, items in redistribute_hw_phases(data.get("hardware_by_phase", {})).items():
        label = _HARDWARE_PHASE_TO_LABEL.get(phase)
        if label is None:
            continue
        for item in items:
            model = normalise_model(item.get("model", ""))
            qty_val = item.get("qty", 0)
            if not model or not is_real_model(model) or not qty_val:
                continue
            working[label].append({"qty": qty_val, "size": "", "length": None,
                                    "description": f"SST: {model}", "footage": None,
                                    "estimated": False})

    # DWG-derived holdown counts: the one verified-exact figure this app
    # produces (shape-based CAD geometry, cad_dwg.py) -- never an estimate.
    for item in data.get("dwg_holdowns", []):
        model = item.get("model", "")
        qty_val = item.get("qty", 0)
        if not model or not qty_val:
            continue
        working["FOUNDATION"].append({"qty": qty_val, "size": "", "length": None,
                                       "description": f"SST: {model}", "footage": None,
                                       "estimated": False})

    board_ftg_total = sum(board_ftg_by_section.values())
    square_ftg_total = sum(square_ftg_by_section.values())

    sections = []
    ln = 0
    for label in ("FOUNDATION", "FLOOR FRAMING", "WALL FRAMING", "ROOF FRAMING", "GENERAL / CONNECTIONS"):
        if not working[label]:
            continue
        lines = []
        for line in working[label]:
            ln += 1
            lines.append({"ln": ln, **line})
        sections.append({"label": label, "lines": lines,
                          "board_ftg": board_ftg_by_section[label], "square_ftg": square_ftg_by_section[label]})

    return {"sections": sections, "board_ftg_total": board_ftg_total, "square_ftg_total": square_ftg_total}
