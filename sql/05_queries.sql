-- =====================================================================
-- 05_queries.sql : representative analytical queries
-- Each query starts with "-- name:" and "-- purpose:" lines. analysis/run_queries.py
-- runs them from Python, times them, and saves every result to reports/tables/queries/.
-- All of them can also be pasted into psql as they are.
-- "Normal months" = 2018-03 .. 2020-02 (the pandemic months are kept out unless stated).
-- =====================================================================

-- name: q01_otp_grouping_sets
-- purpose: Train-level on-time % (NJ Transit rule) per line, per month and overall in one pass (GROUPING SETS)
SELECT CASE WHEN GROUPING(l.line_name) = 1 THEN '(all lines)' ELSE l.line_name END        AS line,
       CASE WHEN GROUPING(date_trunc('month', ts.service_date)) = 1 THEN NULL
            ELSE date_trunc('month', ts.service_date)::date END                         AS month,
       count(*) FILTER (WHERE NOT ts.fully_cancelled)                                    AS trains_run,
       count(*) FILTER (WHERE ts.fully_cancelled)                                        AS trains_cancelled,
       round(100.0 * avg(ts.on_time_official::int), 1)                                   AS otp_pct,
       round(avg(ts.final_delay), 2)                                                     AS mean_final_delay
FROM njt.train_summary ts
JOIN njt.lines l USING (line_id)
WHERE ts.service_date < DATE '2020-03-01'
GROUP BY GROUPING SETS ((l.line_name), (date_trunc('month', ts.service_date)), ())
ORDER BY GROUPING(l.line_name), line, month;

-- name: q02_station_delay_profile
-- purpose: Per-station late share, median and 90th-percentile delay, ranked with window functions (RANK, NTILE)
WITH per_station AS (
    SELECT s.to_station_id AS station_id,
           count(*)                                                        AS stops,
           avg(s.is_late5::int)                                            AS late5_share,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY s.delay_minutes)    AS median_delay,
           percentile_cont(0.9) WITHIN GROUP (ORDER BY s.delay_minutes)    AS p90_delay
    FROM njt.stops s
    WHERE s.status <> 'cancelled' AND s.service_date < DATE '2020-03-01'
    GROUP BY s.to_station_id
    HAVING count(*) >= 5000
)
SELECT st.station_name, p.stops, round(100 * p.late5_share, 1) AS late5_pct,
       round(p.median_delay::numeric, 2) AS median_delay, round(p.p90_delay::numeric, 2) AS p90_delay,
       RANK()  OVER (ORDER BY p.late5_share DESC)  AS rank_worst,
       NTILE(4) OVER (ORDER BY p.late5_share DESC) AS quartile,
       round(100 * (p.late5_share - avg(p.late5_share) OVER ()), 1) AS pts_vs_station_avg
FROM per_station p JOIN njt.stations st USING (station_id)
ORDER BY rank_worst;

-- name: q03_delay_added_by_segment
-- purpose: Where delay is created: minutes added between consecutive stops (LAG), averaged per track segment
WITH steps AS (
    SELECT s.from_station_id, s.to_station_id, s.delay_minutes,
           s.delay_minutes - lag(s.delay_minutes) OVER (PARTITION BY s.train_run_id ORDER BY s.stop_sequence) AS added
    FROM njt.stops s
    WHERE s.status <> 'cancelled' AND s.service_date < DATE '2020-03-01'
)
SELECT f.station_name AS from_station, t.station_name AS to_station, count(*) AS traversals,
       round(avg(added), 2)                                        AS mean_minutes_added,
       round(100.0 * avg((added >= 2)::int), 1)                    AS pct_adding_2plus_min,
       round(avg(delay_minutes), 2)                                AS mean_delay_on_arrival
FROM steps
JOIN njt.stations f ON f.station_id = steps.from_station_id
JOIN njt.stations t ON t.station_id = steps.to_station_id
WHERE added IS NOT NULL
GROUP BY f.station_name, t.station_name
HAVING count(*) >= 2000
ORDER BY mean_minutes_added DESC
LIMIT 20;

-- name: q04_bad_day_streaks
-- purpose: Gaps-and-islands: longest runs of consecutive days on which a line had 40%+ of stops 5+ min late
WITH bad AS (
    SELECT line_id, service_date,
           service_date - (row_number() OVER (PARTITION BY line_id ORDER BY service_date))::int AS island
    FROM njt.daily_line_summary
    WHERE NOT is_system AND late5_share >= 0.40 AND service_date < DATE '2020-03-01'
)
SELECT l.line_name, min(service_date) AS streak_start, max(service_date) AS streak_end, count(*) AS days
FROM bad JOIN njt.lines l USING (line_id)
GROUP BY l.line_name, island
HAVING count(*) >= 3
ORDER BY days DESC, streak_start
LIMIT 15;

