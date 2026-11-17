from concurrent.futures import Future

import app.pipeline.classify as classify
from app.pipeline.classify import (
    _apply_architectural_roof_override,
    _apply_architectural_wall_section_override,
    _apply_schedule_override,
    _is_architectural_sheet_no,
    _resolve_texts,
    _secondary_category,
)


class _SyncPool:
    """Test double for ProcessPoolExecutor -- runs .submit()'s call
    synchronously in-process instead of in a worker process, so tests can
    monkeypatch classify.extract_text_from_scanned_page directly."""
    def submit(self, fn, *args):
        future = Future()
        future.set_result(fn(*args))
        return future


def _long(text: str) -> str:
    """Pad text past the 500-char threshold without changing its meaning."""
    return text + " " + ("x" * 500)


def test_skip_page_with_area_calculation_recovers_to_schedules():
    """Regression: an LA-permit cover/project-data sheet (carries total_sqft
    via BLDG CODE SF / TOTAL RFA) was being classified "skip" by Vision and
    the override never fired for "skip" at all -- found 2026-11-04 debugging
    a real client PDF whose total_sqft came back 0 because this exact sheet
    was silently dropped before extraction ever ran."""
    text = _long("PROJECT DATA\nAREA CALCULATION\nBLDG CODE SF:(-EXTERIOR WALLS): 2,927 SF")
    assert _apply_schedule_override("skip", text) == "schedules"


def test_skip_page_with_total_rfa_recovers_to_schedules():
    text = _long("TOTAL RFA: 2,800 SF")
    assert _apply_schedule_override("skip", text) == "schedules"


def test_skip_page_without_schedule_phrase_stays_skip():
    text = _long("TITLE 24 ENERGY COMPLIANCE FORM, assessor parcel photos")
    assert _apply_schedule_override("skip", text) == "skip"


def test_skip_page_short_text_stays_skip_even_with_phrase():
    """The 500-char floor guards against a short caption/title incidentally
    containing a phrase word -- same threshold as the pre-existing override."""
    assert _apply_schedule_override("skip", "AREA CALCULATION") == "skip"


def test_graphical_category_with_schedule_phrase_still_overrides():
    """Pre-existing behavior (foundation/floor_framing/etc -> schedules) must
    be unchanged by extracting this into its own function."""
    text = _long("SEISMIC DESIGN CATEGORY D, SOIL BEARING CAPACITY 1500 PSF")
    assert _apply_schedule_override("foundation", text) == "schedules"


def test_other_category_unaffected():
    text = _long("SEISMIC DESIGN CATEGORY D")
    assert _apply_schedule_override("framing_details", text) == "framing_details"


def test_foundation_plan_with_incidental_special_inspection_note_not_overridden():
    """Regression: "SPECIAL INSPECTION" is a routine footing/detail annotation
    that appears directly on real foundation PLAN pages (not just schedule/
    spec sheets) -- found 2026-11-12 on 508 Via De La Paz's real Foundation
    Plan (sheet S-1), whose real text includes "...TIES fc = 3000 PSI
    (DETAIL 2/ HFX-1) SPECIAL INSPECTION REQUIRED DENOTES 4 X 8 POST FOR 7X
    BEAMS...". Vision correctly classified this page "foundation", but the
    override reclassified it to "schedules" solely on this one incidental
    phrase, silently dropping the page's real hold-down/footing data from
    extraction entirely (confirmed: this exact phrase also appears 2-25+
    times across every other real project PDF tested this engagement,
    including plainly graphical plan pages -- not schedule-exclusive)."""
    text = _long(
        "FOUNDATION PLAN DENOTES 4 X 4 POST U.N.O. DENOTES NEW CONT. FTG. "
        "DENOTES SIMP. HDU2 HOLDOWN LEGEND ... TIES fc = 3000 PSI "
        "(DETAIL 2/ HFX-1) SPECIAL INSPECTION REQUIRED DENOTES 4 X 8 POST FOR 7X BEAMS"
    )
    assert _apply_schedule_override("foundation", text) == "foundation"


# ── _secondary_category: combined sheets carrying a second category's
# schedule table (docs/pipeline-findings.md §24, extended in §32) ──────────

