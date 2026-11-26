"""Öt kereskedési ág pontszáma a már kiszámolt makro-jelekből.

A számok függetlenek, nem összegződnek 1-re:

- ``buy_equity`` — részvényvétel: széles részvénypiac, irány long.
- ``wait`` — kivárás: készpénz az alapállás, új iránykereskedés nincs.
- ``defensive_long`` — defenzív / ellentétes long (energia, nemesfém, value rotáció).
- ``short_hedge`` — short vagy hedge, ha a lefelé trend kereskedhető.
- ``do_nothing`` — semmit nem csinálni: új pozíció egyáltalán nincs,
  defenzív long és short sem.

0 = erre az ágra nem szabad menni, 1 = erre kell vinni a tőkét.
"""

from __future__ import annotations

from .models import FeatureSnapshot

# Döntetlennél a lista eleje nyer: előbb a tétlenség, utoljára a részvényvétel.
BRANCH_KEYS = ("do_nothing", "wait", "defensive_long", "short_hedge", "buy_equity")
SCORE_KEYS = ("buy_equity", "wait", "defensive_long", "short_hedge", "do_nothing")

LABELS_HU = {
    "buy_equity": "Részvényvétel most",
    "wait": "Kivárás (készpénz, nincs új irány)",
    "defensive_long": "Defenzív / ellentétes long",
    "short_hedge": "Short / hedge",
    "do_nothing": "Semmit nem csinálni",
    "none": "Egyik ág sem",
}

SLEEVE_LABELS_HU = {
    "energy": "Olaj / energia",
    "precious_metals": "Nemesfém",
    "value_rotation": "Value / small-cap rotáció",
}

# E fölött az ág „aktív”: erre ténylegesen lehet menni.
ACTIVE_MIN = 0.55

# Magas eseménynapon a defenzív long és a short nem mehet „kötelező” szintre.
EVENT_DEFENSIVE_CAP = 0.42
EVENT_SHORT_CAP = 0.40


