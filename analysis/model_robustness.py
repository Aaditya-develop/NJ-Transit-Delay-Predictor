"""Error analysis and robustness checks for the classification models.

Needs the predictions saved by `python -m analysis.model_experiments main`.

    python -m analysis.model_robustness

  1. AUC by line, time of day, weather condition and event status (with day-bootstrap intervals)
  2. Does weather help when the weather is bad? S vs S+W on adverse-weather stops only
  3. Calibration (reliability curve, Brier, ECE) and confusion matrix at the chosen threshold
  4. Worst-predicted test days, joined to that day's weather, games and worst line
  5. A stricter target: 10+ minutes late
  6. Pandemic stress test (March to May 18 2020): discrimination and calibration drift
  7. Sensitivity: without the Atlantic City Line, without estimated (final-stop) rows
  8. Temperature shift: late rate by temperature in training vs test months, and what S and S+W predict
"""
import json

import numpy as np
import pandas as pd

import config
from analysis import models as M
from analysis.features import STAGES, TARGET, category_levels, load_features
from etl.db import connect, query_df

OUT = config.TABLES
PROC = config.ROOT / "data" / "processed"
N_BOOT = 300
MAIN = "XGBoost|S+W+E"
WEATHER_SUBSETS = {"Snow": "snow_flag", "Freezing rain / sleet": "freezing_rain_flag",
                   "Heavy precipitation": "heavy_precip_flag", "Rain": "rain_flag",
                   "High wind": "wind_flag", "Cold": "cold_flag", "Heat": "heat_flag"}
def rnd(df, n):
    """Round float columns only (dates stay untouched)."""
    return df.apply(lambda c: c.round(n) if c.dtype.kind == "f" else c)


ADVERSE = ["snow_flag", "freezing_rain_flag", "heavy_precip_flag", "rain_flag", "wind_flag", "cold_flag"]


def load():
    df = load_features()
    parts = {k: df[df.split == k].reset_index(drop=True) for k in ("train", "valid", "test", "stress")}
    preds = {k: pd.read_parquet(PROC / f"predictions_{k}.parquet") for k in ("valid", "test", "stress")}
    for k in preds:
        preds[k].columns = [c.replace("_", " ") for c in preds[k].columns]
        assert len(preds[k]) == len(parts[k]), f"prediction rows do not match the {k} split; rerun main"
    lines = query_df(connect(), "SELECT line_id, line_name FROM njt.lines").set_index("line_id").line_name
    return df, parts, preds, lines


def time_band(df):
    wk = df.is_weekend == 1
    h = df.hour
    return np.select([wk, h.between(6, 9), h.between(10, 15), h.between(16, 19)],
                     ["Weekend", "AM peak (6-9)", "Midday (10-15)", "PM peak (16-19)"], "Evening / night")


def subgroups(te, P, lines):
    boot = M.DayBootstrap(te.service_date, n=N_BOOT)
    y = te[TARGET].to_numpy()
    any_adverse = te[ADVERSE].fillna(0).max(axis=1).to_numpy() >= 1
    groups = {"All test stops": np.ones(len(te), bool)}
    for lid, name in lines.items():
        groups[f"Line: {name}"] = (te.line_id == lid).to_numpy()
    band = time_band(te)
    for b in ["AM peak (6-9)", "Midday (10-15)", "PM peak (16-19)", "Evening / night", "Weekend"]:
        groups[f"Time: {b}"] = band == b
    groups["Weather: no adverse condition"] = ~any_adverse
    groups["Weather: any adverse condition"] = any_adverse
    for label, f in WEATHER_SUBSETS.items():
        groups[f"Weather: {label}"] = te[f].fillna(0).to_numpy() >= 1
    groups["Event at the stop's station"] = te.event_at_station.to_numpy() == 1
    groups["Estimated time (final stops)"] = te.is_estimated.to_numpy() == 1
    groups["Observed departure (not final)"] = te.is_estimated.to_numpy() == 0
    rows = []
    for name, mask in groups.items():
        if mask.sum() < 500 or y[mask].min() == y[mask].max():
            continue
        b = boot.subset(mask)
        auc, lo, hi = b.auc_ci(y[mask], P[MAIN].to_numpy()[mask])
        d, dlo, dhi = b.delta_auc(y[mask], P["XGBoost|S"].to_numpy()[mask], P["XGBoost|S+W"].to_numpy()[mask])
        rows.append({"group": name, "stops": int(mask.sum()), "days": int(len(np.unique(te.service_date[mask]))),
                     "late_rate": y[mask].mean(), "mean_predicted": P[MAIN].to_numpy()[mask].mean(),
                     "auc_xgb_SWE": auc, "ci_low": lo, "ci_high": hi,
                     "auc_baseline": M.roc_auc_score(y[mask], P["Baseline|-"].to_numpy()[mask]),
                     "delta_auc_weather_xgb": d, "delta_ci_low": dlo, "delta_ci_high": dhi})
    res = pd.DataFrame(rows)
    res.round(4).to_csv(OUT / "robustness_subgroups.csv", index=False)
    return res


