# Ground truth: plans vs. real Ganahl orders (Mel's Builders)

Projects: A = 508 Via De La Paz (plans + lumber order + hardware order #602482); B = 2624 St George (plans + EST587878 lumber; BMC = 11 field pick tickets, not a takeoff).
CSVs in this folder; parsed totals match Ganahl footers (A 32,083 BF / 10,328 SF; B 14,073 BF / 7,360 SF).

## Ganahl order conventions
- Sections by level/build sequence (1ST FLOOR / 2ND FLOOR / ROOF / HARDYFRAMES / DETACHED GARAGE...). A floor section = that level's walls + the floor deck above it (joists, subfloor, PSLs carrying the next level).
- Piece lines: QTY SIZE LENGTH(ft). LF lines: QTY blank, LENGTH = total LF ("60% 16'+" random lengths) for plates, PT sill, blocking stock.
- Precut studs: 2x6-116 1/4 = 10' walls, 92 1/4 = 8' walls.
- Panels in SF; 4x10 wall sheets for 10' walls. PSL any whole-foot length; sawn even 8-24'.
- Grades: 2x4 STD&BTR; 2x6+ #2&BTR; #1&BTR for hold-down posts & 6x; PT = BORATE .17 (interior) / .15CAC.
- Hardware either separate estimate or inline (SST models, ECCQ caps, hangers, coil strap, ATR/nuts/washers, nails, consumables).

## Derivation rules (traced)
- Beams/headers: one line per labeled member; length = measured span + 6-12" bearing, round up to stock (19/21 A, 10/11 B traced exactly). Short same-size members gang-cut from one piece.
- Generic HDR openings: header schedule by opening width x wall width (2x6 wall: <=3' 6x4, <=5' 6x6, <=8' 6x8), pooled LF.
- Posts: one full-height #1 post per hold-down, sized by hold-down (4x6 for HDU2/4, 6x6 for HDU8/11).
- Hold-downs/HardyFrames: exact from plan symbols/callouts (vector symbol clustering).
- Wall sheathing: exterior perimeter x wall height (exact on A). Roof: area x slope x ~1.15. Subfloor +15-45%.
- Rafters/joists: extent / spacing + 1, doubled per legend; length = span x slope + overhang -> stock (several exact matches).
- Plates ~3-4 x wall LF; studs ~1/LF of wall (precut ~0.6-0.75/LF + long stock for kings/trimmers); PT sill ~ footing perimeter + interior bearing walls.
- Judgment not in plans: blocking/misc (~7% BF), waste, over-rounding, soffit/trim, consumables.

## Category share of BF (A / B)
rafters 22/37, studs 27/23, plates 10/4, blocking 7/-, floor joists 7/4, ceiling joists 7/12, posts 5/8, headers 4/2, PSL 3/2, sill 2/2. Sheathing = 24% (A) / 34% (B) of all footage.

## Automation difficulty
- Exact read: HardyFrames, labeled beams/headers.
- Symbol count (vector): hold-downs, straps, posts.
- Geometry @ 18 pt/ft (1/4"=1'): beam lengths, openings, perimeter, joist/rafter extents, wall LF (noisy).
- Judgment: blocking, waste, consumables -> learned factors, flagged estimated.
