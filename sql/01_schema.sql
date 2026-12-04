-- =====================================================================
-- CS 210 Project: What Really Causes NJ Transit Rail Delays?
-- 01_schema.sql : tables, keys and constraints (indexes live in 02_indexes.sql
-- so we can time the key queries before and after adding them).
-- Target: PostgreSQL 14+
-- =====================================================================

DROP SCHEMA IF EXISTS njt CASCADE;
CREATE SCHEMA njt;
SET search_path TO njt, public;

-- ---------------------------------------------------------------------
-- Pipeline bookkeeping
-- ---------------------------------------------------------------------
CREATE TABLE etl_log (
    log_id      SERIAL PRIMARY KEY,
    step        TEXT        NOT NULL,
    rows_in     BIGINT,
    rows_out    BIGINT,
    note        TEXT,
    logged_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Raw copy of every monthly CSV, loaded with COPY exactly as published.
-- Everything is TEXT here on purpose: type problems are found in SQL, not
-- by the loader silently dropping rows.
CREATE UNLOGGED TABLE staging_raw_stops (
    source_file     TEXT NOT NULL,
    date            TEXT,
    train_id        TEXT,
    stop_sequence   TEXT,
    from_name       TEXT,
    from_id         TEXT,
    to_name         TEXT,
    to_id           TEXT,
    scheduled_time  TEXT,
    actual_time     TEXT,
    delay_minutes   TEXT,
    status          TEXT,
    line            TEXT,
    type            TEXT
);

-- Trains the scraper itself flagged as invalid (set aside, never modeled)
CREATE TABLE invalid_trains (
    invalid_id    SERIAL PRIMARY KEY,
    service_date  DATE NOT NULL,
    train_id      TEXT NOT NULL,
    reason        TEXT NOT NULL,
    source_file   TEXT NOT NULL
);

-- ---------------------------------------------------------------------
-- Reference tables
-- ---------------------------------------------------------------------
CREATE TABLE lines (
    line_id    SMALLSERIAL PRIMARY KEY,
    line_name      TEXT NOT NULL UNIQUE,      -- canonical, e.g. 'Northeast Corridor'
    raw_name       TEXT NOT NULL UNIQUE,      -- as scraped, e.g. 'Northeast Corrdr'
    official_code  TEXT                       -- code NJ Transit uses in its monthly reports
);

CREATE TABLE weather_stations (
    wx_station_code TEXT PRIMARY KEY,         -- ICAO code, e.g. 'KEWR'
    meteostat_id    TEXT NOT NULL UNIQUE,
    wx_name         TEXT NOT NULL,
    elevation_m     REAL,
    lat             DOUBLE PRECISION NOT NULL,
    lon             DOUBLE PRECISION NOT NULL
);

CREATE TABLE stations (
    station_id       INTEGER PRIMARY KEY,     -- NJ Transit station id used by the scrape
    station_name     TEXT NOT NULL,           -- canonical name (scrape spelling)
    ref_name         TEXT,                    -- name in the reference station list
    match_method     TEXT NOT NULL DEFAULT 'unmatched'
                     CHECK (match_method IN ('exact','normalized','fuzzy','manual','unmatched')),
    match_score      REAL CHECK (match_score BETWEEN 0 AND 100),
    lat              DOUBLE PRECISION CHECK (lat BETWEEN 38.5 AND 41.5),
    lon              DOUBLE PRECISION CHECK (lon BETWEEN -76.0 AND -73.5),
    wx_station_code  TEXT REFERENCES weather_stations (wx_station_code)
);

-- Every spelling of a station name we have seen, so later sources
-- (events, official reports) can be matched to a station id.
CREATE TABLE station_aliases (
    alias       TEXT PRIMARY KEY,
    station_id  INTEGER NOT NULL REFERENCES stations (station_id),
    source      TEXT NOT NULL
);

CREATE TABLE holidays (
    holiday_date  DATE PRIMARY KEY,
    holiday_name  TEXT NOT NULL
);

-- ---------------------------------------------------------------------
-- Core rail facts
-- ---------------------------------------------------------------------
-- One row per train per service day
CREATE TABLE trains (
    train_run_id       BIGSERIAL PRIMARY KEY,
    service_date       DATE     NOT NULL,
    train_id           TEXT     NOT NULL,
    line_id            SMALLINT NOT NULL REFERENCES lines (line_id),
    origin_station_id  INTEGER  NOT NULL REFERENCES stations (station_id),
    dest_station_id    INTEGER  NOT NULL REFERENCES stations (station_id),
    n_stops            SMALLINT NOT NULL CHECK (n_stops >= 1),
    first_sched_local  TIMESTAMP NOT NULL,
    UNIQUE (service_date, train_id)
);

-- One row per train per stop, range partitioned by month of service date.
-- The partition key has to be part of the primary key in PostgreSQL.
CREATE TABLE stops (
    service_date     DATE        NOT NULL,
    train_run_id     BIGINT      NOT NULL REFERENCES trains (train_run_id),
    stop_sequence    SMALLINT    NOT NULL CHECK (stop_sequence >= 1),
    from_station_id  INTEGER     NOT NULL REFERENCES stations (station_id),
    to_station_id    INTEGER     NOT NULL REFERENCES stations (station_id),
    scheduled_local  TIMESTAMP   NOT NULL,    -- wall clock time in New York, as published
    scheduled_utc    TIMESTAMPTZ NOT NULL,    -- same instant with DST resolved
    sched_hour_utc   TIMESTAMPTZ NOT NULL,    -- scheduled_utc truncated to the hour (weather join key)
    actual_utc       TIMESTAMPTZ,             -- NULL for cancelled stops (the scrape stores its own clock time there)
    delay_minutes    NUMERIC(7,2) CHECK (delay_minutes >= 0),
    status           TEXT        NOT NULL CHECK (status IN ('departed','estimated','cancelled')),
    dst_flag         TEXT        CHECK (dst_flag IN ('ambiguous_first','ambiguous_second','nonexistent_shifted')),
    is_late5         BOOLEAN GENERATED ALWAYS AS (delay_minutes >= 5)  STORED,
    is_late10        BOOLEAN GENERATED ALWAYS AS (delay_minutes >= 10) STORED,
    PRIMARY KEY (service_date, train_run_id, stop_sequence),
    CHECK (status = 'cancelled' OR (actual_utc IS NOT NULL AND delay_minutes IS NOT NULL)),
    CHECK (scheduled_local >= service_date::timestamp
           AND scheduled_local <  service_date::timestamp + INTERVAL '30 hours')
) PARTITION BY RANGE (service_date);

-- Monthly partitions: March 2018 through May 2020 (27 months)
DO $$
DECLARE m DATE := DATE '2018-03-01';
BEGIN
    WHILE m < DATE '2020-06-01' LOOP
        EXECUTE format(
            'CREATE TABLE njt.stops_%s PARTITION OF njt.stops FOR VALUES FROM (%L) TO (%L)',
            to_char(m, 'YYYY_MM'), m, (m + INTERVAL '1 month')::date);
        m := (m + INTERVAL '1 month')::date;
    END LOOP;
END $$;

-- ---------------------------------------------------------------------
-- Weather
-- ---------------------------------------------------------------------
CREATE TABLE weather_hourly (
    wx_station_code TEXT        NOT NULL REFERENCES weather_stations (wx_station_code),
    obs_utc         TIMESTAMPTZ NOT NULL,                     -- Meteostat hours are UTC
    temp_c          REAL CHECK (temp_c BETWEEN -40 AND 50),
    rhum_pct        REAL CHECK (rhum_pct BETWEEN 0 AND 100),
    prcp_mm         REAL CHECK (prcp_mm >= 0),               -- precipitation in the hour
    snwd_cm         REAL CHECK (snwd_cm >= 0),               -- snow depth (often missing)
    wdir_deg        REAL CHECK (wdir_deg BETWEEN 0 AND 360),
    wspd_kmh        REAL CHECK (wspd_kmh >= 0),
    wpgt_kmh        REAL CHECK (wpgt_kmh >= 0),              -- peak gust
    pres_hpa        REAL CHECK (pres_hpa BETWEEN 900 AND 1100),
    cldc_okta       REAL CHECK (cldc_okta BETWEEN 0 AND 8),  -- cloud cover
    coco            SMALLINT CHECK (coco BETWEEN 1 AND 27),  -- Meteostat condition code
    PRIMARY KEY (wx_station_code, obs_utc)
);

-- ---------------------------------------------------------------------
-- Events
-- ---------------------------------------------------------------------
CREATE TABLE venues (
    venue_id    SMALLSERIAL PRIMARY KEY,
    venue_name  TEXT NOT NULL UNIQUE,
    city        TEXT NOT NULL,
    lat         DOUBLE PRECISION NOT NULL,
    lon         DOUBLE PRECISION NOT NULL
);

CREATE TABLE venue_aliases (
    alias     TEXT PRIMARY KEY,
    venue_id  SMALLINT NOT NULL REFERENCES venues (venue_id)
);

-- Which rail stations each venue's crowd uses
CREATE TABLE venue_station_map (
    venue_id     SMALLINT NOT NULL REFERENCES venues (venue_id),
    station_id   INTEGER  NOT NULL REFERENCES stations (station_id),
    role         TEXT     NOT NULL CHECK (role IN ('primary','transfer')),
    walk_km      REAL,
    PRIMARY KEY (venue_id, station_id)
);

CREATE TABLE events (
    event_id        SERIAL PRIMARY KEY,
    league          TEXT        NOT NULL CHECK (league IN ('NFL','NHL','NBA')),
    source_game_id  TEXT        NOT NULL,
    season          TEXT        NOT NULL,
    game_type       TEXT        NOT NULL,     -- regular / postseason / preseason
    venue_id        SMALLINT    NOT NULL REFERENCES venues (venue_id),
    home_team       TEXT        NOT NULL,
    away_team       TEXT        NOT NULL,
    start_utc       TIMESTAMPTZ NOT NULL,
    UNIQUE (league, source_game_id)
);

-- Each game expanded to the stations its crowd uses, with the time window
-- (local time) in which a stop counts as an "event stop". Precomputing this
-- turns the event join into a simple indexed range join.
CREATE TABLE event_windows (
    event_id         INTEGER   NOT NULL REFERENCES events (event_id) ON DELETE CASCADE,
    station_id       INTEGER   NOT NULL REFERENCES stations (station_id),
    league           TEXT      NOT NULL,
    win_start_local  TIMESTAMP NOT NULL,
    win_end_local    TIMESTAMP NOT NULL CHECK (win_end_local > win_start_local),
    PRIMARY KEY (event_id, station_id)
);

-- ---------------------------------------------------------------------
-- NJ Transit official monthly performance (used to check the scrape)
-- ---------------------------------------------------------------------
CREATE TABLE njt_monthly_official (
    year           SMALLINT NOT NULL,
    month          SMALLINT NOT NULL CHECK (month BETWEEN 1 AND 12),
    scope          TEXT     NOT NULL,      -- 'SYSTEM' or an NJ Transit line code (NEC, NJCL, MNE, ...)
    scope_name     TEXT     NOT NULL,
    on_time_trains INTEGER  CHECK (on_time_trains >= 0),
    total_trains   INTEGER  CHECK (total_trains >= 0),
    otp_pct        NUMERIC(5,2) CHECK (otp_pct BETWEEN 0 AND 100),
    cancelled      INTEGER  CHECK (cancelled >= 0),
    PRIMARY KEY (year, month, scope)
);
