"""Rebuild the database, and optionally every analysis result, with one command.

    python run_pipeline.py                      # database only (about 6 min)
    python run_pipeline.py --analysis           # + validation, SQL queries, index benchmark, EDA (about 10 min more)
    python run_pipeline.py --analysis --models  # + all model experiments and figures (about 2.5 h on 2 cores)

Every step reads raw files from data/raw/ or tables from PostgreSQL and writes to
PostgreSQL, reports/tables/ or reports/figures/. Steps are safe to rerun.
"""
import sys
import time

import config
from etl import clean_rail, load_events, load_official, load_raw, load_weather, match_stations
from etl.db import connect, run_sql_file


def sql_step(name):
    return lambda: run_sql_file(connect(), config.ROOT / "sql" / name)


ETL_STEPS = [
    ("1 schema + COPY raw rail files", load_raw.main),
    ("2 clean rail data, build lines/stations/trains/stops", clean_rail.main),
    ("3 weather (Meteostat)", load_weather.main),
    ("4 station matching (NJOGIS)", match_stations.main),
    ("5 venues, events, event windows", load_events.main),
    ("6 NJ Transit official monthly numbers", load_official.main),
    ("7 secondary indexes", sql_step("02_indexes.sql")),
    ("8 feature views", sql_step("03_features.sql")),
    ("9 analytical views", sql_step("04_views.sql")),
]


def analysis_steps():
    from analysis import benchmark_indexes, eda, run_queries, validate_official
    return [("validation vs official numbers", validate_official.main),
            ("representative SQL queries", run_queries.main),
            ("index benchmark", benchmark_indexes.main),
            ("EDA figures and tests", eda.main)]


def model_steps():
    from analysis import model_experiments, model_figures, model_regression, model_robustness

    def experiments():
        df, levels, parts = model_experiments.data()
        for name, fn in model_experiments.PARTS.items():
            print(f"--- {name}")
            fn(parts, levels)

    return [("classification experiments", experiments),
            ("error analysis and robustness", model_robustness.main),
            ("regression on delay minutes", model_regression.main),
            ("model figures", model_figures.main)]


def run(steps):
    for name, fn in steps:
        print(f"\n=== {name}")
        t = time.time()
        fn()
        print(f"    ({time.time() - t:.0f}s)")


def main():
    t0 = time.time()
    run(ETL_STEPS)
    if "--analysis" in sys.argv:
        run(analysis_steps())
    if "--models" in sys.argv:
        run(model_steps())
    print(f"\nDone in {(time.time() - t0) / 60:.1f} min")


if __name__ == "__main__":
    main()