def score_branches(
    features: FeatureSnapshot,
    *,
    regime: str,
    structure: str,
    vol_phase: str,
    trade_worthiness_pct: int,
    risk_environment: str,
    calendar: dict | None = None,
) -> dict:
    """Öt 0–1 pont és a defenzív ág sleeve-bontása."""
    event_freeze = _event_freeze(features)
    chop = _chop_score(features, structure)
    credit_stress = _ramp(features.hy_oas_20d_change, 0.05, 0.50) or 0.0
    panic = regime == "panic" or risk_environment == "panic"

    thesis, tradability, short_blocks = _short_parts(
        features, structure, vol_phase, chop, event_freeze, panic
    )
    short_hedge = _clip(thesis * tradability)

    sleeves = {
        "energy": _sleeve_energy(features, event_freeze, chop, credit_stress),
        "precious_metals": _sleeve_metals(features, event_freeze, chop, credit_stress),
        "value_rotation": _sleeve_value(features, event_freeze, chop, credit_stress),
    }
    present = {k: v for k, v in sleeves.items() if v is not None}
    defensive_long = max(present.values()) if present else 0.0
    defensive_capped = False
    short_capped = False

    if event_freeze >= 0.85:
        if defensive_long > EVENT_DEFENSIVE_CAP:
            defensive_capped = True
        defensive_long = min(defensive_long, EVENT_DEFENSIVE_CAP)
        for key, value in list(present.items()):
            present[key] = min(value, EVENT_DEFENSIVE_CAP)
        if short_hedge > EVENT_SHORT_CAP:
            short_capped = True
            short_hedge = EVENT_SHORT_CAP

    wait = _wait_score(trade_worthiness_pct, chop, vol_phase, structure)
    wait_haircut = False
    if event_freeze >= 0.80:
        wait = _clip(wait * 0.82)
        wait_haircut = True

    best_sleeve_name, best_sleeve = _best_sleeve(present)
    conflict = _conflict(thesis, tradability, best_sleeve, event_freeze, chop)
    do_nothing = _blend(
        [
            (event_freeze, 0.62),
            (conflict, 0.23),
            (chop if event_freeze > 0.60 else 0.0, 0.15),
        ]
    )

    buy_equity = _buy_equity_score(
        features,
        structure=structure,
        vol_phase=vol_phase,
        trade_worthiness_pct=trade_worthiness_pct,
        risk_environment=risk_environment,
        event_freeze=event_freeze,
        credit_stress=credit_stress,
    )

    if panic:
        do_nothing = max(do_nothing, 0.86)
        short_hedge = min(short_hedge, 0.30)
        defensive_long = min(defensive_long, 0.25)
        present = {k: min(v, 0.25) for k, v in present.items()}
        wait = min(max(wait, 0.58), 0.74)
        buy_equity = min(buy_equity, 0.08)
        best_sleeve_name, best_sleeve = _best_sleeve(present)

    buy_equity, wait, defensive_long, short_hedge, do_nothing = _apply_calendar(
        buy_equity,
        wait,
        defensive_long,
        short_hedge,
        do_nothing,
        calendar,
        panic,
    )

    scores = {
        "buy_equity": _round_score(buy_equity),
        "wait": _round_score(wait),
        "defensive_long": _round_score(defensive_long),
        "short_hedge": _round_score(short_hedge),
        "do_nothing": _round_score(do_nothing),
    }
    sleeve_scores = {k: _round_score(v) for k, v in present.items()}
    primary = _primary(scores)
    active = _active(scores)

    drivers = {
        "event_freeze": _round_score(event_freeze),
        "chop": _round_score(chop),
        "short_thesis": _round_score(thesis),
        "short_tradability": _round_score(tradability),
        "credit_stress": _round_score(credit_stress),
        "conflict": _round_score(conflict),
        "calendar_pre_event_risk": None if not calendar else calendar.get("pre_event_risk"),
        "calendar_bias": None if not calendar else calendar.get("directional_bias"),
    }
    reasons = _reasons_hu(
        features,
        scores=scores,
        sleeves=sleeve_scores,
        best_sleeve_name=best_sleeve_name,
        drivers=drivers,
        trade_worthiness_pct=trade_worthiness_pct,
        vol_phase=vol_phase,
        structure=structure,
        panic=panic,
        wait_haircut=wait_haircut,
        defensive_capped=defensive_capped,
        short_capped=short_capped,
        short_blocks=short_blocks,
        primary=primary,
        calendar=calendar,
    )
    return {
        "scores": {key: scores[key] for key in SCORE_KEYS},
        "buy_equity": scores["buy_equity"],
        "wait": scores["wait"],
        "defensive_long": scores["defensive_long"],
        "short_hedge": scores["short_hedge"],
        "do_nothing": scores["do_nothing"],
        "primary": primary,
        "primary_hu": LABELS_HU[primary],
        "active": active,
        "scale_hu": (
            "0 = erre az ágra egyáltalán nem szabad menni, "
            "1 = erre kell vinni a tőkét. "
            "Az öt szám független, nem összegződik 1-re."
        ),
        "labels_hu": {key: LABELS_HU[key] for key in BRANCH_KEYS},
        "sleeves": sleeve_scores,
        "sleeve_labels_hu": SLEEVE_LABELS_HU,
        "coverage_hu": (
            "Az ellentétes long három sleeve-re van bontva a meglévő adatokból: "
            "energia (WTI 20 napos változás), nemesfém (arany), "
            "value/small-cap (RSP és IWM az SPY ellen, plusz RUT trend). "
            "Hadiipar és nagykereskedelem nincs külön sorozat, ezért nem kap pontot. "
            "A defenzív ág pontja a legerősebb sleeve, nem a három átlaga."
        ),
        "drivers": drivers,
        "reasons_hu": reasons,
        "primary_reason_hu": reasons["primary"],
        "calendar_effect": {
            "applied": bool(calendar),
            "pre_event_risk": None if not calendar else calendar.get("pre_event_risk"),
            "directional_bias": None if not calendar else calendar.get("directional_bias"),
            "phase": None if not calendar else calendar.get("phase"),
        },
    }


def _event_freeze(features: FeatureSnapshot) -> float:
    days = features.days_to_next_high_event
    risk = features.event_risk
    near = days is not None and days <= 1
    soon = days is not None and days <= 3
    if risk == "high" and near:
        return 0.92
    if risk == "high" and soon:
        return 0.68
    if risk == "high":
        return 0.74
    if risk == "medium" and near:
        return 0.48
    if risk == "medium":
        return 0.30
    if near:
        return 0.25
    return 0.05


