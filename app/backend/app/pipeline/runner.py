import uuid
from collections.abc import Callable
from pathlib import Path

from openai import OpenAI
from pdf2image import convert_from_path
from sqlalchemy import create_engine

from app.pipeline import job_db
from app.pipeline.aggregate import aggregate_results, derive_anchor_bolt_qty, inject_hardware_counts, inject_lf_data
from app.pipeline.hardware import clean_result_hardware
from app.pipeline.classify import classify_pages
from app.pipeline.extract import (
    extract_dimensions_gemini,
    extract_dimensions_gemini_tiled,
    extract_text,
    extract_vision,
    extract_vision_gemini,
)

ProgressCallback = Callable[[str, str, int], None]

# Categories where a single overall span/width can genuinely not exist (a
# complex, multi-plane roof or floor) -- the only ones extract_dimensions_
# gemini_tiled() has a prompt for. See docs/pipeline-findings.md §42/#44.
_TILED_FALLBACK_LF_FIELD = {"floor_framing": "total_joist_lf", "roof_framing": "total_rafter_lf"}
_TILED_FALLBACK_CATEGORIES = {"floor_framing", "roof_framing", "wall_framing"}

# Categories with a DIMENSION_PROMPTS entry -- independent of GEMINI_CATEGORIES
# below, which only controls which provider handles the PRIMARY extraction.
# wall_framing's primary extraction deliberately stays on GPT-4o (unchanged,
# untested otherwise as part of this fix) but still gets this separate Gemini
# dimension-pass call layered on top, same as foundation/floor/roof already
# get -- the dimension pass was simply never called for this category at all
# before. See docs/pipeline-findings.md §47.
_DIMENSION_PASS_CATEGORIES = {"foundation", "floor_framing", "roof_framing", "wall_framing"}


def _lf_still_missing(category: str, data: dict) -> bool:
    """True when the dimension pass (or its tiled fallback) hasn't yet
    produced this category's LF total -- wall_framing has two fields
    (exterior/interior) to check instead of one."""
    if category == "wall_framing":
        return not data.get("exterior_lf") and not data.get("interior_lf")
    field = _TILED_FALLBACK_LF_FIELD.get(category)
    return bool(field) and not data.get(field)


def _render_page_image(pdf_path: str, page_num: int, dpi: int = 250) -> object:
    """Render a single page to a PIL image. Called lazily, one page at a time, by
    extract_all_pages -- never pre-renders a whole job's pages into memory at once
    (see 2026-11-05 OOM: a 74-page large-format plan set held every page's full
    image simultaneously and crashed the worker)."""
    rendered = convert_from_path(pdf_path, dpi=dpi, first_page=page_num, last_page=page_num)
    return rendered[0]


GEMINI_CATEGORIES = {"floor_framing", "roof_framing", "foundation"}


