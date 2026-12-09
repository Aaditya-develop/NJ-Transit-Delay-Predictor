"""Exploratory analysis: where and when trains run late, how delay builds along a trip,
how the late rate drifts over time, and raw vs controlled weather and event effects with
day- or game-level bootstrap intervals. Normal service only (March 2018 - February 2020)
unless a figure says otherwise.

    python -m analysis.eda

With millions of stops almost any difference is "statistically significant", so effects are
reported as sizes with 95% intervals from resampling whole days (or whole games), and the
formal tests are run on daily totals, where the units are closer to independent.
"""
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy import stats

import config
from analysis import style
from etl.db import connect, query_df

NORMAL = "service_date < DATE '2020-03-01'"
F, T = config.FIGURES, config.TABLES


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z ** 2 / n
    c = (p + z ** 2 / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z ** 2 / (4 * n ** 2)) / d
    return c - h, c + h


def controlled_diff(df, flag, strata):
    """Within-stratum difference in late rate (flag vs not), averaged with the flagged
    stops' stratum sizes as weights: a direct standardization."""
    g = df.groupby(strata + [flag]).agg(n=("n", "sum"), late=("late", "sum")).reset_index()
    w = g.pivot_table(index=strata, columns=flag, values=["n", "late"], aggfunc="sum").dropna()
    rate1 = w[("late", True)] / w[("n", True)]
    rate0 = w[("late", False)] / w[("n", False)]
    weights = w[("n", True)]
    return float(((rate1 - rate0) * weights).sum() / weights.sum()), int(weights.sum())


def heatmap(conn):
    d = query_df(conn, f"""SELECT dow, hour, count(*) n, avg(is_late5::int) rate
                            FROM njt.stop_features WHERE {NORMAL} GROUP BY 1, 2""")
    piv = d.pivot(index="dow", columns="hour", values="rate").astype(float)
    n = d.pivot(index="dow", columns="hour", values="n")
    piv = piv.where(n >= 500)                      # hide cells with too few stops
    fig, ax = plt.subplots(figsize=(9, 3.1))
    im = ax.imshow(piv.values * 100, cmap=style.SEQ, aspect="auto", vmin=0)
    ax.set_yticks(range(7), ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
    ax.set_xticks(range(0, 24, 2), [f"{h}:00" for h in range(0, 24, 2)])
    ax.grid(False)
    ax.set_xlabel("Scheduled hour (New York time)")
    cb = fig.colorbar(im, ax=ax, fraction=0.025, pad=0.01)
    cb.set_label("% of stops 5+ min late", color=style.TEXT2)
    cb.outline.set_visible(False)
    ax.set_title("Late stops by hour and weekday (Mar 2018 to Feb 2020)")
    fig.savefig(F / "fig1_heatmap_hour_weekday.png")
    plt.close(fig)
    piv.round(4).to_csv(T / "late_rate_hour_weekday.csv")


def by_line(conn):
    d = query_df(conn, f"""SELECT l.line_name, count(*) n, sum(is_late5::int) late
                            FROM njt.stop_features f JOIN njt.lines l USING (line_id)
                            WHERE {NORMAL} GROUP BY 1""")
    d["rate"] = d.late / d.n
    d["lo"], d["hi"] = wilson(d.late, d.n)
    d = d.sort_values("rate")
    fig, ax = plt.subplots(figsize=(6.2, 3.6))
    ax.barh(d.line_name, d.rate * 100, color=style.SERIES[0], height=0.62)
    for y, (r, n) in enumerate(zip(d.rate, d.n)):
        ax.text(r * 100 + 0.4, y, f"{r:.1%}", va="center", fontsize=8, color=style.TEXT)
    ax.set_xlabel("% of stops 5+ min late")
    ax.grid(axis="y", visible=False)
    ax.set_title("Late stops by line")
    fig.savefig(F / "fig2_late_rate_by_line.png")
    plt.close(fig)
    d.to_csv(T / "late_rate_by_line.csv", index=False)


def official_vs_scraped():
    m = pd.read_csv(T / "validation_monthly.csv")
    s = m[m.scope == "SYSTEM"].copy()
    s["date"] = pd.to_datetime(dict(year=s.year, month=s.month, day=1))
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.2))
    ax = axes[0]
    ax.plot(s.date, s.otp_pct, color=style.SERIES[0], label="NJ Transit official")
    ax.plot(s.date, s.scraped_otp_pct, color=style.SERIES[1], label="Rebuilt from scrape")
    ax.set_ylabel("% of trains on time (final stop < 6 min late)")
    ax.legend(loc="lower right")
    ax.set_title("On-time performance: official vs scrape")
    ax = axes[1]
    ax.bar(s.date, s.coverage_pct, width=20, color=style.SERIES[0])
    ax.axhline(100, color=style.TEXT2, lw=0.8, ls="--")
    ax.set_ylabel("Scraped trains / official trains (%)")
    ax.set_title("How many trains the scrape captured (May 2020 partial)")
    for a in axes:
        a.tick_params(axis="x", rotation=30)
    fig.tight_layout()
    fig.savefig(F / "fig3_official_vs_scraped.png")
    plt.close(fig)


