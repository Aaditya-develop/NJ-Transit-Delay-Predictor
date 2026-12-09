"""Secondary task: predict the delay in minutes (regression) instead of late / not late.

    python -m analysis.model_regression

Models: baseline (median delay of the stop's line x hour in training months), ridge
regression (one-hot schedule features, scaled numeric features, alpha chosen on validation),
XGBoost with absolute-error loss (learning rate 0.2, early stopping on validation MAE).
Metrics on the test months: MAE, RMSE, MAE on stops that were 5+ minutes late, and the
paired day-bootstrap difference in MAE when weather is added.
"""
import json
import time

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

import config
from analysis import models as M
from analysis.features import SCHEDULE_CAT, STAGES, category_levels, load_features

OUT = config.TABLES
TARGET = "delay_minutes"
N_TRAIN = 1_000_000
N_TRAIN_RIDGE = 600_000


def baseline(train, other):
    med = train.groupby(["line_id", "hour"])[TARGET].median()
    key = pd.MultiIndex.from_arrays([other.line_id, other.hour])
    p = med.reindex(key).to_numpy()
    return np.where(np.isnan(p), train[TARGET].median(), p)


def fit_ridge(train, feats, alpha):
    cat = [f for f in feats if f in SCHEDULE_CAT]
    num = [f for f in feats if f not in SCHEDULE_CAT]
    pre = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=50), cat),
        ("num", make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler()), num)])
    return make_pipeline(pre, Ridge(alpha=alpha)).fit(train[feats], train[TARGET])


def scores(y, p, late):
    err = p - y
    return {"mae": np.abs(err).mean(), "rmse": np.sqrt((err ** 2).mean()), "mae_late_stops": np.abs(err[late]).mean(),
            "mean_error_late_stops": err[late].mean()}


def main():
    t0 = time.time()
    df = load_features()
    levels = category_levels(df)
    train = df[df.split == "train"]
    va, te = df[df.split == "valid"], df[df.split == "test"]
    tr = train.sample(n=N_TRAIN, random_state=210)
    tr_r = train.sample(n=N_TRAIN_RIDGE, random_state=211)
    y, late = te[TARGET].to_numpy(), te.is_late5.to_numpy() == 1
    xgb_p = {}
    best = OUT / "model_tuning_best.json"
    if best.exists():
        xgb_p = json.loads(best.read_text())["xgb"]

    rows, preds = [], {}
    p = baseline(train, te)
    preds["Baseline|-"] = p
    rows.append({"model": "Baseline (line x hour median)", "stage": "-", **scores(y, p, late)})
    p = np.full(len(te), train[TARGET].mean())
    rows.append({"model": "Constant (training mean)", "stage": "-", **scores(y, p, late)})
    for stage in ("S", "S+W", "S+W+E", "S+W+E+L"):
        feats = STAGES[stage]
        # ridge: alpha picked on validation MAE
        fits = {a: fit_ridge(tr_r, feats, a) for a in (1.0, 100.0)}
        a = min(fits, key=lambda k: np.abs(fits[k].predict(va[feats]) - va[TARGET]).mean())
        p = fits[a].predict(te[feats])
        preds[f"Ridge|{stage}"] = p
        rows.append({"model": "Ridge regression", "stage": stage, "alpha": a, **scores(y, p, late)})
        # absolute-error trees converge slowly, so a larger step (0.2) with at most 800 trees
        m = M.fit_xgb(tr, feats, levels, valid=va, target=TARGET, objective="reg:absoluteerror",
                      n_estimators=800, **{**xgb_p, "learning_rate": 0.2})
        p = M.predict(m, te, feats, levels)
        preds[f"XGBoost|{stage}"] = p
        rows.append({"model": "XGBoost (absolute error)", "stage": stage, "trees": M.n_trees(m), **scores(y, p, late)})
        print(f"  {stage}: ridge MAE {rows[-2]['mae']:.3f}  xgb MAE {rows[-1]['mae']:.3f}  "
              f"({time.time() - t0:.0f}s)", flush=True)
    res = pd.DataFrame(rows)
    res.round(4).to_csv(OUT / "regression_test.csv", index=False)

    boot = M.DayBootstrap(te.service_date, n=300)
    out = []
    for name in ("Ridge", "XGBoost"):
        for a, b in [("S", "S+W"), ("S+W", "S+W+E"), ("S+W+E", "S+W+E+L")]:
            d, lo, hi = boot.delta_mean(np.abs(preds[f"{name}|{a}"] - y), np.abs(preds[f"{name}|{b}"] - y))
            out.append({"model": name, "from": a, "to": b, "delta_mae": d, "ci_low": lo, "ci_high": hi})
    pd.DataFrame(out).round(4).to_csv(OUT / "regression_bootstrap.csv", index=False)
    print(res.round(3).to_string())
    print(pd.DataFrame(out).round(4).to_string())


if __name__ == "__main__":
    main()