def extract_all_pages(
    client: OpenAI,
    pages: list[dict],
    google_api_key: str = "",
    pdf_path: str = "",
) -> list[dict]:
    """Run extraction on all relevant pages. Vision-only plan pages use Gemini; others use GPT-4o.
    Scanned schedule pages (no PDF text layer) use OCR→text instead of Vision."""
    relevant = [p for p in pages if p["category"] not in ("skip", "unknown")]
    extractions = []
    for p in relevant:
        page_num = p["page"]
        # Usually just the primary category. A page can carry a second
        # category's schedule table too (combined sheet, e.g. a foundation
        # plan that also lists its floor-framing schedule) -- see
        # classify._secondary_category / docs/pipeline-findings.md §24.
        categories = [p["category"]]
        if p.get("secondary_category") and p["secondary_category"] not in categories:
            categories.append(p["secondary_category"])

        image = None
        for category in categories:
            try:
                if p["use_text"] and category == p["category"]:
                    data = extract_text(client, p["text"], category)
                    method = "text"
                elif category == "schedules" and not p.get("text") and pdf_path:
                    # Scanned schedule page: no PDF text layer, Vision misses dense tabular data.
                    # Run OCR to get raw text, then use text extraction path (same as CAD PDFs).
                    from app.pipeline.ocr import extract_text_from_scanned_page
                    ocr_text = extract_text_from_scanned_page(pdf_path, page_num - 1)
                    if ocr_text:
                        data = extract_text(client, ocr_text, category)
                        method = "ocr_text"
                    else:
                        image = image or _render_page_image(pdf_path, page_num)
                        data = extract_vision(client, image, category)
                        method = "vision"
                else:
                    image = image or _render_page_image(pdf_path, page_num)
                    if google_api_key and category in GEMINI_CATEGORIES:
                        data = extract_vision_gemini(google_api_key, image, category)
                        method = "vision_gemini"
                    else:
                        data = extract_vision(client, image, category)
                        method = "vision"

                    # Dimension pass -- reads real LF/scale off the drawing,
                    # independent of which provider handled the primary
                    # extraction above (unlike GEMINI_CATEGORIES, which only
                    # controls that). wall_framing has a DIMENSION_PROMPTS
                    # entry but was never included here at all until this
                    # fix -- docs/pipeline-findings.md §47.
                    if google_api_key and category in _DIMENSION_PASS_CATEGORIES:
                        dim = extract_dimensions_gemini(google_api_key, image, category)
                        if dim:
                            data = {**data, **{k: v for k, v in dim.items() if v}}

                        # A genuinely complex, multi-plane building has no
                        # single overall dimension for the call above to
                        # find -- confirmed real case (Woodlane Court's roof,
                        # docs/pipeline-findings.md §42/#44; the same
                        # multi-plane mismatch applies to wall perimeter LF,
                        # §47). Only tried when the single-shot reading came
                        # back empty, so a simple rectangular building (the
                        # common case, already handled above) never pays
                        # this extra cost.
                        if category in _TILED_FALLBACK_CATEGORIES and _lf_still_missing(category, data):
                            tiled = extract_dimensions_gemini_tiled(google_api_key, image, category)
                            if tiled:
                                data = {**data, **{k: v for k, v in tiled.items() if v}}
                extractions.append({"page": page_num, "category": category, "data": data, "method": method})
            except Exception as e:
                extractions.append({
                    "page": page_num,
                    "category": category,
                    "data": {"error": str(e)},
                    "method": "error",
                })
    return extractions


def run_pipeline_sync(
    pdf_path: str,
    openai_api_key: str,
    on_progress: ProgressCallback,
    google_api_key: str = "",
    lf_data: dict | None = None,
) -> dict:
    """
    Run the full extraction pipeline synchronously.
    Calls on_progress(step, message, pct) after each phase.
    Returns the aggregated result dict.
    """
    client = OpenAI(api_key=openai_api_key)

    on_progress("classifying", "Analysing PDF...", 5)
    pages = classify_pages(client, pdf_path, on_progress)

    relevant_count = sum(1 for p in pages if p["category"] not in ("skip", "unknown"))
    on_progress("classifying", f"Found {relevant_count} relevant pages out of {len(pages)} total", 38)

    on_progress("extracting", f"Extracting data from {relevant_count} pages...", 53)
    extractions = extract_all_pages(client, pages, google_api_key=google_api_key, pdf_path=pdf_path)
    errors = sum(1 for e in extractions if e["data"].get("parse_error") or e["data"].get("error"))
    on_progress("extracting", f"Extracted {len(extractions)} pages ({errors} errors)", 80)

    on_progress("aggregating", "Aggregating results...", 85)
    result = aggregate_results(extractions)
    if lf_data:
        inject_lf_data(result, lf_data)
        on_progress("aggregating", f"LF injected: {lf_data.get('grand_total_lf', 0)} ft", 88)

    # Quantity estimation — preliminary lumber/plywood counts
    try:
        from app.pipeline.quantities import estimate_quantities
        result["quantities"] = estimate_quantities(result)
    except Exception:
        result["quantities"] = {}

    on_progress("aggregating", "Aggregation complete", 90)

    return result


_OCR_LF_CATEGORIES = ("foundation",)
_OCR_HW_CATEGORIES = ("foundation", "floor_framing", "roof_framing", "wall_framing", "framing_details")
_CALLOUT_PLAN_CATEGORIES = ("foundation", "floor_framing", "roof_framing", "wall_framing")
_CALLOUT_DETAIL_CATEGORIES = ("framing_details",)


def _ocr_page_indices(pages: list[dict]) -> tuple[list[int], list[int]]:
    """Return (foundation_lf_indices, structural_hw_indices) as 0-based page indices.
    LF extraction uses FOUNDATION pages only — floor/roof framing plans carry span
    and room dimensions that match the footing-dimension pattern and inflate the
    total (LHERT: 903.8 ft broad scope vs 76.8 ft foundation-only). Hardware callout
    counting uses all structural pages."""
    lf_idx = sorted({p["page"] - 1 for p in pages if p.get("category") in _OCR_LF_CATEGORIES})
    hw_idx = sorted({p["page"] - 1 for p in pages if p.get("category") in _OCR_HW_CATEGORIES})
    return lf_idx, hw_idx


