"""Model figures 10 to 14, drawn only from the saved result tables (no retraining).

    python -m analysis.model_figures
"""
import json

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

import config
from analysis import style

T, F = config.TABLES, config.FIGURES
MODEL_COLORS = {"Logistic regression": style.SERIES[0], "Random forest": style.SERIES[2], "XGBoost": style.SERIES[1]}
STAGES = ["S", "S+W", "S+W+E", "S+W+E+L"]
LABELS = {"station_id": "station", "minutes_into_trip": "minutes into trip", "month": "month", "hour": "hour",
          "toward_ny_hoboken": "heading to NY / Hoboken", "line_id": "line", "stop_sequence": "stop number",
          "n_stops": "stops in trip", "is_peak": "peak hour", "dow": "weekday", "trip_progress": "share of trip done",
          "is_weekend": "weekend", "is_holiday": "holiday", "temp_c": "temperature", "rhum_pct": "humidity",
          "prcp_mm": "precipitation", "prcp_3h_mm": "precipitation, 3 h", "prcp_24h_mm": "precipitation, 24 h",
          "wspd_kmh": "wind speed", "snow_flag": "snow", "rain_flag": "rain", "heavy_precip_flag": "heavy precip.",
          "freezing_rain_flag": "freezing rain", "heat_flag": "heat", "cold_flag": "cold", "wind_flag": "high wind",
          "event_at_station": "game at station", "events_any_venue": "games anywhere", "nfl_window": "NFL window",
          "nhl_window": "NHL window", "nba_window": "NBA window", "prev_delay": "previous-stop delay"}
GROUP_COLORS = {"Schedule": style.SERIES[0], "Weather": style.SERIES[1], "Events": style.SERIES[2],
                "Previous-stop delay": style.SERIES[3]}


def fig10_model_comparison():
    ci = pd.read_csv(T / "model_auc_ci_test.csv")
    boot = pd.read_csv(T / "model_bootstrap_test.csv")
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.6), gridspec_kw={"width_ratios": [1.05, 1]})
    ax = axes[0]
    base = ci[ci.model == "Baseline"].iloc[0]
    ax.axhspan(base.ci_low, base.ci_high, color=style.GRID, lw=0)
    ax.axhline(base.auc, color=style.TEXT2, lw=0.8, ls="--")
    ax.text(-0.35, base.auc + 0.004, f"baseline: line x hour rate ({base.auc:.3f})", fontsize=7.5,
            color=style.TEXT2, ha="left")
    offsets = {"Logistic regression": -0.18, "Random forest": 0.0, "XGBoost": 0.18}
    pre = STAGES[:3]                       # known before departure; the live stage is far higher, noted in text
    live = []
    for name, off in offsets.items():
        c = ci[ci.model == name].set_index("stage")
        live.append(f"{ {'Logistic regression': 'LR', 'Random forest': 'RF'}.get(name, name)} {c.loc['S+W+E+L', 'auc']:.3f}")
        c = c.reindex(pre)
        x = np.arange(len(pre)) + off
        ax.errorbar(x, c.auc, yerr=[c.auc - c.ci_low, c.ci_high - c.auc], fmt="o", ms=5,
                    color=MODEL_COLORS[name], elinewidth=1.4, capsize=0, label=name)
        ax.plot(x, c.auc, color=MODEL_COLORS[name], lw=1, alpha=0.5)
    ax.set_xlabel("With the previous stop's delay added (S+W+E+L): " + ", ".join(live), fontsize=7.5)
    ax.set_xticks(range(len(pre)), ["S\nschedule", "S+W\n+weather", "S+W+E\n+events"])
    ax.set_ylabel("Test ROC AUC (Nov 2019 to Feb 2020)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.27), ncol=3, fontsize=7.5)
    ax.set_title("Test AUC by model and feature stage (95% day-bootstrap)")

    ax = axes[1]
    rows = boot[boot.comparison.isin(["add weather", "add events", "weather + events"])].copy()
    rows["label"] = rows.model + ": " + rows.comparison
    order = []
    for m in ["Logistic regression", "Random forest", "XGBoost"]:
        for comp in ["add weather", "add events", "weather + events"]:
            order.append(f"{m}: {comp}")
    rows = rows.set_index("label").reindex(order[::-1]).reset_index()
    y = np.arange(len(rows))
    ax.axvspan(-0.01, 0.01, color=style.GRID, lw=0)
    ax.axvline(0, color=style.TEXT2, lw=0.8)
    for i, r in rows.iterrows():
        m = r.label.split(":")[0]
        ax.errorbar(r.delta_auc, i, xerr=[[r.delta_auc - r.ci_low], [r.ci_high - r.delta_auc]], fmt="o", ms=5,
                    color=MODEL_COLORS[m], elinewidth=1.4, capsize=0)
    short = {"Logistic regression": "LR", "Random forest": "RF", "XGBoost": "XGBoost"}
    ax.set_yticks(y, [f"{short[l.split(': ')[0]]}: {l.split(': ')[1]}" for l in rows.label])
    for k in (3, 6):
        ax.axhline(k - 0.5, color=style.GRID, lw=0.8)
    ax.text(0, -0.9, "shaded: within ±0.01 AUC (the proposal's 'no meaningful gain' band)", fontsize=7,
            color=style.TEXT2, ha="center")
    ax.set_ylim(-1.3, len(rows) - 0.5)
    ax.set_xlabel("Change in test AUC (95% paired day-bootstrap)")
    ax.grid(axis="y", visible=False)
    ax.set_title("Gain from weather and events")
    fig.tight_layout()
    fig.savefig(F / "fig10_model_comparison.png")
    plt.close(fig)


def fig11_strategies_curve():
    s = pd.read_csv(T / "feature_strategies_summary.csv")
    curve = pd.read_csv(T / "learning_curve.csv")
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.4), gridspec_kw={"width_ratios": [1.35, 1]})
    ax = axes[0]
    feats = [f for f in s.features.unique() if f != "S (schedule only)"]
    y = np.arange(len(feats))
    for j, (m, off) in enumerate([("Logistic regression", -0.17), ("XGBoost", 0.17)]):
        d = s[s.model == m].set_index("features").reindex(feats)
        ax.errorbar(d.delta_vs_S, y + off, xerr=[d.delta_vs_S - d.delta_min, d.delta_max - d.delta_vs_S],
                    fmt="o", ms=5, color=MODEL_COLORS[m], elinewidth=1.4, capsize=0, label=m)
    ax.axvline(0, color=style.TEXT2, lw=0.8)
    ax.set_yticks(y, feats)
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Test AUC minus schedule-only model\n(mean of 3 training samples; bar = min to max)")
    ax.legend(loc="center", fontsize=7.5)
    ax.set_title("How weather and events are encoded")
    ax = axes[1]
    ax.plot(curve.train_rows / 1e6, curve.test_auc, marker="o", ms=5, color=style.SERIES[1], label="test")
    ax.plot(curve.train_rows / 1e6, curve.valid_auc, marker="o", ms=5, color=style.SERIES[0], label="validation")
    ax.set_xscale("log")
    ax.xaxis.set_minor_locator(plt.NullLocator())
    ax.set_xticks([0.25, 0.5, 1, 1.5, 3.5], ["0.25", "0.5", "1", "1.5", "3.5"])
    ax.set_xlabel("Training stops (millions, log scale)")
    ax.set_ylabel("ROC AUC, XGBoost S+W+E")
    ax.legend(loc="lower right", fontsize=7.5)
    ax.set_title("Learning curve")
    fig.tight_layout()
    fig.savefig(F / "fig11_strategies_learning_curve.png")
    plt.close(fig)


