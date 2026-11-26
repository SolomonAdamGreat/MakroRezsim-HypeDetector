"""Elemzési pipeline: letöltés → feature → rezsim → JSON."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from .branches import SCORE_KEYS
from .classify import classify
from .features import build_features
from .jsonutil import jsonable
from .sources import fetch_all, today_et

ET = ZoneInfo("America/New_York")
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = ROOT / "output"


def run_analysis(output_dir: Path | None = None, output_file: Path | None = None) -> dict[str, Any]:
    from macro_calendar.analyze import analyze_events

    bundle = fetch_all()
    features = build_features(bundle)
    calendar = analyze_events(bundle.get("events") or [], today_et())
    result = classify(features, calendar=calendar)
    generated_at = datetime.now(ET).isoformat()
    payload: dict[str, Any] = {
        "generated_at": generated_at,
        "as_of_market_date": features.as_of_market_date,
        "as_of_session_date": today_et().isoformat(),
        "regime": result.regime,
        "risk_environment": result.risk_environment,
        "volatility_state": result.volatility_state,
        "event_risk": result.event_risk,
        "trade_permission": result.trade_permission,
        "risk_multiplier": result.risk_multiplier,
        "trade_worthiness_pct": result.trade_worthiness_pct,
        "defensive_bias_pct": result.defensive_bias_pct,
        "recommended_stance": result.recommended_stance,
        "summary_hu": result.summary_hu,
        "event_analysis": calendar,
        "branch_scores": {key: result.branches[key] for key in SCORE_KEYS},
        "branches": result.branches,
        "signals": result.signals,
        "upcoming_events": [e.to_dict() for e in features.upcoming_events],
        "market_snapshot": features.snapshot,
        "data_quality": {
            "missing": features.missing,
            "warnings": features.warnings,
        },
    }
    payload = jsonable(payload)
    saved = _write_output(payload, output_dir=output_dir, output_file=output_file)
    payload["output_files"] = saved
    return payload


def _write_output(
    payload: dict[str, Any],
    output_dir: Path | None = None,
    output_file: Path | None = None,
) -> dict[str, str]:
    directory = Path(output_dir) if output_dir else DEFAULT_OUTPUT_DIR
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(ET).strftime("%Y-%m-%d_%H%M%S")
    latest = directory / "latest.json"
    stamped = directory / f"regime_{stamp}.json"
    targets = [latest, stamped]
    if output_file is not None:
        custom = Path(output_file)
        custom.parent.mkdir(parents=True, exist_ok=True)
        targets.append(custom)
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    for path in targets:
        path.write_text(text, encoding="utf-8")
    return {
        "latest": str(latest),
        "stamped": str(stamped),
        **({"custom": str(output_file)} if output_file is not None else {}),
    }
