"""Step 2: clean the staged rail rows in SQL and build lines, stations, trains and stops.

Every cleaning rule logs how many rows it removed (njt.etl_log), so the
data quality section of the report comes straight from the database.

    python -m etl.clean_rail
"""
import pandas as pd

import config
from etl.db import connect, log_step, scalar, query_df, copy_df, timer

# Scraped line names -> official line names
LINE_NAMES = {
    "Northeast Corrdr": "Northeast Corridor",
    "No Jersey Coast": "North Jersey Coast Line",
    "Morristown Line": "Morristown Line",
    "Main Line": "Main Line",
    "Bergen Co. Line": "Bergen County Line",
    "Raritan Valley": "Raritan Valley Line",
    "Montclair-Boonton": "Montclair-Boonton Line",
    "Gladstone Branch": "Gladstone Branch",
    "Pascack Valley": "Pascack Valley Line",
    "Atl. City Line": "Atlantic City Line",
    "Princeton Shuttle": "Princeton Branch",
    "Meadowlands Rail": "Meadowlands Rail Line",
}

# Fall-back dates in the study window: 01:00-01:59 local happens twice
FALL_BACK_DATES = ("2018-11-04", "2019-11-03")

SYNTHETIC_ID_START = 900001   # for station names that never come with an id


def count(conn, table="njt.clean_stops"):
    return scalar(conn, f"SELECT count(*) FROM {table}")


def run(conn, sql):
    with conn.cursor() as cur:
        cur.execute(sql)
    conn.commit()


def clean(conn):
    n_raw = count(conn, "njt.staging_raw_stops")

    run(conn, """
        DROP TABLE IF EXISTS njt.clean_stops;
        CREATE UNLOGGED TABLE njt.clean_stops AS
        SELECT source_file,
               date::date                                   AS service_date,
               trim(train_id)                               AS train_id,
               NULLIF(stop_sequence, '')::numeric::smallint AS stop_sequence,
               trim(from_name)                              AS from_name,
               NULLIF(from_id, '')::numeric::int            AS from_id,
               trim(to_name)                                AS to_name,
               NULLIF(to_id, '')::numeric::int              AS to_id,
               NULLIF(scheduled_time, '')::timestamp        AS scheduled_local,
               NULLIF(actual_time, '')::timestamp           AS actual_local,
               NULLIF(delay_minutes, '')::numeric           AS delay_minutes,
               trim(status)                                 AS status,
               trim(line)                                   AS line_raw
        FROM njt.staging_raw_stops
        WHERE type = 'NJ Transit';""")
    n1 = count(conn)
    log_step(conn, "keep_nj_transit_only", n_raw, n1, f"removed {n_raw - n1:,} Amtrak rows")

    # Rows with no stop sequence / schedule are stations the train passed without a
    # scheduled stop (e.g. seasonal Monmouth Park). No schedule means no delay.
    run(conn, "DELETE FROM njt.clean_stops WHERE stop_sequence IS NULL OR scheduled_local IS NULL")
    n2 = count(conn)
    log_step(conn, "drop_unscheduled_rows", n1, n2, "missing stop_sequence or scheduled time")

    n_distinct = scalar(conn, "SELECT count(*) FROM (SELECT DISTINCT * FROM njt.clean_stops) d")
    # Exact duplicates and same (date, train, stop) recorded twice: keep the best row
    # (departed > estimated > cancelled, then the latest observation, then a fixed tie-break).
    run(conn, """
        CREATE UNLOGGED TABLE njt.clean_dedup AS
        SELECT * FROM (
            SELECT c.*, row_number() OVER (
                PARTITION BY service_date, train_id, stop_sequence
                ORDER BY CASE status WHEN 'departed' THEN 1 WHEN 'estimated' THEN 2 ELSE 3 END,
                         actual_local DESC NULLS LAST,
                         -- full tie-break so every rebuild keeps exactly the same row
                         delay_minutes DESC NULLS LAST, scheduled_local, from_id, to_id,
                         from_name, to_name, line_raw, source_file) AS rn
            FROM njt.clean_stops c) x
        WHERE rn = 1;
        ALTER TABLE njt.clean_dedup DROP COLUMN rn;
        DROP TABLE njt.clean_stops;
        ALTER TABLE njt.clean_dedup RENAME TO clean_stops;""")
    n3 = count(conn)
    log_step(conn, "drop_duplicates", n2, n3,
             f"exact duplicates={n2 - n_distinct:,}; same train/date/stop kept once={n_distinct - n3:,}")

    run(conn, """DELETE FROM njt.clean_stops c USING njt.invalid_trains i
                 WHERE c.service_date = i.service_date AND c.train_id = i.train_id""")
    n4 = count(conn)
    log_step(conn, "drop_scraper_flagged_invalid_trains", n3, n4, "train/date pairs listed in invalid_trains files")

    run(conn, f"""DELETE FROM njt.clean_stops
                  WHERE scheduled_local <  service_date::timestamp
                     OR scheduled_local >= service_date::timestamp + INTERVAL '30 hours'""")
    n5 = count(conn)
    log_step(conn, "drop_schedule_outside_service_day", n4, n5, "scheduled time not within 30h of service date")

    run(conn, f"""DELETE FROM njt.clean_stops
                  WHERE status <> 'cancelled'
                    AND (actual_local IS NULL OR delay_minutes IS NULL OR delay_minutes < 0
                         OR delay_minutes > {config.MAX_DELAY_MIN}
                         OR actual_local < scheduled_local - INTERVAL '30 minutes')""")
    n6 = count(conn)
    log_step(conn, "drop_impossible_values", n5, n6,
             f"delay > {config.MAX_DELAY_MIN} min, negative, missing, or actual > 30 min before schedule")

    # For cancelled stops the scrape writes its own clock time into actual_time
    run(conn, "UPDATE njt.clean_stops SET actual_local = NULL, delay_minutes = NULL WHERE status = 'cancelled'")
    log_step(conn, "null_actual_for_cancelled", n6, n6,
             f"{scalar(conn, 'SELECT count(*) FROM njt.clean_stops WHERE status = %s', ('cancelled',)):,} cancelled stops kept with NULL actual time")


