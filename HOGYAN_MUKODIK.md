# Piaci / makro rezsim réteg elemző — működés

Ez egy **szabályalapú Python program**. Nem hív LLM-et, nincs lokális modell, nincs GPU-igény.

A `summary_hu` szöveg **nem mesterséges intelligenciától jön**. A program a kiszámolt címkéket (rezsim, risk-on/off, VIX, eseménykockázat, kereskedési %) egy előre megírt magyar mondatsablonba helyettesíti be. Ugyanaz a futtatás ugyanazokkal a számokkal mindig ugyanazt a szöveget adja.

## Mi kell hozzá

- Python 3.10+
- internet (Yahoo Finance, FRED, opciós lánc, opcionálisan gazdasági naptár)
- saját virtuális környezet ebben a mappában (ne egy másik projekt `.venv`-jét használd)

API-kulcs, GPU, CUDA, Ollama, OpenAI **nem kell**. CPU-n fut, pár másodperc.

```powershell
cd D:\OpciosKereskedoBot\MacroRezsimElemzo
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python run.py
```

Ha a promptban `(.venv) (base)` látszik, de `requests` hiányzik, az általában **másik mappa** venv-je. Kapcsold ki (`deactivate`), majd ebben a mappában aktiváld a fenti `.venv`-et.

Kimenet:

- `output/latest.json` — mindig a legutóbbi futás
- `output/regime_YYYY-MM-DD_HHMMSS.json` — időbélyeges másolat

## Hogyan fut le egy elemzés

```
internetes adatok  →  számszerű feature-ök  →  szabályok (rezsim / %)  →  JSON
     sources.py            features.py              classify.py           pipeline.py
```

1. `sources.py` letölti a nyers idősorokat és a naptárat.
2. `features.py` ebből számol: VIX-szint, 20 napos átlag, trend-score, breadth, credit, eseménykockázat.
3. `classify.py` küszöbökkel címkéz (pánik, chop, risk-on, stb.), majd pontszámot ad a kereskedési alkalmasságra.
4. Ugyanitt készül a `summary_hu`: szótár + f-string, nem modell.
5. `pipeline.py` kiírja a JSON-t.

## Honnan jönnek az adatok

| Amit kértél | Forrás | Ticker / sorozat | Megjegyzés |
|---|---|---|---|
| VIX | Yahoo Finance | `^VIX` | napi záró |
| VVIX | Yahoo | `^VVIX` | vol-of-vol |
| VIX term structure | Yahoo | `^VIX3M` | VIX / VIX3M |
| SPX / NDX / RUT | Yahoo | `^GSPC`, `^NDX`, `^RUT` | trend + efficiency ratio |
| Breadth | Yahoo ETF-ek | `RSP` vs `SPY`, `IWM` vs `SPY` | equal-weight és small-cap részvétel |
| Put/call | CBOE CSV, ha friss; különben Yahoo opciós volume | SPY + QQQ + IWM put/call volume | a hivatalos CBOE historical CSV jelenleg 2019-nél megáll |
| Bond yieldök | Yahoo + FRED | `^TNX`/`^FVX`/`^TYX`, FRED `DGS2`/`DGS10`/`T10Y2Y` | 2s10s spread FRED-ről |
| DXY | Yahoo | `DX-Y.NYB` | |
| Olaj | Yahoo | `CL=F` | WTI futures |
| Arany | Yahoo | `GC=F` | |
| MOVE | FRED `MOVE`, ha nincs: 10Y hozam 20 napos realizált vol | proxy, ha a FRED 404-et ad | |
| Credit spreadek | FRED + Yahoo | `BAMLH0A0HYM2` (HY OAS), `BAMLC0A0CM` (IG OAS), `HYG` vs `LQD` | |
| Gazdasági naptár | ForexFactory nemhivatalos JSON | CPI / PPI / NFP / Fed | 429 esetén kieshet |
| FOMC | beégetett Fed-naptár 2025–2026 | döntésnapok | naptárkieséskor is megmarad |
| NFP fallback | a hónap első péntekje | csak ha a naptár nem hoz NFP-t | |

Ha egy forrás hiányzik, a futás **nem áll le**. A JSON `data_quality.missing` / `warnings` mezőjében ott lesz, és a többi adatból megy tovább az osztályozás.

## Honnan jön a `summary_hu`

A `macro_regime/classify.py` `_summary_hu()` függvénye. Nagyjából ez történik:

1. A program már eldöntötte: `regime=mixed`, `risk_environment=risk_off`, `volatility_state=normal`, `event_risk=high`, `trade_worthiness_pct=32`.
2. Ezeket magyarra fordítja egy szótárral: `mixed` → „kevert / átmeneti”, `normal` → „normál”, stb.
3. Behelyettesíti a VIX számot és a közeli eseményt (`FOMC:2026-09-16`).
4. Összerak egy fix mondatot.

Nincs ChatGPT, nincs helyi LLM, nincs modell-letöltés. CPU-n, sima Python stringművelet.

## Hogyan dől el a rezsim és a %

Nem „érzés”, hanem küszöbök.

**Volatilitás** a VIX-ből: crush / low / normal / elevated / high / panic, plusz expanding vs crush (VIX vs 20 napos átlag).

**Szerkezet** az SPX/NDX/RUT efficiency ratio-jából és trend-score-jából: `trend`, `chop` vagy `mixed`.

**Risk-on / risk-off** súlyozott pont: részvénytrend, breadth, HYG/LQD, HY OAS, VIX iránya, DXY, arany, put/call.

**Eseménykockázat:** CPI / PPI / NFP / FOMC döntés ma, tegnap vagy holnap → `high`; 2–3 napon belül → `medium`.

**Kereskedési %** 72-es alapról indul, és levon/hozzáad:

- pánik, magas vol, chop, risk-off, közeli FOMC/CPI → levon
- tiszta trend + risk-on + alacsony vol → hozzáad

A 32% a példában nagyjából így jött ki: vegyes szerkezet (−6), risk-off (−10), magas eseménykockázat FOMC miatt (−24) a 72-es alapról. 22–39 között a szabály `defensive_only` és `risk_multiplier=0.2`.

## A JSON mezők jelentése

| Mező | Mit jelent |
|---|---|
| `regime` | összkép: pl. `mixed`, `high_vol_chop`, `risk_on_trend`, `panic` |
| `risk_environment` | `risk_on` / `risk_off` / `mixed` / `panic` |
| `volatility_state` | VIX-állapot |
| `event_risk` | makro-adat / FOMC közelsége |
| `trade_permission` | `full_size`, `reduced_size`, `defensive_only`, `stand_down` |
| `risk_multiplier` | méret: 1.0 = teljes, 0.2 = védekező, 0.0 = ne kereskedj |
| `trade_worthiness_pct` | 0–100, mennyire támogatja a rezsim az iránykereskedést |
| `defensive_bias_pct` | 100 − a fenti: oldal / hedge / kimaradás felé |
| `recommended_stance` | `trade` / `reduce` / `sideways_or_hedge` / `stand_down` |
| `signals` | a döntés mögötti nyers számok |
| `market_snapshot` | letöltött utolsó árak |
| `data_quality` | hiányzó források és figyelmeztetések |

## Amit ez a rendszer nem csinál

- Nem jósol árat, nem választ konkrét opciós stratégiát.
- Nem „értelmezi” a híreket egy modellel, csak naptár + számok.
- Az adatok jellemzően **napi záró** (Yahoo/FRED), nem tick-szintű live feed. Futures (olaj, arany, DXY) lehet frissebb, mint a részvényzáró.
