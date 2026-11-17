import base64
import json
import re
import time
from io import BytesIO

import google.generativeai as genai
from openai import OpenAI

from app.pipeline.prompts import (
    DIMENSION_PROMPTS,
    EXTRACTION_PROMPTS,
    RETRY_PROMPTS,
    SYSTEM_PROMPT,
    is_empty_result,
    is_refusal,
    schedules_prompt_for,
)


def _encode_image(image) -> str:
    buf = BytesIO()
    image.save(buf, format="JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def _parse_response(content: str) -> dict:
    if content.startswith("```"):
        parts = content.split("```")
        content = parts[1].lstrip("json").strip() if len(parts) > 1 else content
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        return {"raw_response": content, "parse_error": True}


def _extract_text_once(client: OpenAI, text: str, category: str) -> dict:
    if category == "schedules":
        prompt = schedules_prompt_for(text)
    else:
        prompt = EXTRACTION_PROMPTS.get(category, EXTRACTION_PROMPTS["schedules"])
    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"{prompt}\n\n<document_text>\n{text}\n</document_text>"},
        ],
        response_format={"type": "json_object"},
        max_tokens=8000,
        temperature=0,
    )
    content = response.choices[0].message.content
    if content is None:
        return {"raw_response": None, "parse_error": True}
    return _parse_response(content.strip())


# Secondary safety net, not the main fix for the 2026-11-04 bug: the actual root
# cause of lumber_specs/concrete_specs coming back completely empty on a real
# client PDF was prompt instruction bloat (see schedules_prompt_for() in
# prompts.py), now fixed at the source. This retry stays as a safety net for
# genuine GPT-4o call-to-call count variance (confirmed real but smaller once the
# root cause was fixed) -- these 3 fields are independent sub-schedules bundled
# into one page/prompt, so one can legitimately come back thin while another
# doesn't; unlike is_empty_result's "all empty" check (meant for a page with no
# useful content at all), this catches "some of several independent things came
# back empty."
_SCHEDULE_RETRY_FIELDS = ("lumber_specs", "concrete_specs", "nailing_schedule")


def _schedules_result_looks_incomplete(result: dict) -> bool:
    return any(not result.get(f) for f in _SCHEDULE_RETRY_FIELDS) or not result.get("total_sqft")


def _merge_schedule_retry(primary: dict, retry: dict) -> dict:
    """Union list fields from two independent extraction calls of the same page --
    recovers whatever either call's non-determinism dropped, never discards anything
    the primary call already found."""
    merged = dict(primary)
    for field in (*_SCHEDULE_RETRY_FIELDS, "sheet_list", "notes"):
        seen: set = set()
        combined = []
        for item in (primary.get(field) or []) + (retry.get(field) or []):
            key = json.dumps(item, sort_keys=True) if isinstance(item, dict) else item
            if key not in seen:
                seen.add(key)
                combined.append(item)
        if combined:
            merged[field] = combined
    if not merged.get("total_sqft") and retry.get("total_sqft"):
        merged["total_sqft"] = retry["total_sqft"]
    return merged


def extract_text(client: OpenAI, text: str, category: str) -> dict:
    """Extract structured data from raw page text (no image). For "schedules" pages
    specifically, retries once and unions results if the first call looks like it
    dropped one of several independent sub-schedules (see _SCHEDULE_RETRY_FIELDS)."""
    result = _extract_text_once(client, text, category)
    if category == "schedules" and not result.get("parse_error") and _schedules_result_looks_incomplete(result):
        retry_result = _extract_text_once(client, text, category)
        if not retry_result.get("parse_error"):
            result = _merge_schedule_retry(result, retry_result)
    return result


_LF_TOTAL_FIELD = {"floor_framing": "total_joist_lf", "roof_framing": "total_rafter_lf"}
_LF_SPAN_FIELD = {"floor_framing": "joist_span_ft", "roof_framing": "rafter_span_ft"}
_LF_WIDTH_FIELD = {"floor_framing": "floor_width_ft", "roof_framing": "roof_width_ft"}
_LF_SPACING_FIELD = {"floor_framing": "joist_spacing_in", "roof_framing": "rafter_spacing_in"}


