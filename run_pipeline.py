"""Rebuild the whole database from the raw files with one command.

    python run_pipeline.py              # ETL only: schema, load, clean, match, indexes, features
    python run_pipeline.py --analysis   # ETL + validation, index benchmark, EDA figures, models
"""
import sys
import time

import config
from etl import clean_rail, load_events, load_official, load_raw, load_weather, match_stations
from etl.db import connect, run_sql_file

STEPS = [
    ("1 schema + COPY raw rail files", load_raw.main),
    ("2 clean rail data, build lines/stations/trains/stops", clean_rail.main),
    ("3 weather (Meteostat)", load_weather.main),
    ("4 station matching (NJOGIS)", match_stations.main),
    ("5 venues, events, event windows", load_events.main),
    ("6 NJ Transit official monthly numbers", load_official.main),
    ("7 secondary indexes", lambda: run_sql_file(connect(), config.ROOT / "sql" / "02_indexes.sql")),
    ("8 feature views", lambda: run_sql_file(connect(), config.ROOT / "sql" / "03_features.sql")),
]


def main():
    t0 = time.time()
    for name, fn in STEPS:
        print(f"\n=== {name}")
        t = time.time()
        fn()
        print(f"    ({time.time() - t:.0f}s)")
    if "--analysis" in sys.argv:
        from analysis import benchmark_indexes, eda, model_ablation, validate_official
        for name, fn in [("validation vs official", validate_official.main),
                         ("index benchmark", benchmark_indexes.main),
                         ("EDA figures", eda.main), ("models", model_ablation.main)]:
            print(f"\n=== {name}")
            fn()
    print(f"\nDone in {(time.time() - t0) / 60:.1f} min")


if __name__ == "__main__":
    main()
