"""Run the takeoff agent on a plan PDF and dump facts + stats.

usage: python scripts/run_takeoff.py <pdf> <out.json> [--model M] [--pages 3-5,7] [--effort medium]
"""
import argparse, json, logging, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parents[1] / ".env")
import pymupdf
from app.takeoff.agent import run_takeoff, DEFAULT_MODEL
from app.takeoff.tools import ToolBox

def pages(spec):
    out = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out

ap = argparse.ArgumentParser()
ap.add_argument("pdf"); ap.add_argument("out")
ap.add_argument("--model", default=DEFAULT_MODEL); ap.add_argument("--pages"); ap.add_argument("--effort", default="medium")
ap.add_argument("--max-turns", type=int, default=150)
a = ap.parse_args()
logging.basicConfig(level=logging.INFO)
box = ToolBox(pymupdf.open(a.pdf), pages(a.pages) if a.pages else None)
def ev(name, args, text):
    print(f"[{time.strftime('%H:%M:%S')}] {name} {json.dumps(args)[:160]} -> {text[:160]!r}", flush=True)
stats = run_takeoff(box, model=a.model, reasoning_effort=a.effort, max_turns=a.max_turns, on_event=ev)
Path(a.out).write_text(json.dumps({
    "pdf": a.pdf, "model": a.model,
    "settings": box.settings.model_dump(), "facts": [f.model_dump() for f in box.facts],
    "summary": box.finished,
    "stats": {k: v for k, v in stats.__dict__.items() if k != "trace"}, "trace": stats.trace,
}, indent=1))
print("STATS", {k: v for k, v in stats.__dict__.items() if k != "trace"}, "facts", len(box.facts))
