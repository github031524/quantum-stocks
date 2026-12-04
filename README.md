# Quantum stocks

Static page: price, % off 52-week high, debt, cash, monthly burn, cash runway and 1-year open-market insider trades for a fixed list of quantum stocks, plus upcoming quantum listings and symbol changes.

- `index.html` – the page. The published copy has the day's data sealed inside it behind a password (AES-GCM, key from the password via PBKDF2); the browser unlocks it.
- `scripts/render.py` – seals the data into `site/index.html`. Needs the repository secret `PAGE_PASSWORD`.
- `scripts/build.py` – pulls FMP (Yahoo Finance as a price fallback), applies `data/overrides.json`, writes `data/screen.json`.
- `.github/workflows/update.yml` – runs the build each weekday morning (and when the override or pipeline files change) and publishes the sealed page with GitHub Pages (source: GitHub Actions). The day's numbers are not saved in the repo; only `data/status.json` (time and counts). Needs the repository secrets `FMP_API_KEY` and `PAGE_PASSWORD`.
- `data/overrides.json`, `data/pipeline.json` – maintained by a Claude scheduled task, which also keeps the Claude version of this dashboard current.

Ticker list: `TICKERS` in `scripts/build.py`.
