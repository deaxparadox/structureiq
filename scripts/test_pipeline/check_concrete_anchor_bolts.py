"""Does the real pipeline ever populate foundation.concrete_cubic_yards /
anchor_bolts on a real PDF? Run: python check_concrete_anchor_bolts.py <pdf>
"""
import sys

from _run import run_or_load

if __name__ == "__main__":
    result = run_or_load(sys.argv[1])
    f = result.get("foundation", {})
    print("\n--- foundation ---")
    print("concrete_cubic_yards:", f.get("concrete_cubic_yards"))
    print("anchor_bolts:", f.get("anchor_bolts"))
    print("total_lf:", f.get("total_lf"))
    print("footing_types count:", len(f.get("footing_types", [])))

    qty_concrete = result.get("quantities", {}).get("concrete")
    print("\n--- quantities['concrete'] ---")
    print(qty_concrete)

    print("\n=== VERDICT ===")
    print("concrete came through:", bool(f.get("concrete_cubic_yards")))
    print("anchor_bolts came through:", bool((f.get("anchor_bolts") or {}).get("qty")))
    print("quantities['concrete'] populated:", qty_concrete is not None)