def fig12_shap():
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.8), gridspec_kw={"width_ratios": [1.5, 1]})
    from analysis.model_experiments import FEATURE_GROUP
    imp = pd.read_csv(T / "shap_mean_abs_S_W_E.csv", index_col=0).iloc[:, 0]
    top = imp.head(14)[::-1]
    ax = axes[0]
    ax.barh([LABELS.get(f, f) for f in top.index], top.values,
            color=[GROUP_COLORS[FEATURE_GROUP[f]] for f in top.index], height=0.65)
    ax.set_xlabel("Mean |SHAP| (log-odds), 30,000 test stops")
    ax.grid(axis="y", visible=False)
    ax.legend(handles=[Patch(color=GROUP_COLORS[k], label=k) for k in ("Schedule", "Weather", "Events")],
              loc="lower right", fontsize=7.5)
    ax.set_title("XGBoost S+W+E: top features")
    ax = axes[1]
    shares = {st: pd.read_csv(T / f"shap_share_by_group_{st}.csv", index_col=0).iloc[:, 0]
              for st in ("S_W_E", "S_W_E_L")}
    labels = ["S+W+E", "S+W+E+L"]
    left = np.zeros(2)
    for g in GROUP_COLORS:
        v = np.array([shares[k].get(g, 0.0) for k in shares])
        ax.barh(labels, v * 100, left=left, color=GROUP_COLORS[g], height=0.5, label=g, edgecolor="white", lw=1.5)
        for i, (vv, ll) in enumerate(zip(v, left)):
            if vv >= 0.06:
                ax.text(ll + vv * 50, i, f"{vv:.0%}", ha="center", va="center", fontsize=8, color="white")
        left += v * 100
    ax.set_xlim(0, 100)
    ax.set_xlabel("Share of total |SHAP| attribution (%)")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.25), ncol=2, fontsize=7.5)
    ax.set_title("Attribution by feature group")
    fig.tight_layout()
    fig.savefig(F / "fig12_shap.png")
    plt.close(fig)


