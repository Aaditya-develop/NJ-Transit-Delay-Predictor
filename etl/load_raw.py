"""Step 1: create the schema and COPY every raw rail file into staging, untouched.

    python -m etl.load_raw
"""
import glob
import os

import config
from etl.db import connect, run_sql_file, log_step, scalar, timer

RAW_COLS = ("date, train_id, stop_sequence, from_name, from_id, to_name, to_id, "
            "scheduled_time, actual_time, delay_minutes, status, line, type")


def main():
    conn = connect()
    with timer("schema"):
        run_sql_file(conn, config.ROOT / "sql" / "01_schema.sql")

    files = sorted(glob.glob(str(config.RAW_NJT / "20[0-9][0-9]_[0-9][0-9].csv")))
    assert files, f"no monthly files (YYYY_MM.csv) found in {config.RAW_NJT}"
    if len(files) != 27:
        print(f"  note: {len(files)} monthly file(s) found; the full study uses all 27 (2018_03 .. 2020_05)")

    with timer("COPY monthly CSVs"), conn.cursor() as cur:
        for path in files:
            name = os.path.basename(path)
            # COPY cannot fill a constant column, so set a per-file default instead
            cur.execute(f"ALTER TABLE njt.staging_raw_stops ALTER COLUMN source_file SET DEFAULT '{name}'")
            with open(path) as f:
                cur.copy_expert(f"COPY njt.staging_raw_stops ({RAW_COLS}) FROM STDIN WITH (FORMAT csv, HEADER true)", f)
        cur.execute("ALTER TABLE njt.staging_raw_stops ALTER COLUMN source_file DROP DEFAULT")
    conn.commit()
    n = scalar(conn, "SELECT count(*) FROM njt.staging_raw_stops")
    log_step(conn, "copy_raw_monthly", None, n, f"{len(files)} files")

    # Invalid-train files published with the scrape (date is written like 2018_03_01)
    with conn.cursor() as cur:
        cur.execute("CREATE TEMP TABLE inv_raw (date TEXT, train_id TEXT, reason TEXT)")
        for path in sorted(glob.glob(str(config.RAW_NJT / "invalid_trains*.csv"))):
            with open(path) as f:
                cur.copy_expert("COPY inv_raw FROM STDIN WITH (FORMAT csv, HEADER true)", f)
            cur.execute(
                """INSERT INTO njt.invalid_trains (service_date, train_id, reason, source_file)
                   SELECT DISTINCT to_date(replace(date, '-', '_'), 'YYYY_MM_DD'), trim(train_id),
                          COALESCE(NULLIF(trim(reason), ''), 'unspecified'), %s
                   FROM inv_raw""", (os.path.basename(path),))
            cur.execute("TRUNCATE inv_raw")
    conn.commit()
    n_inv = scalar(conn, "SELECT count(*) FROM njt.invalid_trains")
    log_step(conn, "copy_invalid_trains", None, n_inv)
    conn.close()


if __name__ == "__main__":
    main()
