# Database schema: `njtransit` (PostgreSQL 16, schema `njt`)

The database is the core of the project: every raw file is bulk-loaded into it, cleaned with SQL,
joined across sources with SQL, and the modeling table is a materialized view. Python only reads
the finished views.

* Build everything: `python run_pipeline.py` (about 6 minutes; see the README for setup)
* Schema only, no data: `docs/schema_dump.sql` (`pg_dump --schema-only`)
* DDL source files, in build order:

| File | What it creates |
|---|---|
| `sql/01_schema.sql` | 17 tables with keys, foreign keys, CHECK constraints, generated columns, monthly partitions |
| `sql/02_indexes.sql` | 5 secondary indexes (chosen with the benchmark in `analysis/benchmark_indexes.py`) |
| `sql/03_features.sql` | `weather_features`, `event_hours`, `stop_features` (materialized views) |
| `sql/04_views.sql` | `train_summary`, `daily_line_summary` (materialized), `v_stop_detail` (view) |
| `sql/05_queries.sql` | 12 representative analytical queries, run from Python by `analysis/run_queries.py` |
| `sql/benchmark_queries.sql` | the 5 queries used to measure index and partition benefit |

## Entity-relationship diagram

A printable version is `docs/er_diagram.png` (drawn from `docs/er_diagram.dot` with Graphviz:
`dot -Tpng -Gdpi=220 docs/er_diagram.dot -o docs/er_diagram.png`). GitHub renders the Mermaid version below.

```mermaid
erDiagram
    LINES ||--o{ TRAINS : "runs"
    STATIONS ||--o{ TRAINS : "origin / destination"
    TRAINS ||--|{ STOPS : "has"
    STATIONS ||--o{ STOPS : "from / to"
    STATIONS ||--o{ STATION_ALIASES : "known as"
    WEATHER_STATIONS ||--o{ STATIONS : "nearest airport"
    WEATHER_STATIONS ||--o{ WEATHER_HOURLY : "observes"
    VENUES ||--o{ EVENTS : "hosts"
    VENUES ||--o{ VENUE_ALIASES : "known as"
    VENUES ||--o{ VENUE_STATION_MAP : "served by"
    STATIONS ||--o{ VENUE_STATION_MAP : "serves"
    EVENTS ||--o{ EVENT_WINDOWS : "crowd window"
    STATIONS ||--o{ EVENT_WINDOWS : "at"

    LINES { smallint line_id PK
            text line_name UK
            text raw_name UK
            text official_code }
    STATIONS { int station_id PK
               text station_name
               text match_method
               real match_score
               float lat
               float lon
               text wx_station_code FK }
    TRAINS { bigint train_run_id PK
             date service_date
             text train_id
             smallint line_id FK
             int origin_station_id FK
             int dest_station_id FK
             smallint n_stops
             timestamp first_sched_local }
    STOPS { date service_date PK
            bigint train_run_id PK,FK
            smallint stop_sequence PK
            int from_station_id FK
            int to_station_id FK
            timestamp scheduled_local
            timestamptz scheduled_utc
            timestamptz actual_utc
            numeric delay_minutes
            text status
            text dst_flag
            bool is_late5 "generated"
            bool is_late10 "generated" }
    WEATHER_STATIONS { text wx_station_code PK
                       text meteostat_id UK
                       text wx_name }
    WEATHER_HOURLY { text wx_station_code PK,FK
                     timestamptz obs_utc PK
                     real temp_c
                     real prcp_mm
                     real wspd_kmh
                     smallint coco }
    VENUES { smallint venue_id PK
             text venue_name UK }
    EVENTS { int event_id PK
             text league
             text source_game_id
             smallint venue_id FK
             timestamptz start_utc }
    EVENT_WINDOWS { int event_id PK,FK
                    int station_id PK,FK
                    timestamp win_start_local
                    timestamp win_end_local }
    VENUE_STATION_MAP { smallint venue_id PK,FK
                        int station_id PK,FK
                        text role }
    STATION_ALIASES { text alias PK
                      int station_id FK }
    VENUE_ALIASES { text alias PK
                    smallint venue_id FK }
```

Stand-alone tables (no foreign keys): `holidays`, `njt_monthly_official` (joined on year/month/line
code), `invalid_trains` (anti-joined during cleaning), `etl_log` (audit), `staging_raw_stops`
(UNLOGGED landing table, emptied after cleaning).

## Design decisions

* **Normalization (3NF).** The raw files repeat the line name, both station names and the train's
  route on every one of 6.3 million rows. Those facts now live once in `lines`, `stations` and
  `trains`; `stops` keeps only what changes per stop. Station names that differ between sources
  ("Secaucus Upper Lvl", "Secaucus Junction Upper Level") resolve through `station_aliases`.
* **Surrogate key for a train run.** `train_id` repeats every day, so `trains` has a surrogate
  `train_run_id` with `UNIQUE (service_date, train_id)` as the natural key.
