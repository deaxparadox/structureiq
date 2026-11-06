import math
import re
from collections import Counter

from app.pipeline.hardware import is_real_model, normalise_model
from app.pipeline.quantities import estimate_quantities

_HARDWARE_PHASE_TO_LABEL = {
    "foundation": "FOUNDATION", "floor_framing": "FLOOR FRAMING",
    "wall_framing": "WALL FRAMING", "roof_framing": "ROOF FRAMING",
    "general": "GENERAL / CONNECTIONS",
}

_ENGINEERED_KEYWORDS = ("TJI", "PARALLAM", "MICROLLAM", "LVL", "GLULAM", "I-JOIST", "I JOIST")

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
    if _is_engineered(size):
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
        if not s:
            continue
        match = _GRADE_RE.search(s)
        if match:
            candidates.append(match.group(0).strip().upper())
    counts = Counter(candidates)
    return counts.most_common(1)[0][0] if counts else ""


def _dimensional_lumber_line(item: dict, length_ft: float, grade: str) -> dict:
    """Build a line for a dimensional/sawn lumber item (joist, stud, beam, etc).
    length_ft of 0 means no real span/height was extracted -- length and footage
    stay blank rather than showing a fabricated value (CLAUDE.md Rule 5)."""
    size = item.get("size", "")
    qty = item.get("estimated_qty", 0)
    if length_ft <= 0:
        return {"qty": qty, "size": size, "length": None, "description": grade, "footage": None}
    footage = _board_footage(size, length_ft, qty)
    return {"qty": qty, "size": size, "length": int(length_ft), "description": grade, "footage": footage}


def build_order_list(data: dict) -> dict:
    qty = estimate_quantities(data)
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
        footage = item.get("estimated_qty", 0) * 32
        working[section].append({"qty": item.get("estimated_qty", 0), "size": item.get("size", ""),
                                  "length": None, "description": description, "footage": footage})
        square_ftg_by_section[section] += footage

    for phase, items in data.get("hardware_by_phase", {}).items():
        label = _HARDWARE_PHASE_TO_LABEL.get(phase)
        if label is None:
            continue
        for item in items:
            model = normalise_model(item.get("model", ""))
            qty_val = item.get("qty", 0)
            if not model or not is_real_model(model) or not qty_val:
                continue
            working[label].append({"qty": qty_val, "size": "", "length": None,
                                    "description": f"SST: {model}", "footage": None})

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
