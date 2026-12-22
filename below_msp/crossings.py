"""Walk-forward evaluation of alerts for markets currently at or above MSP."""

from inspect import signature
from math import ceil

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline

from .features import CATEGORICAL, CROSSING_FEATURES, HORIZONS, REGULAR_FEATURES
from .model import MIN_TRAIN, fit, frame, predictions, preprocess

METHODS = {
    "persistence": "Persistence",
    "headroom": "MSP headroom logistic",
    "general_lightgbm": "General LightGBM",
    "crossing_logistic": "Crossing logistic",
    "crossing_lightgbm": "Crossing LightGBM",
    "crossing_blend": "Crossing blend",
}
ALERT_BUDGETS = (0.10, 0.20)
MIN_CROSSINGS = 8
SEASON_FIELDS = ["season_family", "season", "season_starts_on"]
CROSSING_COMPONENTS = ("crossing_logistic", "crossing_lightgbm")
LOGISTIC_HAS_ALPHA = "alpha" in signature(LogisticRegression).parameters


def regularized_logistic(strength, max_iter):
    # Scikit-learn 1.10 added alpha as the reciprocal of C.
    penalty = {"alpha": strength} if LOGISTIC_HAS_ALPHA else {"C": 1 / strength}
    return LogisticRegression(max_iter=max_iter, **penalty)


def crossing_training_ready(train):
    counts = train["actual_below_msp"].value_counts()
    return len(train) >= MIN_TRAIN and min(counts.get(0, 0), counts.get(1, 0)) >= MIN_CROSSINGS


def crossing_probabilities(train, test, *, methods=("headroom", *CROSSING_COMPONENTS, "crossing_blend")):
    features = REGULAR_FEATURES + CROSSING_FEATURES
    train = train.astype(dict.fromkeys(features, float))
    test = test.astype(dict.fromkeys(features, float))
    y = train["actual_below_msp"].astype(int)
    required = set(methods)
    if "crossing_blend" in required:
        required.update(CROSSING_COMPONENTS)

    estimators = {
        "headroom": (("target_headroom",), regularized_logistic(0.1, 500), False),
        "crossing_logistic": (features, regularized_logistic(1 / 0.15, 700), False),
        "crossing_lightgbm": (
            features, LGBMClassifier(n_estimators=140, learning_rate=0.035, num_leaves=7,
                                     min_child_samples=32, reg_lambda=5, n_jobs=2,
                                     random_state=42, verbosity=-1), True
        ),
    }
    scores = {}
    for name, (fields, estimator, tree) in estimators.items():
        if name not in required:
            continue
        model = make_pipeline(preprocess(fields, tree=tree), estimator)
        columns = list(fields + CATEGORICAL)
        model.fit(train[columns], y)
        scores[name] = model.predict_proba(test[columns])[:, 1]
    if "crossing_blend" in required:
        scores["crossing_blend"] = (scores["crossing_logistic"] + scores["crossing_lightgbm"]) / 2
    return {method: scores[method] for method in methods}


def forecast_folds(data, end):
    forecasts, folds = [], []
    for horizon in HORIZONS:
        pool = data[(data["horizon"] == horizon) & (data["target_day"] <= str(end))]
        labelled = pool[pool["actual_below_msp"].notna()]
        at_risk = pool[pool["persistence_probability"] == 0]
        for key, test in at_risk.groupby(SEASON_FIELDS):
            # Compute the cutoff from all candidates, including cases that never report a target.
            first = test["origin"].min()
            train = labelled[labelled["target_available_on"] < first]
            train_crossing = train[train["persistence_probability"] == 0]
            ready = crossing_training_ready(train_crossing)
            folds.append({**dict(zip(SEASON_FIELDS, key, strict=True)), "horizon": horizon,
                          "first_issue": first, "last_training_label_available": train["target_available_on"].max()
                          if len(train) else None, "training_candidates": len(train_crossing),
                          "training_crossings": int(train_crossing["actual_below_msp"].sum()),
                          "test_candidates": len(test), "scored": bool(ready)})
            if not ready:
                continue
            reference = fit(train, "lightgbm")
            baseline, _ = predictions(test, "lightgbm", reference)
            scores = crossing_probabilities(train_crossing, test)
            columns = ["market_id", "state", "commodity", "origin", "last_report_day",
                       "target_day", "target_available_on", "horizon", "actual_below_msp", *SEASON_FIELDS]
            forecasts.append(test[columns].assign(**scores, persistence=0.0, general_lightgbm=baseline))
    return folds, pd.concat(forecasts, ignore_index=True) if forecasts else frame([])


def alert_weights(probabilities, budget):
    """Expected inclusion probabilities under an unbiased tie break at the alert cutoff."""
    cutoff = np.partition(probabilities, len(probabilities) - budget)[-budget]
    higher, tied = probabilities > cutoff, probabilities == cutoff
    return higher.astype(float) + tied * ((budget - higher.sum()) / tied.sum())


