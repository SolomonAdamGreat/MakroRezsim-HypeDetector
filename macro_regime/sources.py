"""Piaci és makro adatok letöltése (Yahoo, FRED, gazdasági naptár)."""

from __future__ import annotations

import io
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd
import requests
import yfinance as yf

from .config import (
    CALENDAR_URLS,
    CBOE_PCR_URLS,
    FOMC_DECISION_DATES,
    FOMC_SEP_DATES,
    FRED_CSV_URL,
    FRED_SERIES,
    HIGH_EVENT_PATTERNS,
    HTTP_HEADERS,
    USD_COUNTRIES,
    YAHOO_INTERVAL,
    YAHOO_PERIOD,
    YAHOO_TICKERS,
)
from .models import CalendarEvent

ET = ZoneInfo("America/New_York")


def today_et() -> date:
    return datetime.now(ET).date()


def fetch_calendar() -> dict[str, Any]:
    """Csak a gazdasági naptár. A teljes piaci letöltés nélkül is lefuttatható."""
    return _fetch_calendar()


def fetch_all() -> dict[str, Any]:
    with ThreadPoolExecutor(max_workers=5) as pool:
        yahoo_f = pool.submit(_fetch_yahoo)
        fred_f = pool.submit(_fetch_fred)
        cal_f = pool.submit(_fetch_calendar)
        pcr_f = pool.submit(_fetch_cboe_pcr)
        yahoo = yahoo_f.result()
        fred = fred_f.result()
        calendar = cal_f.result()
        pcr = pcr_f.result()
    series = yahoo["series"]
    if "pcr" not in series and pcr["series"] is not None:
        series["pcr"] = pcr["series"]
    return {
        "yahoo": series,
        "fred": fred["series"],
        "events": calendar["events"],
        "warnings": yahoo["warnings"] + fred["warnings"] + calendar["warnings"] + pcr["warnings"],
        "missing": yahoo["missing"] + fred["missing"] + calendar["missing"] + pcr["missing"],
    }


def _fetch_yahoo() -> dict[str, Any]:
    warnings: list[str] = []
    missing: list[str] = []
    series: dict[str, pd.Series] = {}
    tickers = list(dict.fromkeys(YAHOO_TICKERS.values()))
    raw = None
    try:
        raw = yf.download(
            tickers=tickers,
            period=YAHOO_PERIOD,
            interval=YAHOO_INTERVAL,
            auto_adjust=True,
            progress=False,
            threads=True,
            group_by="ticker",
        )
    except Exception as exc:
        warnings.append(f"Yahoo kötegelt letöltés sikertelen: {exc}")

    for name, ticker in YAHOO_TICKERS.items():
        close = _extract_close(raw, ticker) if raw is not None else None
        if (close is None or close.empty) and raw is None:
            close = _download_one(ticker)
        if close is None or close.empty:
            missing.append(f"yahoo:{name} ({ticker})")
            continue
        series[name] = close

    if "vix3m" not in series and "vxv" in series:
        series["vix3m"] = series["vxv"]
    return {"series": series, "warnings": warnings, "missing": missing}


def _download_one(ticker: str) -> pd.Series | None:
    try:
        df = yf.download(
            ticker,
            period=YAHOO_PERIOD,
            interval=YAHOO_INTERVAL,
            auto_adjust=True,
            progress=False,
            threads=False,
        )
    except Exception:
        return None
    return _extract_close(df, ticker)


def _extract_close(df: pd.DataFrame | None, ticker: str) -> pd.Series | None:
    if df is None or getattr(df, "empty", True):
        return None
    close: pd.Series | None = None
    cols = df.columns
    if isinstance(cols, pd.MultiIndex):
        level0 = [str(x) for x in cols.get_level_values(0)]
        level1 = [str(x) for x in cols.get_level_values(1)]
        if ticker in level0:
            sub = df[ticker]
            close = _pick_close_column(sub)
        elif ticker in level1 and "Close" in level0:
            close = df["Close"][ticker]
        elif "Close" in level1:
            try:
                close = df.xs("Close", axis=1, level=1)[ticker]
            except Exception:
                close = None
    else:
        close = _pick_close_column(df)

    if close is None:
        return None
    if isinstance(close, pd.DataFrame):
        close = close.iloc[:, 0]
    close = pd.to_numeric(close, errors="coerce").dropna()
    if close.empty:
        return None
    close.index = pd.to_datetime(close.index, utc=True).tz_convert(None)
    close.name = ticker
    return close.sort_index()


def _pick_close_column(df: pd.DataFrame) -> pd.Series | None:
    for col in df.columns:
        if str(col).lower() == "close":
            return df[col]
    if "Adj Close" in df.columns:
        return df["Adj Close"]
    return None


def _fetch_fred() -> dict[str, Any]:
    warnings: list[str] = []
    missing: list[str] = []
    series: dict[str, pd.Series] = {}
    for name, series_id in FRED_SERIES.items():
        try:
            series[name] = _download_fred(series_id)
        except Exception as exc:
            missing.append(f"fred:{name} ({series_id})")
            warnings.append(f"FRED {series_id} hiba: {exc}")
    return {"series": series, "warnings": warnings, "missing": missing}


