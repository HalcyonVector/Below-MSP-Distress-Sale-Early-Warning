# Below MSP: Where India's Mandis Pay Farmers Less Than the Support Price

How much farm produce is sold below India's Minimum Support Price, where, and which mandis are about to slip under it? This project joins daily mandi price and arrival reports from Agmarknet, data.gov.in and Ashoka CEDA with the official MSP schedule for all 22 mandated crops, screens out stale and repeated quotes, and measures the arrival-weighted share of grain sold below MSP and the rupee shortfall it costs farmers. On top of that tracker sit 7- and 14-day warnings: LightGBM models trained on rolling seasons rank the mandis whose quotes are at or above MSP today by their chance of crossing below it, and each day's warning list is frozen with a SHA-256 receipt so it can be scored honestly once the target day arrives.

Built with Python (pandas, LightGBM, scikit-learn, FastAPI, SQLite) for the data and models, and React 19 with Astryx and hand-drawn SVG charts for the tracker page.

> **What it's for:** see, on the latest report days, how much of India's mandi produce changed hands below the price the government promises, who carries that gap, and which mandis the models expect to fall below it next week, with the evidence to check whether those warnings were any good.

Live demo: [halcyonvector.github.io/Below-MSP-Distress-Sale-Early-Warning](https://halcyonvector.github.io/Below-MSP-Distress-Sale-Early-Warning/)

![The opening rate board: a chalkboard in a wooden frame hung on a limewashed wall with the headline 17% of mandi produce sold below MSP, and the five crops with the largest gap (paddy, groundnut, ragi, bajra and urad) chalked with their MSP, arrival-weighted mandi rate and below-MSP share, above a total shortfall of 15.72 crore rupees](docs/screenshots/hero-rate-board.jpg)

![The 7-day warnings painted on a mustard mandi notice board with a maroon border: the headline that about 13 of 1,235 mandi quotes could slip below MSP by 29 December 2026, beside the mandis with the highest crossing probabilities, led by Budhar APMC wheat at 11.8%](docs/screenshots/warning-notice-board.jpg)

---

## Disclaimer

This is an independent learning project, not an official statistic or a trading signal. Modal mandi quotes are a proxy for what farmers actually receive, arrival quantities are reported unevenly, and sales outside regulated mandis are invisible here. The live window shown on the page covers only a few report days, so its shares describe those days, not a season. Warnings are probabilities from a backtested model and most of them will not come true. For policy or procurement decisions, use the Department of Agriculture, CACP and FCI publications linked below.

---

## Findings

From the live Agmarknet reports for 18 to 22 December 2026, kept in the daily archive. Each mandi and crop counts once, at its latest quote in that window:

- **16.6% of matched mandi arrivals sold below MSP** across 3,682 mandi-crop quotes for 17 MSP crops in 1,492 mandis in 23 states. The shortfall against MSP comes to **₹15.72 crore** on **529,227 quintals** sold below it. All but three quotes had a matched arrival quantity.
- **Paddy carries the largest rupee gap, but other crops are far worse off.** 13.8% of paddy arrivals were below MSP, worth ₹5.15 crore, and its arrival-weighted median quote sat exactly at MSP (₹2,441). Groundnut (79% below, ₹3.40 crore), bajra (82%, ₹1.39 crore), urad (77%, ₹1.04 crore) and moong (85%, ₹0.80 crore) sold mostly under the line, and almost every quintal of ragi did (99.8%, ₹1.62 crore).
- **The gap has a few centres.** Uttar Pradesh paddy alone is ₹3.06 crore, with 43% of its arrivals below MSP. Karnataka ragi (₹1.57 crore, all of it below) and Gujarat groundnut (₹1.35 crore, 82% below) come next.
- **The gap is spread across districts.** Of 362 districts that sent quotes, the ten largest hold 28% of the shortfall, four of them in Madhya Pradesh. Bahraich in Uttar Pradesh (₹0.69 crore, 95% of arrivals below MSP), Bellary and Vijayanagara in Karnataka (₹0.63 crore) and Jabalpur (₹0.62 crore) lead.
- **Many quotes sit just above the line.** 241 quotes were within 1% above MSP, which is the population the warning model watches most closely.
- **Crossings are rare, so the warnings are modest.** The models cover paddy, wheat and maize, the crops with enough history. In the list issued on 22 December 2026, of 1,235 such quotes at or above MSP, the 7-day model expects about 13 to cross below it by 29 December 2026. The highest single probability is 11.8% (Budhar APMC, wheat).
- **The crossing model beats persistence where it matters.** In rolling-season backtests on the CEDA archive (2022-04-01 to 2025-09-30), when only 10% of eligible quotes can be flagged each day, crossing LightGBM catches **44.9%** of new 7-day drops below MSP against **16.5%** for persistence. At 14 days the crossing blend catches 44.5% against 16.8%.
- **Persistence is still hard to beat on calibration.** On the general benchmark at 7 days LightGBM ranks best (AUROC 0.880), but persistence keeps the lowest Brier score (0.095) and the lowest gap error (MAE ₹70.65 per quintal), so the live list uses persistence for quotes already below MSP.
- **Some mandis are chronically below.** Across 7,067 quote days in six CEDA history panels, Bhopal gram sat below MSP on 63% of the days it reported.

---

## Features

### Tracker

- Arrival-weighted share below MSP and shortfall in ₹ crore, by crop, state, crop-state and mandi, from one representative quote per mandi, crop and day.
- MSP matching by crop, variant, grade and marketing season (kharif from 1 October, rabi from 1 April, jute 1 July, copra 1 January), with ineligible and unknown grades excluded and counted.
- A quality screen that drops runs of identical quotes and flags implausibly flat arrivals, with the flagged share published beside each estimate.

### Warnings and models

- 7-day crossing LightGBM and 14-day crossing blend for quotes at or above MSP; persistence for quotes already below, and as the fallback until a horizon has enough historical crossings.
- Features from trailing prices and gaps, reporting recency, arrival surges against last year, neighbouring mandis, days into harvest, rainfall anomalies and procurement pace, all cut at publication dates so no future data leaks in.
- Rolling-season backtests with AUROC, PR-AUC, Brier score, reliability bins, gap MAE, and recall and precision at fixed daily alert budgets.
- Daily SHA-256 receipts that freeze each warning list, then lock outcomes after a three-day grace period for live scoring.

### Tracker page

- The look comes from a walk through a mandi yard. The page is the limewashed wall of the auction shed, and each section is a thing found there. A chalk rate board in a wooden frame shows the MSP, mandi rate and below-MSP share of the five crops with the largest gap, with the rest summed in one line. Every latest quote is heaped as a grain on blue tarpaulins laid over the red-oxide cement floor, against the painted MSP line, with a pointer readout for any grain. The district map is a survey sheet taped to the wall, the ledger is a bahi-khata open on the munim's desk, the warnings are painted on a mustard notice board, and the footer is the godown shutter.
- A district survey map of the below-MSP share, with the ten districts that hold most of the gap.
- A godown stack of the ten state crops with the largest gap (together 71% of it), each lot twenty jute sacks on a pallet with one sack per 5% of its arrivals and vermilion for the share sold below MSP, the mandi ledger set as a bahi-khata, the warning receipt as a weighbridge slip, and the history calendar as a chalk register.
- The 12 states with the most arrivals, a searchable and filterable mandi ledger, the 7- and 14-day warning lists with their receipt, a weekly history calendar for each CEDA panel, and the model's recall and calibration charts.
- Animations: grains pour onto the floor on load (ordered by distance from the MSP line), the warning list rises in on each toggle, and the recall bars tween when the horizon changes. All are switched off under reduced motion.

---

## Data Source

| Source | What it provides |
|---|---|
| [Agmarknet](https://agmarknet.gov.in/) | Daily mandi modal prices and arrivals from the public market dashboard and report downloads, with variety and grade where reported |
| [data.gov.in mandi prices](https://www.data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi) | The Open Government Data daily price feed (needs a free API key) |
| [Ashoka CEDA Agri-Market portal](https://agmarknet.ceda.ashoka.edu.in/) | Historical daily prices and quantities for backfill and model training. CEDA data is credited per its [terms](https://ceda.ifre.org.in/api-terms-conditions/) |
| [PIB MSP releases](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2148518) and [CACP](https://cacp.da.gov.in/) | The bundled MSP schedule for 22 crops from the 2021 season, with variant rates and source URLs |
| [IMD district rainfall](https://nwdp.nwic.gov.in/dataset/rainfall-daily-imd/resource/8752174f-1d17-4aaf-8058-2eb396f50157) | Daily actual and normal district rainfall for the anomaly features |
| [FCI procurement reports](https://fci.gov.in/statistical-data/wheat) | Procurement pace, imported as CSV with publication dates |
| [geoBoundaries](https://www.geoboundaries.org/) | India district outlines (gbOpen IND ADM2, 2021, ODbL 1.0) for the map. Districts created since 2021 are drawn inside the district they were carved from |

**Cleaning and joining.** Raw fetches are stored with content hashes, URLs, fetch times and licence notes. Market names are normalised to `state/district/market` (with an optional verified concordance for cross-source names). Units are converted to ₹ per quintal and quintals. A CEDA commodity-level arrival is paired with a price only when that day has one compatible price stratum. The share is below-MSP matched quintals divided by eligible matched quintals, and the shortfall is the sum of positive per-quintal gaps times matched arrivals, divided by 10 million for ₹ crore. A missing denominator gives null rather than zero.

---

## Tech Stack

- **Analysis and models:** Python 3.12, pandas, PyArrow, LightGBM, scikit-learn
- **Storage and API:** SQLite archive, FastAPI and Uvicorn for a read-only snapshot API
- **Publishing:** Hugging Face Hub for the dataset and receipt commits, GitHub Actions for the daily run, GitHub Pages for the site
- **Tracker page:** React 19, TypeScript, Vite, Astryx components and theme, inline SVG charts and map, Khand, Kalam and Public Sans

---

## Prerequisites

- Python 3.12
- Node.js 20 or later (for the tracker page)
- Optional: a data.gov.in API key, and a Hugging Face account for the daily checkpoint

---

## Quick Start

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e '.[test,publish]'
python -m pytest
```

Collect a day, issue warnings and export a snapshot:

```powershell
below-msp collect-agmarknet --day 2026-12-18 --commodity-id 1 --commodity-id 2 --commodity-id 4
below-msp issue
below-msp export --as-of 2026-12-18
```

Backfill history from CEDA (state, district and commodity IDs) and run the backtests:

```powershell
below-msp backfill-ceda --select 3:41:1 --start 2023-04-01 --end 2024-03-31
below-msp benchmark --start 2023-04-01 --end 2025-09-30 --out var/backtest.json --report var/comparison.md
below-msp --db var/ceda-expanded.sqlite crossing-benchmark --start 2022-04-01 --end 2025-09-30 --out var/crossings/backtest.json --report var/crossings/comparison.md
```

Seed a live archive with history, so the crossing models have training cases from day one:

```powershell
below-msp --db var/live.sqlite merge var/ceda-expanded.sqlite
```

Build the page data and run the tracker page. After editing `mandiTheme.ts`, rebuild the theme with `npx astryx theme build src/themes/mandi/mandiTheme.ts`:

```powershell
below-msp site-data --snapshot public-data
cd site; npm install; npm run dev
```

`site-data` reads the committed model and history summary in `site/reference/model.json` and the district outlines in `site/reference/districts.json`. To rebuild the outlines, download `geoBoundaries-IND-ADM2_simplified.geojson` from geoBoundaries and run `below-msp site-map <file>`. Pass `--history-db`, `--benchmark` and `--crossings` to rebuild that summary from your own archive and backtests. Verify a receipt with `below-msp verify-warning public-data/snapshots/<snapshot>/receipts/<issue-date>.json --sha256 <published-sha>`, and serve the snapshot API with `below-msp serve` (OpenAPI at `/docs`).

---

## Project Structure

```
below_msp/            Python package
  sources.py          Agmarknet, data.gov.in, CEDA, IMD and CSV collectors
  normalize.py        Market IDs, units and MSP matching
  store.py            SQLite archive, fetch lineage and archive merge
  tracker.py          Arrival-weighted share, shortfall and the quality screen
  features.py         Leak-free feature rows for each issue date
  model.py            Baselines, LightGBM and rolling-season evaluation
  crossings.py        Crossing classifiers and alert-budget metrics
  warnings.py         Daily issue, receipts and outcome locking
  publish.py          Snapshot export with a manifest of hashes
  report.py           Markdown benchmark comparison
  site.py             Compact data for the tracker page
  geo.py              District outlines and name matching for the map
  api.py, state.py, cli.py
  reference/          MSP schedule CSV
site/                 Tracker page (React, Astryx)
  src/sections/       Hero, Yard, DistrictMap, StateBoard, Ledger, Warnings, History, Model, Method, Footer
  src/themes/mandi/   Theme source and its built files
  prerender.js        Writes the page's text and charts into the built page
  reference/          Committed backtest summary (model.json) and district outlines (districts.json)
tests/                pytest suite
docs/screenshots/     README screenshots
.github/workflows/    Daily collection, warning issue and Pages build
```

---

## Architecture

1. **Collect.** Each source writes raw bytes, their SHA-256 and parsed observations to SQLite. Re-running a fetch is idempotent, and `merge` copies fetches from another archive without duplicating them.
2. **Track.** Observations are matched to MSP, screened, reduced to one representative quote per mandi, crop and day, and aggregated with arrival weights.
3. **Warn.** Features are built only from data published before the issue date. The live models train on all matured outcomes, score today's quotes, and the batch is frozen as canonical JSON with a SHA-256 receipt. Outcomes are locked after three grace days.
4. **Export.** An immutable snapshot (JSON and Parquet with a manifest of hashes) is written before the current manifest is replaced. `site-data` reduces it to one compact JSON file for the page.
5. **Daily run.** A GitHub Actions job restores the archive from a private Hugging Face checkpoint, collects recent days, issues warnings, checkpoints the archive, builds the page and deploys it to GitHub Pages. It is gated by the `RUN_DAILY_PIPELINE` repository variable and needs `STATE_HF_REPO`, `HF_TOKEN` and `SOURCE_CONTACT` set. With `DATASET_HF_REPO` set, it also publishes the processed tables and every warning receipt to the public [Sagnik606/below-msp-distress-sale](https://huggingface.co/datasets/Sagnik606/below-msp-distress-sale) dataset, whose commit history timestamps each receipt independently. Each run takes a few minutes, which fits a public repository's Actions allowance.
6. **Page.** A static Vite build. It writes the text, the charts and the data they use from `site.json` into the page itself, so everything can be read before any script runs. Only the district outlines load afterwards. A push that changes the site or the package starts the same daily pipeline, so the page is always built from fresh data. Its materials come from the mandi itself: the slate and wooden frame of a rate board, blue tarpaulins, jute sacks, a bahi-khata and a weighbridge slip, with vermilion always meaning below MSP and grain gold at or above it.

---

## Testing or Validation

- `python -m pytest` runs 15 tests: arrival weighting and MSP grade matching, repeated-quote screening, single use of CEDA aggregate quantities, source pagination and resumable backfills, feature availability cut-offs, benchmark label cut-offs, crossing alert budgets and fallbacks, snapshot receipts with fixed outcomes, the archive merge, and district matching for renamed and shared district names.
- Model quality is validated by rolling-season backtests that train only on outcomes available before each test season, with the persistence baseline scored on the same cases.
- The page was checked with `tsc`, a production build, `astryx doctor`, the Hallmark slop linter, the Web Interface Guidelines and an unslop pass, and in the browser at 1280 px and 375 px widths with no horizontal overflow.

---

## Honest Limitations

- Modal quotes are not transaction prices, and many farmers sell outside regulated mandis, so the share describes reported mandi trade only.
- Arrival quantities are missing or unreliable for some mandis. Quotes without a matched quantity do not count toward the share.
- The live window is a few report days, refreshed by the daily run once it is configured. Shares and shortfalls on the page are not seasonal totals.
- Backtests use the latest historical vintage of CEDA data with a simulated reporting lag, so late revisions can flatter retrospective scores. Live scoring of the frozen receipts is the honest test, and it needs weeks of matured outcomes.
- Crossings below MSP are rare, so probabilities are low and most flagged mandis will not cross. The model is for ranking where to look, not for predicting a specific mandi.
- History panels cover six CEDA district and crop pairs, not every mandi.
- Futures prices, procurement centre registries and full harvest calendars are only used when imported; there is no automatic source for them yet.

---

## Suggested Future Features

- Live receipt scoring on the page once enough warning outcomes have matured, with a running recall and calibration against the backtest.
- Separate map treatments for missing quantities and flagged reports, and current district boundaries once a newer open release exists.
- A season-to-date view that accumulates the shortfall as the daily run collects more days.
- Automatic collection of procurement centre openings and state harvest calendars.
- A graph model over neighbouring mandis in the live list (the `benchmark --graph` experiment exists but is not deployed).

---

## Author

**Sagnik**

GitHub: [@HalcyonVector](https://github.com/HalcyonVector)

---

## License

MIT. See [LICENSE](LICENSE).
