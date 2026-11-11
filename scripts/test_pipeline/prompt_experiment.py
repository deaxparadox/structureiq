"""Prompt-wording experiment: does adding explicit counting/lookup guidance to the
floor_framing/foundation extraction prompts (mirroring the joist/hanger-schedule
pattern already proven to work in prompts.py) change what Gemini extracts for
beams.qty_pieces, posts.qty, concrete_cubic_yards, anchor_bolts.qty on a REAL page
that currently returns zero for all of them?

Does NOT modify app/backend/app/pipeline/prompts.py -- candidate prompts live here
only. Calls the real Gemini model directly (same config as extract_vision_gemini)
so results are directly comparable to what production actually returns.

Run: python prompt_experiment.py
(no args -- pages/PDF are hardcoded to the two real pages this experiment targets)
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "app" / "backend"
sys.path.insert(0, str(BACKEND))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / "app" / ".env")

import google.generativeai as genai  # noqa: E402

from app.pipeline.prompts import EXTRACTION_PROMPTS, SYSTEM_PROMPT  # noqa: E402
from app.pipeline.runner import _render_page_image  # noqa: E402

PDF_PATH = "/home/lap-68/Downloads/2025_09-30 LHERT SONG CD Bid Set.pdf"

# (category, real page number, what the baseline returned as zero on this exact page)
TARGET_PAGES = [
    ("floor_framing", 59, "beams[].qty_pieces and posts[].qty"),
    ("foundation", 58, "concrete_cubic_yards and anchor_bolts.qty"),
]

CANDIDATE_PROMPTS = {
    "floor_framing": """This is a floor framing plan or detail sheet.
Extract ALL of the following as JSON:
{
  "joists": [{"size": "", "spacing_in": 0, "span_ft": 0, "linear_feet": 0, "qty_pieces": 0, "hanger": ""}],
  "beams": [{"size": "", "span_ft": 0, "linear_feet": 0, "qty_pieces": 0}],
  "posts": [{"size": "", "height_ft": 0, "qty": 0}],
  "blocking": {"size": "", "linear_feet": 0},
  "hardware": [{"model": "", "qty": 0}],
  "notes": []
}

IMPORTANT: For TJI or engineered I-joists (e.g. 11-7/8" TJI-210 @ 16" O.C., 9-1/2" TJI-230), include them in the joists array with the exact model number as the size field (e.g. size: "11-7/8 TJI-210"). Capture spacing_in and span_ft from callouts or the framing plan.

If a "TYPICAL WOOD JOIST/BEAM, HANGER SCHEDULE" or similar legend table is present (mapping a joist mark like "FJ1" to a hanger model like "LUS"), read the hanger model for each joist mark and set it as the `hanger` field on the matching joists entry. Leave `hanger` empty if no such table is visible -- do not guess.

For beams.qty_pieces: if a beam schedule table lists a quantity column, use it directly. Otherwise, count how many times each distinct beam size/mark (e.g. "B1", "GB1", "(2) 1-3/4x11-7/8 LVL") appears as an individual labeled member on the framing plan, and report that count as qty_pieces for the matching size. Only report a count you can actually see or count -- leave qty_pieces at 0 if you cannot find or count a specific beam mark.

For posts.qty: if a post schedule table lists a quantity column, use it directly. Otherwise, count how many times each distinct post size/mark (e.g. "P1", "4x4 PT POST") appears as an individual labeled member on the plan, and report that count as qty for the matching size. Leave qty at 0 if you cannot find or count a specific post mark.""",

    "foundation": """This is a foundation plan or footing detail sheet. Look for a GRADE BEAM SCHEDULE or FOOTING SCHEDULE table on the sheet.

Extract ALL of the following as JSON:
{
  "footing_types": [
    {
      "type": "",
      "width_in": 0,
      "depth_in": 0,
      "top_rf": "",
      "bottom_rf": "",
      "stirrups": "",
      "linear_feet": 0
    }
  ],
  "concrete_cubic_yards": 0,
  "anchor_bolts": {"size": "", "spacing_in": 0, "qty": 0},
  "hold_downs": [{"model": "", "qty": 0}],
  "notes": []
}

For top_rf and bottom_rf: extract the reinforcement string exactly as shown (e.g. "3-#5", "5-#7").
For stirrups: extract spacing (e.g. "#4 @12\" O.C.").
If no schedule table is visible, extract what you can from callouts.

For concrete_cubic_yards: if a note anywhere on this sheet states a total concrete volume (e.g. "XX CY OF CONCRETE", "CONCRETE VOLUME = XX CY"), extract that number directly. If no such note exists, leave it at 0 -- do not compute or guess a volume from footing dimensions.

For anchor_bolts.qty: if a schedule table explicitly lists an anchor-bolt quantity (a count, not just a spacing), use it directly. If only a spacing (e.g. "5/8\" DIA. ANCHOR BOLTS @ 48\" O.C.") and a total sill-plate/wall run length are both given on this sheet, you may compute an approximate count as (total_length_ft * 12 / spacing_in) + 1 and report it -- but leave qty at 0 if either value is missing, never guess a count with no basis.

For hold_downs: if a schedule table explicitly lists a quantity for each model, use it directly instead of leaving qty at 0.""",
}


def _call_gemini(prompt: str, image, api_key: str) -> dict:
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel(model_name="gemini-flash-latest", system_instruction=SYSTEM_PROMPT)
    config = genai.GenerationConfig(temperature=0, max_output_tokens=16000, response_mime_type="application/json")
    response = model.generate_content([prompt, image], generation_config=config)
    content = (response.text or "").strip()
    if content.startswith("```"):
        parts = content.split("```")
        content = parts[1].lstrip("json").strip() if len(parts) > 1 else content
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        return {"raw_response": content, "parse_error": True}


if __name__ == "__main__":
    api_key = os.environ["GOOGLE_API_KEY"]

    for category, page_num, zero_fields in TARGET_PAGES:
        print(f"\n{'=' * 70}\n{category} page {page_num} -- baseline returned 0 for: {zero_fields}\n{'=' * 70}")
        image = _render_page_image(PDF_PATH, page_num)

        baseline = _call_gemini(EXTRACTION_PROMPTS[category], image, api_key)
        print("\n--- BASELINE (production prompt, unmodified) ---")
        print(json.dumps(baseline, indent=1))

        candidate = _call_gemini(CANDIDATE_PROMPTS[category], image, api_key)
        print("\n--- CANDIDATE (counting/lookup guidance added) ---")
        print(json.dumps(candidate, indent=1))
