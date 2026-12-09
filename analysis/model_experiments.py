"""Final classification experiments: will a stop be 5+ minutes late?

    python -m analysis.model_experiments            # everything, in order (about 1.5 h on 2 cores)
    python -m analysis.model_experiments tune main  # or chosen parts: tune main strategies seasonal curve shap

Parts (each writes its own tables to reports/tables/, so they can be rerun separately):
  tune        small validation grid for XGBoost, random forest and logistic regression
  main        baseline + LR + RF + XGBoost on the 4 feature stages (S, S+W, S+W+E, S+W+E+L),
              test metrics, paired day-block bootstrap for every gain; saves models and predictions
  strategies  how to encode weather and events (6 feature sets x 3 training samples)
  seasonal    refit on train+valid months (so the most recent summer and fall are seen) and
              re-test S vs S+W over 3 training samples
  curve       learning curve: XGBoost S+W+E with 250k rows up to the full training set
  shap        TreeSHAP attributions for the S+W+E and S+W+E+L XGBoost models
  boot        (re)compute the bootstrap tables from the saved test predictions (run by main)

Rules: split by service date (train 2018-03..2019-06, valid 2019-07..10, test 2019-11..2020-02);
hyperparameters, early stopping and the decision threshold use validation months only;
the test months are scored once per model.
"""
import json
import sys
import time

import numpy as np
import pandas as pd
import xgboost as xgb

import config
from analysis import models as M
from analysis.features import (EVENTS, LIVE, SCHEDULE, SEED, STAGES, TARGET, WEATHER,
                               WEATHER_STRATEGIES, category_levels, load_features, to_tree_matrix)

N_TRAIN = 1_500_000        # shared training sample for the main comparison (42% of training stops)
N_SMALL = 500_000          # per-run sample for the repeated strategy experiments
SEEDS = [210, 211, 212]
N_BOOT = 500
OUT = config.TABLES
PROC = config.ROOT / "data" / "processed"
MODELS_DIR = PROC / "models"
TUNED = OUT / "model_tuning_best.json"

EVENT_STRATEGIES = {
    "S + event at the stop's station": SCHEDULE + ["event_at_station"],
    "S + events anywhere (count, league)": SCHEDULE + ["events_any_venue", "nfl_window", "nhl_window", "nba_window"],
}
FEATURE_GROUP = {**{f: "Schedule" for f in SCHEDULE}, **{f: "Weather" for f in WEATHER},
                 **{f: "Events" for f in EVENTS}, **{f: "Previous-stop delay" for f in LIVE}}


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def data():
    df = load_features()
    levels = category_levels(df)
    parts = {k: df[df.split == k] for k in ("train", "valid", "test", "stress")}
    return df, levels, parts


def tuned_params():
    if TUNED.exists():
        best = json.loads(TUNED.read_text())
        return best["xgb"], best["rf"], best["lr_C"]
    return {}, {}, M.LR_C


