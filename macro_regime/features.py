"""Nyers sorozatokból rezsim-feature-ök."""

from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from .models import CalendarEvent, FeatureSnapshot
from .sources import today_et


def build_features(bundle: dict[str, Any], as_of: date | None = None) -> FeatureSnapshot:
    yahoo: dict[str, pd.Series] = bundle.get("yahoo") or {}
    fred: dict[str, pd.Series] = bundle.get("fred") or {}
    events: list[CalendarEvent] = list(bundle.get("events") or [])
    missing: list[str] = list(bundle.get("missing") or [])
    warnings: list[str] = list(bundle.get("warnings") or [])
    as_of = as_of or today_et()

    vix = yahoo.get("vix")
    vvix = yahoo.get("vvix")
    vix3m = yahoo.get("vix3m")
    if vix3m is None:
        vix3m = yahoo.get("vxv")
    spx = yahoo.get("spx")
    ndx = yahoo.get("ndx")
    rut = yahoo.get("rut")
    pcr = yahoo.get("pcr")
    if pcr is None:
        pcr = yahoo.get("pcr_equity")
    tnx = yahoo.get("tnx")
    dxy = yahoo.get("dxy")
    oil = yahoo.get("oil")
    gold = yahoo.get("gold")
    rsp = yahoo.get("rsp")
    spy = yahoo.get("spy")
    iwm = yahoo.get("iwm")
    nyad = yahoo.get("nyad")
    hyg = yahoo.get("hyg")
    lqd = yahoo.get("lqd")

    move = fred.get("move")
    if move is None:
        move = yahoo.get("move_yahoo")
        if move is not None:
            warnings.append("MOVE Yahoo-forrásból, FRED helyett.")
    move_last = last(move)
    move_sma = sma(move, 20)
    if move_last is None:
        proxy_src = tnx if tnx is not None else (fred.get("dgs10"))
        move_last = _move_proxy(proxy_src)
        if move_last is not None:
            warnings.append("MOVE proxy: 10Y hozam 20 napos realizált vol (FRED MOVE nem elérhető).")
    hy_oas = fred.get("hy_oas")
    ig_oas = fred.get("ig_oas")
    dgs2 = fred.get("dgs2")
    dgs10 = fred.get("dgs10")
    t10y2y = fred.get("t10y2y")

    yield_10y = last(dgs10) if dgs10 is not None else last(tnx)
    yield_2y = last(dgs2)
    spread_2s10s = last(t10y2y)
    if spread_2s10s is None and yield_10y is not None and yield_2y is not None:
        spread_2s10s = yield_10y - yield_2y

    event_risk, event_labels, days_to, upcoming = classify_event_risk(events, as_of)

    snapshot = FeatureSnapshot(
        vix=last(vix),
        vix_sma20=sma(vix, 20),
        vix_5d_pct=pct_change(vix, 5),
        vix_percentile_1y=percentile(vix),
        vvix=last(vvix),
        vvix_sma20=sma(vvix, 20),
        vix3m=last(vix3m),
        vix_term_ratio=_ratio(last(vix), last(vix3m)),
        spx_last=last(spx),
        ndx_last=last(ndx),
        rut_last=last(rut),
        spx_trend=trend_score(spx),
        ndx_trend=trend_score(ndx),
        rut_trend=trend_score(rut),
        spx_er=efficiency_ratio(spx, 20),
        ndx_er=efficiency_ratio(ndx, 20),
        rut_er=efficiency_ratio(rut, 20),
        spx_5d_pct=pct_change(spx, 5),
        spx_20d_pct=pct_change(spx, 20),
        spx_rv_20d=realized_vol(spx, 20),
        breadth_rsp_vs_spy_20d=_relative(rsp, spy, 20),
        breadth_iwm_vs_spy_20d=_relative(iwm, spy, 20),
        nyad_vs_sma20_pct=_vs_sma(nyad, 20),
        pcr=last(pcr),
        pcr_sma20=sma(pcr, 20),
        yield_10y=yield_10y,
        yield_10y_20d_change=_diff(dgs10 if dgs10 is not None else tnx, 20),
        yield_2y=yield_2y,
        yield_2s10s=spread_2s10s,
        dxy_20d_pct=pct_change(dxy, 20),
        oil_20d_pct=pct_change(oil, 20),
        gold_20d_pct=pct_change(gold, 20),
        move=move_last,
        move_sma20=move_sma,
        hy_oas=last(hy_oas),
        hy_oas_20d_change=_diff(hy_oas, 20),
        ig_oas=last(ig_oas),
        hyg_vs_lqd_20d=_relative(hyg, lqd, 20),
        event_risk=event_risk,
        event_labels=event_labels,
        days_to_next_high_event=days_to,
        upcoming_events=upcoming,
        missing=missing,
        warnings=warnings,
        as_of_market_date=_latest_market_date(yahoo, fred),
        snapshot=_raw_snapshot(yahoo, fred),
    )
    return snapshot


