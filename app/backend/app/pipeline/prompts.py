SYSTEM_PROMPT = (
    "You are a technical document parser for construction drawings. "
    "Extract structured data exactly as shown in the document. "
    "Return valid JSON only — no markdown fences, no explanation, no refusals."
)

_REFUSAL_PHRASES = (
    "i'm unable", "i am unable", "i cannot", "i can't", "unable to extract",
    "unable to provide", "unable to read", "not able to", "can't extract",
    "cannot extract", "cannot read", "cannot provide", "i don't see",
    "i do not see", "no text", "no data", "cannot assist",
)


def is_refusal(content: str) -> bool:
    lower = content.lower()
    return any(p in lower for p in _REFUSAL_PHRASES)


# Primary list/string fields per category — all empty means the model extracted nothing.
_EMPTY_FIELDS: dict[str, list[str]] = {
    "floor_framing":   ["joists", "beams"],
    "roof_framing":    ["rafters"],
    "foundation":      ["footing_types", "hold_downs"],
    "framing_details": ["connections", "hardware"],
    "wall_framing":    ["hardware"],
    "schedules":       ["sheet_list", "lumber_specs", "concrete_specs", "nailing_schedule"],
}


def is_empty_result(result: dict, category: str) -> bool:
    """True when the model returned valid JSON but extracted no useful content.
    Triggers a retry with the simplified RETRY_PROMPTS prompt."""
    fields = _EMPTY_FIELDS.get(category)
    if not fields:
        return False  # unknown category — don't retry
    if not result:
        return True
    return all(not result.get(f) for f in fields)


RETRY_PROMPTS: dict[str, str] = {
    "foundation": """Structural drawing. List footing types with dimensions and rebar, hold-down models, anchor bolts visible. Return JSON:
{"footing_types": [{"type": "", "width_in": 0, "depth_in": 0, "top_rf": "", "bottom_rf": "", "stirrups": "", "linear_feet": 0}], "hold_downs": [{"model": "", "qty": 0}], "anchor_bolts": {"size": "", "spacing_in": 0, "qty": 0}, "concrete_cubic_yards": 0, "notes": []}""",

    "floor_framing": """Structural drawing. List any joist sizes, beam sizes, hardware model numbers visible as annotations, and any hanger model shown in a joist/hanger schedule table. Return JSON:
{"joists": [{"size": "", "spacing_in": 0, "span_ft": 0, "linear_feet": 0, "qty_pieces": 0, "hanger": ""}], "beams": [{"size": "", "span_ft": 0, "linear_feet": 0, "qty_pieces": 0}], "posts": [{"size": "", "height_ft": 0, "qty": 0}], "blocking": {"size": "", "linear_feet": 0}, "sheathing": {"type": "", "thickness": "", "sheets_4x8": 0}, "hardware": [{"model": "", "qty": 0}], "notes": []}""",

    "wall_framing": """Structural drawing. List any stud sizes, sheathing specs, hardware model numbers visible as annotations. Return JSON:
{"exterior_walls": {"linear_feet": 0, "stud_size": "", "stud_spacing_in": 0, "height_ft": 0}, "interior_walls": {"linear_feet": 0, "stud_size": "", "stud_spacing_in": 0, "height_ft": 0}, "headers": [{"size": "", "span_ft": 0, "qty": 0}], "sheathing": {"type": "", "thickness": "", "sheets_4x8": 0}, "hardware": [{"model": "", "qty": 0}], "notes": []}""",

    "roof_framing": """Structural drawing. List any rafter sizes, ridge beam size, hardware model numbers visible as annotations, and any hanger model shown in a joist/hanger schedule table. Return JSON:
{"rafters": [{"size": "", "spacing_in": 0, "span_ft": 0, "linear_feet": 0, "qty_pieces": 0, "hanger": ""}], "ridge_beam": {"size": "", "linear_feet": 0}, "hip_valley": [{"type": "", "size": "", "linear_feet": 0}], "blocking": {"size": "", "linear_feet": 0}, "sheathing": {"type": "", "thickness": "", "sheets_4x8": 0}, "hardware": [{"model": "", "qty": 0}], "notes": []}""",

    "framing_details": """Structural detail sheet. List any connection descriptions and Simpson hardware model numbers visible. Return JSON:
{"connections": [{"description": "", "hardware": "", "lumber_sizes": []}], "hardware": [{"model": "", "description": "", "qty_mentioned": 0}], "special_conditions": [], "notes": []}""",

    "schedules": """Document with schedules or notes. Extract any project name, address, sheet list, lumber specs, concrete specs, nailing schedule visible. Return JSON:
{"project_name": "", "project_address": "", "architect": "", "structural_engineer": "", "total_sqft": 0, "sheet_list": [{"sheet_no": "", "title": ""}], "waste_factors": {}, "lumber_specs": [], "concrete_specs": [], "nailing_schedule": [], "notes": []}""",
}