def test_floor_framing_schedule_phrase_adds_floor_framing_secondary():
    text = "SOME SHEET WITH A FLOOR FRAMING SCHEDULE TABLE ON IT"
    assert _secondary_category("foundation", text) == "floor_framing"


def test_floor_framing_primary_has_no_secondary_for_its_own_phrase():
    text = "SOME SHEET WITH A FLOOR FRAMING SCHEDULE TABLE ON IT"
    assert _secondary_category("floor_framing", text) is None


def test_shearwall_schedule_one_word_adds_wall_framing_secondary():
    """Real LHERT SONG sheet S-2.2 (combined 2nd floor framing plan + shear
    wall schedule): classified 'floor_framing' by Vision, but carries its own
    SHEARWALL SCHEDULE table -- the A35/LTP4 extraction (§32) never ran on it
    until this secondary-category path existed. Real text from that sheet:
    '...10" SHEARWALL SCHEDULE NAIL...'."""
    text = '10"\nSHEARWALL SCHEDULE\nNAILING'
    assert _secondary_category("floor_framing", text) == "wall_framing"


def test_shear_wall_schedule_two_words_also_adds_wall_framing_secondary():
    """Some firms space it as two words (Whaleon's 'SHEAR WALL SCHEDULE
    (S.W.S.)', §30) -- both spellings must trigger."""
    text = "SHEAR WALL SCHEDULE (S.W.S.)"
    assert _secondary_category("roof_framing", text) == "wall_framing"


def test_shearwall_schedule_phrase_on_wall_framing_primary_has_no_secondary():
    text = "SHEARWALL SCHEDULE"
    assert _secondary_category("wall_framing", text) is None


def test_no_matching_phrase_returns_none():
    assert _secondary_category("foundation", "GENERAL NOTES ONLY") is None


def test_resolve_texts_returns_native_text_without_calling_ocr(monkeypatch):
    def _boom(pdf_path, page_index):
        raise AssertionError("OCR must not run when a native text layer exists")
    monkeypatch.setattr(classify, "extract_text_from_scanned_page", _boom)
    result = _resolve_texts("plan.pdf", [0], ["NAILING SCHEDULE"], _SyncPool())
    assert result == ["NAILING SCHEDULE"]


def test_resolve_texts_falls_back_to_ocr_when_native_text_is_empty(monkeypatch):
    # Regression: a fully scanned PDF (confirmed real case -- Paseo Miramar,
    # 57/57 pages with zero native text layer) left every page's "text" ""
    # forever, unconditionally blacking out _apply_schedule_override, the
    # foundation-title override, and _secondary_category.
    monkeypatch.setattr(classify, "extract_text_from_scanned_page",
                         lambda pdf_path, page_index: "FOUNDATION PLAN")
    result = _resolve_texts("plan.pdf", [4], [""], _SyncPool())
    assert result == ["FOUNDATION PLAN"]


def test_resolve_texts_falls_back_to_ocr_when_native_text_is_whitespace_only(monkeypatch):
    monkeypatch.setattr(classify, "extract_text_from_scanned_page",
                         lambda pdf_path, page_index: "NAILING SCHEDULE")
    result = _resolve_texts("plan.pdf", [4], ["   \n  "], _SyncPool())
    assert result == ["NAILING SCHEDULE"]


def test_resolve_texts_passes_through_the_right_page_index(monkeypatch):
    seen = []
    def _record(pdf_path, page_index):
        seen.append((pdf_path, page_index))
        return "TEXT"
    monkeypatch.setattr(classify, "extract_text_from_scanned_page", _record)
    _resolve_texts("plan.pdf", [12], [""], _SyncPool())
    assert seen == [("plan.pdf", 12)]


def test_resolve_texts_handles_a_mixed_batch_independently(monkeypatch):
    # Only the empty-native-text pages should trigger OCR; pages that
    # already have a usable native text layer must pass through untouched.
    monkeypatch.setattr(classify, "extract_text_from_scanned_page",
                         lambda pdf_path, page_index: f"OCR page {page_index}")
    result = _resolve_texts(
        "plan.pdf",
        [0, 1, 2, 3],
        ["NATIVE TEXT", "", "   ", "MORE NATIVE TEXT"],
        _SyncPool(),
    )
    assert result == ["NATIVE TEXT", "OCR page 1", "OCR page 2", "MORE NATIVE TEXT"]