def _chop_score(features: FeatureSnapshot, structure: str) -> float:
    structure_u = {"chop": 1.0, "mixed": 0.40, "trend": 0.0}.get(structure, 0.40)
    er_u = _ramp_down(features.spx_er, 0.12, 0.38)
    return _blend([(structure_u, 0.55), (er_u, 0.45)])


def _short_parts(
    features: FeatureSnapshot,
    structure: str,
    vol_phase: str,
    chop: float,
    event_freeze: float,
    panic: bool,
) -> tuple[float, float, list[str]]:
    trend_down = _blend(
        [
            (_ramp_down(features.spx_trend, -0.85, -0.15), 0.55),
            (_ramp_down(features.ndx_trend, -0.85, -0.15), 0.45),
        ]
    )
    credit = _ramp(features.hy_oas_20d_change, 0.0, 0.45)
    hyg = _ramp_down(features.hyg_vs_lqd_20d, -0.02, 0.0)
    breadth_down = _ramp_down(features.breadth_rsp_vs_spy_20d, -0.03, 0.0)
    vol_up = _ramp(features.vix_5d_pct, 0.0, 0.20)
    if vol_phase == "expansion":
        phase_short = 1.0
    elif vol_phase == "crush":
        phase_short = 0.0
    else:
        phase_short = 0.35
    er_confirm = None
    if features.spx_er is not None and trend_down >= 0.60:
        er_confirm = _ramp(features.spx_er, 0.18, 0.45)

    thesis = _blend(
        [
            (trend_down, 0.46),
            (credit, 0.14),
            (hyg, 0.06),
            (breadth_down, 0.12),
            (vol_up, 0.08),
            (phase_short, 0.08),
            (er_confirm, 0.06),
        ]
    )

    tradability = 1.0
    blocks: list[str] = []
    if vol_phase == "crush":
        tradability *= 0.70
        blocks.append("volatility crush")
    if chop >= 0.70 or structure == "chop":
        tradability *= 0.82
        blocks.append("chop")
    if event_freeze >= 0.70:
        tradability *= 0.85
        blocks.append("közeli magas esemény")
    rut = features.rut_trend or 0.0
    rsp = features.breadth_rsp_vs_spy_20d or 0.0
    if rut > 0.15 and rsp > 0.02:
        tradability *= 0.85
        blocks.append("a small-cap / equal-weight erősebb a nagy indexnél")
    if panic:
        tradability *= 0.35
        blocks.append("pánik rezsim")
    return thesis, _clip(tradability), blocks


def _sleeve_energy(
    features: FeatureSnapshot,
    event_freeze: float,
    chop: float,
    credit_stress: float,
) -> float | None:
    if features.oil_20d_pct is None:
        return None
    oil_abs = _ramp(features.oil_20d_pct, -0.01, 0.06) or 0.0
    relative = None
    if features.spx_20d_pct is not None:
        relative = _ramp(features.oil_20d_pct - features.spx_20d_pct, 0.0, 0.06)
    raw = _blend([(oil_abs, 0.70), (relative, 0.30)])
    return _clip(raw * _sleeve_gate(event_freeze, chop, credit_stress))


def _sleeve_metals(
    features: FeatureSnapshot,
    event_freeze: float,
    chop: float,
    credit_stress: float,
) -> float | None:
    if features.gold_20d_pct is None:
        return None
    gold_abs = _ramp(features.gold_20d_pct, -0.01, 0.05) or 0.0
    dxy_help = _ramp_down(features.dxy_20d_pct, -0.015, 0.015)
    yield_help = _ramp_down(features.yield_10y_20d_change, -0.15, 0.10)
    raw = _blend([(gold_abs, 0.70), (dxy_help, 0.18), (yield_help, 0.12)])
    return _clip(raw * _sleeve_gate(event_freeze, chop, credit_stress))


def _sleeve_value(
    features: FeatureSnapshot,
    event_freeze: float,
    chop: float,
    credit_stress: float,
) -> float | None:
    rsp = _ramp(features.breadth_rsp_vs_spy_20d, 0.0, 0.04)
    iwm = _ramp(features.breadth_iwm_vs_spy_20d, 0.0, 0.04)
    rut = _ramp(features.rut_trend, 0.0, 0.70)
    if rsp is None and iwm is None and rut is None:
        return None
    spx_weak = _ramp_down(features.spx_trend, -0.40, 0.30)
    ndx_weak = _ramp_down(features.ndx_trend, -0.40, 0.30)
    context = _blend([(spx_weak, 0.50), (ndx_weak, 0.50)])
    raw = _blend([(rsp, 0.40), (iwm, 0.25), (rut, 0.15), (context, 0.20)])
    return _clip(raw * _sleeve_gate(event_freeze, chop, credit_stress))


