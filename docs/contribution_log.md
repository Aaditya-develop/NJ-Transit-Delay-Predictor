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

**Team: before submitting, edit this table so each row describes what that person actually did, in
your own words. The course requires an honest statement.**

## Work log

| Date | Member | Area | Work done | Commit / file |
|---|---|---|---|---|
| | | Database and ETL | | |
| | | Weather, events, EDA | | |
| | | Modeling and evaluation | | |
