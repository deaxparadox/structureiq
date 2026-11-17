"""
Vision-first page classification using gpt-4o-mini.

Every page is classified by rendering a low-res thumbnail and asking the model
what type of sheet it is. No hardcoded patterns, no firm-specific logic, no
binary raster/digital detection. Works for any SE firm, any page ordering,
any PDF type (digital, scanned, or mixed).

Text extraction is still used for the EXTRACTION phase when a page has a
dense text layer — Vision only replaces CLASSIFICATION.
"""

import base64
import json
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from io import BytesIO

import pypdfium2 as pdfium
from openai import OpenAI

from app.pipeline.ocr import extract_text_from_scanned_page

# ── Config ────────────────────────────────────────────────────────────────────

THUMBNAIL_WIDTH_PX  = 700
THUMBNAIL_QUALITY   = 70
PAGES_PER_BATCH     = 4
CLASSIFY_MODEL      = "gpt-4o-mini"
MAX_TOKENS_CLASSIFY = 500

# Scanned-page OCR text-layer synthesis (see _resolve_texts) runs in its own
# small worker pool, capped at 2 -- NOT os.cpu_count(). Each worker loads its
# own PaddleOCR model instance; measured on a real page at 1.5-2.7GB resident
# memory during active OCR (own process, docs/pipeline-findings.md §39/#4).
# Uncapped parallelism risks the same class of failure already seen in
# production: a real worker OOM-kill at 14.2GB RSS from a far lighter,
# fully-sequential OCR workload (§19). 2 was chosen deliberately conservative
# per the user, without checking the deploy target's actual headroom.
OCR_PARALLEL_WORKERS = 2

# Pages in these categories always use Vision for extraction, even if text-heavy
VISION_ONLY_CATEGORIES = {"floor_framing", "roof_framing", "foundation"}

# Minimum chars to consider a page text-heavy enough for text extraction
TEXT_HEAVY_MIN_CHARS = 2000

# Vision classifier category → pipeline category
CATEGORY_MAP: dict[str, str] = {
    "structural_notes": "schedules",
    "foundation":       "foundation",
    "floor_framing":    "floor_framing",
    "roof_framing":     "roof_framing",
    "wall_framing":     "wall_framing",
    "framing_details":  "framing_details",
    "civil":            "skip",
    "architectural":    "skip",
    "skip":             "skip",
    "unknown":          "unknown",
}

# ── Prompts ───────────────────────────────────────────────────────────────────

_SYSTEM = (
    "You are a technical document parser for construction drawings. "
    "Return valid JSON only — no markdown fences, no explanation, no refusals."
)

_CLASSIFY_PROMPT = """These are thumbnail images of architectural/engineering plan sheets.
For each image (labeled Image 1, Image 2, etc.), identify the sheet type.

Return a JSON array with one object per image:
[{"image": 1, "sheet_no": "S1", "category": "structural_notes"}, ...]

KEY VISUAL RULE: If a sheet shows a large overhead PLAN VIEW of the entire building
(you can see the building's overall footprint, floor layout, or roof layout from above),
classify it as foundation / floor_framing / roof_framing / wall_framing — even if it
also has detail callouts, hold-down schedules, or connection symbols on the side.
Only use "framing_details" when the sheet contains ONLY small isolated connection
diagrams without any overall building plan view.

Categories — pick exactly one per sheet:
- "structural_notes"  — general structural notes, specifications, schedules, nailing schedules, title sheets with structural data
- "foundation"        — foundation PLAN (overhead view of building footprint showing footing/slab layout), footing plan, slab plan, grade beam plan
- "floor_framing"     — floor framing PLAN (overhead view showing joist/beam layout across the floor), floor joist plan, floor beam plan
- "roof_framing"      — roof framing PLAN (overhead view showing rafter/beam layout across the roof), roof joist plan, rafter plan, roof beam layout
- "wall_framing"      — shear wall plan, wall framing plan, wall schedule, lateral force plan (overhead view)
- "framing_details"   — sheet containing ONLY small isolated structural connection details, steel details, hold-down details, hardware callouts — NO overall building plan view
- "civil"             — topographic survey, grading plan, utility plan, drainage plan
- "architectural"     — floor plan, elevation, building section, ceiling plan, door/window schedule, finish schedule, site plan
- "skip"              — cover sheet, title 24 energy forms, assessor parcel data, photos, general contractor notes, non-structural admin pages

Use "" for sheet_no if the sheet number is not clearly visible."""

