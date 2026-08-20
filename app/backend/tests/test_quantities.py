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
