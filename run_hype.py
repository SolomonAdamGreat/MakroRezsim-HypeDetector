#!/usr/bin/env python3
"""Hype-detektor önálló futása.

Példák:
  python run_hype.py
  python run_hype.py NVDA TSLA
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hype_detector.pipeline import run_hype


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="Hype-detektor")
    parser.add_argument("symbols", nargs="*", help="Ha üres, a stocks.txt listája fut")
    parser.add_argument("--stocks", default=None, help="Részvénylista, alap: stocks.txt")
    args = parser.parse_args()
    payload = run_hype(
        symbols=args.symbols or None,
        stocks_file=Path(args.stocks) if args.stocks else None,
    )
    print(json.dumps(payload["scores"], ensure_ascii=False, indent=2))
    print()
    for row in payload["results"]:
        print(
            f"{row['symbol']:6} {row['instrument_hu']:10} "
            f"kialakuló {row['hype_forming']:.2f}  "
            f"1-5 nap {row['hype_probability_1_5d']:.2f}  "
            f"{row['status_hu']}"
        )
    print()
    print(payload["method_hu"])
    print()
    files = payload.get("output_files") or {}
    print("Mentve:")
    for key, path in files.items():
        print(f"  {key}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
