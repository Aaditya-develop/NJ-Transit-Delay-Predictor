# Video presentation plan (target 10 minutes; rubric 8 to 12)

All three of us speak. Each person presents their own part and also explains one idea from
someone else's part (marked "cross-check"), because the rubric asks every member to show they
understand the whole project. Rehearse once with a timer. Record with Zoom (screen share + camera),
one continuous take or three clips joined. Rewrite these notes in your own words; do not read them.

| Time | Speaker | Show on screen | Say (key points) |
|---|---|---|---|
| 0:00-0:50 | Aaditya | Title slide: project name, course, three names, GitHub link | NJ Transit: 12 lines, about 63 M trips a year; NEC late/annulled/terminated share 9.1% to 13.9% (FY22 to FY25). Question: once line, station and time are known, how much do weather and games still explain? Hypothesis written before modeling: very little, under 0.01 AUC. Five research questions. |
| 0:50-2:00 | Sreehari | Data source table (report Section 2) | Seven sources: Kaggle stop records (6.35 M rows), Meteostat hourly weather (2 airports), NFL/NHL/NBA schedules, NJOGIS station coordinates, NJ Transit official monthly numbers, holidays. No shared keys: we build them (station matching, nearest airport, venue to station map, 3 h / 4.5 h game windows). |
| 2:00-4:00 | Aaditya | ER diagram, then `sql/01_schema.sql`, then a live `psql` run of q05 or q08 | 3NF design, 17 tables, `train_run_id` surrogate key, monthly partitions, CHECK rules and generated late flags. Cleaning in logged SQL: 6.35 M to 5.75 M; the daylight-saving fix; the deterministic dedup bug and fix. Index benchmark: 441 ms to 1.0 ms (Q1); partition key in the join makes Q2 29x faster. Advanced queries (GROUPING SETS, LAG, gaps and islands, LATERAL). Python integration: COPY out to Arrow, `run_queries.py`. |
| 4:00-5:45 | Sreehari | Figures 2, 3, 5, 6, 7 | Validation: scrape covers ~90% of trains, tracks official monthly on-time % (r = 0.78) but sits 9 points lower because 99.5% of final-stop times are estimates (10-minute rule gives 90.4% vs official 90.6%). Delay builds along the trip; late 2018 was the worst stretch (PTC installation, engineer shortage). Matched weather effects: cold +12, heavy precip +10, snow +8.5, rain +4.4, heat ~0 after holding month fixed. Games: NFL +6 at Secaucus vs the same slot a week before/after, interval includes zero; hockey and basketball nothing. |
| 5:45-8:30 | Rohan | Figures 10, 11, 12, 13, 14 | Time split (why not random). Four feature groups added one at a time. Baseline, logistic regression, random forest, XGBoost; tuning on validation only; threshold from validation; paired day-block bootstrap. Results: XGBoost best (S: 0.747 vs RF 0.736, LR 0.663, baseline 0.627). Weather lowers tree models' AUC (XGBoost -0.012, interval -0.020 to -0.006), events change nothing, previous-stop delay +0.21. Why weather hurts (encoding experiment, seasonal refit). SHAP. Error analysis: calibration, per line, pandemic stress test. |
| 8:30-9:15 | Rohan (cross-check: Aaditya) | Report Section 10 | Conclusions for each research question; hypothesis supported. Aaditya cross-check: explain in one sentence why the bootstrap resamples whole days, not stops. |
| 9:15-9:45 | Sreehari (cross-check) | `sql/03_features.sql` | Cross-check: how `stop_features` joins each stop to weather at its scheduled hour (UTC hour key, nearest airport) and to game windows. |
| 9:45-10:15 | Rohan (cross-check) | `reports/tables/index_benchmark.csv` | Cross-check: why the Q2 index alone did not help and the partition key did. |
| 10:15-10:45 | All three, 10 s each | Contribution table (`docs/contribution_log.md`) | Each person: what I built, and one thing I learned from a teammate's part. Limitations in one line (scrape not official, observed not forecast weather, two weather stations). |

Checklist before recording: database built (`python run_pipeline.py`), `psql` window ready with
`SET search_path TO njt;`, figures open, report PDF open, timer running. Upload the video (YouTube
unlisted or Rutgers Box / Google Drive with link access) and paste the link in the report and README.