def budget_result(panel, method, fraction):
    offered, verified_alerts, caught = 0, 0.0, 0.0
    for _, day in panel.groupby("origin", sort=False):
        budget = ceil(len(day) * fraction)
        weights = alert_weights(day[method].to_numpy(), budget)
        labels = day["actual_below_msp"].to_numpy(dtype=float)
        offered += budget
        verified_alerts += float(weights[np.isfinite(labels)].sum())
        caught += float(np.nansum(weights * labels))
    events = int(panel["actual_below_msp"].sum())
    return {
        "daily_budget_fraction": fraction, "alerts": offered, "verified_alerts": verified_alerts,
        "crossings_caught": caught, "recall": caught / events if events else None,
        "precision": caught / verified_alerts if verified_alerts else None,
    }


def probability_metrics(panel, method):
    actual, score = panel["actual_below_msp"], panel[method]
    usable = actual.notna()
    y, p = actual[usable], score[usable]
    both = y.nunique() == 2
    return {"observed": len(y), "crossings": int(y.sum()),
            "pr_auc": float(average_precision_score(y, p)) if y.sum() else None,
            "auroc": float(roc_auc_score(y, p)) if both else None,
            "brier": float(brier_score_loss(y, p)) if len(y) else None}


def evaluate_crossings(rows, *, end):
    data = frame(rows)
    folds, oof = forecast_folds(data, end) if not data.empty else ([], frame([]))
    metrics, breakdown = [], []
    if not oof.empty:
        for horizon, panel in oof.groupby("horizon"):
            for method in METHODS:
                metrics.append({"horizon": int(horizon), "model": method, "candidates": len(panel),
                                **probability_metrics(panel, method),
                                "budgets": [budget_result(panel, method, part) for part in ALERT_BUDGETS]})
            for (state, crop), group in panel.groupby(["state", "commodity"]):
                breakdown.extend(
                    {"horizon": int(horizon), "state": state, "commodity": crop, "model": method,
                     **probability_metrics(group, method)} for method in METHODS
                )
    return {"folds": folds, "metrics": metrics, "crop_state_metrics": breakdown,
            "oof": oof.astype(object).where(pd.notna(oof), None).to_dict("records")}


def crossing_report(result):
    metadata = result["metadata"]
    lines = ["# New below-MSP crossing benchmark", "",
             f"Expanded CEDA archive from {metadata['start']} through {metadata['end']}, "
             f"with a simulated {metadata['simulated_price_reporting_lag_days']}-day reporting lag.",
             "A crossing case starts with the latest eligible quote at or above MSP and ends with an "
             "eligible quote below MSP on the exact target day.", "",
             "| Lead | Model | Verified cases | Crossings | PR-AUC | Brier |",
             "|---:|---|---:|---:|---:|---:|"]
    def fmt(value, digits=3):
        return f"{value:.{digits}f}" if value is not None else "—"

    for row in result["metrics"]:
        lines.append(f"| {row['horizon']}d | {METHODS[row['model']]} | {row['observed']:,} | "
                     f"{row['crossings']:,} | {fmt(row['pr_auc'])} | {fmt(row['brier'])} |")
    lines += ["", "## Daily alert budgets", "",
              "Each day selects the highest scores in the candidate pool. The budget rounds up to a whole alert. "
              "Target-day reporting status is used only for scoring. Tied scores split the remaining alert "
              "slots in expectation, which gives persistence a fair allocation at the same budget.", "",
              "| Lead | Budget | Model | Alerts | Verified alerts | Crossings caught | Recall | Precision |",
              "|---:|---:|---|---:|---:|---:|---:|---:|"]
    for horizon in HORIZONS:
        for fraction in ALERT_BUDGETS:
            for row in result["metrics"]:
                if row["horizon"] != horizon:
                    continue
                a = next(item for item in row["budgets"] if item["daily_budget_fraction"] == fraction)
                lines.append(f"| {horizon}d | {fraction:.0%} | {METHODS[row['model']]} | {a['alerts']:,} | "
                             f"{a['verified_alerts']:,.1f} | {a['crossings_caught']:,.1f} | "
                             f"{fmt(a['recall'])} | {fmt(a['precision'])} |")
    lines += ["", "## Evaluation design", "",
              "- The same candidates and verified outcomes are used for all methods within each lead time. "
              "Persistence assigns zero risk to every candidate in this cohort.",
              "- Each marketing-season fold trains on labels available before its first issue date. "
              "Folds with too few prior crossing examples are marked in the JSON.",
              "- General LightGBM is the existing model refit on the same fold chronology. "
              "The crossing models train on at-risk cases and add price headroom versus target-day MSP, "
              "recent below-MSP frequency, relative price changes and volatility. The blend averages the two crossing models.",
              "- PR-AUC uses average precision. Higher PR-AUC and alert recall are better. Lower Brier is better. "
              "Results cover archived reporting days in the sampled markets.", "",
              "Data credit. [CEDA Agri Market Data, Centre for Economic Data & Analysis, Ashoka University]"
              "(https://agmarknet.ceda.ashoka.edu.in/).", ""]
    return "\n".join(lines)
