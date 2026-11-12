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

## 2026-11-12 (same day) — The "confirmed" ground truth itself doesn't survive a careful recount. This is the central finding.

While checking why WSWH2 text hits appear on multiple sheets (page 29,
roof framing, not just the foundation page), found something bigger than
the original question.

**Page 29 (roof framing) does show real, additional WSWH-2 panel tags**
— rectangular boxes with their own leader lines into distinct wall
locations, visually confirmed, not detail-reference bubbles. Quadrant-by-
quadrant count: 2 in the left-top quadrant, 2 in the left-bottom quadrant,
0 in either right-side quadrant (checked directly, not assumed) = **4
real instances**, separate from whatever is on the foundation page.
Current production extraction finds **zero** WSWH2/WSWHD entries anywhere
under `roof_framing` hardware, in every run checked — a real, reproducible
gap, independent of the counting-reliability question.

**Then, checking whether the foundation page's "6" was solid, it fell
apart under the same scrutiny:**

| Method | WSWH2 count on the foundation page |
|---|---|
| Production vision-extraction (treated as confirmed ground truth all session) | 6 |
| Naive whole-page text search (`page.search_for`) | 6 — this is what made it look like a clean validation |
| Careful quadrant-by-quadrant manual recount, same disciplined method used successfully on the beam page, all 4 quadrants checked | **4** |

Three methods, three attempts, and the number I had been treating as solid
ground truth for this entire session does not survive a careful recount
by my own hand. I don't know which of 4 or 6 is actually right without a
fourth, even-more-careful pass (or the real as-built count from Melvin) —
and that uncertainty is itself the finding, not a gap to paper over.

**What this means for the whole investigation:** this isn't "vision models
are unreliable, humans are the ground truth." A careful human, using two
different tools and one manual recount, produced three different answers
across a single research session. The underlying problem — reliably
extracting exact instance counts of small repeated symbols scattered
across a large, dense, multi-sheet drawing set — may not have a clean
"confirmed count" answer available from the document at all, by any
method, without either (a) much more rigorous verification machinery than
a single pass of any kind, or (b) the real as-built/as-ordered count from
the people who actually built it. This reframes the product question: the
goal may not be "find the method that gets the exact count" but "decide
what confidence level is good enough to show the client, and label it
honestly" (which is exactly the spirit of Rule 5's `estimated: true`,
just extended to needing a second, higher-confidence tier above "no guess
at all").

## 2026-11-12 (continued) — Real repeatability data: 5 runs, not 2

Ran `test_vision_count_v2.py` 3 more times against the same LHERT SONG
page 59 image (runs 3-5), on top of the 2 runs already done, for a real
sample size instead of a single pair.

**New failure mode found: run 5 didn't return a low count, it failed
outright.** Its raw response is truncated mid-JSON — it hit the
`max_output_tokens=16000` cap partway through the beams array, so the
*entire* response became unparseable (`parse_error: true`), not just the
members past the cutoff. **1 full response failure in 5 runs (20%).**
This is a distinct, simpler, fixable problem from counting accuracy —
raise the token budget or add a retry-on-parse-failure — not something
to average into an accuracy number.

**Among the 4 valid runs (1-4), per-size completeness and consistency:**

| Size | r1 | r2 | r3 | r4 | Found | Consistent? |
|---|---|---|---|---|---|---|
| (2)-4x10 | 1 | 1 | 1 | 1 | 4/4 | yes |
| 3 1/2"x11 1/4" LVL | 1 | 1 | 1 | 1 | 4/4 | yes |
| 4x10 | 1 | 1 | 1 | 1 | 4/4 | yes |
| 6x10 Rim | 1 | 1 | 1 | 1 | 4/4 | yes |
| 6x12 Floor | 2 | 2 | 2 | 2 | 4/4 | yes |
| 7"x11 1/4" LVL | 1 | 1 | 1 | 1 | 4/4 | yes |
| 4x12 Floor | 7 | 7 | 7 | 6 | 4/4 | **no** |
| 3 1/2"x14" LVL | 1 | - | 1 | 1 | 3/4 | yes |
| 5 1/2"x11 1/4" LVL Floor | 2 | 2 | 3 | - | 3/4 | **no** |
| 5 1/4"x11 1/4" LVL Floor | 1 | 1 | - | 3 | 3/4 | **no** |
| 3 1/2"x9 1/2" LVL Floor | 1 | - | - | 1 | 2/4 | yes |
| 5 1/2"x11 1/4" LVL | 1 | 1 | - | - | 2/4 | yes |
| 1 3/4"x11 7/8" LVL Floor Bottom Flush | 1 | - | - | - | 1/4 | yes |
| 3 1/2"x14" LVL Floor | - | 1 | - | - | 1/4 | yes |
| 5 1/4"x11 1/4" LVL | - | - | - | 1 | 1/4 | yes |
| 4x12 BM | - | - | - | 1 | 1/4 | yes |