# ---------------------------------------------------------------------------------------------
def tune(parts, levels):
    """Validation-only grid on a 500k-row training sample with the S+W+E features."""
    tr = parts["train"].sample(n=N_SMALL, random_state=SEED)
    va = parts["valid"]
    feats = STAGES["S+W+E"]
    rows = []
    for depth in (6, 8, 10):
        for mcw in (50, 300):
            t = time.time()
            m = M.fit_xgb(tr, feats, levels, valid=va, learning_rate=0.1, max_depth=depth, min_child_weight=mcw)
            auc = m.best_score
            rows.append({"model": "XGBoost", "params": json.dumps({"max_depth": depth, "min_child_weight": mcw}),
                         "valid_auc": auc, "trees": M.n_trees(m), "seconds": time.time() - t})
            log(f"  xgb depth={depth} mcw={mcw}: valid AUC {auc:.4f} ({M.n_trees(m)} trees)")
    for leaf in (30, 100, 300):
        for mf in ("sqrt", 0.5):
            t = time.time()
            m = M.fit_rf(tr, feats, n_estimators=60, min_samples_leaf=leaf, max_features=mf)
            auc = M.roc_auc_score(va[TARGET], M.predict(m, va, feats))
            rows.append({"model": "Random forest", "params": json.dumps({"min_samples_leaf": leaf, "max_features": mf}),
                         "valid_auc": auc, "trees": 60, "seconds": time.time() - t})
            log(f"  rf leaf={leaf} max_features={mf}: valid AUC {auc:.4f}")
    for C in (0.01, 0.1, 1.0, 10.0):
        t = time.time()
        m = M.fit_lr(tr, feats, C=C)
        auc = M.roc_auc_score(va[TARGET], M.predict(m, va, feats))
        rows.append({"model": "Logistic regression", "params": json.dumps({"C": C}),
                     "valid_auc": auc, "trees": None, "seconds": time.time() - t})
        log(f"  lr C={C}: valid AUC {auc:.4f}")
    res = pd.DataFrame(rows)
    res.round(4).to_csv(OUT / "model_tuning.csv", index=False)
    best = {m: json.loads(g.sort_values("valid_auc").iloc[-1].params) for m, g in res.groupby("model")}
    TUNED.write_text(json.dumps({"xgb": best["XGBoost"], "rf": best["Random forest"],
                                 "lr_C": best["Logistic regression"]["C"]}, indent=2))
    log(f"best: {TUNED.read_text()}")


# ---------------------------------------------------------------------------------------------
def main_comparison(parts, levels):
    xgb_p, rf_p, C = tuned_params()
    tr = parts["train"].sample(n=N_TRAIN, random_state=SEED)
    va, te, st = parts["valid"], parts["test"], parts["stress"]
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    preds = {"valid": {}, "test": {}, "stress": {}}
    rows = []

    def record(name, stage, p_va, p_te, p_st, extra=None):
        key = f"{name}|{stage}"
        preds["valid"][key], preds["test"][key], preds["stress"][key] = p_va, p_te, p_st
        r = {"model": name, "stage": stage, **M.classification_metrics(va[TARGET], p_va, te[TARGET], p_te),
             "stress_auc": M.roc_auc_score(st[TARGET], p_st), **(extra or {})}
        rows.append(r)
        log(f"  {name:20s} {stage:8s} valid {r['valid_auc']:.4f}  test {r['roc_auc']:.4f}  "
            f"PR {r['pr_auc']:.4f}  F1 {r['f1']:.4f}")

    full_train = parts["train"]
    record("Baseline", "-", *(M.baseline_predict(full_train, d) for d in (va, te, st)))
    for stage, feats in STAGES.items():
        t = time.time()
        m = M.fit_lr(tr, feats, C=C)
        record("Logistic regression", stage, *(M.predict(m, d, feats) for d in (va, te, st)))
        m = M.fit_rf(tr, feats, **{**rf_p, "n_estimators": M.RF_PARAMS["n_estimators"]})
        record("Random forest", stage, *(M.predict(m, d, feats) for d in (va, te, st)))
        m = M.fit_xgb(tr, feats, levels, valid=va, **xgb_p)
        record("XGBoost", stage, *(M.predict(m, d, feats, levels) for d in (va, te, st)), {"trees": M.n_trees(m)})
        m.save_model(MODELS_DIR / f"xgb_{stage.replace('+', '_')}.json")
        log(f"stage {stage} done in {time.time() - t:.0f}s")

    res = pd.DataFrame(rows)
    res.round(4).to_csv(OUT / "model_comparison_test.csv", index=False)
    for split in preds:                                  # for robustness / error analysis
        frame = pd.DataFrame({k.replace(" ", "_"): v.astype("float32") for k, v in preds[split].items()})
        frame.to_parquet(PROC / f"predictions_{split}.parquet", index=False)

    boot_n_days = bootstrap_tables(parts)
    json.dump({"rows": {k: int(len(v)) for k, v in parts.items()}, "train_sample": N_TRAIN,
               "test_late5_rate": float(te[TARGET].mean()), "valid_late5_rate": float(va[TARGET].mean()),
               "stress_late5_rate": float(st[TARGET].mean()), "bootstrap_replicates": N_BOOT,
               "test_days": boot_n_days, "xgb_params": {**M.XGB_PARAMS, **xgb_p},
               "rf_params": {**M.RF_PARAMS, **rf_p}, "lr_C": C},
              open(OUT / "model_run_info.json", "w"), indent=2, default=str)
    log(res.round(4).to_string())