def build_lines(conn):
    raw = query_df(conn, "SELECT DISTINCT line_raw FROM njt.clean_stops ORDER BY 1")
    unknown = set(raw.line_raw) - set(LINE_NAMES)
    assert not unknown, f"unmapped line names: {unknown}"
    df = pd.DataFrame({"raw_name": raw.line_raw, "line_name": raw.line_raw.map(LINE_NAMES)})
    copy_df(conn, df, "njt.lines", ["line_name", "raw_name"])
    log_step(conn, "build_lines", len(raw), len(df))


def build_stations(conn):
    pairs = query_df(conn, """
        SELECT name, id, count(*) AS n FROM (
            SELECT from_name AS name, from_id AS id FROM njt.clean_stops
            UNION ALL
            SELECT to_name, to_id FROM njt.clean_stops) s
        GROUP BY name, id""")
    with_id = pairs.dropna(subset=["id"]).copy()
    with_id["id"] = with_id["id"].astype(int)
    # one id per name and one name per id (verified during profiling)
    assert with_id.groupby("name").id.nunique().max() == 1
    assert with_id.groupby("id").name.nunique().max() == 1
    stations = with_id.groupby("id", as_index=False).agg(station_name=("name", "first"))
    stations = stations.rename(columns={"id": "station_id"})

    no_id = sorted(set(pairs.loc[pairs.id.isna(), "name"]) - set(with_id.name))
    extra = pd.DataFrame({"station_id": range(SYNTHETIC_ID_START, SYNTHETIC_ID_START + len(no_id)),
                          "station_name": no_id})
    stations = pd.concat([stations, extra], ignore_index=True)
    stations["match_method"] = "unmatched"
    copy_df(conn, stations, "njt.stations", ["station_id", "station_name", "match_method"])

    aliases = stations.rename(columns={"station_name": "alias"})[["alias", "station_id"]].copy()
    aliases["source"] = "kaggle_scrape"
    copy_df(conn, aliases, "njt.station_aliases")

    # fill the missing ids from the alias table
    run(conn, """
        UPDATE njt.clean_stops c SET from_id = a.station_id FROM njt.station_aliases a
        WHERE c.from_id IS NULL AND a.alias = c.from_name;
        UPDATE njt.clean_stops c SET to_id = a.station_id FROM njt.station_aliases a
        WHERE c.to_id IS NULL AND a.alias = c.to_name;""")
    left = scalar(conn, "SELECT count(*) FROM njt.clean_stops WHERE from_id IS NULL OR to_id IS NULL")
    assert left == 0
    log_step(conn, "build_stations", len(pairs), len(stations),
             f"{len(no_id)} names without an id got synthetic ids: {', '.join(no_id)}")


