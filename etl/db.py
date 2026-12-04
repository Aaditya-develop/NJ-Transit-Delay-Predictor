"""Small database helpers shared by the ETL and analysis scripts."""
import io
import time
from contextlib import contextmanager

import pandas as pd
import psycopg2
from sqlalchemy import create_engine

import config


def connect():
    conn = psycopg2.connect(config.DB_URL)
    with conn.cursor() as cur:
        cur.execute("SET search_path TO njt, public")
    conn.commit()
    return conn


def engine():
    return create_engine(config.DB_URL, connect_args={"options": "-csearch_path=njt,public"})


def run_sql_file(conn, path):
    with open(path) as f, conn.cursor() as cur:
        cur.execute(f.read())
    conn.commit()


def log_step(conn, step, rows_in=None, rows_out=None, note=None):
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO njt.etl_log (step, rows_in, rows_out, note) VALUES (%s,%s,%s,%s)",
            (step, rows_in, rows_out, note),
        )
    conn.commit()
    print(f"  [{step}] in={rows_in} out={rows_out} {note or ''}")


def copy_df(conn, df, table, columns=None):
    """Bulk load a DataFrame with COPY FROM STDIN (much faster than INSERTs)."""
    columns = columns or list(df.columns)
    buf = io.StringIO()
    df[columns].to_csv(buf, index=False, header=False, na_rep="\\N")
    buf.seek(0)
    with conn.cursor() as cur:
        cur.copy_expert(
            f"COPY {table} ({', '.join(columns)}) FROM STDIN WITH (FORMAT csv, NULL '\\N')", buf
        )
    conn.commit()


def query_df(conn, sql, params=None):
    with conn.cursor() as cur:
        cur.execute(sql, params)
        cols = [c.name for c in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


def scalar(conn, sql, params=None):
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()[0]


@contextmanager
def timer(label):
    t = time.time()
    yield
    print(f"  {label}: {time.time() - t:.1f}s")


def copy_query_df(conn, sql, dtype=None):
    """Fast export of a large query result: COPY (query) TO STDOUT, read with pandas."""
    buf = io.StringIO()
    with conn.cursor() as cur:
        cur.copy_expert(f"COPY ({sql}) TO STDOUT WITH (FORMAT csv, HEADER true)", buf)
    buf.seek(0)
    return pd.read_csv(buf, dtype=dtype, true_values=["t"], false_values=["f"])