WEATHER_FLAGS = [("snow_flag", "Snow or frozen precip"), ("freezing_rain_flag", "Freezing rain / sleet"),
                 ("heavy_precip_flag", "Heavy precip (4+ mm/h)"), ("rain_flag", "Rain"),
                 ("wind_flag", "High wind (40+ km/h)"), ("heat_flag", "Heat (32 C+)"), ("cold_flag", "Cold (-7 C or less)")]


def weather_effects(conn, n_boot=300, seed=210):
    """Late rate under each condition vs the same line, hour, weekday and month without it
    (direct standardization), with a 95% interval from resampling whole days."""
    flags = [f for f, _ in WEATHER_FLAGS]
    d = query_df(conn, f"""SELECT service_date, line_id, hour, {", ".join(f + "::int AS " + f for f in flags)},
                                  count(*) n, sum(is_late5::int) late
                           FROM njt.stop_features WHERE {NORMAL} AND temp_c IS NOT NULL
                           GROUP BY service_date, line_id, hour, {", ".join(flags)}""")
    d["service_date"] = pd.to_datetime(d.service_date)
    d = d.sort_values(["service_date", "line_id", "hour"] + flags, ignore_index=True)   # fixed order -> same draws
    d[["n", "late"]] = d[["n", "late"]].astype(float)
    d["dow"], d["month"] = d.service_date.dt.dayofweek, d.service_date.dt.month
    day_code, days = pd.factorize(d.service_date, sort=True)
    stratum, _ = pd.factorize(pd.MultiIndex.from_frame(d[["line_id", "hour", "dow", "month"]]))
    rng = np.random.default_rng(seed)
    weights = [np.ones(len(days))] + [np.bincount(rng.integers(0, len(days), len(days)), minlength=len(days))
                                      for _ in range(n_boot)]

    def adjusted(flag_on, w_day):
        w = w_day[day_code]
        k = stratum.max() + 1
        n1 = np.bincount(stratum[flag_on], w[flag_on] * d.n.values[flag_on], minlength=k)
        l1 = np.bincount(stratum[flag_on], w[flag_on] * d.late.values[flag_on], minlength=k)
        n0 = np.bincount(stratum[~flag_on], w[~flag_on] * d.n.values[~flag_on], minlength=k)
        l0 = np.bincount(stratum[~flag_on], w[~flag_on] * d.late.values[~flag_on], minlength=k)
        ok = (n1 > 0) & (n0 > 0)
        diff = l1[ok] / n1[ok] - l0[ok] / n0[ok]
        return (diff * n1[ok]).sum() / n1[ok].sum(), n1[ok].sum() / n1.sum()

    rows = []
    for f, label in WEATHER_FLAGS:
        on = d[f].values == 1
        r1, r0 = d.late[on].sum() / d.n[on].sum(), d.late[~on].sum() / d.n[~on].sum()
        est = [adjusted(on, w)[0] for w in weights]
        raw_boot = []
        for w in weights[1:]:
            ww = w[day_code]
            raw_boot.append((ww[on] * d.late[on]).sum() / (ww[on] * d.n[on]).sum()
                            - (ww[~on] * d.late[~on]).sum() / (ww[~on] * d.n[~on]).sum())
        rows.append({"condition": label, "stops_in_condition": int(d.n[on].sum()),
                     "days_with_condition": int(d.loc[on, "service_date"].nunique()),
                     "share_of_stops": d.n[on].sum() / d.n.sum(),
                     "late_rate_condition": r1, "late_rate_otherwise": r0,
                     "raw_diff_pts": 100 * (r1 - r0),
                     "raw_ci_low": 100 * np.percentile(raw_boot, 2.5), "raw_ci_high": 100 * np.percentile(raw_boot, 97.5),
                     "controlled_diff_pts": 100 * est[0],
                     "ci_low": 100 * np.percentile(est[1:], 2.5), "ci_high": 100 * np.percentile(est[1:], 97.5),
                     "matched_share": adjusted(on, weights[0])[1]})
    w = pd.DataFrame(rows).sort_values("controlled_diff_pts")
    w.round(4).to_csv(T / "weather_effects.csv", index=False)

    fig, ax = plt.subplots(figsize=(7, 3.6))
    y = np.arange(len(w))
    ax.errorbar(w.raw_diff_pts, y + 0.17, xerr=[w.raw_diff_pts - w.raw_ci_low, w.raw_ci_high - w.raw_diff_pts],
                fmt="o", ms=5, color=style.SERIES[1], elinewidth=1.4, capsize=0, label="Raw difference")
    ax.errorbar(w.controlled_diff_pts, y - 0.17, xerr=[w.controlled_diff_pts - w.ci_low, w.ci_high - w.controlled_diff_pts],
                fmt="o", ms=5, color=style.SERIES[0], elinewidth=1.4, capsize=0,
                label="Same line, hour, weekday and month")
    ax.set_yticks(y, w.condition)
    ax.axvline(0, color=style.TEXT2, lw=0.8)
    ax.set_xlabel("Change in % of stops 5+ min late (points), 95% day-bootstrap interval")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right")
    ax.set_title("Weather and late stops, before and after matching")
    fig.savefig(F / "fig4_weather_effects.png")
    plt.close(fig)
    return w


