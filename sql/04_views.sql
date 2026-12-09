-- =====================================================================
-- 04_views.sql : analytical views built on the cleaned tables
--   train_summary       one row per train run (how it ended, NJ Transit's on-time rule)
--   daily_line_summary  one row per day x line plus a system row per day (GROUPING SETS),
--                       joined to that day's Newark weather and the number of games
--   v_stop_detail       readable view of stops with names, for ad-hoc queries
-- Run after 03_features.sql (needs weather_features).
-- =====================================================================
SET search_path TO njt, public;

DROP MATERIALIZED VIEW IF EXISTS train_summary CASCADE;
CREATE MATERIALIZED VIEW train_summary AS
WITH ranked AS (
    SELECT s.train_run_id, s.service_date, s.status, s.delay_minutes,
           row_number() OVER (PARTITION BY s.train_run_id ORDER BY s.stop_sequence DESC) AS from_end
    FROM stops s
)
SELECT t.train_run_id, t.service_date, t.line_id, t.train_id, t.n_stops,
       count(*)                                                          AS stops_recorded,
       count(*) FILTER (WHERE r.status = 'cancelled')                    AS stops_cancelled,
       count(*) FILTER (WHERE r.status = 'estimated')                    AS stops_estimated,
       bool_and(r.status = 'cancelled')                                  AS fully_cancelled,
       max(r.delay_minutes)                                              AS max_delay,
       round(avg(r.delay_minutes), 2)                                    AS mean_delay,
       max(r.delay_minutes) FILTER (WHERE r.from_end = 1)                AS final_delay,
       max(r.delay_minutes) FILTER (WHERE r.from_end = 2)                AS penultimate_delay,
       -- NJ Transit: on time = reaches the final stop less than 6 minutes late
       bool_or(r.status <> 'cancelled' AND r.delay_minutes < 6) FILTER (WHERE r.from_end = 1) AS on_time_official
FROM ranked r
JOIN trains t ON t.train_run_id = r.train_run_id AND t.service_date = r.service_date
GROUP BY t.train_run_id;
CREATE UNIQUE INDEX ON train_summary (train_run_id);
CREATE INDEX ON train_summary (service_date, line_id);


DROP MATERIALIZED VIEW IF EXISTS daily_line_summary CASCADE;
CREATE MATERIALIZED VIEW daily_line_summary AS
WITH per_day AS (
    SELECT s.service_date, t.line_id,
           GROUPING(t.line_id) = 1                                       AS is_system,
           count(*)                                                      AS stops,
           count(*) FILTER (WHERE s.status = 'cancelled')                AS cancelled_stops,
           round(avg(s.is_late5::int), 4)                                AS late5_share,   -- NULLs (cancelled) ignored
           round(avg(s.is_late10::int), 4)                               AS late10_share,
           round(avg(s.delay_minutes), 2)                                AS mean_delay,
           round(percentile_cont(0.9) WITHIN GROUP (ORDER BY s.delay_minutes)::numeric, 2) AS p90_delay
    FROM stops s
    JOIN trains t ON t.train_run_id = s.train_run_id AND t.service_date = s.service_date
    GROUP BY GROUPING SETS ((s.service_date, t.line_id), (s.service_date))
), wx AS (            -- Newark weather over the local calendar day
    SELECT (obs_utc AT TIME ZONE 'America/New_York')::date               AS day,
           round(sum(prcp_mm)::numeric, 1)                               AS prcp_day_mm,
           min(temp_c)                                                   AS tmin_c,
           max(temp_c)                                                   AS tmax_c,
           max(wspd_kmh)                                                 AS wspd_max_kmh,
           count(*) FILTER (WHERE snow_flag)                             AS snow_hours,
           count(*) FILTER (WHERE freezing_rain_flag)                    AS ice_hours,
           count(*) FILTER (WHERE heavy_precip_flag)                     AS heavy_precip_hours
    FROM weather_features WHERE wx_station_code = 'KEWR'
    GROUP BY 1
), games AS (
    SELECT (start_utc AT TIME ZONE 'America/New_York')::date AS day, count(*) AS n_games
    FROM events GROUP BY 1
)
SELECT d.*, w.prcp_day_mm, w.tmin_c, w.tmax_c, w.wspd_max_kmh, w.snow_hours, w.ice_hours,
       w.heavy_precip_hours, COALESCE(g.n_games, 0) AS n_games,
       (h.holiday_date IS NOT NULL) AS is_holiday,
       extract(isodow FROM d.service_date) >= 6 AS is_weekend
FROM per_day d
LEFT JOIN wx w       ON w.day = d.service_date
LEFT JOIN games g    ON g.day = d.service_date
LEFT JOIN holidays h ON h.holiday_date = d.service_date;
CREATE INDEX ON daily_line_summary (service_date, line_id);


CREATE OR REPLACE VIEW v_stop_detail AS
SELECT s.service_date, t.train_id, l.line_name, s.stop_sequence, t.n_stops,
       fs.station_name AS from_station, ts.station_name AS to_station,
       s.scheduled_local, s.actual_utc AT TIME ZONE 'America/New_York' AS actual_local,
       s.delay_minutes, s.status, s.is_late5
FROM stops s
JOIN trains t    ON t.train_run_id = s.train_run_id AND t.service_date = s.service_date
JOIN lines l     ON l.line_id = t.line_id
JOIN stations fs ON fs.station_id = s.from_station_id
JOIN stations ts ON ts.station_id = s.to_station_id;