def _estimate_lf(span_ft: float, width_ft: float, spacing_in: float) -> float:
    """Joist/rafter-count x each one's span. Same formula quantities.py
    uses as its own geometric fallback (width / spacing + 2 rim/end
    members, x span) -- the one place this arithmetic is defined, shared
    by both the single-span and the tiled multi-section path below."""
    spacing_ft = (spacing_in or 16) / 12
    return (width_ft / spacing_ft + 2) * span_ft


def _fill_derived_lf_totals(category: str, result: dict) -> dict:
    """Gemini reliably reads span/spacing/width off the drawing but not
    consistently the derived LF total -- confirmed real case: 3611 Locke
    Ave's floor_framing dimension pass returned joist_span_ft=9,
    floor_width_ft=25.75 (both real, correctly read) but total_joist_lf=0,
    with every input the arithmetic needs already sitting right there.
    Computes it ourselves instead of trusting the model's own multiplication.
    Only fills the total when it's missing AND the real inputs are present;
    never fabricates one from nothing (Rule 5). Mutates and returns
    `result`."""
    total_field = _LF_TOTAL_FIELD.get(category)
    if not total_field:
        return result
    span = result.get(_LF_SPAN_FIELD[category]) or 0
    width = result.get(_LF_WIDTH_FIELD[category]) or 0
    if not result.get(total_field) and span and width:
        spacing_in = result.get(_LF_SPACING_FIELD[category]) or 16
        result[total_field] = round(_estimate_lf(span, width, spacing_in), 1)
    return result


# ── Tiled multi-section fallback (complex, multi-plane roofs/floors) ───────────

# A single overall span + width assumes one rectangular plane. Confirmed
# real case this doesn't fit: Woodlane Court's actual structural roof
# framing plan (genuinely multi-hip/multi-valley, no single overall
# dimension exists anywhere on the sheet -- docs/pipeline-findings.md §42).
# This asks each tile to enumerate only the sections visible within it,
# instead of asking the whole sheet for one span/width it doesn't have.
_TILED_SECTION_PROMPTS = {
    "floor_framing": (
        "This is a CROPPED portion of a structural floor FRAMING plan drawing.\n"
        "Identify EACH distinct joist run or floor section visible in THIS crop, "
        "reading its own span and width from the real dimension lines/labels "
        "drawn on it.\n"
        "Do not guess -- only report a section if you can see a real dimension "
        "for it in this crop. Ignore anything cut off at the crop edge with no "
        "visible dimension.\n"
        'Return JSON only: {"sections": [{"label": "", "member_size": "", '
        '"spacing_in": 0, "span_ft": 0, "width_ft": 0}]}'
    ),
    "roof_framing": (
        "This is a CROPPED portion of a structural roof FRAMING plan drawing.\n"
        "Identify EACH distinct rafter/ceiling-joist run or roof section "
        "visible in THIS crop, reading its own span and width from the real "
        "dimension lines/labels drawn on it.\n"
        "Do not guess -- only report a section if you can see a real dimension "
        "for it in this crop. Ignore anything cut off at the crop edge with no "
        "visible dimension.\n"
        'Return JSON only: {"sections": [{"label": "", "member_size": "", '
        '"spacing_in": 0, "span_ft": 0, "width_ft": 0}]}'
    ),
    "wall_framing": (
        "This is a CROPPED portion of a structural wall framing or shear "
        "wall plan drawing (an overhead view of exterior and interior "
        "walls).\n"
        "Identify EACH distinct exterior or interior wall segment visible "
        "in THIS crop, reading its own length from the real dimension "
        "lines/labels drawn on it, and whether it is an exterior or "
        "interior wall.\n"
        "Do not guess -- only report a segment if you can see a real "
        "dimension for it in this crop. Ignore anything cut off at the "
        "crop edge with no visible dimension.\n"
        'Return JSON only: {"segments": [{"label": "", "wall_type": '
        '"exterior or interior", "length_ft": 0}]}'
    ),
}