DIMENSION_PROMPTS: dict[str, str] = {
    "foundation": """Foundation plan drawing. Read dimension annotations and scale callout. Return JSON only:
{"drawing_scale": "", "footing_runs": [{"label": "", "length_ft": 0}], "total_linear_feet": 0, "concrete_cubic_yards": 0, "estimated": true}
If total_linear_feet cannot be read, return 0. Do not refuse — return zeros for unreadable fields.""",

    "floor_framing": """Floor framing plan drawing. Read span dimensions, spacing callouts, scale callout. Return JSON only:
{"drawing_scale": "", "joist_span_ft": 0, "joist_spacing_in": 0, "floor_width_ft": 0, "total_joist_lf": 0, "beam_spans": [{"label": "", "length_ft": 0}], "estimated": true}
If dimensions cannot be read, return 0. Do not refuse — return zeros for unreadable fields.""",

    "wall_framing": """Floor plan or shear wall plan drawing. Read perimeter wall dimensions and scale callout. Return JSON only:
{"drawing_scale": "", "exterior_lf": 0, "interior_lf": 0, "estimated": true}
If dimensions cannot be read, return 0. Do not refuse — return zeros for unreadable fields.""",

    "roof_framing": """Roof framing plan drawing. Read rafter spans, spacing callouts, ridge beam length, scale callout. Return JSON only:
{"drawing_scale": "", "rafter_span_ft": 0, "rafter_spacing_in": 0, "roof_width_ft": 0, "total_rafter_lf": 0, "ridge_lf": 0, "estimated": true}
If dimensions cannot be read, return 0. Do not refuse — return zeros for unreadable fields.""",
}


