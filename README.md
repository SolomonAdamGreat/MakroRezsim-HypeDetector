# Makrorezsim, naptár és hype-detektor

Szabályalapú program. Nem hív nyelvi modellt, és nem ad vételi vagy eladási megbízást. Azt mondja meg, milyen a piaci környezet, mennyire közelít egy veszélyes makroadat, és a megadott papírok közül kinél látszik kialakuló figyelem.

Egy teljes futás: `python run.py`. Ez a rezsimet, a naptárat és a `stocks.txt` hype-listáját együtt lefuttatja.

## Megvan

### Makrorezsim (`macro_regime`, `python run.py`)

Letölti a napi árat, hozamot, hitelkockázati felárat és a naptárat (Yahoo, FRED, opciós put/call, heti gazdasági naptár). Ebből rezsimet címkéz, kereskedési alkalmasságot ad 0–100 között, és öt ágra 0–1 pontot számol:

- részvényvétel most
- kivárás
- defenzív / ellentétes long (olaj, nemesfém, value/small-cap)
- short / hedge
- semmit nem csinálni

A kimenet `output/latest.json`.

### Makronaptár (`macro_calendar`, `python run_calendar.py`)

Külön is fut. Végigmegy a követett eseményeken (FOMC, CPI, PCE, NFP, munkanélküliség, választás, és néhány további makroadat). Megmondja, hogy az esemény előtt vagy után vagyunk, hány nap van hátra, és ha van várakozás meg tényadat, milyen a meglepetés.

Két számot ad: esemény előtti kockázat (0–1, közel és fontos eseménynél magas), és irány (−1 és +1 között). Veszélyes adat előtt a részvényvételt csökkenti és a kivárást növeli. Jó vagy várt adat után a visszapattanás felé tol. Önmagában nem short jel. A teljes futásban ez az `event_analysis` mező, és beleszól az öt ágba.

### Hype-detektor (`hype_detector`, `python run_hype.py`)

Külön is fut, egy papírra is: `python run_hype.py NVDA`. A teljes futás a `stocks.txt` listáját nézi végig, ETF-et is. A jel a forgalom a saját 20 napos átlagához képest, a rövid távú ár, és a friss hírek (Yahoo, ha az nem elérhető, Google hírek).

Két számot ad: kialakuló figyelem, és annak az esélye, hogy 1–5 napon belül hype lesz. Mindkettő 0–1. ETF-nél ugyanaz a szám témát vagy tőkeáramlást jelent, nem egy cég sztoriját. A kimenet `output/hype_latest.json`.

## Még nincs meg

- Egy döntés, ami a rezsim ágát, a naptárat és a hype-pontot egy papírra összerakja, és megmondja, azt vegye-e meg.
- A hype-pont még nem módosítja az öt ágat.
- A naptár nem történeti árreakciókból tanul. Nincs benne esemény utáni SPY/QQQ/VIX megerősítés, napon belüli 15–60 perces reakció, egyedi eredménybeszámoló, állampapír-aukció, geopolitika, OPEX, COT vagy szezonális naptár.
- A defenzív ág nem pontoz hadiipart és nagykereskedelmet, mert nincs rá külön sorozat.
- Nincs backtest. A 0–1 számok szabályok, nem mért gyakoriságok.
- A hype nem olvas Redditet vagy más közösségi tűzfalat.
