"""Eseménylista → közelségi kockázat, irány és meglepetés.

A modell: veszélyes esemény előtt a kockázatkerülés lefelé nyomja a piacot.
Az esemény után, ha az adat jó vagy a várakozás szerinti, a visszapattanás
irányába lehet tolni. Szám nélküli eseménynél (beszéd, kamatdöntés szöveg
nélkül) nincs kitalált pattanás.
"""

from __future__ import annotations

from datetime import date

from macro_regime.models import CalendarEvent

from .catalog import (
    CATEGORY_PRIORITY,
    HOT_LABOR_IS_ADVERSE,
    LOWER_IS_BETTER,
    PRIORITY_WEIGHT,
    PROXIMITY_WINDOW_DAYS,
)

AFTER_WINDOW_DAYS = 2
INLINE_BAND = 0.08


def analyze_events(events: list[CalendarEvent], as_of: date) -> dict:
    scored = [_score_event(event, as_of) for event in events]
    scored = [row for row in scored if row is not None and -AFTER_WINDOW_DAYS <= row["days"] <= 21]
    scored.sort(key=lambda row: (-row["event_risk"], row["days"], row["date"]))

    pre_rows = [row for row in scored if row["phase"] in {"before", "release_day"}]
    pre_event_risk = max((row["event_risk"] for row in pre_rows), default=0.0)
    dominant = pre_rows[0] if pre_rows else (scored[0] if scored else None)
    if pre_rows:
        dominant = max(pre_rows, key=lambda row: (row["event_risk"], -row["days"]))

    post_rows = [
        row
        for row in scored
        if row["phase"] == "after" and row["surprise_label"] is not None and row["days"] >= -AFTER_WINDOW_DAYS
    ]
    post = min(post_rows, key=lambda row: abs(row["days"])) if post_rows else None

    if pre_event_risk >= 0.55:
        bias = -pre_event_risk
        phase = dominant["phase"] if dominant else "before"
        focus = dominant
    elif post is not None:
        bias = post["bounce_bias"]
        phase = "after"
        focus = post
        pre_event_risk = min(pre_event_risk, 0.25)
    else:
        bias = -pre_event_risk
        phase = dominant["phase"] if dominant and pre_event_risk > 0 else "clear"
        focus = dominant

    return {
        "as_of": as_of.isoformat(),
        "pre_event_risk": _round(pre_event_risk),
        "directional_bias": _round(bias),
        "phase": phase,
        "phase_hu": _phase_hu(phase),
        "post_event_surprise": None if post is None else post["surprise"],
        "surprise_label": None if post is None else post["surprise_label"],
        "dominant_event": _public_event(focus) if focus else None,
        "events": [_public_event(row) for row in scored],
        "summary_hu": _summary(focus, post, pre_event_risk, bias, phase),
        "method_hu": (
            "A kockázat a prioritás és a napokban mért közelség szorzata. "
            "P0 eseménynél 0 nap = 1, 8 nap = 0. Ez szabály, nem historikus illesztés. "
            "Veszélyes esemény előtt az irány lefelé mutat. "
            "Utána csak akkor van visszapattanási irány, ha a tényadat a várakozás szerinti vagy jobb. "
            "A magas esemény előtti kockázat a részvényvételt csökkenti és a kivárást növeli. "
            "Önmagában nem short jel."
        ),
    }


def _score_event(event: CalendarEvent, as_of: date) -> dict | None:
    day = _event_day(event)
    if day is None:
        return None
    days = (day - as_of).days
    priority = CATEGORY_PRIORITY.get(event.category, "P3")
    weight = PRIORITY_WEIGHT[priority]
    window = PROXIMITY_WINDOW_DAYS[priority]
    actual = _parse_number(event.actual)
    forecast = _parse_number(event.forecast)
    surprise, label = _surprise(event.category, actual, forecast)
    released = actual is not None
    if days > 0 or (days == 0 and not released):
        phase = "before" if days > 0 else "release_day"
        proximity = _clip(1.0 - days / window) if window else 0.0
        event_risk = weight * proximity
        bounce = 0.0
    elif days == 0 and released:
        phase = "after"
        proximity = 0.0
        event_risk = 0.0
        bounce = _bounce(label)
    elif -AFTER_WINDOW_DAYS <= days < 0:
        phase = "after"
        proximity = 0.0
        event_risk = 0.0
        bounce = _bounce(label) * _clip(1.0 + days / AFTER_WINDOW_DAYS)
    else:
        return None
    return {
        "date": event.date,
        "time_et": event.time_et,
        "title": event.title,
        "category": event.category,
        "priority": priority,
        "impact": event.impact,
        "source": event.source,
        "forecast": event.forecast,
        "previous": event.previous,
        "actual": event.actual,
        "days": days,
        "phase": phase,
        "proximity": proximity,
        "event_risk": event_risk,
        "surprise": surprise,
        "surprise_label": label,
        "bounce_bias": bounce,
    }


