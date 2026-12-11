# NJ Transit Delay Prediction

CS 210 (Data Management for Data Science), Fall 2026
Aaditya Chandola, Sreehari Nair, Rohan Anumolu

When an NJ Transit train runs late, people usually blame the weather or a big game. We wanted to see if that holds up once you already know the line, the station and the time of day. We put about 5.75 million NJ Transit stop records from March 2018 to May 2020 into PostgreSQL, joined them with hourly weather, NFL/NHL/NBA home games and NJ Transit's own monthly performance numbers, and trained models to predict whether a stop will be at least 5 minutes late.

Short answer: not by much. Bad weather has a real but small effect on the few hours it happens, games have no reliable effect, and the best predictor by far is how late the train already was at its previous stop.

- Report: `reports/final_report.pdf`
- Video: https://drive.google.com/file/d/1fftkK6_0mFetZo-Cg-Gvc3n6EBUqb374/view?usp=sharing
- Full train data (103 MB zip): https://drive.google.com/file/d/1qmCao8O4cFByuM1YgLbZE8l8WTUxkEzp/view?usp=sharing
- Database documentation: `docs/schema.md` and `docs/er_diagram.png`
- Who did what: `docs/contribution_log.md`

## Running it on Codebench

Everything is in this folder except the full train data, which is too large to upload (about 850 MB; step 2 has a Google Drive link). There are three ways to check the project, from quickest to complete.

**1. No database needed.** Every table and figure in the report is already saved in `reports/tables/` and `reports/figures/`. To see the code run, redraw the model figures from those saved results:

```bash
pip install -r requirements.txt
python -m analysis.model_figures
```

If you already ran option 2 in the same terminal, run `unset NJT_OUTPUT_DIR` first; otherwise this looks for the saved results in `sample_output/` and skips the figures.

**2. Small sample (needs PostgreSQL).** `data/sample/njt/` has three days of train data (November 1 to 3, 2019, about 19,000 rows), and `data/external/` has all the weather, game, station and official files. These commands build the whole database from them and run the 12 SQL queries in a few seconds. Setting `NJT_OUTPUT_DIR` sends the output to `sample_output/`, so the published results in `reports/` stay as they are.

```bash
pip install -r requirements.txt
createdb njtransit
export NJT_DB_URL="postgresql://YOUR_USER@localhost:5432/njtransit"
export NJT_OUTPUT_DIR=sample_output
mkdir -p data/raw/njt
cp -r data/external/* data/raw/
cp data/sample/njt/* data/raw/njt/
python run_pipeline.py
python -m analysis.run_queries
```

With only three days, a few queries return few or no rows, and the EDA and model steps need the full data.

**3. Full run.** Download the train data (step 2), put it in `data/raw/njt/` (the Kaggle files replace the sample files), run `unset NJT_OUTPUT_DIR`, and follow steps 3 and 4.

## Quick start

If you already have Python 3.11+, PostgreSQL 14+ and the data in place (step 2 below):

```bash
pip install -r requirements.txt
createdb njtransit
export NJT_DB_URL="postgresql://YOUR_USER@localhost:5432/njtransit"
python run_pipeline.py --analysis --models
```

The sections below go through each step.

## 1. Install

You need Python 3.11 or newer (we used 3.13) and PostgreSQL 14 or newer (we used 16), with `psql` and `createdb` working from your terminal. The modeling step uses around 6 GB of RAM, and the database takes about 3 GB of disk.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

On Windows, activate the environment with `.venv\Scripts\activate` instead.

## 2. Get the data

**Train data.** This is the only part not in the repo, because it's too large. Download `njt_train_data.zip` (103 MB, no account needed) from [Google Drive](https://drive.google.com/file/d/1qmCao8O4cFByuM1YgLbZE8l8WTUxkEzp/view?usp=sharing), put it in the project folder and unzip it into `data/raw/`:

```bash
mkdir -p data/raw
unzip njt_train_data.zip -d data/raw
```

