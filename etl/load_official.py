"""Step 6: load NJ Transit's official monthly rail on-time and cancellation numbers.

Files from njtransit.com/performance-data-download (all-cause versions, not the
Amtrak-adjusted ones, because the scrape includes every cause of delay):
  RAIL_OTP_DATA.csv, RAIL_CANCELLATIONS_DATA.csv             -> scope SYSTEM
  RAIL_<LINE>_OTP_DATA.csv, RAIL_<LINE>_CANCELLATIONS_DATA.csv -> scope = line code

    python -m etl.load_official
"""
import glob
import re

import pandas as pd

import config
from etl.db import connect, copy_df, log_step

MONTHS = {m: i for i, m in enumerate(
    ["JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST",
     "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER"], start=1)}

# scraped line -> NJ Transit report code
LINE_CODES = {
    "Atlantic City Line": "ACRL", "Montclair-Boonton Line": "BNTN", "Main Line": "MNBN",
    "Bergen County Line": "MNBN", "Morristown Line": "MNE", "Gladstone Branch": "MNE",
    "Northeast Corridor": "NEC", "North Jersey Coast Line": "NJCL", "Pascack Valley Line": "PASC",
    "Raritan Valley Line": "RARV",
}


def read_fixed(path):
    """The files are space-padded CSVs with a row of dashes under the header."""
    d = pd.read_csv(path, dtype=str)
    d.columns = [c.strip() for c in d.columns]
    d = d.apply(lambda s: s.astype(str).str.strip())
    d = d[~d.iloc[:, 0].str.startswith("-")]
    d["year"] = d["YEAR"].astype(int)
    d["month"] = d["MONTH"].map(MONTHS)
    return d


def main():
    conn = connect()
    with conn.cursor() as cur:
        cur.execute("TRUNCATE njt.njt_monthly_official")
        for line, code in LINE_CODES.items():
            cur.execute("UPDATE njt.lines SET official_code=%s WHERE line_name=%s", (code, line))
    conn.commit()

    rows = []
    otp_files = [f for f in glob.glob(str(config.RAW_OFFICIAL / "RAIL_*OTP_DATA.csv")) if "AMTRAK" not in f]
    for f in otp_files:
        name = f.split("/")[-1]
        scope = "SYSTEM" if name == "RAIL_OTP_DATA.csv" else re.match(r"RAIL_(\w+?)_OTP_DATA", name).group(1)
        d = read_fixed(f)
        if "STATUS" in d:
            d = d[d.STATUS == "On Time"]
        scope_name = "All rail" if scope == "SYSTEM" else d["LINE"].iloc[0]
        canc_path = f.replace("_OTP_DATA", "_CANCELLATIONS_DATA")
        canc = read_fixed(canc_path).groupby(["year", "month"]).CANCEL_TOTAL.first().astype(int) \
            if glob.glob(canc_path) else pd.Series(dtype=int)
        for r in d.itertuples():
            rows.append({"year": r.year, "month": r.month, "scope": scope, "scope_name": scope_name,
                         "on_time_trains": int(r.COUNT), "total_trains": int(r.TOTAL),
                         "otp_pct": float(r.PERCENTAGE), "cancelled": canc.get((r.year, r.month))})
    df = pd.DataFrame(rows)
    df["cancelled"] = df.cancelled.astype("Int64")
    df = df.drop_duplicates(["year", "month", "scope"])
    copy_df(conn, df, "njt.njt_monthly_official")
    in_window = df[(df.year * 100 + df.month).between(201803, 202005)]
    log_step(conn, "load_official_monthly", len(rows), len(df),
             f"{df.scope.nunique()} scopes; {in_window[in_window.scope == 'SYSTEM'].shape[0]} system months in study window")
    conn.close()


if __name__ == "__main__":
    main()
