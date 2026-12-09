"""Preliminary models: does weather or event information add anything once the
schedule (line, station, time) is known?

Target: stop is 5+ minutes late. Split by service date (never random):
  train 2018-03 .. 2019-06 | valid 2019-07 .. 2019-10 | test 2019-11 .. 2020-02
Feature stages (added one at a time, as in the proposal):
  S   schedule only   -> S+W weather -> S+W+E events -> S+W+E+L previous-stop delay (live)
Models: historical line x hour baseline, logistic regression, XGBoost.
Day-block bootstrap (resampling whole service days) gives 95% intervals for the AUC gains.

    python -m analysis.model_ablation
"""
import json
import time

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
import matplotlib.pyplot as plt

import config
from analysis import style
from etl.db import connect, copy_query_df

SEED = 210
N_TRAIN_XGB = 1_200_000     # sampled training rows (from ~3.4M) to keep runs a few minutes long
N_TRAIN_LR = 600_000
N_BOOT = 100

SCHEDULE_CAT = ["line_id", "station_id", "hour", "dow", "month"]
SCHEDULE_NUM = ["is_weekend", "is_holiday", "is_peak", "n_stops", "trip_progress", "minutes_into_trip",
                "toward_ny_hoboken", "stop_sequence"]
WEATHER = ["temp_c", "rhum_pct", "prcp_mm", "prcp_3h_mm", "prcp_24h_mm", "wspd_kmh", "wpgt_kmh",
           "snow_flag", "freezing_rain_flag", "rain_flag", "heavy_precip_flag", "heat_flag", "cold_flag", "wind_flag"]
EVENTS = ["event_at_station", "events_any_venue", "nfl_window", "nhl_window", "nba_window"]
LIVE = ["prev_delay"]
STAGES = {"S": [], "S+W": WEATHER, "S+W+E": WEATHER + EVENTS, "S+W+E+L": WEATHER + EVENTS + LIVE}


def load():
    cols = ["service_date", "stop_sequence"] + SCHEDULE_CAT + SCHEDULE_NUM[:-1] + WEATHER + EVENTS + LIVE + \
           ["is_late5", "delay_minutes"]
    cols = list(dict.fromkeys(cols))
    conn = connect()
    t = time.time()
    df = copy_query_df(conn, f"SELECT {', '.join(cols)} FROM njt.stop_features WHERE service_date < DATE '2020-06-01'")
    conn.close()
    print(f"  loaded {len(df):,} rows in {time.time() - t:.0f}s")
    df["service_date"] = pd.to_datetime(df.service_date)
    for c in df.columns:
        if c in ("service_date",):
            continue
        if df[c].dtype == bool:
            df[c] = df[c].astype("int8")
        elif df[c].dtype == object:          # boolean columns with NULLs (e.g. weather flags)
            df[c] = df[c].map({True: 1.0, False: 0.0}).astype("float32")
        elif df[c].dtype == "float64":
            df[c] = df[c].astype("float32")
    df["split"] = np.select(
        [df.service_date <= config.TRAIN_END, df.service_date <= config.VALID_END, df.service_date <= config.TEST_END],
        ["train", "valid", "test"], "stress")
    return df


def baseline(train, other):
    """Historical late rate by line x hour, from training months only."""
    rates = train.groupby(["line_id", "hour"]).is_late5.mean()
    line_rate = train.groupby("line_id").is_late5.mean()
    key = pd.MultiIndex.from_arrays([other.line_id, other.hour])
    p = rates.reindex(key).to_numpy()
    fallback = other.line_id.map(line_rate).fillna(train.is_late5.mean()).to_numpy()
    return np.where(np.isnan(p), fallback, p)


def fit_lr(train, valid, test, extra):
    num = SCHEDULE_NUM + extra
    pre = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=50), SCHEDULE_CAT),
        ("num", make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler()), num)])
    model = make_pipeline(pre, LogisticRegression(max_iter=300, C=1.0))
    model.fit(train[SCHEDULE_CAT + num], train.is_late5)
    return (model.predict_proba(valid[SCHEDULE_CAT + num])[:, 1],
            model.predict_proba(test[SCHEDULE_CAT + num])[:, 1], model)


def to_xgb(df, feats):
    X = df[feats].copy()
    for c in ["line_id", "station_id"]:
        X[c] = X[c].astype("category")
    return X


