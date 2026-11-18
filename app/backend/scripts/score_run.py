"""usage: python scripts/score_run.py <run.json> <truth.csv> [<truth2.csv> ...]  -> order + score"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.takeoff.schema import Fact, ProjectSettings
from app.takeoff.rules import build_order
from app.takeoff.evaluate import load_truth, score, format_report
run = json.loads(Path(sys.argv[1]).read_text())
facts = [Fact.model_validate(f) for f in run["facts"]]
lines = build_order(facts, ProjectSettings.model_validate(run["settings"]))
truth = [r for p in sys.argv[2:] for r in load_truth(p)]
sec = None
for l in lines:
    if l.section != sec:
        sec = l.section; print(f"== {sec}")
    print(f"  {'' if l.qty is None else int(l.qty):>5} {l.size:22s} {l.length:>5} {l.description[:38]:38s} {l.footage:>6.0f}{'*' if l.estimated else ' '} | {l.basis[:60]}")
print()
print(format_report(score(lines, truth)))
