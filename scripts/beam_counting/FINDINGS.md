# Findings — beam/hardware piece-counting research

Branch `research/beam-piece-counting`. See `GROUND_TRUTH.md` for the real
data points this checks against.

## 2026-11-12 — Vision-counting with location-grounding: partially reliable, not trustworthy unsupervised

Tested `test_vision_count.py` (Gemini vision, explicit counting guidance,
required to name a specific location per claimed instance — not just a
bare number) against the real LHERT SONG 2nd floor framing plan (page 59,
the actual Ashley & Vance structural-engineer-stamped sheet, S-2.2).

**Method:** ran it, then manually zoomed into several of the claimed
locations in the real 200 DPI render to check whether each instance is
really there — not just whether the final count "looks plausible."

**Verified correct (spot-checked against the real image):**
- `6x6 Hdr.` at Grid A between 1-2, 2-3, and 3-4 (west exterior wall) — all
  three real, exactly where claimed.
- `6x6 Hdr.` at Grid B between 1-2 (interior wall) — real, as claimed.
- `4x10` at Grid 4 between B and C (north of Dining) — real, as claimed.

**Verified wrong (spot-checked, not there):**
- `6x6 Hdr.` claimed at "Grid 1 between E and F, north exterior wall of
  Garage" — checked that exact area in a clean, legible tile; no such
  label exists there. A hallucinated instance mixed in among 11 real ones
  for this one size.

**Run-to-run inconsistency:** same image, same prompt, temperature=0, two
separate calls — `4x12 Floor` came back as 6 instances in one run and 7 in
another. A counting method that doesn't reproduce its own answer on an
unchanged input is a reliability problem independent of whether either
individual run happens to be accurate.

**Scoping issue in the test prompt itself (not a model failure):** the
prompt asked generically for "beam/header callouts," which conflates two
different schema fields with very different real-world cardinality:
- `floor_framing.beams` — girders/point-support beams (FG-1, 4x10, 4x12,
  6x12, engineered LVL/Parallam) — the actual unsolved gap in
  `quantities.py`'s `estimate_beams()`. Real-world counts are small (see
  `GROUND_TRUTH.md`'s invoice data: 1-13 per size).
- `wall_framing.headers` — short members over door/window openings
  (`6x6 Hdr.`, `4x8 Hdr.`) — legitimately numerous (one per opening), a
  different field, already has its own (separate, not-yet-tested) counting
  problem. Conflating the two in one prompt makes the "beam count" number
  come back inflated with header instances that don't belong in it.
  **Next test must ask for these separately.**