def bootstrap_tables(parts, levels=None):
    """Paired day-block bootstrap on the test months, from the saved test predictions."""
    te = parts["test"]
    P = pd.read_parquet(PROC / "predictions_test.parquet")
    P.columns = [c.replace("_", " ") for c in P.columns]
    assert len(P) == len(te), "saved predictions do not match the test split; rerun main"
    boot = M.DayBootstrap(te.service_date, n=N_BOOT)
    y = te[TARGET].to_numpy()
    P = {k: P[k].to_numpy() for k in P.columns}
    cache = {}

    def samples(key):
        if key not in cache:
            cache[key] = boot.auc_samples(y, P[key])
        return cache[key]

    comps = []
    for name in ("Logistic regression", "Random forest", "XGBoost"):
        for a, b, label in [("S", "S+W", "add weather"), ("S+W", "S+W+E", "add events"),
                            ("S", "S+W+E", "weather + events"), ("S+W+E", "S+W+E+L", "add previous-stop delay")]:
            comps.append((f"{name}|{a}", f"{name}|{b}", name, label))
    for stage in ("S", "S+W+E"):
        comps += [(f"Logistic regression|{stage}", f"XGBoost|{stage}", f"XGBoost vs LR ({stage})", "model choice"),
                  (f"Random forest|{stage}", f"XGBoost|{stage}", f"XGBoost vs RF ({stage})", "model choice"),
                  ("Baseline|-", f"XGBoost|{stage}", f"XGBoost ({stage}) vs baseline", "model choice")]
    out = []
    for ka, kb, who, label in comps:
        (pa, sa), (pb, sb) = samples(ka), samples(kb)
        d = sb - sa
        lo, hi = float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))
        out.append({"model": who, "comparison": label, "from": ka.split("|")[1], "to": kb.split("|")[1],
                    "delta_auc": pb - pa, "ci_low": lo, "ci_high": hi,
                    "verdict": "gain" if lo > 0 else ("loss" if hi < 0 else "no clear change"),
                    "meaningful_gain_0.01": (pb - pa) >= 0.01 and lo > 0})
    pd.DataFrame(out).round(4).to_csv(OUT / "model_bootstrap_test.csv", index=False)
    ci = []
    for k in P:
        point, sm = samples(k)
        ci.append({"model": k.split("|")[0], "stage": k.split("|")[1], "auc": point,
                   "ci_low": np.percentile(sm, 2.5), "ci_high": np.percentile(sm, 97.5)})
    pd.DataFrame(ci).round(4).to_csv(OUT / "model_auc_ci_test.csv", index=False)
    info = OUT / "model_run_info.json"
    if info.exists():
        meta = json.loads(info.read_text())
        meta["test_days"] = int(boot.n_days)
        info.write_text(json.dumps(meta, indent=2))
    log(f"bootstrap over {boot.n_days} test days, {N_BOOT} replicates")
    return int(boot.n_days)


