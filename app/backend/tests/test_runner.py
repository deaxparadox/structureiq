from unittest.mock import MagicMock, patch

from app.pipeline.runner import extract_all_pages, run_pipeline_sync


def test_run_pipeline_sync_calls_progress(tmp_path):
    """Verify that run_pipeline_sync writes progress events and returns a result dict."""
    pdf_path = tmp_path / "test.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 fake")

    progress_events = []

    def fake_progress(step, message, pct):
        progress_events.append({"step": step, "message": message, "pct": pct})

    with patch("app.pipeline.runner.OpenAI") as mock_openai, \
         patch("app.pipeline.runner.classify_pages") as mock_classify, \
         patch("app.pipeline.runner.extract_all_pages") as mock_extract, \
         patch("app.pipeline.runner.aggregate_results") as mock_aggregate:

        mock_openai.return_value = MagicMock()
        mock_classify.return_value = []
        mock_extract.return_value = []
        mock_aggregate.return_value = {"project": {"name": "Test"}}

        result = run_pipeline_sync(
            pdf_path=str(pdf_path),
            openai_api_key="fake-key",
            on_progress=fake_progress,
        )

    assert result["project"] == {"name": "Test"}
    assert "quantities" in result  # run_pipeline_sync adds a preliminary quantities estimate
    steps = [e["step"] for e in progress_events]
    assert "classifying" in steps
    assert "extracting" in steps
    assert "aggregating" in steps


def test_extract_all_pages_renders_images_one_at_a_time(tmp_path):
    """Regression test for the 2026-11-05 OOM: a 74-page large-format plan set crashed
    the worker because every vision page's full-resolution image was rendered up front
    and held in memory simultaneously for the whole job. extract_all_pages must render
    each page's image lazily, right when it's needed, and never hold more than one at a
    time -- so peak memory is bounded by a single page, not by total page count."""
    pdf_path = tmp_path / "test.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 fake")

    pages = [
        {"page": 1, "category": "foundation", "use_text": False, "text": ""},
        {"page": 2, "category": "foundation", "use_text": False, "text": ""},
    ]

    rendered_and_live = []  # page_nums currently "in memory" at render time
    max_concurrent = 0

    def fake_render(path, page_num, dpi=250):
        rendered_and_live.append(page_num)
        nonlocal max_concurrent
        max_concurrent = max(max_concurrent, len(rendered_and_live))
        return f"image-for-page-{page_num}"

    def fake_extract_vision(client, image, category):
        rendered_and_live.remove(int(image.rsplit("-", 1)[1]))
        return {"image_seen": image}

    with patch("app.pipeline.runner._render_page_image", side_effect=fake_render), \
         patch("app.pipeline.runner.extract_vision", side_effect=fake_extract_vision):
        extractions = extract_all_pages(MagicMock(), pages, pdf_path=str(pdf_path))

    assert max_concurrent == 1
    assert [e["data"]["image_seen"] for e in extractions] == ["image-for-page-1", "image-for-page-2"]
