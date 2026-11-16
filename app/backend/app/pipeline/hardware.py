"""Single source of truth for Simpson-hardware model normalisation, validity
filtering, and list cleaning. Used by aggregate.py (clean stored raw_json) and
report/generator.py (render-time defense). Consolidates three previously
duplicated normalise helpers + the generator's _is_real_model filter.
"""
import re


def normalise_model(m: str) -> str:
    """Normalise a hardware model for dedup: strip 'Simpson'/'Simpson Strong-Tie'/
    'SIMP.' prefixes ('Simpson H1' == 'SIMP. H1' == 'H1'), trailing schedule
    footnote markers ('HDU11*' == 'HDU11' — the asterisk is a schedule note, not
    a product code), and a stylistic hyphen in a short-prefix part number
    ('A-35' == 'A35' — confirmed real dedup miss on 2624 St George St, where
    Vision extracted 'SIMP. A-35' and OCR callout-counted the same part as bare
    'A35', producing two unreconciled simpson_hardware entries for one part;
    docs/pipeline-findings.md §37). Does not touch a hyphen elsewhere in the
    string (e.g. 'HUG410-SDS', 'SET-XP') — those are real part-number suffixes,
    not stylistic variants, and collapsing them would risk merging distinct
    models."""
    if not m:
        return ""
    m = m.strip()
    for prefix in ("Simpson Strong-Tie ", "Simpson Strong Tie ", "Simpson ", "SIMPSON ",
                    "SIMP. ", "SIMP."):
        if m.upper().startswith(prefix.upper()):
            m = m[len(prefix):].strip()
            break
    # Trailing footnote asterisk(s): "HDU11*", "HDU8 *" -> "HDU11", "HDU8"
    m = re.sub(r"\s*\*+\s*$", "", m).strip()
    # Stylistic hyphen right after a 1-2 letter prefix, immediately before a
    # digit: "A-35" -> "A35", "U-26" -> "U26". Narrow on purpose (see docstring).
    m = re.sub(r"^([A-Za-z]{1,2})-(\d)", r"\1\2", m)
    return m


_HW_PHASE_MAP = {
    # Foundation: hold-downs, anchor rods
    "foundation":    ("HDU", "PHD", "HDUE", "SSTB", "SB1", "CNW"),
    # Wall: straps + shear-transfer clips (A35/LTP4 — real order qty confirmed
    # in procurement_format.md: A35 x500, LTP4 x800)
    "wall_framing":  ("CMST", "MSTC", "MST", "CS14", "CS16", "ST62", "LSTA", "A35", "LTP"),
    # Roof: hurricane ties
    "roof_framing":  ("HGA", "H2.5", "H10"),
    # Floor: joist hangers, beam connectors
    "floor_framing": ("LUS", "ITS", "HUS", "HUC", "HUCQ", "HHUS", "HGUS"),
}
_HW_EXACT_PHASE = {"H1": "roof_framing", "H2": "roof_framing", "H2.5A": "roof_framing",
                   "H10": "roof_framing", "H2.5": "roof_framing"}


def hw_phase(model: str) -> str:
    m = model.upper()
    if m in _HW_EXACT_PHASE:
        return _HW_EXACT_PHASE[m]
    if m.startswith("HDU") or m.startswith("PHD") or m.startswith("SSTB"):
        return "foundation"
    for phase, prefixes in _HW_PHASE_MAP.items():
        if any(m.startswith(p.upper()) for p in prefixes):
            return phase
    return "general"


def redistribute_hw_phases(hw_by_phase: dict) -> dict:
    """Re-apply phase assignment by model (via hw_phase()) rather than trusting
    the upstream-extracted phase key -- used at render time so cached results
    are also correct, and shared by every consumer of hardware_by_phase so two
    outputs never disagree about which section a model belongs in."""
    out: dict[str, list] = {k: [] for k in hw_by_phase}
    for phase, items in hw_by_phase.items():
        for item in items:
            model = normalise_model(item.get("model", ""))
            if not model:
                continue
            correct = hw_phase(model)
            if correct not in out:
                out[correct] = []
            out[correct].append(item)
    return out


