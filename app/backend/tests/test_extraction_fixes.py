"""Unit tests for the 2026-06-20 extraction-accuracy fixes:
- OCR LF/hardware injection split (foundation-only LF + hardware survives LF==0)
- foundation-only LF page scoping
- project name/address resolution preferring structural title-block pages
See docs/superpowers/plans/2026-06-20-extraction-accuracy-fixes.md
"""
from app.pipeline.aggregate import (
    _resolve_project_field,
    inject_hardware_counts,
    inject_lf_data,
)
from app.pipeline.runner import _ocr_page_indices


def _blank_result() -> dict:
    return {
        "foundation": {
            "footing_types": [{"width_in": 15, "depth_in": 24}],
            "concrete_cubic_yards": 0,
            "total_lf": 0,
            "drawing_scale": "",
            "estimated": False,
        },
        "simpson_hardware": [],
        "hardware_by_phase": {
            "foundation": [], "floor_framing": [], "wall_framing": [],
            "roof_framing": [], "general": [],
        },
        "_ocr_hardware_counts": {},
    }


# --- Task 1: injection split ------------------------------------------------

def test_inject_lf_sets_total_and_cy():
    r = _blank_result()
    inject_lf_data(r, {"grand_total_lf": 76.8, "pages": [], "hardware_counts": {}})
    assert r["foundation"]["total_lf"] == 76.8
    assert r["foundation"]["estimated"] is True
    # 76.8 * (15/12) * (24/12) / 27 ≈ 7.1
    assert r["foundation"]["concrete_cubic_yards"] > 0


def test_inject_lf_zero_is_noop():
    r = _blank_result()
    inject_lf_data(r, {"grand_total_lf": 0, "pages": [], "hardware_counts": {}})
    assert r["foundation"]["total_lf"] == 0


def test_inject_hardware_runs_without_lf():
    # Regression: hardware counts were dropped when footing LF == 0 (dead Pass-2).
    r = _blank_result()
    inject_hardware_counts(r, {"A35": 120, "HDU4": 8})
    models = {h["model"]: h for h in r["simpson_hardware"]}
    assert models["A35"]["qty"] == 120
    assert models["HDU4"]["qty"] == 8
    # phase assignment (_phase_for_model heuristic): HDU* -> foundation,
    # A35 -> wall_framing (real shear-transfer clip, see docs/pipeline-findings.md §32 —
    # previously fell through to "general" since A35/LTP weren't in the prefix map)
    assert "HDU4" in [h["model"] for h in r["hardware_by_phase"]["foundation"]]
    assert "A35" in [h["model"] for h in r["hardware_by_phase"]["wall_framing"]]


def test_inject_hardware_takes_higher_count():
    r = _blank_result()
    r["simpson_hardware"] = [{"model": "A35", "qty": 5}]
    inject_hardware_counts(r, {"A35": 50})
    models = {h["model"]: h for h in r["simpson_hardware"]}
    assert models["A35"]["qty"] == 50
    assert models["A35"]["qty_source"] == "ocr_callout"


def test_inject_hardware_records_custom_source():
    # The plan-symbol-legend pass (docs/pipeline-findings.md §41) is not OCR --
    # tagging its counts "ocr_callout" would misrepresent where the number
    # actually came from (Rule 5: quantities must stay traceable).
    r = _blank_result()
    inject_hardware_counts(r, {"HDU2": 21}, source="pdf_symbol_vector")
    models = {h["model"]: h for h in r["simpson_hardware"]}
    assert models["HDU2"]["qty"] == 21
    assert models["HDU2"]["qty_source"] == "pdf_symbol_vector"
    assert r["hardware_by_phase"]["foundation"][0]["qty_source"] == "pdf_symbol_vector"