# ── Rendering ─────────────────────────────────────────────────────────────────

def _render_thumbnail(doc: pdfium.PdfDocument, page_index: int) -> bytes:
    page   = doc[page_index]
    bitmap = page.render(scale=1.0)
    img    = bitmap.to_pil()
    page.close()

    orig_w, orig_h = img.size
    new_h = int(orig_h * THUMBNAIL_WIDTH_PX / orig_w)
    img   = img.resize((THUMBNAIL_WIDTH_PX, new_h))

    buf = BytesIO()
    img.save(buf, format="JPEG", quality=THUMBNAIL_QUALITY)
    return buf.getvalue()


def _b64(image_bytes: bytes) -> str:
    return base64.b64encode(image_bytes).decode()


# ── Batch Vision classification ───────────────────────────────────────────────

def _classify_batch(client: OpenAI, batch: list[dict]) -> list[dict]:
    """
    Classify one batch of pages.
    batch: [{"page_num": int, "image_bytes": bytes}]
    Returns: [{"page_num": int, "sheet_no": str, "category": str}]
    """
    content: list[dict] = [{"type": "text", "text": _CLASSIFY_PROMPT}]
    for idx, p in enumerate(batch):
        content.append({"type": "text", "text": f"Image {idx + 1} (PDF page {p['page_num']}):"})
        content.append({
            "type": "image_url",
            "image_url": {
                "url": f"data:image/jpeg;base64,{_b64(p['image_bytes'])}",
                "detail": "low",
            },
        })

    response = client.chat.completions.create(
        model=CLASSIFY_MODEL,
        messages=[
            {"role": "system", "content": _SYSTEM},
            {"role": "user",   "content": content},
        ],
        max_tokens=MAX_TOKENS_CLASSIFY,
        temperature=0,
    )

    raw = (response.choices[0].message.content or "").strip()
    if raw.startswith("```"):
        parts = raw.split("```")
        raw = parts[1].lstrip("json").strip() if len(parts) > 1 else raw

    try:
        items = json.loads(raw)
    except json.JSONDecodeError:
        items = [{"image": i + 1, "sheet_no": "", "category": "unknown"}
                 for i in range(len(batch))]

    results = []
    for item in items:
        img_idx  = item.get("image", 1) - 1
        page_num = batch[img_idx]["page_num"] if img_idx < len(batch) else batch[0]["page_num"]
        raw_cat  = item.get("category", "unknown")
        results.append({
            "page_num":  page_num,
            "sheet_no":  item.get("sheet_no", ""),
            "category":  CATEGORY_MAP.get(raw_cat, "unknown"),
        })
    return results


# ── Text cross-check ─────────────────────────────────────────────────────────

# Title phrases that confirm a page is a foundation plan.
# Used as fallback when Vision misclassifies foundation plan pages.
_FOUNDATION_PLAN_PHRASES = [
    "FOUNDATION PLAN",
    "FOOTING PLAN",
    "GRADE BEAM PLAN",
    "SLAB PLAN",
]

# Title phrase confirming a page is the ARCHITECTURAL roof plan (vent
# calculations, roofing material specs, tile layout), not the structural
# roof framing plan -- "ROOF PLAN" never appears as a contiguous substring
# of "ROOF FRAMING PLAN" or "UPPER ROOF FRAMING PLAN", so no exclusion list
# is needed. Confirmed real case: Woodlane Court sheet A5.1 (zero structural
# content, correctly found nothing to extract -- the page itself was wrong,
# not the extraction), docs/pipeline-findings.md §42.
_ARCHITECTURAL_ROOF_PLAN_PHRASES = ["ROOF PLAN"]


def _is_architectural_sheet_no(sheet_no: str) -> bool:
    """True for an AIA/CSI-style architectural sheet number: "A-9.0",
    "A.9.1", or the no-separator form actually seen on a real plan set,
    "A5.1" -- the pre-existing check here only matched the first two forms
    and silently missed the third until a real case (Woodlane Court,
    sheet A5.1) exposed it."""
    sn = sheet_no.upper().strip()
    if not sn or not sn.startswith("A"):
        return False
    if sn.startswith(("A-", "A.")):
        return True
    return len(sn) > 1 and sn[1].isdigit()


