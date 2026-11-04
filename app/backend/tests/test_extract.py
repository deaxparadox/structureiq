from unittest.mock import patch

from app.pipeline.extract import extract_text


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