GAME_PAIRS_SQL = """
WITH game AS (
    SELECT w.event_id, w.league, w.station_id, w.win_start_local, w.win_end_local,
           avg(s.is_late5::int) AS late_share, count(*) AS n
    FROM njt.event_windows w
    JOIN njt.stops s ON s.to_station_id = w.station_id
                    AND s.scheduled_local BETWEEN w.win_start_local AND w.win_end_local
                    AND s.service_date BETWEEN w.win_start_local::date - 1 AND w.win_end_local::date
    WHERE s.status <> 'cancelled'
    GROUP BY 1, 2, 3, 4, 5)
SELECT g.event_id, g.league, st.station_name, g.late_share, g.n, ctl.late_share AS control_share, ctl.n AS control_n
FROM game g
JOIN njt.stations st USING (station_id)
CROSS JOIN LATERAL (
    SELECT avg(s.is_late5::int) AS late_share, count(*) AS n
    FROM njt.stops s
    WHERE s.to_station_id = g.station_id AND s.status <> 'cancelled'
      AND (s.scheduled_local BETWEEN g.win_start_local - INTERVAL '7 days' AND g.win_end_local - INTERVAL '7 days'
        OR s.scheduled_local BETWEEN g.win_start_local + INTERVAL '7 days' AND g.win_end_local + INTERVAL '7 days')
      AND NOT EXISTS (SELECT 1 FROM njt.event_windows w2 WHERE w2.station_id = s.to_station_id
                      AND s.scheduled_local BETWEEN w2.win_start_local AND w2.win_end_local)) ctl
WHERE ctl.n >= 10
ORDER BY g.event_id, st.station_name
"""

NFL_TIMELINE_SQL = """
WITH g AS (SELECT event_id, start_utc AT TIME ZONE 'America/New_York' AS kick FROM njt.events WHERE league = 'NFL'),
k AS (SELECT * FROM (VALUES (0), (-2), (-1), (1), (2)) v(weeks))
SELECT g.event_id, k.weeks, (g.kick + k.weeks * INTERVAL '7 days')::date AS day,
       floor(extract(epoch FROM s.scheduled_local - (g.kick + k.weeks * INTERVAL '7 days')) / 3600)::int AS rel_hour,
       count(*) AS n, sum(s.is_late5::int) AS late
FROM g CROSS JOIN k
JOIN njt.stops s ON s.to_station_id IN (SELECT station_id FROM njt.venue_station_map WHERE venue_id = 1)
               AND s.status <> 'cancelled'
               AND s.scheduled_local >= g.kick + k.weeks * INTERVAL '7 days' - INTERVAL '4 hours'
               AND s.scheduled_local <  g.kick + k.weeks * INTERVAL '7 days' + INTERVAL '7 hours'
GROUP BY 1, 2, 3, 4
ORDER BY 1, 2, 3, 4
"""


