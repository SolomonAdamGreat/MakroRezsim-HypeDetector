"""Hype-pont: forgalom, hír és ár. Hálózat nélkül."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pandas as pd

from hype_detector.fetch import _extract_frame, _parse_headline, _published, load_symbols
from hype_detector.score import score_hype


def _hot(**overrides) -> dict:
    data = dict(
        symbol="NVDA",
        instrument="stock",
        news_available=True,
        rel_volume=2.4,
        news_48h=3,
        news_5d=5,
        ret_1d=0.03,
        ret_5d=0.06,
        ret_20d=0.08,
        near_high_20d=0.99,
        headlines=[],
    )
    data.update(overrides)
    return data


def test_quiet_name_has_low_hype_probability():
    result = score_hype(
        _hot(
            symbol="WMT",
            rel_volume=0.9,
            news_48h=0,
            news_5d=0,
            ret_1d=0.0,
            ret_5d=0.002,
            ret_20d=0.01,
            near_high_20d=0.90,
        )
    )
    assert result["hype_probability_1_5d"] < 0.25
    assert result["status"] == "none"


def test_volume_news_and_price_raise_the_one_to_five_day_probability():
    result = score_hype(_hot())
    assert result["hype_forming"] >= 0.50
    assert result["hype_probability_1_5d"] >= 0.55
    assert result["status"] in {"forming", "active"}


def test_extended_move_with_fading_volume_is_late():
    result = score_hype(
        _hot(rel_volume=0.95, news_48h=1, ret_1d=0.0, ret_5d=0.0, ret_20d=0.40, near_high_20d=0.96)
    )
    assert result["status"] == "late"
    assert result["hype_probability_1_5d"] <= 0.40


def test_etf_uses_the_same_score_with_a_theme_note():
    stock = score_hype(_hot(symbol="XLE", instrument="stock"))
    etf = score_hype(_hot(symbol="XLE", instrument="etf"))
    assert etf["hype_probability_1_5d"] == stock["hype_probability_1_5d"]
    assert "ETF" in etf["reason_hu"]


def test_missing_news_does_not_zero_a_volume_spike():
    result = score_hype(_hot(news_available=False, news_48h=None, news_5d=None))
    assert result["hype_forming"] >= 0.40
    assert "hírfolyam" in result["reason_hu"]


def test_symbol_file_skips_blanks_and_comments(tmp_path):
    path = tmp_path / "stocks.txt"
    path.write_text("nvda\n\n# megjegyzés\nQQQ\nspy\nQQQ\n", encoding="utf-8")
    assert load_symbols(path) == ["NVDA", "QQQ", "SPY"]


def test_headline_age_from_iso_and_unix():
    now = datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc)
    recent = _parse_headline(
        {"content": {"title": "Friss", "pubDate": "2026-11-25T08:00:00Z", "provider": {"displayName": "Reuters"}}},
        now,
    )
    old = _parse_headline(
        {"title": "Régebbi", "publisher": "Yahoo", "providerPublishTime": int((now - timedelta(days=6)).timestamp())},
        now,
    )
    assert recent is not None and recent["age_hours"] == 4.0
    assert recent["publisher"] == "Reuters"
    assert old is not None and old["age_hours"] > 120
    rfc = _published("Tue, 24 Nov 2026 15:44:48 GMT")
    assert rfc is not None and rfc.tzinfo is not None


def test_multiindex_history_keeps_each_symbol():
    index = pd.date_range("2026-10-01", periods=2, tz="UTC")
    columns = pd.MultiIndex.from_product([["NVDA", "XLE"], ["Close", "Volume"]])
    raw = pd.DataFrame(
        [[10.0, 100.0, 40.0, 500.0], [12.0, 250.0, 41.0, 700.0]],
        index=index,
        columns=columns,
    )
    nvda = _extract_frame(raw, "NVDA")
    xle = _extract_frame(raw, "XLE")
    assert nvda is not None and float(nvda["close"].iloc[-1]) == 12.0
    assert xle is not None and float(xle["volume"].iloc[-1]) == 700.0


def test_history_frame_reads_close_and_volume():
    index = pd.date_range("2026-10-01", periods=3, tz="UTC")
    raw = pd.DataFrame({"Close": [10.0, 11.0, 12.0], "Volume": [100, 120, 300]}, index=index)
    frame = _extract_frame(raw, "NVDA")
    assert frame is not None
    assert list(frame["close"]) == [10.0, 11.0, 12.0]
    assert float(frame["volume"].iloc[-1]) == 300
