from app.pipeline.ocr import count_hardware_callouts


def test_count_hardware_callouts_recognizes_wswh_strong_wall_panels():
    """Simpson Strong-Wall shearwall panel tags (WSWH-1/2/3) are real,
    orderable hardware -- confirmed present as real plan callouts on a real
    project (Lawson Residence roof framing plan) where they were
    previously invisible to hardware counting entirely, since
    _STRAP_PATTERNS had no pattern for this model family at all."""
    items = [
        {"text": "WSWH-2", "cx": 100, "cy": 100},
        {"text": "WSWH-2", "cx": 400, "cy": 400},  # separate location
        {"text": "WSWH-1", "cx": 700, "cy": 700},
    ]
    counts = count_hardware_callouts(items)
    assert counts.get("WSWH2") == 2
    assert counts.get("WSWH1") == 1


def test_count_hardware_callouts_dedups_wswh_within_same_location():
    """A tag box and its nearby detail-reference bubble (e.g. "6/WSWH2")
    both contain the model string but mark the same physical location --
    must not double-count (see docs/pipeline-findings.md: a naive
    whole-page/whole-doc search over-counts for exactly this reason)."""
    items = [
        {"text": "WSWH-2", "cx": 100, "cy": 100},
        {"text": "6/WSWH2", "cx": 110, "cy": 105},  # same location, detail bubble
    ]
    counts = count_hardware_callouts(items)
    assert counts.get("WSWH2") == 1
