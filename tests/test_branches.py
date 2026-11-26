"""Az öt ág pontszáma: részvényvétel, kivárás, defenzív long, short/hedge, semmit."""

from __future__ import annotations

from macro_regime.branches import BRANCH_KEYS, score_branches
from macro_regime.classify import classify
from macro_regime.models import FeatureSnapshot

from test_classify import _base


def _score(features: FeatureSnapshot, **kwargs) -> dict:
    result = classify(features)
    params = dict(
        regime=result.regime,
        structure=result.signals["structure"],
        vol_phase=result.signals["vol_phase"],
        trade_worthiness_pct=result.trade_worthiness_pct,
        risk_environment=result.risk_environment,
    )
    params.update(kwargs)
    return score_branches(features, **params)


def _assert_unit_interval(payload: dict) -> None:
    for key in BRANCH_KEYS:
        assert 0.0 <= payload[key] <= 1.0
    for value in payload["sleeves"].values():
        assert 0.0 <= value <= 1.0


def test_scores_stay_inside_zero_and_one():
    payload = _score(_base())
    _assert_unit_interval(payload)
    assert set(BRANCH_KEYS).issubset(payload)
    assert payload["primary"] in {*BRANCH_KEYS, "none"}


def test_risk_on_trend_buys_equity():
    payload = _score(_base())
    assert payload["buy_equity"] >= 0.70
    for key in ("wait", "defensive_long", "short_hedge", "do_nothing"):
        assert payload[key] < 0.45
    assert payload["primary"] == "buy_equity"
    assert classify(_base()).branches["primary"] == "buy_equity"
    assert set(payload["scores"]) == set(BRANCH_KEYS)


def test_vol_crush_event_day_prefers_doing_nothing():
    """A 2026-11-12-es kimenet: vol crush, chop, PPI holnap, index le, olaj és arany is le."""
    features = _base(
        vix=18.37,
        vix_sma20=21.0,
        vix_5d_pct=-0.348,
        vvix=90.47,
        vix3m=19.24,
        vix_term_ratio=0.955,
        spx_trend=-1.0,
        ndx_trend=-1.0,
        rut_trend=0.21,
        spx_er=0.068,
        ndx_er=0.169,
        rut_er=0.187,
        spx_5d_pct=-0.009,
        spx_20d_pct=-0.013,
        breadth_rsp_vs_spy_20d=0.0625,
        breadth_iwm_vs_spy_20d=0.0559,
        hy_oas=3.34,
        hy_oas_20d_change=0.23,
        hyg_vs_lqd_20d=-0.0043,
        dxy_20d_pct=0.0086,
        oil_20d_pct=-0.124,
        gold_20d_pct=-0.053,
        yield_10y_20d_change=-0.36,
        move=103.6,
        pcr=1.15,
        event_risk="high",
        days_to_next_high_event=0,
    )
    payload = _score(features)
    _assert_unit_interval(payload)
    assert payload["do_nothing"] >= 0.80
    assert payload["wait"] >= 0.65
    assert payload["wait"] < payload["do_nothing"]
    assert 0.20 <= payload["defensive_long"] < 0.50
    assert 0.05 < payload["short_hedge"] < 0.45
    assert payload["sleeves"]["energy"] <= 0.10
    assert payload["sleeves"]["precious_metals"] < 0.20
    assert payload["sleeves"]["value_rotation"] >= payload["sleeves"]["energy"]
    assert payload["buy_equity"] < 0.35
    assert payload["primary"] == "do_nothing"
    assert "wait" in payload["active"]


def test_confirmed_downtrend_can_be_a_short():
    features = _base(
        vix=24.0,
        vix_sma20=18.0,
        vix_5d_pct=0.22,
        vvix=110.0,
        vix_term_ratio=1.08,
        spx_trend=-0.95,
        ndx_trend=-0.90,
        rut_trend=-0.80,
        spx_er=0.50,
        ndx_er=0.48,
        rut_er=0.45,
        spx_5d_pct=-0.03,
        spx_20d_pct=-0.06,
        breadth_rsp_vs_spy_20d=-0.03,
        breadth_iwm_vs_spy_20d=-0.025,
        hy_oas=4.2,
        hy_oas_20d_change=0.42,
        hyg_vs_lqd_20d=-0.02,
        oil_20d_pct=-0.02,
        gold_20d_pct=0.01,
        dxy_20d_pct=0.02,
        event_risk="low",
        days_to_next_high_event=12,
    )
    payload = _score(features)
    _assert_unit_interval(payload)
    assert payload["short_hedge"] >= 0.70
    assert payload["buy_equity"] < 0.40
    assert payload["do_nothing"] < 0.40
    assert payload["primary"] == "short_hedge"


def test_value_and_oil_rotation_without_an_event():
    features = _base(
        vix=16.2,
        vix_sma20=16.5,
        vix_5d_pct=-0.02,
        vix_term_ratio=0.98,
        spx_trend=-0.55,
        ndx_trend=-0.60,
        rut_trend=0.45,
        spx_er=0.20,
        ndx_er=0.19,
        rut_er=0.28,
        spx_5d_pct=-0.004,
        spx_20d_pct=-0.02,
        breadth_rsp_vs_spy_20d=0.045,
        breadth_iwm_vs_spy_20d=0.04,
        hy_oas_20d_change=-0.05,
        hyg_vs_lqd_20d=0.004,
        oil_20d_pct=0.07,
        gold_20d_pct=0.03,
        dxy_20d_pct=-0.01,
        yield_10y_20d_change=-0.08,
        event_risk="low",
        days_to_next_high_event=8,
    )
    payload = _score(features)
    _assert_unit_interval(payload)
    assert payload["defensive_long"] >= 0.60
    assert payload["sleeves"]["energy"] >= 0.50
    assert payload["sleeves"]["value_rotation"] >= 0.50
    assert payload["short_hedge"] < 0.45
    assert payload["buy_equity"] < payload["defensive_long"]
    assert payload["do_nothing"] < 0.40
    assert payload["primary"] == "defensive_long"


def test_panic_forces_doing_nothing():
    features = _base(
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
        days_to_next_high_event=0,
        oil_20d_pct=-0.08,
        gold_20d_pct=0.04,
    )
    result = classify(features)
    payload = result.branches
    assert result.regime == "panic"
    _assert_unit_interval(payload)
    assert payload["primary"] == "do_nothing"
    assert payload["do_nothing"] >= 0.86
    assert payload["short_hedge"] <= 0.30
    assert payload["defensive_long"] <= 0.25
    assert payload["buy_equity"] <= 0.08