def _apply_architectural_roof_override(cat: str, sheet_no: str, text: str) -> str:
    """Correct Vision classifying the architectural roof plan (vent
    calculations, roofing material specs, tile layout) as "roof_framing"
    because both show an overhead roof shape from above. Unlike the
    foundation/framing_details case, there is no structural content at all
    to extract from a page like this -- routes to "skip", matching how
    Vision's own "architectural" label already maps internally
    (CATEGORY_MAP). Confirmed real case: Woodlane Court sheet A5.1,
    docs/pipeline-findings.md §42."""
    if cat != "roof_framing":
        return cat
    if _is_architectural_sheet_no(sheet_no) or any(
        p in text.upper() for p in _ARCHITECTURAL_ROOF_PLAN_PHRASES
    ):
        return "skip"
    return cat


# Title phrase confirming a page is an ARCHITECTURAL wall-section detail
# sheet (vertical roof-to-wall-to-foundation assembly cuts: insulation,
# gypsum, stucco layers), not an overhead shear-wall/wall-framing plan --
# "WALL SECTION(S)" never appears on a real structural wall/shearwall plan
# sheet (those are titled "SHEAR WALL PLAN", "WALL FRAMING PLAN", etc.).
# Confirmed real case: Whaleon Residence sheets A4-1.1/A4-1.2 "WALL
# SECTIONS" -- zero Simpson hardware or schedule content on either page
# (docs/pipeline-findings.md §49).
_ARCHITECTURAL_WALL_SECTION_PHRASES = ["WALL SECTION"]


def _apply_architectural_wall_section_override(cat: str, sheet_no: str, text: str) -> str:
    """Correct Vision classifying an architectural wall-section detail sheet
    as "wall_framing" because both show "wall" content. Same shape of fix
    as _apply_architectural_roof_override: these sheets have no overhead
    dimension/schedule data to extract at all (confirmed on the real
    Whaleon Residence A4-1.1/A4-1.2 -- no Simpson hardware, no shearwall
    schedule, just assembly-layer labels), so this routes to "skip" rather
    than "framing_details". docs/pipeline-findings.md §49."""
    if cat != "wall_framing":
        return cat
    if _is_architectural_sheet_no(sheet_no) or any(
        p in text.upper() for p in _ARCHITECTURAL_WALL_SECTION_PHRASES
    ):
        return "skip"
    return cat

# Phrases that ONLY appear in structural spec/schedule pages — never in
# graphical framing plans, foundation plans, or architectural drawings.
# Used to correct Vision misclassifications on text-dense pages.
_SCHEDULE_PHRASES = [
    "NAILING SCHEDULE",
    "NAILING REQUIREMENTS",
    "LUMBER SPECIFICATIONS",
    "LUMBER SCHEDULE",
    "CONCRETE SPECIFICATIONS",
    "CONCRETE SCHEDULE",
    "GENERAL STRUCTURAL NOTES",
    "STRUCTURAL SPECIFICATIONS",
    "STRUCTURAL GENERAL NOTES",
    "SHANK DIAMETER",             # nail spec tables
    "COMMON WIRE NAILS",          # nailing schedule header
    "DOUGLAS FIR - LARCH",        # lumber spec
    "DOUGLAS FIR-LARCH",
    "DOUGLAS FIR - COSTAL",
    # Structural title sheet phrases — appear on S-1.x sheets Vision often
    # labels as "skip" (cover sheet). Catching these recovers total_sqft.
    "SEISMIC DESIGN CATEGORY",
    # "SPECIAL INSPECTION" removed 2026-11-12 -- it's a routine footing/
    # detail annotation that appears directly on real foundation/framing
    # PLAN pages, not just schedule/spec sheets (found on 508 Via De La
    # Paz's real Foundation Plan; confirmed present 2-25+ times across
    # every other real project PDF tested this engagement, including
    # plainly graphical plan pages). Violated this list's own invariant
    # of only unambiguous schedule-exclusive phrases.
    "SOIL BEARING CAPACITY",
    "WIND EXPOSURE CATEGORY",
    "DESIGN CRITERIA",
    "ALLOWABLE SOIL PRESSURE",
    # LA permit "PROJECT DATA" / cover sheet -- carries total_sqft (BLDG CODE SF /
    # TOTAL RFA), but Vision commonly labels it "skip" since it's a dense title sheet.
    "AREA CALCULATION",
    "PROJECT DATA",
    "TOTAL RFA",
    "BLDG CODE SF",
]