def calibration(te, P):
    y = te[TARGET].to_numpy()
    rows = []
    for key in ["Baseline|-", "Logistic regression|S+W+E", "Random forest|S+W+E", "XGBoost|S+W+E", "XGBoost|S+W+E+L"]:
        p = P[key].to_numpy()
        order = np.argsort(p)
        for i, chunk in enumerate(np.array_split(order, 10)):
            rows.append({"model": key, "bin": i + 1, "mean_predicted": p[chunk].mean(), "observed": y[chunk].mean()})
    pd.DataFrame(rows).round(4).to_csv(OUT / "calibration_test.csv", index=False)


def confusion(te, P, comp):
    y = te[TARGET].to_numpy()
    rows = []
    for key in ["XGBoost|S+W+E", "XGBoost|S+W+E+L"]:
        model, stage = key.split("|")
        thr = comp[(comp.model == model) & (comp.stage == stage)].threshold.iloc[0]
        yhat = P[key].to_numpy() >= thr
        rows.append({"model": key, "threshold": thr, "true_pos": int((yhat & (y == 1)).sum()),
                     "false_pos": int((yhat & (y == 0)).sum()), "false_neg": int((~yhat & (y == 1)).sum()),
                     "true_neg": int((~yhat & (y == 0)).sum())})
    pd.DataFrame(rows).to_csv(OUT / "confusion_test.csv", index=False)


def worst_days(te, P):
    d = te[["service_date", TARGET]].copy()
    d["p"] = P[MAIN].to_numpy()
    day = d.groupby("service_date").agg(stops=(TARGET, "size"), observed=(TARGET, "mean"), predicted=("p", "mean"))
    day["error_pts"] = 100 * (day.observed - day.predicted)
    day = day.reset_index()
    ctx = query_df(connect(), """SELECT service_date, prcp_day_mm, snow_hours, ice_hours, wspd_max_kmh, tmin_c,
                                        n_games, cancelled_stops
                                 FROM njt.daily_line_summary WHERE is_system""")
    ctx["service_date"] = pd.to_datetime(ctx.service_date)
    day = day.merge(ctx, on="service_date", how="left")
    day["abs_error"] = day.error_pts.abs()
    rnd(day.sort_values("abs_error", ascending=False), 3).to_csv(OUT / "test_days_error.csv", index=False)
    top = day.nlargest(10, "abs_error")
    return day, top


def weather_days_summary(day):
    """Are the model's daily errors bigger on bad-weather days?"""
    day = day.copy()
    day["weather_day"] = (day.snow_hours.fillna(0) >= 2) | (day.prcp_day_mm.astype(float).fillna(0) >= 10)
    s = day.groupby("weather_day").agg(days=("abs_error", "size"), mean_abs_error_pts=("abs_error", "mean"),
                                       mean_signed_error_pts=("error_pts", "mean"))
    s.round(3).to_csv(OUT / "test_days_error_by_weather.csv")
    return s


def late10(parts, levels):
    """Same pipeline with the stricter target (10+ minutes late)."""
    xgb_p = json.loads((OUT / "model_tuning_best.json").read_text())["xgb"] if (OUT / "model_tuning_best.json").exists() else {}
    tr = parts["train"].sample(n=1_500_000, random_state=210)
    va, te = parts["valid"], parts["test"]
    boot = M.DayBootstrap(te.service_date, n=N_BOOT)
    y = te.is_late10.to_numpy()
    rows, preds = [], {}
    p_base = M.baseline_predict(parts["train"], te, target="is_late10")
    rows.append({"model": "Baseline", "stage": "-", "test_auc": M.roc_auc_score(y, p_base),
                 "test_pr_auc": M.average_precision_score(y, p_base)})
    for stage in ("S", "S+W", "S+W+E"):
        feats = STAGES[stage]
        m = M.fit_xgb(tr, feats, levels, valid=va, target="is_late10", **xgb_p)
        preds[stage] = M.predict(m, te, feats, levels)
        rows.append({"model": "XGBoost", "stage": stage, "test_auc": M.roc_auc_score(y, preds[stage]),
                     "test_pr_auc": M.average_precision_score(y, preds[stage]), "trees": M.n_trees(m)})
        print(f"  late10 {stage}: AUC {rows[-1]['test_auc']:.4f}", flush=True)
    d, lo, hi = boot.delta_auc(y, preds["S"], preds["S+W"])
    rows.append({"model": "XGBoost", "stage": "S+W minus S", "test_auc": d, "ci_low": lo, "ci_high": hi})
    adverse = te[ADVERSE].fillna(0).max(axis=1).to_numpy() >= 1
    b = boot.subset(adverse)
    d, lo, hi = b.delta_auc(y[adverse], preds["S"][adverse], preds["S+W"][adverse])
    rows.append({"model": "XGBoost", "stage": "S+W minus S, adverse-weather stops", "test_auc": d,
                 "ci_low": lo, "ci_high": hi})
    res = pd.DataFrame(rows)
    res["base_rate"] = y.mean()
    res.round(4).to_csv(OUT / "late10_results.csv", index=False)
    return res