def event_effects(conn, n_boot=1000, seed=210):
    """Three views of game effects at the venue stations:
    (1) stop level, raw and matched on station x weekday x hour;
    (2) game level: each game window vs the same station and clock window one week before and
        after (game-free), averaged over games with a game-bootstrap interval;
    (3) NFL timeline at Secaucus: late share by hour from kickoff, game Sundays vs the same
        clock hours 1-2 weeks earlier or later without a MetLife game."""
    d = query_df(conn, f"""
        WITH ev AS (
            SELECT s.service_date, s.train_run_id, s.stop_sequence, string_agg(DISTINCT w.league, '+') AS league
            FROM njt.event_windows w
            JOIN njt.stops s ON s.to_station_id = w.station_id
                            AND s.scheduled_local BETWEEN w.win_start_local AND w.win_end_local
            WHERE s.status <> 'cancelled'
            GROUP BY 1, 2, 3)
        SELECT f.station_id, f.dow, f.hour, ev.league, f.event_at_station, count(*) n, sum(f.is_late5::int) late
        FROM njt.stop_features f
        LEFT JOIN ev USING (service_date, train_run_id, stop_sequence)
        WHERE {NORMAL} AND f.station_id IN (SELECT station_id FROM njt.venue_station_map)
        GROUP BY 1, 2, 3, 4, 5""")
    d["event_at_station"] = d.event_at_station.astype(bool)
    rows = []
    for lg in ["NFL", "NHL", "NBA", "any"]:
        sub = d.copy()
        if lg != "any":
            sub = sub[~sub.event_at_station | (sub.league.fillna("").str.contains(lg))]
            sub["flag"] = sub.event_at_station & sub.league.fillna("").str.contains(lg)
        else:
            sub["flag"] = sub.event_at_station
        a, b = sub[sub.flag], sub[~sub.flag]
        adj, n1 = controlled_diff(sub, "flag", ["station_id", "dow", "hour"])
        rows.append({"league": lg, "event_stops": int(a.n.sum()), "late_rate_event": a.late.sum() / a.n.sum(),
                     "late_rate_no_event": b.late.sum() / b.n.sum(),
                     "raw_diff_pts": 100 * (a.late.sum() / a.n.sum() - b.late.sum() / b.n.sum()),
                     "matched_diff_pts": 100 * adj, "matched_event_stops": n1})
    pd.DataFrame(rows).round(4).to_csv(T / "event_effects.csv", index=False)

    # (2) game-level pairs
    g = query_df(conn, GAME_PAIRS_SQL)
    g[["late_share", "control_share"]] = g[["late_share", "control_share"]].astype(float)
    g["diff"] = g.late_share - g.control_share
    g["group"] = g.league + " at " + g.station_name.str.replace(" Station", "").str.replace(" Lvl", "")
    rng = np.random.default_rng(seed)
    games = []
    for name, x in g.groupby("group"):
        v = x["diff"].to_numpy()
        boots = [v[rng.integers(0, len(v), len(v))].mean() for _ in range(n_boot)]
        games.append({"group": name, "games": len(v), "game_late_pct": 100 * x.late_share.mean(),
                      "control_late_pct": 100 * x.control_share.mean(), "diff_pts": 100 * v.mean(),
                      "ci_low": 100 * np.percentile(boots, 2.5), "ci_high": 100 * np.percentile(boots, 97.5),
                      "wilcoxon_p": stats.wilcoxon(v).pvalue if len(v) >= 10 else np.nan,
                      "games_worse": int((v > 0).sum())})
    games = pd.DataFrame(games).sort_values("diff_pts")
    games.round(4).to_csv(T / "event_effects_by_game.csv", index=False)

    # (3) NFL kickoff timeline at Secaucus
    tl = query_df(conn, NFL_TIMELINE_SQL)
    tl["day"] = pd.to_datetime(tl.day)
    game_days = set(pd.to_datetime(query_df(conn, """SELECT DISTINCT (start_utc AT TIME ZONE 'America/New_York')::date AS d
                                                     FROM njt.events WHERE venue_id = 1""").d))
    tl = tl[(tl.weeks == 0) | ~tl.day.isin(game_days)]        # controls must be MetLife-free days
    tl["kind"] = np.where(tl.weeks == 0, "game", "control")
    per = tl.groupby(["event_id", "kind", "rel_hour"])[["n", "late"]].sum().reset_index()
    per["rate"] = per.late / per.n
    curve = []
    ev_ids = np.sort(per.event_id.unique())
    for kind in ("game", "control"):
        piv = per[per.kind == kind].pivot(index="event_id", columns="rel_hour", values="rate").reindex(ev_ids)
        for h in piv.columns:
            v = piv[h].dropna().to_numpy()
            boots = [v[rng.integers(0, len(v), len(v))].mean() for _ in range(n_boot)]
            curve.append({"kind": kind, "rel_hour": h, "games": len(v), "late_pct": 100 * v.mean(),
                          "ci_low": 100 * np.percentile(boots, 2.5), "ci_high": 100 * np.percentile(boots, 97.5)})
    curve = pd.DataFrame(curve)
    curve.round(3).to_csv(T / "event_nfl_timeline.csv", index=False)

    fig, axes = plt.subplots(1, 2, figsize=(10, 3.4), gridspec_kw={"width_ratios": [1, 1.15]})
    ax = axes[0]
    y = np.arange(len(games))
    ax.errorbar(games.diff_pts, y, xerr=[games.diff_pts - games.ci_low, games.ci_high - games.diff_pts],
                fmt="o", ms=5, color=style.SERIES[0], elinewidth=1.4, capsize=0)
    ax.set_yticks(y, [f"{r.group} ({r.games})" for r in games.itertuples()])
    ax.axvline(0, color=style.TEXT2, lw=0.8)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Game window minus same slot a week before/after\n(points of % late, 95% game-bootstrap interval)")
    ax.set_title("Per-game matched comparison (games)")
    ax = axes[1]
    for i, kind in enumerate(("game", "control")):
        c = curve[(curve.kind == kind) & (curve.games >= 10)]
        lbl = "NFL game Sundays (MetLife)" if kind == "game" else "Same hours, no MetLife game (±1-2 weeks)"
        ax.plot(c.rel_hour, c.late_pct, color=style.SERIES[i], marker="o", ms=4, label=lbl)
        ax.fill_between(c.rel_hour, c.ci_low, c.ci_high, color=style.SERIES[i], alpha=0.15, lw=0)
    ax.axvspan(0, 3.25, color=style.GRID, alpha=0.6, lw=0)
    ax.text(1.6, ax.get_ylim()[0] + 0.5, "game time", fontsize=7.5, color=style.TEXT2, va="bottom", ha="center")
    ax.set_xlabel("Hours from kickoff (stop's scheduled time)")
    ax.set_ylabel("% of Secaucus stops 5+ min late")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.22), fontsize=7.5, ncol=2)
    ax.set_title("NFL timeline at Secaucus Junction")
    fig.tight_layout()
    fig.savefig(F / "fig5_event_effects.png")
    plt.close(fig)
    return games


