"""Exploratory analysis: where and when trains run late, and raw vs controlled
weather and event effects. Normal service only (March 2018 - February 2020).

    python -m analysis.eda
"""
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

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


def weather_effects(conn):
    flags = ", ".join(f for f, _ in WEATHER_FLAGS)
    d = query_df(conn, f"""SELECT line_id, hour, dow, {flags}, count(*) n, sum(is_late5::int) late
                            FROM njt.stop_features WHERE {NORMAL} AND temp_c IS NOT NULL
                            GROUP BY line_id, hour, dow, {flags}""")
    for f, _ in WEATHER_FLAGS:
        d[f] = d[f].fillna(False).astype(bool)
    rows = []
    for f, label in WEATHER_FLAGS:
        a = d[d[f]]
        b = d[~d[f]]
        r1, r0 = a.late.sum() / a.n.sum(), b.late.sum() / b.n.sum()
        adj, n1 = controlled_diff(d, f, ["line_id", "hour", "dow"])
        rows.append({"condition": label, "stops_in_condition": int(a.n.sum()), "share_of_stops": a.n.sum() / d.n.sum(),
                     "late_rate_condition": r1, "late_rate_otherwise": r0, "raw_diff_pts": 100 * (r1 - r0),
                     "controlled_diff_pts": 100 * adj})
    w = pd.DataFrame(rows).sort_values("controlled_diff_pts")
    w.round(4).to_csv(T / "weather_effects.csv", index=False)

    fig, ax = plt.subplots(figsize=(7, 3.4))
    y = np.arange(len(w))
    ax.barh(y + 0.2, w.raw_diff_pts, height=0.38, color=style.SERIES[1], label="Raw difference")
    ax.barh(y - 0.2, w.controlled_diff_pts, height=0.38, color=style.SERIES[0],
            label="Same line, hour and weekday")
    ax.set_yticks(y, w.condition)
    ax.axvline(0, color=style.TEXT2, lw=0.8)
    ax.set_xlabel("Change in % of stops 5+ min late vs. hours without the condition (points)")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right")
    ax.set_title("Weather and late stops")
    fig.savefig(F / "fig4_weather_effects.png")
    plt.close(fig)
    return w


def event_effects(conn):
    # Stops at venue stations: game window vs the same station, weekday and hour without a game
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
    e = pd.DataFrame(rows)
    e.round(4).to_csv(T / "event_effects.csv", index=False)
    fig, ax = plt.subplots(figsize=(6, 2.8))
    x = np.arange(len(e))
    ax.bar(x - 0.2, e.raw_diff_pts, width=0.38, color=style.SERIES[1], label="Raw difference")
    ax.bar(x + 0.2, e.matched_diff_pts, width=0.38, color=style.SERIES[0],
           label="Same station, weekday and hour")
    ax.set_xticks(x, ["NFL\n(MetLife)", "NHL\n(Prudential, MSG)", "NBA\n(MSG)", "Any game"])
    ax.axhline(0, color=style.TEXT2, lw=0.8)
    ax.set_ylabel("Change in % late (points)")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper right", fontsize=7.5)
    ax.set_title("Game windows at venue stations")
    fig.savefig(F / "fig5_event_effects.png")
    plt.close(fig)
    return e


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


def main():
    style.apply()
    conn = connect()
    heatmap(conn)
    by_line(conn)
    official_vs_scraped()
    print(weather_effects(conn).round(3).to_string())
    print(event_effects(conn).round(3).to_string())
    station_map(conn)
    conn.close()


if __name__ == "__main__":
    main()