def _download_fred(series_id: str) -> pd.Series:
    url = FRED_CSV_URL.format(series_id=series_id)
    response = requests.get(url, headers=HTTP_HEADERS, timeout=30)
    response.raise_for_status()
    df = pd.read_csv(
        io.StringIO(response.text),
        parse_dates=[0],
        index_col=0,
        na_values=["."],
    )
    if df.empty:
        raise RuntimeError(f"üres FRED sorozat: {series_id}")
    col = df.columns[0]
    s = pd.to_numeric(df[col], errors="coerce").dropna()
    s.index = pd.to_datetime(s.index).tz_localize(None)
    s.name = series_id
    if s.empty:
        raise RuntimeError(f"nincs érvényes adat: {series_id}")
    return s.sort_index()


def _fetch_cboe_pcr() -> dict[str, Any]:
    warnings: list[str] = []
    for url in CBOE_PCR_URLS:
        try:
            response = requests.get(url, headers=HTTP_HEADERS, timeout=30)
            response.raise_for_status()
            if "text/html" in (response.headers.get("content-type") or "").lower():
                warnings.append(f"CBOE PCR HTML-t adott ({url})")
                continue
            series = _parse_pcr_csv(response.text)
            if series is None or series.empty:
                continue
            last_dt = pd.Timestamp(series.index.max()).date()
            if last_dt < today_et() - timedelta(days=14):
                warnings.append(f"CBOE PCR túl régi ({last_dt.isoformat()}), opciós volume proxy jön.")
                break
            return {"series": series, "warnings": warnings, "missing": []}
        except Exception as exc:
            warnings.append(f"CBOE PCR ({url}): {exc}")
    proxy = _fetch_options_pcr()
    if proxy is not None and not proxy.empty:
        warnings.append("Put/call: SPY/QQQ/IWM opciós volume arány (élő proxy).")
        return {"series": proxy, "warnings": warnings, "missing": []}
    return {"series": None, "warnings": warnings, "missing": ["put_call_ratio"]}


def _fetch_options_pcr() -> pd.Series | None:
    put_vol = 0.0
    call_vol = 0.0
    for symbol in ("SPY", "QQQ", "IWM"):
        try:
            ticker = yf.Ticker(symbol)
            expirations = list(ticker.options or [])[:2]
            for expiry in expirations:
                chain = ticker.option_chain(expiry)
                call_vol += float(chain.calls["volume"].fillna(0).sum())
                put_vol += float(chain.puts["volume"].fillna(0).sum())
        except Exception:
            continue
    if call_vol <= 0:
        return None
    return pd.Series(
        [put_vol / call_vol],
        index=[pd.Timestamp(today_et())],
        name="pcr",
    )


def _parse_pcr_csv(text: str) -> pd.Series | None:
    lines = [line for line in text.splitlines() if line.strip()]
    start = 0
    for i, line in enumerate(lines):
        lower = line.lower()
        if "date" in lower and ("p/c" in lower or "ratio" in lower or "put" in lower):
            start = i
            break
    df = pd.read_csv(io.StringIO("\n".join(lines[start:])))
    if df.empty:
        return None
    date_col = df.columns[0]
    ratio_col = None
    for col in df.columns:
        name = str(col).lower()
        if "p/c" in name or "pc ratio" in name or name.strip() in {"ratio", "pcr"}:
            ratio_col = col
            break
    if ratio_col is None:
        ratio_col = df.columns[-1]
    dates = pd.to_datetime(df[date_col], errors="coerce")
    values = pd.to_numeric(df[ratio_col], errors="coerce")
    series = pd.Series(values.values, index=dates, name="pcr").dropna()
    if series.empty:
        return None
    series.index = pd.to_datetime(series.index).tz_localize(None)
    return series.sort_index()


def _fetch_calendar() -> dict[str, Any]:
    warnings: list[str] = []
    missing: list[str] = []
    events: list[CalendarEvent] = []
    payload = None
    for url in CALENDAR_URLS:
        try:
            response = requests.get(url, headers=HTTP_HEADERS, timeout=30)
            response.raise_for_status()
            payload = response.json()
            break
        except Exception as exc:
            warnings.append(f"Naptár forrás sikertelen ({url}): {exc}")
    if payload is None:
        missing.append("economic_calendar")
    else:
        events.extend(_parse_calendar(payload))

    events.extend(_fomc_events(today_et()))
    events.extend(_nfp_fallback_events(today_et(), events))
    events.extend(_election_events(today_et()))
    events = _dedupe_events(events)
    events.sort(key=lambda e: e.date)
    return {"events": events, "warnings": warnings, "missing": missing}


