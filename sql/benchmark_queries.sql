-- Key queries timed with EXPLAIN ANALYZE before and after 02_indexes.sql.
-- Each query is separated by a line starting with "-- name:".

-- name: Q1 station + time window (one week at Newark Penn)
SELECT count(*) AS stops, round(avg(delay_minutes), 2) AS avg_delay,
       round(avg(is_late5::int), 4) AS late5_rate
FROM njt.stops
WHERE to_station_id = 107
  AND scheduled_local >= TIMESTAMP '2019-06-03' AND scheduled_local < TIMESTAMP '2019-06-10'
  AND status <> 'cancelled';

-- name: Q2a line + date range, joined on train id only (Northeast Corridor, January 2019)
SELECT t.service_date, count(*) AS stops, round(avg(s.is_late5::int), 4) AS late5_rate
FROM njt.trains t
JOIN njt.stops s ON s.train_run_id = t.train_run_id
WHERE t.line_id = (SELECT line_id FROM njt.lines WHERE line_name = 'Northeast Corridor')
  AND t.service_date BETWEEN DATE '2019-01-01' AND DATE '2019-01-31'
  AND s.status <> 'cancelled'
GROUP BY t.service_date
ORDER BY t.service_date;

-- name: Q2b same query, partition key in the join so PostgreSQL can skip 26 of 27 partitions
SELECT t.service_date, count(*) AS stops, round(avg(s.is_late5::int), 4) AS late5_rate
FROM njt.trains t
JOIN njt.stops s ON s.train_run_id = t.train_run_id AND s.service_date = t.service_date
WHERE t.line_id = (SELECT line_id FROM njt.lines WHERE line_name = 'Northeast Corridor')
  AND t.service_date BETWEEN DATE '2019-01-01' AND DATE '2019-01-31'
  AND s.service_date BETWEEN DATE '2019-01-01' AND DATE '2019-01-31'
  AND s.status <> 'cancelled'
GROUP BY t.service_date
ORDER BY t.service_date;

-- name: Q3 stop-weather join (New York Penn, January 2019, late rate by precipitation)
SELECT (w.prcp_mm > 0) AS wet_hour, count(*) AS stops, round(avg(s.is_late5::int), 4) AS late5_rate
FROM njt.stops s
JOIN njt.stations st ON st.station_id = s.to_station_id
JOIN njt.weather_hourly w ON w.wx_station_code = st.wx_station_code AND w.obs_utc = s.sched_hour_utc
WHERE s.to_station_id = 105
  AND s.scheduled_local >= TIMESTAMP '2019-01-01' AND s.scheduled_local < TIMESTAMP '2019-02-01'
  AND s.status <> 'cancelled'
GROUP BY 1;

-- name: Q4 event-window join (stops at venue stations from 3h before to 4.5h after each game)
SELECT w.league, count(*) AS stops, round(avg(s.is_late5::int), 4) AS late5_rate
FROM njt.event_windows w
JOIN njt.stops s ON s.to_station_id = w.station_id
                AND s.scheduled_local BETWEEN w.win_start_local AND w.win_end_local
WHERE s.status <> 'cancelled'
GROUP BY w.league;
