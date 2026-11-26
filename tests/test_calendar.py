"""Makronaptár: közelség, meglepetés, és a hatás az ágakra."""

from __future__ import annotations

from datetime import date

from macro_calendar.analyze import analyze_events
from macro_regime.branches import score_branches
from macro_regime.classify import classify
from macro_regime.models import CalendarEvent

from test_classify import _base


def _event(day: str, category: str, title: str, **kwargs) -> CalendarEvent:
    fields = dict(
        date=day,
        title=title,
        country="USD",
        impact="High",
        category=category,
        source="test",
    )
    fields.update(kwargs)
    return CalendarEvent(**fields)


def test_fomc_tomorrow_is_high_pre_event_risk():
    payload = analyze_events(
        [_event("2026-12-09", "FOMC", "FOMC kamatdöntés")],
        date(2026, 12, 8),
    )
    assert payload["phase"] == "before"
    assert payload["pre_event_risk"] >= 0.80
    assert payload["directional_bias"] <= -0.80
    assert payload["surprise_label"] is None


def test_fomc_outside_the_window_has_no_risk():
    payload = analyze_events(
        [_event("2026-12-09", "FOMC", "FOMC kamatdöntés")],
        date(2026, 11, 23),
    )
    assert payload["pre_event_risk"] == 0.0
    assert payload["phase"] == "clear"


def test_cool_cpi_after_the_print_supports_a_bounce():
    payload = analyze_events(
        [_event("2026-11-22", "CPI", "CPI m/m", forecast="0.3%", actual="0.2%")],
        date(2026, 11, 23),
    )
    assert payload["phase"] == "after"
    assert payload["surprise_label"] == "favorable"
    assert payload["directional_bias"] > 0
    assert payload["pre_event_risk"] < 0.30


def test_hot_cpi_does_not_support_a_bounce():
    payload = analyze_events(
        [_event("2026-11-22", "CPI", "CPI m/m", forecast="0.3%", actual="0.5%")],
        date(2026, 11, 23),
    )
    assert payload["surprise_label"] == "adverse"
    assert payload["directional_bias"] < 0


def test_inline_print_is_a_smaller_bounce():
    payload = analyze_events(
        [_event("2026-11-23", "CPI", "CPI m/m", forecast="0.3%", actual="0.3%")],
        date(2026, 11, 23),
    )
    assert payload["surprise_label"] == "inline"
    assert payload["directional_bias"] > 0


def test_fed_speech_stays_a_small_risk():
    payload = analyze_events(
        [_event("2026-11-23", "Fed", "FOMC Member Williams Speaks", impact="Low")],
        date(2026, 11, 23),
    )
    assert payload["pre_event_risk"] <= 0.20
    assert payload["directional_bias"] > -0.25


def test_nearby_fomc_cuts_equity_buys_and_raises_waiting():
    features = _base()
    result = classify(features)
    base = result.branches
    calendar = analyze_events(
        [_event("2026-11-24", "FOMC", "FOMC kamatdöntés")],
        date(2026, 11, 23),
    )
    tilted = score_branches(
        features,
        regime=result.regime,
        structure=result.signals["structure"],
        vol_phase=result.signals["vol_phase"],
        trade_worthiness_pct=result.trade_worthiness_pct,
        risk_environment=result.risk_environment,
        calendar=calendar,
    )
    assert tilted["buy_equity"] < base["buy_equity"]
    assert tilted["wait"] > base["wait"]
    assert tilted["do_nothing"] >= 0.75
    assert tilted["short_hedge"] < base["short_hedge"] + 0.20
    assert tilted["calendar_effect"]["applied"] is True
