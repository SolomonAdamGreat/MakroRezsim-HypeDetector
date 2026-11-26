"""Yahoo ár, forgalom és hírek egy papírra. API-kulcs nincs."""

from __future__ import annotations

import email.utils
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote
from xml.etree import ElementTree

import pandas as pd
import requests
import yfinance as yf

KNOWN_ETFS = {"SPY", "QQQ", "XLE", "IWM", "DIA", "TLT", "HYG", "LQD", "GLD", "USO"}


def load_symbols(path: str | Path) -> list[str]:
    symbols: list[str] = []
    seen: set[str] = set()
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        text = raw.split("#", 1)[0].strip().upper()
        if not text or text in seen:
            continue
        seen.add(text)
        symbols.append(text)
    return symbols


def collect_features(symbols: list[str]) -> list[dict[str, Any]]:
    history = _download_history(symbols)
    rows: list[dict[str, Any]] = []
    for symbol in symbols:
        frame = history.get(symbol)
        features = _price_features(symbol, frame)
        news, news_warning = _news(symbol)
        features.update(news)
        if news_warning:
            features["warnings"] = features.get("warnings", []) + [news_warning]
        features["instrument"] = _instrument(symbol)
        rows.append(features)
    return rows


def _download_history(symbols: list[str]) -> dict[str, pd.DataFrame]:
    if not symbols:
        return {}
    try:
        raw = yf.download(
            tickers=symbols if len(symbols) > 1 else symbols[0],
            period="6mo",
            interval="1d",
            auto_adjust=True,
            progress=False,
            threads=True,
            group_by="ticker",
        )
    except Exception:
        raw = None
    frames: dict[str, pd.DataFrame] = {}
    for symbol in symbols:
        frame = _extract_frame(raw, symbol)
        if frame is None or frame.empty:
            frame = _download_one(symbol)
        if frame is not None and not frame.empty:
            frames[symbol] = frame
    return frames


def _download_one(symbol: str) -> pd.DataFrame | None:
    try:
        raw = yf.download(
            symbol,
            period="6mo",
            interval="1d",
            auto_adjust=True,
            progress=False,
            threads=False,
        )
    except Exception:
        return None
    return _extract_frame(raw, symbol)


def _extract_frame(raw: pd.DataFrame | None, symbol: str) -> pd.DataFrame | None:
    if raw is None or getattr(raw, "empty", True):
        return None
    if isinstance(raw.columns, pd.MultiIndex):
        level0 = [str(x) for x in raw.columns.get_level_values(0)]
        level1 = [str(x) for x in raw.columns.get_level_values(1)]
        if symbol in level0:
            frame = raw[symbol]
        elif symbol in level1:
            frame = pd.DataFrame({field: raw[field][symbol] for field in ("Close", "Volume") if field in level0})
        else:
            return None
    else:
        frame = raw
    columns = {str(col).lower(): col for col in frame.columns}
    close_col = columns.get("close")
    volume_col = columns.get("volume")
    if close_col is None or volume_col is None:
        return None
    out = pd.DataFrame(
        {
            "close": pd.to_numeric(frame[close_col], errors="coerce"),
            "volume": pd.to_numeric(frame[volume_col], errors="coerce"),
        }
    ).dropna(subset=["close"])
    if out.empty:
        return None
    out.index = pd.to_datetime(out.index, utc=True).tz_convert(None)
    return out.sort_index()


def _price_features(symbol: str, frame: pd.DataFrame | None) -> dict[str, Any]:
    base: dict[str, Any] = {
        "symbol": symbol,
        "last_close": None,
        "ret_1d": None,
        "ret_5d": None,
        "ret_20d": None,
        "rel_volume": None,
        "near_high_20d": None,
        "warnings": [],
    }
    if frame is None or len(frame) < 6:
        base["warnings"].append("kevés vagy hiányzó árfolyam")
        return base
    close = frame["close"]
    volume = frame["volume"]
    last = float(close.iloc[-1])
    base["last_close"] = last
    base["ret_1d"] = _return(close, 1)
    base["ret_5d"] = _return(close, 5)
    base["ret_20d"] = _return(close, 20)
    baseline = volume.iloc[:-1].tail(20).dropna()
    today_volume = volume.iloc[-1]
    if len(baseline) >= 10 and pd.notna(today_volume) and float(baseline.mean()) > 0:
        base["rel_volume"] = float(today_volume) / float(baseline.mean())
    high = close.tail(20).max()
    if pd.notna(high) and float(high) > 0:
        base["near_high_20d"] = last / float(high)
    return base