That puts the 27 monthly CSVs (`2018_03.csv` through `2020_05.csv`) and the two `invalid_trains` files in `data/raw/njt/`. They are the same files as "NJ Transit + Amtrak (NEC) Rail Performance" by Pranav Badami on [Kaggle](https://www.kaggle.com/datasets/pranavbadami/nj-transit-amtrak-nec-performance) (free account needed); if you download from there instead, put the files in `data/raw/njt/` yourself.

**Everything else is already here.** `data/external/` holds the weather, game, station and official files we downloaded. Copy them to where the pipeline looks:

```bash
mkdir -p data/raw
cp -r data/external/* data/raw/
```

They come from:

- hourly weather for Newark and Trenton airports from [Meteostat](https://meteostat.net/)
- Giants and Jets home games from [nflverse](https://github.com/nflverse/nfldata)
- Devils and Rangers games from the [NHL web API](https://api-web.nhle.com/v1/club-schedule-season/NJD/20182019)
- Knicks games from [Basketball-Reference](https://www.basketball-reference.com/teams/NYK/2019_games.html)
- station coordinates from the [NJOGIS rail stations layer](https://services1.arcgis.com/ze0XBzU1FXj94DJq/ArcGIS/rest/services/Rail_Stations_of_NJT/FeatureServer/0)
- official monthly on-time and cancellation numbers from [NJ Transit](https://www.njtransit.com/performance-data-download)

To download fresh copies instead, run `python etl/fetch_external.py`; it saves to `external_data/`, which you then copy into `data/raw/` the same way. Holidays come from the `holidays` Python package, so there's nothing to download for those. The small lookup tables we made ourselves (venues, venue to station map, weather stations) are in `data/reference/`.

## 3. Set up the database

There are no usernames or passwords in the code. The scripts read the connection string from the `NJT_DB_URL` environment variable:

```bash
createdb njtransit
export NJT_DB_URL="postgresql://YOUR_USER@localhost:5432/njtransit"
```

In Windows PowerShell, set it with `$env:NJT_DB_URL = "postgresql://YOUR_USER@localhost:5432/njtransit"`. If your server needs a password, use `PGPASSWORD` or a `~/.pgpass` file rather than putting it in the URL. Without `NJT_DB_URL`, the code connects to `postgresql://localhost:5432/njtransit` as your system user.

Everything lives in a schema called `njt`. The pipeline drops and rebuilds that schema each time, so it's safe to run more than once.

## 4. Run it

```bash
python run_pipeline.py
```

This builds the database: it loads the 27 CSVs, cleans them in SQL, loads the weather, games and official numbers, matches station names, adds indexes and builds the views. It takes about 6 minutes.

Flags add the rest:

| Command | Adds | Time |
|---|---|---|
| `python run_pipeline.py --analysis` | check against official numbers, the 12 SQL queries, index benchmark, EDA figures 1 to 9 | about 10 more minutes |
| `python run_pipeline.py --analysis --models` | all models, experiments and figures 10 to 14 | about 2.5 hours on 2 cores |

Once the database is built, you can rerun single parts:

```bash
python -m analysis.run_queries
python -m analysis.eda
python -m analysis.model_experiments tune main
python -m analysis.model_robustness
python -m analysis.model_regression
python -m analysis.model_figures
```

`run_queries` saves each query's output to `reports/tables/queries/`. `model_experiments` also accepts `strategies`, `seasonal`, `curve` and `shap`. `model_robustness` reuses the predictions saved by `main`, so run that first. `model_figures` only redraws figures 10 to 14 from the saved CSVs and doesn't train anything.

The first model script exports the feature view to `data/processed/stop_features.parquet` and reuses that file afterward, so delete it if you rebuild the database. Random seeds are fixed, and a rerun should match our numbers to within about 0.002 AUC, since XGBoost's multithreading adds a little noise.

To query the database yourself:

```bash
psql "$NJT_DB_URL" -c "SET search_path TO njt; SELECT * FROM daily_line_summary WHERE is_system ORDER BY late5_share DESC LIMIT 5;"
psql "$NJT_DB_URL" -f sql/05_queries.sql
```

## What's in the repo

```
run_pipeline.py    runs the whole project
config.py          paths, database URL, date ranges, train/validation/test split
requirements.txt   Python packages
sql/               schema (01), indexes (02), feature views (03), summary views (04), the 12 queries (05)
etl/               downloading, loading and cleaning the data
analysis/          validation, queries from Python, EDA, models and figures
docs/              schema documentation, ER diagram, schema dump, model card, contribution log, video script
reports/           final report, figures, and every number in the report as CSV
data/reference/    small lookup tables we made by hand
data/external/     weather, game, station and official files (copied into data/raw/)
data/sample/       three days of train data for a quick test run
interim/           files from our interim report
```

## What we found

- Cleaning kept 5.75 million of the 6.35 million raw rows. Our rebuilt on-time rate follows NJ Transit's official monthly numbers closely (correlation 0.78) but runs about 9 points lower, because most final-stop times in the scrape are estimates.
- Compared with clear weather on the same line, hour, weekday and month, bad weather adds 4 to 12 points to the share of stops at least 5 minutes late. Games show no reliable effect.
- XGBoost was the best model (test AUC 0.747, against 0.627 for a simple baseline). Adding weather made it slightly worse and games changed nothing, but adding the previous stop's delay raised it to 0.947.

## Credits

Train data: Pranav Badami's Kaggle scrape of NJ Transit's DepartureVision. Weather: Meteostat (CC BY-NC 4.0). NFL schedules: nflverse. NHL schedules: NHL web API. NBA schedules: Basketball-Reference. Station locations: NJ Transit and NJOGIS. Official performance numbers: NJ Transit.