EXTRACTION_PROMPTS: dict[str, str] = {
    "foundation": """This is a foundation plan or footing detail sheet. Look for a GRADE BEAM SCHEDULE or FOOTING SCHEDULE table on the sheet.

Extract ALL of the following as JSON:
{
  "footing_types": [
    {
      "type": "",
      "width_in": 0,
      "depth_in": 0,
      "top_rf": "",
      "bottom_rf": "",
      "stirrups": "",
      "linear_feet": 0
    }
  ],
  "concrete_cubic_yards": 0,
  "anchor_bolts": {"size": "", "spacing_in": 0, "qty": 0},
  "hold_downs": [{"model": "", "qty": 0}],
  "shearwall_types": [{"type": "", "total_lf": 0}],
  "notes": []
}

For top_rf and bottom_rf: extract the reinforcement string exactly as shown (e.g. "3-#5", "5-#7").
For stirrups: extract spacing (e.g. "#4 @12\" O.C.").
If no schedule table is visible, extract what you can from callouts.

This sheet may also show shear walls, tagged with a small numbered symbol
(often a triangle, e.g. "6", "4", "3", "2" — see legend for its exact
shape). If so, read each segment's type number and its length using the
drawing scale, and report the TOTAL linear feet per type across the whole
sheet in `shearwall_types` (one entry per distinct type number, summed —
do not list individual segments). Leave it empty if no shear-wall type
tags are visible — do not guess.""",

    "floor_framing": """This is a floor framing plan or detail sheet.
Extract ALL of the following as JSON:
{
  "joists": [{"size": "", "spacing_in": 0, "span_ft": 0, "linear_feet": 0, "qty_pieces": 0, "hanger": ""}],
  "beams": [{"size": "", "span_ft": 0, "linear_feet": 0, "qty_pieces": 0}],
  "posts": [{"size": "", "height_ft": 0, "qty": 0}],
  "blocking": {"size": "", "linear_feet": 0},
  "sheathing": {"type": "", "thickness": "", "sheets_4x8": 0},
  "hardware": [{"model": "", "qty": 0}],
  "shearwall_types": [{"type": "", "total_lf": 0}],
  "notes": []
}

For sheathing: read the subfloor sheathing spec if a note states it (e.g.
"FLOOR SHEATHING 3/4\" STRUCT. I PLYWOOD/OSB, SPAN RATING 16/32") --
`type` is the plywood/OSB grade/span-rating text, `thickness` the nominal
thickness (e.g. "3/4\""). `sheets_4x8` is a literal sheet count ONLY if
one is explicitly stated on this sheet (rare) -- leave it 0 otherwise, do
not calculate it yourself. Leave the whole field empty if no sheathing
note is visible.

IMPORTANT: For TJI or engineered I-joists (e.g. 11-7/8" TJI-210 @ 16" O.C., 9-1/2" TJI-230), include them in the joists array with the exact model number as the size field (e.g. size: "11-7/8 TJI-210"). Capture spacing_in and span_ft from callouts or the framing plan.

If a "TYPICAL WOOD JOIST/BEAM, HANGER SCHEDULE" or similar legend table is present (mapping a joist mark like "FJ1" to a hanger model like "LUS"), read the hanger model for each joist mark and set it as the `hanger` field on the matching joists entry. Leave `hanger` empty if no such table is visible — do not guess.

This sheet may also show shear walls, tagged with a small numbered symbol
(often a triangle, e.g. "6", "4", "3", "2" — see legend for its exact
shape). If so, read each segment's type number and its length using the
drawing scale, and report the TOTAL linear feet per type across the whole
sheet in `shearwall_types` (one entry per distinct type number, summed —
do not list individual segments). This sheet's own schedule for what
hardware applies at each type may be on a different sheet (a detail
callout like "SEE 2/S2.44") — that's expected, leave `shearwall_schedule`
out of this response entirely. Leave `shearwall_types` empty if no
shear-wall type tags are visible — do not guess.""",

    "wall_framing": """This is a floor plan or shear wall plan.
Extract ALL of the following as JSON:
{
  "exterior_walls": {"linear_feet": 0, "stud_size": "", "stud_spacing_in": 0, "height_ft": 0},
  "interior_walls": {"linear_feet": 0, "stud_size": "", "stud_spacing_in": 0, "height_ft": 0},
  "headers": [{"size": "", "span_ft": 0, "qty": 0}],
  "sheathing": {"type": "", "thickness": "", "sheets_4x8": 0},
  "hardware": [{"model": "", "qty": 0}],
  "shearwall_types": [{"type": "", "total_lf": 0}],
  "shearwall_schedule": [{"type": "", "transfer_spacing_in": 0, "transfer_hardware": ""}],
  "notes": []
}

If the plan tags shear-wall segments with a small numbered symbol (often a
triangle, e.g. "6", "4", "3", "2"), read each segment's type number and its
length using the drawing scale, and report the TOTAL linear feet per type
across the whole sheet in `shearwall_types` (one entry per distinct type
number, summed — do not list individual segments).

If a "SHEARWALL SCHEDULE" table is present, find its transfer-hardware
column (often labeled "A35, LTP4,6,8 or LTP5" or similar) and read, for
each schedule row, the type number, the on-center spacing in inches shown
in that column, and the hardware model name(s) exactly as printed in the
column header or cell. If a row's transfer column shows "-" or is blank
(no transfer clip required at that wall type), set transfer_spacing_in to
0 and transfer_hardware to "". Leave both arrays empty if this sheet has
neither a type-tagged shear-wall plan nor a Shearwall Schedule table — do
not guess or invent entries.""",

    "roof_framing": """This is a roof framing plan or detail sheet.
Extract ALL of the following as JSON:
{
  "rafters": [{"size": "", "spacing_in": 0, "span_ft": 0, "linear_feet": 0, "qty_pieces": 0, "hanger": ""}],
  "ridge_beam": {"size": "", "linear_feet": 0},
  "hip_valley": [{"type": "", "size": "", "linear_feet": 0}],
  "blocking": {"size": "", "linear_feet": 0},
  "sheathing": {"type": "", "thickness": "", "sheets_4x8": 0},
  "hardware": [{"model": "", "qty": 0}],
  "shearwall_types": [{"type": "", "total_lf": 0}],
  "notes": []
}

If a "TYPICAL WOOD JOIST/BEAM, HANGER SCHEDULE" or similar legend table is present (mapping a rafter mark like "RJ1" to a hanger model like "LUS"), read the hanger model for each rafter mark and set it as the `hanger` field on the matching rafters entry. Leave `hanger` empty if no such table is visible — do not guess.

This sheet may also show shear walls, tagged with a small numbered symbol
(often a triangle, e.g. "6", "4", "3", "2" — see legend for its exact
shape). If so, read each segment's type number and its length using the
drawing scale, and report the TOTAL linear feet per type across the whole
sheet in `shearwall_types` (one entry per distinct type number, summed —
do not list individual segments). Leave it empty if no shear-wall type
tags are visible — do not guess.""",

    "framing_details": """This is a structural framing detail sheet.
Extract ALL of the following as JSON:
{
  "connections": [{"description": "", "hardware": "", "lumber_sizes": []}],
  "hardware": [{"model": "", "description": "", "qty_mentioned": 0}],
  "special_conditions": [],
  "notes": []
}""",

    "schedules": """This is a general notes, schedule, or cover sheet.
Extract ALL of the following as JSON:
{
  "project_name": "",
  "project_address": "",
  "architect": "",
  "structural_engineer": "",
  "total_sqft": 0,
  "sheet_list": [{"sheet_no": "", "title": ""}],
  "waste_factors": {},
  "lumber_specs": [],
  "concrete_specs": [],
  "nailing_schedule": [],
  "notes": []
}

For total_sqft: extract ONLY if the document has an explicitly labeled building area field such as "GROSS FLOOR AREA", "HABITABLE AREA", "TOTAL AREA", "BUILDING AREA", or similar labeled entry with a square footage value. Do NOT extract job numbers, parcel numbers, permit numbers, or any unlabeled number as sqft. If no explicitly labeled area is found, return 0.""",
}