def test_inject_hardware_custom_source_on_existing_higher_count():
    r = _blank_result()
    r["simpson_hardware"] = [{"model": "HDU2", "qty": 2}]
    inject_hardware_counts(r, {"HDU2": 21}, source="pdf_symbol_vector")
    models = {h["model"]: h for h in r["simpson_hardware"]}
    assert models["HDU2"]["qty"] == 21
    assert models["HDU2"]["qty_source"] == "pdf_symbol_vector"


# --- Task 1: page scoping ---------------------------------------------------

def test_ocr_page_indices_lf_is_foundation_only():
    pages = [
        {"page": 1, "category": "foundation"},
        {"page": 2, "category": "floor_framing"},
        {"page": 3, "category": "roof_framing"},
        {"page": 4, "category": "framing_details"},
        {"page": 5, "category": "schedules"},
    ]
    lf_idx, hw_idx = _ocr_page_indices(pages)
    assert lf_idx == [0]                 # foundation only (no floor/roof inflation)
    assert hw_idx == [0, 1, 2, 3]        # all structural, not schedules


# --- Task 2: address resolution ---------------------------------------------

def test_address_prefers_titleblock_with_se():
    # Mirrors the LHERT baseline: wrong addr on MORE pages but no SE;
    # correct addr on the structural title-block pages that carry the SE.
    records = [
        {"name": "LHERT-SONG", "address": "8004 GONZAGA AVE", "structural_engineer": ""},
        {"name": "LHERT-SONG", "address": "8004 GONZAGA AVE", "structural_engineer": ""},
        {"name": "LHERT-SONG", "address": "8004 GONZAGA AVE", "structural_engineer": ""},
        {"name": "LHERT-SONG", "address": "3333 CABRILLO BLVD", "structural_engineer": ""},
        {"name": "Lhert-Song", "address": "3333 Cabrillo Blvd", "structural_engineer": "Ashley & Vance"},
        {"name": "Lhert-Song", "address": "3333 Cabrillo Blvd", "structural_engineer": "Sean Galbreath"},
        {"name": "Lhert-Song", "address": "3333 Cabrillo Blvd", "structural_engineer": "Sean Galbreath SE"},
    ]
    addr = _resolve_project_field(records, "address")
    assert "CABRILLO" in addr.upper()
    assert "GONZAGA" not in addr.upper()


def test_address_fallback_when_no_se():
    records = [
        {"name": "X", "address": "100 A ST", "structural_engineer": ""},
        {"name": "X", "address": "100 A ST", "structural_engineer": ""},
        {"name": "X", "address": "200 B ST", "structural_engineer": ""},
    ]
    assert _resolve_project_field(records, "address") == "100 A ST"  # most-common fallback


# --- Increment 4: hardware cleanup ------------------------------------------
from app.pipeline.hardware import is_real_model, normalise_model, clean_hardware_list


def test_is_real_model_filters_noise():
    assert is_real_model("HDU4")
    assert is_real_model("A35")
    assert is_real_model("H1")          # H-series short code allowed
    assert not is_real_model("LUTRON")  # electrical
    assert not is_real_model("UL U309") # fire-rating listing
    assert not is_real_model("")
    assert not is_real_model("B1")      # 2-char non-H drawing label
    assert not is_real_model("10d")     # nail size
    assert not is_real_model("lus")     # bare prefix-only code
    assert not is_real_model("HDU")     # bare HDU prefix — full models HDU2/HDU5 still pass
    # detail-callout references + ICC-ES report numbers are not hardware
    assert not is_real_model("Detail 19")
    assert not is_real_model("Detail 32")
    assert not is_real_model("ICC-ESC NER-216")
    assert not is_real_model("NER-216")
    # Lindblade run-1 noise (2026-06-26)
    assert not is_real_model("TIE")       # generic connection word
    assert not is_real_model("HUTF 412")  # drawing annotation label
    assert not is_real_model("HUTF")      # same family
    assert not is_real_model("WSWH")      # bare prefix — full model is WSWH-18 / WSWH-24
    # Lindblade run-2 noise: ICC-ES report numbers wrapped in brand names
    assert not is_real_model("VELUX (ICC-ESC NER-216)")   # skylight + report number
    assert not is_real_model("VELUX (ICC-ESR NER-210)")
    assert not is_real_model("NER-216")   # bare report number (still blocked)
    assert not is_real_model("ESR-1405")  # ESR variant
    # real models still pass
    assert is_real_model("HDU5") and is_real_model("LUS26") and is_real_model("PCZ")
    assert is_real_model("WSWH-18") and is_real_model("WSWH-24")  # full models unaffected


