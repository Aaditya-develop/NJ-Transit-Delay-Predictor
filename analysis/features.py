"""Modeling data: feature groups, the date split, and loading `njt.stop_features` from PostgreSQL.

The database is the source of truth. The first call exports the materialized view with
COPY and caches it as Parquet in data/processed/ (gitignored) so later scripts start fast;
delete the cache or pass refresh=True after rebuilding the database.
"""
import time

import numpy as np
import pandas as pd

import config
from etl.db import connect, copy_query_df

SEED = 210
CACHE = config.ROOT / "data" / "processed" / "stop_features.parquet"

# ---- feature groups (added one at a time in the ablation) -------------------------
SCHEDULE_CAT = ["line_id", "station_id", "hour", "dow", "month"]
SCHEDULE_NUM = ["is_weekend", "is_holiday", "is_peak", "n_stops", "trip_progress",
                "minutes_into_trip", "toward_ny_hoboken", "stop_sequence"]
SCHEDULE = SCHEDULE_CAT + SCHEDULE_NUM
WEATHER_RAW = ["temp_c", "rhum_pct", "prcp_mm", "wspd_kmh"]
WEATHER_ROLL = ["prcp_3h_mm", "prcp_24h_mm"]
WEATHER_FLAGS = ["snow_flag", "freezing_rain_flag", "rain_flag", "heavy_precip_flag",
                 "heat_flag", "cold_flag", "wind_flag"]
WEATHER = WEATHER_RAW + WEATHER_ROLL + WEATHER_FLAGS          # wind gusts are never reported, so not used
EVENTS = ["event_at_station", "events_any_venue", "nfl_window", "nhl_window", "nba_window"]
LIVE = ["prev_delay"]

STAGES = {                      # main ablation: S -> S+W -> S+W+E -> S+W+E+L
    "S": SCHEDULE,
    "S+W": SCHEDULE + WEATHER,
    "S+W+E": SCHEDULE + WEATHER + EVENTS,
    "S+W+E+L": SCHEDULE + WEATHER + EVENTS + LIVE,
}
WEATHER_STRATEGIES = {          # systematic feature experiment: how should weather be encoded?
    "S + raw weather": SCHEDULE + WEATHER_RAW,
    "S + raw + rolling precipitation": SCHEDULE + WEATHER_RAW + WEATHER_ROLL,
    "S + condition flags only": SCHEDULE + WEATHER_FLAGS,
    "S + all weather (S+W)": SCHEDULE + WEATHER,
}
CATEGORICAL = ["line_id", "station_id"]
TARGET = "is_late5"

EXTRA = ["service_date", "delay_minutes", "is_late10", "is_estimated"]


def load_features(refresh=False):
    """Every non-cancelled stop with all features, targets and a `split` column."""
    if CACHE.exists() and not refresh:
        df = pd.read_parquet(CACHE)
    else:
        cols = list(dict.fromkeys(EXTRA + SCHEDULE + WEATHER + EVENTS + LIVE + [TARGET]))
        t = time.time()
        conn = connect()
        df = copy_query_df(conn, f"SELECT {', '.join(cols)} FROM njt.stop_features "
                                 "ORDER BY service_date, train_run_id, stop_sequence")   # fixed row order
        conn.close()
        df["service_date"] = pd.to_datetime(df.service_date)
        for c in df.columns:
            if c == "service_date":
                continue
            if df[c].dtype == bool:
                df[c] = df[c].astype("int8")
            elif df[c].dtype == object:   # booleans with NULLs (weather flags on hours without weather)
                df[c] = df[c].map({True: 1.0, False: 0.0, "t": 1.0, "f": 0.0}).astype("float32")
            elif df[c].dtype == "float64":
                df[c] = df[c].astype("float32")
            elif df[c].dtype == "int64":
                df[c] = df[c].astype("int32")
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(CACHE, index=False)
        print(f"  exported {len(df):,} rows from njt.stop_features in {time.time() - t:.0f}s")
    df["split"] = np.select(
        [df.service_date <= config.TRAIN_END, df.service_date <= config.VALID_END,
         df.service_date <= config.TEST_END],
        ["train", "valid", "test"], "stress")
    return df


def to_tree_matrix(df, feats, categories=None):
    """Features for tree models: line and station as pandas categories (fixed level sets)."""
    X = df[feats].copy()
    for c in CATEGORICAL:
        if c in X:
            levels = categories[c] if categories else sorted(X[c].unique())
            X[c] = pd.Categorical(X[c], categories=levels)
    return X


def category_levels(df):
    return {c: sorted(df[c].unique()) for c in CATEGORICAL}