**6 of 16 distinct labels are rock-solid: found in all 4 runs with the
identical count every time** — (2)-4x10, 3 1/2"x11 1/4" LVL, 4x10, 6x10
Rim, 6x12 Floor, 7"x11 1/4" LVL. These read as genuinely high-confidence.

**A real nuance that softens the "4x12 Floor" instability:** run 4 is the
only run with a separate "4x12 BM" entry (1 instance) — and run 4's
"4x12 Floor" count (6) plus its "4x12 BM" count (1) sums to 7, matching
every other run's single "4x12 Floor" count exactly. The same member may
be getting split across two slightly different labels in that one run,
not actually miscounted. The same pattern likely explains "5 1/4x11 1/4
LVL" (found once, in run 4 only) vs "5 1/4x11 1/4 LVL Floor" (found in
3 runs, itself inconsistent) — probably the same real beam type, labeled
with or without "Floor" depending on the run.

**This is itself an actionable engineering finding, independent of the
accuracy question:** naive aggregation by exact label string is unsafe —
a production implementation would need to normalize/fuzzy-match lumber-
size labels (strip suffix words like "Floor"/"BM", normalize fraction
formatting) before summing counts across runs or pages, or it will
double-count or undercount the same real member depending on which
wording a given run happened to use.

## 2026-11-12 (continued) — Invoice reconciliation: solved the floor-mapping problem, hit a more fundamental wall

Picked up `RESUME_HERE.md`'s #2 priority: map EST618017's invoice line
items to their real LHERT SONG plan pages by floor.