# ---------------------------------------------------------------------------------------------
def strategies(parts, levels):
    """Same schedule base, different weather / event encodings; 3 independent training samples each."""
    xgb_p, _, C = tuned_params()
    va, te = parts["valid"], parts["test"]
    sets = {"S (schedule only)": SCHEDULE, **WEATHER_STRATEGIES, **EVENT_STRATEGIES,
            "S + all weather + all events (S+W+E)": STAGES["S+W+E"]}
    rows = []
    for seed in SEEDS:
        tr = parts["train"].sample(n=N_SMALL, random_state=seed)
        for name, feats in sets.items():
            m = M.fit_xgb(tr, feats, levels, valid=va, seed=seed, **xgb_p)
            p_va, p_te = M.predict(m, va, feats, levels), M.predict(m, te, feats, levels)
            rows.append({"model": "XGBoost", "features": name, "seed": seed, "n_features": len(feats),
                         "valid_auc": M.roc_auc_score(va[TARGET], p_va), "test_auc": M.roc_auc_score(te[TARGET], p_te),
                         "test_pr_auc": M.average_precision_score(te[TARGET], p_te), "trees": M.n_trees(m)})
            m = M.fit_lr(tr, feats, C=C)
            p_va, p_te = M.predict(m, va, feats), M.predict(m, te, feats)
            rows.append({"model": "Logistic regression", "features": name, "seed": seed, "n_features": len(feats),
                         "valid_auc": M.roc_auc_score(va[TARGET], p_va), "test_auc": M.roc_auc_score(te[TARGET], p_te),
                         "test_pr_auc": M.average_precision_score(te[TARGET], p_te)})
            log(f"  seed {seed} {name:40s} XGB test {rows[-2]['test_auc']:.4f}  LR test {rows[-1]['test_auc']:.4f}")
    raw = pd.DataFrame(rows)
    raw.round(5).to_csv(OUT / "feature_strategies_runs.csv", index=False)
    summ = (raw.groupby(["model", "features"], sort=False)
               .agg(n_features=("n_features", "first"), valid_auc=("valid_auc", "mean"),
                    test_auc=("test_auc", "mean"), test_auc_sd=("test_auc", "std"),
                    test_pr_auc=("test_pr_auc", "mean")).reset_index())
    base = summ[summ.features == "S (schedule only)"].set_index("model").test_auc
    summ["delta_vs_S"] = summ.test_auc - summ.model.map(base)
    # paired by seed: same training sample with and without the extra features
    paired = raw.merge(raw[raw.features == "S (schedule only)"][["model", "seed", "test_auc"]],
                       on=["model", "seed"], suffixes=("", "_S"))
    paired["d"] = paired.test_auc - paired.test_auc_S
    summ = summ.merge(paired.groupby(["model", "features"]).d.agg(delta_min="min", delta_max="max").reset_index(),
                      on=["model", "features"])
    summ.round(4).to_csv(OUT / "feature_strategies_summary.csv", index=False)
    log(summ.round(4).to_string())


# ---------------------------------------------------------------------------------------------
def seasonal(parts, levels):
    """The validation months (Jul-Oct 2019) are never trained on in the main setup. Here the model
    is refit on train+valid with a fixed number of trees and tested on the same Nov-Feb months."""
    xgb_p, _, _ = tuned_params()
    trv = pd.concat([parts["train"], parts["valid"]])
    te = parts["test"]
    main = pd.read_csv(OUT / "model_comparison_test.csv")
    trees = main[main.model == "XGBoost"].set_index("stage").trees
    rows = []
    for seed in SEEDS:
        tr = trv.sample(n=N_TRAIN, random_state=seed)
        for stage in ("S", "S+W"):
            feats = STAGES[stage]
            m = M.fit_xgb(tr, feats, levels, n_estimators=int(trees[stage]), seed=seed, **xgb_p)
            p = M.predict(m, te, feats, levels)
            rows.append({"setup": "train+valid refit", "stage": stage, "seed": seed, "trees": int(trees[stage]),
                         "test_auc": M.roc_auc_score(te[TARGET], p), "test_pr_auc": M.average_precision_score(te[TARGET], p)})
            log(f"  seed {seed} {stage}: test AUC {rows[-1]['test_auc']:.4f}")
    res = pd.DataFrame(rows)
    res.round(5).to_csv(OUT / "seasonal_refit_runs.csv", index=False)
    w = res.pivot(index="seed", columns="stage", values="test_auc")
    summ = {"mean_auc_S": w["S"].mean(), "mean_auc_SW": w["S+W"].mean(),
            "mean_delta": (w["S+W"] - w["S"]).mean(), "min_delta": (w["S+W"] - w["S"]).min(),
            "max_delta": (w["S+W"] - w["S"]).max()}
    pd.Series(summ).round(4).to_csv(OUT / "seasonal_refit_summary.csv", header=["value"])
    log(summ)


