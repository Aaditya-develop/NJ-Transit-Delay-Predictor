"""Step 3: load venues, venue -> station mapping and game schedules.

Sources (all free):
  NFL  nflverse games.csv (GitHub)                 data/raw/events/nflverse_games.csv
  NHL  api-web.nhle.com club schedules             data/raw/events/nhl_games.csv
  NBA  Basketball-Reference Knicks schedule pages  data/raw/events/nba_knicks_games_raw.csv
NHL/NBA files come from etl/fetch_external.py; a missing file is skipped and logged.

    python -m etl.load_events
"""
import pandas as pd

import config
from etl.db import connect, copy_df, log_step, query_df, scalar

EV = config.RAW_EVENTS
REF = config.REFERENCE


def to_utc_from_et(date_str, time_str):
    """Combine a local Eastern date + clock time into a UTC timestamp (DST aware)."""
    local = pd.to_datetime(date_str + " " + time_str)
    return local.tz_localize(config.TZ, ambiguous="NaT", nonexistent="shift_forward").tz_convert("UTC")


def load_reference(conn):
    with conn.cursor() as cur:
        cur.execute("TRUNCATE njt.event_windows, njt.events, njt.venue_station_map, njt.venue_aliases, njt.venues RESTART IDENTITY CASCADE")
    conn.commit()
    copy_df(conn, pd.read_csv(REF / "venues.csv"), "njt.venues", ["venue_name", "city", "lat", "lon"])
    venues = query_df(conn, "SELECT venue_id, venue_name FROM njt.venues")
    al = pd.read_csv(REF / "venue_aliases.csv").merge(venues, on="venue_name")
    copy_df(conn, al, "njt.venue_aliases", ["alias", "venue_id"])

    stations = query_df(conn, "SELECT station_id, station_name FROM njt.stations")
    m = (pd.read_csv(REF / "venue_station_map.csv")
         .merge(venues, on="venue_name").merge(stations, on="station_name", how="left"))
    assert m.station_id.notna().all(), m[m.station_id.isna()]
    m["station_id"] = m.station_id.astype(int)
    copy_df(conn, m, "njt.venue_station_map", ["venue_id", "station_id", "role", "walk_km"])
    log_step(conn, "load_venues", None, len(venues), f"{len(m)} venue-station links")
    return dict(zip(al.alias, al.venue_id))


def nfl(venue_ids):
    g = pd.read_csv(EV / "nflverse_games.csv")
    g = g[g.stadium.isin(venue_ids) & g.home_team.isin(["NYG", "NYJ"])].copy()
    g["start_utc"] = [to_utc_from_et(d, t) for d, t in zip(g.gameday, g.gametime)]
    return pd.DataFrame({
        "league": "NFL", "source_game_id": g.game_id, "season": g.season.astype(str),
        "game_type": g.game_type.map(lambda x: "regular" if x == "REG" else "postseason"),
        "venue_id": g.stadium.map(venue_ids), "home_team": g.home_team, "away_team": g.away_team,
        "start_utc": g.start_utc})


def nhl(venue_ids):
    g = pd.read_csv(EV / "nhl_games.csv")
    g = g[g.venue.isin(venue_ids)].copy()
    types = {1: "preseason", 2: "regular", 3: "postseason"}
    return pd.DataFrame({
        "league": "NHL", "source_game_id": g.game_id.astype(str), "season": g.season.astype(str),
        "game_type": g.game_type.map(types).fillna("other"),
        "venue_id": g.venue.map(venue_ids), "home_team": g.home_team, "away_team": g.away_team,
        "start_utc": pd.to_datetime(g.start_time_utc, utc=True)})


def nba(venue_ids):
    t = pd.read_csv(EV / "nba_knicks_games_raw.csv")
    t = t[t["Date"].notna() & (t["Date"] != "Date")].copy()        # drop repeated header rows
    loc_col = next(c for c in t.columns if c.startswith("Unnamed") and t[c].astype(str).eq("@").any())
    home = t[t[loc_col].isna()].copy()                              # no "@" means a home game at MSG
    start = home["Start (ET)"].str.replace("p", " PM").str.replace("a", " AM")
    date = pd.to_datetime(home["Date"], format="%a, %b %d, %Y").dt.strftime("%Y-%m-%d")
    home["start_utc"] = [to_utc_from_et(d, s) for d, s in zip(date, start)]
    return pd.DataFrame({
        "league": "NBA", "source_game_id": "NYK_" + date + "_" + home["Opponent"].str.replace(" ", ""),
        "season": (home.season_end_year - 1).astype(str) + "-" + home.season_end_year.astype(str).str[2:],
        "game_type": "regular", "venue_id": venue_ids["Madison Square Garden"],
        "home_team": "NYK", "away_team": home["Opponent"], "start_utc": home.start_utc})


def main():
    conn = connect()
    venue_ids = load_reference(conn)
    frames = []
    for name, fn, path in [("NFL", nfl, "nflverse_games.csv"), ("NHL", nhl, "nhl_games.csv"),
                           ("NBA", nba, "nba_knicks_games_raw.csv")]:
        if not (EV / path).exists():
            log_step(conn, f"load_events_{name}", None, 0, f"SKIPPED: {path} not found (run etl/fetch_external.py)")
            continue
        df = fn(venue_ids)
        df = df[(df.start_utc >= pd.Timestamp(config.START_DATE, tz="UTC") - pd.Timedelta(days=1)) &
                (df.start_utc <= pd.Timestamp(config.END_DATE, tz="UTC") + pd.Timedelta(days=2))]
        df = df.dropna(subset=["start_utc"]).drop_duplicates(["league", "source_game_id"])
        frames.append(df)
        log_step(conn, f"load_events_{name}", None, len(df), "home games in the study window")
    if frames:
        ev = pd.concat(frames, ignore_index=True)
        ev["start_utc"] = ev.start_utc.dt.strftime("%Y-%m-%d %H:%M:%S+00")
        copy_df(conn, ev, "njt.events")
    with conn.cursor() as cur:
        cur.execute(f"""
            INSERT INTO njt.event_windows (event_id, station_id, league, win_start_local, win_end_local)
            SELECT e.event_id, vs.station_id, e.league,
                   (e.start_utc AT TIME ZONE '{config.TZ}') - INTERVAL '{config.EVENT_PRE_H} hours',
                   (e.start_utc AT TIME ZONE '{config.TZ}') + INTERVAL '{config.EVENT_POST_H} hours'
            FROM njt.events e JOIN njt.venue_station_map vs USING (venue_id)""")
    conn.commit()
    log_step(conn, "build_event_windows", None, scalar(conn, "SELECT count(*) FROM njt.event_windows"),
             f"window = start - {config.EVENT_PRE_H}h .. start + {config.EVENT_POST_H}h, per mapped station")
    print(query_df(conn, """SELECT league, v.venue_name, count(*) FROM njt.events e
                            JOIN njt.venues v USING (venue_id) GROUP BY 1, 2 ORDER BY 1"""))
    conn.close()


if __name__ == "__main__":
    main()
