# Resume here — beam/hardware piece-counting research

Paused 2026-11-12 to ship + deploy the concrete fixes this research
turned up (WSWH recognition fix, now on `feature/ganahl-order-list-report`
and cherry-picked from this branch — commit message starts "fix:
recognize Simpson Strong-Wall (WSWH) panels"). Read `FINDINGS.md` in full
before continuing; this is just the "what's next" pointer.

## Where this stands

The original question (reliable beam-piece-counting) is still open and
unresolved. The deeper finding — that even a careful manual recount
couldn't produce a stable ground truth for a real hold-down count this
session (4 vs 5 vs 6 across three methods) — reframes the goal. Re-read
`FINDINGS.md`'s last section before deciding how to continue; it's the
most important thing in this file.

## Concrete next steps, in rough priority order

1. **Run the beam-only prompt (`test_vision_count_v2.py`) 3-5 more times**
   on the same LHERT SONG page to get a real repeatability rate, not just
   2 data points. Right now "completeness isn't reproducible" rests on a
   single pair of runs.
2. **Solve the floor-level invoice-reconciliation problem**: map
   EST618017's beam line items to their real LHERT SONG plan pages by
   floor (1st floor section → 1st floor framing plan, etc.), so invoice
   quantities can actually validate plan-page counts instead of talking
   past each other on floor mismatches.
3. **Decide what "good enough" looks like for the product**, given the
   central finding that exact-count reliability may not be achievable by
   any method tried so far. This is a product/UX conversation, not a
   research task — e.g., is a location-cited draft (like v1/v2's output)
   useful to ship as a human-verified checklist, even without a confirmed
   count?
4. Still open, lower priority: push on the vector-graphics angle further
   (e.g., does a hybrid shape+text-proximity heuristic do any better than
   either signal alone?).

## Branch state

All work is committed. `scripts/beam_counting/` has: `GROUND_TRUTH.md`
(real data points), `FINDINGS.md` (every test run and its result, in
order), `test_vision_count.py` / `test_vision_count_v2.py` (the two prompt
versions tested). `output/` is gitignored (same convention as
`scripts/test_pipeline/output/`).
