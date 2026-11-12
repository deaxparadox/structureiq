"""Tests vision-counting of SHAPE-CODED hold-down symbols (distinct from
Lawson/LHERT SONG's text-labeled callouts). 508 Via De La Paz's real
foundation plan uses a legend: filled circle=HDU2, filled right-triangle=
HDU4, filled diamond=HDU8, star/asterisk=HDU11 -- confirmed (via PyMuPDF)
to be embedded raster image content, not vector paths or text, so only
true vision-based counting can ever see these at all.

Real ground truth (from an actual material order, established earlier
this engagement via the DWG geometric method): HDU2=22, HDU4=8, HDU8=2,
HDU11=4.

Run: python test_symbol_count.py <image_path>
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
from PIL import Image  # noqa: E402

from app.pipeline.prompts import SYSTEM_PROMPT  # noqa: E402

COUNTING_PROMPT = """This is a real structural foundation plan (overhead view). It has a LEGEND defining 4 distinct hold-down symbols:
- a small solid/filled CIRCLE = SIMP. HDU2 HOLDOWN
- a small solid/filled RIGHT-POINTING TRIANGLE = SIMP. HDU4 HOLDOWN
- a small solid/filled DIAMOND = SIMP. HDU8 HOLDOWN
- a small solid STAR/ASTERISK (radiating lines from a point) = SIMP. HDU11 HOLDOWN

Scan the ENTIRE plan view (not the legend itself) and count how many times each distinct symbol shape appears, placed at a real wall/footing location on the plan.

Return JSON: {"HDU2": <count of circles>, "HDU4": <count of triangles>, "HDU8": <count of diamonds>, "HDU11": <count of stars>}

Count only symbols on the plan drawing itself, not the one example of each shown in the legend box."""


def _call_gemini(prompt: str, image, api_key: str) -> dict:
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel(model_name="gemini-flash-latest", system_instruction=SYSTEM_PROMPT)
    config = genai.GenerationConfig(temperature=0, max_output_tokens=32000, response_mime_type="application/json")
    response = model.generate_content([prompt, image], generation_config=config)
    content = (response.text or "").strip()
    if content.startswith("```"):
        parts = content.split("```")
        content = parts[1].lstrip("json").strip() if len(parts) > 1 else content
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        return {"raw_response": content, "parse_error": True}


REAL_GROUND_TRUTH = {"HDU2": 22, "HDU4": 8, "HDU8": 2, "HDU11": 4}

if __name__ == "__main__":
    api_key = os.environ["GOOGLE_API_KEY"]
    image_path = sys.argv[1]
    image = Image.open(image_path)

    result = _call_gemini(COUNTING_PROMPT, image, api_key)
    print(json.dumps(result, indent=1))
    print("\n--- vs real ground truth (actual material order) ---")
    for k, v in REAL_GROUND_TRUTH.items():
        print(f"{k}: model said {result.get(k)}, real = {v}")