# A dense general-notes "schedules" page bundles many unrelated things (lumber specs,
# concrete specs, nailing schedule, sqft...) into one extraction call -- found 2026-11-04
# that ADDING detailed total_sqft guidance to the shared prompt above measurably
# suppressed lumber_specs/concrete_specs extraction on dense pages that don't even have
# an area table (confirmed directly: the same page scored lumber=23/concrete=41 with the
# plain prompt above, 0/0 with sqft guidance added, regardless of how short that guidance
# was). So the LA-permit-specific total_sqft guidance lives in its OWN prompt variant,
# used only for the one page that actually looks like an area-calculation cover sheet
# (see extract.py::_schedules_prompt_for) -- never mixed into the shared prompt every
# other "schedules" page uses.
SCHEDULES_AREA_TABLE_PROMPT = EXTRACTION_PROMPTS["schedules"].replace(
    'For total_sqft: extract ONLY if the document has an explicitly labeled building area '
    'field such as "GROSS FLOOR AREA", "HABITABLE AREA", "TOTAL AREA", "BUILDING AREA", or '
    'similar labeled entry with a square footage value. Do NOT extract job numbers, parcel '
    'numbers, permit numbers, or any unlabeled number as sqft. If no explicitly labeled area '
    'is found, return 0.',
    'For total_sqft: use a labeled building floor-area table entry (e.g. "GROSS FLOOR AREA", '
    '"BLDG CODE SF", "TOTAL RFA" on an LA permit cover sheet) -- prefer "BLDG CODE SF" if '
    'several appear. Never "LOT AREA" (the parcel), a code-citation sentence merely '
    'mentioning an area threshold (e.g. "...buildings over 200,000 SQ. FT..." is a code '
    'rule, not this project\'s size), or any job/parcel/permit number. If no such labeled '
    'entry exists, return 0.',
)

# Phrases that mean this specific page is an LA-permit "PROJECT DATA" / area-calculation
# cover sheet -- only these pages get SCHEDULES_AREA_TABLE_PROMPT instead of the plain one.
AREA_TABLE_PAGE_PHRASES = ("AREA CALCULATION", "PROJECT DATA", "TOTAL RFA", "BLDG CODE SF")


def schedules_prompt_for(text: str) -> str:
    """Pick the "schedules" prompt variant for one page's text: the detailed
    area-table-aware prompt only for a page that actually looks like an LA-permit
    project-data/area-calculation sheet, the plain prompt for every other schedules page."""
    text_upper = text.upper()
    if any(phrase in text_upper for phrase in AREA_TABLE_PAGE_PHRASES):
        return SCHEDULES_AREA_TABLE_PROMPT
    return EXTRACTION_PROMPTS["schedules"]
