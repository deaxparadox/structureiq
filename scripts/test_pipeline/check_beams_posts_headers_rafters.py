"""Does real extraction (Gemini/OpenAI vision calls on real plan pages)
capture beam/post/header/rafter data at all, or is it always empty?
Run: python check_beams_posts_headers_rafters.py <pdf>
"""
import json
import sys

from _run import run_or_load

if __name__ == "__main__":
    result = run_or_load(sys.argv[1])

    beams = result.get("floor_framing", {}).get("beams", [])
    posts = result.get("floor_framing", {}).get("posts", [])
    headers = result.get("wall_framing", {}).get("headers", [])
    rafters = result.get("roof_framing", {}).get("rafters", [])

    for name, items in [("floor_framing.beams", beams), ("floor_framing.posts", posts),
                         ("wall_framing.headers", headers), ("roof_framing.rafters", rafters)]:
        print(f"\n--- {name} ({len(items)} entries) ---")
        print(json.dumps(items[:5], indent=1))

    # Compare field shape against the working joists/studs patterns.
    joists = result.get("floor_framing", {}).get("joists", [])
    studs = result.get("wall_framing", {}).get("exterior_walls", {})
    print("\n--- reference: floor_framing.joists (working pattern) ---")
    print(json.dumps(joists[:2], indent=1))
    print("\n--- reference: wall_framing.exterior_walls (working pattern) ---")
    print(json.dumps(studs, indent=1))

    print("\n=== VERDICT ===")
    for name, items in [("beams", beams), ("posts", posts), ("headers", headers), ("rafters", rafters)]:
        non_empty = [i for i in items if isinstance(i, dict) and i.get("size")]
        print(f"{name}: {len(items)} raw entries, {len(non_empty)} with a real size -- "
              f"{'extracted, just unused by quantities.py' if non_empty else 'empty / never extracted'}")
