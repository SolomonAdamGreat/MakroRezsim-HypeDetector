from __future__ import annotations

from datetime import date

from macro_regime.classify import classify
from macro_regime.features import classify_event_risk
from macro_regime.models import CalendarEvent, FeatureSnapshot


def _base(**overrides) -> FeatureSnapshot:
    data = dict(
        vix=14.5,
        vix_sma20=15.0,
        vix_5d_pct=-0.04,
        vvix=90.0,
        vix3m=16.0,
        vix_term_ratio=0.90,
        spx_trend=0.7,
        ndx_trend=0.65,
        rut_trend=0.55,
        spx_er=0.48,
        ndx_er=0.45,
        rut_er=0.40,
        spx_5d_pct=0.015,
        spx_20d_pct=0.04,
        breadth_rsp_vs_spy_20d=0.004,
        breadth_iwm_vs_spy_20d=0.006,
        pcr=0.82,
        hy_oas=3.4,
        hy_oas_20d_change=-0.15,
        hyg_vs_lqd_20d=0.01,
        dxy_20d_pct=-0.01,
        gold_20d_pct=-0.005,
        move=82.0,
        event_risk="low",
        event_labels=[],
        days_to_next_high_event=10,
    )
    data.update(overrides)
    return FeatureSnapshot(**data)


def test_risk_on_trend_allows_trading():
    result = classify(_base())
    assert result.regime in {"risk_on_trend", "vol_crush_trend"}
    assert result.risk_environment == "risk_on"
    assert result.trade_worthiness_pct >= 70
    assert result.trade_permission == "full_size"
    assert result.risk_multiplier >= 0.7


def test_panic_stands_down():
    result = classify(
        _base(
            vix=38.0,
            vix_sma20=22.0,
            vix_5d_pct=0.40,
            vvix=145.0,
            vix_term_ratio=1.2,
            spx_trend=-0.8,
            ndx_trend=-0.7,
            rut_trend=-0.75,
            spx_er=0.55,
            spx_5d_pct=-0.07,
            hy_oas=7.2,
            hy_oas_20d_change=1.1,
            hyg_vs_lqd_20d=-0.04,
            pcr=1.35,
            event_risk="high",
        )
    )
    assert result.regime == "panic"
    assert result.risk_environment == "panic"
    assert result.trade_permission == "stand_down"
    assert result.risk_multiplier == 0.0
    assert result.trade_worthiness_pct <= 15


def test_high_vol_chop_reduces_size():
    result = classify(
        _base(
            vix=23.5,
            vix_sma20=21.0,
            vix_5d_pct=0.12,
            vvix=118.0,
            vix_term_ratio=1.02,
            spx_trend=0.05,
            ndx_trend=-0.1,
            rut_trend=0.08,
            spx_er=0.18,
            ndx_er=0.16,
            rut_er=0.19,
            spx_5d_pct=0.002,
            breadth_rsp_vs_spy_20d=-0.01,
            event_risk="high",
            event_labels=["CPI:2026-09-17"],
        )
    )
    assert result.regime == "high_vol_chop"
    assert result.event_risk == "high"
    assert result.trade_permission in {"reduced_size", "defensive_only", "stand_down"}
    assert result.risk_multiplier <= 0.5
    assert result.trade_worthiness_pct < 55


def test_fomc_day_is_high_event_risk():
    events = [
        CalendarEvent(
            date="2026-09-16",
            title="FOMC kamatdöntés",
            country="USD",
            impact="High",
            category="FOMC",
        )
    ]
    risk, labels, days, upcoming = classify_event_risk(events, date(2026, 9, 16))
    assert risk == "high"
    assert any("FOMC" in x for x in labels)
    assert days == 0
    assert upcoming