def _surprise(category: str, actual: float | None, forecast: float | None) -> tuple[float | None, str | None]:
    if actual is None or forecast is None:
        return None, None
    scale = max(abs(forecast), 0.1)
    raw = (actual - forecast) / scale
    if category in LOWER_IS_BETTER or category in HOT_LABOR_IS_ADVERSE:
        signed = -raw
    else:
        signed = raw
    if abs(raw) <= INLINE_BAND:
        label = "inline"
    elif signed > 0:
        label = "favorable"
    else:
        label = "adverse"
    return signed, label


def _bounce(label: str | None) -> float:
    if label == "favorable":
        return 0.65
    if label == "inline":
        return 0.40
    if label == "adverse":
        return -0.25
    return 0.0


def _public_event(row: dict) -> dict:
    return {
        "date": row["date"],
        "time_et": row["time_et"],
        "title": row["title"],
        "category": row["category"],
        "priority": row["priority"],
        "impact": row["impact"],
        "source": row["source"],
        "forecast": row["forecast"],
        "previous": row["previous"],
        "actual": row["actual"],
        "days": row["days"],
        "phase": row["phase"],
        "phase_hu": _phase_hu(row["phase"]),
        "proximity": _round(row["proximity"]),
        "event_risk": _round(row["event_risk"]),
        "surprise": None if row["surprise"] is None else _round(row["surprise"]),
        "surprise_label": row["surprise_label"],
    }


def _summary(focus: dict | None, post: dict | None, pre: float, bias: float, phase: str) -> str:
    if focus is None:
        return "Nincs közeli követett makroadat. Az esemény előtti kockázat 0."
    when = _when(focus["days"])
    base = (
        f"{focus['title']} {when} ({focus['priority']}, {focus['category']}). "
        f"Esemény előtti kockázat: {pre:.2f}. Irány: {bias:+.2f}."
    )
    if phase in {"before", "release_day"} and pre >= 0.35:
        return (
            base
            + " Veszélyes adat előtt a modell kockázatkerülést vár: a részvényvétel csökken, a kivárás nő. "
            "Ez önmagában nem short jel."
        )
    if phase == "after" and post is not None and post["surprise_label"] in {"favorable", "inline"}:
        return base + " Az adat a várakozás szerinti vagy jobb, ezért a visszapattanás irányába lehet tolni."
    if phase == "after" and post is not None and post["surprise_label"] == "adverse":
        return base + " Az adat rosszabb a várakozásnál, visszapattanást nem számol a modell."
    if phase == "clear" or pre == 0:
        return base + " A következő követett esemény a közelségi ablakon kívül van."
    return base


def _when(days: int) -> str:
    if days > 1:
        return f"{days} nap múlva"
    if days == 1:
        return "holnap"
    if days == 0:
        return "ma"
    if days == -1:
        return "tegnap volt"
    return f"{abs(days)} napja volt"


def _phase_hu(phase: str) -> str:
    return {
        "before": "esemény előtt",
        "release_day": "esemény napja",
        "after": "esemény után",
        "clear": "nincs közeli veszélyes esemény",
    }.get(phase, phase)


def _event_day(event: CalendarEvent) -> date | None:
    try:
        return date.fromisoformat(event.date)
    except ValueError:
        return None


def _parse_number(value: str | None) -> float | None:
    if value is None:
        return None
    text = str(value).strip().lower().replace(" ", "").replace(",", "")
    if not text or text in {"n/a", "na", "-", "—"}:
        return None
    mult = 1.0
    if text.endswith("%"):
        text = text[:-1]
    elif text.endswith("k"):
        mult = 1_000.0
        text = text[:-1]
    elif text.endswith("m"):
        mult = 1_000_000.0
        text = text[:-1]
    try:
        return float(text) * mult
    except ValueError:
        return None


def _clip(value: float) -> float:
    return max(0.0, min(1.0, value))


def _round(value: float) -> float:
    return round(value, 2)
