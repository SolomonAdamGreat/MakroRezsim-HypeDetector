"""Rezsim-osztályozás és kereskedési engedély."""

from __future__ import annotations

from .branches import score_branches
from .models import FeatureSnapshot, RegimeResult


def classify(features: FeatureSnapshot, calendar: dict | None = None) -> RegimeResult:
    vol_state, vol_phase = _volatility(features)
    structure = _structure(features)
    risk_env, risk_score = _risk_environment(features, vol_state)
    regime = _regime(vol_state, vol_phase, structure, risk_env, features)
    trade_pct, defensive_pct, permission, multiplier, stance = _permission(
        regime, vol_state, structure, risk_env, features.event_risk, features
    )
    signals = {
        "risk_score": round(risk_score, 3),
        "structure": structure,
        "vol_phase": vol_phase,
        "equity_trends": {
            "spx": features.spx_trend,
            "ndx": features.ndx_trend,
            "rut": features.rut_trend,
        },
        "efficiency_ratio": {
            "spx": features.spx_er,
            "ndx": features.ndx_er,
            "rut": features.rut_er,
        },
        "breadth": {
            "rsp_vs_spy_20d": features.breadth_rsp_vs_spy_20d,
            "iwm_vs_spy_20d": features.breadth_iwm_vs_spy_20d,
            "nyad_vs_sma20_pct": features.nyad_vs_sma20_pct,
        },
        "credit": {
            "hy_oas": features.hy_oas,
            "hy_oas_20d_change": features.hy_oas_20d_change,
            "hyg_vs_lqd_20d": features.hyg_vs_lqd_20d,
        },
        "vol": {
            "vix": features.vix,
            "vvix": features.vvix,
            "vix_5d_pct": features.vix_5d_pct,
            "vix_term_ratio": features.vix_term_ratio,
            "move": features.move,
        },
        "event_labels": features.event_labels,
        "days_to_next_high_event": features.days_to_next_high_event,
    }
    return RegimeResult(
        regime=regime,
        risk_environment=risk_env,
        volatility_state=vol_state,
        event_risk=features.event_risk,
        trade_permission=permission,
        risk_multiplier=multiplier,
        trade_worthiness_pct=trade_pct,
        defensive_bias_pct=defensive_pct,
        recommended_stance=stance,
        summary_hu=_summary_hu(
            regime, risk_env, vol_state, features.event_risk, permission, trade_pct, features
        ),
        signals=signals,
        branches=score_branches(
            features,
            regime=regime,
            structure=structure,
            vol_phase=vol_phase,
            trade_worthiness_pct=trade_pct,
            risk_environment=risk_env,
            calendar=calendar,
        ),
    )


def _volatility(f: FeatureSnapshot) -> tuple[str, str]:
    vix = f.vix if f.vix is not None else 20.0
    vix_5d = f.vix_5d_pct or 0.0
    vs_sma = 0.0
    if f.vix is not None and f.vix_sma20:
        vs_sma = f.vix / f.vix_sma20 - 1.0

    if vix >= 35 or (vix >= 28 and vix_5d >= 0.25):
        state = "panic"
    elif vix >= 28:
        state = "high"
    elif vix >= 20:
        state = "elevated"
    elif vix < 13:
        state = "crushed"
    elif vix < 16:
        state = "low"
    else:
        state = "normal"

    if vs_sma >= 0.05 and vix_5d >= 0.08:
        phase = "expansion"
    elif vs_sma <= -0.05 and vix_5d <= -0.08:
        phase = "crush"
    elif f.vix_term_ratio is not None and f.vix_term_ratio >= 1.05:
        phase = "expansion"
    else:
        phase = "stable"
    if f.vvix is not None and f.vvix >= 130 and phase != "crush":
        phase = "expansion"
    return state, phase


