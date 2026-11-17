---
name: client-responsiveness
description: Melvin (client) is unresponsive and has not tested the app; developer funds all API usage with own keys. Feedback loop is effectively broken — do not block work on his input.
metadata: 
  node_type: memory
  type: project
  originSessionId: 269643a3-9207-4479-90b5-5a6c2d084434
  modified: 2026-11-06T04:29:49.907Z
---

**UPDATE 2026-06-23: Melvin engaged — first real feedback via screen-share. See [[melvin-meeting-2026-06-23]].** He tested a plan, gave a decisive scope pivot (takeoff-only, per-trade apps, drop pricing/labor), and agreed to enable billing on his Gemini key + add OpenAI credit. The feedback loop is now OPEN — re-engage him with concrete output for validation. The "unresponsive" framing below applied up to 2026-06-20.

Melvin Guzman (the client) responded rarely and **had not tested the app** as of 2026-06-20. The developer (user, rahul@daden.dev) was building and running the pipeline entirely on **his own OpenAI/Gemini API keys**, paying the cost personally (Melvin agreed 2026-06-23 to fund his own keys going forward).

**Why this matters:** Every "NEEDS MELVIN" item in [[pipeline_state]] / TODO.md (hardware count accuracy, unknown codes AB123 etc., Woodlane LF validation, construction-schedule production rates) is effectively **blocked indefinitely** — he won't validate them. The "get Melvin to test it" strategy is not actionable.

**How to apply:**
- Don't defer decisions to Melvin. Make sensible construction-standard defaults, document the assumption, ship.
- API cost is the *developer's own money* now — favor pipeline cost-efficiency (avoid redundant Vision calls / double PDF renders) over marginal accuracy.
- Be cautious about sinking large effort into the hardest unvalidated work (full quantity takeoff, geometry counting) — no one has confirmed it's wanted. Stabilize over expand.
- See [[melvin_requirements]] for the 10-point ask and [[scope_gap]] for what's realistically achievable.

**Communication-pattern note (2026-08-20):** Melvin is actively testing the live app in parallel with
dev work, not just waiting for a finished feature. A casual status update like "I'll get started on
the spacing-based estimate" was read by him as "the whole app is being restarted from scratch" —
he pushed back same day ("are you telling me you need to start all over again?"). **How to apply:**
when messaging him about starting new work, be explicit that the existing app/pipeline is untouched
and the new work is additive on top of it — don't rely on him inferring that from context, since he's
actively using what's already there and a restart-sounding message reads as a real risk to him, not
just imprecise phrasing.