* **Partitioning.** `stops` is range-partitioned by `service_date`, one partition per month (27).
  Queries that filter or join on `service_date` touch only the months they need (benchmark Q2b).
* **Time zones.** Every timestamp is stored both as local wall-clock time (what riders see) and
  as UTC (for correct arithmetic across daylight-saving changes). `dst_flag` marks the 146 rows
  where the fall-back or spring-forward hour had to be resolved.
* **Constraints as data-quality rules.** CHECKs reject negative delays, a schedule outside the
  service day, out-of-range weather readings and unknown statuses; a cancelled stop is the only
  stop allowed to have no actual time. Loads that break a rule fail instead of storing bad rows.
* **Generated columns.** `is_late5` and `is_late10` are computed by PostgreSQL from
  `delay_minutes`, so the target can never disagree with the delay.
* **Audit trail.** Each cleaning step writes rows in/out to `etl_log` (query `q12_etl_audit`).

## Tables

| Table | Rows | Grain | Key columns and rules |
|---|---:|---|---|
| `lines` | 11 | rail line | `official_code` links to NJ Transit's monthly report codes (Princeton has none) |
| `stations` | 167 | station | `match_method` in exact / normalized / fuzzy / manual; lat 38.5..41.5, lon -76..-73.5; nearest weather station |
| `station_aliases` | 191 | name variant | every spelling seen in any source, pointing to one `station_id` |
| `trains` | 443,784 | train x service day | `UNIQUE (service_date, train_id)`; origin, destination, number of stops |
| `stops` | 5,750,868 | stop of a train run | PK `(service_date, train_run_id, stop_sequence)`; 27 monthly partitions; status in departed / estimated / cancelled |
| `invalid_trains` | 25,383 | flagged train-day | scraper's own list of broken train records (removed from `stops`) |
| `weather_stations` | 2 | airport | Newark (KEWR) and Trenton (KTTN) |
| `weather_hourly` | 39,691 | station x hour | PK `(wx_station_code, obs_utc)`; CHECKs on every reading; condition code 1..27 |
| `venues` | 3 | arena / stadium | MetLife Stadium, Prudential Center, Madison Square Garden |
| `venue_aliases` | 3 | name variant | |
| `venue_station_map` | 4 | venue x station | role primary (walkable) or transfer |
| `events` | 296 | home game | `UNIQUE (league, source_game_id)`; league in NFL / NHL / NBA |
| `event_windows` | 328 | game x mapped station | crowd window from 3 h before to 4.5 h after the start, local time |
| `holidays` | 40 | date | US federal and NJ state holidays |
| `njt_monthly_official` | 1,055 | month x line group | NJ Transit's published on-time % and cancellations |
| `etl_log` | 24 | cleaning step | rows in, rows out, note |
| `staging_raw_stops` | 0 after load | raw CSV row | UNLOGGED, all TEXT; filled by COPY, cleaned with SQL, then emptied |

## Derived objects

| Object | Rows | Purpose |
|---|---:|---|
| `weather_features` (MV) | 39,691 | hourly weather plus 3 h / 24 h rolling precipitation (window functions with RANGE frames) and 7 condition flags; flags are never NULL |
| `event_hours` (MV) | 2,123 | each clock hour touched by any game window, with counts by league |
| `stop_features` (MV) | 5,670,934 | one modeling row per non-cancelled stop: schedule, weather at the scheduled hour, events, previous-stop delay (LAG), targets |
| `train_summary` (MV) | 443,784 | one row per train run: final-stop delay, NJ Transit on-time flag, cancelled / estimated stop counts |
| `daily_line_summary` (MV) | 9,100 | day x line plus a system row per day (GROUPING SETS), with that day's weather and number of games |
| `v_stop_detail` (view) | | stops with line and station names, for ad-hoc browsing |

Refresh after new data: `REFRESH MATERIALIZED VIEW njt.weather_features;` then the views that
depend on it, or simply rerun `sql/03_features.sql` and `sql/04_views.sql`.

## Indexes

| Index | Used by | Measured effect (median of 5 runs, `reports/tables/index_benchmark.csv`) |
|---|---|---|
| `ix_stops_station_time (to_station_id, scheduled_local)` | station timelines, event windows | 441 ms to 1.0 ms (Q1); 6.3 s to 0.20 s (Q4) |
| `ix_stops_sched_hour (sched_hour_utc)` | stop-to-weather join | 465 ms to 16 ms (Q3) |
| `ix_stops_train (train_run_id)` | train-level rollups, LAG over a run | |
| `ix_trains_line_date (line_id, service_date)` | line and date filters | no gain on its own (Q2a); the partition key in the join gives 29x (Q2b) |
| `ix_events_venue_time (venue_id, start_utc)` | event lookups | |

Plus the primary keys and unique constraints listed above. EXPLAIN ANALYZE output for each
benchmark query before and after indexing is in `reports/tables/explain/`.