# ---------------------------------------------------------------------------------------------
def curve(parts, levels):
    xgb_p, _, _ = tuned_params()
    va, te = parts["valid"], parts["test"]
    feats = STAGES["S+W+E"]
    rows = []
    for n in (250_000, 500_000, 1_000_000, N_TRAIN, len(parts["train"])):
        t = time.time()
        tr = parts["train"].sample(n=n, random_state=SEED) if n < len(parts["train"]) else parts["train"]
        m = M.fit_xgb(tr, feats, levels, valid=va, **xgb_p)
        p = M.predict(m, te, feats, levels)
        rows.append({"train_rows": n, "valid_auc": m.best_score, "test_auc": M.roc_auc_score(te[TARGET], p),
                     "trees": M.n_trees(m), "fit_seconds": round(time.time() - t)})
        log(f"  n={n:,}: test AUC {rows[-1]['test_auc']:.4f} ({rows[-1]['fit_seconds']}s)")
    pd.DataFrame(rows).round(4).to_csv(OUT / "learning_curve.csv", index=False)


# ---------------------------------------------------------------------------------------------
def shap(parts, levels):
    te = parts["test"]
    sample = te.sample(n=30_000, random_state=SEED)
    for stage in ("S+W+E", "S+W+E+L"):
        feats = STAGES[stage]
        booster = xgb.Booster()
        booster.load_model(MODELS_DIR / f"xgb_{stage.replace('+', '_')}.json")
        X = to_tree_matrix(sample, feats, levels)
        contrib = booster.predict(xgb.DMatrix(X, enable_categorical=True), pred_contribs=True)[:, :-1]
        tag = stage.replace("+", "_")
        mean_abs = pd.Series(np.abs(contrib).mean(axis=0), index=feats).sort_values(ascending=False)
        mean_abs.round(5).to_csv(OUT / f"shap_mean_abs_{tag}.csv", header=["mean_abs_shap"])
        share = mean_abs.groupby(mean_abs.index.map(FEATURE_GROUP)).sum()
        (share / share.sum()).round(4).to_csv(OUT / f"shap_share_by_group_{tag}.csv", header=["share"])
        # for 0/1 indicators: average push on the log-odds when the condition is on vs off
        flags = [f for f in feats if f in WEATHER[6:] or f in EVENTS]
        rows = []
        for f in flags:
            on = X[f].to_numpy() >= 1
            if on.sum() >= 30:
                j = feats.index(f)
                rows.append({"feature": f, "n_on": int(on.sum()), "mean_shap_on": contrib[on, j].mean(),
                             "mean_shap_off": contrib[~on, j].mean()})
        pd.DataFrame(rows).round(4).to_csv(OUT / f"shap_flags_{tag}.csv", index=False)
        log(f"  {stage}: {(share / share.sum()).round(3).to_dict()}")


PARTS = {"tune": tune, "main": main_comparison, "strategies": strategies, "seasonal": seasonal,
         "curve": curve, "shap": shap, "boot": bootstrap_tables}

if __name__ == "__main__":
    wanted = [a for a in sys.argv[1:] if a in PARTS] or list(PARTS)
    t0 = time.time()
    df, levels, parts = data()
    log(f"loaded {len(df):,} rows: " + ", ".join(f"{k} {len(v):,}" for k, v in parts.items()))
    for name in wanted:
        log(f"=== {name}")
        t = time.time()
        PARTS[name](parts, levels)
        log(f"=== {name} finished in {(time.time() - t) / 60:.1f} min")
    log(f"all done in {(time.time() - t0) / 60:.1f} min")