-- name: q05_weather_matched_sql
-- purpose: Late share under each weather condition vs clear-weather stops of the same line, hour, weekday and month (unpivot with LATERAL VALUES)
WITH f AS (
    SELECT line_id, hour, dow, month, is_late5::int AS late,
           snow_flag, freezing_rain_flag, heavy_precip_flag, rain_flag, wind_flag, heat_flag, cold_flag,
           NOT (snow_flag OR freezing_rain_flag OR heavy_precip_flag OR rain_flag
                OR wind_flag OR heat_flag OR cold_flag) AS clear
    FROM njt.stop_features
    WHERE service_date < DATE '2020-03-01'
), clear_rate AS (
    SELECT line_id, hour, dow, month, avg(late) AS rate
    FROM f WHERE clear
    GROUP BY line_id, hour, dow, month
    HAVING count(*) >= 20
), cond AS (
    SELECT c.condition, f.line_id, f.hour, f.dow, f.month, f.late
    FROM f
    CROSS JOIN LATERAL (VALUES ('Snow', f.snow_flag), ('Freezing rain / sleet', f.freezing_rain_flag),
                               ('Heavy precipitation (4+ mm/h)', f.heavy_precip_flag), ('Rain', f.rain_flag),
                               ('High wind (40+ km/h)', f.wind_flag), ('Heat (32+ C)', f.heat_flag),
                               ('Cold (-7 C or below)', f.cold_flag)) AS c(condition, is_on)
    WHERE c.is_on
)
SELECT condition, count(*) AS stops,
       round(100 * avg(late), 1)                        AS observed_late_pct,
       round(100 * avg(cr.rate), 1)                     AS expected_late_pct,
       round(100 * (avg(late) - avg(cr.rate)), 1)       AS excess_pts,
       round(avg(late) / avg(cr.rate), 2)               AS ratio
FROM cond JOIN clear_rate cr USING (line_id, hour, dow, month)
GROUP BY condition
ORDER BY excess_pts DESC;

-- name: q06_games_vs_same_slot
-- purpose: Each game's window at its venue station vs the same station and clock window one week before and after (LATERAL), summarised by league
WITH game AS (
    SELECT w.event_id, w.league, w.station_id, w.win_start_local, w.win_end_local,
           avg(s.is_late5::int) AS late_share, count(*) AS n
    FROM njt.event_windows w
    JOIN njt.stops s ON s.to_station_id = w.station_id
                    AND s.scheduled_local BETWEEN w.win_start_local AND w.win_end_local
                    AND s.service_date BETWEEN w.win_start_local::date - 1 AND w.win_end_local::date
    WHERE s.status <> 'cancelled'
    GROUP BY w.event_id, w.league, w.station_id, w.win_start_local, w.win_end_local
), paired AS (
    SELECT g.*, ctl.late_share AS control_share, ctl.n AS control_n
    FROM game g
    CROSS JOIN LATERAL (
        SELECT avg(s.is_late5::int) AS late_share, count(*) AS n
        FROM njt.stops s
        WHERE s.to_station_id = g.station_id AND s.status <> 'cancelled'
          AND (s.scheduled_local BETWEEN g.win_start_local - INTERVAL '7 days' AND g.win_end_local - INTERVAL '7 days'
            OR s.scheduled_local BETWEEN g.win_start_local + INTERVAL '7 days' AND g.win_end_local + INTERVAL '7 days')
          AND NOT EXISTS (SELECT 1 FROM njt.event_windows w2              -- control slot must be game-free
                          WHERE w2.station_id = s.to_station_id
                            AND s.scheduled_local BETWEEN w2.win_start_local AND w2.win_end_local)
    ) ctl
    WHERE ctl.n >= 10
)
SELECT p.league, st.station_name, count(*) AS games,
       round(100 * avg(late_share), 1)                               AS game_late_pct,
       round(100 * avg(control_share), 1)                            AS control_late_pct,
       round(100 * avg(late_share - control_share), 1)               AS diff_pts,
       round((100 * stddev(late_share - control_share) / sqrt(count(*)))::numeric, 1) AS se_pts,
       count(*) FILTER (WHERE late_share > control_share)            AS games_worse_than_control
FROM paired p JOIN njt.stations st USING (station_id)
GROUP BY p.league, st.station_name
ORDER BY p.league, st.station_name;

-- name: q07_scrape_vs_official
-- purpose: Monthly on-time % rebuilt from the scrape vs NJ Transit's published numbers: gap, correlation and slope per line group
WITH scraped AS (
    SELECT l.official_code AS scope, date_part('year', ts.service_date)::int AS year,
           date_part('month', ts.service_date)::int AS month,
           100.0 * avg(ts.on_time_official::int) AS scraped_otp
    FROM njt.train_summary ts JOIN njt.lines l USING (line_id)
    WHERE l.official_code IS NOT NULL AND ts.final_delay IS NOT NULL AND ts.service_date < DATE '2020-03-01'
    GROUP BY 1, 2, 3
)
SELECT s.scope, count(*) AS months,
       round(avg(s.scraped_otp), 1)                     AS scraped_otp_pct,
       round(avg(o.otp_pct), 1)                         AS official_otp_pct,
       round(avg(s.scraped_otp - o.otp_pct), 1)         AS mean_gap_pts,
       round(corr(s.scraped_otp, o.otp_pct)::numeric, 2)          AS corr,
       round(regr_slope(s.scraped_otp, o.otp_pct)::numeric, 2)    AS slope