# Exact-match junk: generic words + drawing labels + incomplete prefix-only codes.
_PHASE_GENERIC = {
    "nails", "nail", "bolts", "bolt", "screws", "screw", "welds", "weld",
    "strap", "straps", "holdown", "holdowns", "strong-tie", "hardware",
    "anchor bolts", "anchor bolt", "joist hangers", "joist hanger",
    "shear plates", "shear plate", "base plate", "post cap",
    "ohagin roof vent", "ohagin", "roof vent", "sim. hanger",
    "post base", "holdown strap",
    "hss",
    # Generic fasteners
    "pan head screw", "countersunk screw", "countersunk screws",
    # Sealants / membranes / tapes
    "epdm", "epdm seal", "neoprene", "neoprene pad", "neoprene bad",
    "vhb tape", "vhb", "sealant",
    # Incomplete prefix-only codes (Gemini drops the numeric suffix).
    # Full models (LUS26, HUCQ410, ABU66, HDU5) are unaffected — not exact matches.
    "lus", "hucq", "abu", "hus", "lts", "cmst", "mstc", "hdu",
    # WSWH alone is a product family (WSWH-18, WSWH-24, WSWH-TP18) — bare prefix is unorderable.
    "wswh",
    # Lumber grades / material specs — not hardware
    "psl", "lvl", "lsl", "glb", "glulam",
    # Generic connection words — not orderable Simpson models.
    "tie",   # "KING POST to BEAM SIMPSON TIE" framing note
    # Drawing annotation labels confirmed by Melvin as non-Simpson (2026-06-19)
    "ab123", "eb456", "ea456", "ls456", "ab6", "sp789",
    # MEP / non-structural
    "hanger rod", "rod hanger", "e8005",
    # Electrical / fire-listing noise found in raw_json (2026-06-23)
    "lutron",
}

# Non-structural brand prefixes (lowercased startswith).
_NON_STRUCTURAL_BRANDS = (
    "schluter", "pemko", "astm no", "grace ", "allweather", "panda ",
    "contega", "intello", "western ", "hook #", "bronze ", "sim. ", "sim.",
    "jh", "redguard", "nds ", "zoeller", "bilco", "maxeon", "sol-ark",
    "discover ", "lutron", "leviton", "hubbel",  # electrical brands
    "ul u", "ul l",  # UL fire-rating listings (UL U309, UL L501) — not hardware
    "detail",  # "Detail 19/32/..." = plan detail-callout references, not a model
    "see detail", "see ",
    "hutf",  # drawing annotation label ("H.T.F. 4x12" etc.), not a Simpson product
    "velux",  # skylight brand; appears wrapped around ICC-ES report numbers
)

# Substrings that disqualify any model regardless of prefix/suffix.
_GENERIC_SUBSTRINGS = (
    "aluminum angle", "aluminum channel", "steel angle", "steel channel",
    "hss", "bolt", "dia.", "glazing", "stainless", "sleeve", "shock",
    " series", "screw", "pipe", "pvc", "receptacle",
    # ICC-ES evaluation report numbers can appear anywhere in the string
    # e.g. "VELUX (ICC-ESC NER-216)" or "ICC-ESR NER-210" — moved from _NON_STRUCTURAL_BRANDS.
    "icc-", "ner-", "esr-",
)

_NAIL_PATTERN = re.compile(r"^\d+d$")   # 8d, 10d, 16d
_DIGIT_START = re.compile(r"^\d")        # 1/2" DIA. BOLTS, 3-#5
_CATALOG_START = re.compile(r"^#")       # #1301-410, #896


