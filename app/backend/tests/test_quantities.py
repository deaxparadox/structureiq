from app.pipeline.quantities import estimate_hanger_hardware


def test_extracted_qty_pieces_used_directly():
    """When qty_pieces is present, use it directly (2 ends/joist) — not estimated."""
    floor_framing = {"joists": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 40, "hanger": "LUS"}
    ]}
    result = estimate_hanger_hardware(floor_framing, {}, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    assert item["hanger"] == "LUS"
    assert item["base_qty"] == 80        # 40 joists x 2 ends
    assert item["waste_pct"] == 15
    assert item["estimated_qty"] == 92    # ceil(80 * 1.15)
    assert item["estimated"] is False
    assert item["note"] == "from plan extraction"


def test_spacing_estimated_when_no_qty_pieces():
    """No qty_pieces — derive base count from spacing + floor area, flag estimated."""
    floor_framing = {"joists": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 0, "hanger": "LUS"}
    ]}
    result = estimate_hanger_hardware(floor_framing, {}, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    assert item["base_qty"] == 85         # ceil(84.4985...)
    assert item["estimated_qty"] == 98    # ceil(84.4985 * 1.15)
    assert item["estimated"] is True
    assert "estimated from 2000 sqft" in item["note"]


def test_missing_hanger_field_is_skipped():
    """Never invent a hanger model — entries without one produce no row."""
    floor_framing = {"joists": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 40, "hanger": ""}
    ]}
    result = estimate_hanger_hardware(floor_framing, {}, total_sqft=2000)
    assert result == []


def test_roof_rafters_included():
    roof_framing = {"rafters": [
        {"size": "2x8", "spacing_in": 24, "qty_pieces": 30, "hanger": "LUS28"}
    ]}
    result = estimate_hanger_hardware({}, roof_framing, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    assert item["hanger"] == "LUS28"
    assert item["base_qty"] == 60         # 30 rafters x 2 ends
    assert item["estimated_qty"] == 69    # ceil(60 * 1.15)


def test_floor_and_roof_same_hanger_model_are_summed():
    """Matches Melvin's real Ganahl order pattern: LUS210 380 (floor) + 30 (roof) = 410."""
    floor_framing = {"joists": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 40, "hanger": "LUS"}
    ]}
    roof_framing = {"rafters": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 10, "hanger": "LUS"}
    ]}
    result = estimate_hanger_hardware(floor_framing, roof_framing, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    assert item["hanger"] == "LUS"
    assert item["base_qty"] == 100        # (40*2) + (10*2)
    assert item["estimated_qty"] == 115   # ceil(100 * 1.15)
    assert item["estimated"] is False


def test_extracted_count_beats_spacing_derived_guess():
    """Finding 1 fix: extracted real data must never be silently replaced by a spacing-derived guess.
    Same (hanger, size, spacing_in) appears twice: once with small extracted count (qty_pieces=5),
    once with qty_pieces=0 where spacing-derived estimate would exceed the extracted total if it won."""
    floor_framing = {"joists": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 5, "hanger": "LUS"},  # Real: 5*2=10
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 0, "hanger": "LUS"},  # Guess: sqrt(2000)*1.2/1.333+2≈47
    ]}
    result = estimate_hanger_hardware(floor_framing, {}, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    # Must keep the extracted count (5*2=10), NOT the spacing guess (~94)
    assert item["base_qty"] == 10         # 5 joists x 2 ends (extracted, NOT spacing-derived)
    assert item["estimated_qty"] == 12    # ceil(10 * 1.15)
    assert item["estimated"] is False     # Extracted, not estimated
    assert item["note"] == "from plan extraction"


def test_same_hanger_different_size_spacing_marked_multiple():
    """Finding 2 fix: when same hanger spans different sizes/spacings, size='multiple' and spacing_in=0.
    This handles the real case where, e.g., floor uses LUS on 2x6@16"OC, roof uses same LUS on 2x8@24"OC."""
    floor_framing = {"joists": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 40, "hanger": "LUS"}
    ]}
    roof_framing = {"rafters": [
        {"size": "2x8", "spacing_in": 24, "qty_pieces": 10, "hanger": "LUS"}
    ]}
    result = estimate_hanger_hardware(floor_framing, roof_framing, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    assert item["hanger"] == "LUS"
    assert item["size"] == "multiple"          # Different sizes/spacings
    assert item["spacing_in"] == 0             # Placeholder when multiple
    assert item["base_qty"] == 100             # (40*2) + (10*2) summed correctly
    assert item["estimated_qty"] == 115        # ceil(100 * 1.15)
    assert item["estimated"] is False
    # Note should reflect the combination
    assert "combines" in item["note"]


def test_estimate_quantities_includes_hardware_key():
    from app.pipeline.quantities import estimate_quantities

    result = {
        "project": {"total_sqft": 2000},
        "floor_framing": {"joists": [
            {"size": "2x6", "spacing_in": 16, "qty_pieces": 40, "hanger": "LUS"}
        ]},
        "wall_framing": {},
        "roof_framing": {},
        "foundation": {},
    }
    quantities = estimate_quantities(result)

    assert "hardware" in quantities
    assert quantities["hardware"][0]["hanger"] == "LUS"
    assert quantities["hardware"][0]["estimated_qty"] == 92