def _structure(f: FeatureSnapshot) -> str:
    ers = [x for x in (f.spx_er, f.ndx_er, f.rut_er) if x is not None]
    trends = [x for x in (f.spx_trend, f.ndx_trend, f.rut_trend) if x is not None]
    avg_er = sum(ers) / len(ers) if ers else 0.3
    if trends:
        signs = [1 if t > 0.2 else (-1 if t < -0.2 else 0) for t in trends]
        aligned = abs(sum(signs)) >= 2 and 0 not in signs[:2]
    else:
        aligned = False
    if avg_er >= 0.35 and aligned:
        return "trend"
    if avg_er <= 0.22 or (not aligned and avg_er < 0.35):
        return "chop"
    return "mixed"


def _risk_environment(f: FeatureSnapshot, vol_state: str) -> tuple[str, float]:
    score = 0.0
    weights = 0.0

    def add(value: float | None, weight: float, positive_is_risk_on: bool = True) -> None:
        nonlocal score, weights
        if value is None:
            return
        direction = 1.0 if positive_is_risk_on else -1.0
        score += max(-1.0, min(1.0, value)) * weight * direction
        weights += weight

    equity = _mean([f.spx_trend, f.ndx_trend, f.rut_trend])
    add(equity, 0.30)
    add(f.spx_5d_pct, 0.08 if abs(f.spx_5d_pct or 0) < 0.08 else 0.12)
    add(f.breadth_rsp_vs_spy_20d, 0.08)
    add(f.breadth_iwm_vs_spy_20d, 0.07)
    add(f.nyad_vs_sma20_pct, 0.05)
    add(f.hyg_vs_lqd_20d, 0.10)
    if f.hy_oas_20d_change is not None:
        add(f.hy_oas_20d_change / 0.4, 0.08, positive_is_risk_on=False)
    if f.vix_5d_pct is not None:
        add(f.vix_5d_pct / 0.15, 0.10, positive_is_risk_on=False)
    add(f.dxy_20d_pct, 0.06, positive_is_risk_on=False)
    add(f.gold_20d_pct, 0.04, positive_is_risk_on=False)
    if f.pcr is not None:
        add((f.pcr - 0.9) / 0.3, 0.06, positive_is_risk_on=False)

    if weights:
        score = score / max(weights, 1e-9)
    score = max(-1.0, min(1.0, score))

    panic_credit = f.hy_oas is not None and f.hy_oas >= 6.5
    if vol_state == "panic" or panic_credit or (f.spx_5d_pct is not None and f.spx_5d_pct <= -0.05 and (f.vix or 0) >= 28):
        return "panic", score
    if score >= 0.25:
        return "risk_on", score
    if score <= -0.25:
        return "risk_off", score
    return "mixed", score


def _regime(
    vol_state: str,
    vol_phase: str,
    structure: str,
    risk_env: str,
    f: FeatureSnapshot,
) -> str:
    if risk_env == "panic" or vol_state == "panic":
        return "panic"
    if vol_phase == "expansion" and structure == "trend":
        return "vol_expansion_trend"
    if vol_phase == "expansion" and structure != "trend":
        return "high_vol_chop" if vol_state in {"elevated", "high"} else "vol_expansion"
    if vol_state in {"elevated", "high"} and structure == "chop":
        return "high_vol_chop"
    if vol_phase == "crush" and structure == "trend":
        return "vol_crush_trend"
    if vol_state in {"crushed", "low"} and structure == "chop":
        return "low_vol_chop"
    if structure == "trend" and risk_env == "risk_on":
        return "risk_on_trend"
    if structure == "trend" and risk_env == "risk_off":
        return "risk_off_trend"
    if vol_phase == "crush":
        return "vol_crush"
    return "mixed"


