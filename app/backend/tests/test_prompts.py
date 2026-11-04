from app.pipeline.prompts import EXTRACTION_PROMPTS, RETRY_PROMPTS, schedules_prompt_for


def test_floor_framing_prompts_request_hanger_field():
    assert '"hanger"' in EXTRACTION_PROMPTS["floor_framing"]
    assert '"hanger"' in RETRY_PROMPTS["floor_framing"]


def test_roof_framing_prompts_request_hanger_field():
    assert '"hanger"' in EXTRACTION_PROMPTS["roof_framing"]
    assert '"hanger"' in RETRY_PROMPTS["roof_framing"]


def test_schedules_prompt_plain_for_dense_general_notes_page():
    """Regression (2026-11-04): a dense general-notes page with no area table must
    get the plain schedules prompt -- the area-table guidance, even added to the
    same prompt, was confirmed (by direct real-API A/B testing against a real
    client PDF) to suppress lumber_specs/concrete_specs extraction on pages like
    this one, which have nothing to do with total_sqft at all."""
    dense_notes_text = "SEISMIC DESIGN CATEGORY D\n" + "DOUGLAS FIR - LARCH\n" * 50
    assert schedules_prompt_for(dense_notes_text) == EXTRACTION_PROMPTS["schedules"]


def test_schedules_prompt_area_table_for_la_permit_cover_sheet():
    """The detailed area-table guidance only applies to a page that actually looks
    like an LA-permit project-data/area-calculation sheet."""
    cover_sheet_text = "PROJECT DATA\nAREA CALCULATION\nBLDG CODE SF:(-EXTERIOR WALLS): 2,927 SF"
    prompt = schedules_prompt_for(cover_sheet_text)
    assert prompt != EXTRACTION_PROMPTS["schedules"]
    assert "BLDG CODE SF" in prompt


def test_schedules_area_table_prompt_still_requests_every_field():
    """The area-table prompt variant must be a superset of the plain prompt's JSON
    schema -- it should only add total_sqft guidance, never drop a field."""
    from app.pipeline.prompts import SCHEDULES_AREA_TABLE_PROMPT
    for field in ('"lumber_specs"', '"concrete_specs"', '"nailing_schedule"', '"sheet_list"'):
        assert field in SCHEDULES_AREA_TABLE_PROMPT
