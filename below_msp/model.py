"""Global classifiers and regressors, plus rolling marketing-season evaluation."""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, LGBMRegressor
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import average_precision_score, brier_score_loss, mean_absolute_error, roc_auc_score
from sklearn.neural_network import MLPClassifier, MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

from .features import CATEGORICAL, GRAPH_FEATURES, HORIZONS, REGULAR_FEATURES

MIN_TRAIN = 50
BASELINES = ("persistence", "seasonal_naive")
MODELS = ("logistic", "lightgbm", "graph_mlp")
FORECAST_KEY = ("market_id", "commodity", "origin", "horizon")


def frame(rows):
    return pd.DataFrame.from_records(rows)


def preprocess(features, *, tree=False):
    numeric = SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True)
    categorical = OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1)
    if not tree:
        numeric = make_pipeline(numeric, StandardScaler())
        categorical = OneHotEncoder(handle_unknown="ignore")
    transformer = ColumnTransformer([("numeric", numeric, list(features)),
                                     ("categorical", categorical, list(CATEGORICAL))])
    return transformer.set_output(transform="pandas") if tree else transformer


@dataclass
class ForecastModel:
    classifier: object
    regressor: object
    train_rows: int

    def predict(self, data):
        return self.classifier.predict_proba(data)[:, 1], np.maximum(0, self.regressor.predict(data))


def fit(train, method):
    if len(train) < MIN_TRAIN or train["actual_below_msp"].nunique() < 2:
        return None
    features = REGULAR_FEATURES
    if method == "logistic":
        classifier, regressor = LogisticRegression(max_iter=700), Ridge(alpha=10)
    elif method == "lightgbm":
        options = dict(n_estimators=160, learning_rate=0.04, num_leaves=15, min_child_samples=12,
                       n_jobs=2, random_state=42, verbosity=-1)
        classifier, regressor = LGBMClassifier(**options), LGBMRegressor(**options)
    elif method == "graph_mlp":
        features += GRAPH_FEATURES
        if not train["graph_relative_gap"].notna().any():
            return None
        options = dict(hidden_layer_sizes=(32, 16), max_iter=200, random_state=42,
                       learning_rate_init=0.003, alpha=0.03, tol=0.002)
        classifier, regressor = MLPClassifier(**options), MLPRegressor(**options)
    else:
        raise ValueError(f"Unknown model {method}")
    columns = list(features + CATEGORICAL)
    values = train[columns].copy()
    values[list(features)] = values[list(features)].astype(float)
    tree = method == "lightgbm"
    classifier = make_pipeline(preprocess(features, tree=tree), classifier)
    classifier.fit(values, train["actual_below_msp"].astype(int))
    regressor = make_pipeline(preprocess(features, tree=tree), regressor)
    # Log-transform the nonnegative downside for the graph model's optimizer.
    if method == "graph_mlp":
        from sklearn.compose import TransformedTargetRegressor

        regressor = TransformedTargetRegressor(regressor=regressor, func=np.log1p, inverse_func=np.expm1)
    regressor.fit(values, train["actual_gap"].astype(float))
    return ForecastModel(classifier, regressor, len(train))


def predictions(test, method, model=None):
    if method in BASELINES:
        prefix = "seasonal" if method == "seasonal_naive" else method
        return test[f"{prefix}_probability"].to_numpy(dtype=float), test[f"{prefix}_gap"].to_numpy(dtype=float)
    inputs = test.copy()
    fields = list(REGULAR_FEATURES + GRAPH_FEATURES)
    inputs[fields] = inputs[fields].astype(float)
    return model.predict(inputs)


def score(y, p, gaps, expected):
    """Evaluate on available labels/predictions and expose coverage and bin counts."""
    y, p, gaps, expected = (np.asarray(values, dtype=float) for values in (y, p, gaps, expected))
    finite = np.isfinite(y) & np.isfinite(p) & np.isfinite(gaps) & np.isfinite(expected)
    y, p, gaps, expected = y[finite], p[finite], gaps[finite], expected[finite]
    both = len(set(y)) == 2
    bins = []
    if len(y):
        indices = np.minimum((p * 10).astype(int), 9)
        for index in range(10):
            subset = indices == index
            bins.append({"lower": index / 10, "upper": (index + 1) / 10,
                         "count": int(subset.sum()),
                         "mean_probability": float(p[subset].mean()) if subset.any() else None,
                         "observed_rate": float(y[subset].mean()) if subset.any() else None})
    return {
        "n": len(y), "positive": int(y.sum()), "auroc": float(roc_auc_score(y, p)) if both else None,
        "pr_auc": float(average_precision_score(y, p)) if both else None,
        "brier": float(brier_score_loss(y, p)) if len(y) else None,
        "gap_mae_inr_qtl": float(mean_absolute_error(gaps, expected)) if len(y) else None,
        "calibration": bins,
    }


