"""Command-line entry points for ingestion, evaluation, and daily exports."""

import argparse
import json
import os
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from .features import FeaturePanel, load_context
from .model import evaluate
from .publish import atomic_json, export_snapshot, publish_hf
from .report import benchmark_report
from .sources import (
    IMD_CSV, IMPORTS, SourceError, agmarknet_coordinates, agmarknet_daily, ceda_backfill,
    import_data, ogd_prices,
)
from .store import IST, Store, digest, json_bytes, timestamp
from .tracker import Schedule, by_key, market_aliases, market_series, tracker_rows
from .warnings import end_of_day, issue, score_warnings

AGMARKNET_CROPS = (1, 2, 620, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14,
                  15, 16, 28, 29, 30, 45, 48, 52, 83, 111)


def date_arg(value):
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Use YYYY-MM-DD") from None


def ceda_selection(value):
    try:
        selection = tuple(int(part) for part in value.split(":"))
        if len(selection) != 3 or min(selection) < 1:
            raise ValueError()
    except ValueError:
        raise argparse.ArgumentTypeError("Use state_id:district_id:commodity_id") from None
    return selection


def parser():
    cli = argparse.ArgumentParser(prog="below-msp")
    cli.add_argument("--db", type=Path, default=Path(os.getenv("BELOW_MSP_DB", "var/mandi.sqlite")))
    cli.add_argument("--msp", type=Path, help="Override the packaged MSP schedule")
    cli.add_argument("--aliases", type=Path, help="Market concordance CSV")
    commands = cli.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("ingest", help="Import a source CSV or JSON response")
    ingest.add_argument("source", choices=IMPORTS)
    location = ingest.add_mutually_exclusive_group(required=True)
    location.add_argument("--file", type=Path)
    location.add_argument("--url")
    ingest.add_argument("--citation")
    ingest.add_argument("--license")
    ingest.add_argument("--arrival-unit")
    ingest.add_argument("--report-day", type=date_arg)
    ingest.add_argument("--commodity")

    ogd = commands.add_parser("collect-ogd", help="Fetch daily prices from data.gov.in")
    ogd.add_argument("--state", action="append", default=[])
    ogd.add_argument("--day", type=date_arg, action="append", default=[])

    agmarknet = commands.add_parser("collect-agmarknet", help="Fetch Agmarknet 2.0 daily arrivals")
    agmarknet.add_argument("--day", type=date_arg, action="append", required=True)
    agmarknet.add_argument("--commodity-id", type=int, action="append", required=True)
    coordinates = commands.add_parser("collect-coordinates", help="Fetch coordinates from mandi profiles")
    coordinates.add_argument("--market-id", type=int, action="append", required=True)

    backfill = commands.add_parser("backfill-ceda", help="Fetch CEDA historical daily prices and arrivals")
    backfill.add_argument("--select", type=ceda_selection, action="append", required=True)
    backfill.add_argument("--start", type=date_arg, required=True)
    backfill.add_argument("--end", type=date_arg, required=True)
    backfill.add_argument("--chunk-days", type=int, default=366)
    backfill.add_argument("--refresh", action="store_true")
    commands.add_parser("collect-imd", help="Fetch the district rainfall dataset from NWDP")

    benchmark = commands.add_parser("benchmark", help="Run expanding-window season backtests")
    crossings = commands.add_parser("crossing-benchmark", help="Compare alerts for new below-MSP crossings")
    for backtest in (benchmark, crossings):
        backtest.add_argument("--start", type=date_arg, required=True)
        backtest.add_argument("--end", type=date_arg, required=True)
        backtest.add_argument("--stride", type=int, default=1)
        backtest.add_argument("--lag-days", type=int, default=1)
        backtest.add_argument("--report", type=Path, help="Write a Markdown model comparison")
    benchmark.add_argument("--graph", action="store_true", help="Include distance-graph MLP")
    benchmark.add_argument("--out", type=Path, default=Path("var/backtest.json"))
    crossings.add_argument("--out", type=Path, default=Path("var/crossings/backtest.json"))
    register = commands.add_parser("issue", help="Freeze today's forecasts and emit their checksum")
    register.add_argument("--training-start", type=date_arg)
    register.add_argument("--lag-days", type=int, default=1)

    export = commands.add_parser("export", help="Build tracker, warnings, findings, and dataset snapshot")
    daily = commands.add_parser("daily", help="Collect, issue warnings, score and export")
    for subcommand in (export, daily):
        subcommand.add_argument("--out", type=Path, default=Path("public-data"))
        subcommand.add_argument("--recent-days", type=int, default=30)
        subcommand.add_argument("--benchmark", type=Path)
        subcommand.add_argument("--title", default="Below-MSP findings")
    export.add_argument("--as-of", type=date_arg)
    daily.add_argument("--lookback", type=int, default=3)
    daily.add_argument("--commodity-id", type=int, action="append")
    daily.add_argument("--ogd-state", action="append", default=[])
    daily.add_argument("--imd", action="store_true")

    verify = commands.add_parser("verify-warning", help="Verify a receipt against its SHA-256")
    verify.add_argument("receipt", type=Path)
    verify.add_argument("--sha256", help="Compare with a separately published commitment")
    serve = commands.add_parser("serve", help="Serve snapshot data via a local FastAPI server")
    serve.add_argument("--data", type=Path, default=Path("public-data"))
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    hf = commands.add_parser("publish-hf", help="Upload a prepared snapshot to a dataset repo")
    hf.add_argument("--data", type=Path, default=Path("public-data"))
    hf.add_argument("--repo", required=True)
    state = commands.add_parser("state-hf", help="Restore or checkpoint SQLite in a private dataset repo")
    state.add_argument("action", choices=("pull", "push"))
    state.add_argument("--repo", required=True)
    commands.add_parser("health", help="List source collection health")
    merge = commands.add_parser("merge", help="Copy source fetches from another archive into this one")
    merge.add_argument("archive", type=Path)
    site = commands.add_parser("site-data", help="Build the compact dataset the tracker site reads")
    site.add_argument("--snapshot", type=Path, default=Path("public-data"))
    site.add_argument("--history-db", type=Path, help="Archive with historical CEDA observations")
    site.add_argument("--benchmark", type=Path, help="Output of benchmark")
    site.add_argument("--crossings", type=Path, help="Output of crossing-benchmark")
    site.add_argument("--out", type=Path, default=Path("site/public/data/site.json"))
    site.add_argument("--reference", type=Path, default=Path("site/reference/model.json"),
                      help="Committed history and backtest summary, written when sources are given")
    site.add_argument("--outlines", type=Path, default=Path("site/reference/districts.json"),
                      help="Committed district outlines (see site-map)")
    site_map = commands.add_parser("site-map", help="Build district outlines from the geoBoundaries IND ADM2 GeoJSON")
    site_map.add_argument("geojson", type=Path)
    site_map.add_argument("--out", type=Path, default=Path("site/reference/districts.json"))
    return cli