**UPDATE 2026-11-04: Sent Melvin the new DWG+combined-upload feature announcement (with
account/invite-code instructions) on 2026-11-03; he tested same evening and replied "is missing a
lot of information" — no specifics given. Before re-asking him blindly, checked memory first
([[melvin_requirements]], [[scope_gap]], [[melvin_meeting_2026_06_23]]) and found this is very
likely one of several OLD, still-open gaps from his original 2026-06-23 scope meeting that were
never marked fixed — not a new bug from this week's DWG/combined-upload deploy (which was verified
working, exact match, both locally and on the live VPS, same day): quantities/qty columns
(hardware/lumber/beams) still falling back to `estimated: true` generic sqft defaults in some
cases, rebar LF and total concrete CY often 0, plywood-type accuracy, and the size+length-first
output formatting he asked for — none of these were ever confirmed resolved after 06-23. Replied to
him referencing this directly (named the likely cause, asked which file(s) he uploaded, which
project/screenshot, and to confirm if it's the quantities gap) instead of a generic "what's
missing" ask. Reply sent 2026-11-04 morning; his answer is still pending.
**How to apply:** when a client reports something vague as missing/broken, check project memory for
his own prior explicit asks FIRST — a fast, evidence-grounded guess beats a generic open-ended
question, and avoids re-litigating gaps that are already tracked and understood.

**UPDATE 2026-11-04 (same day, part 2): root-caused and fixed the real bug** — pulled Melvin's
actual project's `raw_json` directly from the production DB instead of guessing further, which
showed exactly what was thin (`quantities.hardware: []`, `foundation.hold_downs: []`, etc.) and why:
`project.total_sqft` was `0` because his real PDF is an LA DBS permit set whose cover sheet uses
LA-specific terminology (`BLDG CODE SF`, `TOTAL RFA`) our extraction never recognized, AND — the
real bug — that whole cover-sheet page was being classified `"skip"` by Vision and never reached
extraction at all, because a pre-existing recovery mechanism meant to catch exactly this case had a
real logic bug (its own comment said it should catch `"skip"`-mislabeled cover sheets; the code
never actually included `"skip"` in its trigger condition). Fixed both, validated via 4 real-API
runs against his actual file (`total_sqft` now `2927`, correctly beating 3 other competing figures
on the same table), 6 new regression tests, 162 passed, committed `1d5e793`, pushed.
See [[pipeline_state]] / `docs/pipeline-findings.md`
§18 for the full technical writeup, including a real regression caught mid-fix (a looser prompt
wording extracted `200000` from an unrelated code-citation sentence — fixed before landing).

**UPDATE 2026-11-04 (same day, part 3): deploying part 2's fix caused a SECOND, bigger
regression.** Spot-checked the redeployed result against Melvin's original run and found
`lumber_specs`/`concrete_specs` had dropped from 23/43 items to 0/0. First assumed GPT-4o
non-determinism (temperature=0 isn't perfectly reproducible) — **wrong, verified by direct A/B
testing**: same real page text, old prompt vs new prompt, repeated 3x each, fully reproducible —
the total_sqft/BLDG-CODE-SF guidance added in part 2, even trimmed short, measurably suppressed
extraction on a different, unrelated 24,812-character general-notes page sharing the same
"schedules" prompt. Real fix: split into two prompt variants
(`prompts.py::schedules_prompt_for`) — the plain prompt stays untouched for every page; a new
`SCHEDULES_AREA_TABLE_PROMPT` (with the area-table guidance) is used only for a page whose own
text actually looks like the LA-permit cover sheet. Re-validated twice end-to-end:
`total_sqft` stable at `2927`, lumber/concrete/nailing reliably non-zero again (23/42/26 then
31/68/43 — normal count variance, not the systematic 0/0 the bloated prompt caused). Also added
a bounded safety-net retry in `extract.py` for genuine remaining call-to-call variance (separate
from, not a fix for, the regression above). 10 new tests, 172 passed, committed `0993dfe`, pushed.
Deployed to the VPS with this correction and re-verified in production (`total_sqft: 2927`,
`lumber_specs: 23`, `concrete_specs: 42`, `nailing_schedule: 27` on his actual project row).
Reply sent to Melvin 2026-11-04 telling him the fix is live and his existing project
("6033 W 74TH FULL SET") was refreshed in place — no re-upload needed. **Waiting on his
response/confirmation that it looks right now.**
**How to apply, generally:** a prompt fix scoped to one field can regress unrelated fields on
other pages sharing the same prompt — before calling a Vision/extraction prompt change done,
re-check sibling fields on other real pages of that same category, not just the page/field the
original bug was on.

**UPDATE 2026-11-05: Melvin answered the 3 diagnostic questions + raised 2 new items.**
His answers ("1) pdf 2) new one 3) both") turned out to reference the OLD pre-fix cached
report (dated Nov 3) for the 6033 W 74th project — not new evidence, already covered by the
2026-11-04 fix above. He separately: (1) hit an "invalid token" error viewing a new
project's results — diagnosed as a real, high-frequency UX bug (8h JWT expiry, frontend
never handles a 401, dead-ends every user once per ~8h of inactivity); (2) uploaded a new
project (`13750 Fenton - SHRA - REV0`, 74 pages) that got stuck forever — root-caused and
fixed, see [[pipeline_state]] UPDATE 2026-11-05 / `docs/pipeline-findings.md` §19; (3) sent
`EST653238.PDF` saying our report "has a lot of information I don't need" and that's the
format he wants — a real Ganahl-lumber-order-style list (by Level/Section,
QTY/SIZE/LENGTH/DESCRIPTION/FOOTAGE, board/sq-footage totals), matching the gold-standard
format already noted in [[procurement_format]]. This is a scope/design decision, not a bug
— not started, needs explicit direction before touching the report template (schema-cascade
risk: template + frontend results page change together per project rule).
**How to apply:** the invalid-token fix and the stuck-job fix are both ready to deploy;
the output-format ask is a separate, bigger conversation — don't conflate "ready to ship"
bug fixes with the open-ended format redesign when reporting status.

**UPDATE 2026-11-06: reply sent to Melvin** covering (1) invalid-token fix live, (2) Fenton
project unstuck + reprocessed, viewable now, (3) flagged that Fenton's PDF appears to be
missing the structural general-notes sheet (lumber grading/concrete specs/nailing schedule)
and asked him to send it if he has it separately. Deliberately did NOT mention the
output-format redesign ask in this reply — that stays a separate conversation to scope with
the dev first. **As of 2026-11-06, Melvin has not yet responded** to this reply. Nothing
further to do until he does, except the still-unscoped output-format conversation (dev's
call, not blocked on Melvin).
