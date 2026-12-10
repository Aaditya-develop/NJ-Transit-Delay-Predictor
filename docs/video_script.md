# Video script

Final video, with all three of us: https://drive.google.com/file/d/1fftkK6_0mFetZo-Cg-Gvc3n6EBUqb374/view?usp=sharing

We recorded on Zoom with all three cameras on, one person sharing the slide deck. Each heading gives the speaker and the planned start time; words in [brackets] are actions, not lines.

## Slide 1: Title (Aaditya, 0:00)

- Hi, I'm Aaditya, here with Sreehari and Rohan. This is our CS 210 project on NJ Transit train delays.
- We built a PostgreSQL database of 5.75 million stop records, joined it with weather, sports games and NJ Transit's official numbers, and trained models to predict whether a stop will be 5 or more minutes late.

## Slide 2: The question (Aaditya, 0:25)

- NJ Transit runs about 63 million trips a year, and on the Northeast Corridor the share of trains late or cancelled rose from 9.1 to 13.9 percent in three years.
- Riders blame the weather and big games. So our question is: once you know the line, the station and the time of day, how much do weather and games still add?
- Before building any model, we wrote down our hypothesis: less than 0.01 in ROC AUC.
- We answer the five research questions on the right. Sreehari will start with the data.

## Slide 3: Data sources (Sreehari, 1:00)

- We integrated seven public datasets. The core one is a Kaggle scrape of NJ Transit's departure boards: 6.35 million stop records over 27 months.
- We added hourly airport weather from Meteostat, 296 NFL, NHL and NBA home games, station coordinates from New Jersey's GIS office, NJ Transit's official monthly numbers, and holidays.
- None of these share a key, so we built the keys ourselves. [Point to the right side.]
- We matched station names to the GIS layer in four passes. Each stop gets the weather from its closer airport at its scheduled hour. Each arena maps to the station its fans use, like MetLife to Secaucus, with a window from 3 hours before to 4 and a half hours after the game. The official numbers join on line and month.
- Back to Aaditya for the database.

## Slide 4: Database schema (Aaditya, 1:55)

- Everything lives in one PostgreSQL database with 17 tables in third normal form. [Point to the ER diagram.]
- Lines, stations and trains are stored once, and the stops table keeps only what changes at each stop. Each daily train run gets its own key, train_run_id.
- The stops table is split into 27 monthly partitions. CHECK constraints work as data-quality rules, and the late flag is a generated column, so the label always matches the delay.
- The creation scripts are in the sql folder, and the schema is documented in docs/schema.md.

## Slide 5: Cleaning and performance (Aaditya, 2:30)

- All cleaning is done in SQL, and every step logs its row counts. We kept 5.75 of 6.35 million rows, 90.6 percent.
- Two fixes mattered. Daylight saving: 1:30 a.m. happens twice in November, so we use the order of stops to resolve it and compute every delay in UTC. And we made deduplication deterministic, because random tie-breaking gave a different count on each rebuild.
- We chose indexes by timing real queries. One week of stops at Newark Penn went from 441 milliseconds to 1.
- For Q2, the index alone did nothing. Putting the partition key in the join let PostgreSQL skip 26 of 27 partitions, which made it 29 times faster.

## Slide 6: Advanced queries and Python (Aaditya, 3:20)

- We wrote 12 advanced queries using GROUPING SETS, window functions, gaps and islands, LATERAL joins and FILTER aggregates. For example, q04 finds each line's longest streak of bad days.
- The query on screen is q05. It unpivots seven weather flags and compares each one with clear weather on the same line, hour, weekday and month.
- [Optional, 15 seconds: switch to psql, run q05, switch back.]
- Python talks to the database with COPY, and run_queries.py runs and saves all 12 queries. The connection comes from an environment variable, so there are no credentials in the code, and run_pipeline.py rebuilds everything in about 6 minutes. Over to Sreehari.

## Slide 7: Validation (Sreehari, 4:00)

- First, can a scraped dataset be trusted? We rebuilt NJ Transit's own on-time measure, train by train. The scrape covers about 90 percent of their trains and tracks their monthly numbers with a correlation of 0.78.
- It runs 9 points low because 99.5 percent of final-stop times are estimates. With a 10-minute cutoff we get 90.4 percent, almost exactly the official 90.6. So comparisons between lines, hours and conditions hold.

## Slide 8: Where and when (Sreehari, 4:30)

- Delay is mostly structural. 27.5 percent of stops are 5 or more minutes late.
- Delay builds along a trip, from 8 percent late at the start to 34 percent near the end.
- Lines range from 21.5 to 32.8 percent late, and the weekday evening peak is the worst time to ride.

## Slide 9: Monthly drift (Sreehari, 4:50)

