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
