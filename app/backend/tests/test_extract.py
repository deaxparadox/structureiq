import json
from unittest.mock import MagicMock, patch

from app.pipeline.extract import (
    _dedupe_sections,
    _dedupe_wall_segments,
    _estimate_lf,
    _fill_derived_lf_totals,
    _image_tiles,
    _sum_wall_segments,
    extract_dimensions_gemini_tiled,
    extract_text,
)


def test_schedules_complete_first_try_no_retry():
    """A complete first result must not trigger a second API call at all."""
    complete = {
        "project_name": "Test", "total_sqft": 2927,
        "lumber_specs": ["a"], "concrete_specs": ["b"], "nailing_schedule": ["c"],
        "sheet_list": [], "notes": [],
    }
    with patch("app.pipeline.extract._extract_text_once", return_value=dict(complete)) as mock_once:
        result = extract_text(None, "some text", "schedules")
    assert mock_once.call_count == 1
    assert result == complete


def test_schedules_partial_miss_retries_and_unions():
    """Regression: a real client PDF had lumber_specs/concrete_specs come back empty
    on one call while nailing_schedule (9 items) and total_sqft didn't -- the old
    is_empty_result 'all empty' check never fired for this. The retry must recover
    the missing fields via a union, without dropping what the first call found."""
    first = {
        "project_name": "Test", "total_sqft": 2927,
        "lumber_specs": [], "concrete_specs": [], "nailing_schedule": ["n1", "n2"],
        "sheet_list": [], "notes": [],
    }
    second = {
        "project_name": "Test", "total_sqft": 2927,
        "lumber_specs": ["l1"], "concrete_specs": ["c1"], "nailing_schedule": ["n1", "n3"],
        "sheet_list": [], "notes": [],
    }
    with patch("app.pipeline.extract._extract_text_once", side_effect=[first, second]) as mock_once:
        result = extract_text(None, "some text", "schedules")
    assert mock_once.call_count == 2
    assert result["lumber_specs"] == ["l1"]
    assert result["concrete_specs"] == ["c1"]
    # n1 appears in both -- union must dedupe, not double it
    assert result["nailing_schedule"] == ["n1", "n2", "n3"]


def test_schedules_zero_total_sqft_retries_and_recovers():
    """Regression: the exact 2026-11-04 bug -- total_sqft 0 on the first call must
    trigger a retry too, not just the 3 list fields."""
    first = {
        "project_name": "Test", "total_sqft": 0,
        "lumber_specs": ["l1"], "concrete_specs": ["c1"], "nailing_schedule": ["n1"],
        "sheet_list": [], "notes": [],
    }
    second = {
        "project_name": "Test", "total_sqft": 2927,
        "lumber_specs": [], "concrete_specs": [], "nailing_schedule": [],
        "sheet_list": [], "notes": [],
    }
    with patch("app.pipeline.extract._extract_text_once", side_effect=[first, second]):
        result = extract_text(None, "some text", "schedules")
    assert result["total_sqft"] == 2927
    # the retry's empty lists must not clobber the primary call's real items
    assert result["lumber_specs"] == ["l1"]


def test_schedules_both_calls_miss_same_field_stays_empty():
    """If neither call finds a field, the merge correctly leaves it empty -- this
    is not a bug the retry can fix (the field may genuinely not be on the page)."""
    both_missing = {
        "project_name": "Test", "total_sqft": 2927,
        "lumber_specs": [], "concrete_specs": [], "nailing_schedule": ["n1"],
        "sheet_list": [], "notes": [],
    }
    with patch("app.pipeline.extract._extract_text_once", side_effect=[dict(both_missing), dict(both_missing)]) as mock_once:
        result = extract_text(None, "some text", "schedules")
    assert mock_once.call_count == 2
    assert result["lumber_specs"] == []
    assert result["concrete_specs"] == []


def test_non_schedules_category_never_retries():
    """The retry/merge logic is scoped to "schedules" only -- other text-extracted
    categories (framing_details, wall_framing) are unaffected."""
    result_data = {"connections": [], "hardware": [], "special_conditions": [], "notes": []}
    with patch("app.pipeline.extract._extract_text_once", return_value=dict(result_data)) as mock_once:
        result = extract_text(None, "some text", "framing_details")
    assert mock_once.call_count == 1
    assert result == result_data


