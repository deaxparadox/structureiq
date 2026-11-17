---
name: procurement-format
description: "Melvin's actual procurement list format — Ganahl Lumber estimate #618017 for LHERT-SONG (3333 Cabrillo Blvd). This is the gold standard output format the system must produce."
metadata:
  node_type: memory
  type: project
  originSessionId: 2026-06-13
---

## What Melvin Actually Orders

Ganahl Lumber Company Estimate #618017 — LHERT-SONG project (3333 Cabrillo Blvd, LA)
Date: April 16, 2026 | Total: $125,665.15 | Salesperson: Jason Sumpter (562-964-7771)

## Line Item Format

Each line: **Qty | Size | Length | Description/Grade | Board Footage | Price/UM | Amount**

Example:
- `195 | 2x6 | 10ft | #2 & BTR DF S4S | 1,950 BF | $821/M | $1,600.95`
- `13 | — | — | SST: HDU4-SDS2.5 | — | $28.31/E | $368.03`
- `380 | — | — | SST: LUS210 | — | $1.49/E | $566.20`

## Document Structure (Construction Phases)

**Section #1: MATERIAL** — Large structural members (6x10, 6x6, PSL beams, 3x14)
**Section #2: 1ST FLOOR** — Wall framing (2x4, 2x6), floor joists (TJI-210), PSL beams, plywood, Simpson hardware
**Section #3: 2ND FLOOR** — Same categories, 2nd floor quantities, Microlam, TJI-230
**Section #4: CEILING** — Ceiling framing, LSL headers, specialized connectors

## Simpson Hardware on the Real Order (for LHERT-SONG)

All prefixed `SST:` in Ganahl system:
- LUS210: 380+30 = **410 pcs** (2x10 face mount joist hanger)
- HDU4-SDS2.5: 13+14 = **27 pcs** (hold-down)
- HDU8-SDS2.5: 14+5 = **19 pcs** (hold-down)
- HDU11-SDS2.5: **4 pcs**
- HDUE17-SDS4.5: **2 pcs**
- CMSTC16: **2 pcs** (16GA coiled strap)
- CMST12: 5+5 = **10 pcs** (12GA strap)
- CMST14: **2 pcs** (14GA strap)
- CS14: **1 pc** (14GA 100ft coiled strap)
- CS16: **1 pc** (16GA 150ft coiled strap)
- A35: 5 CTN/100 = **500 pcs** (angle)
- LTP4: 4 CTN/200 = **800 pcs** (lateral tie plate)
- DTT2Z: **10 pcs** (deck tension tie)
- HGA10KT: **30 pcs** (hurricane anchor)
- ECCQ64SDS2.5: **4+4 = 8 pcs**
- ECCQ66SDS2.5: **2+6+11 = 19 pcs**
- ECCQ46SDS2.5: **7+2 = 9 pcs**
- ECCQ44SDS2.5: **5 pcs**
- ECCQ7.1-6SDS2.5: **3 pcs**
- LUS28: **200 pcs** (2x8 joist hanger)
- ITS2.06/11.88: **300 pcs** (I-joist hanger 2x11-7/8)
- ITS2.37/11.88: **50 pcs**
- HUC66: **12 pcs** (6x6 face mount)
- HUC612: **5 pcs**
- HU612: **6 pcs**
- HUS412: **9 pcs**
- HGUS412: **8 pcs**
- HGUS5.50/12: **8 pcs**
- HWPH series: multiple (post hangers)
- HHUS410: **2 pcs**
- WSWH18X10, WSWH24X20, WSWH24X10, WSWH12X10: shear wall hardware
- CBSTQ66Z: **1 pc** (6x6 column base standoff)
- SSTB20: **13 pcs** (anchor bolt)
- SSTB28: **11 pcs**
- SB1X30: **4 pcs** (sill bolt)
- CNW5/8: **18 pcs** (cap nut washer)
- LS90: **30 pcs** (angle)
- SET3G22-N: **6 pcs**
- EPC6Z, EPC4Z: post caps
- ST18: **18 pcs** (strap tie)
- HU214: **4 pcs**
- HU610TF: **2 pcs**
- PDPA-287: **2 packs/100** (powder actuated pins)

