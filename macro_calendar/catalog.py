"""Eseménytípusok súlya és az, hogy a vártnál alacsonyabb adat jó hír-e a részvénynek.

A közelségi görbe szabály, nem historikus illesztés. P0 eseménynél a kockázat
az esemény napján 1, nyolc nappal előtte 0.
"""

from __future__ import annotations

PRIORITY_WEIGHT = {"P0": 1.0, "P1": 0.62, "P2": 0.35, "P3": 0.15}

# Ennyi napnál a közelség 0-ra csökken.
PROXIMITY_WINDOW_DAYS = {"P0": 8, "P1": 5, "P2": 2, "P3": 1}

CATEGORY_PRIORITY = {
    "FOMC": "P0",
    "CPI": "P0",
    "CPI_CORE": "P0",
    "PCE": "P0",
    "PCE_CORE": "P0",
    "NFP": "P0",
    "UNEMPLOYMENT": "P0",
    "ELECTION": "P0",
    "PPI": "P1",
    "ISM": "P1",
    "GDP": "P1",
    "RETAIL": "P1",
    "ADP": "P1",
    "JOLTS": "P1",
    "CLAIMS": "P1",
    "EIA": "P1",
    "ECB": "P2",
    "BOJ": "P2",
    "Fed": "P3",
}

# Ezeknél a vártnál alacsonyabb tényadat kedvez a részvénynek (kisebb infláció,
# alacsonyabb munkanélküliség, kevesebb segélykérelem, alacsonyabb kamat).
LOWER_IS_BETTER = {"CPI", "CPI_CORE", "PCE", "PCE_CORE", "PPI", "UNEMPLOYMENT", "CLAIMS", "FOMC"}

# Ezeknél a vártnál magasabb tényadat a szigorúbb Fed felé mutat, ezért nem pattanás.
HOT_LABOR_IS_ADVERSE = {"NFP", "ADP"}
