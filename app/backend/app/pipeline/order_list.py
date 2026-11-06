import math
import re
from collections import Counter

_ENGINEERED_KEYWORDS = ("TJI", "PARALLAM", "MICROLLAM", "LVL", "GLULAM", "I-JOIST", "I JOIST")

_NOMINAL_SIZE_RE = re.compile(r'(\d+(?:\.\d+)?)\s*[xX]\s*(\d+(?:\.\d+)?)')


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
    counts = Counter(s.strip() for s in lumber_specs if s and s.strip())
    return counts.most_common(1)[0][0] if counts else ""