def _sleeve_gate(event_freeze: float, chop: float, credit_stress: float) -> float:
    event_left = 1.0 - 0.50 * event_freeze
    chop_left = 1.0 - 0.20 * max(0.0, chop - 0.30)
    credit_left = 1.0 - 0.35 * credit_stress
    return _clip(event_left) * _clip(chop_left) * _clip(credit_left)


def _buy_equity_score(
    features: FeatureSnapshot,
    *,
    structure: str,
    vol_phase: str,
    trade_worthiness_pct: int,
    risk_environment: str,
    event_freeze: float,
    credit_stress: float,
) -> float:
    """Széles részvénypiac irány longja. Az olaj, az arany és a value sleeve ettől külön ág."""
    worth = _ramp(float(trade_worthiness_pct), 40.0, 85.0) or 0.0
    trend_up = _blend(
        [
            (_ramp(features.spx_trend, -0.20, 0.70), 0.55),
            (_ramp(features.ndx_trend, -0.20, 0.70), 0.45),
        ]
    )
    structure_ok = {"trend": 1.0, "mixed": 0.40, "chop": 0.12}.get(structure, 0.30)
    vol_level = _ramp_down(features.vix, 16.0, 30.0)
    if vol_level is None:
        vol_level = 0.50
    if vol_phase == "expansion" and trend_up < 0.40:
        vol_level = min(vol_level, 0.25)
    risk_ok = {"risk_on": 1.0, "mixed": 0.40, "risk_off": 0.10, "panic": 0.0}.get(
        risk_environment, 0.30
    )
    raw = _blend(
        [
            (worth, 0.32),
            (trend_up, 0.26),
            (structure_ok, 0.14),
            (vol_level, 0.10),
            (risk_ok, 0.10),
            (1.0 - credit_stress, 0.08),
        ]
    )
    raw *= 1.0 - 0.45 * event_freeze
    if trend_up < 0.25:
        raw *= 0.55
    if trade_worthiness_pct < 40:
        raw = min(raw, 0.28)
    if trade_worthiness_pct < 22:
        raw = min(raw, 0.12)
    return _clip(raw)


def _wait_score(
    trade_worthiness_pct: int,
    chop: float,
    vol_phase: str,
    structure: str,
) -> float:
    worth = _ramp_down(float(trade_worthiness_pct), 30.0, 75.0) or 0.0
    if vol_phase == "crush" and structure != "trend":
        crush_chop = 1.0
    elif vol_phase == "crush":
        crush_chop = 0.35
    else:
        crush_chop = 0.0
    return _blend([(worth, 0.40), (chop, 0.40), (crush_chop, 0.20)])


def _conflict(
    thesis: float,
    tradability: float,
    best_sleeve: float,
    event_freeze: float,
    chop: float,
) -> float:
    dirty_short = thesis >= 0.45 and tradability <= 0.55
    dirty_defensive = best_sleeve < 0.50
    if dirty_short and dirty_defensive and event_freeze >= 0.60:
        return 0.85
    if dirty_short and dirty_defensive:
        return 0.55
    if chop > 0.70 and best_sleeve < 0.35 and thesis < 0.35:
        return 0.20
    return 0.0


def _best_sleeve(sleeves: dict[str, float]) -> tuple[str | None, float]:
    if not sleeves:
        return None, 0.0
    name = max(sleeves, key=lambda key: sleeves[key])
    return name, sleeves[name]


