"""Compact, display-ready data for the tracker site.

The site reads one JSON file. Everything here is derived from published snapshot
files, the historical archive and the backtest outputs; no figure is typed by hand.
"""

import json
import shutil
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

from .publish import atomic_json
from .store import timestamp
from .tracker import CRORE, market_series, tracker_rows

MODEL_LABELS = {
    "persistence": "Persistence", "seasonal_naive": "Seasonal naive", "logistic": "Logistic / ridge",
    "lightgbm": "LightGBM", "headroom": "MSP headroom logistic", "general_lightgbm": "General LightGBM",
    "crossing_logistic": "Crossing logistic", "crossing_lightgbm": "Crossing LightGBM",
    "crossing_blend": "Crossing blend",
}


def _read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _r(value, digits=4):
    if value is None or (isinstance(value, float) and value != value):
        return None
    return round(float(value), digits)


def _weighted(rows):
    """Arrival-weighted below-MSP share and shortfall for representative quotes."""
    matched = [row for row in rows if row["arrivals"]]
    total = sum(row["arrivals"] for row in matched)
    below = sum(row["arrivals"] for row in matched if row["ratio"] < 1)
    gap = sum(row["gap"] * row["arrivals"] for row in matched if row["ratio"] < 1)
    return {"pairs": len(rows), "matched_pairs": len(matched), "arrivals_qtl": _r(total, 1),
            "below_arrivals_qtl": _r(below, 1), "share": _r(below / total) if total else None,
            "shortfall_crore": _r(gap / CRORE, 4)}


def live_section(snapshot_root):
    root = Path(snapshot_root)
    manifest = _read_json(root / "manifest.json")
    folder = root / manifest["path"]
    summary = _read_json(folder / "summary.json")
    national = _read_json(folder / "daily_national.json")
    crop_state = _read_json(folder / "daily_crop_state.json")
    quality = _read_json(folder / "quality_by_market.json")
    health = _read_json(folder / "source_health.json")

    obs = pd.read_parquet(folder / "observations.parquet")
    obs = obs[obs["eligible"] & ~obs["quality_excluded"]]
    live_sources = {"agmarknet_dashboard", "agmarknet", "ogd"}
    obs = obs[obs["source"].isin(live_sources)]
    latest_day = summary["latest_report_day"]
    window_start = str(date.fromisoformat(latest_day) - timedelta(days=summary["recent_window_days"]))
    obs = obs[obs["day"] >= window_start]

    # One representative quote per mandi-crop-day, then the latest day per mandi-crop.
    rows = [{k: (None if pd.isna(v) else v) for k, v in row.items()} for row in obs.to_dict("records")]
    series = market_series(rows)
    latest = {}
    for row in sorted(series, key=lambda r: r["day"]):
        latest[(row["market_id"], row["commodity"])] = row
    pairs = []
    for row in latest.values():
        msp = row["msp_inr_qtl"]
        pairs.append({
            "id": row["market_id"], "name": row["market_name"], "state": row["state"],
            "district": row["district"], "crop": row["commodity"], "day": row["day"],
            "modal": _r(row["modal_price"], 1), "msp": msp, "ratio": _r(row["modal_price"] / msp),
            "gap": _r(max(0.0, msp - row["modal_price"]), 1),
            "arrivals": _r(row["pair_arrivals_qtl"], 1) if row["pair_arrivals_qtl"] else None,
            "grade": row["grade_status"], "variant": row["msp_variant"],
            "weighted_modal": bool(row["market_day_weighted_modal"]),
        })
    pairs.sort(key=lambda p: (p["crop"], p["ratio"]))

    by_crop = defaultdict(list)
    by_state = defaultdict(list)
    for pair in pairs:
        by_crop[pair["crop"]].append(pair)
        by_state[pair["state"]].append(pair)
    crops = sorted(({"crop": crop, **_weighted(group)} for crop, group in by_crop.items()),
                   key=lambda r: -(r["shortfall_crore"] or 0))
    states = sorted(({"state": state, **_weighted(group)} for state, group in by_state.items()),
                    key=lambda r: -(r["shortfall_crore"] or 0))
    crop_states = sorted(
        ({"crop": crop, "state": state, **_weighted(group)}
         for (crop, state), group in _group(pairs, ("crop", "state")).items()),
        key=lambda r: -(r["shortfall_crore"] or 0))

    flagged = [row for row in quality if row["quality_flag_rate"]]
    warnings = _read_json(folder / "warnings.json")
    skill = _read_json(folder / "warning_skill.json")
    receipts = sorted((folder / "receipts").glob("*.json"))
    receipt = _read_json(receipts[-1]) if receipts else None
    warning_rows = [{
        "id": w["market_id"], "name": w["market_name"], "state": w["state"], "district": w["district"],
        "crop": w["commodity"], "horizon": w["horizon"], "target": w["target_day"],
        "msp": w["target_msp"], "p": _r(w["probability_below_msp"]),
        "gap": _r(w["expected_gap_inr_qtl"], 1), "below_now": w["latest_quote_below_msp"],
        "gap_now": _r(w["latest_quote_gap_inr_qtl"], 1), "model": w["model"],
        "training_rows": w["training_rows"], "last_report": w["last_report_day"],
    } for w in warnings]
    by_model = defaultdict(int)
    for w in warning_rows:
        by_model[(w["horizon"], w["model"])] += 1

    return {
        "as_of": summary["as_of"], "latest_report_day": latest_day, "report_age_days": summary["report_age_days"],
        "window_days": [min(r["day"] for r in national), max(r["day"] for r in national)] if national else None,
        "national_daily": [{"day": r["day"], "share": _r(r["below_msp_share"]),
                            "shortfall_crore": _r(r["shortfall_inr_crore"]),
                            "arrivals_qtl": _r(r["arrivals_qtl"], 1),
                            "arrival_match_rate": _r(r["arrival_match_rate"]),
                            "quality_flag_rate": _r(r["quality_flag_rate"]),
                            "rows": r["retained_price_rows"]} for r in national],
        "headline": _weighted(pairs),
        "mandis": len({p["id"] for p in pairs}), "states": len(by_state),
        "crops": crops, "states_table": states, "crop_states": crop_states,
        "pairs": pairs,
        "crop_state_daily": [{"day": r["day"], "crop": r["commodity"], "state": r["state"],
                              "share": _r(r["below_msp_share"]), "shortfall_crore": _r(r["shortfall_inr_crore"]),
                              "arrivals_qtl": _r(r["arrivals_qtl"], 1)} for r in crop_state],
        "quality": {
            "pairs": len(quality), "flagged_pairs": len(flagged),
            "repeated_price_rows": sum(r["repeated_price_flag_rows"] for r in quality),
            "flat_arrival_rows": sum(r["flat_arrival_flag_rows"] for r in quality),
            "reporting_gap_rows": sum(r["reporting_gap_flag_rows"] for r in quality),
            "unreported_grade_rows": sum(r["unreported_grade_rows"] for r in quality),
            "arrival_matched_rows": sum(r["arrival_matched_rows"] for r in quality),
            "retained_rows": sum(r["retained_price_rows"] for r in quality),
        },
        "warnings": warning_rows,
        "warning_models": [{"horizon": h, "model": m, "label": MODEL_LABELS.get(m, m), "count": n}
                           for (h, m), n in sorted(by_model.items())],
        "warning_skill": skill,
        "receipt": receipt and {"issued_on": receipt["issued_on"], "issued_at": receipt["issued_at"],
                                "sha256": receipt["sha256"],
                                "training_start": receipt["batch"].get("training_start"),
                                "predictions": len(receipt["batch"]["predictions"])},
        "sources": [{"source": h["source"], "latest_report_day": h["latest_report_day"],
                     "status": h["last_status"], "last_success_at": h["last_success_at"]} for h in health],
        "snapshot": manifest["snapshot"], "measurement_limits": summary["measurement_limits"],
    }