def run_ocr_passes(pdf_path: str, result: dict, on_progress: ProgressCallback | None = None) -> dict:
    """PaddleOCR passes shared by the CLI and the web app — single source of truth,
    so footing-LF scope cannot drift between the two run paths. Pass 1: footing LF
    on foundation pages only. Pass 2: hardware callout counting on all structural
    pages. Gracefully no-ops if PaddleOCR is unavailable. Mutates result in place."""
    def emit(step: str, msg: str, pct: int) -> None:
        if on_progress:
            on_progress(step, msg, pct)

    try:
        from app.pipeline.ocr import count_hardware_from_pages, extract_lf_from_pages
    except Exception as e:  # PaddleOCR/fitz not importable in this environment
        emit("ocr", f"OCR unavailable, skipped: {e}", 95)
        return result

    lf_idx, hw_idx = _ocr_page_indices(result.get("_pages", []))

    if lf_idx:
        emit("ocr", f"Extracting footing dimensions from {len(lf_idx)} foundation page(s)...", 91)
        try:
            lf_data = extract_lf_from_pages(pdf_path, lf_idx)
            if lf_data.get("grand_total_lf"):
                inject_lf_data(result, lf_data)
                emit("ocr", f"Footing LF: {lf_data['grand_total_lf']} ft", 93)
            inject_hardware_counts(result, lf_data.get("hardware_counts", {}))
        except Exception as e:
            emit("ocr", f"LF pass skipped: {e}", 93)

    if hw_idx:
        emit("ocr", f"Counting hardware callouts on {len(hw_idx)} pages...", 94)
        try:
            hw_counts = count_hardware_from_pages(pdf_path, hw_idx)
            inject_hardware_counts(result, hw_counts)
            if hw_counts:
                emit("ocr", f"Hardware: {len(hw_counts)} types from callouts", 95)
        except Exception as e:
            emit("ocr", f"Hardware pass skipped: {e}", 95)

        # Some firms mark hardware with a pure vector-icon symbol and never
        # write the model name as text at each location -- only once, in an
        # on-sheet legend ("DENOTES SIMP. HDU2 HOLDOWN"). Neither OCR nor
        # Gemini vision can read a quantity that was never written as text
        # (confirmed real case: 508 Via De La Paz undercounted its most
        # common hold-down by 90%+ until this). Pure PDF-vector analysis,
        # not OCR -- cheap and safe to always attempt; a scanned page or a
        # page with no such legend returns {} and changes nothing. See
        # docs/pipeline-findings.md §41.
        try:
            from app.pipeline.symbol_legend import extract_symbol_legend_counts
            symbol_counts = extract_symbol_legend_counts(pdf_path, hw_idx)
            if symbol_counts:
                inject_hardware_counts(
                    result,
                    {m: v["qty"] for m, v in symbol_counts.items()},
                    source="pdf_symbol_vector",
                )
                emit("ocr", f"Hardware: {len(symbol_counts)} type(s) from plan symbol legend", 95)
        except Exception as e:
            emit("ocr", f"Symbol-legend pass skipped: {e}", 95)

    # Re-clean after OCR injection so the final stored hardware is deduped,
    # noise-free, and counted (single source of truth shared with aggregate).
    clean_result_hardware(result)
    # foundation.total_lf is only final once OCR has had its chance to
    # override it above, so anchor-bolt qty derivation runs last.
    derive_anchor_bolt_qty(result)
    return result