def station_map(conn):
    d = query_df(conn, f"""SELECT st.station_name, st.lat, st.lon, count(*) n, avg(f.is_late5::int) rate
                            FROM njt.stop_features f JOIN njt.stations st USING (station_id)
                            WHERE {NORMAL} AND st.lat IS NOT NULL GROUP BY 1, 2, 3 HAVING count(*) >= 2000""")
    d["rate"] = d.rate.astype(float)
    fig, ax = plt.subplots(figsize=(5.2, 6.4))
    sc = ax.scatter(d.lon, d.lat, c=d.rate * 100, cmap=style.SEQ, s=np.clip(d.n / 2500, 8, 120),
                    edgecolors="white", linewidths=0.6)
    for _, r in d.nlargest(6, "rate").iterrows():
        ax.annotate(r.station_name, (r.lon, r.lat), xytext=(4, 2), textcoords="offset points", fontsize=6.5)
    cb = fig.colorbar(sc, ax=ax, fraction=0.04, pad=0.02)
    cb.set_label("% of stops 5+ min late", color=style.TEXT2)
    cb.outline.set_visible(False)
    ax.set_aspect(1 / np.cos(np.radians(40.5)))
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.set_title("Late-stop rate by station (dot size = stops)")
    fig.savefig(F / "fig6_station_map.png")
    plt.close(fig)
    d.sort_values("rate", ascending=False).to_csv(T / "late_rate_by_station.csv", index=False)