# --- _is_architectural_sheet_no ----------------------------------------------

def test_architectural_sheet_no_hyphen_form():
    assert _is_architectural_sheet_no("A-9.0")


def test_architectural_sheet_no_dot_form():
    assert _is_architectural_sheet_no("A.9.1")


def test_architectural_sheet_no_no_separator_form():
    # Regression: the real case that exposed this gap -- Woodlane Court's
    # sheet number is "A5.1", no hyphen or dot after the letter, which the
    # original startswith("A-")/startswith("A.") check silently missed.
    assert _is_architectural_sheet_no("A5.1")


def test_architectural_sheet_no_structural_sheet_not_matched():
    assert not _is_architectural_sheet_no("S-4")


def test_architectural_sheet_no_bare_letter_not_matched():
    # "A" alone (or "ARCH", any non-digit after it) isn't a sheet number.
    assert not _is_architectural_sheet_no("A")
    assert not _is_architectural_sheet_no("ARCH")


def test_architectural_sheet_no_empty_string():
    assert not _is_architectural_sheet_no("")


# --- _apply_architectural_roof_override --------------------------------------

def test_architectural_roof_override_by_sheet_number():
    # Regression: Woodlane Court sheet A5.1 -- an architectural roof plan
    # (vent calcs, roofing material, tile layout, zero structural content)
    # classified "roof_framing" by Vision because both show an overhead
    # roof shape from above.
    assert _apply_architectural_roof_override("roof_framing", "A5.1", "") == "skip"


def test_architectural_roof_override_by_title_phrase():
    text = "ROOF PLAN 1/4\" = 1'-0\" A5.1"
    assert _apply_architectural_roof_override("roof_framing", "", text) == "skip"


def test_architectural_roof_override_does_not_fire_on_real_roof_framing_plan():
    # The real structural sheet (Woodlane Court S-4, "UPPER ROOF FRAMING
    # PLAN") must be left alone -- "ROOF PLAN" is not a contiguous substring
    # of "ROOF FRAMING PLAN", so the title-phrase check alone can't misfire,
    # and the sheet number doesn't start with A either.
    text = "UPPER ROOF FRAMING PLAN SCALE: 1/4\"=1'-0\" S-4"
    assert _apply_architectural_roof_override("roof_framing", "S-4", text) == "roof_framing"


def test_architectural_roof_override_only_applies_to_roof_framing_category():
    assert _apply_architectural_roof_override("foundation", "A5.1", "ROOF PLAN") == "foundation"


# --- _apply_architectural_wall_section_override -------------------------------

def test_architectural_wall_section_override_by_sheet_number():
    # Regression: Whaleon Residence sheet A4-1.1 "WALL SECTIONS" -- an
    # architectural vertical cross-section detail sheet (roof-to-wall-to-
    # foundation assembly cuts, zero Simpson hardware/schedule content)
    # classified "wall_framing" by Vision because both show "wall" content.
    assert _apply_architectural_wall_section_override("wall_framing", "A4-1.1", "") == "skip"


def test_architectural_wall_section_override_by_title_phrase():
    text = "WALL SECTIONS SCALE: 3/4\" = 1'-0\""
    assert _apply_architectural_wall_section_override("wall_framing", "", text) == "skip"


def test_architectural_wall_section_override_does_not_fire_on_real_wall_framing_plan():
    # The real structural sheet (LHERT SONG S-2.1, "FOUNDATION AND BASEMENT
    # PLANS" with a real Shearwall Schedule) must be left alone.
    text = "FOUNDATION AND BASEMENT PLANS SHEARWALL SCHEDULE"
    assert _apply_architectural_wall_section_override("wall_framing", "S-2.1", text) == "wall_framing"


def test_architectural_wall_section_override_only_applies_to_wall_framing_category():
    assert _apply_architectural_wall_section_override("foundation", "A4-1.1", "WALL SECTIONS") == "foundation"
