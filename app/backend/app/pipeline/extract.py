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


def _fill_derived_lf_totals(category: str, result: dict) -> dict:
    """Gemini reliably reads span/spacing/width off the drawing but not
    consistently the derived LF total -- confirmed real case: 3611 Locke
    Ave's floor_framing dimension pass returned joist_span_ft=9,
    floor_width_ft=25.75 (both real, correctly read) but total_joist_lf=0,
    with every input the arithmetic needs already sitting right there.
    Computes it ourselves instead of trusting the model's own multiplication
    -- same formula already used as quantities.py's geometric fallback
    (floor_width / spacing_ft + 2 rim joists, x span). Only fills the total
    when it's missing AND the real inputs are present; never fabricates one
    from nothing (Rule 5). Mutates and returns `result`."""
    if category == "floor_framing":
        span, width = result.get("joist_span_ft") or 0, result.get("floor_width_ft") or 0
        if not result.get("total_joist_lf") and span and width:
            spacing_ft = (result.get("joist_spacing_in") or 16) / 12
            result["total_joist_lf"] = round((width / spacing_ft + 2) * span, 1)
    elif category == "roof_framing":
        span, width = result.get("rafter_span_ft") or 0, result.get("roof_width_ft") or 0
        if not result.get("total_rafter_lf") and span and width:
            spacing_ft = (result.get("rafter_spacing_in") or 16) / 12
            result["total_rafter_lf"] = round((width / spacing_ft + 2) * span, 1)
    return result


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
