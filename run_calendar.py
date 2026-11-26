#!/usr/bin/env python3
"""Makronaptár önálló futása. Nem tölti le a teljes piaci rezsimet."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from macro_calendar.pipeline import run_calendar


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

    payload = run_calendar()
    core = {
        "as_of": payload["as_of"],
        "pre_event_risk": payload["pre_event_risk"],
        "directional_bias": payload["directional_bias"],
        "phase": payload["phase"],
        "phase_hu": payload["phase_hu"],
        "surprise_label": payload["surprise_label"],
        "dominant_event": payload["dominant_event"],
    }
    print(json.dumps(core, ensure_ascii=False, indent=2))
    print()
    print(payload["summary_hu"])
    print()
    files = payload.get("output_files") or {}
    print("Mentve:")
    for key, path in files.items():
        print(f"  {key}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