def _parse_calendar(payload: Any) -> list[CalendarEvent]:
    rows = payload if isinstance(payload, list) else payload.get("events", [])
    events: list[CalendarEvent] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        country = str(row.get("country") or row.get("currency") or "").upper()
        if country and country not in USD_COUNTRIES:
            continue
        title = str(row.get("title") or row.get("event") or "").strip()
        if not title:
            continue
        raw_date = row.get("date") or row.get("datetime") or row.get("time")
        parsed = _parse_event_dt(raw_date)
        if parsed is None:
            continue
        category = _classify_event(title)
        impact = str(row.get("impact") or row.get("volatility") or "").title()
        if category == "other" and impact.lower() not in {"high", "hot", "3"}:
            continue
        if category == "other":
            continue
        events.append(
            CalendarEvent(
                date=parsed.date().isoformat(),
                title=title,
                country="USD",
                impact=impact or "High",
                category=category,
                forecast=_clean_opt(row.get("forecast")),
                previous=_clean_opt(row.get("previous") or row.get("prev")),
                actual=_clean_opt(row.get("actual")),
                time_et=_clock_et(raw_date, parsed),
                source="forexfactory",
            )
        )
    return events


def _parse_event_dt(raw: Any) -> datetime | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    try:
        ts = pd.to_datetime(text, utc=True)
        return ts.tz_convert(ET).to_pydatetime()
    except Exception:
        return None


def _classify_event(title: str) -> str:
    lower = title.lower()
    if "core" in lower and "cpi" in lower:
        return "CPI_CORE"
    if "core" in lower and "pce" in lower:
        return "PCE_CORE"
    if "pce price" in lower or "pce" in lower:
        return "PCE"
    if "unemployment rate" in lower:
        return "UNEMPLOYMENT"
    if "speak" in lower or "speech" in lower:
        return "Fed"
    if "election" in lower or "presidential" in lower:
        return "ELECTION"
    if "ism" in lower:
        return "ISM"
    if "gross domestic" in lower or lower.startswith("gdp") or " gdp" in lower:
        return "GDP"
    if "retail sales" in lower:
        return "RETAIL"
    if "adp" in lower:
        return "ADP"
    if "jolts" in lower:
        return "JOLTS"
    if "jobless" in lower or "unemployment claims" in lower:
        return "CLAIMS"
    if "crude oil inventories" in lower or "eia" in lower:
        return "EIA"
    if "ecb" in lower:
        return "ECB"
    for pattern, category in HIGH_EVENT_PATTERNS:
        if pattern in lower:
            return category
    return "other"


def _fomc_events(today: date) -> list[CalendarEvent]:
    events: list[CalendarEvent] = []
    horizon = today + timedelta(days=21)
    lookback = today - timedelta(days=2)
    for decision in FOMC_DECISION_DATES:
        if decision < lookback or decision > horizon:
            continue
        sep = " + SEP/dot-plot" if decision in FOMC_SEP_DATES else ""
        events.append(
            CalendarEvent(
                date=decision.isoformat(),
                title=f"FOMC kamatdöntés{sep}",
                country="USD",
                impact="High",
                category="FOMC",
                source="fed_calendar",
            )
        )
    return events


ELECTION_DATES: tuple[tuple[date, str], ...] = (
    (date(2026, 11, 3), "USA kongresszusi választás"),
    (date(2028, 11, 7), "USA elnökválasztás"),
    (date(2030, 11, 5), "USA kongresszusi választás"),
)


def _election_events(today: date) -> list[CalendarEvent]:
    events: list[CalendarEvent] = []
    for day, title in ELECTION_DATES:
        delta = (day - today).days
        if -3 <= delta <= 21:
            events.append(
                CalendarEvent(
                    date=day.isoformat(),
                    title=title,
                    country="USD",
                    impact="High",
                    category="ELECTION",
                    source="election_calendar",
                )
            )
    return events


def _nfp_fallback_events(today: date, existing: list[CalendarEvent]) -> list[CalendarEvent]:
    if any(e.category == "NFP" for e in existing):
        return []
    events: list[CalendarEvent] = []
    for month_offset in range(0, 3):
        year = today.year + (today.month + month_offset - 1) // 12
        month = (today.month + month_offset - 1) % 12 + 1
        nfp = _first_friday(year, month)
        if 0 <= (nfp - today).days <= 21:
            events.append(
                CalendarEvent(
                    date=nfp.isoformat(),
                    title="Nonfarm Payrolls (becsült első péntek)",
                    country="USD",
                    impact="High",
                    category="NFP",
                    source="nfp_fallback",
                )
            )
    return events


def _first_friday(year: int, month: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(4 - first.weekday()) % 7)


def _dedupe_events(events: list[CalendarEvent]) -> list[CalendarEvent]:
    best: dict[tuple[str, str], CalendarEvent] = {}
    for event in events:
        key = (event.date, event.category)
        current = best.get(key)
        if current is None or _event_rank(event) > _event_rank(current):
            best[key] = event
    return list(best.values())


def _event_rank(event: CalendarEvent) -> int:
    score = 0
    if event.forecast:
        score += 2
    if event.actual:
        score += 2
    if event.source == "fed_calendar":
        score += 1
    return score


def _clock_et(raw: Any, parsed: datetime) -> str | None:
    text = str(raw or "")
    if "T" not in text and ":" not in text:
        return None
    return parsed.strftime("%H:%M")


def _clean_opt(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
