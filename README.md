# Quantum stocks

Static page: price, % off 52-week high, debt, cash, monthly burn, cash runway and 1-year open-market insider trades for a fixed list of quantum stocks, plus upcoming quantum listings and symbol changes.

- `index.html` – the page. Reads `data/screen.json` and `data/pipeline.json`.
- `scripts/build.py` – pulls FMP (Yahoo Finance as a price fallback), applies `data/overrides.json`, writes `data/screen.json`.
- `.github/workflows/update.yml` – runs the build each weekday morning (and when the override or pipeline files change) and commits the result. Needs the repository secret `FMP_API_KEY`.
- `data/overrides.json`, `data/pipeline.json` – maintained by a Claude scheduled task, which also keeps the Claude version of this dashboard current.

Ticker list: `TICKERS` in `scripts/build.py`.