def _text_schedule_override(text: str) -> bool:
    """
    Return True if the text layer strongly signals this is a structural
    spec/schedule page, regardless of what Vision classified it as.

    Only fires on unambiguous phrases that cannot appear on graphical plan
    pages (framing plans, foundation plans, elevation sheets).
    """
    text_upper = text.upper()
    return any(phrase in text_upper for phrase in _SCHEDULE_PHRASES)


# Categories the two-signal correction below is allowed to override. "skip" is
# included deliberately: a dense title/cover/project-data sheet is exactly
# what Vision mislabels "skip" most often (see _SCHEDULE_PHRASES comment) --
# leaving "skip" out of this tuple was a real bug (2026-11-04) that silently
# dropped LA-permit cover sheets carrying total_sqft from extraction entirely.
_OVERRIDABLE_CATEGORIES = ("foundation", "floor_framing", "roof_framing", "wall_framing", "unknown", "skip")


def _apply_schedule_override(cat: str, text: str) -> str:
    """Two-signal correction: if Vision's category is one the text layer can
    override and the text has unambiguous schedule/spec phrases, trust the
    text signal and return "schedules" instead."""
    if cat in _OVERRIDABLE_CATEGORIES and len(text.strip()) > 500 and _text_schedule_override(text):
        return "schedules"
    return cat


# A sheet can legitimately carry two categories' worth of schedule data at
# once (e.g. a raised-foundation plan that also lists its floor-joist/beam
# sizes, like Lawson Residence sheet S-1). Vision picks exactly one primary
# category per sheet (see _CLASSIFY_PROMPT), so without this, the second
# category's extraction prompt never runs on that page and its schedule is
# silently dropped -- confirmed 2026-11-11 against Melvin's real Lawson
# Residence upload (docs/pipeline-findings.md §24).
_FLOOR_FRAMING_SCHEDULE_PHRASES = ["FLOOR FRAMING SCHEDULE"]

# Same combined-sheet problem, different category: a 2nd-floor framing plan
# can also carry its own Shearwall Schedule table (the A35/LTP4 transfer-clip
# spacing-per-wall-type mechanism, docs/pipeline-findings.md §32) -- Vision
# classifies the sheet "floor_framing" since that's the dominant drawing, so
# without this, wall_framing's extraction (and the new shearwall_types/
# shearwall_schedule fields) never runs on it. Confirmed 2026-11-13 against
# the real LHERT SONG sheet S-2.2. Two spellings seen across firms: one word
# ("SHEARWALL SCHEDULE", LHERT SONG) and two ("SHEAR WALL SCHEDULE", Whaleon §30).
_WALL_FRAMING_SCHEDULE_PHRASES = ["SHEARWALL SCHEDULE", "SHEAR WALL SCHEDULE"]


def _secondary_category(cat: str, text: str) -> str | None:
    """Return a second category to also extract from this page, or None."""
    upper = text.upper()
    if cat != "floor_framing" and any(p in upper for p in _FLOOR_FRAMING_SCHEDULE_PHRASES):
        return "floor_framing"
    if cat != "wall_framing" and any(p in upper for p in _WALL_FRAMING_SCHEDULE_PHRASES):
        return "wall_framing"
    return None


def _resolve_texts(
    pdf_path: str, page_indices: list[int], native_texts: list[str], pool
) -> list[str]:
    """Return each page's text layer, synthesizing one via OCR (dispatched
    concurrently across `pool`, an executor-like object with a .submit(fn,
    *args) -> Future interface -- ProcessPoolExecutor in production,
    capped at OCR_PARALLEL_WORKERS) for every page whose native pdfium text
    layer is empty. A fully scanned PDF has an empty text layer on every
    page, which unconditionally blacks out all 3 text-gated classification
    safety nets below (_apply_schedule_override, the foundation-title
    override, _secondary_category) -- confirmed on Paseo Miramar: 57/57
    pages, zero native text, docs/pipeline-findings.md §37. Each page
    degrades to "" (= no change from current behavior) if PaddleOCR/fitz
    are unavailable or OCR finds nothing, same as
    extract_text_from_scanned_page's own fallback."""
    futures = {
        i: pool.submit(extract_text_from_scanned_page, pdf_path, page_index)
        for i, (page_index, native_text) in enumerate(zip(page_indices, native_texts))
        if not native_text.strip()
    }
    resolved = list(native_texts)
    for i, future in futures.items():
        resolved[i] = future.result()
    return resolved