def _apply_calendar(
    buy: float,
    wait: float,
    defensive: float,
    short: float,
    nothing: float,
    calendar: dict | None,
    panic: bool,
) -> tuple[float, float, float, float, float]:
    """Közeli veszélyes adat a vételt fogja és a kivárást emeli. A shortot csak kis mértékben tolja."""
    if not calendar:
        return buy, wait, defensive, short, nothing
    pre = float(calendar.get("pre_event_risk") or 0.0)
    bias = float(calendar.get("directional_bias") or 0.0)
    phase = calendar.get("phase")
    buy = _clip(buy * (1.0 - 0.50 * pre))
    wait = _clip(wait + (1.0 - wait) * 0.45 * pre)
    if pre >= 0.75:
        nothing = _clip(max(nothing, 0.55 + 0.35 * pre))
    if bias < 0:
        short = _clip(short + 0.12 * pre * (-bias))
    if phase == "after" and bias > 0 and not panic:
        buy = _clip(buy + 0.20 * bias * (1.0 - pre))
    if panic:
        buy = min(buy, 0.08)
        short = min(short, 0.30)
        defensive = min(defensive, 0.25)
    return buy, wait, defensive, short, nothing


def _primary(scores: dict[str, float]) -> str:
    best = max(BRANCH_KEYS, key=lambda key: (scores[key], -BRANCH_KEYS.index(key)))
    if scores[best] < ACTIVE_MIN:
        return "none"
    return best


def _active(scores: dict[str, float]) -> list[str]:
    ranked = sorted(BRANCH_KEYS, key=lambda key: scores[key], reverse=True)
    return [key for key in ranked if scores[key] >= ACTIVE_MIN]