def distribution_and_propagation(conn):
    """How big delays are, and how they build up along a trip."""
    d = query_df(conn, f"""SELECT width_bucket(delay_minutes, 0, 60, 120) AS bin, count(*) AS n
                           FROM njt.stop_features WHERE {NORMAL} GROUP BY 1 ORDER BY 1""")
    d["n"] = d.n.astype(float)
    d["upper"] = np.minimum(d.bin, 121) * 0.5            # bin 121 = 60+ minutes
    d["cdf"] = d.n.cumsum() / d.n.sum()
    summ = query_df(conn, f"""SELECT count(*) AS stops, avg(delay_minutes) AS mean,
              percentile_cont(ARRAY[0.5, 0.75, 0.9, 0.95, 0.99]) WITHIN GROUP (ORDER BY delay_minutes) AS pct,
              avg((delay_minutes >= 5)::int) AS share_5, avg((delay_minutes >= 10)::int) AS share_10,
              avg((delay_minutes >= 30)::int) AS share_30, avg((delay_minutes = 0)::int) AS share_zero
              FROM njt.stop_features WHERE {NORMAL}""").iloc[0]
    pct = list(summ.pct)
    out = {"stops": int(summ.stops), "mean_min": float(summ["mean"]), "median_min": pct[0], "p75_min": pct[1],
           "p90_min": pct[2], "p95_min": pct[3], "p99_min": pct[4], "share_5plus": float(summ.share_5),
           "share_10plus": float(summ.share_10), "share_30plus": float(summ.share_30),
           "share_exactly_0": float(summ.share_zero)}
    pd.Series(out).to_csv(T / "delay_distribution.csv", header=["value"])
    prop = pd.read_csv(T / "queries" / "q11_propagation_by_trip_progress.csv")

    fig, axes = plt.subplots(1, 2, figsize=(10, 3.2))
    ax = axes[0]
    c = d[d.bin <= 120]                                   # the open 60+ bin has no upper edge
    ax.plot(c.upper, 100 * (1 - c.cdf), color=style.SERIES[0])
    for m in (5, 10, 30):
        share = 100 * out[{5: "share_5plus", 10: "share_10plus", 30: "share_30plus"}[m]]
        ax.plot([m], [share], "o", ms=5, color=style.SERIES[0])
        ax.annotate(f"{share:.1f}% are {m}+ min late", (m, share), xytext=(6, 4), textcoords="offset points",
                    fontsize=7.5)
    ax.set_yscale("log")
    ax.set_xlim(0, 60)
    ax.set_xlabel("Delay at the stop (minutes)")
    ax.set_ylabel("% of stops at least this late (log scale)")
    ax.set_title(f"Delays are small and heavy-tailed (median {out['median_min']:.1f} min)")
    ax = axes[1]
    ax.plot(prop.trip_decile, prop.late5_pct, marker="o", ms=5, color=style.SERIES[0], label="% of stops 5+ min late")
    ax.plot(prop.trip_decile, prop.prev_stop_late5_pct, marker="o", ms=5, color=style.SERIES[1],
            label="% whose previous stop was 5+ min late")
    ax.set_xticks(range(1, 11), [f"{10 * i}%" for i in range(1, 11)])
    ax.set_xlabel("How far through the trip (tenths of the stop sequence)")
    ax.set_ylabel("% of stops")
    ax.legend(loc="lower right", fontsize=7.5)
    ax.set_title("Lateness builds along the trip, then recovers at the end")
    fig.tight_layout()
    fig.savefig(F / "fig7_distribution_propagation.png")
    plt.close(fig)
    return out


SPLITS = [("2018-03-01", "2019-06-30", "train"), ("2019-07-01", "2019-10-31", "valid"),
          ("2019-11-01", "2020-02-29", "test"), ("2020-03-01", "2020-05-18", "pandemic")]


def monthly_trend(conn):
    """System late share by month, with the model's time split marked."""
    m = query_df(conn, """SELECT date_trunc('month', service_date)::date AS month,
                                 sum(stops - cancelled_stops) AS stops,
                                 sum(late5_share * (stops - cancelled_stops)) / sum(stops - cancelled_stops) AS late5,
                                 sum(cancelled_stops)::float / sum(stops) AS cancelled
                          FROM njt.daily_line_summary WHERE is_system GROUP BY 1 ORDER BY 1""")
    m["month"] = pd.to_datetime(m.month)
    m[["late5", "cancelled"]] = m[["late5", "cancelled"]].astype(float)
    m.round({"late5": 4, "cancelled": 4}).to_csv(T / "late_rate_by_month.csv", index=False)
    fig, ax = plt.subplots(figsize=(9, 3.0))
    shades = ["#f3f6fb", "#fdf3ea", "#eaf7f3", "#f4f4f4"]
    for (a, b, name), c in zip(SPLITS, shades):
        ax.axvspan(pd.Timestamp(a), pd.Timestamp(b) + pd.Timedelta(days=1), color=c, lw=0)
        ax.text(pd.Timestamp(a) + pd.Timedelta(days=6), 4, name, fontsize=8, color=style.TEXT2)
    ax.plot(m.month + pd.Timedelta(days=14), 100 * m.late5, marker="o", ms=4, color=style.SERIES[0],
            label="% of stops 5+ min late")
    ax.plot(m.month + pd.Timedelta(days=14), 100 * m.cancelled, marker="o", ms=4, color=style.SERIES[1],
            label="% of stops cancelled")
    ax.set_ylim(0, max(45, 100 * m.late5.max() + 5))
    ax.set_ylabel("% of stops")
    ax.legend(loc="upper right", fontsize=7.5)
    ax.set_title("The late rate drifts month to month: late 2018 was the worst stretch")
    fig.savefig(F / "fig8_monthly_trend.png")
    plt.close(fig)
    return m


