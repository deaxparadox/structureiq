from app.pipeline.classify import _apply_schedule_override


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