def test_normalise_model_strips_simpson():
    assert normalise_model("Simpson HDU4") == "HDU4"
    assert normalise_model("HDU4") == "HDU4"
    assert normalise_model("Simpson Strong-Tie A35") == "A35"


def test_clean_hardware_dedup_keeps_highest_qty():
    items = [
        {"model": "HDU8", "qty": 0},
        {"model": "HDU8", "qty": 4, "qty_source": "ocr_callout"},
        {"model": "A35", "qty": 0},  # only-zero -> dropped
    ]
    by = {h["model"]: h for h in clean_hardware_list(items)}
    assert by["HDU8"]["qty"] == 4
    assert by["HDU8"].get("qty_source") == "ocr_callout"
    assert "A35" not in by  # pure-zero dropped


def test_clean_hardware_drops_noise_and_empty():
    items = [{"model": "LUTRON", "qty": 3}, {"model": "HDU4", "qty": 5}, {"model": "", "qty": 2}]
    assert {h["model"] for h in clean_hardware_list(items)} == {"HDU4"}


def test_clean_hardware_keep_zero_flag():
    out = clean_hardware_list([{"model": "HDU4", "qty": 0}], keep_zero=True)
    assert out and out[0]["qty"] == 0


def test_normalise_strips_footnote_asterisk():
    assert normalise_model("HDU11*") == "HDU11"
    assert normalise_model("Simpson HDU8 *") == "HDU8"
    assert normalise_model("WSWH-TP") == "WSWH-TP"  # internal/normal chars untouched


def test_report_survives_malformed_llm_shapes(tmp_path):
    """New firms/plans return strings where dicts are expected — the report must
    render without crashing (regression: 'str' object has no attribute 'get')."""
    from app.report.generator import generate_report
    data = {
        "project": {"name": "T", "address": "A"},
        # nested specs as plain strings (the deployed crash)
        "concrete_specs": [{"type": "Footings", "specs": ["3000 psi at 28 days", "slump 4in"]}],
        "foundation": {"footing_types": ["P1 18x18", {"type": "P2", "width_in": 24, "depth_in": 24}]},
        "floor_framing": {"joists": ["2x10 typ", {"size": "TJI", "span_ft": 16}], "beams": ["GLB"]},
        "roof_framing": {"rafters": ["2x12"]},
        "framing_details": ["see plan", {"description": "x", "hardware": "A35"}],
        "lumber_specs": ["DF#2"],
        "nailing_schedule": ["8d @6"],
        "simpson_hardware": [{"model": "HDU4", "qty": 5}],
    }
    out = tmp_path / "r.pdf"
    generate_report(data, str(out))  # must not raise
    assert out.exists() and out.stat().st_size > 0


def test_clean_hardware_merges_asterisk_variant():
    # The deployed bug: "HDU11" and "HDU11*" (schedule footnote) showed as two rows.
    items = [
        {"model": "HDU11", "qty": 3, "qty_source": "ocr_callout"},
        {"model": "HDU11*", "qty": 30},
        {"model": "HDU14*", "qty": 36},
        {"model": "HDU14", "qty": 1},
    ]
    out = clean_hardware_list(items)
    by = {h["model"]: h for h in out}
    assert set(by) == {"HDU11", "HDU14"}  # no "*" duplicates
    assert by["HDU11"]["qty"] == 30        # keeps higher of the merged pair
    assert by["HDU14"]["qty"] == 36