def matched_comparison(available, methods, *, method_set):
    """Score each method on the identical forecast keys and the crossing subset."""
    records = []
    for horizon in HORIZONS:
        panel = available[(available["horizon"] == horizon) & available["model"].isin(methods)]
        key = list(FORECAST_KEY)
        common = panel.groupby(key)["model"].nunique()
        common_keys = common[common == len(methods)].reset_index()[key]
        matched = panel.merge(common_keys, on=key, validate="many_to_one")
        above = matched[(matched["model"] == "persistence") & (matched["probability"] == 0)]
        crossing = matched.merge(above[key], on=key, validate="many_to_one")
        for cohort, examples in (("all", matched), ("latest_at_or_above_msp", crossing)):
            for method, group in examples.groupby("model"):
                stats = score(group["actual_below_msp"], group["probability"],
                              group["actual_gap"], group["expected_gap"])
                records.append({"horizon": horizon, "cohort": cohort, "model": method,
                                "method_set": method_set, **stats})
    return records


def evaluate(rows, *, include_graph=False):
    data = frame(rows)
    if data.empty:
        return {"folds": [], "metrics": [], "comparison": [], "oof": []}
    folds, all_predictions = [], []
    methods = BASELINES + MODELS[:3 if include_graph else 2]
    for horizon in HORIZONS:
        subset = data[data["horizon"] == horizon]
        for key, test in subset.groupby(["season_family", "season", "season_starts_on"], sort=True):
            # A forecast for the first day of a season is issued before that season.
            first_issue = test["origin"].min()
            train = subset[subset["target_available_on"] < first_issue]
            identity = dict(zip(("season_family", "season", "season_starts_on"), key, strict=True))
            fold = {**identity, "horizon": horizon, "first_issue": first_issue,
                    "last_issue": test["origin"].max(), "train_rows": len(train), "test_rows": len(test)}
            folds.append(fold)
            for method in methods:
                model = None if method in BASELINES or train.empty else fit(train, method)
                if model is None and method not in BASELINES:
                    continue
                p, gap = predictions(test, method, model)
                result = test[["market_id", "commodity", "state", "origin", "target_day",
                               "horizon", "actual_below_msp", "actual_gap"]].copy()
                result = result.assign(model=method, probability=p, expected_gap=gap, **identity)
                all_predictions.append(result)
    if not all_predictions:
        return {"folds": folds, "metrics": [], "comparison": [], "oof": []}
    oof = pd.concat(all_predictions, ignore_index=True)
    metrics = []
    groupings = {
        "overall": [], "crop": ["commodity"], "state": ["state"],
        "crop_state": ["commodity", "state"], "season": ["season_family", "season"],
    }
    available = oof[oof["probability"].notna() & oof["expected_gap"].notna()]
    forecast_key = list(FORECAST_KEY)
    comparison = matched_comparison(available, methods, method_set="all")
    comparison += matched_comparison(
        available, [method for method in methods if method != "seasonal_naive"], method_set="trained"
    )
    for model_name, group in available.groupby("model"):
        if model_name == "persistence":
            continue
        common = oof[oof["model"] == "persistence"].merge(group[forecast_key], on=forecast_key)
        all_predictions.append(common.assign(model=f"persistence_on_{model_name}_coverage"))
    oof = pd.concat(all_predictions, ignore_index=True)
    for level, fields in groupings.items():
        keys = ["horizon", "model", *fields]
        for group_key, group in oof.groupby(keys):
            summary = score(group["actual_below_msp"], group["probability"],
                            group["actual_gap"], group["expected_gap"])
            group_fields = dict(zip(keys, group_key, strict=True))
            group_fields["horizon"] = int(group_fields["horizon"])
            metrics.append({**group_fields, "level": level,
                            "evaluation_rows": len(group), **summary})
    return {"folds": folds, "metrics": metrics, "comparison": comparison,
            "oof": oof.astype(object).where(pd.notna(oof), None).to_dict("records")}
