-- =====================================================================
-- 03_features.sql : one modeling row per (non-cancelled) stop
-- Only information known BEFORE the train runs goes in, except prev_delay
-- (the previous stop's delay), which is kept for the separate "live" stage.
-- =====================================================================
SET search_path TO njt, public;

-- Hourly weather with rolling precipitation and simple condition flags.
-- Meteostat condition codes: 14-16 / 21-22 snow, 10-13 / 19-20 freezing rain or sleet.
-- Trenton is missing most condition codes, so snow also counts when it is
-- precipitating at or below 1 C (works for both stations).
-- Flags are never NULL: a missing reading counts as "no evidence" (false). Newark's
-- condition codes are missing for 27% of 2018 hours but 1% of 2019 hours, so a NULL
-- flag would quietly encode the year. Raw readings (temp_c, prcp_mm, ...) keep their NULLs.
DROP MATERIALIZED VIEW IF EXISTS weather_features CASCADE;
CREATE MATERIALIZED VIEW weather_features AS
SELECT wx_station_code, obs_utc, temp_c, rhum_pct, prcp_mm, wspd_kmh, wpgt_kmh, coco,
       sum(prcp_mm) OVER w3  AS prcp_3h_mm,
       sum(prcp_mm) OVER w24 AS prcp_24h_mm,
       (COALESCE(coco IN (14, 15, 16, 21, 22), false)
        OR COALESCE(prcp_mm > 0 AND temp_c <= 1, false))                         AS snow_flag,
       COALESCE(coco IN (10, 11, 12, 13, 19, 20), false)                         AS freezing_rain_flag,
       COALESCE(prcp_mm > 0 AND temp_c > 1, false)                               AS rain_flag,
       COALESCE(prcp_mm >= 4, false)                                             AS heavy_precip_flag,
       COALESCE(temp_c >= 32, false)                                             AS heat_flag,
       COALESCE(temp_c <= -7, false)                                             AS cold_flag,
       COALESCE(wspd_kmh >= 40, false)                                           AS wind_flag   -- gusts (wpgt) are never reported
FROM weather_hourly
WINDOW w3  AS (PARTITION BY wx_station_code ORDER BY obs_utc RANGE BETWEEN INTERVAL '2 hours'  PRECEDING AND CURRENT ROW),
       w24 AS (PARTITION BY wx_station_code ORDER BY obs_utc RANGE BETWEEN INTERVAL '23 hours' PRECEDING AND CURRENT ROW);
CREATE UNIQUE INDEX ON weather_features (wx_station_code, obs_utc);

-- Local clock hours touched by any game window, anywhere (system-wide crowding)
DROP MATERIALIZED VIEW IF EXISTS event_hours CASCADE;
CREATE MATERIALIZED VIEW event_hours AS
SELECT h AS hour_local, count(DISTINCT event_id) AS n_events,
       bool_or(league = 'NFL') AS nfl, bool_or(league = 'NHL') AS nhl, bool_or(league = 'NBA') AS nba
FROM (SELECT DISTINCT event_id, league,
             generate_series(date_trunc('hour', win_start_local), win_end_local, INTERVAL '1 hour') AS h
      FROM event_windows) x
GROUP BY h;
CREATE UNIQUE INDEX ON event_hours (hour_local);

DROP MATERIALIZED VIEW IF EXISTS stop_features CASCADE;
CREATE MATERIALIZED VIEW stop_features AS
WITH station_events AS (     -- stops at a venue's station inside that game's window
    SELECT DISTINCT s.service_date, s.train_run_id, s.stop_sequence
    FROM event_windows w
    JOIN stops s ON s.to_station_id = w.station_id
                AND s.scheduled_local BETWEEN w.win_start_local AND w.win_end_local
    WHERE s.status <> 'cancelled'
)
SELECT
    s.service_date, s.train_run_id, s.stop_sequence,
    t.line_id, s.to_station_id AS station_id, t.origin_station_id, t.dest_station_id,
    st.wx_station_code,
    -- schedule (known in advance)
    extract(hour FROM s.scheduled_local)::smallint            AS hour,
    extract(isodow FROM s.service_date)::smallint             AS dow,
    extract(month FROM s.service_date)::smallint              AS month,
    (extract(isodow FROM s.service_date) >= 6)                AS is_weekend,
    (hol.holiday_date IS NOT NULL)                            AS is_holiday,
    (extract(isodow FROM s.service_date) < 6 AND hol.holiday_date IS NULL
     AND (extract(hour FROM s.scheduled_local) BETWEEN 6 AND 9
          OR extract(hour FROM s.scheduled_local) BETWEEN 16 AND 19)) AS is_peak,
    t.n_stops,
    round(s.stop_sequence::numeric / t.n_stops, 3)::real      AS trip_progress,
    (extract(epoch FROM s.scheduled_local - t.first_sched_local) / 60)::real AS minutes_into_trip,
    (t.dest_station_id IN (SELECT station_id FROM stations
                           WHERE station_name IN ('New York Penn Station', 'Hoboken'))) AS toward_ny_hoboken,
    -- weather at the scheduled hour, from the nearer airport
    wf.temp_c, wf.rhum_pct, wf.prcp_mm, wf.prcp_3h_mm, wf.prcp_24h_mm, wf.wspd_kmh, wf.wpgt_kmh,
    wf.snow_flag, wf.freezing_rain_flag, wf.rain_flag, wf.heavy_precip_flag, wf.heat_flag, wf.cold_flag, wf.wind_flag,
    -- events
    (se.train_run_id IS NOT NULL)                             AS event_at_station,
    COALESCE(eh.n_events, 0)::smallint                        AS events_any_venue,
    COALESCE(eh.nfl, false) AS nfl_window, COALESCE(eh.nhl, false) AS nhl_window, COALESCE(eh.nba, false) AS nba_window,
    -- live-predictor feature (only used in the last ablation stage)
    lag(s.delay_minutes) OVER (PARTITION BY s.train_run_id ORDER BY s.stop_sequence)::real AS prev_delay,
    -- targets
    s.delay_minutes::real AS delay_minutes, s.is_late5, s.is_late10,
    (s.status = 'estimated') AS is_estimated
FROM stops s
JOIN trains t      ON t.train_run_id = s.train_run_id AND t.service_date = s.service_date
JOIN stations st   ON st.station_id = s.to_station_id
LEFT JOIN holidays hol        ON hol.holiday_date = s.service_date
LEFT JOIN weather_features wf ON wf.wx_station_code = st.wx_station_code AND wf.obs_utc = s.sched_hour_utc
LEFT JOIN station_events se   ON se.service_date = s.service_date AND se.train_run_id = s.train_run_id
                             AND se.stop_sequence = s.stop_sequence
LEFT JOIN event_hours eh      ON eh.hour_local = date_trunc('hour', s.scheduled_local)
WHERE s.status <> 'cancelled';

CREATE INDEX ON stop_features (service_date);
ANALYZE stop_features;
