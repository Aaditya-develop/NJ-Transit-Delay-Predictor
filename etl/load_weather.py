"""Step 5: load Meteostat hourly weather for Newark (KEWR) and Trenton (KTTN).

Files: data/raw/weather/{ICAO}_{meteostat_id}_{year}.csv.gz plus station_{ICAO}.json
(from etl/fetch_external.py). Meteostat hours are in UTC.

    python -m etl.load_weather
"""
import glob
import json
import re

import pandas as pd

import config
from etl.db import connect, copy_df, log_step, scalar

COLS = {"temp": "temp_c", "rhum": "rhum_pct", "prcp": "prcp_mm", "snwd": "snwd_cm", "wdir": "wdir_deg",
        "wspd": "wspd_kmh", "wpgt": "wpgt_kmh", "pres": "pres_hpa", "cldc": "cldc_okta", "coco": "coco"}


def main():
    conn = connect()
    with conn.cursor() as cur:
        cur.execute("UPDATE njt.stations SET wx_station_code = NULL")
        cur.execute("TRUNCATE njt.weather_hourly")
        cur.execute("DELETE FROM njt.weather_stations")
    conn.commit()

    ref = pd.read_csv(config.REFERENCE / "weather_stations.csv")
    stations = []
    for code in ref.wx_station_code:
        meta_path = config.RAW_WEATHER / f"station_{code}.json"
        files = sorted(glob.glob(str(config.RAW_WEATHER / f"{code}_*_20[0-9][0-9].csv.gz")))
        if not files:
            log_step(conn, f"load_weather_{code}", None, 0, "SKIPPED: no files")
            continue
        meteostat_id = re.match(rf"{code}_(.+)_\d{{4}}\.csv\.gz", files[0].split("/")[-1]).group(1)
        row = ref[ref.wx_station_code == code].iloc[0].to_dict()
        row["meteostat_id"] = meteostat_id
        if meta_path.exists():                       # use Meteostat's own coordinates when present
            meta = json.load(open(meta_path))
            row["lat"] = meta["location"]["latitude"]
            row["lon"] = meta["location"]["longitude"]
            row["elevation_m"] = meta["location"].get("elevation")
        stations.append(row)
        copy_df(conn, pd.DataFrame([row]), "njt.weather_stations",
                ["wx_station_code", "meteostat_id", "wx_name", "lat", "lon", "elevation_m"])

        df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
        df["obs_utc"] = pd.to_datetime(df[["year", "month", "day", "hour"]], utc=True)
        lo = pd.Timestamp(config.START_DATE, tz="UTC") - pd.Timedelta(days=2)
        hi = pd.Timestamp(config.END_DATE, tz="UTC") + pd.Timedelta(days=3)
        df = df[(df.obs_utc >= lo) & (df.obs_utc < hi)].drop_duplicates("obs_utc")
        out = pd.DataFrame({"wx_station_code": code, "obs_utc": df.obs_utc.dt.strftime("%Y-%m-%d %H:00:00+00")})
        for src, dst in COLS.items():
            out[dst] = df[src].values if src in df else pd.NA
        # coco is documented as 1..27; a few rows carry 0, which the CHECK constraint rejects
        bad_coco = int((out["coco"] == 0).sum())
        out["coco"] = out["coco"].where(out["coco"] != 0).astype("Int64")
        copy_df(conn, out, "njt.weather_hourly")
        expected = int((hi - lo) / pd.Timedelta(hours=1))
        log_step(conn, f"load_weather_{code}", len(df), len(out),
                 f"meteostat id {meteostat_id}; {len(out) / expected:.1%} of hours present; "
                 f"missing share: temp {out.temp_c.isna().mean():.1%}, prcp {out.prcp_mm.isna().mean():.1%}, "
                 f"coco {out.coco.isna().mean():.1%} (incl. {bad_coco} invalid code 0 set to NULL), snow depth {pd.Series(out.snwd_cm).isna().mean():.1%}")
    conn.close()


if __name__ == "__main__":
    main()
