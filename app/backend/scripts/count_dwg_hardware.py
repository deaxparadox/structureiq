#!/usr/bin/env python3
"""Count real field-placed holdown markers in a native DWG file.

Requires ODA File Converter + xvfb installed on the host (local/dev tool,
not wired into Docker yet). See docs/hardware-quantity-problem-explained.md.

Usage:
  cd app/backend
  PYTHONPATH=. python scripts/count_dwg_hardware.py /path/to/plans.dwg
"""
import argparse
import json
import sys
from pathlib import Path

_backend_dir = Path(__file__).resolve().parent.parent
if str(_backend_dir) not in sys.path:
    sys.path.insert(0, str(_backend_dir))

from app.pipeline.cad_dwg import analyze_dwg_holdowns


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("dwg", help="Path to a native DWG file")
    args = parser.parse_args()

    dwg_path = Path(args.dwg)
    if not dwg_path.exists():
        print(f"ERROR: DWG not found: {dwg_path}", file=sys.stderr)
        sys.exit(1)

    work_dir = Path(__file__).parent / "output" / "dwg"
    result = analyze_dwg_holdowns(dwg_path, work_dir)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
