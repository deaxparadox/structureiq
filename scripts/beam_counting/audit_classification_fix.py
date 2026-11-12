"""Audits the blast radius of the SPECIAL INSPECTION classification fix
(docs/pipeline-findings.md SS28) across all 7 real local test PDFs: for
each, runs the real, current classify_pages() fresh (real API calls, no
cache) and diffs against the OLD cached category per page (from the
pre-fix scripts/test_pipeline/output/*_results.json caches), reporting
every page whose category changed.

Run: python audit_classification_fix.py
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

from openai import OpenAI  # noqa: E402

from app.pipeline.classify import classify_pages  # noqa: E402

OUTPUT_DIR = Path(__file__).resolve().parent / "output"
OUTPUT_DIR.mkdir(exist_ok=True)
OLD_CACHE_DIR = ROOT / "scripts" / "test_pipeline" / "output"

PDFS = [
    "/home/lap-68/Downloads/2025_09-30 LHERT SONG CD Bid Set.pdf",
    "/home/lap-68/Downloads/2026-03-03 Whaleon Residence - CD Issue Set.pdf",
    "/home/lap-68/Downloads/2026-03-31_SVR_80% CD Set.pdf",
    "/home/lap-68/Downloads/4248 Woodlane Court - All Plans.pdf",
    "/home/lap-68/Downloads/508 Via De La Paz---STRUCT 1 Plans.pdf",
    "/home/lap-68/Downloads/St_George - Plans.pdf",
    "/home/lap-68/Downloads/13750 Fenton - SHRA - REV0  - compressed.pdf",
]


def _old_cache_path(pdf_path: str) -> Path:
    stem = Path(pdf_path).stem.replace(" ", "_")
    return OLD_CACHE_DIR / f"{stem}_results.json"


def _new_cache_path(pdf_path: str) -> Path:
    stem = Path(pdf_path).stem.replace(" ", "_")
    return OUTPUT_DIR / f"{stem}_postfix_pages.json"


if __name__ == "__main__":
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

    for pdf_path in PDFS:
        name = Path(pdf_path).name
        old_path = _old_cache_path(pdf_path)
        if not old_path.exists():
            print(f"=== {name}: SKIP (no old cache at {old_path}) ===")
            continue
        old_pages = {p["page"]: p["category"] for p in json.load(open(old_path)).get("_pages", [])}

        new_path = _new_cache_path(pdf_path)
        if new_path.exists() and new_path.stat().st_size > 0:
            print(f"[cache hit] {new_path}")
            new_pages_list = json.loads(new_path.read_text())
        else:
            def on_progress(step, msg, pct):
                pass
            new_pages_list = classify_pages(client, pdf_path, on_progress)
            new_path.write_text(json.dumps(new_pages_list, default=str))

        new_pages = {p["page"]: p["category"] for p in new_pages_list}

        print(f"=== {name} ===")
        changed = []
        for page_num in sorted(set(old_pages) | set(new_pages)):
            old_cat = old_pages.get(page_num, "<missing>")
            new_cat = new_pages.get(page_num, "<missing>")
            if old_cat != new_cat:
                changed.append((page_num, old_cat, new_cat))
        if not changed:
            print("  no category changes")
        for page_num, old_cat, new_cat in changed:
            print(f"  page {page_num}: {old_cat} -> {new_cat}")
