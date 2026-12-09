# What Really Causes NJ Transit Rail Delays?

CS 210: Data Management for Data Science, Fall 2026
Aaditya Chandola, Sreehari Nair, Rohan Anumolu

**Final report:** [`reports/final_report.pdf`](reports/final_report.pdf) ·
**Video:** *add link* ·
**Schema:** [`docs/schema.md`](docs/schema.md) ·
**Model card:** [`docs/model_card.md`](docs/model_card.md)

Riders blame late NJ Transit trains on the weather or a game at MetLife. We tested that. We loaded
5.75 million stop records (March 2018 to May 2020), hourly weather, 296 NFL / NHL / NBA home games and
NJ Transit's official monthly numbers into PostgreSQL, joined them by place and time, and asked how much
weather and games explain once the line, station and time of day are already known.

**Short answer: very little.** Delay risk is mostly structural (line, hour, how far into the trip, and
month-to-month drift). Bad weather adds a real but rare effect, games add almost nothing, and the best
predictor by far is how late the train already is at the previous stop.

## How it fits together

```mermaid
flowchart LR
    A[Kaggle stop records<br/>27 monthly CSVs] -->|COPY| S[(staging)]
    S -->|7 logged SQL rules,<br/>DST fix, dedup| C[(lines, stations,<br/>trains, stops<br/>27 partitions)]
    W[Meteostat hourly weather] --> C
    E[NFL / NHL / NBA games] --> C
    O[NJ Transit official numbers] --> V[validation]
    C --> F[(stop_features<br/>materialized view)]
    C --> Q[12 analytical SQL queries]
    F -->|COPY out to Arrow| M[models: baseline, LR,<br/>random forest, XGBoost]
    F --> X[EDA with bootstrap intervals]
    M --> R[report, figures, tables]
    X --> R
    Q --> R
    V --> R
```

## Findings

| Question | Answer | Evidence |
|---|---|---|
| Where and when are trains late? | Structural: 21.5% to 32.8% of stops 5+ min late by line (Atlantic City 41.9%), worst at the weekday evening peak, building from 8% to 34% along a trip; the monthly rate drifts from 21% to 39% | Figures 1, 7, 8 |
| How much does weather matter? | Matched on line, hour, weekday and month: cold +12.0 points, heavy precipitation +10.2, snow +8.5, wind +6.2, rain +4.4, heat about 0. But these hours are rare (rain 8% of stops, everything else 2% or less) | Figure 4, `weather_effects.csv`, query q05 |
| Do games matter? | Not reliably: NFL Sundays at Secaucus about +6 points against the same slot a week before and after (interval includes zero); hockey and basketball nothing | Figure 5, `event_effects_by_game.csv`, query q06 |
| Can we predict a late stop? | XGBoost reaches test ROC AUC **0.747** before departure (baseline 0.627) and **0.947** with the previous stop's delay | Figure 10, `model_comparison_test.csv` |
| Do weather and games help the model? | No: under 0.01 AUC for every model, so our hypothesis holds. Raw weather even lowers XGBoost by 0.012 (interval -0.020 to -0.006) because temperature stands in for the training period; condition flags alone are neutral | Figure 11, `feature_strategies_summary.csv`, `temperature_shift_diagnostic.csv` |
| Can the data be trusted? | The scrape covers about 90% of trains and tracks NJ Transit's monthly on-time rate (r = 0.78) but runs 9 points low, because 99.5% of final-stop times are estimates | Figure 3, `validation_summary.csv`, `otp_gap_diagnostics.csv` |

| Model (test months Nov 2019 to Feb 2020) | Features | ROC AUC (95% CI) | PR AUC | F1 |
|---|---|---|---|---|
| Baseline: line x hour late rate | | 0.627 (0.622 to 0.634) | 0.382 | 0.455 |
| Logistic regression | schedule | 0.663 (0.655 to 0.670) | 0.410 | 0.470 |
| Random forest | schedule | 0.736 (0.729 to 0.743) | 0.508 | 0.523 |
| XGBoost | schedule | **0.747** (0.742 to 0.753) | 0.529 | 0.528 |
| XGBoost | schedule + weather + events | 0.734 | 0.490 | 0.527 |
| XGBoost | + previous-stop delay | **0.947** (0.942 to 0.951) | 0.907 | 0.824 |

