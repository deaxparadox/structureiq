"""v2: narrows test_vision_count.py's prompt to ONLY floor_framing-style
girders/beams (point-support members between posts), explicitly excluding
"Hdr."-suffixed door/window headers (a different, more numerous field --
wall_framing.headers). See FINDINGS.md for why v1 conflated the two.

Run: python test_vision_count_v2.py <image_path> [run_label]
Writes to output/<image_stem>_<run_label>.json (no caching -- each
invocation is a fresh call, needed to test repeatability across runs).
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

OUTPUT_DIR = Path(__file__).resolve().parent / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

COUNTING_PROMPT = """This is a real structural engineer's framing plan sheet (overhead view).

Find every individual GIRDER/BEAM callout drawn on the plan -- a labeled dimensional or engineered-lumber size (e.g. "4x10", "4x12 Floor", "6x12 Floor", "6x10 Rim", "5 1/4\"x11 1/4\" LVL", "(2)-4x10") marking a structural member that carries load between posts/walls.

Do NOT include:
- Anything labeled "Hdr." (a header over a door/window opening -- a different category, not wanted here)
- Post/column symbols or their schedule callouts (P1, P2, etc.)
- Joist callouts that repeat at a fixed spacing across a whole room (e.g. "2x10 D.F. #2 @ 16\" oc") -- only count a joist-schedule label if you cannot find spacing info and it's drawn as one single named beam, not a repeating joist run.

For each DISTINCT girder/beam size you find, count how many separate times it appears drawn on the plan (how many separate physical member locations have that exact label). If the same physical beam is re-labeled on both sides of an intermediate post purely for drafting clarity, count each labeled segment as one piece (a beam bearing on an intermediate post is a real splice point for ordering purposes).

Return JSON:
{"beams": [{"size": "<exact label as drawn>", "instances_counted": <int>, "locations": ["<short description of where each instance is, e.g. 'near grid B2, dining room'>", ...]}]}

The "locations" list must have exactly "instances_counted" entries -- if you can't point to a specific location for an instance, don't count it."""


def _call_gemini(prompt: str, image, api_key: str) -> dict:
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel(model_name="gemini-flash-latest", system_instruction=SYSTEM_PROMPT)
    # 16000 was observed to truncate mid-JSON on a long beams list (run 5,
    # 2026-11-12 repeatability test) -- the whole response became unparseable,
    # not just the members past the cutoff. Raised with headroom.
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


if __name__ == "__main__":
    api_key = os.environ["GOOGLE_API_KEY"]
    image_path = sys.argv[1]
    run_label = sys.argv[2] if len(sys.argv) > 2 else "run1"
    image = Image.open(image_path)

    result = _call_gemini(COUNTING_PROMPT, image, api_key)
    out_path = OUTPUT_DIR / f"{Path(image_path).stem}_{run_label}.json"
    out_path.write_text(json.dumps(result, indent=1))
    print(f"[written] {out_path}")
    print(json.dumps(result, indent=1))