def fit_xgb(train, valid, test, extra):
    feats = SCHEDULE_CAT + SCHEDULE_NUM + extra
    cats = {c: sorted(pd.concat([train[c], valid[c], test[c]]).unique()) for c in ["line_id", "station_id"]}
    def prep(d):
        X = d[feats].copy()
        for c, levels in cats.items():
            X[c] = pd.Categorical(X[c], categories=levels)
        return X
    model = xgb.XGBClassifier(n_estimators=600, learning_rate=0.08, max_depth=8, subsample=0.8,
                              colsample_bytree=0.8, min_child_weight=50, tree_method="hist",
                              enable_categorical=True, max_cat_to_onehot=1, eval_metric="auc",
                              early_stopping_rounds=40, n_jobs=2, random_state=SEED)
    model.fit(prep(train), train.is_late5, eval_set=[(prep(valid), valid.is_late5)], verbose=False)
    return model.predict_proba(prep(valid))[:, 1], model.predict_proba(prep(test))[:, 1], (model, prep, feats)


def metrics(y_valid, p_valid, y_test, p_test):
    # threshold chosen on validation (best F1), then applied unchanged to test
    grid = np.quantile(p_valid, np.linspace(0.40, 0.98, 59))
    best = max(grid, key=lambda t: f1_score(y_valid, p_valid >= t))
    yhat = p_test >= best
    return {"roc_auc": roc_auc_score(y_test, p_test), "pr_auc": average_precision_score(y_test, p_test),
            "precision": precision_score(y_test, yhat), "recall": recall_score(y_test, yhat),
            "f1": f1_score(y_test, yhat), "threshold": float(best)}


def day_bootstrap(test, p_a, p_b, n=N_BOOT, seed=SEED):
    """AUC(b) - AUC(a), resampling whole service days with replacement."""
    rng = np.random.default_rng(seed)
    days = test.service_date.to_numpy()
    uniq = np.unique(days)
    idx_by_day = {d: np.flatnonzero(days == d) for d in uniq}
    y = test.is_late5.to_numpy()
    diffs = []
    for _ in range(n):
        pick = np.concatenate([idx_by_day[d] for d in rng.choice(uniq, size=len(uniq), replace=True)])
        diffs.append(roc_auc_score(y[pick], p_b[pick]) - roc_auc_score(y[pick], p_a[pick]))
    diffs = np.array(diffs)
    return float(roc_auc_score(y, p_b) - roc_auc_score(y, p_a)), float(np.percentile(diffs, 2.5)), \
        float(np.percentile(diffs, 97.5))


def main():
    style.apply()
    df = load()
    train_all = df[df.split == "train"]
    valid, test = df[df.split == "valid"], df[df.split == "test"]
    print({k: int(v) for k, v in df.split.value_counts().items()})
    tr_x = train_all.sample(n=min(N_TRAIN_XGB, len(train_all)), random_state=SEED)
    tr_l = train_all.sample(n=min(N_TRAIN_LR, len(train_all)), random_state=SEED + 1)

    results, preds = [], {}
    pb_v, pb_t = baseline(train_all, valid), baseline(train_all, test)
    results.append({"model": "Baseline (line x hour rate)", "stage": "-", **metrics(valid.is_late5, pb_v, test.is_late5, pb_t)})
    preds[("base", "-")] = pb_t

    for stage, extra in STAGES.items():
        t = time.time()
        pv, pt, _ = fit_lr(tr_l, valid, test, extra)
        results.append({"model": "Logistic regression", "stage": stage, **metrics(valid.is_late5, pv, test.is_late5, pt)})
        preds[("lr", stage)] = pt
        pv, pt, xg = fit_xgb(tr_x, valid, test, extra)
        results.append({"model": "XGBoost", "stage": stage, **metrics(valid.is_late5, pv, test.is_late5, pt),
                        "trees": int(xg[0].best_iteration) + 1})
        preds[("xgb", stage)] = pt
        print(f"  stage {stage}: done in {time.time() - t:.0f}s  "
              f"LR AUC={results[-2]['roc_auc']:.4f}  XGB AUC={results[-1]['roc_auc']:.4f}")
        if stage == "S+W+E":
            final_xgb = xg

    res = pd.DataFrame(results)
    res.round(4).to_csv(config.TABLES / "model_ablation_test.csv", index=False)
    print(res.round(4).to_string())

    # bootstrap the gains on the test months
    boots = []
    for m in ("lr", "xgb"):
        comps = [("S", "S+W", "add weather"), ("S+W", "S+W+E", "add events"), ("S", "S+W+E", "weather + events")]
        if m == "xgb":
            comps.append(("S+W+E", "S+W+E+L", "add previous-stop delay"))
        for a, b, label in comps:
            d, lo, hi = day_bootstrap(test, preds[(m, a)], preds[(m, b)])
            boots.append({"model": "Logistic regression" if m == "lr" else "XGBoost", "comparison": label,
                          "from": a, "to": b, "delta_auc": d, "ci_low": lo, "ci_high": hi,
                          "meets_0.01_rule": (d < 0.01) and (lo <= 0 <= hi)})
    bt = pd.DataFrame(boots)
    bt.round(4).to_csv(config.TABLES / "model_bootstrap_delta_auc.csv", index=False)
    print(bt.round(4).to_string())

    # SHAP values (XGBoost's built-in TreeSHAP) for the S+W+E model on a test sample
    model, prep, feats = final_xgb
    sample = test.sample(n=20000, random_state=SEED)
    contrib = model.get_booster().predict(xgb.DMatrix(prep(sample), enable_categorical=True), pred_contribs=True)
    shap_abs = pd.Series(np.abs(contrib[:, :-1]).mean(axis=0), index=feats).sort_values(ascending=False)
    shap_abs.round(5).to_csv(config.TABLES / "shap_mean_abs.csv", header=["mean_abs_shap"])
    group = {**{f: "Schedule" for f in SCHEDULE_CAT + SCHEDULE_NUM}, **{f: "Weather" for f in WEATHER},
             **{f: "Events" for f in EVENTS}}
    share = shap_abs.groupby(shap_abs.index.map(group)).sum()
    (share / share.sum()).round(4).to_csv(config.TABLES / "shap_share_by_group.csv", header=["share"])
    print((share / share.sum()).round(4))

    plot_figures()

    json.dump({"rows": {k: int(v) for k, v in df.split.value_counts().items()},
               "train_sample_xgb": len(tr_x), "train_sample_lr": len(tr_l),
               "test_late5_rate": float(test.is_late5.mean())},
              open(config.TABLES / "model_run_info.json", "w"), indent=2)


