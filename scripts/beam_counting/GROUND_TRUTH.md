# Ground truth for beam/hardware piece-counting research

Branch: `research/beam-piece-counting`. Real counts established by direct,
careful visual inspection of real plan pages (not guessed, not vision-model
output) — the baseline every counting method below gets checked against.

## Lawson Residence (2963 N. Olive Ave, Altadena) — S-1 Foundation Plan, page 28

Rendered at 250 DPI (`/tmp/claude-1000/lawson_pages_hires/p28hi-28.png`),
inspected full-page then zoomed on the ambiguous area
(`/tmp/claude-1000/lawson_pages_hires/fg1_zoom.png`).

**FG-1 beam (4x10, per the Floor Framing Schedule): 2 pieces.**

The plan shows ONE continuous horizontal beam line running through post P1,
labeled "FG-1" on the segment left of P1 and "FG-1" again on the segment
right of P1 — a standard drafting convention (re-label on both sides of an
intermediate support so a reader doesn't have to trace the whole run), not
two unrelated beams. For a lumber takeoff this is read as **2 physical
pieces to order**, not 1: a beam bearing on an intermediate post is a
natural splice point, and each labeled run between supports is one stock
length. This is the real interpretation a lumber-yard estimator would use,
and it's the interpretation this ground truth adopts.

No other FG-1 instances appear anywhere else on this sheet — confirmed by
scanning the complete page, not just the P1 area.

**Known trap:** a careless crop-based count (two separate image crops with
overlapping regions) made this look ambiguous at first — it's only
resolved by viewing the whole sheet coherently and reading the P1 post
detail closely. Any automated counting method tested here needs to handle
"relabeled across a support" without either (a) halving it back to 1
(undercounting) or (b) finding a third phantom instance from crop/tiling
artifacts (overcounting).

**Not used as ground truth (out of scope for this research):** FJ-1/DJ-1
joist instance counts — these are evenly-spaced members already handled by
`estimate_floor_framing()`'s existing geometric fallback (area / spacing),
which is a different, already-solved problem. Counting their *label*
occurrences (≈4-5 distinct bay call-outs on this sheet) would not validate
or invalidate that formula, since the formula doesn't work by counting
labels at all.

## LHERT SONG (3333 Cabrillo Blvd) — real invoiced order, Ganahl EST618017

This is the strongest ground truth available: an actual, line-itemed
lumber-yard invoice (`/home/lap-68/Downloads/EST618017.PDF`), not a
manual drawing read. Beam/post-sized dimensional lumber lines, exact
quantities as invoiced (Section #1 MATERIAL + Section #2 1ST FLOOR):

| Qty | Size | Length | Line |
|---|---|---|---|
| 1 | 6x10 | 10ft | #1 |
| 1 | 6x10 | 18ft | #2 |
| 1 | 6x6 | 12ft | #3 |
| 1 | 6x6 | 08ft | #5 |
| 5 | 3x14 | 20ft | #8 |
| 4 | 4x6 | 12ft | #10 |
| 5 | 4x6 | 08ft | #17 |
| 2 | 4x8 | 12ft | #19 |
| 6 | 4x6 | 12ft | #20 |
| 5 | 4x4 | 12ft | #21 |
| 3 | 6x8 | 10ft | #22 |
| **1** | **4x10** | **14ft** | **#23 — same nominal size as Lawson's FG-1** |
| 2 | 4x12 | 10ft | #24 |
| 13 | 6x6 | 08ft | #25 |
| 1 | 5-1/4x11-7/8 PARALLAM 2.2E | 18ft | #26 |
| 1 | 3-1/2x9-1/2 PARALLAM 2.2E | 14ft | #27 |
| 40 | 4x4 | 10ft | #29 |

**Key observation:** real beam/girder piece counts per distinct
size+length combination are consistently small — mostly 1-6, a few up to
13-40 (likely posts/blocking, not beams proper). This confirms the earlier
hypothesis: beam counting is a small-number-of-distinct-instances problem,
structurally unlike the hardware-counting problem (hundreds of identical
small symbols) that the 06-20 baseline already found vision-unreliable at
55-80x error. A 1-13 count is also forgiving — even an imperfect method
that's off by 1-2 is far less damaging than a hardware count off by 50x.

**Not yet done:** map these exact invoice lines to their corresponding
labeled beam call-outs on the real LHERT SONG structural framing plan
pages, the way I traced Lawson's FG-1 to its P1-post relabeling. That
mapping is what would let a counting method be checked against this real
invoice directly, size-length-by-size-length, rather than just against
Lawson's single hand-derived data point.

## TODO (not yet done)

- [ ] Map EST618017's beam line items to their real LHERT SONG plan pages/
      callouts, to get a page-to-invoice-line ground truth, not just an
      invoice total.
- [ ] Establish ground truth for at least one hardware/connector type
      (hold-downs, straps) on a project with a real material order to
      check against, for the "new angle" (vector-geometry extraction)
      track. EST618017 already has exact real hardware counts too (see
      `procurement_format.md` — e.g. HDU4-SDS2.5: 27pcs, A35: 500pcs) —
      reusable the same way once a page mapping exists.
