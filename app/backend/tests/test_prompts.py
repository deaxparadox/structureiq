from app.pipeline.prompts import EXTRACTION_PROMPTS, RETRY_PROMPTS


def test_floor_framing_prompts_request_hanger_field():
    assert '"hanger"' in EXTRACTION_PROMPTS["floor_framing"]
    assert '"hanger"' in RETRY_PROMPTS["floor_framing"]


def test_roof_framing_prompts_request_hanger_field():
    assert '"hanger"' in EXTRACTION_PROMPTS["roof_framing"]
    assert '"hanger"' in RETRY_PROMPTS["roof_framing"]