**Invoice-reconciliation attempt, inconclusive:** tried to check the
plan's `4x10`/`(2)-4x10` callouts (2nd floor) against EST618017's real
`4x10` lumber line — but the invoice's solid-lumber `4 X 10 ... S4S` line
(qty 1, confirmed real beam, not plywood) is filed under **1st floor**
(Section #2), while this plan page is the **2nd floor**. No clean
same-floor line to check against. This is the same reconciliation
difficulty flagged in `GROUND_TRUTH.md` — floor-by-floor invoice/plan
mapping isn't solved yet, so this check neither confirms nor refutes the
model's count here.

## Verdict so far

Not a clean win, not a repeat of the hardware-counting failure either.
Vision-counting with location-grounding gets most real instances right and
makes them independently checkable (a real, usable property — the 06-20
hardware baseline's failure mode had no such check available), but it
still fabricates occasional instances and isn't repeatable run-to-run.
**Not safe to trust unsupervised as a confirmed quantity.** Possibly usable
as a flagged, location-cited draft a human spot-checks before ordering —
closer to the spirit of Rule 5's `estimated: true` than to a confirmed
count — but that's a product-UX decision, not decided here.

## 2026-11-12 (same day) — Separating beams from headers fixed the magnitude-inconsistency problem, but not completeness

Re-ran with `test_vision_count_v2.py` (same image, same model/temp, but the
prompt now explicitly excludes `Hdr.`-suffixed wall headers and repeating
joist runs, asking only for girder/beam-style callouts). Two independent
runs, no caching:

| Size | Run 1 | Run 2 |
|---|---|---|
| 4x12 Floor | 7 | 7 |
| 6x12 Floor | 2 | 2 |
| 5 1/2"x11 1/4" LVL Floor | 2 | 2 |
| 3 1/2"x11 1/4" LVL | 1 | 1 |
| 5 1/2"x11 1/4" LVL | 1 | 1 |
| 5 1/4"x11 1/4" LVL Floor | 1 | 1 |
| 4x10 | 1 | 1 |
| (2)-4x10 | 1 | 1 |
| 7"x11 1/4" LVL | 1 | 1 |
| 3 1/2"x14" LVL (Floor) | 1 | 1 |
| 6x10 Rim | 1 | 1 |
| 3 1/2"x9 1/2" LVL Floor | 1 | **missing in run 2** |
| 1 3/4"x11 7/8" LVL Floor Bottom Flush | 1 | **missing in run 2** |

**This is a real, meaningful improvement:** once headers are excluded,
every size both runs agree exists gets the *identical* count both times —
the magnitude-inconsistency problem from v1 (4x12 Floor: 6 vs 7) is gone
for this page. But completeness is still not reproducible: run 2 silently
dropped 2 distinct beam sizes that run 1 found. So the failure mode
shifted from "same size, different count" to "same size either fully
found or fully missed" — better, but still not something to trust
unsupervised; a missed beam size means a real line item missing from an
order, with no signal to the user that anything was skipped.

## 2026-11-12 (same day) — Vector-graphics angle: CAD-layer approach doesn't transplant to PDF; text-layer search is a new, genuinely mixed result

Checked whether the DWG hold-down method (shape detection on a dedicated
CAD layer, exact match on real orders) could transplant to this born-
digital PDF.

**CAD layers: dead end, confirmed, not guessed.** `page.get_drawings()` on
Lawson's foundation plan returns **11,121 vector paths on one page** —
unusable by shape alone (dimension-line arrowheads are also small
triangles, and there are hundreds of them). Checked for Optional Content
Groups (PDF's layer mechanism): **zero** (`doc.get_ocgs()` returns `{}`).
The CAD-to-PDF export flattened all layers into one. The DWG method's
exact approach has no raw material to work with here.

**Text-layer search: promising on one page, actively misleading at
whole-document scope.** This PDF has a real embedded text layer (born-
digital, confirmed earlier). Tried the simplest possible thing: search for
a known hardware model's literal text string and count occurrences.
Checked against Lawson's own real, already-confirmed production counts
(`hold_downs: [{"model": "WSWH2", "qty": 6}]`,
`_ocr_hardware_counts: {"A35": 35, "LTP4": 6}`):

| Model | Real count | `page.search_for()` scoped to the foundation page | Whole-document search |
|---|---|---|---|
| WSWH2 | 6 | **6 (exact)** | **17** (pages 28, 29, 37, 38 each show hits) |
| A35 | 35 | n/a (not on this page) | 38 (close, not exact) |
| LTP4 | 6 | n/a | **0** — found nothing anywhere |

The page-scoped WSWH2 match looked like a clean win at first and I nearly
reported it as one — wrong. Searching the *whole document* for the same
string gives 17, not 6: the model name legitimately appears on multiple
sheets (likely the same physical hold-downs referenced again on an
adjacent framing sheet for trade coordination, not 11 additional real
units) — exactly the kind of double-counting risk a naive implementation
would hit. And LTP4 isn't findable as text at all, meaning at least one
real hardware type on this exact project is drawn as a tag/symbol with no
literal model string next to each instance, not just a legend reference.

**Honest read:** text-layer search is a real, newly-discovered, zero-cost,
deterministic signal — categorically more precise than vision-counting
when it works — but it is not a drop-in solution. It needs: (1) scoping
to the one authoritative page per hardware type, reusing the existing
page-category logic already in `classify.py`/`runner.py`, not whole-
document search; (2) a real answer for cross-sheet duplicate references,
which page-scoping alone may not fully solve; (3) acceptance that it
simply won't work for hardware drawn as abbreviated symbols rather than
spelled-out model text (LTP4 here). None of this is solved yet.

## Next steps (not yet done)

1. Re-run with a prompt that asks ONLY for `floor_framing.beams`-style
   girders, explicitly excluding `Hdr.`-suffixed wall headers.
2. Run multiple times on the same page to quantify the repeatability
   problem (how often does the same size's count change?).
3. Solve the floor-level invoice-reconciliation problem (match plan sheet
   to the correct invoice section by floor) before trying to validate
   exact counts against EST618017 again.
4. Still open per the user's "keep broader scope" decision: test the
   vector-graphics-extraction angle (the approach that worked for DWG
   hold-down counting) against hardware/connector symbols on a born-digital
   PDF, as a structurally different method from vision-counting.
