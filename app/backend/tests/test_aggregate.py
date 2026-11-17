from app.pipeline.aggregate import aggregate_results, derive_anchor_bolt_qty


def test_aggregate_results_includes_posts_from_floor_framing():
    # Found via real-data testing (scripts/test_pipeline/check_beams_posts_headers_rafters.py,
    # 2026-11-11): aggregate_results()'s floor_framing merge block extends
    # joists/beams/hardware from every page's extraction but never posts --
    # posts is initialized to [] and nothing ever appends to it, so whatever
    # a real PDF's post schedule contains is silently dropped regardless of
    # content.
    extractions = [{
        "category": "floor_framing",
        "data": {
            "joists": [], "beams": [],
            "posts": [{"size": "4x4", "height_ft": 9, "qty": 6}],
            "hardware": [],
        },
    }]
    result = aggregate_results(extractions)
    assert result["floor_framing"]["posts"] == [{"size": "4x4", "height_ft": 9, "qty": 6}]


def test_aggregate_results_merges_posts_across_multiple_pages():
    extractions = [
        {"category": "floor_framing", "data": {"joists": [], "beams": [],
         "posts": [{"size": "4x4", "height_ft": 9, "qty": 6}], "hardware": []}},
        {"category": "floor_framing", "data": {"joists": [], "beams": [],
         "posts": [{"size": "6x6", "height_ft": 10, "qty": 2}], "hardware": []}},
    ]
    result = aggregate_results(extractions)
    assert result["floor_framing"]["posts"] == [
        {"size": "4x4", "height_ft": 9, "qty": 6},
        {"size": "6x6", "height_ft": 10, "qty": 2},
    ]


def test_aggregate_results_includes_total_joist_lf_from_dimension_pass():
    # Found via real-data audit (508 Via De La Paz, output/run/v1): runner.py's
    # extract_dimensions_gemini() second pass DOES extract a real total_joist_lf
    # from the drawing (e.g. 750 ft, confirmed in via_de_la_paz_raw.json's
    # _pages[3].data), but aggregate_results()'s floor_framing template never
    # had a slot for it, so the number was computed then silently discarded --
    # every joist/beam line item showed span_ft/linear_feet/qty_pieces = 0 in
    # the final report even though the plan's real LF was known.
    extractions = [{
        "category": "floor_framing",
        "data": {"joists": [], "beams": [], "posts": [], "hardware": [],
                  "total_joist_lf": 750, "estimated": True},
    }]
    result = aggregate_results(extractions)
    assert result["floor_framing"]["total_joist_lf"] == 750


def test_aggregate_results_sums_total_joist_lf_across_pages():
    extractions = [
        {"category": "floor_framing", "data": {"joists": [], "beams": [], "posts": [],
         "hardware": [], "total_joist_lf": 300}},
        {"category": "floor_framing", "data": {"joists": [], "beams": [], "posts": [],
         "hardware": [], "total_joist_lf": 450}},
    ]
    result = aggregate_results(extractions)
    assert result["floor_framing"]["total_joist_lf"] == 750


def test_aggregate_results_includes_total_rafter_lf_from_dimension_pass():
    extractions = [{
        "category": "roof_framing",
        "data": {"rafters": [], "hip_valley": [], "hardware": [], "total_rafter_lf": 320},
    }]
    result = aggregate_results(extractions)
    assert result["roof_framing"]["total_rafter_lf"] == 320


def test_aggregate_results_fills_ridge_beam_linear_feet_from_ridge_lf():
    # ridge_lf (dimension pass, real drawing measurement) fills the existing
    # ridge_beam.linear_feet only when the schedule-table pass left it at 0 --
    # same "don't fabricate, just stop discarding a real number" fix as total_lf.
    extractions = [{
        "category": "roof_framing",
        "data": {"rafters": [], "hip_valley": [], "hardware": [],
                  "ridge_beam": {"size": "4x12 RDG BM", "linear_feet": 0},
                  "ridge_lf": 40.5},
    }]
    result = aggregate_results(extractions)
    assert result["roof_framing"]["ridge_beam"]["linear_feet"] == 40.5


def test_aggregate_results_uses_dimension_pass_total_linear_feet_for_foundation():
    # Mirrors inject_lf_data()'s OCR-sourced foundation["total_lf"], but for
    # plans where the PaddleOCR footing-LF pass finds nothing (or never runs) --
    # the Gemini dimension pass's own total_linear_feet is real geometry data
    # and must not be silently dropped just because OCR is the usual source.
    extractions = [{
        "category": "foundation",
        "data": {"footing_types": [], "hold_downs": [], "total_linear_feet": 62.25},
    }]
    result = aggregate_results(extractions)
    assert result["foundation"]["total_lf"] == 62.25