def _image_tiles(image, overlap_frac: float = 0.1) -> list:
    """Split a PIL image into 4 overlapping quadrants. The overlap keeps a
    section that sits near the midlines from being cut in half and losing
    its dimension label; _dedupe_sections() below collapses the resulting
    double-reads."""
    w, h = image.size
    ox, oy = int(w * overlap_frac), int(h * overlap_frac)
    return [
        image.crop((0, 0, w // 2 + ox, h // 2 + oy)),
        image.crop((w // 2 - ox, 0, w, h // 2 + oy)),
        image.crop((0, h // 2 - oy, w // 2 + ox, h)),
        image.crop((w // 2 - ox, h // 2 - oy, w, h)),
    ]


def _dedupe_sections(sections: list[dict]) -> list[dict]:
    """Collapse sections that are almost certainly the same physical member
    read twice from two overlapping tiles -- exact match on member_size +
    span_ft + width_ft + spacing_in. Deliberately conservative: a false
    merge (two genuinely different sections that happen to share every one
    of these values) only causes a smaller undercount, never the
    double-count real overlap would otherwise risk -- Rule 5 says never
    return an inflated quantity as confirmed."""
    seen: set = set()
    deduped = []
    for s in sections:
        key = (
            str(s.get("member_size", "")).strip().upper(),
            s.get("spacing_in") or 0,
            s.get("span_ft") or 0,
            s.get("width_ft") or 0,
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(s)
    return deduped


def _dedupe_wall_segments(segments: list[dict]) -> list[dict]:
    """Same overlap-collapse logic as _dedupe_sections, for wall segments --
    a different schema (wall_type + length_ft, no member size/spacing)."""
    seen: set = set()
    deduped = []
    for s in segments:
        key = (str(s.get("wall_type", "")).strip().lower(), s.get("length_ft") or 0)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(s)
    return deduped


def _sum_wall_segments(segments: list[dict]) -> dict:
    """Sum deduped wall segments by exterior/interior, matching
    extract_dimensions_gemini()'s wall_framing output shape
    (exterior_lf/interior_lf) so no downstream merge code needs to change."""
    totals = {"exterior": 0.0, "interior": 0.0}
    found_any = False
    for s in _dedupe_wall_segments(segments):
        wall_type = str(s.get("wall_type", "")).strip().lower()
        length = s.get("length_ft") or 0
        if wall_type in totals and length:
            totals[wall_type] += length
            found_any = True
    if not found_any:
        return {}
    return {
        "exterior_lf": round(totals["exterior"], 1),
        "interior_lf": round(totals["interior"], 1),
        "estimated": True,
    }


def extract_dimensions_gemini_tiled(google_api_key: str, image, category: str) -> dict:
    """Fallback for extract_dimensions_gemini() when the whole-sheet single-
    dimension reading comes back empty on a genuinely complex, multi-plane
    building. Confirmed real case (Woodlane Court's actual structural roof
    framing plan, docs/pipeline-findings.md §42): asking for one overall
    span/width found nothing because none exists, but the sheet does have
    several separately-dimensioned sections the single whole-page prompt
    only found 1 of (4 found once split into tiles). The same multi-plane
    mismatch applies to wall perimeter LF (§47) -- most real buildings have
    no single "exterior wall LF", just many separate wall-segment lengths
    around an irregular footprint.

    Splits the image into 4 overlapping quadrants and asks each to
    enumerate ONLY what's visible within it, never guessing a dimension it
    can't see. floor_framing/roof_framing: sums each section's own LF via
    `_estimate_lf()` (the same formula `_fill_derived_lf_totals` uses).
    wall_framing: sums each segment's own length by exterior/interior
    directly (no span×width formula needed -- the prompt asks for the
    length itself). Returns the same shape `extract_dimensions_gemini()`
    returns for that category, so no downstream merge code needs to
    change. Returns {} on any failure or if nothing usable was found in
    any tile."""
    prompt = _TILED_SECTION_PROMPTS.get(category)
    if not prompt:
        return {}
    if category != "wall_framing" and not _LF_TOTAL_FIELD.get(category):
        return {}
    try:
        genai.configure(api_key=google_api_key)
        model = genai.GenerativeModel(model_name="gemini-flash-latest", system_instruction=SYSTEM_PROMPT)
        config = genai.GenerationConfig(temperature=0, max_output_tokens=8192, response_mime_type="application/json")

        key_name = "segments" if category == "wall_framing" else "sections"
        all_items: list[dict] = []
        for tile in _image_tiles(image):
            try:
                response = model.generate_content([prompt, tile], generation_config=config)
                content = response.text.strip() if response.text else ""
            except Exception:
                continue
            if not content or is_refusal(content):
                continue
            parsed = _parse_response(content)
            if parsed.get("parse_error"):
                continue
            items = parsed.get(key_name, [])
            if isinstance(items, list):
                all_items.extend(s for s in items if isinstance(s, dict))

        if category == "wall_framing":
            return _sum_wall_segments(all_items)

        total_field = _LF_TOTAL_FIELD[category]
        total = 0.0
        found_any = False
        for s in _dedupe_sections(all_items):
            span, width = s.get("span_ft") or 0, s.get("width_ft") or 0
            if span and width:
                total += _estimate_lf(span, width, s.get("spacing_in") or 16)
                found_any = True

        return {total_field: round(total, 1), "estimated": True} if found_any else {}
    except Exception:
        return {}


def extract_dimensions_gemini(google_api_key: str, image, category: str) -> dict:
    """Second-pass dimension extraction — reads LF/scale from drawing image. Returns {} on any failure."""
    prompt = DIMENSION_PROMPTS.get(category)
    if not prompt:
        return {}
    try:
        genai.configure(api_key=google_api_key)
        model = genai.GenerativeModel(model_name="gemini-flash-latest", system_instruction=SYSTEM_PROMPT)
        response = model.generate_content(
            [prompt, image],
            generation_config=genai.GenerationConfig(temperature=0, max_output_tokens=2000, response_mime_type="application/json"),
        )
        content = response.text.strip() if response.text else ""
        if not content or is_refusal(content):
            return {}
        result = _parse_response(content)
        if result.get("parse_error"):
            return {}
        return _fill_derived_lf_totals(category, result)
    except Exception:
        return {}


def _gemini_retry_delay(error: Exception) -> int:
    """Extract the suggested retry delay (seconds) from a Gemini 429 error."""
    match = re.search(r"retry.*?(\d+)\s*seconds?", str(error), re.IGNORECASE)
    return int(match.group(1)) + 2 if match else 65


def extract_vision_gemini(google_api_key: str, image, category: str) -> dict:
    """Extract structured data from a rendered page image using Gemini Pro."""
    genai.configure(api_key=google_api_key)
    model = genai.GenerativeModel(
        model_name="gemini-flash-latest",
        system_instruction=SYSTEM_PROMPT,
    )
    config = genai.GenerationConfig(temperature=0, max_output_tokens=16000, response_mime_type="application/json")

    for attempt, prompt_dict in enumerate((EXTRACTION_PROMPTS, RETRY_PROMPTS)):
        prompt = prompt_dict.get(category, EXTRACTION_PROMPTS["schedules"])
        try:
            response = model.generate_content([prompt, image], generation_config=config)
        except Exception as e:
            if "429" in str(e):
                wait = _gemini_retry_delay(e)
                time.sleep(wait)
                try:
                    response = model.generate_content([prompt, image], generation_config=config)
                except Exception:
                    if attempt == 0:
                        continue
                    return {"raw_response": None, "parse_error": True}
            else:
                if attempt == 0:
                    continue
                return {"raw_response": None, "parse_error": True}

        content = response.text if response.text else None
        if content is None:
            continue
        content = content.strip()
        if is_refusal(content) and attempt == 0:
            continue
        result = _parse_response(content)
        if not result.get("parse_error"):
            if is_empty_result(result, category) and attempt == 0:
                continue
            return result
        if attempt == 0:
            continue
        return result

    return {"raw_response": None, "parse_error": True}


def extract_vision(client: OpenAI, image, category: str) -> dict:
    """Extract structured data from a rendered page image."""
    b64 = _encode_image(image)

    for attempt, prompt_dict in enumerate((EXTRACTION_PROMPTS, RETRY_PROMPTS)):
        prompt = prompt_dict.get(category, EXTRACTION_PROMPTS["schedules"])
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}", "detail": "high"}},
                    ],
                },
            ],
            response_format={"type": "json_object"},
            max_tokens=8000,
            temperature=0,
        )
        content = response.choices[0].message.content
        if content is None:
            continue
        content = content.strip()
        if is_refusal(content) and attempt == 0:
            continue
        result = _parse_response(content)
        if not result.get("parse_error"):
            if is_empty_result(result, category) and attempt == 0:
                continue
            return result
        if attempt == 0:
            continue
        return result

    return {"raw_response": None, "parse_error": True}
