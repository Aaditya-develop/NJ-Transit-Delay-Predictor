"""Download the public sources my cloud workspace cannot reach.

Run this once on a laptop with normal internet:

    pip install requests pandas lxml
    python fetch_external.py

It writes everything to ./external_data/ and zips it as external_data.zip.
Nothing here needs an account or API key. Each source is tried independently,
so one failure does not stop the others; the summary at the end says what worked.
"""
import gzip
import io
import json
import re
import shutil
import sys
import time
from pathlib import Path

import pandas as pd
import requests

OUT = Path("external_data")
UA = {"User-Agent": "Mozilla/5.0 (CS210 student project; NJ Transit delay study)"}
YEARS = [2018, 2019, 2020]
summary = []


def get(url, **kw):
    for attempt in range(3):
        try:
            r = requests.get(url, headers=UA, timeout=60, **kw)
            if r.status_code == 200:
                return r
            print(f"    {r.status_code} for {url}")
            if r.status_code in (403, 404):
                return None
        except requests.RequestException as e:
            print(f"    error {e} for {url}")
        time.sleep(3 * (attempt + 1))
    return None


def ok(msg):
    summary.append(("OK", msg))
    print("  OK  ", msg)


def fail(msg):
    summary.append(("FAILED", msg))
    print("  FAIL", msg)


# ---------------------------------------------------------------- weather
def weather():
    print("\n[1/5] Meteostat hourly weather (Newark KEWR, Trenton KTTN)")
    d = OUT / "weather"
    d.mkdir(parents=True, exist_ok=True)
    ids = {"KEWR": "72502", "KTTN": None}
    r = get("https://bulk.meteostat.net/v2/stations/lite.json.gz")
    if r is not None:
        stations = json.loads(gzip.decompress(r.content))
        for s in stations:
            icao = (s.get("identifiers") or {}).get("icao")
            if icao in ids:
                ids[icao] = s["id"]
                (d / f"station_{icao}.json").write_text(json.dumps(s, indent=2))
    print("    station ids:", ids)
    for icao, sid in ids.items():
        if not sid:
            fail(f"weather {icao}: station id not found")
            continue
        got = 0
        for y in YEARS:
            r = get(f"https://data.meteostat.net/hourly/{y}/{sid}.csv.gz")
            if r is not None:
                (d / f"{icao}_{sid}_{y}.csv.gz").write_bytes(r.content)
                got += 1
        if got < len(YEARS):   # older full-history dump as a fallback
            r = get(f"https://bulk.meteostat.net/v2/hourly/{sid}.csv.gz")
            if r is not None:
                (d / f"{icao}_{sid}_legacy_full.csv.gz").write_bytes(r.content)
                got = len(YEARS)
        (ok if got == len(YEARS) else fail)(f"weather {icao} ({sid}): {got}/{len(YEARS)} years")


# ---------------------------------------------------------------- NHL
def nhl():
    print("\n[2/5] NHL schedules (Devils, Rangers) from api-web.nhle.com")
    d = OUT / "events"
    d.mkdir(parents=True, exist_ok=True)
    rows = []
    for team in ("NJD", "NYR"):
        for season in ("20172018", "20182019", "20192020"):
            r = get(f"https://api-web.nhle.com/v1/club-schedule-season/{team}/{season}")
            if r is None:
                fail(f"NHL {team} {season}")
                continue
            js = r.json()
            (d / f"nhl_{team}_{season}.json").write_text(json.dumps(js))
            for g in js.get("games", []):
                rows.append({
                    "game_id": g.get("id"), "season": g.get("season"), "game_type": g.get("gameType"),
                    "game_date": g.get("gameDate"), "start_time_utc": g.get("startTimeUTC"),
                    "venue": (g.get("venue") or {}).get("default"),
                    "home_team": (g.get("homeTeam") or {}).get("abbrev"),
                    "away_team": (g.get("awayTeam") or {}).get("abbrev"),
                })
    if rows:
        df = pd.DataFrame(rows).drop_duplicates("game_id")
        df.to_csv(d / "nhl_games.csv", index=False)
        ok(f"NHL: {len(df)} games saved")


# ---------------------------------------------------------------- NBA
def nba():
    print("\n[3/5] Knicks schedules (Basketball-Reference, start times in ET)")
    d = OUT / "events"
    d.mkdir(parents=True, exist_ok=True)
    frames = []
    for end_year in YEARS:    # 2018 = 2017-18 season, etc.
        url = f"https://www.basketball-reference.com/teams/NYK/{end_year}_games.html"
        r = get(url)
        if r is None:
            fail(f"NBA Knicks {end_year - 1}-{str(end_year)[2:]}")
            continue
        (d / f"nba_NYK_{end_year}_games.html").write_text(r.text)
        try:
            tables = pd.read_html(io.StringIO(r.text), attrs={"id": "games"})
            t = tables[0]
            t["season_end_year"] = end_year
            frames.append(t)
        except Exception as e:  # keep the raw HTML either way
            print("    could not parse table:", e)
        time.sleep(4)   # be polite: the site rate-limits fast scrapers
    if frames:
        df = pd.concat(frames, ignore_index=True)
        df.to_csv(d / "nba_knicks_games_raw.csv", index=False)
        ok(f"NBA: {len(df)} Knicks schedule rows saved")


# ---------------------------------------------------------------- stations
def stations():
    print("\n[4/5] NJ Transit rail station coordinates (NJOGIS / NJ Transit ArcGIS layer)")
    d = OUT / "stations"
    d.mkdir(parents=True, exist_ok=True)
    url = ("https://services1.arcgis.com/ze0XBzU1FXj94DJq/ArcGIS/rest/services/"
           "Rail_Stations_of_NJT/FeatureServer/0/query?where=1%3D1&outFields=*&f=geojson")
    r = get(url)
    if r is not None and r.text.strip().startswith("{"):
        (d / "njt_rail_stations.geojson").write_text(r.text)
        n = len(r.json().get("features", []))
        (ok if n else fail)(f"stations: {n} features")
    else:
        fail("stations GeoJSON")


# ---------------------------------------------------------------- official monthly numbers
def official():
    print("\n[5/5] NJ Transit official performance files")
    d = OUT / "official"
    d.mkdir(parents=True, exist_ok=True)
    page = "https://www.njtransit.com/performance-data-download"
    r = get(page)
    if r is None:
        fail("NJ Transit performance page (download it by hand, see README)")
        return
    (d / "performance-data-download.html").write_text(r.text)
    links = sorted(set(re.findall(r'href="([^"]+\.(?:csv|xlsx|xls|json))"', r.text, flags=re.I)))
    got = 0
    for href in links:
        url = href if href.startswith("http") else "https://www.njtransit.com" + href
        f = get(url)
        if f is not None:
            (d / Path(url.split("?")[0]).name).write_bytes(f.content)
            got += 1
    (ok if got else fail)(f"official performance files: {got} downloaded"
                          + ("" if got else " (page loads data with JavaScript; download by hand)"))


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for step in (weather, nhl, nba, stations, official):
        try:
            step()
        except Exception as e:
            fail(f"{step.__name__}: {e}")
    shutil.make_archive("external_data", "zip", OUT)
    print("\n==== summary ====")
    for status, msg in summary:
        print(f"{status:7s} {msg}")
    print("\nAttach external_data.zip in the chat.")
    sys.exit(0)
