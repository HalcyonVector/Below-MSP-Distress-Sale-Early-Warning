"""Versioned data snapshots, findings, and Hugging Face publishing."""

import os
import re
import shutil
import tempfile
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .features import known_rows
from .store import digest, json_bytes, timestamp
from .tracker import by_key, market_series, rollup

SCHEMA_VERSION = 1
LIMITATIONS = [
    "Modal quotes are price proxies for reported market activity.",
    "Reported arrivals cover part of trading volume. Off-mandi transactions are outside the dataset.",
    "Arrival-weighted results cover eligible observations with a matched quantity.",
    "Unreported grades are allowed where the MSP tier is identifiable. Quality eligibility is unverified.",
]
CEDA_CREDIT = "CEDA Agri Market Data (CEDA-AMD), Centre for Economic Data & Analysis, Ashoka University"
SNAPSHOT_ID = re.compile(r"[0-9a-f]{24}")


def atomic_json(path, data):
    payload = json_bytes(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        temporary.write_bytes(payload)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def parquet(path, rows):
    pq.write_table(pa.Table.from_pandas(pd.DataFrame.from_records(rows), preserve_index=False),
                   path, compression="zstd")


def active_seasons(schedule, as_of):
    return {(row["season_family"], row["season"]) for row in schedule.rows
            if row["starts_on"] <= str(as_of) < row["ends_before"]
            and row["published_on"] <= str(as_of)}


def procurement_comparison(rows, centres):
    groups = by_key(market_series(rows), ("market_id", "commodity"))
    events = by_key(centres, ("market_id", "commodity"))
    results = []
    for key, observations in groups.items():
        windows = events.get(key, [])
        for opens_on in sorted({item["day"] for item in windows}):
            before = str(date.fromisoformat(opens_on) - timedelta(days=21))
            end = min(max(item["closes_on"] for item in windows if item["day"] == opens_on),
                      str(date.fromisoformat(opens_on) + timedelta(days=20)))
            if any(item["day"] < opens_on and item["closes_on"] >= before for item in windows):
                continue
            pre = [row for row in observations if before <= row["day"] < opens_on]
            during = [row for row in observations if opens_on <= row["day"] <= end]
            if min(len(pre), len(during)) < 3:
                continue
            pre_rate = sum(row["below_msp"] for row in pre) / len(pre)
            during_rate = sum(row["below_msp"] for row in during) / len(during)
            results.append({
                "market_id": key[0], "commodity": key[1], "opens_on": opens_on,
                "pre_report_days": len(pre), "open_report_days": len(during),
                "pre_below_msp_rate": pre_rate, "open_below_msp_rate": during_rate,
                "change_percentage_points": 100 * (during_rate - pre_rate),
            })
    return results


def findings(rows, procurement, *, title, as_of):
    def leaders(input_rows, fields, title):
        groups = rollup(input_rows, fields)
        groups = [row for row in groups if row["shortfall_inr_crore"] is not None
                  and row["arrivals_qtl"] > 0]
        groups = sorted(groups, key=lambda row: -row["shortfall_inr_crore"])[:5]
        lines = [f"## {title}", ""]
        if not groups:
            return lines + ["No eligible price and arrival pairs were available.", ""]
        lines += ["| Group | Estimated shortfall (₹ crore) | Below-MSP share | Matched arrivals (quintals) |",
                  "|---|---:|---:|---:|"]
        for row in groups:
            group = " / ".join(str(row[field]).replace("|", "\\|").replace("_", " ") for field in fields)
            lines.append(f"| {group} | {row['shortfall_inr_crore']:,.4f} | "
                         f"{row['below_msp_share']:.1%} | {row['arrivals_qtl']:,.0f} |")
        return lines + [""]

    weekly = []
    for row in rows:
        iso_year, week, _ = date.fromisoformat(row["day"]).isocalendar()
        weekly.append({**row, "week": f"{iso_year}-W{week:02d}"})
    matched = [row for row in rows if row["eligible"] and not row["quality_excluded"]
               and row["arrivals_qtl"] is not None and row["arrivals_qtl"] > 0]
    lines = [f"# {title}", "", f"Snapshot through {as_of}.", ""]
    if matched:
        first, last = min(row["day"] for row in matched), max(row["day"] for row in matched)
        lines += [f"Matched data span {first} to {last} across "
                  f"{len({row['market_id'] for row in matched}):,} mandis. "
                  "Rankings describe the covered markets and dates.", ""]
    lines += leaders(rows, ("commodity",), "Crops by estimated shortfall")
    lines += leaders(rows, ("state",), "States by estimated shortfall")
    lines += leaders(weekly, ("week",), "ISO weeks by estimated shortfall")
    lines += ["## Procurement centre association", ""]
    if procurement:
        change = sum(row["change_percentage_points"] for row in procurement) / len(procurement)
        lines += [f"Across {len(procurement):,} recorded mandi-crop openings, the mean change in the "
                  f"share of reporting days below MSP was {change:+.1f} percentage points. "
                  "The comparison uses up to 21 days before and after an opening and can reflect "
                  "harvest timing, reporting changes or other market conditions."]
    else:
        lines += ["The data contain too few comparable observations around documented centre openings "
                  "to estimate this association."]
    lines += ["", "## Measurement limits", "", *(f"- {item}" for item in LIMITATIONS), ""]
    if any(row["source"] == "ceda" or row["arrival_source"] == "ceda" for row in rows):
        lines += [f"Market data credit. [{CEDA_CREDIT}](https://agmarknet.ceda.ashoka.edu.in/).", ""]
    return "\n".join(lines)


def export_snapshot(root, *, rows, schedule, context, warnings, score_rows, score_summary,
                    health, as_of, cutoff, recent_days=30, benchmark=None, title="Below-MSP findings"):
    if recent_days < 1:
        raise ValueError("The snapshot requires at least one day of tracker data")
    root = Path(root)
    versions = root / "snapshots"
    versions.mkdir(parents=True, exist_ok=True)
    recent = [row for row in rows if row["day"] >= str(as_of - timedelta(days=recent_days - 1))]
    active = active_seasons(schedule, as_of)
    season = [row for row in rows if (row["season_family"], row["season"]) in active]
    coordinates = by_key(known_rows(context["coordinates"], as_of, retrieved=True), ("market_id",))
    names = {row["market_id"]: row["market_name"] for row in rows}
    market_rows = rollup(recent, ("day", "market_id", "state", "district", "commodity"))
    for row in market_rows:
        coord = max((point for point in coordinates.get((row["market_id"],), ())
                     if point["day"] <= row["day"]), key=lambda point: point["day"], default=None)
        row.update(market_name=names[row["market_id"]], latitude=coord["latitude"] if coord else None,
                   longitude=coord["longitude"] if coord else None)
    matched = [(row["market_id"], row["commodity"]) for row in rows if row["eligible"]]
    receipt = warnings[-1] if warnings else None
    alert_list = sorted(receipt["batch"]["predictions"], key=lambda row: (
        row["horizon"], -row["probability_below_msp"], -row["expected_gap_inr_qtl"], row["market_id"]
    )) if receipt else []
    centres = known_rows(context["centre"], as_of, retrieved=True)
    procurement = procurement_comparison(rows, centres)
    last_report = max((row["day"] for row in rows if row["eligible"]), default=None)
    summary = {
        "as_of": str(as_of), "available_through": timestamp(cutoff), "latest_report_day": last_report,
        "report_age_days": (as_of - date.fromisoformat(last_report)).days if last_report else None,
        "latest_warning_day": receipt["issued_on"] if receipt else None,
        "latest_warning_sha256": receipt["sha256"] if receipt else None,
        "eligible_pairs_seen": len(set(matched)), "recent_window_days": recent_days,
        "measurement_limits": LIMITATIONS,
        "ceda_credit": CEDA_CREDIT if any(row["source"] == "ceda" or row["arrival_source"] == "ceda"
                                        for row in rows) else None,
    }
    tables = {
        "daily_markets": market_rows,
        "daily_crop_state": rollup(recent, ("day", "commodity", "state")),
        "daily_national": rollup(recent, ("day",)),
        "season_to_date": rollup(season, ("season_family", "season", "commodity", "state")),
        "quality_by_market": rollup(recent, ("market_id", "state", "commodity")),
        "warnings": alert_list,
        "warning_skill": score_summary,
        "source_health": health,
    }
    with tempfile.TemporaryDirectory(dir=root) as work:
        staging = Path(work) / "snapshot"
        staging.mkdir()
        for name, table in tables.items():
            atomic_json(staging / f"{name}.json", table)
        atomic_json(staging / "summary.json", summary)
        parquet(staging / "observations.parquet", rows)
        parquet(staging / "tracker.parquet", market_rows)
        parquet(staging / "warning_scores.parquet", score_rows)
        parquet(staging / "procurement_comparison.parquet", procurement)
        if benchmark is not None:
            atomic_json(staging / "backtest.json",
                        {key: benchmark[key] for key in ("metadata", "folds", "metrics", "comparison")
                         if key in benchmark})
            parquet(staging / "backtest_predictions.parquet", benchmark["oof"])
        pd.DataFrame(schedule.rows).to_csv(staging / "msp.csv", index=False)
        (staging / "findings.md").write_text(findings(rows, procurement, title=title, as_of=as_of),
                                             encoding="utf-8")
        for warning in warnings:
            atomic_json(staging / "receipts" / f"{warning['issued_on']}.json", warning)
        files = {str(path.relative_to(staging).as_posix()): digest(path.read_bytes())
                 for path in sorted(staging.rglob("*")) if path.is_file()}
        snapshot_id = digest(json_bytes(files))[:24]
        manifest = {"schema_version": SCHEMA_VERSION, "snapshot": snapshot_id,
                    "path": f"snapshots/{snapshot_id}/", "files": files, **summary}
        atomic_json(staging / "manifest.json", manifest)
        destination = versions / snapshot_id
        try:
            staging.rename(destination)
        except OSError:
            if not (destination / "manifest.json").is_file():
                raise
        atomic_json(root / "manifest.json", manifest)
    return manifest


def publish_hf(root, repo_id):
    from huggingface_hub import HfApi
    import json

    root = Path(root)
    manifest = json.loads((root / "manifest.json").read_bytes())
    snapshot = manifest["snapshot"]
    if not SNAPSHOT_ID.fullmatch(snapshot):
        raise ValueError("Invalid snapshot identifier")
    source = root / "snapshots" / snapshot
    for name, checksum in manifest["files"].items():
        path = source / name
        if path.resolve().is_relative_to(source.resolve()) and digest(path.read_bytes()) == checksum:
            continue
        raise ValueError(f"Snapshot failed verification for {name}")
    api = HfApi()
    with tempfile.TemporaryDirectory() as temp:
        stage = Path(temp)
        datasets = stage / "data"
        datasets.mkdir()
        for path in source.glob("*.parquet"):
            if pq.read_metadata(path).num_rows:
                shutil.copy2(path, datasets / path.name)
        if not any(datasets.iterdir()):
            raise ValueError("The snapshot contains no dataset rows")
        for name in ("msp.csv", "manifest.json", "findings.md"):
            shutil.copy2(source / name, stage / name)
        if (source / "receipts").is_dir():
            shutil.copytree(source / "receipts", stage / "receipts")
        splits = sorted(path.stem for path in (stage / "data").glob("*.parquet"))
        configs = "\n".join(f"- config_name: {split}\n  data_files:\n"
                            f"  - split: train\n    path: data/{split}.parquet" for split in splits)
        ceda_terms = (
            f"Market data credit. [{CEDA_CREDIT}](https://agmarknet.ceda.ashoka.edu.in/). "
            "CEDA-covered records carry [CEDA's non-commercial use and attribution terms]"
            "(https://ceda.ifre.org.in/api-terms-conditions/). "
        ) if manifest["ceda_credit"] else ""
        (stage / "README.md").write_text(
            f"---\nconfigs:\n{configs}\n---\n\n# Below-MSP Distress Sale Early Warning\n\n"
            "Mandi prices, matched arrivals, MSP comparisons, forecast outcomes and evaluation.\n\n"
            "[Findings and coverage](findings.md) · [Snapshot manifest](manifest.json)\n\n"
            f"{ceda_terms}Source-specific terms are in the "
            "observation table.\n", encoding="utf-8"
        )
        api.create_repo(repo_id, repo_type="dataset", exist_ok=True)
        return str(api.upload_folder(repo_id=repo_id, repo_type="dataset", folder_path=stage,
                                     delete_patterns=["data/*.parquet"],
                                     commit_message=f"Publish tracker snapshot {snapshot}"))
