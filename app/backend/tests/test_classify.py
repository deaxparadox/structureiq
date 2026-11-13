from app.pipeline.classify import _apply_schedule_override, _secondary_category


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