def _permission(
    regime: str,
    vol_state: str,
    structure: str,
    risk_env: str,
    event_risk: str,
    f: FeatureSnapshot,
) -> tuple[int, int, str, float, str]:
    score = 72.0
    if regime == "panic" or risk_env == "panic":
        score -= 48
    elif vol_state == "high":
        score -= 18
    elif vol_state == "elevated":
        score -= 10
    elif vol_state == "crushed" and structure == "trend":
        score += 8
    elif vol_state in {"crushed", "low"} and structure == "chop":
        score -= 6

    if structure == "chop":
        score -= 14
    elif structure == "trend":
        score += 12
    else:
        score -= 6

    if risk_env == "risk_on" and structure == "trend":
        score += 8
    elif risk_env == "risk_off":
        score -= 10

    if event_risk == "high":
        score -= 24
    elif event_risk == "medium":
        score -= 10

    if f.vvix is not None and f.vvix >= 125:
        score -= 8
    if f.move is not None and f.move >= 130:
        score -= 6
    if f.vix_term_ratio is not None and f.vix_term_ratio >= 1.08:
        score -= 8

    trade_pct = int(max(0, min(100, round(score))))
    defensive_pct = int(max(0, min(100, 100 - trade_pct)))

    if trade_pct >= 75:
        permission, multiplier, stance = "full_size", 1.0, "trade"
    elif trade_pct >= 55:
        permission, multiplier, stance = "reduced_size", 0.7, "reduce"
    elif trade_pct >= 40:
        permission, multiplier, stance = "reduced_size", 0.45, "reduce"
    elif trade_pct >= 22:
        permission, multiplier, stance = "defensive_only", 0.2, "sideways_or_hedge"
    else:
        permission, multiplier, stance = "stand_down", 0.0, "stand_down"

    if regime == "panic":
        permission, multiplier, stance = "stand_down", 0.0, "stand_down"
        trade_pct = min(trade_pct, 15)
        defensive_pct = max(defensive_pct, 85)
    elif event_risk == "high" and permission == "full_size":
        permission, multiplier, stance = "reduced_size", 0.5, "reduce"

    multiplier = round(float(multiplier), 2)
    return trade_pct, defensive_pct, permission, multiplier, stance


def _summary_hu(
    regime: str,
    risk_env: str,
    vol_state: str,
    event_risk: str,
    permission: str,
    trade_pct: int,
    f: FeatureSnapshot,
) -> str:
    regime_hu = {
        "panic": "pánik",
        "high_vol_chop": "magas volatilitású, irány nélküli (chop)",
        "low_vol_chop": "alacsony volatilitású chop",
        "risk_on_trend": "risk-on trend",
        "risk_off_trend": "risk-off trend",
        "vol_expansion_trend": "volatilitás-tágulás trendben",
        "vol_expansion": "volatilitás-tágulás",
        "vol_crush_trend": "volatility crush trendben",
        "vol_crush": "volatility crush",
        "mixed": "kevert / átmeneti",
    }.get(regime, regime)
    risk_hu = {
        "risk_on": "risk-on",
        "risk_off": "risk-off",
        "mixed": "kevert risk-on/off",
        "panic": "pánik",
    }.get(risk_env, risk_env)
    vol_hu = {
        "crushed": "összeesett (crush)",
        "low": "alacsony",
        "normal": "normál",
        "elevated": "emelkedett",
        "high": "magas",
        "panic": "pánikszintű",
    }.get(vol_state, vol_state)
    event_hu = {"low": "alacsony", "medium": "közepes", "high": "magas"}.get(event_risk, event_risk)
    perm_hu = {
        "full_size": "teljes méretű kereskedés",
        "reduced_size": "csökkentett méret",
        "defensive_only": "csak védekező / oldalazós felállás",
        "stand_down": "inkább ne kereskedj, állj félre",
    }.get(permission, permission)
    events = ", ".join(f.event_labels[:4]) if f.event_labels else "nincs közeli kiemelt adat"
    vix_txt = f"{f.vix:.1f}" if f.vix is not None else "n/a"
    return (
        f"A piac jelenleg {regime_hu} rezsimben van, {risk_hu} környezettel. "
        f"A volatilitás {vol_hu} (VIX={vix_txt}). Az eseménykockázat {event_hu} ({events}). "
        f"A makro-rezsim szerint {perm_hu} indokolt. "
        f"Kereskedési alkalmasság: {trade_pct}%. "
        f"Ha ez alacsony, inkább oldalazós, menekülő vagy kimaradó mód, mint iránykereskedés."
    )


def _mean(values: list[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    if not present:
        return None
    return sum(present) / len(present)