**Floor-to-page mapping: solved, confirmed by reading the real sheet
titles, not guessed.** Page 58 is sheet **S-2.1, "Foundation and Basement
Plans"** — and it also shows ground-floor framing directly on the same
sheet (a `"6x10 Floor"` callout is visible on it, plus the General Framing
Notes box's blanket joist spec) — the same combined-sheet pattern already
found and fixed for Lawson, just without the "FLOOR FRAMING SCHEDULE"
trigger phrase (no schedule table here, just direct callouts on the
plan — §25's fix would not catch this variant). Page 59 is confirmed
**S-2.2, "2nd Floor Framing Plan"**. So: invoice Section #2 "1ST FLOOR" ↔
page 58, Section #3 "2ND FLOOR" ↔ page 59 — a clean, sheet-title-
confirmed mapping, not an assumption.

**Then tried to validate a specific line against the correctly-mapped
page, and it doesn't check out — for a more fundamental reason than a
wrong page.** EST618017 line 23 is unambiguous: `1x 4X10, 14ft, #2 & BTR
DF S4S` (solid lumber, not plywood — confirmed by the grade string), filed
under Section #2 "1ST FLOOR". Searched page 58's real text layer for
"4x10": the only hit is `WSWH24x10` (a Strong-Wall model number that
contains the digit sequence "4x10" as a pure substring coincidence, not a
real beam callout — the same kind of notation trap found earlier with
plywood sheet sizes). Then visually scanned the entire page, all 4
quadrants, at 300 DPI: **no "4x10" callout exists anywhere on this sheet.**

**What this means:** the floor-page mapping is right, and the invoice line
is real, but there is no individually-labeled plan callout for it to
reconcile against. The most likely explanation: not every real ordered
lumber item is drawn as a discrete, individually-labeled instance on the
overview plan — some quantity comes from blanket framing notes (e.g. "all
non-labeled headers shall be per header schedule", visible in page 29's
own general notes), standard blocking/backing, or similar non-primary
framing that a lumber yard estimator (or the engineer's quantity takeoff)
accounts for without it ever appearing as its own labeled symbol on the
sheet a page-by-page visual count could find.

**This caps what invoice reconciliation can ever achieve, structurally, not
just practically:** getting the right page is necessary but not
sufficient — some real invoice quantities were never going to be
recoverable by "find and count the labeled instances on the drawing",
because they were never represented as countable discrete instances in
the source document at all. This is the same shape of finding as the
central hold-down result (§[central finding]): the bottleneck isn't
purely "which counting method is best", it's that an exact, fully
reconciled count isn't always extractable from the artifact being
examined, independent of method.

## 2026-11-12 (continued) — Tested on a third, different real project (508 Via De La Paz): new discoveries, and a pattern that generalizes

Per explicit instruction to test findings against a different real
project, not just Lawson/LHERT SONG. 508 Via De La Paz has strong,
pre-existing, independently-validated real ground truth from an actual
material order (established earlier this engagement via the DWG
geometric method): **HDU2=22, HDU4=8, HDU8=2, HDU11=4.**

**New real bug found, distinct from counting accuracy:** this project's
actual Foundation Plan (page 3, sheet S-1) — which has an explicit legend
mapping a distinct shape per hold-down type (filled circle=HDU2, filled
right-triangle=HDU4, filled diamond=HDU8, star=HDU11) — is currently
**misclassified as `"schedules"` by production's page classifier**, not
`"foundation"`. This means none of this project's real hold-down data is
used at all today, regardless of any counting-accuracy question — a
separate, concrete, fixable bug (same shape as the WSWH fix: something is
invisible to the pipeline, full stop) that hasn't been investigated as a
root cause yet.

**New structural discovery: this firm's PDF export rasterizes the symbols
entirely — confirmed, not guessed.** Tried to replicate the vector-path
approach first (same method already ruled out for Lawson, but worth
re-checking on a file with genuinely shape-coded, per-type-distinct
symbols rather than one uniform circle). Anchored precisely on the known
pixel location of each legend symbol (converted via the exact render DPI)
and queried `page.get_drawings()` and `page.get_text('rawdict')` there:
**no vector path, no font glyph — `rawdict` reports `block type 1`
(an image block)** at that exact location. These symbols are embedded
raster image content, not vector graphics or text at all. So for this
firm's convention, vision-based counting is the *only* method that could
ever work — text search (which helped, partially, on Lawson) isn't even
an option here.

**Vision-counting results, two runs at different resolutions:**

| Symbol | Real | 150 DPI | 300 DPI (token budget bumped after truncation at 4000) |
|---|---|---|---|
| HDU2 (circle) | 22 | 16 | 8 |
| HDU4 (triangle) | 8 | 0 | **8 (exact)** |
| HDU8 (diamond) | 2 | 0 | **2 (exact)** |
| HDU11 (star) | 4 | 0 | 2 |

Same truncation failure mode as the beam-counting tests recurred here too
(300 DPI run initially hit `max_output_tokens=4000` mid chain-of-thought
reasoning and failed to parse; bumped to 32000 and re-ran clean) —
reinforces that this is a general reliability issue across different
prompts and images, not a one-off.

**The pattern that generalizes across all 3 real projects tested this
session:** counting reliability tracks inversely with the true quantity,
not with the method or the project. Rare items (HDU4=8, HDU8=2, HDU11=4
here; most of Lawson's beam sizes at 1-2 instances) land close to or
exactly on the real count. The one item with a real quantity in the
tens (HDU2=22) was substantially undercounted in both runs (16, then 8) —
and this is the same shape of failure as the original 06-20 baseline's
catastrophic misses on items in the hundreds (A35=500, LTP4=800). Three
real projects now show the same curve: small counts are tractable,
counts in the tens start degrading, counts in the hundreds are
unreliable by an order of magnitude or more. This is a stronger, more
specific, generalizable version of the "exact counting isn't reliably
solvable" conclusion — it's not that counting is uniformly bad, it's
that it degrades predictably with scale, and that degradation curve now
has 3 independent real-project data points.

## 2026-11-12 (continued) — Audited the §28 classification fix's blast radius across all 7 real projects

Re-ran the real, current `classify_pages()` fresh (no cache, real API
calls) against all 7 real local test PDFs and diffed every page's
category against the pre-fix cached categories.

**Caveat on the raw diff, found before trusting it:** most of the raw
output was noise, not signal — the old pre-fix caches only ever stored
non-skip/non-unknown pages (`_pages` is built from `extractions`, which
`extract_all_pages()` filters to `relevant` pages only), so every page
that was already `skip` before shows up as `<missing> -> skip` in a naive
diff — that's not a real change, just an artifact of comparing against an
incomplete baseline. Filtered those out before drawing any conclusion.

**Real, attributable changes (old category known and different):**

| Project | Page | Old | New |
|---|---|---|---|
| 508 Via De La Paz | 3 | schedules | **foundation** |
| 508 Via De La Paz | 5 | schedules | **roof_framing** |
| St George | 32 | schedules | **foundation** |
| St George | 33 | schedules | **roof_framing** |
| 508 Via De La Paz | 12 | framing_details | schedules |
| Whaleon | 69 | roof_framing | wall_framing |
| Whaleon, SVR, Woodlane | several | schedules/framing_details | skip |

**St George confirmed as a second real project hit by the same bug, not
a coincidence:** checked its real text directly — pages 32-33 contain
`"SPECIAL INSPECTION"` (2 occurrences). Same root cause, same fix,
same exact pattern as 508 (a real foundation plan + a real roof framing
plan both wrongly bucketed as `schedules`, now both recovered). **4 real
plan pages recovered across 2 projects so far**, from the corpus this
session happened to have cached baselines for.

**Honest caveat on the rest of the diff:** the `schedules/framing_details
-> skip` changes (Whaleon, SVR, Woodlane) and the `roof_framing ->
wall_framing` change (Whaleon page 69) are **not** attributable to this
fix — `_apply_schedule_override` never assigns `"skip"` as an output, so
those can only be explained by the underlying Vision classifier
(gpt-4o-mini) giving a different raw answer on this fresh run than it did
whenever the old cache was built. Temperature=0 does not guarantee full
determinism across separate API calls, especially for a vision model —
this is the same repeatability caveat already documented for the beam-
counting prompts, now showing up in the classification stage too, and
worth remembering before attributing every diff in a before/after
comparison to the one code change that prompted it.

**LHERT SONG showed no real category changes** despite having 3 real
occurrences of "SPECIAL INSPECTION" in its text — confirms the phrase's
presence alone doesn't guarantee it was ever the deciding factor for any
of this project's pages; the fix doesn't do anything on a file where it
didn't matter, which is the expected, safe outcome.

## 2026-11-12 (continued) — St George is the same firm as 508, and its real DWG ground truth confirms an already-flagged risk in shipped code is real, not theoretical

St George turns out to be the exact same firm as 508 Via De La Paz
(M&N Home Design, same engineer, same legend style/convention) — not a
coincidence; the classification bug hits this firm's drawing convention
repeatedly. It also has real, independently-derived ground truth
available: the already-shipped `app/backend/app/pipeline/cad_dwg.py`
(built earlier this engagement, exact-matched against 508's real order)
against the real George St DWG files.

**Ran it against both real DWG revisions (Sep 19 and Sep 25) — identical
result both times:** `HDU2=8, HDU4=6, total=14` (`estimated: false`,
geometry-derived from the dedicated `HOLDOWN` CAD layer).

**But this conflicts with the PDF's own printed legend for this exact
project:** 508's legend maps circle→HDU2, triangle→HDU4, diamond→HDU8,
star→HDU11. St George's legend maps circle→HDU2, **triangle→HDU5**,
diamond→HDU8, **square→HDU11**. The same firm assigns a different model
to the same shape across projects. `cad_dwg.py`'s
`MODEL_BY_SHAPE = {"circle": "HDU2", "hex": "HDU4", "block_insert":
"HDU11"}` is a single, global, hardcoded mapping — and its own existing
comment already flagged this exact risk (`"ponytail: this shape->model
mapping is inferred from ONE real order on ONE project"`). This is the
first time that flagged risk has actually been confirmed to manifest on
real data, not just a theoretical caveat: the 8+6 shape *counts* are
still trustworthy (real geometry, not guesses), but the **"HDU4" label on
the 6 triangle-shaped hold-downs is wrong for this project** — per its
own legend, those are HDU5. Not fixed here — would need per-project
legend parsing, not a quick patch, and is a DWG-pipeline question
distinct from the PDF-classification research this section is otherwise
about.

**Real total ground truth for George St, corrected: HDU2=8, HDU5=6 (not
HDU4), total=14.**

**Tested vision-counting against the now-fixed PDF page (32) using this
project's own legend — got 0/0/0/0 across the board. Before writing that
off as a model failure, checked by eye, carefully, across all 4
quadrants of the rendered page (learned that lesson earlier this
session) — and the model was right.** There are no filled circle/
triangle/diamond/square symbols drawn anywhere on this sheet's plan
area, despite it being the exact sheet titled "FOUNDATION PLAN" with
that legend printed on it. The right half of the page is entirely
notes/legend/title block — the whole plan lives in the left half, and
it's genuinely not there.

**This is a different, bigger kind of finding than anything else this
session:** the real hold-downs exist — confirmed via the dedicated
`HOLDOWN` CAD layer in the actual DWG file — but they are not rendered
anywhere in this particular PDF export of the same sheet. Most likely
explanation: the `HOLDOWN` layer was set to non-plot (or similar) when
this PDF was generated from the CAD source, so the symbols were silently
excluded from the printed output while the static legend defining them
remained. **If this is right, no PDF-based method — vision, text search,
or vector-path extraction — could ever recover this data from this file.
It was never in the artifact to begin with.** That's a fundamentally
different failure mode from everything else found this session
(unreliable counting, misclassification, a hardcoded shape-to-model map)
— those are all problems with the *method*; this is a problem with the
*source document itself* being incomplete relative to the real design.
For a project like this, the DWG isn't a nice-to-have cross-check — it
may be the only way to ever get this data at all.

## 2026-11-12 (continued) — cad_dwg.py's hardcoded shape→model bug: fixed

The `MODEL_BY_SHAPE` bug found above while chasing St George is fixed —
see `docs/pipeline-findings.md` §29 for the full writeup (TDD, real-file
validation against both George St and 508's actual DWGs, deployment
note). Short version: the mapping is now read from each file's own
legend text instead of a hardcoded table. George St now correctly
reports `HDU2=8, HDU5=6` (was mislabeling the second one HDU4); 508 is
unchanged (`HDU2=22, HDU4=8, HDU11=4`, still an exact match to its real
order).

## 2026-11-12 (continued) — Checked the "non-plot layer" theory directly; it's wrong

The theory from the previous section (hold-downs missing from St
George's PDF because the `HOLDOWN` layer was set non-plot at export
time) was inference, never checked. Converted the real DWG to DXF and
inspected the actual layer table and viewports directly:

- `doc.layers.get("HOLDOWN")`: `is_on() == True`, `is_frozen() == False`,
  `dxf.plot == 1` (plottable). Not off, not frozen, not non-plot.
- Both `VIEWPORT` entities in the PDF's paper-space layout
  (`Layout1`): `frozen_layers == []`. Not frozen in the specific
  viewport used to compose this sheet either.

**Both candidate mechanisms are ruled out, not just unconfirmed.** The
real explanation for why these symbols don't render in the PDF is still
open. Tried one cheap alternative check — whether the PDF (title block
date "1/8/2025") is simply an older revision than the DWG files
(filesystem dates ~Sept 2026, a ~20-month gap) — but couldn't find a
date attribute in the DXF's title block to confirm or rule this out (it
may be an external reference not captured in this export). Not chased
further; this is a secondary question beyond what was asked, and the
main ask (check the theory, don't leave it as inference) is answered:
the specific mechanism I guessed is wrong.

## 2026-11-12 (continued) — "No CAD layers survive in PDF" is firm-specific, not universal — and it reopens a real, much more accurate method

Checked whether the "zero OCGs" finding (Lawson/Sierra) generalizes, as
flagged in `RESUME_HERE.md`. It does not — **this is firm-specific, not
a PDF-format limitation:**

| Firm | Project | OCGs (real CAD layers) in the PDF |
|---|---|---|
| Sierra (Lawson) | Lawson Residence | 0 |
| Ashley & Vance | LHERT SONG | 0 |
| **M&N Home Design** | **508 Via De La Paz** | **127** |
| **M&N Home Design** | **St George** | **38** |

**508's PDF has a `HOLDOWN` OCG layer, matching the DWG's own layer name
exactly.** PyMuPDF's `get_drawings()` carries a `'layer'` key per path —
confirmed, not assumed — so vector paths can be filtered by real CAD
layer membership directly in the PDF, the same mechanism that made the
DWG method work, without needing the DWG file at all.

**Tested it on the real page (3, S-1 Foundation Plan):** filtering
`HOLDOWN`-layer paths for the circle shape (4-curve, consistent
bounding box) found **22 circle paths total** — one clear outlier at
`(291, 1503)`, sized `10.0×10.0` (every real field marker is `7.0×7.0`,
positioned in a tight cluster matching the real building footprint) —
almost certainly the legend's own example, drawn at a different scale,
exactly the pattern already documented for the DWG method
(`cad_dwg.py`'s own comment: "distinguished from the legend's own
example insert by a different X/Y scale"). Excluding it: **21 real
field-placed circles, vs. the real confirmed ground truth of 22 (HDU2).**

**This is the single best counting result of the entire session** — a
deterministic, zero-API-cost, layer-filtered vector method landing
within 1 of the real count, on the exact project and exact field
(HDU2 hold-downs) where every vision-counting attempt this session
landed far worse (best vision result: 16/22 at low resolution, *worse*
(8/22) at higher resolution). Confirms the vector-layer approach isn't
dead in general — it's dead specifically for firms whose PDF export
discards layer data (Sierra, Ashley & Vance), and very much alive for
firms that don't (M&N Home Design, at least for 508 and St George).

**Not yet done:** check whether the other 3 shapes (HDU4/HDU8/HDU11)
are similarly recoverable this way (found some roughly-square 6-segment
candidates on the HOLDOWN layer, sizes clustering around 4.4×4.4 and
6.4×6.4 — not yet matched against real counts); explain the exact 1-off
discrepancy on the circle count; test the same layer-filter approach
against St George's PDF (which also has real OCGs, including — need to
check — whether it has its own `HOLDOWN` layer, though recall §[missing
symbols] found St George's hold-down symbols aren't rendered in that
PDF at all by any method, so this specific project may not benefit even
with layers present).

## 2026-11-12 (continued) — Tried to extend the HOLDOWN-layer vector method to HDU4/HDU8/HDU11; caught my own wrong interpretation before trusting it

Tried to find the other 3 hold-down shapes among the 439 non-circle
(`'l'`-type) paths on 508's `HOLDOWN` layer. Naive size-rounding first
suggested a clean match (a `4.4×4.4`-ish cluster counted 8 — exactly
HDU4's real count), but redoing it with proper tolerance-based binning
changed that count to 16, and spatial clustering (union-find on path
centers) produced a messy, inconsistent picture: clusters of 3, 12, 16,
19, and 32 raw paths with no clean single "N fragments per symbol"
rule.

**Checked visually before trusting any of it — glad I did.** Rendered a
tight, high-DPI crop directly at the coordinates of one of the
"12-path" clusters: it's a **diagonal hatching pattern** (almost
certainly concrete/footing fill), not a hold-down symbol at all. It
just happens to share the `HOLDOWN` layer name, contaminating the
naive "count every path on this layer" approach for anything that
isn't the clean, isolated circle shape. A second crop near where the
legend-scale outlier circle sits came back blank — my coordinate
conversion for that one was off, not re-derived.

**This doesn't undercut the circle/HDU2 result** (still a real,
layer-confirmed, verified-by-position match, 21 vs 22) — but it does
mean "filter by layer name, cluster by path geometry" does not
straightforwardly extend to the other 3 shapes. The likely reason: 508's
legend uses triangle/diamond/star for HDU4/HDU8/HDU11, and those may be
rendered as PDF Form XObjects (an embedded `Do` operator invoking a
reusable block definition — the natural PDF equivalent of the DWG's
`INSERT` entity for HDU11) rather than raw path operations at all, which
`page.get_drawings()` does not return. Not pursued further this round —
would need a genuinely different technique (inspecting XObject
invocations in the content stream, cross-referenced with OCG
membership), not a continuation of path-clustering.

## 2026-11-12 (continued) — Chased a real scare (wrong coordinate space?), resolved: the 21-vs-22 circle result is visually confirmed, not a fluke

Tried to explain the circle count's 1-off gap by visually spot-checking
individual circle positions — and hit a real scare: tight crops at the
exact reported coordinates of a *confirmed* field circle came back
blank, repeatedly, even after switching from poppler-rendered crops to
fitz's own pixmap (same library as `get_drawings()`, ruling out a
cross-library rotation mismatch — the page does have `rotation == 270`,
which was the first suspect).

**Resolved by marking every one of the 22 circle positions directly on
a full rendered page instead of guessing crop windows.** All 22 land
exactly where real hold-downs should be — scattered sensibly along the
building's actual walls and corners — except **one, clearly isolated in
blank space below-left of the building entirely**, matching the
earlier-identified outlier (different size, far from the main cluster).
That's a strong, direct visual confirmation this is the legend's own
example, not a coordinate-system artifact. The individual tight-crop
blankness was a visibility/precision issue (a 0.72pt stroke-only circle
with no fill is nearly invisible at a narrow zoom unless the crop window
is exactly centered), not a real problem with the underlying coordinate
data.

**Verdict stands, now on firmer ground than before:** 21 real
field-placed circles (confirmed by position, not just count), 1 legend
example (confirmed isolated), vs. the real ground truth of 22. The
1-off gap itself is still unexplained, but the method and the result are
real — this isn't an artifact of a measurement bug, which was the
genuine risk this check was run to rule out.

## 2026-11-12 (continued) — Going deep on 508's vector-layer method: a real PyMuPDF bug discovered, 3 more candidate shapes all turned out to be noise, final honest state

Pushed hard on explaining the circle's 1-off gap and recovering
HDU4/HDU8/HDU11 the same way. Found one real, significant technical bug
and one more self-caught overreach.

**Real discovery: PyMuPDF's `search_for()` and `get_drawings()`/
`get_pixmap()` use different coordinate spaces on a rotated page.**
508's page 3 has `page.rotation == 270` (confirmed: mediabox is
1728×2592 portrait, but the displayed `page.rect` is 2592×1728
landscape). `search_for("FOUNDATION PLAN")` returned a rect 35pt wide ×
230pt tall — impossible for a horizontal title string — proving it
returns coordinates in the raw, *unrotated* content-stream space, while
`get_drawings()`/`get_pixmap()` return the rotated *display* space.
Applying `page.rotation_matrix` fixes it (confirmed: the same title
then lands at a sensible bottom-left position matching every render
seen). **This means every earlier comparison this session between a
`search_for()` position and a `get_drawings()` position, on any page
with non-zero rotation, was comparing two different coordinate spaces.**
Checked which pages this affects: Lawson's pages 28 and 29 (rotation
270 — the WSWH2 text/shape proximity analysis earlier this session used
exactly this pattern) and St George's page 32 (rotation 270) are
affected; LHERT SONG's pages 58/59 (rotation 0) are not.

**Critically, this does NOT affect the shipped WSWH production fix** —
`ocr.py`'s `count_hardware_callouts()` runs on PaddleOCR bounding boxes
from a rendered image, a completely different code path that never
touches `fitz.search_for()` or page rotation at all. The bug is confined
to this session's own diagnostic scripts, not production code.

**With the rotation bug fixed, re-checked where the real legend
actually is (x≈1737, far right side) vs. my earlier assumed "legend
outlier" (x≈291, far left) — they're over 1400pt apart, nowhere near
each other.** The x=291 circle isn't the legend example after all (that
assumption was never checked against the real legend position — an
unverified guess that happened to look plausible). Checked what's
actually at that isolated spot: genuinely blank space, confirmed with a
wide, validated crop. Most likely an orphaned/leftover CAD entity, not a
legend reference. Separately discovered 508's legend icons are
**rasterized images**, same as St George (confirmed via `rawdict` block
type, same check used before) — meaning there's no vector "legend
example" mixed into the field-marker counts at all, for any shape.