def run_callout_engine(
    pdf_path: str,
    result: dict,
    google_api_key: str = "",
    on_progress: ProgressCallback | None = None,
) -> dict:
    """Callout engine pass (stages 2-4): detect detail callouts on plan pages,
    resolve them to detail-sheet bboxes, extract hardware from crops via Gemini.

    No-ops gracefully when:
      - google_api_key is empty (stages 3-4 need it for their vision fallback / extraction)
      - no framing_details pages exist (nothing to resolve against)
      - callout detection finds no callouts (falls back plan-page text -> vision;
        detail-sheet resolve falls back text -> vision too, per page)

    Mutates result in place. Stores raw callout records in result["_callout_engine"]
    for provenance. Merges hardware into simpson_hardware/hardware_by_phase."""
    def emit(msg: str, pct: int) -> None:
        if on_progress:
            on_progress("callout_engine", msg, pct)

    if not google_api_key:
        emit("Callout engine skipped: no Gemini key", 96)
        return result

    pages = result.get("_pages", [])
    plan_indices  = sorted({p["page"] - 1 for p in pages if p.get("category") in _CALLOUT_PLAN_CATEGORIES})
    detail_indices = sorted({p["page"] - 1 for p in pages if p.get("category") in _CALLOUT_DETAIL_CATEGORIES})

    if not detail_indices:
        emit("Callout engine skipped: no detail-sheet pages", 96)
        return result

    if not plan_indices:
        emit("Callout engine skipped: no plan pages", 96)
        return result

    try:
        from app.pipeline.callout import detect_callouts_text_layer, detect_callouts_vision
        from app.pipeline.callout_resolve import resolve_callouts
        from app.pipeline.callout_extract import extract_detail_hardware, rollup_hardware
    except ImportError as e:
        emit(f"Callout engine unavailable: {e}", 96)
        return result

    emit(f"Detecting callouts on {len(plan_indices)} plan page(s)...", 96)
    try:
        callout_counts = detect_callouts_text_layer(pdf_path, plan_indices)
    except Exception as e:
        emit(f"Callout detection failed: {e}", 96)
        return result

    if not callout_counts:
        # Text layer empty — raster/handwritten plan, try vision path
        emit("No text-layer callouts — trying vision detection...", 96)
        try:
            callout_counts = detect_callouts_vision(google_api_key, pdf_path, plan_indices)
        except Exception as e:
            emit(f"Vision callout detection failed: {e}", 97)
            return result

    if not callout_counts:
        emit("No callouts found on plan pages", 97)
        return result

    emit(f"Found {len(callout_counts)} callout types — resolving to {len(detail_indices)} detail page(s)...", 97)
    try:
        resolved = resolve_callouts(pdf_path, callout_counts, detail_indices, google_api_key=google_api_key)
    except Exception as e:
        emit(f"Callout resolve failed: {e}", 97)
        return result

    resolved_count = sum(1 for r in resolved if r["resolved"])
    if not resolved_count:
        emit("No callouts resolved to detail pages", 98)
        result["_callout_engine"] = resolved
        return result

    emit(f"Extracting hardware from {resolved_count} resolved detail(s)...", 98)
    try:
        detail_results = extract_detail_hardware(google_api_key, pdf_path, resolved)
    except Exception as e:
        emit(f"Callout hardware extraction failed: {e}", 98)
        return result

    rolled = rollup_hardware(detail_results)
    result["_callout_engine"] = detail_results

    if not rolled:
        emit("Callout engine: no hardware found in detail crops", 99)
        return result

    # Merge into existing hardware — inject_hardware_counts takes {model: qty}
    callout_hw = {item["model"]: item["total_qty"] for item in rolled}
    inject_hardware_counts(result, callout_hw)
    clean_result_hardware(result)

    emit(f"Callout engine: {len(rolled)} hardware type(s) from {resolved_count} detail(s)", 99)
    return result


def pipeline_worker(
    project_id: str,
    pdf_path: str,
    output_dir: str,
    db_sync_url: str,
    openai_api_key: str,
    google_api_key: str = "",
) -> None:
    """
    Entry point for ProcessPoolExecutor. Runs in a separate OS process.
    Creates its own synchronous DB connection — cannot share the async engine.
    """
    engine = create_engine(db_sync_url)

    def write_event(step: str, message: str, pct: int) -> None:
        job_db.write_event(engine, project_id, step, message, pct)

    def update_status(status: str, set_completed: bool = False) -> None:
        job_db.update_status(engine, project_id, status, set_completed=set_completed)

    try:
        update_status("processing")
        write_event("started", "Pipeline started", 0)

        result = run_pipeline_sync(
            pdf_path=pdf_path,
            openai_api_key=openai_api_key,
            on_progress=write_event,
            google_api_key=google_api_key,
        )

        # PaddleOCR passes (shared with the CLI — single source of truth, no scope drift)
        run_ocr_passes(pdf_path, result, write_event)

        # Callout engine: detail callout → hardware extraction via Gemini
        run_callout_engine(pdf_path, result, google_api_key=google_api_key, on_progress=write_event)

        result_id = str(uuid.uuid4())
        job_db.save_result(engine, project_id, result_id, result)

        write_event("done", "Analysis complete", 100)
        update_status("done", set_completed=True)

    except Exception as e:
        try:
            write_event("error", f"Pipeline failed: {e}", 0)
        except Exception:
            pass
        try:
            update_status("failed")
        except Exception:
            pass
    finally:
        engine.dispose()
