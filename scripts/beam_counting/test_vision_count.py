"""Test whether vision-counting (with explicit counting guidance, the same
candidate prompt built earlier in scripts/test_pipeline/prompt_experiment.py)
can correctly count individual beam callouts on a real structural framing
plan page -- checked against a careful manual count of the same image, not
a vision-model self-report.

Does NOT modify app/backend/app/pipeline/prompts.py. Calls the real Gemini
model directly (same config as extract_vision_gemini).

Run: python test_vision_count.py <image_path>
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

COUNTING_PROMPT = """This is a real structural engineer's framing plan sheet (overhead view).

Find every individual beam/header callout drawn on the plan (e.g. "4x10", "4x12 Floor", "6x12", "5 1/4x11 1/4 LVL Hdr.", "6x6 Hdr."). A callout is a text label placed directly on the drawing at the location of one physical structural member -- NOT a schedule table, NOT a legend entry, NOT a post/column symbol.

For each DISTINCT size you find, count how many separate times it appears drawn on the plan (how many separate physical member locations have that exact label) -- do not confuse "this size is used in N different rooms" with "this size appears once in a legend". Count real, separate drawn instances only.

Return JSON:
{"beams": [{"size": "<exact label as drawn>", "instances_counted": <int>, "locations": ["<short description of where each instance is, e.g. 'near grid B2, dining room'>", ...]}]}

List every distinct size you can find a labeled instance of. The "locations" list must have exactly "instances_counted" entries -- if you can't point to a specific location for an instance, don't count it."""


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
    image_path = sys.argv[1]
    image = Image.open(image_path)

    result = _call_gemini(COUNTING_PROMPT, image, api_key)
    print(json.dumps(result, indent=1))
