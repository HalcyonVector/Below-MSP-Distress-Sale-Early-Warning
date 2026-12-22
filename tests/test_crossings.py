from datetime import date

import numpy as np
import pandas as pd
import pytest

from below_msp.crossings import alert_weights, budget_result
from below_msp.features import CROSSING_FEATURES, FeaturePanel
from below_msp.tracker import Schedule
from below_msp.warnings import route_warnings


def test_alert_budget_keeps_unreported_candidates_and_breaks_ties_fairly():
    panel = pd.DataFrame({"origin": ["2025-05-01"] * 4,
                          "actual_below_msp": [None, 1, 0, 0],
                          "persistence": [0.0] * 4, "risk": [0.9, 0.8, 0.2, 0.1]})
    tied = budget_result(panel, "persistence", 0.2)
    assert tied["alerts"] == 1
    assert tied["verified_alerts"] == pytest.approx(0.75)
    assert tied["crossings_caught"] == pytest.approx(0.25)
    ranked = budget_result(panel, "risk", 0.2)
    assert ranked["alerts"] == 1
    assert ranked["verified_alerts"] == ranked["crossings_caught"] == 0
    assert alert_weights(np.array([0.9, 0.8, 0.8, 0.4]), 2).tolist() == [1, 0.5, 0.5, 0]


def test_crossing_features_are_unchanged_by_target_price_or_reporting():
    origin = date(2025, 5, 5)
    base = {"market_id": "punjab/ludhiana/test", "state": "punjab", "district": "ludhiana",
            "market_name": "Test", "commodity": "wheat", "msp_variant": "standard",
            "msp_inr_qtl": 2425, "pair_arrivals_qtl": 100}
    latest = {**base, "day": "2025-05-04", "modal_price": 2435, "gap_inr_qtl": -10, "below_msp": False}
    future = {**base, "day": "2025-05-12", "modal_price": 2200, "gap_inr_qtl": 225, "below_msp": True}
    reported = FeaturePanel([latest, future], {}, Schedule(), crossing_features=True)
    missing = FeaturePanel([latest], {}, Schedule(), crossing_features=True)
    a = reported.inputs(origin, label=True, include_unobserved=True)[0]
    b = missing.inputs(origin, label=True, include_unobserved=True)[0]
    assert a["last_report_day"] == b["last_report_day"] == "2025-05-04"
    assert a["actual_below_msp"] == 1 and b["actual_below_msp"] is None
    assert a["target_headroom"] == pytest.approx(10 / 2425)
    assert {k: a[k] for k in CROSSING_FEATURES} == {k: b[k] for k in CROSSING_FEATURES}


def test_insufficient_crossing_history_falls_back_per_horizon(monkeypatch):
    candidates = pd.DataFrame({"horizon": [7, 14], "persistence_probability": [0, 0],
                               "persistence_gap": [0, 0], "commodity": ["wheat", "wheat"],
                               "target_msp": [2500, 2500]})
    training = pd.DataFrame({"horizon": [7] * 50 + [14] * 50, "commodity": ["wheat"] * 100,
                             "actual_below_msp": [1] * 8 + [0] * 42 + [0] * 50,
                             "actual_gap": [100] * 8 + [0] * 92, "target_msp": [2500] * 100})

    def score(train, test, *, methods):
        assert set(train["horizon"]) == set(test["horizon"]) == {7}
        assert methods == ("crossing_lightgbm",)
        return {"crossing_lightgbm": np.array([0.25])}

    monkeypatch.setattr("below_msp.warnings.crossing_probabilities", score)
    scored = route_warnings(candidates, training)
    assert scored["model"].tolist() == ["crossing_lightgbm", "persistence"]
    assert scored["probability_below_msp"].tolist() == [0.25, 0]
    assert scored["expected_gap_inr_qtl"].tolist() == pytest.approx([25, 0])
    assert scored["training_rows"].tolist() == [50, 0]
