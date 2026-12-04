# What Really Causes NJ Transit Rail Delays?

CS 210: Data Management for Data Science, Fall 2026
Aaditya Chandola, Sreehari Nair, Rohan Anumolu

We load NJ Transit stop level train records, hourly weather and game schedules into
PostgreSQL, line them up by time and place, and test whether weather and nearby events
still explain delay risk once the line, station and time of day are known.

## Repository layout

```
config.py                 paths, database URL, study window, time split, event window
run_pipeline.py           rebuilds the database from raw files with one command
sql/
  01_schema.sql           tables, keys, CHECK constraints, monthly partitions of stops
  02_indexes.sql          secondary indexes (created after the bulk load)
  03_features.sql         weather_features, event_hours, stop_features (materialized views)
  benchmark_queries.sql   key queries timed before and after indexing
etl/
  fetch_external.py       downloads weather, NHL, NBA, station and NJ Transit files
  load_raw.py             COPY of the 27 monthly rail CSVs into a staging table
  clean_rail.py           SQL cleaning rules (each logged), DST handling, lines/stations/trains/stops
  load_weather.py         Meteostat hourly weather (Newark KEWR, Trenton KTTN)
  match_stations.py       exact / normalized / fuzzy (rapidfuzz) / manual station matching
  load_events.py          NFL, NHL, NBA home games, venue to station map, event windows
  load_official.py        NJ Transit official monthly on time and cancellation numbers
analysis/
  validate_official.py    scrape vs official numbers, month by month and by line
  benchmark_indexes.py    EXPLAIN ANALYZE timings before and after indexes
  eda.py                  figures 1 to 6
  model_ablation.py       baseline, logistic regression, XGBoost, feature stage ablation,
                          day block bootstrap, SHAP (figures 7 and 8)
reports/figures, reports/tables   every number in the interim report comes from these files
docs/                     changes since proposal, contribution log
```

## Data

| Source | What | How to get it | Folder |
|---|---|---|---|
| Kaggle: NJ Transit + Amtrak (NEC) Rail Performance (Pranav Badami) | 27 monthly CSVs, Mar 2018 to May 2020, plus invalid train lists | Kaggle download | `data/raw/njt/` |
| Meteostat | hourly weather, Newark (72502) and Trenton (KTTN0) | `etl/fetch_external.py` | `data/raw/weather/` |
| nflverse `games.csv` | Giants and Jets home games | GitHub (nflverse/nfldata) | `data/raw/events/` |
| NHL web API | Devils and Rangers schedules | `etl/fetch_external.py` | `data/raw/events/` |
| Basketball-Reference | Knicks schedules with start times | `etl/fetch_external.py` | `data/raw/events/` |
| NJ Transit ArcGIS layer (NJOGIS) | rail station coordinates | `etl/fetch_external.py` | `data/raw/stations/` |
| NJ Transit performance data | official monthly on time and cancellations | `etl/fetch_external.py` or njtransit.com/performance-data-download | `data/raw/official/` |

Raw data is not committed (see `.gitignore`).

## Running it

```bash
pip install -r requirements.txt
createdb njtransit
export NJT_DB_URL=postgresql://<user>:<password>@localhost:5432/njtransit
python etl/fetch_external.py          # then move external_data/* into data/raw/
python run_pipeline.py --analysis     # about 30 minutes: 6 for the database, the rest for benchmarks and models
```