def _group(rows, fields):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[f] for f in fields)].append(row)
    return groups


def history_section(store, schedule):
    """Weekly arrival-weighted below-MSP share for each CEDA panel."""
    now = datetime.fromisoformat(timestamp())
    end = date.fromisoformat(max(r["day"] for r in store.read("price")))
    quotes = [row for row in tracker_rows(store, schedule, end, now) if row["source"] == "ceda"]
    series = market_series(quotes)
    weeks = defaultdict(list)
    for row in series:
        day = date.fromisoformat(row["day"])
        monday = day - timedelta(days=day.weekday())
        weeks[(row["state"], row["district"], row["commodity"], str(monday))].append({
            "arrivals": row["pair_arrivals_qtl"], "ratio": row["modal_price"] / row["msp_inr_qtl"],
            "gap": max(0.0, row["gap_inr_qtl"]),
        })
    panels = defaultdict(list)
    for (state, district, crop, week), group in sorted(weeks.items()):
        stats = _weighted(group)
        ratios = sorted(g["ratio"] for g in group)
        panels[(state, district, crop)].append({
            "week": week, "share": stats["share"], "quotes": len(group),
            "median_ratio": _r(ratios[len(ratios) // 2]), "shortfall_crore": stats["shortfall_crore"],
            "arrivals_qtl": stats["arrivals_qtl"],
        })
    result = []
    for (state, district, crop), weeks_list in panels.items():
        mandis = {row["market_id"] for row in series if (row["state"], row["district"], row["commodity"])
                  == (state, district, crop)}
        days = [row for row in series if (row["state"], row["district"], row["commodity"]) == (state, district, crop)]
        below = [row for row in days if row["below_msp"]]
        result.append({"state": state, "district": district, "crop": crop, "mandis": len(mandis),
                       "quote_days": len(days), "below_days": len(below), "weeks": weeks_list})
    result.sort(key=lambda p: -p["quote_days"])
    return {"start": min(r["day"] for r in series), "end": max(r["day"] for r in series),
            "quote_days": len(series), "panels": result}


def model_section(benchmark_path, crossings_path):
    out = {}
    if benchmark_path:
        bench = _read_json(benchmark_path)
        shared = [r for r in bench["comparison"] if r["cohort"] == "all" and r["method_set"] == "all"]
        out["general"] = [{
            "horizon": r["horizon"], "model": r["model"], "label": MODEL_LABELS.get(r["model"], r["model"]),
            "n": r["n"], "positive": r["positive"], "auroc": _r(r["auroc"]), "pr_auc": _r(r["pr_auc"]),
            "brier": _r(r["brier"]), "gap_mae": _r(r["gap_mae_inr_qtl"], 2),
            "calibration": [{"lower": b["lower"], "upper": b["upper"], "count": b["count"],
                             "p": _r(b["mean_probability"]), "observed": _r(b["observed_rate"])}
                            for b in r.get("calibration", []) if b["count"]],
        } for r in shared]
        out["general_folds"] = bench["folds"]
    if crossings_path:
        cross = _read_json(crossings_path)
        out["crossings"] = [{
            "horizon": r["horizon"], "model": r["model"], "label": MODEL_LABELS.get(r["model"], r["model"]),
            "observed": r["observed"], "crossings": r["crossings"], "candidates": r["candidates"],
            "auroc": _r(r["auroc"]), "pr_auc": _r(r["pr_auc"]), "brier": _r(r["brier"]),
            "budgets": [{"fraction": b["daily_budget_fraction"], "alerts": b["alerts"],
                         "caught": _r(b["crossings_caught"], 1), "recall": _r(b["recall"]),
                         "precision": _r(b["precision"])} for b in r["budgets"]],
        } for r in cross["metrics"]]
        out["crossing_crop_state"] = [{k: (_r(v) if isinstance(v, float) else v) for k, v in r.items()}
                                      for r in cross["crop_state_metrics"]]
        out["crossing_folds"] = cross["folds"]
        out["coverage"] = cross["metadata"]["data_coverage"]
        out["lag_days"] = cross["metadata"]["simulated_price_reporting_lag_days"]
        out["window"] = [cross["metadata"]["start"], cross["metadata"]["end"]]
        out["context_counts"] = cross["metadata"]["context_counts"]
    return out


def map_section(pairs, outlines_path, out_dir):
    """District totals keyed to outline indexes; copies the outline file beside site.json."""
    from .geo import match_districts

    outlines = _read_json(outlines_path)
    index, unmatched = match_districts(outlines, [(p["state"], p["district"]) for p in pairs])
    groups = {}
    for p in pairs:
        i = index.get(f"{p['state']}/{p['district']}")
        if i is not None:
            groups.setdefault(i, []).append(p)
    districts = []
    for i, rows in sorted(groups.items()):
        names = sorted({(r["state"], r["district"]) for r in rows})
        districts.append({"i": i, "state": names[0][0], "names": [d for _, d in names],
                          "mandis": len({r["id"] for r in rows}), **_weighted(rows)})
    shutil.copyfile(outlines_path, Path(out_dir) / "districts.json")
    return {"source": outlines["source"], "districts": districts, "unmatched": unmatched}


def build_site_data(snapshot_root, out, *, schedule, history=None, benchmark=None, crossings=None,
                    reference=None, outlines=None):
    """Write site.json. Backtest and history summaries come from the given archive and
    backtest files, or from a committed reference file when those are not available (CI)."""
    reference = Path(reference) if reference else None
    if history or benchmark or crossings:
        stored = {"history": history_section(history, schedule) if history else None,
                  "model": model_section(benchmark, crossings)}
        if reference:
            atomic_json(reference, stored)
    elif reference and reference.exists():
        stored = _read_json(reference)
    else:
        stored = {"history": None, "model": {}}
    data = {"generated_at": timestamp(), "live": live_section(snapshot_root),
            "history": stored["history"], "model": stored["model"],
            "msp": [{"crop": r["commodity"], "variant": r["msp_variant"], "season": r.get("season"),
                     "msp": r["msp_inr_qtl"], "starts_on": r["starts_on"], "source_url": r["source_url"]}
                    for r in schedule.rows if r["commodity"] in {"paddy", "wheat", "maize", "gram",
                                                                  "groundnut", "mustard"}]}
    if outlines and Path(outlines).exists():
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        data["map"] = map_section(data["live"]["pairs"], outlines, Path(out).parent)
    atomic_json(out, data)
    size = Path(out).stat().st_size
    return {"output": str(out), "bytes": size, "pairs": len(data["live"]["pairs"]),
            "warnings": len(data["live"]["warnings"]),
            "history_panels": len(data["history"]["panels"]) if data["history"] else 0}
