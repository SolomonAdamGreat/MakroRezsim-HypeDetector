"""Hype-detektor futása: stocks.txt vagy egy konkrét papír → JSON."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from macro_regime.jsonutil import jsonable

from .fetch import collect_features, load_symbols
from .score import score_hype

ET = ZoneInfo("America/New_York")
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STOCKS = ROOT / "stocks.txt"
DEFAULT_OUTPUT_DIR = ROOT / "output"


def run_hype(
    symbols: list[str] | None = None,
    stocks_file: Path | None = None,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    source = Path(stocks_file) if stocks_file else DEFAULT_STOCKS
    chosen = [symbol.upper() for symbol in symbols] if symbols else load_symbols(source)
    results = []
    for features in collect_features(chosen):
        row = score_hype(features)
        row["warnings"] = list(features.get("warnings") or [])
        results.append(row)
    payload = jsonable(_payload(results, None if symbols else str(source)))
    saved = _write(payload, output_dir)
    payload["output_files"] = saved
    return payload


def _payload(results: list[dict[str, Any]], source: str | None) -> dict[str, Any]:
    ranked = sorted(
        results,
        key=lambda row: row.get("hype_probability_1_5d") or 0,
        reverse=True,
    )
    return {
        "generated_at": datetime.now(ET).isoformat(),
        "source": source,
        "count": len(results),
        "scores": [
            {
                "symbol": row["symbol"],
                "instrument": row["instrument"],
                "hype_forming": row["hype_forming"],
                "hype_probability_1_5d": row["hype_probability_1_5d"],
                "status": row["status"],
            }
            for row in ranked
        ],
        "results": results,
        "method_hu": (
            "A hype itt nyilvános piaci figyelem: szokatlan forgalom, friss Yahoo-hírek "
            "és rövid távú ármozgás. 0 = nincs jele, 1 = a következő 1–5 napra erősen összeáll. "
            "ETF-nél ugyanez a szám téma vagy tőkeáramlás, nem egyedi cég sztorija. "
            "Nincs közösségi tűzfal és nincs történeti kalibráció."
        ),
    }


def _write(payload: dict[str, Any], output_dir: Path | None) -> dict[str, str]:
    directory = Path(output_dir) if output_dir else DEFAULT_OUTPUT_DIR
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(ET).strftime("%Y-%m-%d_%H%M%S")
    latest = directory / "hype_latest.json"
    stamped = directory / f"hype_{stamp}.json"
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    latest.write_text(text, encoding="utf-8")
    stamped.write_text(text, encoding="utf-8")
    return {"latest": str(latest), "stamped": str(stamped)}
