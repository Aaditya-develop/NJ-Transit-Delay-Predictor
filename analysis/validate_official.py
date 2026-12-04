"""Compare the scraped data with NJ Transit's official monthly numbers.

NJ Transit counts a train as on time if it reaches its final stop less than
6 minutes late (5:59 or better). We rebuild that number from the scrape, train by
train, and compare train counts, on-time % and cancellations month by month,
system-wide and per line.

    python -m analysis.validate_official
"""
import pandas as pd

import config
from etl.db import connect, query_df

TRAIN_LEVEL_SQL = """
WITH last_stop AS (
    SELECT DISTINCT ON (s.train_run_id) s.train_run_id, s.status, s.delay_minutes
    FROM njt.stops s ORDER BY s.train_run_id, s.stop_sequence DESC
), per_train AS (
    SELECT t.train_run_id, t.service_date, l.official_code,
           bool_and(s.status = 'cancelled') AS fully_cancelled,
           bool_or(s.status = 'cancelled')  AS any_cancelled
    FROM njt.trains t JOIN njt.lines l USING (line_id) JOIN njt.stops s USING (train_run_id)
    GROUP BY 1, 2, 3
)
SELECT extract(year FROM p.service_date)::int AS year, extract(month FROM p.service_date)::int AS month,
       COALESCE(p.official_code, 'OTHER') AS scope,
       count(*) FILTER (WHERE NOT p.fully_cancelled)                                   AS operated,
       count(*) FILTER (WHERE p.fully_cancelled)                                       AS fully_cancelled,
       count(*) FILTER (WHERE ls.status <> 'cancelled' AND ls.delay_minutes < 6)       AS on_time,
       count(*) FILTER (WHERE ls.status <> 'cancelled')                                AS final_stop_observed
FROM per_train p JOIN last_stop ls USING (train_run_id)
GROUP BY 1, 2, 3
"""


def main():
    conn = connect()
    tr = query_df(conn, TRAIN_LEVEL_SQL)
    # NJ Transit's system total equals the sum of its 8 line groups and has no Princeton
    # Branch file, so the like-for-like comparison leaves the Princeton shuttle out.
    system = tr[tr.scope != "OTHER"].groupby(["year", "month"], as_index=False)[["operated", "fully_cancelled", "on_time",
                                                           "final_stop_observed"]].sum()
    system["scope"] = "SYSTEM"
    tr = pd.concat([tr[tr.scope != "OTHER"], system], ignore_index=True)
    tr["scraped_otp_pct"] = 100 * tr.on_time / tr.final_stop_observed

    off = query_df(conn, "SELECT year, month, scope, total_trains, otp_pct, cancelled FROM njt.njt_monthly_official")
    off = off.astype({"year": int, "month": int, "otp_pct": float})
    m = tr.merge(off, on=["year", "month", "scope"], how="left")
    m["coverage_pct"] = 100 * m.operated / m.total_trains
    m["otp_gap_pts"] = m.scraped_otp_pct - m.otp_pct
    m = m.sort_values(["scope", "year", "month"])
    m.to_csv(config.TABLES / "validation_monthly.csv", index=False)

    s = m[m.scope == "SYSTEM"].copy()
    normal = s[(s.year * 100 + s.month) <= 202002]
    summary = {
        "months_compared": len(s),
        "median_coverage_pct_(scraped_operated/official_total)": round(normal.coverage_pct.median(), 1),
        "min_coverage_pct": round(normal.coverage_pct.min(), 1),
        "max_coverage_pct": round(normal.coverage_pct.max(), 1),
        "mean_scraped_otp_pct": round(normal.scraped_otp_pct.mean(), 1),
        "mean_official_otp_pct": round(normal.otp_pct.mean(), 1),
        "mean_abs_otp_gap_pts": round(normal.otp_gap_pts.abs().mean(), 2),
        "corr_scraped_vs_official_otp": round(normal.scraped_otp_pct.corr(normal.otp_pct), 3),
        "scraped_fully_cancelled_total": int(normal.fully_cancelled.sum()),
        "official_cancelled_total": int(normal.cancelled.sum()),
    }
    pd.Series(summary).to_csv(config.TABLES / "validation_summary.csv", header=["value"])
    print(pd.Series(summary).to_string())
    lines = (m[(m.scope != "SYSTEM") & ((m.year * 100 + m.month) <= 202002)]
             .groupby("scope")[["coverage_pct", "scraped_otp_pct", "otp_pct", "otp_gap_pts"]].mean().round(1))
    lines.to_csv(config.TABLES / "validation_by_line.csv")
    print(lines)
    conn.close()


if __name__ == "__main__":
    main()
