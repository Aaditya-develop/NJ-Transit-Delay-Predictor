"""Run the representative SQL queries in sql/05_queries.sql from Python.

Each query is read from the file by its "-- name:" header, executed against PostgreSQL,
timed, and its full result saved to reports/tables/queries/<name>.csv. An index of all
queries (purpose, rows returned, run time) goes to reports/tables/queries/_index.csv.

    python -m analysis.run_queries              # all queries
    python -m analysis.run_queries q05 q06      # only queries whose name starts with these
"""
import re
import sys
import time
from decimal import Decimal

import pandas as pd

import config
from etl.db import connect, query_df

SQL_FILE = config.ROOT / "sql" / "05_queries.sql"
OUT = config.TABLES / "queries"


def load_queries(path=SQL_FILE):
    """Split the file into {name: (purpose, sql)} using the '-- name:' markers."""
    text = path.read_text()
    blocks = re.split(r"^-- name:\s*", text, flags=re.M)[1:]
    queries = {}
    for b in blocks:
        name, rest = b.split("\n", 1)
        m = re.match(r"-- purpose:\s*(.*)\n", rest)
        purpose = m.group(1).strip() if m else ""
        sql = rest[m.end():] if m else rest
        queries[name.strip()] = (purpose, sql.strip().rstrip(";"))
    return queries


def run(name, sql, conn):
    t = time.time()
    df = query_df(conn, sql)
    secs = time.time() - t
    for c in df.columns:                      # NUMERIC comes back as Decimal
        if df[c].map(lambda v: isinstance(v, Decimal)).any():
            df[c] = pd.to_numeric(df[c])
    return df, secs


def main(prefixes=()):
    OUT.mkdir(parents=True, exist_ok=True)
    queries = load_queries()
    conn = connect()
    index = []
    for name, (purpose, sql) in queries.items():
        if prefixes and not name.startswith(tuple(prefixes)):
            continue
        df, secs = run(name, sql, conn)
        df.to_csv(OUT / f"{name}.csv", index=False)
        index.append({"query": name, "purpose": purpose, "rows": len(df), "seconds": round(secs, 2)})
        print(f"{name:32s} {len(df):5d} rows  {secs:6.2f}s")
    conn.close()
    if not prefixes:
        pd.DataFrame(index).to_csv(OUT / "_index.csv", index=False)
    return index


if __name__ == "__main__":
    main(sys.argv[1:])