# ── Public API ────────────────────────────────────────────────────────────────

def is_text_heavy(text: str, category: str) -> bool:
    """True when the page should use text extraction instead of Vision."""
    if category in VISION_ONLY_CATEGORIES:
        return False
    if category == "schedules" and len(text.strip()) > 100:
        return True
    return len(text.strip()) > TEXT_HEAVY_MIN_CHARS


def classify_pages(
    client: OpenAI,
    pdf_path: str,
    on_progress: Callable[[str, str, int], None],
) -> list[dict]:
    """
    Classify every page in the PDF via Vision thumbnails using gpt-4o-mini.

    Returns a list in the same format expected by extract_all_pages() in runner.py:
    [{"page": N, "category": cat, "sheet_no": str, "text": str, "use_text": bool}]

    Works for any PDF type — digital, scanned, or mixed pages within the same file.
    """
    doc   = pdfium.PdfDocument(pdf_path)
    total = len(doc)

    on_progress("classifying", f"Classifying {total} pages via Vision...", 8)

    pages: list[dict] = []

    try:
        with ProcessPoolExecutor(max_workers=OCR_PARALLEL_WORKERS) as ocr_pool:
            for batch_start in range(0, total, PAGES_PER_BATCH):
                batch_end     = min(batch_start + PAGES_PER_BATCH, total)
                batch_indices = list(range(batch_start, batch_end))

                # Render thumbnails + read text layer for this batch
                batch_items = []
                batch_texts = []
                for i in batch_indices:
                    thumb = _render_thumbnail(doc, i)
                    batch_items.append({"page_num": i + 1, "image_bytes": thumb})

                    page_obj = doc[i]
                    tp = page_obj.get_textpage()
                    batch_texts.append(tp.get_text_range())
                    tp.close()
                    page_obj.close()

                # Vision classify this batch
                results = _classify_batch(client, batch_items)

                # Synthesize a text layer (OCR, up to OCR_PARALLEL_WORKERS at
                # once) for every page in this batch with an empty native one.
                batch_texts = _resolve_texts(pdf_path, batch_indices, batch_texts, ocr_pool)

                # Build page dicts
                for j, result in enumerate(results):
                    text = batch_texts[j] if j < len(batch_texts) else ""
                    cat  = result["category"]

                    cat = _apply_schedule_override(cat, text)

                    # Foundation plan override: if the text layer contains an
                    # unambiguous foundation plan title and Vision missed it,
                    # correct the category. Only fires when not already schedules
                    # (schedule override already ran above and takes precedence).
                    if cat not in ("foundation", "schedules", "skip") and text:
                        text_upper = text.upper()
                        if any(p in text_upper for p in _FOUNDATION_PLAN_PHRASES):
                            cat = "foundation"

                    # Architectural sheet exclusion: Vision sometimes classifies
                    # architect detail sheets (A-9.0 slab detail, A-9.1 basement
                    # detail) as "foundation" because they contain foundation-related
                    # drawings. These are cross-section details from the architectural
                    # set, not structural plan views. Override to framing_details so
                    # they are extracted for connections but excluded from LF OCR.
                    if cat == "foundation" and _is_architectural_sheet_no(result.get("sheet_no") or ""):
                        cat = "framing_details"

                    cat = _apply_architectural_roof_override(cat, result.get("sheet_no") or "", text)
                    cat = _apply_architectural_wall_section_override(cat, result.get("sheet_no") or "", text)

                    pages.append({
                        "page":     result["page_num"],
                        "category": cat,
                        "sheet_no": result["sheet_no"],
                        "text":     text,
                        "use_text": is_text_heavy(text, cat) and cat not in ("skip", "unknown"),
                        "secondary_category": _secondary_category(cat, text),
                    })

                # Progress: classification runs from 8% to 35%
                done_pct = 8 + int((batch_end / total) * 27)
                on_progress(
                    "classifying",
                    f"Classified {batch_end}/{total} pages",
                    min(done_pct, 35),
                )

                if batch_end < total:
                    time.sleep(0.3)

    finally:
        doc.close()

    return pages
