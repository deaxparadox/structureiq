from app.pipeline.hardware import (
    clean_result_hardware,
    extraction_confirmed_models,
    hw_phase,
    normalise_model,
)


def test_normalise_model_strips_simp_abbreviation_prefix():
    """Real bug, 2624 St George St: Vision extracted 'SIMP. HDU2' while OCR
    callout-counting the same part produced bare 'HDU2' -- the shared
    normaliser only stripped 'Simpson'/'SIMPSON ', not 'SIMP.', so the two
    never merged (docs/pipeline-findings.md §37)."""
    assert normalise_model("SIMP. HDU2") == "HDU2"
    assert normalise_model("SIMP.HDU2") == "HDU2"


def test_normalise_model_collapses_stylistic_hyphen_in_short_prefix():
    """Real bug, same project: 'SIMP. A-35' (Vision) vs 'A35' (OCR callout) --
    a stylistic hyphen in a short alpha prefix, not a real part-number
    separator."""
    assert normalise_model("SIMP. A-35") == "A35"
    assert normalise_model("A-35") == "A35"


def test_normalise_model_leaves_real_part_number_hyphens_alone():
    """A hyphen elsewhere in the string (a real suffix code) must not be
    collapsed -- only the narrow 'short-prefix-digit' stylistic case is."""
    assert normalise_model("HUG410-SDS") == "HUG410-SDS"
    assert normalise_model("SET-XP") == "SET-XP"


def test_extraction_confirmed_models_from_hardware_by_phase():
    confirmed = extraction_confirmed_models({
        "wall_framing": [{"model": "A35", "qty": 9}],
        "foundation": [{"model": "HDU2", "qty": 0}],  # zero qty -- not confirmed
    })
    assert confirmed == {"A35"}


def test_shear_transfer_clips_phase_as_wall_framing():
    """A35/LTP4 are real shear-transfer clips (procurement_format.md: A35 x500,
    LTP4 x800 on the real LHERT-SONG order) -- previously fell through to
    "general" since neither prefix was in the phase map."""
    assert hw_phase("A35") == "wall_framing"
    assert hw_phase("LTP4") == "wall_framing"


def test_clean_result_hardware_drops_zero_qty_from_per_phase_lists():
    """foundation.hold_downs and {floor,wall,roof}_framing.hardware must get
    the same noise/zero-qty cleanup as simpson_hardware/hardware_by_phase —
    these feed the per-phase report/results checklists (previously left
    uncleaned, showing every raw schedule-variant entry at qty=0)."""
    result = {
        "foundation": {"hold_downs": [
            {"model": "HDU4", "qty": 5},
            {"model": "HDU5", "qty": 0},   # schedule variant not used -- should drop
        ]},
        "floor_framing": {"hardware": [
            {"model": "LUS26", "qty": 0},
            {"model": "Simpson LUS26", "qty": 3},  # same model, higher qty -- dedup, keep this one
        ]},
        "wall_framing": {"hardware": [{"model": "A35", "qty": 0}]},
        "roof_framing": {"hardware": [{"model": "H2.5A", "qty": 4}]},
    }

    clean_result_hardware(result)

    assert result["foundation"]["hold_downs"] == [{"model": "HDU4", "qty": 5}]
    assert result["floor_framing"]["hardware"] == [{"model": "LUS26", "qty": 3}]
    assert result["wall_framing"]["hardware"] == []
    assert result["roof_framing"]["hardware"] == [{"model": "H2.5A", "qty": 4}]


def test_clean_result_hardware_tolerates_missing_or_malformed_fields():
    """No foundation/framing keys, or non-list hardware fields -- must not crash."""
    assert clean_result_hardware({}) == {}
    result = {"foundation": {}, "floor_framing": {"hardware": None}}
    clean_result_hardware(result)  # should not raise
    assert result["floor_framing"]["hardware"] is None
