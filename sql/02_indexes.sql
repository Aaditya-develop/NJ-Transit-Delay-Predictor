-- =====================================================================
-- 02_indexes.sql : secondary indexes, created AFTER the bulk load
-- (loading into an un-indexed table is faster, and it lets us time the
-- key queries before and after; see analysis/benchmark_indexes.py)
-- Indexes on a partitioned table are created on every monthly partition.
-- =====================================================================
SET search_path TO njt, public;

-- "delays at station X between two times" and the event-window join
CREATE INDEX IF NOT EXISTS ix_stops_station_time ON stops (to_station_id, scheduled_local);

-- joining stops back to their train (line, origin, destination)
CREATE INDEX IF NOT EXISTS ix_stops_train ON stops (train_run_id);

-- weather join key
CREATE INDEX IF NOT EXISTS ix_stops_sched_hour ON stops (sched_hour_utc);

-- "all trains on line L in a date range"
CREATE INDEX IF NOT EXISTS ix_trains_line_date ON trains (line_id, service_date);

-- events at a venue in a time range
CREATE INDEX IF NOT EXISTS ix_events_venue_time ON events (venue_id, start_utc);

ANALYZE stops;
ANALYZE trains;
ANALYZE events;