def stress(st, Ps, comp):
    y = st[TARGET].to_numpy()
    rows = []
    cutoff = pd.Timestamp("2020-03-16")     # NJ stay-at-home measures and reduced schedules began mid-March
    periods = {"Mar 1-15 2020 (before shutdown)": st.service_date < cutoff,
               "Mar 16 - May 18 2020 (shutdown)": st.service_date >= cutoff,
               "All stress months": np.ones(len(st), bool)}
    for key in ["Baseline|-", "Logistic regression|S+W+E", "Random forest|S+W+E", "XGBoost|S+W+E", "XGBoost|S+W+E+L"]:
        p = Ps[key].to_numpy()
        for name, mask in periods.items():
            mask = np.asarray(mask)
            rows.append({"model": key, "period": name, "stops": int(mask.sum()), "observed_late": y[mask].mean(),
                         "mean_predicted": p[mask].mean(), "auc": M.roc_auc_score(y[mask], p[mask]),
                         "brier": M.brier_score_loss(y[mask], p[mask])})
    pd.DataFrame(rows).round(4).to_csv(OUT / "stress_test.csv", index=False)
    by_week = st[["service_date", TARGET]].copy()
    by_week["p"] = Ps[MAIN].to_numpy()
    w = by_week.groupby(pd.Grouper(key="service_date", freq="W-SUN")).agg(observed=(TARGET, "mean"),
                                                                          predicted=("p", "mean"),
                                                                          stops=(TARGET, "size")).reset_index()
    rnd(w, 4).to_csv(OUT / "stress_weekly.csv", index=False)


def sensitivity(te, P, lines):
    y = te[TARGET].to_numpy()
    acl = lines[lines == "Atlantic City Line"].index[0]
    masks = {"All test stops": np.ones(len(te), bool),
             "Without Atlantic City Line": (te.line_id != acl).to_numpy(),
             "Without estimated rows (final stops)": (te.is_estimated == 0).to_numpy(),
             "Without first stop of each trip (no previous-stop delay)": te.prev_delay.notna().to_numpy()}
    rows = []
    for name, mask in masks.items():
        for key in P.columns:
            rows.append({"subset": name, "model": key, "stops": int(mask.sum()),
                         "auc": M.roc_auc_score(y[mask], P[key].to_numpy()[mask])})
    res = pd.DataFrame(rows).pivot(index="model", columns="subset", values="auc")
    res.round(4).to_csv(OUT / "sensitivity_subsets.csv")
    return res


def temperature_shift(parts, P):
    """Why raw weather hurts: the late rate at a given temperature differs between training and test
    months (training winters overlap the late-2018 service crisis), and the S+W model carries the
    training relationship into the test winter."""
    bins = [-20, -5, 0, 5, 10, 15, 20, 25, 40]
    te = parts["test"][["temp_c", TARGET]].copy()
    te["bin"] = pd.cut(te.temp_c, bins)
    te["pS"], te["pSW"] = P["XGBoost|S"].to_numpy(), P["XGBoost|S+W"].to_numpy()
    tr = parts["train"][["temp_c", TARGET]].copy()
    tr["bin"] = pd.cut(tr.temp_c, bins)
    out = te.groupby("bin", observed=True).agg(test_stops=(TARGET, "size"), test_observed=(TARGET, "mean"),
                                               predicted_S=("pS", "mean"), predicted_SW=("pSW", "mean"))
    out["train_observed"] = tr.groupby("bin", observed=True)[TARGET].mean()
    out["train_stops"] = tr.groupby("bin", observed=True).size()
    out.round(4).to_csv(OUT / "temperature_shift_diagnostic.csv")
    return out


def main():
    df, parts, preds, lines = load()
    levels = category_levels(df)
    comp = pd.read_csv(OUT / "model_comparison_test.csv")
    te, P = parts["test"], preds["test"]
    print(subgroups(te, P, lines).round(3).to_string(), flush=True)
    calibration(te, P)
    confusion(te, P, comp)
    day, top = worst_days(te, P)
    print(rnd(top, 2).to_string(), flush=True)
    print(weather_days_summary(day), flush=True)
    stress(parts["stress"], preds["stress"], comp)
    print(sensitivity(te, P, lines).round(4).to_string(), flush=True)
    print(temperature_shift(parts, P).round(3).to_string(), flush=True)
    print(late10(parts, levels).to_string(), flush=True)


if __name__ == "__main__":
    main()