def _return(close: pd.Series, days: int) -> float | None:
    if len(close) <= days:
        return None
    prev = float(close.iloc[-(days + 1)])
    if prev == 0:
        return None
    return float(close.iloc[-1] / prev - 1.0)


def _news(symbol: str) -> tuple[dict[str, Any], str | None]:
    warning = None
    source = "yahoo"
    try:
        items = yf.Ticker(symbol).news or []
    except Exception as exc:
        items = []
        warning = f"Yahoo hírfolyam hiba: {exc}"
        source = "google_news"
    now = datetime.now(timezone.utc)
    headlines = [row for row in (_parse_headline(item, now) for item in items) if row is not None]
    if not headlines:
        google, google_warning = _google_news(symbol, now)
        if google:
            headlines = google
            source = "google_news"
            warning = None
        elif google_warning:
            warning = f"{warning} {google_warning}".strip() if warning else google_warning
            source = "none"
    if not headlines and warning:
        return {"news_available": False, "news_source": "none", "news_48h": None, "news_5d": None, "headlines": []}, warning
    headlines.sort(key=lambda row: row["age_hours"])
    return {
        "news_available": True,
        "news_source": source,
        "news_48h": sum(1 for row in headlines if row["age_hours"] <= 48),
        "news_5d": sum(1 for row in headlines if row["age_hours"] <= 120),
        "headlines": headlines[:5],
    }, warning


def _parse_headline(item: dict[str, Any], now: datetime) -> dict[str, Any] | None:
    content = item.get("content") if isinstance(item.get("content"), dict) else {}
    title = content.get("title") or item.get("title")
    if not title:
        return None
    published = _published(content.get("pubDate") or item.get("providerPublishTime"))
    if published is None:
        age = 120.0
    else:
        age = max(0.0, (now - published).total_seconds() / 3600.0)
    publisher = item.get("publisher")
    provider = content.get("provider")
    if isinstance(provider, dict):
        publisher = provider.get("displayName") or publisher
    return {
        "title": str(title),
        "publisher": publisher,
        "age_hours": round(age, 1),
    }


def _google_news(symbol: str, now: datetime) -> tuple[list[dict[str, Any]], str | None]:
    query = quote(f"{symbol} when:5d")
    url = f"https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"
    try:
        response = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
        response.raise_for_status()
        root = ElementTree.fromstring(response.content)
    except Exception as exc:
        return [], f"Google hírfolyam hiba: {exc}"
    headlines = []
    for item in root.findall(".//item"):
        title = item.findtext("title")
        published = _published(item.findtext("pubDate"))
        if not title or published is None:
            continue
        age = max(0.0, (now - published).total_seconds() / 3600.0)
        headlines.append(
            {
                "title": title,
                "publisher": item.findtext("source"),
                "age_hours": round(age, 1),
            }
        )
    return headlines, None


def _published(raw: Any) -> datetime | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, (int, float)):
        return datetime.fromtimestamp(float(raw), tz=timezone.utc)
    text = str(raw).strip()
    if text.isdigit():
        return datetime.fromtimestamp(float(text), tz=timezone.utc)
    parsed = None
    if "," in text and ":" in text:
        try:
            parsed = email.utils.parsedate_to_datetime(text)
        except (TypeError, ValueError):
            parsed = None
    if parsed is None:
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _instrument(symbol: str) -> str:
    if symbol.upper() in KNOWN_ETFS:
        return "etf"
    try:
        info = yf.Ticker(symbol).fast_info
        quote = getattr(info, "quote_type", None)
        if quote is None and hasattr(info, "get"):
            quote = info.get("quoteType") or info.get("quote_type")
        if str(quote).upper() == "ETF":
            return "etf"
        if quote:
            return "stock"
    except Exception:
        pass
    return "unknown"