def classify_event_risk(
    events: list[CalendarEvent],
    as_of: date,
) -> tuple[str, list[str], int | None, list[CalendarEvent]]:
    upcoming = []
    for event in events:
        day = _event_date(event)
        if day is None:
            continue
        if -1 <= (day - as_of).days <= 21:
            upcoming.append(event)
    upcoming.sort(key=lambda e: e.date)
    labels: list[str] = []
    nearest: int | None = None
    high = False
    medium = False
    for event in upcoming:
        day = _event_date(event)
        if day is None:
            continue
        delta = (day - as_of).days
        labels.append(f"{event.category}:{event.date}")
        if delta >= 0:
            nearest = delta if nearest is None else min(nearest, delta)
        elif nearest is None:
            nearest = 0
        if event.category in {"CPI", "CPI_CORE", "PCE", "PCE_CORE", "PPI", "NFP", "FOMC", "UNEMPLOYMENT", "ELECTION"}:
            if -1 <= delta <= 1:
                high = True
            elif 2 <= delta <= 3:
                medium = True
        elif event.category == "Fed" and delta == 0:
            medium = True
    if high:
        risk = "high"
    elif medium:
        risk = "medium"
    else:
        risk = "low"
    unique_labels = list(dict.fromkeys(labels))
    return risk, unique_labels, nearest, upcoming


def last(series: pd.Series | None) -> float | None:
    if series is None:
        return None
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if clean.empty:
        return None
    return float(clean.iloc[-1])


def sma(series: pd.Series | None, window: int) -> float | None:
    if series is None:
        return None
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if len(clean) < window:
        return None
    return float(clean.rolling(window).mean().iloc[-1])


def pct_change(series: pd.Series | None, periods: int) -> float | None:
    if series is None:
        return None
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if len(clean) <= periods:
        return None
    prev = float(clean.iloc[-(periods + 1)])
    if prev == 0:
        return None
    return float(clean.iloc[-1] / prev - 1.0)


def _diff(series: pd.Series | None, periods: int) -> float | None:
    if series is None:
        return None
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if len(clean) <= periods:
        return None
    return float(clean.iloc[-1] - clean.iloc[-(periods + 1)])


def percentile(series: pd.Series | None) -> float | None:
    if series is None:
        return None
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if len(clean) < 20:
        return None
    value = float(clean.iloc[-1])
    return float((clean < value).mean() * 100.0)


def realized_vol(series: pd.Series | None, window: int = 20) -> float | None:
    if series is None:
        return None
    rets = pd.to_numeric(series, errors="coerce").pct_change().dropna()
    if len(rets) < window:
        return None
    return float(rets.tail(window).std(ddof=0) * np.sqrt(252.0) * 100.0)


def efficiency_ratio(series: pd.Series | None, window: int = 20) -> float | None:
    if series is None:
        return None
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if len(clean) < window + 1:
        return None
    chunk = clean.iloc[-(window + 1) :]
    net = abs(float(chunk.iloc[-1] - chunk.iloc[0]))
    traveled = float(chunk.diff().abs().sum())
    if traveled == 0:
        return 0.0
    return float(net / traveled)


def trend_score(series: pd.Series | None) -> float | None:
    if series is None:
        return None
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if len(clean) < 50:
        if len(clean) < 25:
            return None
    sma20 = clean.rolling(20).mean()
    sma50 = clean.rolling(50).mean() if len(clean) >= 50 else sma20
    last_px = float(clean.iloc[-1])
    last_s20 = float(sma20.iloc[-1])
    last_s50 = float(sma50.iloc[-1]) if not pd.isna(sma50.iloc[-1]) else last_s20
    if last_s20 == 0:
        return None
    slope = 0.0
    if len(sma20.dropna()) > 6:
        base = float(sma20.iloc[-6])
        if base:
            slope = float(sma20.iloc[-1] / base - 1.0)
    score = 0.0
    score += 0.45 if last_px > last_s20 else -0.45
    score += 0.30 if last_s20 > last_s50 else -0.30
    score += float(np.clip(slope * 40.0, -0.25, 0.25))
    return float(np.clip(score, -1.0, 1.0))


def _relative(a: pd.Series | None, b: pd.Series | None, periods: int) -> float | None:
    ca = pct_change(a, periods)
    cb = pct_change(b, periods)
    if ca is None or cb is None:
        return None
    return ca - cb


def _vs_sma(series: pd.Series | None, window: int) -> float | None:
    value = last(series)
    mean = sma(series, window)
    if value is None or mean is None or mean == 0:
        return None
    return value / mean - 1.0


def _move_proxy(series: pd.Series | None) -> float | None:
    if series is None:
        return None
    clean = pd.to_numeric(series, errors="coerce").dropna()
    chg = clean.diff().dropna()
    if len(chg) < 10:
        return None
    return float(chg.tail(20).std(ddof=0) * 100.0 * (252.0 ** 0.5))


def _ratio(a: float | None, b: float | None) -> float | None:
    if a is None or b is None or b == 0:
        return None
    return a / b


def _event_date(event: CalendarEvent) -> date | None:
    try:
        return date.fromisoformat(event.date)
    except ValueError:
        return None


def _latest_market_date(
    yahoo: dict[str, pd.Series],
    fred: dict[str, pd.Series],
) -> str | None:
    stamps: list[pd.Timestamp] = []
    for series in list(yahoo.values()) + list(fred.values()):
        if series is None or series.empty:
            continue
        stamps.append(pd.Timestamp(series.index.max()))
    if not stamps:
        return None
    return max(stamps).date().isoformat()


def _raw_snapshot(
    yahoo: dict[str, pd.Series],
    fred: dict[str, pd.Series],
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, series in {**{f"yahoo_{k}": v for k, v in yahoo.items()}, **{f"fred_{k}": v for k, v in fred.items()}}.items():
        out[name] = {
            "last": last(series),
            "as_of": series.index.max().date().isoformat() if series is not None and not series.empty else None,
            "change_5d_pct": pct_change(series, 5),
            "change_20d_pct": pct_change(series, 20),
        }
    return out