def test_aggregate_results_sums_foundation_total_linear_feet_across_pages():
    extractions = [
        {"category": "foundation", "data": {"footing_types": [], "hold_downs": [], "total_linear_feet": 40}},
        {"category": "foundation", "data": {"footing_types": [], "hold_downs": [], "total_linear_feet": 22.25}},
    ]
    result = aggregate_results(extractions)
    assert result["foundation"]["total_lf"] == 62.25


def test_aggregate_results_includes_floor_sheathing_note():
    # Regression: real case (508 Via De La Paz p.4) -- the real drawing
    # states 'FLOOR SHEATHING 3/4" STRUCT. I PLYWOOD/OSB, SPAN RATING
    # 16/32', but floor_framing's aggregate template had no "sheathing"
    # slot at all, so this was silently discarded every time.
    extractions = [{
        "category": "floor_framing",
        "data": {"joists": [], "beams": [], "posts": [], "hardware": [],
                  "sheathing": {"type": "STRUCT. I PLYWOOD/OSB, SPAN RATING 16/32", "thickness": '3/4"', "sheets_4x8": 0}},
    }]
    result = aggregate_results(extractions)
    assert result["floor_framing"]["sheathing"]["thickness"] == '3/4"'


def test_aggregate_results_includes_wall_sheathing_note():
    # The template already reserved this slot; nothing ever filled it.
    extractions = [{
        "category": "wall_framing",
        "data": {"headers": [], "hardware": [],
                  "sheathing": {"type": "CD STR 1", "thickness": "15/32", "sheets_4x8": 0}},
    }]
    result = aggregate_results(extractions)
    assert result["wall_framing"]["sheathing"]["type"] == "CD STR 1"


def test_aggregate_results_includes_roof_sheathing_note():
    extractions = [{
        "category": "roof_framing",
        "data": {"rafters": [], "hip_valley": [], "hardware": [],
                  "sheathing": {"type": "PLY 40/20", "thickness": "19/32", "sheets_4x8": 0}},
    }]
    result = aggregate_results(extractions)
    assert result["roof_framing"]["sheathing"]["type"] == "PLY 40/20"


def test_aggregate_results_first_real_sheathing_note_wins():
    extractions = [
        {"category": "floor_framing", "data": {"joists": [], "beams": [], "posts": [], "hardware": [],
         "sheathing": {"type": "FIRST", "thickness": "3/4\"", "sheets_4x8": 0}}},
        {"category": "floor_framing", "data": {"joists": [], "beams": [], "posts": [], "hardware": [],
         "sheathing": {"type": "SECOND", "thickness": "1/2\"", "sheets_4x8": 0}}},
    ]
    result = aggregate_results(extractions)
    assert result["floor_framing"]["sheathing"]["type"] == "FIRST"


def test_derive_anchor_bolt_qty_computes_from_total_lf_and_spacing():
    result = {"foundation": {"total_lf": 100.0, "anchor_bolts": {"size": "5/8\"", "spacing_in": 48, "qty": 0}}}
    derive_anchor_bolt_qty(result)
    # ceil(100 * 12 / 48) = 25
    assert result["foundation"]["anchor_bolts"]["qty"] == 25
    assert result["foundation"]["anchor_bolts"]["estimated"] is True


def test_derive_anchor_bolt_qty_skips_when_no_spacing():
    result = {"foundation": {"total_lf": 100.0, "anchor_bolts": {"size": "5/8\"", "spacing_in": 0, "qty": 0}}}
    derive_anchor_bolt_qty(result)
    assert result["foundation"]["anchor_bolts"]["qty"] == 0


def test_derive_anchor_bolt_qty_skips_when_no_total_lf():
    result = {"foundation": {"total_lf": 0, "anchor_bolts": {"size": "5/8\"", "spacing_in": 48, "qty": 0}}}
    derive_anchor_bolt_qty(result)
    assert result["foundation"]["anchor_bolts"]["qty"] == 0


def test_derive_anchor_bolt_qty_does_not_overwrite_real_qty():
    result = {"foundation": {"total_lf": 100.0, "anchor_bolts": {"size": "5/8\"", "spacing_in": 48, "qty": 9}}}
    derive_anchor_bolt_qty(result)
    assert result["foundation"]["anchor_bolts"]["qty"] == 9
    assert "estimated" not in result["foundation"]["anchor_bolts"]