def print_json(value):
    print(json.dumps(value, ensure_ascii=True, indent=2, allow_nan=False))


def collect_daily(store, args, today):
    if args.lookback < 1:
        raise ValueError("Daily lookback must be positive")
    errors = []
    days = [today - timedelta(days=offset) for offset in range(args.lookback - 1, -1, -1)]
    if os.getenv("DATA_GOV_IN_API_KEY"):
        try:
            ogd_prices(store, states=args.ogd_state,
                       days=[str(day) for day in days] if args.ogd_state else ())
        except SourceError as exc:
            errors.append(str(exc))
    try:
        agmarknet_daily(store, days, args.commodity_id or AGMARKNET_CROPS)
    except SourceError as exc:
        errors.append(str(exc))
    if args.imd:
        try:
            import_data(store, "rainfall", url=IMD_CSV)
        except SourceError as exc:
            errors.append(str(exc))
    return errors


def run(args):
    if args.command == "serve":
        import uvicorn

        from .api import create_app

        uvicorn.run(create_app(args.data), host=args.host, port=args.port)
        return None
    if args.command == "publish-hf":
        return {"commit": publish_hf(args.data, args.repo)}
    if args.command == "verify-warning":
        receipt = json.loads(args.receipt.read_bytes())
        fingerprint = digest(json_bytes(receipt["batch"]))
        batch = receipt["batch"]
        timestamp_mismatch = "issued_at" in batch and batch["issued_at"] != receipt["issued_at"]
        if (fingerprint != receipt["sha256"] or (args.sha256 and fingerprint != args.sha256.lower())
                or batch["issued_on"] != receipt["issued_on"] or timestamp_mismatch):
            raise ValueError("Warning receipt does not match its SHA-256")
        return {"sha256": fingerprint, "verified": True}
    if args.command == "state-hf":
        from .state import remote_state

        return remote_state(args.action, args.db, args.repo)
    store = Store(args.db)
    if args.command == "health":
        return store.health()
    if args.command == "merge":
        if args.archive.resolve() == args.db.resolve():
            raise ValueError("Cannot merge an archive into itself")
        return store.merge(args.archive)
    if args.command == "site-data":
        from .site import build_site_data

        schedule = Schedule(args.msp) if args.msp else Schedule()
        return build_site_data(args.snapshot, args.out, schedule=schedule,
                               history=Store(args.history_db) if args.history_db else None,
                               benchmark=args.benchmark, crossings=args.crossings,
                               reference=args.reference, outlines=args.outlines)
    if args.command == "site-map":
        from .geo import build_district_map

        result = build_district_map(args.geojson, args.out)
        return {"output": str(args.out), "districts": len(result["districts"])}
    if args.command == "ingest":
        return import_data(store, args.source, path=args.file, url=args.url, citation=args.citation,
                           license_name=args.license, arrival_unit=args.arrival_unit,
                           day=args.report_day, commodity=args.commodity)
    if args.command == "collect-ogd":
        return ogd_prices(store, states=args.state, days=[str(day) for day in args.day])
    if args.command == "collect-agmarknet":
        return agmarknet_daily(store, args.day, args.commodity_id)
    if args.command == "collect-coordinates":
        return agmarknet_coordinates(store, args.market_id)
    if args.command == "backfill-ceda":
        return ceda_backfill(store, args.select, args.start, args.end, chunk_days=args.chunk_days,
                             refresh=args.refresh)
    if args.command == "collect-imd":
        return import_data(store, "rainfall", url=IMD_CSV)

    schedule = Schedule(args.msp) if args.msp else Schedule()
    aliases = market_aliases(args.aliases)
    now = datetime.fromisoformat(timestamp())
    today = now.astimezone(IST).date()
    if args.command in {"benchmark", "crossing-benchmark"}:
        if not args.start <= args.end <= today:
            raise ValueError("Benchmark requires start <= end <= today")
        quotes = tracker_rows(store, schedule, args.end, now, aliases)
        context = load_context(store, args.end, now, aliases)
        series = market_series(quotes)
        crossing = args.command == "crossing-benchmark"
        panel = FeaturePanel(series, context, schedule, lag_days=args.lag_days, crossing_features=crossing)
        rows = panel.examples(args.start, args.end, stride=args.stride, include_unobserved=crossing)
        if crossing:
            from .crossings import crossing_report, evaluate_crossings

            result = evaluate_crossings(rows, end=args.end)
            render_report = crossing_report
        else:
            result = evaluate(rows, include_graph=args.graph)
            render_report = benchmark_report
        coverage = [
            {"state": state, "district": district, "commodity": crop,
             "markets": len({row["market_id"] for row in rows}), "market_days": len(rows),
             "arrival_matched_days": sum(row["pair_arrivals_qtl"] is not None for row in rows)}
            for (state, district, crop), rows in sorted(by_key(
                [row for row in series if row["day"] >= str(args.start)],
                ("state", "district", "commodity"),
            ).items())
        ]
        result["metadata"] = {
            "start": str(args.start), "end": str(args.end), "origin_stride_days": args.stride,
            "simulated_price_reporting_lag_days": args.lag_days, "source_archive_cutoff": timestamp(now),
            "market_price_vintage": "latest snapshot with simulated reporting lag",
            "area_pairs": len(panel.timelines), "msp_schedule_sha256": digest(json_bytes(schedule.rows)),
            "data_coverage": coverage,
            "source_counts": dict(Counter(row["source"] for row in series if row["day"] >= str(args.start))),
            "context_counts": {kind: len(rows) for kind, rows in context.items()},
            "quality_excluded_quote_rows": sum(row["quality_excluded"] for row in quotes
                                               if row["day"] >= str(args.start)),
        }
        atomic_json(args.out, result)
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(render_report(result), encoding="utf-8")
        return {"output": str(args.out), "report": str(args.report) if args.report else None,
                "folds": len(result["folds"]), "oof_rows": len(result["oof"])}
    if args.command == "issue":
        receipt = issue(store, schedule, aliases, training_start=args.training_start, lag_days=args.lag_days)
        return receipt or {"issued": False, "reason": "No eligible recent mandi-crop quotes"}

    errors = []
    if args.command == "daily":
        errors = collect_daily(store, args, today)
        issue(store, schedule, aliases)
        now = datetime.fromisoformat(timestamp())
        today = now.astimezone(IST).date()
    as_of = getattr(args, "as_of", None) or today
    if as_of > today:
        raise ValueError("Snapshot day cannot be in the future")
    # Retrospective exports use the latest archived revisions, restricted by the
    # observation date. Live outcomes apply their own historical lock time.
    quotes = tracker_rows(store, schedule, as_of, now, aliases)
    score_rows, score_summary = score_warnings(store, schedule, aliases, as_of,
                                               min(now, end_of_day(as_of)))
    context = load_context(store, as_of, now, aliases)
    benchmark = json.loads(args.benchmark.read_bytes()) if args.benchmark else None
    manifest = export_snapshot(
        args.out, rows=quotes, schedule=schedule, context=context,
        warnings=store.warnings(as_of), score_rows=score_rows, score_summary=score_summary,
        health=store.health(), as_of=as_of, cutoff=now, recent_days=args.recent_days,
        benchmark=benchmark, title=args.title,
    )
    return {"manifest": str(args.out / "manifest.json"), "snapshot": manifest["snapshot"],
            "latest_report_day": manifest["latest_report_day"], "collection_errors": errors}


def main():
    cli = parser()
    try:
        result = run(cli.parse_args())
        if result is not None:
            print_json(result)
    except (OSError, SourceError, ValueError) as exc:
        cli.exit(1, f"{cli.prog}: {exc}\n")
    if isinstance(result, dict) and result.get("collection_errors"):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