def daily_weather_and_tests(conn):
    """Day-level view (days are closer to independent than stops) and formal tests."""
    d = query_df(conn, """SELECT service_date, late5_share, prcp_day_mm, snow_hours, ice_hours, tmin_c,
                                 wspd_max_kmh, n_games, is_weekend, is_holiday
                          FROM njt.daily_line_summary
                          WHERE is_system AND service_date < DATE '2020-03-01'""")
    for c in ("late5_share", "prcp_day_mm", "tmin_c", "wspd_max_kmh", "snow_hours", "ice_hours"):
        d[c] = d[c].astype(float)
    d = d.dropna(subset=["prcp_day_mm", "tmin_c", "snow_hours"])      # days without weather data
    d[["is_weekend", "is_holiday"]] = d[["is_weekend", "is_holiday"]].astype(bool)
    wk = d[~d.is_weekend & ~d.is_holiday].copy()
    wk["snowy"] = wk.snow_hours >= 2
    tests = []
    rho = stats.spearmanr(wk.prcp_day_mm, wk.late5_share)
    tests.append({"test": "Spearman: daily precipitation vs daily late share (weekdays)", "n": len(wk),
                  "statistic": rho.statistic, "p_value": rho.pvalue})
    rho = stats.spearmanr(wk.tmin_c, wk.late5_share)
    tests.append({"test": "Spearman: daily minimum temperature vs daily late share (weekdays)", "n": len(wk),
                  "statistic": rho.statistic, "p_value": rho.pvalue})
    a, b = wk[wk.snowy].late5_share, wk[~wk.snowy].late5_share
    u = stats.mannwhitneyu(a, b)
    tests.append({"test": f"Mann-Whitney: weekdays with 2+ snow hours (n={len(a)}) vs others, daily late share",
                  "n": len(wk), "statistic": u.statistic, "p_value": u.pvalue,
                  "effect": f"median {100 * a.median():.1f}% vs {100 * b.median():.1f}%"})
    g = d[d.is_weekend].copy()
    a, b = g[g.n_games > 0].late5_share, g[g.n_games == 0].late5_share
    u = stats.mannwhitneyu(a, b)
    tests.append({"test": f"Mann-Whitney: weekend days with a game (n={len(a)}) vs without, daily late share",
                  "n": len(g), "statistic": u.statistic, "p_value": u.pvalue,
                  "effect": f"median {100 * a.median():.1f}% vs {100 * b.median():.1f}%"})
    lines = query_df(conn, f"""SELECT line_id, sum(is_late5::int) AS late, count(*) - sum(is_late5::int) AS on_time
                              FROM njt.stop_features WHERE {NORMAL} GROUP BY 1""")
    table = lines[["late", "on_time"]].astype(float).to_numpy()
    chi2, pval, dof, _ = stats.chi2_contingency(table)
    tests.append({"test": "Chi-square: line vs late (stop level)", "n": int(table.sum()), "statistic": chi2,
                  "p_value": pval, "effect": f"Cramer's V = {np.sqrt(chi2 / table.sum()):.3f}"})
    t = pd.DataFrame(tests)
    t.to_csv(T / "eda_tests.csv", index=False)

    fig, axes = plt.subplots(1, 2, figsize=(10, 3.2))
    ax = axes[0]
    ax.scatter(wk.prcp_day_mm, 100 * wk.late5_share, s=10, color=style.SERIES[0], alpha=0.55, lw=0)
    bins = pd.cut(wk.prcp_day_mm, [-0.1, 0.05, 2, 5, 10, 20, 40, 200])
    med = wk.groupby(bins, observed=True).agg(x=("prcp_day_mm", "median"), y=("late5_share", "median"))
    ax.plot(med.x, 100 * med.y, color=style.SERIES[1], marker="o", ms=5, label="median by precipitation band")
    ax.set_xscale("symlog", linthresh=1)
    ax.set_xlabel("Precipitation at Newark that day (mm, symlog)")
    ax.set_ylabel("% of stops 5+ min late (day)")
    ax.legend(loc="upper left", fontsize=7.5)
    ax.set_title(f"Weekdays: wetter days run later (Spearman rho = {tests[0]['statistic']:.2f})")
    ax = axes[1]
    data = [100 * wk[~wk.snowy].late5_share, 100 * wk[wk.snowy].late5_share]
    bp = ax.boxplot(data, orientation="horizontal", widths=0.5, patch_artist=True, showfliers=True,
                    medianprops={"color": style.TEXT}, flierprops={"markersize": 3, "markeredgecolor": style.TEXT2})
    for patch, c in zip(bp["boxes"], [style.SERIES[0], style.SERIES[1]]):
        patch.set_facecolor(c)
        patch.set_alpha(0.35)
        patch.set_edgecolor(c)
    ax.set_yticks([1, 2], [f"No snow ({len(data[0])} days)", f"2+ snow hours ({len(data[1])} days)"])
    ax.set_xlabel("% of stops 5+ min late (weekday)")
    ax.grid(axis="y", visible=False)
    ax.set_title(f"Snowy weekdays (Mann-Whitney p = {tests[2]['p_value']:.1g})")
    fig.tight_layout()
    fig.savefig(F / "fig9_daily_weather.png")
    plt.close(fig)
    return t


