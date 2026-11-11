"""Shared setup for the check_*.py scripts in this directory: loads real API
keys from app/.env, puts app/backend on sys.path, and runs the real
production pipeline (app.pipeline.runner.run_pipeline_sync) unmodified
against a given PDF -- caching the aggregated result to output/<name>.json
so repeat runs against the same PDF skip the expensive Gemini/OpenAI calls.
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

OUTPUT_DIR = Path(__file__).resolve().parent / "output"
OUTPUT_DIR.mkdir(exist_ok=True)


def run_or_load(pdf_path: str) -> dict:
    cache_path = OUTPUT_DIR / f"{Path(pdf_path).stem.replace(' ', '_')}_results.json"
    if cache_path.exists() and cache_path.stat().st_size > 0:
        print(f"[cache hit] {cache_path}")
        return json.loads(cache_path.read_text())

    from app.pipeline.runner import run_pipeline_sync

    def on_progress(step, message, pct):
        print(f"  [{pct:>3}%] {step}: {message}")

    result = run_pipeline_sync(
        pdf_path=pdf_path,
        openai_api_key=os.environ["OPENAI_API_KEY"],
        on_progress=on_progress,
        google_api_key=os.environ.get("GOOGLE_API_KEY", ""),
    )
    cache_path.write_text(json.dumps(result, indent=2, default=str))
    print(f"[cached] {cache_path}")
    return result
