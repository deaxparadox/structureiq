from app.pipeline.aggregate import aggregate_results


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