def otp_gap_diagnostics(conn):
    """Why the scrape's on-time % is lower than NJ Transit's: compare ways of scoring a train."""
    r = query_df(conn, """
        WITH f AS (
            SELECT ts.*, fs.status AS final_status
            FROM njt.train_summary ts
            JOIN LATERAL (SELECT status FROM njt.stops s WHERE s.train_run_id = ts.train_run_id
                          AND s.service_date = ts.service_date ORDER BY stop_sequence DESC LIMIT 1) fs ON true
            WHERE ts.service_date < DATE '2020-03-01' AND ts.line_id <> 10 AND ts.final_delay IS NOT NULL)
        SELECT count(*) AS trains,
               avg((final_status = 'estimated')::int)                       AS final_stop_estimated_share,
               avg((final_delay < 6)::int)                                  AS otp_final_stop,
               avg((penultimate_delay < 6)::int)                            AS otp_penultimate_stop,
               avg((final_delay < 6 OR penultimate_delay < 6)::int)        AS otp_either_last_two,
               avg((final_delay < 10)::int)                                 AS otp_final_under_10,
               avg(final_delay - penultimate_delay)                         AS mean_final_minus_penultimate,
               avg((final_delay < penultimate_delay)::int)                  AS share_recovering_on_last_leg
        FROM f""").iloc[0].astype(float)
    off = query_df(conn, """SELECT sum(on_time_trains)::float / sum(total_trains) AS otp
                            FROM njt.njt_monthly_official
                            WHERE scope = 'SYSTEM' AND (year * 100 + month) BETWEEN 201803 AND 202002""").iloc[0, 0]
    r["official_otp_same_months"] = float(off)
    r.to_csv(T / "otp_gap_diagnostics.csv", header=["value"])
    return r


def calendar_effects(conn):
    """Weekend, peak and holiday differences, each matched on line and hour."""
    d = query_df(conn, f"""SELECT line_id, hour, dow, is_weekend, is_peak, is_holiday,
                                  count(*) n, sum(is_late5::int) late
                           FROM njt.stop_features WHERE {NORMAL}
                           GROUP BY 1, 2, 3, 4, 5, 6""")
    d[["n", "late"]] = d[["n", "late"]].astype(float)
    rows = []
    for flag, strata, label in [("is_weekend", ["line_id", "hour"], "Weekend vs weekday (same line, hour)"),
                                ("is_peak", ["line_id", "dow"], "Peak vs off-peak hours (same line, weekday)"),
                                ("is_holiday", ["line_id", "hour", "dow"], "Holiday vs normal day (same line, hour, weekday)")]:
        d[flag] = d[flag].astype(bool)
        a, b = d[d[flag]], d[~d[flag]]
        adj, n1 = controlled_diff(d, flag, strata)
        rows.append({"comparison": label, "stops_flagged": int(a.n.sum()),
                     "late_rate_flagged": a.late.sum() / a.n.sum(), "late_rate_other": b.late.sum() / b.n.sum(),
                     "raw_diff_pts": 100 * (a.late.sum() / a.n.sum() - b.late.sum() / b.n.sum()),
                     "matched_diff_pts": 100 * adj})
    c = pd.DataFrame(rows)
    c.round(4).to_csv(T / "calendar_effects.csv", index=False)
    return c


def main():
    style.apply()
    conn = connect()
    heatmap(conn)
    by_line(conn)
    official_vs_scraped()
    print(weather_effects(conn).round(3).to_string())
    print(event_effects(conn).round(3).to_string())
    station_map(conn)
    print(distribution_and_propagation(conn))
    monthly_trend(conn)
    print(daily_weather_and_tests(conn).to_string())
    print(otp_gap_diagnostics(conn))
    print(calendar_effects(conn).round(3).to_string())
    conn.close()


if __name__ == "__main__":
    main()