def build_trains(conn):
    run(conn, """
        INSERT INTO njt.trains (service_date, train_id, line_id, origin_station_id, dest_station_id,
                                n_stops, first_sched_local)
        SELECT f.service_date, f.train_id, l.line_id, f.from_id, d.to_id, a.n_stops, a.first_sched
        FROM (SELECT DISTINCT ON (service_date, train_id) service_date, train_id, from_id, line_raw
              FROM njt.clean_stops ORDER BY service_date, train_id, stop_sequence) f
        JOIN (SELECT DISTINCT ON (service_date, train_id) service_date, train_id, to_id
              FROM njt.clean_stops ORDER BY service_date, train_id, stop_sequence DESC) d
          USING (service_date, train_id)
        JOIN (SELECT service_date, train_id, count(*) AS n_stops, min(scheduled_local) AS first_sched
              FROM njt.clean_stops GROUP BY 1, 2) a USING (service_date, train_id)
        JOIN njt.lines l ON l.raw_name = f.line_raw
        ORDER BY f.service_date, f.train_id;     -- fixed order, so train_run_id is the same on every rebuild""")
    log_step(conn, "build_trains", None, count(conn, "njt.trains"), "one row per train per service date")


def build_stops(conn):
    fb = ", ".join(f"DATE '{d}'" for d in FALL_BACK_DATES)
    run(conn, f"""
        INSERT INTO njt.stops (service_date, train_run_id, stop_sequence, from_station_id, to_station_id,
                               scheduled_local, scheduled_utc, sched_hour_utc, actual_utc,
                               delay_minutes, status, dst_flag)
        WITH base AS (
            SELECT c.*, t.train_run_id,
                   -- wall clock 01:00-01:59 on a fall-back night happens twice
                   (c.scheduled_local::date IN ({fb})
                    AND c.scheduled_local::time >= TIME '01:00' AND c.scheduled_local::time < TIME '02:00') AS amb,
                   max(c.scheduled_local) OVER (PARTITION BY c.service_date, c.train_id ORDER BY c.stop_sequence
                        ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS prev_max
            FROM njt.clean_stops c
            JOIN njt.trains t ON t.service_date = c.service_date AND t.train_id = c.train_id
        ), sched AS (
            SELECT b.*,
                   CASE
                     -- clock went backwards inside the trip -> second pass of the hour (EST, UTC-5)
                     WHEN amb AND prev_max > scheduled_local THEN (scheduled_local + INTERVAL '5 hours') AT TIME ZONE 'UTC'
                     WHEN amb THEN (scheduled_local + INTERVAL '4 hours') AT TIME ZONE 'UTC'   -- first pass (EDT, UTC-4)
                     ELSE scheduled_local AT TIME ZONE '{config.TZ}'  -- PostgreSQL shifts spring-forward gap times +1h
                   END AS s_utc,
                   CASE
                     WHEN amb AND prev_max > scheduled_local THEN 'ambiguous_second'
                     WHEN amb THEN 'ambiguous_first'
                     WHEN (scheduled_local AT TIME ZONE '{config.TZ}') AT TIME ZONE '{config.TZ}' <> scheduled_local
                       THEN 'nonexistent_shifted'
                   END AS dst_flag
            FROM base b
        ), act AS (
            SELECT s.*,
                   CASE
                     WHEN actual_local IS NULL THEN NULL
                     -- ambiguous actual time: pick the reading closest to schedule + reported delay
                     WHEN actual_local::date IN ({fb})
                          AND actual_local::time >= TIME '01:00' AND actual_local::time < TIME '02:00'
                       THEN CASE WHEN abs(extract(epoch FROM ((actual_local + INTERVAL '4 hours') AT TIME ZONE 'UTC')
                                          - s_utc) / 60 - delay_minutes)
                                   <= abs(extract(epoch FROM ((actual_local + INTERVAL '5 hours') AT TIME ZONE 'UTC')
                                          - s_utc) / 60 - delay_minutes)
                                 THEN (actual_local + INTERVAL '4 hours') AT TIME ZONE 'UTC'
                                 ELSE (actual_local + INTERVAL '5 hours') AT TIME ZONE 'UTC' END
                     ELSE actual_local AT TIME ZONE '{config.TZ}'
                   END AS a_utc
            FROM sched s
        )
        SELECT service_date, train_run_id, stop_sequence, from_id, to_id,
               scheduled_local, s_utc, date_trunc('hour', s_utc AT TIME ZONE 'UTC') AT TIME ZONE 'UTC', a_utc,
               -- delay recomputed on true instants (source clips early arrivals to 0, so do we)
               CASE WHEN a_utc IS NULL THEN NULL
                    ELSE round(GREATEST(0, extract(epoch FROM a_utc - s_utc) / 60)::numeric, 2) END,
               status, dst_flag
        FROM act;""")
    n = count(conn, "njt.stops")
    log_step(conn, "build_stops", count(conn), n, "DST resolved, delay recomputed in UTC")

    mism = query_df(conn, """
        SELECT count(*) FILTER (WHERE abs(s.delay_minutes - c.delay_minutes) > 1) AS n_mismatch,
               count(*) FILTER (WHERE s.dst_flag IS NOT NULL) AS n_dst_rows
        FROM njt.stops s
        JOIN njt.trains t USING (train_run_id)
        JOIN njt.clean_stops c ON c.service_date = t.service_date AND c.train_id = t.train_id
                              AND c.stop_sequence = s.stop_sequence
        WHERE s.status <> 'cancelled'""")
    log_step(conn, "check_recomputed_delay", None, None,
             f"rows where UTC delay differs from scraped delay by >1 min: {int(mism.n_mismatch[0]):,}; "
             f"rows touched by DST handling: {int(mism.n_dst_rows[0]):,}")
    run(conn, "DROP TABLE IF EXISTS njt.clean_stops")   # working table, no longer needed


def build_holidays(conn):
    import holidays as hol
    years = range(2018, 2021)
    us = hol.country_holidays("US", subdiv="NJ", years=years)
    df = pd.DataFrame(sorted(us.items()), columns=["holiday_date", "holiday_name"])
    copy_df(conn, df, "njt.holidays")
    log_step(conn, "build_holidays", None, len(df), "US federal + NJ state holidays (python-holidays)")


def main():
    conn = connect()
    with timer("clean"):
        clean(conn)
    with timer("lines/stations"):
        build_lines(conn)
        build_stations(conn)
    with timer("trains"):
        build_trains(conn)
    with timer("stops"):
        build_stops(conn)
    build_holidays(conn)
    run(conn, "ANALYZE njt.stops; ANALYZE njt.trains;")
    conn.close()


if __name__ == "__main__":
    main()
