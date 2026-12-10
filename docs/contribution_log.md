# Individual contribution statement

All three of us agreed on the research questions, the time split and the decision rule (a gain under
0.01 AUC with an interval that includes zero counts as "no meaningful gain") before any model was
trained, and all three of us reviewed every section of the report. The work was divided by the three
parts of the pipeline, matching the three commit parts in the repository history.

| Member | Area | Main work | Files (commit part) |
|---|---|---|---|
| Aaditya Chandola | Database and ETL | Relational schema (17 tables, keys, CHECK rules, generated columns, monthly partitions); COPY loading into staging; the logged SQL cleaning rules, deterministic deduplication and daylight-saving handling; station matching; index selection and the EXPLAIN ANALYZE benchmark; analytical views (`train_summary`, `daily_line_summary`) and the 12 representative SQL queries with their Python runner; schema documentation, README and reproducible `run_pipeline.py` | `sql/01, 02, 04, 05`, `etl/load_raw.py`, `etl/clean_rail.py`, `etl/match_stations.py`, `etl/db.py`, `analysis/run_queries.py`, `analysis/benchmark_indexes.py`, `docs/schema.md`, `README.md`, `config.py` (Parts 1 and A) |
| Sreehari Nair | Weather, events and exploratory analysis | Weather, event and official-number collection (Meteostat, nflverse, NHL API, Basketball-Reference, NJ Transit performance files) and the venue to station mapping; validation of the scrape against NJ Transit's official monthly numbers; EDA figures 1 to 9; matched weather effects with day-bootstrap intervals; per-game matched event comparison and the NFL kickoff timeline; day-level statistical tests; on-time gap diagnosis | `etl/fetch_external.py`, `etl/load_weather.py`, `etl/load_events.py`, `etl/load_official.py`, `analysis/validate_official.py`, `analysis/eda.py`, `analysis/style.py`, figures 1-9 (Parts 2 and B) |
| Rohan Anumolu | Modeling and evaluation | Feature view (`sql/03_features.sql`) and feature groups; baseline, logistic regression, random forest and XGBoost with validation tuning; four-stage ablation with paired day-block bootstrap; weather and event encoding experiments over three training samples; seasonal refit and learning curve; SHAP attributions; delay-minutes regression; error analysis, calibration, 10-minute target and pandemic stress test; figures 10 to 14 | `sql/03_features.sql`, `analysis/features.py`, `analysis/models.py`, `analysis/model_*.py` (Parts 3 and C) |

Shared: report writing and editing, the video (each of us presents our own part and one other part),
and the final review of every number against `reports/tables/`.

## Work log

Taken from the repository's commit history (`git log`). Merge commits are left out.

| Date | Pushed by | Area | Work | Commit |
|---|---|---|---|---|
| 2026-12-03 | Aaditya Chandola | Setup | Created the repository | c0da199 |
| 2026-12-04 | Aaditya Chandola | Database and ETL | Schema, raw load, SQL cleaning, daylight-saving handling, station matching, index benchmark | 9f698d2 |
| 2026-12-04 | Sreehari Nair | Weather, events, EDA | Weather data and first EDA; `.gitignore` cleanup; moved Part 2 files to the repo root | 122dc33, 639b9d7, a0e4eda |
| 2026-12-09 | Aaditya Chandola | Database and ETL | Analytical views, the 12 SQL queries, schema documentation, credential-free setup | ebce74e, 1a1d423 |
| 2026-12-09 | Sreehari Nair | Weather, events, EDA | EDA with bootstrap intervals, game-level matching, statistical tests, figures 1 to 9 | 153104d |
| 2026-12-09 | Sreehari Nair | Modeling and evaluation | Pushed the modeling part (models, ablation, encoding experiments, robustness, regression) and the final report | 1c838d9 |
| 2026-12-09 | Rohan Anumolu | Modeling and evaluation | Model card; README edits | 0e052a7, 45a5ba3 |
| 2026-12-09 | Aaditya Chandola | Documentation | README rewrite | 127cba8, 97148d1 |
| 2026-12-10 | Aaditya Chandola | Final submission | Small data files and a sample for Codebench, sample-run option, report and README fixes | final commits |
