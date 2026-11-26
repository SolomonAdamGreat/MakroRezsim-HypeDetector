"""Hype-pont egy részvény vagy ETF nyilvános jeleiből.

A 0–1 szám szabály, nem történeti gyakoriság. Azt méri, hogy az ár, a forgalom
és a friss hírek együtt induló figyelmet mutatnak-e a következő 1–5 napra.
"""

from __future__ import annotations

from typing import Any


def score_hype(features: dict[str, Any]) -> dict[str, Any]:
    instrument = features.get("instrument") or "unknown"
    news_available = bool(features.get("news_available", True))
    volume = _ramp(features.get("rel_volume"), 1.15, 3.0)
    news = _news_score(features) if news_available else None
    price = _blend(
        [
            (_ramp(features.get("ret_5d"), 0.0, 0.08), 0.60),
            (_ramp(features.get("ret_1d"), 0.0, 0.04), 0.40),
        ]
    )
    breakout = _ramp(features.get("near_high_20d"), 0.95, 1.01)
    forming = _blend(
        [
            (volume, 0.36),
            (news, 0.28),
            (price, 0.22),
            (breakout, 0.14),
        ]
    )

    ret_20d = features.get("ret_20d")
    ret_5d = features.get("ret_5d") or 0.0
    late = (
        ret_20d is not None
        and ret_20d >= 0.25
        and ret_5d <= 0.01
        and (volume or 0.0) < 0.35
    )
    if late:
        forming *= 0.70

    probability = forming
    if forming >= 0.35 and ret_20d is not None and ret_20d < 0.12:
        probability = min(1.0, forming + 0.06)
    if news_available and (volume or 0.0) < 0.20 and (news or 0.0) < 0.20:
        probability = min(probability, 0.22)
    elif not news_available and (volume or 0.0) < 0.20:
        probability = min(probability, 0.35)
    if late:
        probability = min(probability, 0.40)

    forming_r = _round(forming)
    probability_r = _round(probability)
    status = _status(forming_r, probability_r, late)
    return {
        "symbol": features.get("symbol"),
        "instrument": instrument,
        "instrument_hu": _instrument_hu(instrument),
        "hype_forming": forming_r,
        "hype_probability_1_5d": probability_r,
        "status": status,
        "status_hu": _status_hu(status),
        "last_close": features.get("last_close"),
        "ret_1d": _round_opt(features.get("ret_1d")),
        "ret_5d": _round_opt(features.get("ret_5d")),
        "ret_20d": _round_opt(ret_20d),
        "rel_volume": _round_opt(features.get("rel_volume")),
        "near_high_20d": _round_opt(features.get("near_high_20d")),
        "news_48h": features.get("news_48h"),
        "news_5d": features.get("news_5d"),
        "headlines": list(features.get("headlines") or [])[:5],
        "reason_hu": _reason(features, forming_r, probability_r, status, news_available, late),
    }


def _news_score(features: dict[str, Any]) -> float | None:
    """A hír csak akkor számít hype-nak, ha friss és sűrűbb, mint a papír saját öt napja."""
    fresh = features.get("news_48h")
    window = features.get("news_5d")
    if fresh is None:
        return None
    fresh_n = float(fresh)
    window_n = float(window if window is not None else fresh_n)
    share = fresh_n / window_n if window_n > 0 else 0.0
    intensity = _ramp(share, 0.45, 0.80) or 0.0
    count = _ramp(fresh_n, 2.0, 8.0) or 0.0
    score = 0.55 * intensity + 0.45 * count
    if fresh_n < 2:
        score = min(score, 0.15)
    return _clip(score)


def _status(forming: float, probability: float, late: bool) -> str:
    if late and forming < 0.55:
        return "late"
    if probability >= 0.65 and forming >= 0.55:
        return "active"
    if forming >= 0.40 or probability >= 0.45:
        return "forming"
    return "none"


def _reason(
    features: dict[str, Any],
    forming: float,
    probability: float,
    status: str,
    news_available: bool,
    late: bool,
) -> str:
    symbol = features.get("symbol") or "a papír"
    bits = [
        f"{symbol}: kialakuló figyelem {forming:.2f}, 1–5 napos hype-valószínűség {probability:.2f}."
    ]
    rel = features.get("rel_volume")
    if rel is not None:
        bits.append(f"Forgalom a 20 napos átlaghoz képest: {rel:.2f}x.")
    news_48h = features.get("news_48h")
    if news_available and news_48h is not None:
        bits.append(f"Hír az elmúlt 48 órában: {news_48h}.")
    elif not news_available:
        bits.append("A hírfolyam nem jött le, a pont árra és forgalomra épül.")
    if late:
        bits.append("A nagyobb emelkedés már lezajlott, a friss forgalom gyenge: ez inkább lefutott mozgás.")
    if features.get("instrument") == "etf":
        bits.append("ETF-nél ez téma vagy tőkeáramlás, nem egy cég sztorija.")
    status_txt = {
        "none": "Most nincs kialakuló hype.",
        "forming": "A figyelem indulóban van.",
        "active": "A hype jelei együtt megvannak.",
        "late": "A mozgás inkább a hype utáni szakasz.",
    }[status]
    bits.append(status_txt)
    return " ".join(bits)


def _instrument_hu(instrument: str) -> str:
    return {"stock": "részvény", "etf": "etf", "unknown": "ismeretlen"}.get(instrument, instrument)


def _status_hu(status: str) -> str:
    return {
        "none": "nincs hype",
        "forming": "kialakulóban",
        "active": "aktív hype",
        "late": "lefutott",
    }.get(status, status)


def _ramp(value: float | None, low: float, high: float) -> float | None:
    if value is None:
        return None
    if high == low:
        return 0.0
    return _clip((value - low) / (high - low))


def _blend(parts: list[tuple[float | None, float]]) -> float:
    total = 0.0
    weight = 0.0
    for value, part_weight in parts:
        if value is None or part_weight <= 0:
            continue
        total += value * part_weight
        weight += part_weight
    if weight <= 0:
        return 0.0
    return _clip(total / weight)


def _clip(value: float) -> float:
    return max(0.0, min(1.0, value))


def _round(value: float) -> float:
    return round(_clip(value), 2)


def _round_opt(value: float | None) -> float | None:
    if value is None:
        return None
    return round(float(value), 4)
