# DWG Upload → Holdown Takeoff: Spec

## Goal

Melvin asked (2026-09-22): "the goal is to upload the plans and get take off
breakdown." Today, DWG analysis only works via a CLI script
(`scripts/count_dwg_hardware.py`) run by hand. This spec makes DWG a real
upload type in the web app, alongside PDF, producing the same kind of
project/results/report Melvin already gets for PDFs — scoped to what's
actually verified: per-model holdown counts.

## In scope

- Accept `.dwg`/`.DWG` files on the existing `/api/projects/upload` endpoint.
- Run the already-verified holdown counter (`app/pipeline/cad_dwg.py`,
  exact match against a real order for 508 Via De La Paz: HDU2=22, HDU4=8,
  HDU11=4) as a background job, same `ProcessPoolExecutor` as PDFs.
- Store a result compatible with the existing `analysis_results.raw_json`
  shape so the existing results page and PDF report render it with minimal
  new code.
- Package the DWG→DXF toolchain (ODA File Converter + Xvfb) into the backend
  Docker image so this works in the deployed app, not just locally.

## Out of scope (explicitly not building)

- Hangers, straps, or any hardware category besides holdowns — no verified
  method exists yet (see `TODO.md` 2026-10-01/10-13: shape-based trick is
  holdown-specific, hangers have no distinguishable field marker).
- The wall-type → hardware-model schedule cross-reference — re-scoped away
  2026-09-29, not needed now that holdowns are solved by shape.
- Any new frontend component. The results page (`ResultsPanel.tsx`) already
  generically renders any top-level `raw_json` array of `{model, qty}`
  objects (see `formatItem()`) — a `dwg_holdowns` key needs no frontend code.
- Progress-bar granularity beyond start/converting/counting/done — DWG
  analysis takes seconds, not the minutes a PDF pipeline takes.

## Data contract

`analysis_results.raw_json` for a DWG project:

```json
{
  "dwg_holdowns": [{"model": "HDU2", "qty": 22}, {"model": "HDU4", "qty": 8}],
  "quantities": {"estimated": false, "floor_framing": [], "wall_framing": [], "plywood": [], "hardware": []},
  "_dwg_source": {"layer": "HOLDOWN", "estimated": false, "note": null}
}
```

- `dwg_holdowns`: sorted by model name, `{model, qty}` shape (matches
  `formatItem()`'s existing special case — renders as "HDU2  ×22").
- `quantities`: present-but-empty, so `generate_report()`'s sqft-based
  fallback estimate (irrelevant to a DWG takeoff) never fires — see
  Review Focus item 4.
- `_dwg_source`: underscore-prefixed per existing convention (`_pages`,
  `_callout_engine`) — carries provenance, not rendered by the generic
  frontend section list (which filters out `_`-prefixed keys), but present
  for debugging and the PDF report's section visibility check.

## Acceptance criteria

1. Uploading `508 Via De La Paz---STRUCT ---FOR MELVIN.DWG` through the API
   produces a `done` project whose `raw_json["dwg_holdowns"]` is exactly
   `[{"model": "HDU11", "qty": 4}, {"model": "HDU2", "qty": 22}, {"model": "HDU4", "qty": 8}]`
   (sorted) — the same numbers already verified by hand against the real
   Ganahl order.
2. The existing PDF upload path is untouched — all current tests pass
   unmodified.
3. `docker build` succeeds on the backend image with ODA File Converter and
   Xvfb installed.
4. A corrupt/unconvertable DWG fails the project with a readable error
   message, not a silent crash or a stuck "processing" status.
