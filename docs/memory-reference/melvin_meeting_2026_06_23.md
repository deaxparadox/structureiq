---
name: melvin-meeting-2026-06-23
description: "FIRST real client feedback (2026-06-23 screen-share). Melvin reviewed a live report and gave a decisive scope pivot: TAKEOFF-ONLY, per-trade apps, drop pricing/labor. Quantities + detail-callout extraction are the core asks."
metadata: 
  node_type: memory
  type: project
  originSessionId: 269643a3-9207-4479-90b5-5a6c2d084434
---

Melvin ran a plan (an ADDITION project, "4380U", adding to an existing house) through the live app and screen-shared feedback. Sentiment **positive**: "so far it's looking good, I like what I see, just needs more detail to polish." This is the validation loop that was missing — supersedes the "unresponsive" assumption in [[client-responsiveness]].

## DECISIVE SCOPE PIVOT (resolves the Path-A/B/C question in [[scope-gap]])
- **This app = TAKEOFF ONLY.** Material list only: concrete, rebar ("rivers"), all hardware, steel, lumber. **Drop pricing AND labor entirely** from this app ("I don't need the price... labor I can figure out later... we can do another app just for that").
- **Per-trade / per-function apps**, not one heavy app. Pricing, labor, schedule = SEPARATE future apps. → The Phase-3 work we built (rate sheet, cost_estimate, labor, equipment) is OUT of scope for this app.
- Output the client wants: a clean **Qty | Size | Length | Description** list (like a lumberyard quote). Praised the existing hardware table ("HD14, quantity — super easy for my sales guy/supplier").

## WHAT'S WORKING (he confirmed) ✅
- Wall stud estimates: ext 2x6 385+10%=423, int 2x4 578+10% — "sounds right".
- Wall sheathing 53 — correct. Roof sheathing — sounds right.
- Plywood table format / hardware table format — likes it.
- It correctly READS/identifies hardware models + connections + where they go.

## WHAT'S WRONG / MISSING (his specific gripes)
1. **Schedule-variant transcription, not hallucination** (RESOLVED 2026-06-25): report listed "HFX 12x10/15/18/21/24"; Melvin: "we don't have 15/18/20/24, only one dimension," hand-counted **14** of one size. **"HFX" = Hardy Frame HFX shear-wall panel** (real Simpson Strong-Tie prefab product, sold by W×H — confirmed via 8603 Rugby sheet list "HARDY FRAME-HFX PANEL DETAILS", HFX1-3). The app transcribed the whole Hardy-Frame size schedule instead of only the size USED — same pattern as the HDU hold-down schedule variants. HFX is legit (do NOT filter). Fix = usage-based counting; the Increment-4 qty-0 drop already removes unused (qty-0) variants. A fresh Rugby run extracted `HFX-18x9 ×13` — plausible, ~Melvin's 14.
2. **No QUANTITIES** — the recurring theme. "It's reading everything, but I need the quantity." Needs qty for: every hardware item (ECCQ, A35, lag screws, EPC/ECCQ caps, HUCQ hangers, hold-downs), beams, rebar, concrete.
3. **Beams/headers entirely missing** — needs all framing-schedule beams/headers/posts with **size + length**: header3=4x10, CV6=4x8, CV2/CV3/CV7/CV8, header4/5, etc.
4. **Rebar quantity missing** — foundation shows #4 top/bottom but no qty.
5. **Total concrete CY missing** — shows only 3.4 CY; needs TOTAL cubic yards for all footings + slab.
6. **Wrong plywood type** — listed "T&G plywood 3/4" that isn't on the plan.
7. **Naming**: put size+length in FRONT (e.g. "2x6x10", "2x6x12"), and hardware dims as width×height clearly — so supplier reads it directly. Trim empty columns/space.