def test_schedules_parse_error_on_first_call_no_retry():
    """A malformed/unparseable first response must be returned as-is -- retrying a
    parse error isn't this fix's job (that's the existing extract_vision pattern)."""
    error_result = {"raw_response": "not json", "parse_error": True}
    with patch("app.pipeline.extract._extract_text_once", return_value=dict(error_result)) as mock_once:
        result = extract_text(None, "some text", "schedules")
    assert mock_once.call_count == 1
    assert result == error_result


def test_schedules_retry_parse_error_keeps_primary_result():
    """If the retry call itself comes back malformed, the primary (incomplete but
    valid) result must still be returned rather than discarded."""
    primary = {
        "project_name": "Test", "total_sqft": 2927,
        "lumber_specs": [], "concrete_specs": ["c1"], "nailing_schedule": ["n1"],
        "sheet_list": [], "notes": [],
    }
    retry_error = {"raw_response": "garbled", "parse_error": True}
    with patch("app.pipeline.extract._extract_text_once", side_effect=[dict(primary), dict(retry_error)]):
        result = extract_text(None, "some text", "schedules")
    assert result["concrete_specs"] == ["c1"]
    assert "parse_error" not in result


# --- _fill_derived_lf_totals -------------------------------------------------

def test_fill_derived_lf_totals_computes_floor_joist_total_when_missing():
    # Regression: real case (3611 Locke Ave) -- Gemini read the real span/
    # spacing/width off the drawing but left total_joist_lf at 0 despite
    # having everything needed to compute it.
    result = {
        "drawing_scale": "1/4\" = 1'-0\"", "joist_span_ft": 9,
        "joist_spacing_in": 16, "floor_width_ft": 25.75, "total_joist_lf": 0,
    }
    out = _fill_derived_lf_totals("floor_framing", result)
    # (25.75 / (16/12) + 2) * 9 = 191.8
    assert out["total_joist_lf"] == 191.8


def test_fill_derived_lf_totals_leaves_a_real_total_alone():
    result = {"joist_span_ft": 9, "joist_spacing_in": 16, "floor_width_ft": 25.75, "total_joist_lf": 750}
    out = _fill_derived_lf_totals("floor_framing", result)
    assert out["total_joist_lf"] == 750


def test_fill_derived_lf_totals_does_not_fabricate_without_real_inputs():
    # Neither span nor width was actually read -- nothing to compute from,
    # must stay 0 rather than invent a number (Rule 5).
    result = {"joist_span_ft": 0, "joist_spacing_in": 16, "floor_width_ft": 0, "total_joist_lf": 0}
    out = _fill_derived_lf_totals("floor_framing", result)
    assert out["total_joist_lf"] == 0


def test_fill_derived_lf_totals_computes_roof_rafter_total_when_missing():
    result = {
        "rafter_span_ft": 12, "rafter_spacing_in": 24,
        "roof_width_ft": 40, "total_rafter_lf": 0,
    }
    out = _fill_derived_lf_totals("roof_framing", result)
    # (40 / (24/12) + 2) * 12 = 264.0
    assert out["total_rafter_lf"] == 264.0


def test_fill_derived_lf_totals_noop_for_unrelated_category():
    result = {"exterior_lf": 100}
    out = _fill_derived_lf_totals("wall_framing", result)
    assert out == {"exterior_lf": 100}


# --- _estimate_lf / _image_tiles / _dedupe_sections --------------------------

def test_estimate_lf_known_formula():
    # (25.75 / (16/12) + 2) * 9 = 191.8125 (unrounded -- callers round)
    assert round(_estimate_lf(9, 25.75, 16), 1) == 191.8


def test_estimate_lf_defaults_spacing_when_zero():
    assert _estimate_lf(9, 25.75, 0) == _estimate_lf(9, 25.75, 16)


def test_image_tiles_returns_four_crops_covering_the_whole_image():
    from PIL import Image
    img = Image.new("RGB", (1000, 800))
    tiles = _image_tiles(img, overlap_frac=0.1)
    assert len(tiles) == 4
    # each tile is roughly half the image in each dimension, plus overlap
    for tile in tiles:
        assert 400 < tile.size[0] < 700
        assert 300 < tile.size[1] < 560


def test_dedupe_sections_collapses_exact_duplicate_from_overlap():
    a = {"member_size": "2x8", "spacing_in": 16, "span_ft": 14, "width_ft": 18}
    b = dict(a)  # same physical member, read again from the adjacent tile
    out = _dedupe_sections([a, b])
    assert len(out) == 1