def fig13_calibration_stress():
    cal = pd.read_csv(T / "calibration_test.csv")
    wk = pd.read_csv(T / "stress_weekly.csv", parse_dates=["service_date"])
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.4))
    ax = axes[0]
    ax.plot([0, 1], [0, 1], color=style.TEXT2, lw=0.8, ls="--")
    show = {"Baseline|-": ("Baseline", style.TEXT2), "Logistic regression|S+W+E": ("Logistic regression", style.SERIES[0]),
            "Random forest|S+W+E": ("Random forest", style.SERIES[2]), "XGBoost|S+W+E": ("XGBoost", style.SERIES[1])}
    for key, (lbl, col) in show.items():
        c = cal[cal.model == key]
        ax.plot(c.mean_predicted, c.observed, marker="o", ms=4, color=col, label=lbl, lw=1.6)
    ax.set_xlabel("Mean predicted probability (test deciles)")
    ax.set_ylabel("Observed share 5+ min late")
    ax.set_xlim(0, 0.9)
    ax.set_ylim(0, 0.9)
    ax.legend(loc="upper left", fontsize=7.5)
    ax.set_title("Calibration on the test months (S+W+E)")
    ax = axes[1]
    wk = wk[wk.stops >= 1000]
    ax.plot(wk.service_date, 100 * wk.observed, marker="o", ms=4, color=style.SERIES[0], label="observed")
    ax.plot(wk.service_date, 100 * wk.predicted, marker="o", ms=4, color=style.SERIES[1],
            label="XGBoost S+W+E predicted")
    ax.axvline(pd.Timestamp("2020-03-16"), color=style.TEXT2, lw=0.8, ls="--")
    ax.text(pd.Timestamp("2020-03-17"), 2, "NJ shutdown\nbegins", fontsize=7, color=style.TEXT2)
    ax.set_ylim(0, max(40, 100 * wk[["observed", "predicted"]].max().max() + 5))
    ax.set_ylabel("% of stops 5+ min late (week)")
    ax.legend(loc="upper right", fontsize=7.5)
    ax.tick_params(axis="x", rotation=30)
    ax.set_title("Pandemic stress test: weekly calibration")
    fig.tight_layout()
    fig.savefig(F / "fig13_calibration_stress.png")
    plt.close(fig)


def fig14_subgroups():
    s = pd.read_csv(T / "robustness_subgroups.csv")
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.8), gridspec_kw={"width_ratios": [1, 1]})
    ax = axes[0]
    w = s[s.group.str.startswith("Weather") | (s.group == "All test stops")].copy()
    w["label"] = w.group.str.replace("Weather: ", "") + " (" + (w.stops / 1000).round(0).astype(int).astype(str) + "k)"
    w = w.iloc[::-1]
    y = np.arange(len(w))
    ax.axvspan(-0.01, 0.01, color=style.GRID, lw=0)
    ax.axvline(0, color=style.TEXT2, lw=0.8)
    ax.errorbar(w.delta_auc_weather_xgb, y, xerr=[w.delta_auc_weather_xgb - w.delta_ci_low,
                                                  w.delta_ci_high - w.delta_auc_weather_xgb],
                fmt="o", ms=5, color=style.SERIES[1], elinewidth=1.4, capsize=0)
    ax.set_yticks(y, w.label)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("XGBoost AUC gain from weather (S+W minus S)\nwithin each subset, 95% day-bootstrap")
    ax.set_title("Does weather help when the weather is bad?")
    ax = axes[1]
    l = s[s.group.str.startswith("Line:")].copy()
    l["name"] = l.group.str.replace("Line: ", "")
    l = l.sort_values("auc_xgb_SWE")
    y = np.arange(len(l))
    ax.errorbar(l.auc_xgb_SWE, y, xerr=[l.auc_xgb_SWE - l.ci_low, l.ci_high - l.auc_xgb_SWE], fmt="o", ms=5,
                color=style.SERIES[1], elinewidth=1.4, capsize=0, label="XGBoost S+W+E")
    ax.plot(l.auc_baseline, y, "o", ms=5, mfc="white", color=style.TEXT2, label="baseline")
    ax.set_yticks(y, l.name)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Test ROC AUC within the line")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), ncol=2, fontsize=7.5)
    ax.set_title("Accuracy by line")
    fig.tight_layout()
    fig.savefig(F / "fig14_subgroups.png")
    plt.close(fig)


def main():
    style.apply()
    for fn in (fig10_model_comparison, fig11_strategies_curve, fig12_shap, fig13_calibration_stress, fig14_subgroups):
        try:
            fn()
            print(f"  {fn.__name__}: ok")
        except FileNotFoundError as e:
            print(f"  {fn.__name__}: skipped, missing {e.filename}")


if __name__ == "__main__":
    main()