![Model comparison](reports/figures/fig10_model_comparison.png)

![Weather effects, raw and matched](reports/figures/fig4_weather_effects.png)

## Repository layout

```
config.py                  paths, database URL (from NJT_DB_URL), study window, time split, event window
run_pipeline.py            one command: database, then optionally analysis and models
requirements.txt           Python dependencies
sql/
  01_schema.sql            17 tables: keys, foreign keys, CHECK rules, generated columns, 27 monthly partitions
  02_indexes.sql           secondary indexes (created after the bulk load)
  03_features.sql          weather_features, event_hours, stop_features (materialized views)
  04_views.sql             train_summary, daily_line_summary (materialized), v_stop_detail (view)
  05_queries.sql           12 representative analytical queries (run by analysis/run_queries.py)
  benchmark_queries.sql    the queries timed before and after indexing
etl/
  db.py                    connection, COPY in / COPY out helpers, ETL log
  fetch_external.py        downloads weather, NHL, NBA, stations and NJ Transit official files
  load_raw.py              COPY of the 27 monthly rail CSVs into a staging table
  clean_rail.py            logged SQL cleaning rules, DST handling, builds lines/stations/trains/stops
  load_weather.py          Meteostat hourly weather (Newark KEWR, Trenton KTTN)
  match_stations.py        exact / normalized / fuzzy (rapidfuzz) / manual station matching
  load_events.py           NFL, NHL, NBA home games, venue to station map, event windows
  load_official.py         NJ Transit official monthly on-time and cancellation numbers
analysis/
  validate_official.py     scrape vs official numbers, month by month and by line
  run_queries.py           runs sql/05_queries.sql from Python, saves each result
  benchmark_indexes.py     EXPLAIN ANALYZE timings before and after indexes
  eda.py                   figures 1 to 9, weather/event effects with bootstrap intervals, statistical tests
  style.py                 shared figure style
  features.py              feature groups, time split, loads njt.stop_features (cached as Parquet)
  models.py                baseline, logistic regression, random forest, XGBoost, metrics, day bootstrap
  model_experiments.py     tuning, 4-stage ablation, feature strategies, seasonal refit, learning curve, SHAP
  model_robustness.py      subgroup AUC, calibration, worst days, 10-minute target, pandemic stress test
  model_regression.py      delay-minutes regression (baseline, ridge, XGBoost)
  model_figures.py         figures 10 to 14 from the saved result tables
docs/
  schema.md                schema documentation: ER diagram, tables, views, indexes, design decisions
  er_diagram.png / .dot    ER diagram (Graphviz source and rendered PNG)
  schema_dump.sql          pg_dump --schema-only of the finished database
  contribution_log.md      who did what
reports/
  figures/                 every figure in the report
  tables/                  every number in the report (CSV / JSON); tables/queries/ = SQL query results
```

## 1. Software

* Python 3.11 or newer (developed on 3.13)
* PostgreSQL 14 or newer (developed on 16), with `psql` and `createdb` on the PATH
* About 6 GB of free RAM for the modeling step, 3 GB of disk for the database

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## 2. Data

Raw data is not committed (it is large and some of it has its own terms). Put the files here:

| Source | What | How to get it | Folder |
|---|---|---|---|
| [Kaggle: NJ Transit + Amtrak (NEC) Rail Performance](https://www.kaggle.com/datasets/pranavbadami/nj-transit-amtrak-nec-performance) (Pranav Badami) | 27 monthly CSVs, Mar 2018 to May 2020 (`2018_03.csv` ...), plus the two `invalid_trains*.csv` files | download from Kaggle (free account) and unzip | `data/raw/njt/` |
| [Meteostat](https://meteostat.net/) | hourly weather, Newark (72502) and Trenton (KTTN0) | `python etl/fetch_external.py` | `data/raw/weather/` |
| [nflverse `games.csv`](https://github.com/nflverse/nfldata) | Giants and Jets home games | `fetch_external.py` | `data/raw/events/` |
| [NHL web API](https://api-web.nhle.com/v1/club-schedule-season/NJD/20182019) | Devils and Rangers schedules | `fetch_external.py` | `data/raw/events/` |
| [Basketball-Reference](https://www.basketball-reference.com/teams/NYK/2019_games.html) | Knicks schedules with tip-off times | `fetch_external.py` | `data/raw/events/` |
| [NJ Transit rail stations (NJOGIS ArcGIS layer)](https://services1.arcgis.com/ze0XBzU1FXj94DJq/ArcGIS/rest/services/Rail_Stations_of_NJT/FeatureServer/0) | station coordinates | `fetch_external.py` | `data/raw/stations/` |
| [NJ Transit performance data](https://www.njtransit.com/performance-data-download) | official monthly on-time % and cancellations | `fetch_external.py`, or download the `RAIL_*` CSVs by hand | `data/raw/official/` |

`fetch_external.py` writes to `external_data/`; move its sub-folders into `data/raw/`:

```bash
python etl/fetch_external.py
mkdir -p data/raw && cp -r external_data/* data/raw/
```

Holidays come from the `holidays` package (no download).

## 3. Database setup

No credentials are stored in the code. The connection string comes from the `NJT_DB_URL` environment
variable; a password, if your server needs one, comes from `PGPASSWORD` or a `~/.pgpass` file.

```bash
createdb njtransit                                            # once
export NJT_DB_URL="postgresql://<your_user>@localhost:5432/njtransit"
export PGPASSWORD="<your password>"                           # only if your server asks for one
# Windows PowerShell: $env:NJT_DB_URL = "postgresql://<your_user>@localhost:5432/njtransit"
```

Without `NJT_DB_URL` the code connects to `postgresql://localhost:5432/njtransit` as your
operating-system user. All objects live in the schema `njt`; the build drops and recreates it.

## 4. Run

```bash
python run_pipeline.py                      # database only: about 6 minutes
python run_pipeline.py --analysis           # + validation, SQL queries, index benchmark, EDA: about 10 more
python run_pipeline.py --analysis --models  # + all models and figures: about 2.5 hours on 2 cores
```

Single parts can be rerun on their own once the database exists:

```bash
python -m analysis.run_queries                        # all 12 SQL queries -> reports/tables/queries/
python -m analysis.eda                                # EDA figures 1-9 and tests
python -m analysis.model_experiments tune main        # or: strategies seasonal curve shap
python -m analysis.model_robustness                   # needs `main` first (uses saved predictions)
python -m analysis.model_regression
python -m analysis.model_figures                      # redraws figures 10-14 from the CSVs, no training
```

The first model script exports `njt.stop_features` to `data/processed/stop_features.parquet` (about
20 s) and reuses it; delete that file after rebuilding the database. Seeds are fixed (210, 211, 212),
and the feature export, train ids and bootstrap draws have a fixed order, so reruns give the same
numbers up to XGBoost's multithreading noise (our published run used a feature export made before the
row order was fixed, so a rerun can differ from it by about the spread across training samples, ~0.002 AUC).

Querying the database directly:

```bash
psql "$NJT_DB_URL" -c "SET search_path TO njt; SELECT * FROM daily_line_summary WHERE is_system ORDER BY late5_share DESC LIMIT 5;"
psql "$NJT_DB_URL" -f sql/05_queries.sql    # every representative query, printed
```

## 5. Reproducing the model results

```bash
python -m analysis.model_experiments tune main     # tuning grid + main comparison (about 40 min on 2 cores)
python -m analysis.model_experiments strategies seasonal curve shap
python -m analysis.model_robustness                # error analysis, 10-minute target, stress test
python -m analysis.model_regression                # delay minutes: baseline, ridge, XGBoost
python -m analysis.model_figures                   # figures 10 to 14 from the saved tables
```

Every number in the report is in `reports/tables/`; the main ones are `model_comparison_test.csv`,
`model_bootstrap_test.csv` (paired day-block bootstrap, 500 replicates), `feature_strategies_summary.csv`,
`robustness_subgroups.csv`, `stress_test.csv` and `regression_test.csv`. The interim (December 3) modeling
code is kept for reference in `interim/part3/`. See `docs/model_card.md` for intended use and limits.

## 6. Acknowledgments

Train data: Pranav Badami's Kaggle scrape of NJ Transit's DepartureVision. Weather: Meteostat (CC BY-NC 4.0).
NFL schedules: nflverse. NHL schedules: NHL web API. NBA schedules: Sports Reference (Basketball-Reference).
Station locations: NJ Transit / NJOGIS. Official performance numbers: NJ Transit. AI assistance is disclosed
in the report.