- The monthly late rate swung from 21 to 39 percent. The worst stretch, late 2018, had no unusual weather.
- It lines up with Positive Train Control installation and an engineer shortage. Keep this in mind for the models.

## Slide 10: Weather effects (Sreehari, 5:05)

- To isolate weather, we compared each condition with clear weather on the same line, hour, weekday and month, with intervals from resampling whole days.
- Extreme cold adds 12 points, heavy precipitation 10, snow 8.5, wind 6 and rain 4. Heat drops to almost zero once month is fixed.
- These effects are real but rare, so weather explains little overall.

## Slide 11: Game effects (Sreehari, 5:30)

- Naively, NFL days at Secaucus look 17 points worse. But compared with the same time slot a week before and after, the effect drops to about 6 points, with an interval that includes zero.
- Hockey and basketball show nothing. Rohan will cover the models.

## Slide 12: Modeling methods (Rohan, 5:50)

- We predict whether a stop will be 5 or more minutes late. We split by date, not randomly, because stops on the same day share almost everything: training, then validation, then test, plus a pandemic stress test in 2020.
- For systematic feature experiments, we added four feature groups one at a time: schedule, weather, events, then the previous stop's delay.
- We compared four algorithms: a baseline, logistic regression, random forest and XGBoost. Tuning used only validation data, and every comparison has a 95 percent interval from a bootstrap over whole test days.

## Slide 13: Results (Rohan, 6:25)

- XGBoost won: 0.747 AUC on schedule features, against 0.736 for random forest, 0.663 for logistic regression and 0.627 for the baseline.
- Weather and games added under 0.01, so our hypothesis held. Surprisingly, weather made XGBoost worse, by 0.012.
- The previous stop's delay is what really matters. It lifts AUC to 0.947.

## Slide 14: Why weather hurts (Rohan, 6:50)

- Why does weather hurt? Across three training samples, raw readings cost about 0.011 every time, while simple flags like snow were neutral.
- Temperature stands in for the calendar. The coldest training months were the bad winter of 2018, so the model learned "cold means late" and over-predicted the next winter: 36 percent predicted against 25 percent actual.
- Retraining on newer months kept the same penalty.

## Slide 15: What the model uses (Rohan, 7:15)

- SHAP agrees: schedule features carry 85 percent of the model's attribution, weather 14 and games 1.
- In the live model, the previous stop's delay alone takes 56 percent.

## Slide 16: Error analysis (Rohan, 7:25)

- For error analysis, AUC by line ranges from 0.67 to 0.79. The Atlantic City Line falls below its own baseline because it was suspended for half of training.
- All ten worst-predicted days were in December 2019, when the model expected a repeat of 2018. Sensitivity checks moved AUC by at most 0.012.

## Slide 17: Calibration and stress test (Rohan, 7:50)

- The model runs a little high: 31.8 percent predicted late against 27.2 actual.
- In the pandemic stress test, AUC fell from 0.743 to 0.683 after the shutdown, and it predicted 23 percent late when only 12 were. The live model held at 0.956.
- So a tool for riders should be live and retrained regularly.

## Slide 18: Conclusions, limitations and bias (Rohan, 8:10)

- In short: delay is structural, weather matters only in rare bad hours, games have no reliable effect, and our hypothesis held.
- Limitations: the data is a scrape, the weather is observed at two airports rather than forecast, and 2018 to 2020 was an unusual period.
- Bias: coverage varies by month and by line, cancelled stops are left out even though riders feel them most, and accuracy differs by line, so a real tool should report it for each line.
- Next steps: weather forecasts, more stations, incident data and more years.

## Slide 19: Cross-checks (all three, 8:50)

- **Rohan:** Now each of us explains a teammate's part. Aaditya?
- **Aaditya:** The bootstrap resamples whole days, not single stops, because stops on the same day share weather and incidents. Treating them as independent would make our intervals too narrow.
- **Sreehari:** [Show sql/03_features.sql.] Each stop joins its closer airport's weather at its scheduled hour in UTC, and gets a game flag when its station is inside a venue's window.
- **Rohan:** [Show index_benchmark.csv.] The Q2 index alone didn't help because PostgreSQL still scanned all 27 partitions. Adding the service date to the join let it skip 26 of them.

## Slide 20: Who built what (all three, 9:25)

- **Aaditya:** I built the database and ETL: the schema, cleaning, indexes and the 12 queries. From Rohan's part I learned why a random split would have hidden the calendar problem.
- **Sreehari:** I collected the weather, game and official data, validated the scrape and did the exploratory analysis. From Aaditya's part I learned how partition pruning works.
- **Rohan:** I built the features, the models and the evaluation. From Sreehari's part I learned why matching on line, hour and month matters before calling something a weather effect.
- **Aaditya:** Everything is reproducible from our GitHub. Thanks for watching.