def test_dedupe_sections_keeps_genuinely_distinct_sections():
    a = {"member_size": "2x8", "spacing_in": 16, "span_ft": 14, "width_ft": 18}
    b = {"member_size": "2x10", "spacing_in": 16, "span_ft": 20, "width_ft": 12}
    out = _dedupe_sections([a, b])
    assert len(out) == 2


def test_dedupe_sections_member_size_match_is_case_insensitive():
    a = {"member_size": "2x8", "spacing_in": 16, "span_ft": 14, "width_ft": 18}
    b = {"member_size": "2X8", "spacing_in": 16, "span_ft": 14, "width_ft": 18}
    out = _dedupe_sections([a, b])
    assert len(out) == 1


# --- extract_dimensions_gemini_tiled -----------------------------------------

def _mock_response(payload: dict):
    resp = MagicMock()
    resp.text = json.dumps(payload)
    return resp


def _blank_image():
    from PIL import Image
    return Image.new("RGB", (200, 160))


def test_tiled_sums_distinct_sections_found_across_different_tiles():
    # Regression: real case (Woodlane Court's actual structural roof
    # framing plan) -- the whole-sheet single-span/width prompt found
    # nothing because no single overall dimension exists, but the sheet
    # has several separately-dimensioned sections a per-tile prompt can
    # find instead.
    responses = [
        _mock_response({"sections": [{"member_size": "2x8", "spacing_in": 16, "span_ft": 12, "width_ft": 16}]}),
        _mock_response({"sections": []}),
        _mock_response({"sections": [{"member_size": "2x10", "spacing_in": 16, "span_ft": 20, "width_ft": 10}]}),
        _mock_response({"sections": []}),
    ]
    mock_model = MagicMock()
    mock_model.generate_content.side_effect = responses
    with patch("app.pipeline.extract.genai") as mock_genai:
        mock_genai.GenerativeModel.return_value = mock_model
        result = extract_dimensions_gemini_tiled("fake-key", _blank_image(), "roof_framing")
    expected = round(_estimate_lf(12, 16, 16) + _estimate_lf(20, 10, 16), 1)
    assert result == {"total_rafter_lf": expected, "estimated": True}


def test_tiled_dedupes_the_same_section_seen_in_two_overlapping_tiles():
    section = {"member_size": "2x8", "spacing_in": 16, "span_ft": 12, "width_ft": 16}
    responses = [
        _mock_response({"sections": [section]}),
        _mock_response({"sections": [dict(section)]}),  # same real member, adjacent tile
        _mock_response({"sections": []}),
        _mock_response({"sections": []}),
    ]
    mock_model = MagicMock()
    mock_model.generate_content.side_effect = responses
    with patch("app.pipeline.extract.genai") as mock_genai:
        mock_genai.GenerativeModel.return_value = mock_model
        result = extract_dimensions_gemini_tiled("fake-key", _blank_image(), "roof_framing")
    # Must NOT double-count -- a single section's worth of LF, not two.
    assert result["total_rafter_lf"] == round(_estimate_lf(12, 16, 16), 1)


def test_tiled_skips_sections_missing_span_or_width():
    responses = [
        _mock_response({"sections": [{"member_size": "2x8", "spacing_in": 16, "span_ft": 0, "width_ft": 18}]}),
        _mock_response({"sections": [{"member_size": "2x10", "spacing_in": 16, "span_ft": 14, "width_ft": 0}]}),
        _mock_response({"sections": []}),
        _mock_response({"sections": []}),
    ]
    mock_model = MagicMock()
    mock_model.generate_content.side_effect = responses
    with patch("app.pipeline.extract.genai") as mock_genai:
        mock_genai.GenerativeModel.return_value = mock_model
        result = extract_dimensions_gemini_tiled("fake-key", _blank_image(), "roof_framing")
    # Neither incomplete section has both values -- nothing to sum, never guessed.
    assert result == {}


def test_tiled_returns_empty_for_unsupported_category():
    assert extract_dimensions_gemini_tiled("fake-key", object(), "foundation") == {}


