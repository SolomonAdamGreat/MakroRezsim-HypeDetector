"""Adatmodellek a makro rezsim elemzőhöz."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class CalendarEvent:
    date: str
    title: str
    country: str
    impact: str
    category: str
    forecast: str | None = None
    previous: str | None = None
    actual: str | None = None
    time_et: str | None = None
    source: str = "calendar"

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date,
            "title": self.title,
            "country": self.country,
            "impact": self.impact,
            "category": self.category,
            "forecast": self.forecast,
            "previous": self.previous,
            "actual": self.actual,
            "time_et": self.time_et,
            "source": self.source,
        }


@dataclass
class FeatureSnapshot:
    vix: float | None = None
    vix_sma20: float | None = None
    vix_5d_pct: float | None = None
    vix_percentile_1y: float | None = None
    vvix: float | None = None
    vvix_sma20: float | None = None
    vix3m: float | None = None
    vix_term_ratio: float | None = None
    spx_last: float | None = None
    ndx_last: float | None = None
    rut_last: float | None = None
    spx_trend: float | None = None
    ndx_trend: float | None = None
    rut_trend: float | None = None
    spx_er: float | None = None
    ndx_er: float | None = None
    rut_er: float | None = None
    spx_5d_pct: float | None = None
    spx_20d_pct: float | None = None
    spx_rv_20d: float | None = None
    breadth_rsp_vs_spy_20d: float | None = None
    breadth_iwm_vs_spy_20d: float | None = None
    nyad_vs_sma20_pct: float | None = None
    pcr: float | None = None
    pcr_sma20: float | None = None
    yield_10y: float | None = None
    yield_10y_20d_change: float | None = None
    yield_2y: float | None = None
    yield_2s10s: float | None = None
    dxy_20d_pct: float | None = None
    oil_20d_pct: float | None = None
    gold_20d_pct: float | None = None
    move: float | None = None
    move_sma20: float | None = None
    hy_oas: float | None = None
    hy_oas_20d_change: float | None = None
    ig_oas: float | None = None
    hyg_vs_lqd_20d: float | None = None
    event_risk: str = "low"
    event_labels: list[str] = field(default_factory=list)
    days_to_next_high_event: int | None = None
    upcoming_events: list[CalendarEvent] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    as_of_market_date: str | None = None
    snapshot: dict[str, Any] = field(default_factory=dict)


@dataclass
class RegimeResult:
    regime: str
    risk_environment: str
    volatility_state: str
    event_risk: str
    trade_permission: str
    risk_multiplier: float
    trade_worthiness_pct: int
    defensive_bias_pct: int
    recommended_stance: str
    summary_hu: str
    signals: dict[str, Any] = field(default_factory=dict)
    branches: dict[str, Any] = field(default_factory=dict)
