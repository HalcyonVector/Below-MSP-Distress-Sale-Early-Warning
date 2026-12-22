"""Issue one immutable forecast batch per day and score after a reporting grace period."""

from datetime import date, datetime, time, timedelta

from .crossings import MIN_CROSSINGS, crossing_probabilities, crossing_training_ready
from .features import FeaturePanel, HORIZONS, load_context
from .model import frame, score
from .store import IST, digest, json_bytes, timestamp
from .tracker import market_series, tracker_rows

WARNING_SCHEMA = 1
CROSSING_METHOD = {7: "crossing_lightgbm", 14: "crossing_blend"}


def end_of_day(day):
    return datetime.combine(day, time.max, tzinfo=IST)


def route_warnings(candidates, training):
    forecasts = candidates.assign(
        probability_below_msp=candidates["persistence_probability"].astype(float),
        expected_gap_inr_qtl=candidates["persistence_gap"].astype(float), model="persistence", training_rows=0,
    )
    if training.empty:
        return forecasts

    for horizon, method in CROSSING_METHOD.items():
        test = forecasts[(forecasts["horizon"] == horizon) & (forecasts["persistence_probability"] == 0)]
        train = training[training["horizon"] == horizon]
        if test.empty or not crossing_training_ready(train):
            continue
        probability = crossing_probabilities(train, test, methods=(method,))[method]
        positives = train[train["actual_below_msp"] == 1]
        relative_gap = positives["actual_gap"] / positives["target_msp"]
        by_crop = relative_gap.groupby(positives["commodity"]).agg(["sum", "count"])
        pooled_gap = relative_gap.mean()
        crop_gap = (by_crop["sum"] + MIN_CROSSINGS * pooled_gap) / (by_crop["count"] + MIN_CROSSINGS)
        conditional_gap = test["commodity"].map(crop_gap).fillna(pooled_gap) * test["target_msp"]
        forecasts.loc[test.index, "probability_below_msp"] = probability
        forecasts.loc[test.index, "expected_gap_inr_qtl"] = probability * conditional_gap
        forecasts.loc[test.index, "model"] = method
        forecasts.loc[test.index, "training_rows"] = len(train)
    return forecasts


def issue(store, schedule, aliases=None, *, training_start=None, lag_days=1, now=None):
    cutoff = datetime.fromisoformat(timestamp(now))
    issue_day = cutoff.astimezone(IST).date()
    existing = store.warning_on(issue_day)
    if existing:
        return existing
    quotes = market_series(tracker_rows(store, schedule, issue_day, cutoff, aliases))
    context = load_context(store, issue_day, cutoff, aliases)
    live = FeaturePanel(quotes, context, schedule, retrieved=True, crossing_features=True)
    candidates = frame(live.inputs(issue_day))
    if candidates.empty:
        return None
    training_start = training_start or issue_day - timedelta(days=3 * 365)
    examples = []
    crossing_horizons = set(candidates.loc[candidates["persistence_probability"] == 0, "horizon"])
    if crossing_horizons:
        historical = FeaturePanel(quotes, context, schedule, lag_days=lag_days, crossing_features=True)
        history = historical.examples(training_start, issue_day - timedelta(days=7), stride=1)
        examples = [row for row in history if row["horizon"] in crossing_horizons
                    and row["persistence_probability"] == 0 and row["target_available_on"] < str(issue_day)]
    forecasts = route_warnings(candidates, frame(examples))
    fields = ("commodity", "market_id", "market_name", "state", "district",
              "last_report_day", "horizon", "target_day", "target_msp", "msp_variant", "model", "training_rows")
    entries = [
        {**{field: row[field] for field in fields},
         "probability_below_msp": round(float(row["probability_below_msp"]), 6),
         "expected_gap_inr_qtl": round(float(row["expected_gap_inr_qtl"]), 4),
         "latest_quote_below_msp": bool(row["persistence_probability"]),
         "latest_quote_gap_inr_qtl": row["signed_gap"]}
        for row in forecasts.to_dict("records")
    ]
    batch = {
        "schema_version": WARNING_SCHEMA, "issued_on": str(issue_day),
        "available_through": timestamp(cutoff), "historical_training_lag_days": lag_days,
        "training_start": str(training_start), "training_sha256": digest(json_bytes(examples)),
        "msp_schedule_sha256": digest(json_bytes(schedule.rows)),
        "predictions": sorted(entries, key=lambda row: (row["horizon"], row["market_id"], row["commodity"])),
    }
    issued_at = datetime.fromisoformat(timestamp(now))
    if issued_at.astimezone(IST).date() != issue_day:
        raise ValueError("The local issuance day rolled over during training. Rerun for the current day.")
    batch["issued_at"] = timestamp(issued_at)
    return store.register(issue_day, issued_at, batch)[1]


def score_warnings(store, schedule, aliases, as_of, cutoff, *, grace_days=3):
    if grace_days < 1:
        raise ValueError("Scoring grace must be positive")
    day_cache = {}
    scored = []
    for receipt in store.warnings(as_of):
        for entry in receipt["batch"]["predictions"]:
            target_day = date.fromisoformat(entry["target_day"])
            lock_time = end_of_day(target_day + timedelta(days=grace_days))
            result = {**entry, "issued_on": receipt["issued_on"], "warning_sha256": receipt["sha256"],
                      "actual_below_msp": None, "actual_gap_inr_qtl": None,
                      "actual_report_source": None, "actual_raw_sha256": None,
                      "outcome_locked_at": timestamp(lock_time), "status": "pending"}
            if lock_time <= cutoff:
                if target_day not in day_cache:
                    day_cache[target_day] = locked_outcomes(store, schedule, aliases, target_day, lock_time)
                observed = day_cache[target_day].get((entry["market_id"], entry["commodity"]))
                result["status"] = "unobserved"
                if observed:
                    result.update(status="scored", actual_below_msp=observed["below_msp"],
                                  actual_gap_inr_qtl=max(0, observed["gap_inr_qtl"]),
                                  actual_report_source=observed["source"],
                                  actual_raw_sha256=observed["raw_sha256"])
            scored.append(result)
    groups = []
    for horizon in HORIZONS:
        rows = [row for row in scored if row["horizon"] == horizon]
        valid = [row for row in rows if row["status"] == "scored"]
        stats = score(
            [row["actual_below_msp"] for row in valid], [row["probability_below_msp"] for row in valid],
            [row["actual_gap_inr_qtl"] for row in valid], [row["expected_gap_inr_qtl"] for row in valid],
        )
        groups.append({"horizon": horizon, "issued": len(rows), "unobserved": sum(
            row["status"] == "unobserved" for row in rows), "pending": sum(
            row["status"] == "pending" for row in rows), **stats})
    return scored, groups


def locked_outcomes(store, schedule, aliases, target_day, lock_time):
    outcomes = store.outcomes_at(target_day, lock_time)
    if outcomes is None:
        rows = tracker_rows(store, schedule, target_day, lock_time, aliases,
                            since=target_day - timedelta(days=364))
        fields = ("market_id", "commodity", "below_msp", "gap_inr_qtl", "source", "raw_sha256")
        outcomes = store.outcomes_at(target_day, lock_time, rows=[
            {field: row[field] for field in fields}
            for row in market_series(rows) if row["day"] == str(target_day)
        ])
    return {(row["market_id"], row["commodity"]): row for row in outcomes}