def is_real_model(m: str) -> bool:
    """True if `m` is a plausible structural-hardware model (not noise/label)."""
    if not m:
        return False
    # 1-2 char codes (B1/W1/S1) are drawing labels; H-series (H1/H2) are real.
    if len(m) < 3 and not m.upper().startswith("H"):
        return False
    ml = m.lower()
    if ml in _PHASE_GENERIC:
        return False
    if _NAIL_PATTERN.match(ml):
        return False
    if _DIGIT_START.match(ml):
        return False
    if _CATALOG_START.match(ml):
        return False
    if any(ml.startswith(b) for b in _NON_STRUCTURAL_BRANDS):
        return False
    if any(sub in ml for sub in _GENERIC_SUBSTRINGS):
        return False
    return True


def _qty_of(h: dict) -> int:
    try:
        return int(h.get("qty", h.get("qty_mentioned", 0)) or 0)
    except (ValueError, TypeError):
        return 0


def clean_hardware_list(items: list, keep_zero: bool = False) -> list:
    """Dedup hardware by normalised model (keep highest qty), drop noise, and —
    unless keep_zero — drop pure-zero/None-qty items. Output entries are
    {model, qty[, qty_source]}; this is what an orderable takeoff needs and
    matches what the PDF phase tables already render."""
    best: dict[str, dict] = {}
    for h in items:
        if not isinstance(h, dict):
            continue
        model = normalise_model(h.get("model", ""))
        if not is_real_model(model):
            continue
        qty = _qty_of(h)
        cur = best.get(model)
        if cur is None or qty > cur["qty"]:
            entry = {"model": model, "qty": qty}
            if h.get("qty_source"):
                entry["qty_source"] = h["qty_source"]
            best[model] = entry
    return [e for e in best.values() if e["qty"] > 0 or keep_zero]


def clean_result_hardware(result: dict) -> dict:
    """Clean the hardware lists in an aggregated result in place: the flat
    simpson_hardware list, every hardware_by_phase bucket, and each phase's
    own raw hardware list (foundation.hold_downs, {floor,wall,roof}_framing
    .hardware) — these feed the per-phase report/results checklists and were
    previously left uncleaned, so they still showed every raw duplicate/
    zero-qty schedule-variant entry even after simpson_hardware/
    hardware_by_phase were cleaned up. Idempotent."""
    if isinstance(result.get("simpson_hardware"), list):
        result["simpson_hardware"] = clean_hardware_list(result["simpson_hardware"])
    hbp = result.get("hardware_by_phase")
    if isinstance(hbp, dict):
        for phase, items in hbp.items():
            if isinstance(items, list):
                hbp[phase] = clean_hardware_list(items)

    foundation = result.get("foundation")
    if isinstance(foundation, dict) and isinstance(foundation.get("hold_downs"), list):
        foundation["hold_downs"] = clean_hardware_list(foundation["hold_downs"])
    for phase_key in ("floor_framing", "wall_framing", "roof_framing"):
        phase = result.get(phase_key)
        if isinstance(phase, dict) and isinstance(phase.get("hardware"), list):
            phase["hardware"] = clean_hardware_list(phase["hardware"])

    return result


def extraction_confirmed_models(hardware_by_phase: dict) -> set[str]:
    """Normalised models that already have a real, nonzero count from plan
    extraction (Vision/OCR-callout/callout-engine, as merged into
    hardware_by_phase) -- used to suppress a *second*, independent
    schedule-derived quantity estimate (quantities.hardware, from
    estimate_shear_transfer_hardware/estimate_hanger_hardware) for the same
    physical part. Without this, order_list.py and generator.py each render
    both numbers as separate line items with no indication they're the same
    part (confirmed real bug: 508 Via De La Paz's A35 showed qty=170 from the
    LF-derived estimate AND qty=9 from OCR callout counting in the same
    order list, with nothing reconciling them; docs/pipeline-findings.md
    §37). The extraction-based count is preferred because it comes from
    reading the plan, not from a sqft/LF formula."""
    confirmed: set[str] = set()
    for items in redistribute_hw_phases(hardware_by_phase or {}).values():
        for h in items:
            model = normalise_model(h.get("model", ""))
            if model and is_real_model(model) and _qty_of(h) > 0:
                confirmed.add(model)
    return confirmed
