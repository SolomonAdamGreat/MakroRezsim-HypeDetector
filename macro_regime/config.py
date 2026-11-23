"""Ticker-ek, küszöbök és naptár-konstansok."""

from __future__ import annotations

from datetime import date

YAHOO_TICKERS: dict[str, str] = {
    "vix": "^VIX",
    "vvix": "^VVIX",
    "vix3m": "^VIX3M",
    "spx": "^GSPC",
    "ndx": "^NDX",
    "rut": "^RUT",
    "tnx": "^TNX",
    "fvx": "^FVX",
    "tyx": "^TYX",
    "irx": "^IRX",
    "dxy": "DX-Y.NYB",
    "oil": "CL=F",
    "gold": "GC=F",
    "hyg": "HYG",
    "lqd": "LQD",
    "spy": "SPY",
    "rsp": "RSP",
    "iwm": "IWM",
    "tlt": "TLT",
}

CBOE_PCR_URLS = (
    "https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/totalpc.csv",
    "https://www.cboe.com/publish/scheduledtask/mktdata/datahouse/totalpc.csv",
)

FRED_SERIES: dict[str, str] = {
    "move": "MOVE",
    "hy_oas": "BAMLH0A0HYM2",
    "ig_oas": "BAMLC0A0CM",
    "dgs2": "DGS2",
    "dgs10": "DGS10",
    "t10y2y": "T10Y2Y",
}

FRED_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"

CALENDAR_URLS = (
    "https://nfs.faireconomy.media/ff_calendar_thisweek.json",
    "https://cdn-nfs.faireconomy.media/ff_calendar_thisweek.json",
)

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; MacroRegimeAnalyzer/1.0; "
        "+https://github.com/local/macro-regime)"
    ),
    "Accept": "application/json,text/csv,*/*",
}

YAHOO_PERIOD = "1y"
YAHOO_INTERVAL = "1d"

# FOMC döntésnapok (a 2 napos ülés második napja).
FOMC_DECISION_DATES: tuple[date, ...] = (
    date(2025, 1, 29),
    date(2025, 3, 19),
    date(2025, 5, 7),
    date(2025, 6, 18),
    date(2025, 7, 30),
    date(2025, 9, 17),
    date(2025, 10, 29),
    date(2025, 12, 10),
    date(2026, 1, 28),
    date(2026, 3, 18),
    date(2026, 4, 29),
    date(2026, 6, 17),
    date(2026, 7, 29),
    date(2026, 9, 16),
    date(2026, 10, 28),
    date(2026, 12, 9),
)

FOMC_SEP_DATES = {
    date(2025, 3, 19),
    date(2025, 6, 18),
    date(2025, 9, 17),
    date(2025, 12, 10),
    date(2026, 3, 18),
    date(2026, 6, 17),
    date(2026, 9, 16),
    date(2026, 12, 9),
}

HIGH_EVENT_PATTERNS: tuple[tuple[str, str], ...] = (
    ("fomc", "FOMC"),
    ("federal funds", "FOMC"),
    ("interest rate decision", "FOMC"),
    ("fed interest rate", "FOMC"),
    ("fed chair", "Fed"),
    ("powell", "Fed"),
    ("monetary policy", "Fed"),
    ("consumer price", "CPI"),
    ("cpi", "CPI"),
    ("producer price", "PPI"),
    ("ppi", "PPI"),
    ("non-farm", "NFP"),
    ("nonfarm", "NFP"),
    ("non farm", "NFP"),
    ("payroll", "NFP"),
    ("unemployment rate", "NFP"),
    ("average hourly earnings", "NFP"),
)

USD_COUNTRIES = {"USD", "US", "UNITED STATES"}