def test_tiled_returns_empty_when_nothing_found_anywhere():
    responses = [_mock_response({"sections": []}) for _ in range(4)]
    mock_model = MagicMock()
    mock_model.generate_content.side_effect = responses
    with patch("app.pipeline.extract.genai") as mock_genai:
        mock_genai.GenerativeModel.return_value = mock_model
        result = extract_dimensions_gemini_tiled("fake-key", _blank_image(), "floor_framing")
    assert result == {}


def test_tiled_floor_framing_uses_joist_field_name():
    responses = [
        _mock_response({"sections": [{"member_size": "2x8", "spacing_in": 16, "span_ft": 12, "width_ft": 16}]}),
        _mock_response({"sections": []}),
        _mock_response({"sections": []}),
        _mock_response({"sections": []}),
    ]
    mock_model = MagicMock()
    mock_model.generate_content.side_effect = responses
    with patch("app.pipeline.extract.genai") as mock_genai:
        mock_genai.GenerativeModel.return_value = mock_model
        result = extract_dimensions_gemini_tiled("fake-key", _blank_image(), "floor_framing")
    assert "total_joist_lf" in result


# --- wall_framing tiled fallback (_dedupe_wall_segments / _sum_wall_segments) --

def test_dedupe_wall_segments_collapses_exact_duplicate_from_overlap():
    a = {"wall_type": "exterior", "length_ft": 20}
    b = dict(a)
    out = _dedupe_wall_segments([a, b])
    assert len(out) == 1


def test_dedupe_wall_segments_keeps_distinct_segments():
    a = {"wall_type": "exterior", "length_ft": 20}
    b = {"wall_type": "exterior", "length_ft": 15}
    out = _dedupe_wall_segments([a, b])
    assert len(out) == 2


def test_dedupe_wall_segments_wall_type_match_is_case_insensitive():
    a = {"wall_type": "Exterior", "length_ft": 20}
    b = {"wall_type": "EXTERIOR", "length_ft": 20}
    assert len(_dedupe_wall_segments([a, b])) == 1


def test_sum_wall_segments_splits_exterior_and_interior():
    segments = [
        {"wall_type": "exterior", "length_ft": 20},
        {"wall_type": "exterior", "length_ft": 15},
        {"wall_type": "interior", "length_ft": 10},
    ]
    result = _sum_wall_segments(segments)
    assert result == {"exterior_lf": 35.0, "interior_lf": 10.0, "estimated": True}


def test_sum_wall_segments_ignores_unrecognised_wall_type():
    segments = [{"wall_type": "garage door header", "length_ft": 8}]
    assert _sum_wall_segments(segments) == {}


def test_sum_wall_segments_returns_empty_when_nothing_found():
    assert _sum_wall_segments([]) == {}


def test_tiled_wall_framing_sums_segments_across_tiles():
    # Mirrors the real roof/floor finding (§42/#44): a complex building's
    # exterior/interior perimeter has no single overall LF to read in one
    # shot, but is made of several separately-dimensioned wall segments a
    # per-tile prompt can find.
    responses = [
        _mock_response({"segments": [{"wall_type": "exterior", "length_ft": 20}]}),
        _mock_response({"segments": [{"wall_type": "exterior", "length_ft": 15}]}),
        _mock_response({"segments": [{"wall_type": "interior", "length_ft": 10}]}),
        _mock_response({"segments": []}),
    ]
    mock_model = MagicMock()
    mock_model.generate_content.side_effect = responses
    with patch("app.pipeline.extract.genai") as mock_genai:
        mock_genai.GenerativeModel.return_value = mock_model
        result = extract_dimensions_gemini_tiled("fake-key", _blank_image(), "wall_framing")
    assert result == {"exterior_lf": 35.0, "interior_lf": 10.0, "estimated": True}


def test_tiled_wall_framing_dedupes_segment_seen_in_two_overlapping_tiles():
    segment = {"wall_type": "exterior", "length_ft": 20}
    responses = [
        _mock_response({"segments": [segment]}),
        _mock_response({"segments": [dict(segment)]}),  # same real wall, adjacent tile
        _mock_response({"segments": []}),
        _mock_response({"segments": []}),
    ]
    mock_model = MagicMock()
    mock_model.generate_content.side_effect = responses
    with patch("app.pipeline.extract.genai") as mock_genai:
        mock_genai.GenerativeModel.return_value = mock_model
        result = extract_dimensions_gemini_tiled("fake-key", _blank_image(), "wall_framing")
    # Must NOT double-count -- one wall's worth of LF, not two.
    assert result["exterior_lf"] == 20.0
