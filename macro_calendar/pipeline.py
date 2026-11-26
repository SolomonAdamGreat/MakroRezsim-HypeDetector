"""Naptár letöltése és a kockázati JSON kiírása. Piaci árletöltés nélkül fut."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from macro_regime.jsonutil import jsonable
from macro_regime.sources import fetch_calendar, today_et

from .analyze import analyze_events

ET = ZoneInfo("America/New_York")
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = ROOT / "output"


def run_calendar(output_dir: Path | None = None) -> dict[str, Any]:
    bundle = fetch_calendar()
    payload = analyze_events(bundle["events"], today_et())
    payload["generated_at"] = datetime.now(ET).isoformat()
    payload["data_quality"] = {
        "missing": bundle["missing"],
        "warnings": bundle["warnings"],
    }
    payload = jsonable(payload)
    saved = _write(payload, output_dir)
    payload["output_files"] = saved
    return payload


def _write(payload: dict[str, Any], output_dir: Path | None) -> dict[str, str]:
    directory = Path(output_dir) if output_dir else DEFAULT_OUTPUT_DIR
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(ET).strftime("%Y-%m-%d_%H%M%S")
    latest = directory / "calendar_latest.json"
    stamped = directory / f"calendar_{stamp}.json"
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    latest.write_text(text, encoding="utf-8")
    stamped.write_text(text, encoding="utf-8")
    return {"latest": str(latest), "stamped": str(stamped)}