## THE CORE FEATURE HE WANTS — detail-callout extraction
Melvin's manual workflow (showed it in Bluebeam-like software, details highlighted RED when accounted for):
- Every plan has **detail callout markers** (e.g. "detail 8 / S4.1", "detail 7 / S040"). He clicks one → goes to that detail → it specifies the hardware (BC post base, straps ST/833/835, ECCQ, EPC/ECCQ caps, HUCQ hangers, A35, lag bolts "per shear wall schedule", hold-downs, hip/joist hangers).
- He **counts how many times each callout appears** → that = the quantity of that connection's hardware.
- **Ask:** the app should detect EVERY detail callout on the plan, follow it to the detail sheet, extract that detail's hardware, follow secondary refs (e.g. "lag screw per shear wall schedule" → read the shear-wall schedule), and total quantities.
- **KEY INSIGHT:** this reframes the counting problem from "count 410 unlabeled joist hangers" (intractable) to "count discrete LABELED callout markers + read each referenced detail" — far more tractable, and it's how a real estimator does it. This is the most promising path to the quantities he needs.
- **SPIKE VERDICT (2026-06-25, on 8603 Rugby Str — FEASIBLE):** callouts are a uniform circle marker (detail# top / sheet# bottom, e.g. `5/SD1`, `3A/SD1`) with a leader line; on CAD plans they're in the **selectable text layer** with exact counts (SD1×26, SD2×26, SD3×31 — recoverable by regex+proximity, no OCR). Step (a) detect+count = feasible now; (b) resolve→sheet = feasible (callout names the SDx sheet); (c) read detail hardware = needs the detail sheets present. **Blocker = data:** the Rugby file was a partial "FOR REVIEW ONLY" draft missing SD1-SD4 detail sheets → need FULL plan sets incl. detail sheets (his big approved/submittal sets likely have them). Design rules: key on full `detail#+sheet#` pair (numbers restart per sheet); classify marker shape (circle=detail callout, triangle=shearwall, plain=gridline). Build = focused multi-week effort, per-firm validation.
- **SPIKE COMPLETED end-to-end (2026-06-25, on 3611 Locke — a FULL set with detail sheet S4): CHAIN WORKS.** Resolved 2 callouts to their details and read hardware: `1/S4`→ST22 strap/PC post cap/PBS post base/LUS hanger; `2/S4`→5/8" A307 anchor bolts @36"/SDS¼×6 screws/A35 clip+rebar. **Make-or-break step (read hardware from resolved detail) is feasible.**
- **MULTI-MODAL requirement (key):** 8603 Rugby = vector CAD → callouts in TEXT layer (regex). 3611 Locke = raster JPEG drawings inside PDF + HAND-LETTERED details → callouts+hardware are GRAPHICAL, need Vision/OCR on ≥400dpi crops. Engine must do both paths. Hand-lettering → validate model strings vs a Simpson catalog/allowlist (Rule 5), don't trust blind. Distinguish circle (detail ref) vs diamond (enlarged/length ref) markers.
- **NOTE (corrected): the 2026-06-25 limit was the Claude Code usage/session limit** (Opus-1M high context cost in a very long session), **NOT** the project's OpenAI/Gemini API budget. Mitigation = switch to Sonnet + fresh sessions. The project's LLM keys are funded/fine — vision/OCR/pipeline runs are NOT blocked.

## Also wants captured at upload
Square footage; new construction vs remodel vs **addition**; read **elevations** to get correct stud LENGTHS (e.g. a 2x12 wall area → right lengths for 2x4/2x6).

## Action items
- Dev: fix the above, focus app on takeoff only. Needs more input PDFs from Melvin.
- **Melvin to enable billing on his Gemini key + add credit to OpenAI key** (unblocks the quota problem F-5; dev had been self-funding). Melvin agreed.

## UPDATE 2026-06-25 — keys funded + big sample corpus received; timeline asked
- **Gemini key billing ENABLED** (Melvin confirmed). OpenAI credit: not explicitly confirmed.
- Melvin sent a large test corpus (in `~/Downloads/`), unblocking the deeper extraction + ground-truth work:
  - **~10 plan sets (input):** structural-only — `5650 Donna Ave STRUCTURAL PLANS` (3MB), `(DRAFT) 8603 Rugby Dr ... Str Plans` (3MB); full/approved sets — `18168 Kingsport ... Approved Plans` (68MB), `940 DUNES ST_BINDER` (48MB), `26 ... Appleton Submittal Set with pool` (52MB), `CASTLEROCK 3827 PLANS` (96MB); **scanned** — `11819 Lindblade St (approved plans scans)` (33MB); plus `3611 Locke Ave` (13MB), `10.17.25 Saghian` (17MB), `13340 VANOWEN ST-full` (1MB), `8603 Rugby Dr ... SITE ELEV` (elevations, 487kB).
  - **~8 supplier material lists (TARGET output, Ganahl-style):** EST618017 (=LHERT, known [[procurement-format]]), EST625734, EST618573, EST625743, EST625262, EST612414, EST632342, EST637231.
- **Key gap for ground-truth scoring:** the EST numbers don't obviously map to the provided plan addresses → likely NO plan↔order PAIRS except the known LHERT one (whose plan isn't in this batch). Verify; ask Melvin which EST goes with which plan if scoring is needed.
- **Melvin asked: "when can we have the app ready?"** → needs an honest staged answer (usable draft now; trust-polish in days; accurate procurement-grade quantities = weeks of detail-callout R&D).

See docs/analysis-2026-06-20/ — this meeting CONFIRMS F-2 (hallucination), F-9 (quantities = the product), and RESOLVES the scope fork. Related: [[melvin-requirements]], [[procurement-format]], [[scope-gap]], [[no-reproducible-baseline]].