FROM scraped s
JOIN njt.njt_monthly_official o ON o.scope = s.scope AND o.year = s.year AND o.month = s.month
GROUP BY s.scope
ORDER BY corr DESC;

-- name: q08_worst_days_context
-- purpose: The 12 worst days system-wide, with that day's weather, games, and worst line (LATERAL top-1)
SELECT d.service_date, to_char(d.service_date, 'Dy') AS weekday, d.stops,
       round(100 * d.late5_share, 1) AS late5_pct, d.cancelled_stops,
       d.prcp_day_mm, d.tmin_c, d.wspd_max_kmh, d.snow_hours, d.ice_hours, d.n_games, d.is_holiday,
       worst.line_name AS worst_line, round(100 * worst.late5_share, 1) AS worst_line_late5_pct
FROM njt.daily_line_summary d
CROSS JOIN LATERAL (
    SELECT l.line_name, x.late5_share
    FROM njt.daily_line_summary x JOIN njt.lines l USING (line_id)
    WHERE x.service_date = d.service_date AND NOT x.is_system AND x.stops >= 200
    ORDER BY x.late5_share DESC
    LIMIT 1
) worst
WHERE d.is_system AND d.service_date < DATE '2020-03-01'
ORDER BY d.late5_share DESC
LIMIT 12;

-- name: q09_data_quality_by_month
-- purpose: Data-quality audit per month with FILTER aggregates: rows, cancelled, estimated (no real arrival time), DST-adjusted
SELECT date_trunc('month', service_date)::date                                     AS month,
       count(*)                                                                    AS stops,
       round(100.0 * count(*) FILTER (WHERE status = 'cancelled') / count(*), 2)   AS cancelled_pct,
       round(100.0 * count(*) FILTER (WHERE status = 'estimated') / count(*), 2)   AS estimated_pct,
       count(*) FILTER (WHERE dst_flag IS NOT NULL)                                AS dst_adjusted_rows,
       count(DISTINCT train_run_id)                                                AS train_runs
FROM njt.stops
GROUP BY 1
ORDER BY 1;

-- name: q10_hour_weekday_pivot
-- purpose: Late share by scheduled hour with one column per weekday (conditional-aggregation pivot)
SELECT hour,
       round(100 * avg(is_late5) FILTER (WHERE dow = 1), 1) AS mon,
       round(100 * avg(is_late5) FILTER (WHERE dow = 2), 1) AS tue,
       round(100 * avg(is_late5) FILTER (WHERE dow = 3), 1) AS wed,
       round(100 * avg(is_late5) FILTER (WHERE dow = 4), 1) AS thu,
       round(100 * avg(is_late5) FILTER (WHERE dow = 5), 1) AS fri,
       round(100 * avg(is_late5) FILTER (WHERE dow = 6), 1) AS sat,
       round(100 * avg(is_late5) FILTER (WHERE dow = 7), 1) AS sun,
       count(*)                                              AS stops
FROM (SELECT hour, dow, is_late5::int AS is_late5 FROM njt.stop_features
      WHERE service_date < DATE '2020-03-01') x
GROUP BY hour
ORDER BY hour;

-- name: q11_propagation_by_trip_progress
-- purpose: How delay builds along a trip: mean delay and late share by tenth of the trip (width_bucket), plus the share of trips already late at the start
SELECT width_bucket(LEAST(trip_progress, 1.0), 0, 1.0001, 10)     AS trip_decile,  -- 0.8% of stops have stop_sequence > n_stops (gaps in the source numbering)
       count(*)                                                  AS stops,
       round(avg(delay_minutes)::numeric, 2)                     AS mean_delay,
       round(100 * avg(is_late5::int), 1)                        AS late5_pct,
       round(100 * avg((prev_delay >= 5)::int), 1)               AS prev_stop_late5_pct,
       round(corr(delay_minutes, prev_delay)::numeric, 3)        AS corr_with_prev_stop
FROM njt.stop_features
WHERE service_date < DATE '2020-03-01'
GROUP BY 1
ORDER BY 1;

-- name: q12_etl_audit
-- purpose: Row counts through every cleaning step, straight from the ETL log
SELECT log_id, step, rows_in, rows_out, rows_in - rows_out AS rows_removed, note
FROM njt.etl_log
ORDER BY log_id;