def _reasons_hu(
    features: FeatureSnapshot,
    *,
    scores: dict[str, float],
    sleeves: dict[str, float],
    best_sleeve_name: str | None,
    drivers: dict[str, float],
    trade_worthiness_pct: int,
    vol_phase: str,
    structure: str,
    panic: bool,
    wait_haircut: bool,
    defensive_capped: bool,
    short_capped: bool,
    short_blocks: list[str],
    primary: str,
    calendar: dict | None = None,
) -> dict[str, str]:
    days = features.days_to_next_high_event
    event_hu = {"low": "alacsony", "medium": "közepes", "high": "magas"}.get(
        features.event_risk, features.event_risk
    )
    if features.event_risk == "high" and days is not None and days <= 1:
        day_txt = "magas hatású adat van ma vagy holnap"
    elif days is None:
        day_txt = "a következő esemény távolsága ismeretlen"
    elif days <= 0:
        day_txt = "a naptár szerint ma van esemény"
    elif days == 1:
        day_txt = "a naptár szerint holnap van esemény"
    else:
        day_txt = f"a következő naptári esemény {days} nap múlva"

    trend_txt = _fmt_trend(features.spx_trend, features.ndx_trend)
    buy_bits = [
        f"SPX/NDX trend: {trend_txt}. Kereskedési alkalmasság: {trade_worthiness_pct}%.",
        "Ez a széles részvénypiac vásárlása. Az olaj, az arany és a value rotáció a defenzív ág alatt van.",
    ]
    if panic:
        buy_bits.append("Pánik rezsimben új részvényvétel nincs.")
    elif scores["buy_equity"] >= ACTIVE_MIN:
        buy_bits.append("A trend, a volatilitás és a kereskedési alkalmasság együtt engedi a részvényvételt.")
    else:
        buy_bits.append("Részvényt most nem erre a pontszámra kell venni.")

    wait_bits = [
        f"A szerkezet {structure}, a kereskedési alkalmasság {trade_worthiness_pct}%.",
        "A kivárás készpénzes alapállás: új iránykereskedés nincs, a piac figyelése igen.",
    ]
    if vol_phase == "crush" and structure != "trend":
        wait_bits.append("Volatility crush iránytalan piacon tovább gyengíti az iránykereskedést.")
    if wait_haircut:
        wait_bits.append(
            "A közeli esemény miatt a kivárás pontja lejjebb van: "
            "a semmit-nem-csinálni ág a szigorúbb döntés."
        )

    sleeve_bits = []
    for key in ("energy", "precious_metals", "value_rotation"):
        if key in sleeves:
            sleeve_bits.append(f"{SLEEVE_LABELS_HU[key]} {sleeves[key]:.2f}")
    sleeve_txt = ", ".join(sleeve_bits) if sleeve_bits else "nincs sleeve-adat"
    defensive_bits = [f"Sleeve-ek: {sleeve_txt}."]
    if best_sleeve_name:
        defensive_bits.append(
            f"A defenzív ág pontja a legerősebb sleeve ({SLEEVE_LABELS_HU[best_sleeve_name]})."
        )
    if defensive_capped:
        defensive_bits.append(
            "Magas eseménykockázat miatt a defenzív pont le van vágva: "
            "figyelni lehet, új longot nyitni nem."
        )
    if panic:
        defensive_bits.append("Pánik rezsimben a defenzív long is zárva.")

    block_txt = ", ".join(short_blocks) if short_blocks else "nincs külön tiltás"
    short_bits = [
        (
            f"A short tézis {drivers['short_thesis']:.2f}, "
            f"a kereskedhetősége {drivers['short_tradability']:.2f}."
        ),
        f"Ami visszafogja: {block_txt}.",
    ]
    if short_capped:
        short_bits.append("Közeli magas esemény miatt a short pont le van vágva.")
    if panic:
        short_bits.append("Pánikban a short üldözése nem belépő, ezért a pont alacsony.")

    nothing_bits = [
        (
            f"Eseménykockázat: {event_hu}, {day_txt}. "
            f"Eseményfék: {drivers['event_freeze']:.2f}."
        )
    ]
    if drivers["conflict"] >= 0.55:
        nothing_bits.append(
            "A lefelé mutató indextrend és a gyenge defenzív sleeve-ek egyszerre igazak, "
            "de egyik sem tiszta belépő."
        )
    if panic:
        nothing_bits.append("Pánik rezsim: új pozíció nincs, sem long, sem short.")
    elif scores["do_nothing"] >= ACTIVE_MIN:
        nothing_bits.append("Új pozíciót nem nyitunk: se defenzív long, se short, se iránykereskedés.")
    else:
        nothing_bits.append("A teljes tétlenség most nem a vezető ág.")

    if primary == "none":
        primary_txt = "Egyik ág sem éri el a 0.55-öt, új tőkét egyikre sem kell tenni."
    else:
        others = [
            f"{LABELS_HU[key]} {scores[key]:.2f}"
            for key in BRANCH_KEYS
            if key != primary and scores[key] >= ACTIVE_MIN
        ]
        primary_txt = f"Elsődleges ág: {LABELS_HU[primary]} ({scores[primary]:.2f})."
        if others:
            primary_txt += " Szintén magas: " + ", ".join(others) + "."
    if calendar:
        pre = float(calendar.get("pre_event_risk") or 0)
        bias = float(calendar.get("directional_bias") or 0)
        if calendar.get("phase") == "after" and bias > 0:
            primary_txt += (
                " A naptár szerint a legutóbbi adat a várakozás szerinti vagy jobb, "
                "a visszapattanás a részvényvételt emeli."
            )
        elif pre >= 0.35:
            primary_txt += (
                f" A naptár esemény előtti kockázata {pre:.2f}: "
                "a részvényvétel alacsonyabb, a kivárás magasabb. Önmagában nem short jel."
            )

    return {
        "buy_equity": " ".join(buy_bits),
        "wait": " ".join(wait_bits),
        "defensive_long": " ".join(defensive_bits),
        "short_hedge": " ".join(short_bits),
        "do_nothing": " ".join(nothing_bits),
        "primary": primary_txt,
    }


def _fmt_trend(spx: float | None, ndx: float | None) -> str:
    def one(value: float | None) -> str:
        if value is None:
            return "n/a"
        return f"{value:.2f}"

    return f"{one(spx)} / {one(ndx)}"


def _clip(value: float) -> float:
    return max(0.0, min(1.0, value))


def _round_score(value: float) -> float:
    return round(_clip(value), 2)


def _ramp(value: float | None, low: float, high: float) -> float | None:
    """0 a ``low`` értéknél, 1 a ``high`` értéknél."""
    if value is None:
        return None
    if high == low:
        return 0.0
    return _clip((value - low) / (high - low))


def _ramp_down(value: float | None, low: float, high: float) -> float | None:
    """1, ha value <= low; 0, ha value >= high."""
    up = _ramp(value, low, high)
    if up is None:
        return None
    return 1.0 - up


def _blend(parts: list[tuple[float | None, float]]) -> float:
    total = 0.0
    weight_sum = 0.0
    for value, weight in parts:
        if value is None or weight <= 0:
            continue
        total += value * weight
        weight_sum += weight
    if weight_sum <= 0:
        return 0.0
    return _clip(total / weight_sum)
