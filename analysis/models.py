"""Model builders and evaluation helpers shared by the modeling scripts.

Every model is trained on training months only. Hyperparameters and the decision
threshold are chosen on the validation months; the test months are touched once.
"""
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, brier_score_loss, f1_score, precision_score,
                             recall_score, roc_auc_score)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from analysis.features import CATEGORICAL, SCHEDULE_CAT, SEED, TARGET, to_tree_matrix

N_JOBS = 2

# chosen by the validation grid in model_experiments.tune() (see reports/tables/model_tuning.csv)
XGB_PARAMS = dict(learning_rate=0.08, max_depth=8, min_child_weight=50, subsample=0.8,
                  colsample_bytree=0.8, reg_lambda=1.0)
LR_C = 1.0
RF_PARAMS = dict(n_estimators=80, min_samples_leaf=100, max_features="sqrt", max_samples=0.25)


# ---- baseline -------------------------------------------------------------------
def baseline_predict(train, other, target=TARGET):
    """Historical late rate for the stop's line x hour (training months only)."""
    rates = train.groupby(["line_id", "hour"])[target].mean()
    line_rate = train.groupby("line_id")[target].mean()
    key = pd.MultiIndex.from_arrays([other.line_id, other.hour])
    p = rates.reindex(key).to_numpy()
    fallback = other.line_id.map(line_rate).fillna(train[target].mean()).to_numpy()
    return np.where(np.isnan(p), fallback, p).astype("float64")


# ---- logistic regression ------------------------------------------------------------
def fit_lr(train, feats, C=LR_C, target=TARGET):
    """One-hot line/station/hour/dow/month; median-impute + missing flags + scale the rest."""
    cat = [f for f in feats if f in SCHEDULE_CAT]
    num = [f for f in feats if f not in SCHEDULE_CAT]
    pre = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=50), cat),
        ("num", make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler()), num)])
    model = make_pipeline(pre, LogisticRegression(max_iter=400, C=C))
    model.fit(train[feats], train[target])
    return model


# ---- random forest ------------------------------------------------------------------
def rf_matrix(df, feats):
    X = df[feats].copy()
    for c in CATEGORICAL:              # integer ids: trees split on them as ordered codes
        if c in X:
            X[c] = X[c].astype("int32")
    return X


def fit_rf(train, feats, seed=SEED, target=TARGET, **over):
    params = {**RF_PARAMS, **over}
    model = RandomForestClassifier(**params, n_jobs=N_JOBS, random_state=seed)
    model.fit(rf_matrix(train, feats), train[target])   # sklearn >= 1.4 handles NaN natively
    return model


# ---- XGBoost ----------------------------------------------------------------------
def fit_xgb(train, feats, levels, valid=None, n_estimators=1500, seed=SEED, target=TARGET,
            objective="binary:logistic", **over):
    """Hist trees with native categorical splits for line and station.
    With `valid`, stops early on validation AUC (or MAE for regression)."""
    params = {**XGB_PARAMS, **over}
    reg = objective.startswith("reg:")
    cls = xgb.XGBRegressor if reg else xgb.XGBClassifier
    model = cls(n_estimators=n_estimators, objective=objective, tree_method="hist",
                enable_categorical=True, max_cat_to_onehot=1, n_jobs=N_JOBS, random_state=seed,
                eval_metric="mae" if reg else "auc",
                early_stopping_rounds=40 if valid is not None else None, **params)
    eval_set = [(to_tree_matrix(valid, feats, levels), valid[target])] if valid is not None else None
    model.fit(to_tree_matrix(train, feats, levels), train[target], eval_set=eval_set, verbose=False)
    return model


def n_trees(model):
    bi = getattr(model, "best_iteration", None)
    return int(bi) + 1 if bi is not None else int(model.n_estimators)


def predict(model, df, feats, levels=None):
    if isinstance(model, (xgb.XGBClassifier,)):
        return model.predict_proba(to_tree_matrix(df, feats, levels))[:, 1]
    if isinstance(model, xgb.XGBRegressor):
        return model.predict(to_tree_matrix(df, feats, levels))
    if isinstance(model, RandomForestClassifier):
        return model.predict_proba(rf_matrix(df, feats))[:, 1]
    if hasattr(model, "predict_proba"):
        return model.predict_proba(df[feats])[:, 1]
    return model.predict(df[feats])


