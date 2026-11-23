#!/usr/bin/env python3
"""Piaci / makro rezsim réteg elemző.

Letölti a VIX, breadth, yield, credit, naptár stb. adatokat, megállapítja
a rezsimet, és JSON-be menti a kimenetet.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from macro_regime.pipeline import run_analysis


def _print_branches(branches: dict) -> None:
    labels = branches.get("labels_hu") or {}
    print("Ágak (0 = nem erre, 1 = erre kell menni):")
    for key in ("wait", "defensive_long", "short_hedge", "do_nothing"):
        label = labels.get(key, key)
        value = branches.get(key)
        if isinstance(value, (int, float)):
            print(f"  {label}: {value:.2f}")
    primary = branches.get("primary_hu") or branches.get("primary") or "n/a"
    print(f"Elsődleges: {primary}")
    sleeves = branches.get("sleeves") or {}
    sleeve_labels = branches.get("sleeve_labels_hu") or {}
    if sleeves:
        parts = [
            f"{sleeve_labels.get(key, key)} {score:.2f}"
            for key, score in sleeves.items()
            if isinstance(score, (int, float))
        ]
        print("  Defenzív sleeve-ek: " + ", ".join(parts))
    reason = branches.get("primary_reason_hu")
    if reason:
        print(reason)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="Makro rezsim elemző")
    parser.add_argument("--output-dir", default=None, help="Kimeneti mappa (alap: output/)")
    parser.add_argument("--output", default=None, help="További konkrét JSON fájl")
    args = parser.parse_args()

    payload = run_analysis(
        output_dir=Path(args.output_dir) if args.output_dir else None,
        output_file=Path(args.output) if args.output else None,
    )
    core = {
        "regime": payload["regime"],
        "risk_environment": payload["risk_environment"],
        "volatility_state": payload["volatility_state"],
        "event_risk": payload["event_risk"],
        "trade_permission": payload["trade_permission"],
        "risk_multiplier": payload["risk_multiplier"],
        "trade_worthiness_pct": payload["trade_worthiness_pct"],
        "defensive_bias_pct": payload["defensive_bias_pct"],
        "recommended_stance": payload["recommended_stance"],
    }
    print(json.dumps(core, ensure_ascii=False, indent=2))
    print()
    print(payload["summary_hu"])
    print()
    _print_branches(payload.get("branches") or {})
    print()
    files = payload.get("output_files") or {}
    print("Mentve:")
    for key, path in files.items():
        print(f"  {key}: {path}")
    missing = (payload.get("data_quality") or {}).get("missing") or []
    if missing:
        print()
        print("Hiányzó források:", ", ".join(missing))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