def plot_figures():
    """Figures 7 and 8, drawn from the saved result tables (no retraining needed)."""
    from matplotlib.patches import Patch
    style.apply()
    group = {**{f: "Schedule" for f in SCHEDULE_CAT + SCHEDULE_NUM}, **{f: "Weather" for f in WEATHER},
             **{f: "Events" for f in EVENTS}}
    color = {"Schedule": style.SERIES[0], "Weather": style.SERIES[1], "Events": style.SERIES[2]}
    shap_abs = pd.read_csv(config.TABLES / "shap_mean_abs.csv", index_col=0).iloc[:, 0]
    share = pd.read_csv(config.TABLES / "shap_share_by_group.csv", index_col=0).iloc[:, 0]
    top = shap_abs.head(15)[::-1]
    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    ax.barh(top.index, top.values, color=[color[group[f]] for f in top.index], height=0.65)
    ax.set_xlabel("Mean |SHAP| (log-odds), 20,000 test stops")
    ax.grid(axis="y", visible=False)
    ax.legend(handles=[Patch(color=color[k], label=f"{k} ({share[k]:.0%} of total)") for k in color],
              loc="lower right")
    ax.set_title("XGBoost leans on the schedule; weather gets 16% of attribution")
    fig.savefig(config.FIGURES / "fig7_shap_importance.png")
    plt.close(fig)

    res = pd.read_csv(config.TABLES / "model_ablation_test.csv")
    r = res[res.stage != "-"]
    fig, ax = plt.subplots(figsize=(6.4, 3.2))
    for i, (name, g) in enumerate(r.groupby("model", sort=False)):
        ax.plot(g.stage, g.roc_auc, marker="o", markersize=6, color=style.SERIES[i], label=name)
    base = res[res.stage == "-"].roc_auc.iloc[0]
    ax.axhline(base, color=style.TEXT2, ls="--", lw=0.8)
    ax.text(0, base + 0.006, f"baseline (line x hour) {base:.3f}", fontsize=7.5, color=style.TEXT2)
    ax.set_ylabel("Test ROC AUC (Nov 2019 to Feb 2020)")
    ax.set_xlabel("Features: S schedule, W weather, E events, L previous-stop delay")
    ax.legend(loc="upper left")
    ax.set_title("Only the previous stop's delay moves AUC")
    fig.savefig(config.FIGURES / "fig8_ablation_auc.png")
    plt.close(fig)


if __name__ == "__main__":
    main()
