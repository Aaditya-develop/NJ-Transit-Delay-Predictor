"""Time the key queries with EXPLAIN ANALYZE before and after the secondary indexes.

Drops the secondary indexes (if present), runs every query in sql/benchmark_queries.sql
REPEATS times, creates sql/02_indexes.sql, runs them again. Median execution times go
to reports/tables/index_benchmark.csv; full plans go to reports/tables/explain/.

    python -m analysis.benchmark_indexes
"""
import re
import statistics

import pandas as pd

import config
from etl.db import connect, run_sql_file

REPEATS = 5
INDEXES = ["ix_stops_station_time", "ix_stops_train", "ix_stops_sched_hour", "ix_trains_line_date",
           "ix_events_venue_time"]


def queries():
    text = open(config.ROOT / "sql" / "benchmark_queries.sql").read()
    parts = re.split(r"^-- name: (.+)$", text, flags=re.M)[1:]
    return [(parts[i].strip(), parts[i + 1].strip().rstrip(";")) for i in range(0, len(parts), 2)]


def time_query(conn, sql):
    times, plan = [], None
    with conn.cursor() as cur:
        cur.execute(sql)                 # warm-up run (fills the buffer cache)
        cur.fetchall()
        for _ in range(REPEATS):
            cur.execute("EXPLAIN (ANALYZE, BUFFERS) " + sql)
            rows = [r[0] for r in cur.fetchall()]
            times.append(float(re.search(r"Execution Time: ([\d.]+) ms", rows[-1]).group(1)))
            plan = "\n".join(rows)
    return statistics.median(times), plan


def main():
    conn = connect()
    with conn.cursor() as cur:
        for ix in INDEXES:
            cur.execute(f"DROP INDEX IF EXISTS njt.{ix}")
        cur.execute("ANALYZE njt.stops; ANALYZE njt.trains;")
    conn.commit()

    out_dir = config.TABLES / "explain"
    out_dir.mkdir(exist_ok=True)
    results = []
    for phase in ("before", "after"):
        if phase == "after":
            run_sql_file(conn, config.ROOT / "sql" / "02_indexes.sql")
        for name, sql in queries():
            ms, plan = time_query(conn, sql)
            key = name.split()[0]
            (out_dir / f"{key}_{phase}.txt").write_text(plan)
            top = plan.splitlines()
            scan = "index" if any("Index" in l for l in top) else "sequential"
            results.append({"query": name, "phase": phase, "median_ms": round(ms, 1), "scan_type": scan})
            print(f"  {phase:6s} {name[:60]:60s} {ms:10.1f} ms  ({scan})")
    df = pd.DataFrame(results)
    wide = df.pivot(index="query", columns="phase", values="median_ms")[["before", "after"]]
    wide["speedup_x"] = (wide.before / wide.after).round(1)
    wide.to_csv(config.TABLES / "index_benchmark.csv")
    print(wide)
    conn.close()


if __name__ == "__main__":
    main()
