"""Does foundation.hold_downs (raw extraction) actually survive into
hardware_by_phase (what the reports render), confirmed by running the real
aggregate_results()/redistribute_hw_phases() code, not by reading it?
Run: python check_foundation_holddowns.py <pdf>
"""
import sys

from _run import run_or_load

if __name__ == "__main__":
    result = run_or_load(sys.argv[1])

    hold_downs = result.get("foundation", {}).get("hold_downs", [])
    hw_by_phase_raw = result.get("hardware_by_phase", {})

    print("\n--- foundation.hold_downs (raw) ---")
    print(hold_downs)

    from app.pipeline.hardware import normalise_model, redistribute_hw_phases

    hw_by_phase = redistribute_hw_phases(hw_by_phase_raw)
    all_redistributed_models = {
        (normalise_model(item.get("model", "")).upper(), item.get("qty"))
        for items in hw_by_phase.values()
        for item in items
    }

    print("\n--- hardware_by_phase (post redistribute_hw_phases) ---")
    for phase, items in hw_by_phase.items():
        if items:
            print(f"  {phase}: {items}")

    missing = []
    for hd in hold_downs:
        key = (normalise_model(hd.get("model", "")).upper(), hd.get("qty"))
        if key not in all_redistributed_models:
            missing.append(hd)

    print("\n=== VERDICT ===")
    print(f"hold_downs entries: {len(hold_downs)}, missing from hardware_by_phase: {len(missing)}")
    if missing:
        print("MISSING (confirmed by running real code, not guessed):", missing)
    else:
        print("Every hold_downs model+qty confirmed present in hardware_by_phase -- flow-through verified.")