**Tried to recover HDU4/HDU8/HDU11 with cleaner, fragment-aware
clustering (distinct from the earlier hatching-contaminated attempt) —
found 3 candidate shape-clusters with clean position counts (4, 4, and
2) that looked promising. Visually verified each at high zoom before
trusting any of them, the same discipline that already caught one
overreach this session. All three turned out to be noise:** one is the
same hatching pattern already found; the other two are dimension-line
and leader-line fragments, not hold-down symbols at all. **None of
HDU4/HDU8/HDU11 were actually recovered this way.**

**Final, honest state of the 508 vector-layer investigation:**
- **Circles (HDU2): the one real, visually-confirmed result.** 22 real
  field-marker-shaped circles found on the `HOLDOWN` layer, 21 of them
  position-confirmed to sit on the real building (the 22nd sits in
  genuinely blank space, likely an orphaned entity — not confirmed as a
  legend reference as previously assumed, since the legend is a raster
  image and isn't where that circle sits either). Against the real
  ground truth of 22, this is either an exact match (22, if the blank-
  space circle is real) or a 1-off undercount (21) — genuinely one of
  the two, not resolved further, but either way far better than any
  vision-counting result this session.
- **HDU4, HDU8, HDU11: not recovered.** Every candidate shape found by
  size/fragment-count clustering turned out, on direct visual check, to
  be hatching or dimension/leader-line art, not real hold-down symbols.
  Whatever shape 508 actually uses for these 3 types was not identified
  this session.

## 2026-11-12 (continued) — One more pass at HDU4/HDU8/HDU11: a promising lead, a second real PyMuPDF bug, and a methodology limit reached

Tried several more signals to isolate the real triangle/diamond/star
symbols from drafting noise:

- **Closed-path filtering**: zero paths on the layer have `closePath`
  set, including the confirmed-real circles — not a usable signal here.
- **Stroke-width filtering** (real symbols should share the circle's
  0.72pt weight, vs. hairline-width noise): found 9 paths at the right
  weight, but visually checked 3 and they're dimension-tick/leader-line
  fragments, not symbols. Weight alone isn't enough to discriminate.
- **Every distinct (shape-kind, item-count) signature on the layer**:
  only 4 exist — the confirmed circles, the already-disproven 6-item
  noise, a 5-item group (the stroke-weight false lead above), and a
  previously-unchecked **3-item, solid-filled** group.
- **The 3-item filled group is a real, promising lead**: 4 positions,
  each paired with an adjacent 6-item filled fragment of similar
  narrow proportions (~2.6-3.7pt × 6.9pt) — a plausible real,
  multi-fragment symbol (e.g. a narrow arrow or triangle), at 4 distinct
  real-looking positions. **Not confirmed** — every attempt to visually
  render this specific pair at tight zoom came back blank.

**Chasing that blank crop found a second real PyMuPDF coordinate bug.**
`get_pixmap(clip=...)` does not reliably use the same coordinate space
as a plain `get_pixmap()` (no clip) on this rotated page — tried
transforming the clip rect through `page.derotation_matrix` (the
natural fix given the `search_for()` bug found earlier), and it still
came back blank. **Then sanity-checked the *method itself* against a
circle already confirmed real via the whole-page marker overlay — that
also failed**, with both the `clip=`-based approach and a full-page-
render-then-PIL-crop approach (the method that worked for the earlier
hatching/noise checks). This means the failure isn't specific to the
triangle candidate; tight, small-window crops of these thin (0.72pt
stroke, ~7pt) shapes are not reliably reproducible with the tooling
used this session, for reasons not fully root-caused.

**Honest stopping point for this sub-thread:** the 3-item/6-item paired
filled shape at 4 positions remains a real, plausible, unconfirmed
candidate for one of HDU4/HDU8/HDU11 (likely HDU11=4, numerically, if
it holds up) — but "plausible and numerically clean" is exactly the
standard that already failed three times earlier in this same
investigation (the hatching, the dimension ticks, the stroke-weight
group), so it is reported as a lead, not a finding. HDU4/HDU8/HDU11
remain genuinely unrecovered this session. Confirming this lead, or
finding the real symbols another way, would need either a working
tight-zoom render method for this specific file (not yet achieved) or a
different verification approach entirely (e.g. checking the real
material order for a second, independent project using this exact firm
and legend convention, the way 508 and George St both had DWG-derived
ground truth available).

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