# ---- metrics ------------------------------------------------------------------------
def pick_threshold(y_valid, p_valid):
    """Threshold with the best F1 on the validation months (searched over quantiles)."""
    grid = np.unique(np.quantile(p_valid, np.linspace(0.40, 0.98, 59)))
    return float(max(grid, key=lambda t: f1_score(y_valid, p_valid >= t)))


def ece(y, p, bins=10):
    """Expected calibration error over equal-count bins."""
    order = np.argsort(p)
    err = 0.0
    for chunk in np.array_split(order, bins):
        err += len(chunk) * abs(y[chunk].mean() - p[chunk].mean())
    return float(err / len(p))


def classification_metrics(y_valid, p_valid, y_test, p_test):
    y_valid, y_test = np.asarray(y_valid), np.asarray(y_test)
    thr = pick_threshold(y_valid, p_valid)
    yhat = p_test >= thr
    return {"valid_auc": roc_auc_score(y_valid, p_valid),
            "roc_auc": roc_auc_score(y_test, p_test), "pr_auc": average_precision_score(y_test, p_test),
            "precision": precision_score(y_test, yhat), "recall": recall_score(y_test, yhat),
            "f1": f1_score(y_test, yhat), "brier": brier_score_loss(y_test, p_test),
            "ece": ece(y_test, p_test), "threshold": thr}


class DayBootstrap:
    """Paired day-block bootstrap. Each replicate redraws whole service days with replacement
    (stops on one day share weather, events and disruptions, so days are the independent unit).
    A replicate is a vector of day weights, so a statistic is recomputed with weights instead of
    copying rows; models compared with the same object see the same resampled days."""

    def __init__(self, dates, n=500, seed=SEED):
        self.codes, uniq = pd.factorize(pd.Series(np.asarray(dates)), sort=True)   # order-independent
        k = len(uniq)
        rng = np.random.default_rng(seed)
        self.counts = np.stack([np.bincount(rng.integers(0, k, k), minlength=k) for _ in range(n)])
        self.n_days = k

    def subset(self, mask):
        """Same replicates restricted to some rows (e.g. snow hours)."""
        out = object.__new__(DayBootstrap)
        out.codes, out.counts, out.n_days = self.codes[np.asarray(mask)], self.counts, self.n_days
        return out

    def auc_samples(self, y, p):
        y = np.asarray(y, dtype="float64")
        order = np.argsort(p, kind="stable")
        ps = np.asarray(p)[order]
        grp = np.concatenate([[0], np.cumsum(ps[1:] != ps[:-1])])     # tied scores share a group
        n_grp = int(grp[-1]) + 1
        ys, cs = y[order], self.codes[order]

        def auc(w):
            pos = np.bincount(grp, weights=w * ys, minlength=n_grp)
            neg = np.bincount(grp, weights=w * (1 - ys), minlength=n_grp)
            below = np.cumsum(neg) - neg
            return np.sum(pos * (below + 0.5 * neg)) / (pos.sum() * neg.sum())

        point = auc(np.ones(len(ys)))
        return point, np.array([auc(c[cs].astype("float64")) for c in self.counts])

    def mean_samples(self, x):
        x = np.asarray(x, dtype="float64")
        point = x.mean()
        return point, np.array([np.average(x, weights=c[self.codes]) for c in self.counts])

    def auc_ci(self, y, p):
        point, s = self.auc_samples(y, p)
        return float(point), float(np.percentile(s, 2.5)), float(np.percentile(s, 97.5))

    def delta_auc(self, y, p_a, p_b):
        """AUC(b) - AUC(a) with a paired 95% interval."""
        a, sa = self.auc_samples(y, p_a)
        b, sb = self.auc_samples(y, p_b)
        d = sb - sa
        return float(b - a), float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))

    def delta_mean(self, x_a, x_b):
        a, sa = self.mean_samples(x_a)
        b, sb = self.mean_samples(x_b)
        d = sb - sa
        return float(b - a), float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))