## Lumber on the Real Order

**Dimensional lumber (by size):**
- 2x4: multiple lengths (8ft, 10ft, 12ft, 14ft, 20ft), standard + borate treated
- 2x6: multiple lengths, standard + borate treated
- 2x8: 10ft, 14ft, 18ft
- 2x10: multiple lengths, standard + borate treated (.15CAC)
- 2x12: 10ft, 20ft
- 3x6: 144ft borate treated
- 3x14: 20ft #2/B DF .15CAC
- 4x4, 4x6, 4x8, 4x10, 4x12: various lengths
- 6x6, 6x8, 6x10, 6x12: #1 & BTR DF

**Engineered lumber:**
- Parallam PSL 2.2E: 3.5x9.5, 5.25x9.5, 5.25x11.875, 5.25x14, 5.25x18, 7x11.875, 7x11.25
- Microlam LVL 2.0E: 1.75x14"
- LSL 1.55E: 1.75x14"
- TJI-210: 11-7/8" at 10ft, 12ft, 16ft, 20ft
- TJI-230: 11-7/8" at 12ft, 14ft, 16ft, 20ft, 21ft

**Plywood/sheathing:**
- 4x8 15/32 CD STR 1 4-PLY 32/16 (TEN) — wall sheathing
- 4x8 23/32 CD T&G PLY 48/24 EXP 1 — subfloor
- 4x8 19/32 plywood sheathing 40/20
- 4x10 15/32 CD STR 1 4-PLY 32/16
- 4x12 15/32 CD STR 1 32/16

**Fasteners/anchors:**
- Foundation bolts: 5/8x14 (100 pcs), 3/4x10 (30 pcs)
- Wedge anchors: 5/8x10 (24 pcs)
- All-thread rods: 1/2", 5/8", 7/8", 1", 1-1/8" (zinc)
- Hex nuts: multiple sizes
- Square washers/bearing plates
- 16d common nails (50 lbs)
- Strip nails: 314x131, 238x148 (21deg, HDG options)
- SDS screws: 1/4x4.5", 1/4x6" mini bulk
- Concrete screws: 1/4x2-1/4"

## Key Gap Analysis

**What our system extracts today vs what the real order has:**

| Item | Our System | Real Order | Gap |
|---|---|---|---|
| Simpson hardware models | ✅ correct models | Same models | Quantities undercount |
| Lumber species/grade | ✅ DF #1/#2, PSL 2.2E | ✅ Same | Need piece counts + lengths |
| TJI I-joists | ❌ not extracted | 300+ pieces | Not in plans' text layer |
| Plywood sheets | ❌ not calculated | 100s of sheets | Needs area calculation |
| Fasteners/nails | ❌ not extracted | Significant cost | From nailing schedule |
| Phase organization | ❌ not structured | By floor | Needs structural phase mapping |
| Pricing | ❌ out of scope | $125k total | Would need Ganahl API |

## What This Means for Phase 2

The procurement list Melvin needs is organized BY FLOOR:
1. Foundation/Material (large members)
2. 1st Floor framing (lumber + hardware)
3. 2nd Floor framing (lumber + hardware)
4. Ceiling/Roof

Our current output is organized by TYPE (hardware, connections, lumber specs) — need to reorganize by phase.

**The critical missing data that determines everything:**
- Piece counts + lengths per lumber size per floor (from framing plan takeoff)
- Plywood sheet counts (from area calculation)
- TJI I-joist lengths and quantities (from framing plans)

## How to Apply This

- When building Phase 2 output, match Ganahl's format: Qty | Size | Length | Grade | Notes
- Organize output by construction phase, not by data type
- Simpson hardware quantities from plans often undercount vs real order — Melvin adds experience-based buffer
- Real orders include fasteners/nails — our system can extract nailing schedule specs but not quantities
