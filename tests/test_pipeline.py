import json
from datetime import date, datetime, timedelta

import httpx
from fastapi.testclient import TestClient

from below_msp.api import create_app
from below_msp.cli import parser, run
from below_msp.features import FeaturePanel
from below_msp.model import evaluate
from below_msp.normalize import context_rows, market_rows
from below_msp import sources
from below_msp.sources import Collector, GODL, ceda_backfill, ogd_prices, retry_delay
from below_msp.store import IST, Store, digest, json_bytes
from below_msp.tracker import Schedule, market_series, summarize, tracker_rows
from below_msp.warnings import end_of_day, issue, score_warnings

SOURCE_URL = "https://example.test/sample"


def market(day, price, qty=None, **fields):
    return {"state": "Punjab", "district": "Ludhiana", "market": "Pilot APMC",
            "commodity": "Wheat", "day": str(day), "modal_price": price,
            "arrivals_tonnes": qty, **fields}


def record(store, rows, source="ceda", fetched_at=None):
    material = [item for row in rows for item in market_rows(row)]
    store.record(source, SOURCE_URL, GODL, json_bytes(rows), material, fetched_at=fetched_at)


def test_arrival_weighting_and_msp_grades(tmp_path):
    store = Store(tmp_path / "market.sqlite")
    day = date(2025, 10, 2)
    record(store, [
        market(day, 2200, 100),
        market(day, 2500, 300, market="Second APMC"),
        market(day, 2200, None, market="Third APMC"),
        market(day, 2000, 500, market="Other", grade="Below FAQ"),
        market(day, 2375, 40, market="A", commodity="Paddy", grade="Grade A"),
        market(day, 2375, 50, market="B", commodity="Paddy(Dhan)(Common)"),
        market(day, 2275, 500, market="C", commodity="Paddy"),
    ])
    rows = tracker_rows(store, Schedule(), day, None)
    wheat = summarize([row for row in rows if row["commodity"] == "wheat"])
    assert wheat["below_msp_share"] == 0.25
    assert wheat["shortfall_inr_crore"] == 0.0225
    assert wheat["missing_arrival_rows"] == 1
    paddy = summarize([row for row in rows if row["commodity"] == "paddy"])
    assert paddy["below_msp_share"] == 400 / 900
    assert paddy["eligible_price_rows"] == 2
    assert {row["msp_inr_qtl"] for row in rows if row["commodity"] == "paddy"} == {2369, 2389, None}


def test_vintage_and_identical_reporting(tmp_path):
    store = Store(tmp_path / "vintage.sqlite")
    start = date(2025, 5, 1)
    rows = [market(start + timedelta(days=index), 2000, 10) for index in range(7)]
    record(store, rows, fetched_at=end_of_day(start + timedelta(days=6)))
    record(store, [market(start, 2100, 10)], fetched_at=end_of_day(start + timedelta(days=7)))
    record(store, [market(start, 2000, 10)], fetched_at=end_of_day(start + timedelta(days=8)))
    before = store.read("price", until=start, cutoff=end_of_day(start + timedelta(days=7)))
    current = store.read("price", until=start)
    assert before[0]["modal_price"] == 2100 and current[0]["modal_price"] == 2000
    assert len(store.read("price", until=start, versions=True)) == 3
    clean = tracker_rows(store, Schedule(), start + timedelta(days=8), None)
    assert sum(row["flag_repeated_price"] for row in clean) == 1
    assert len(market_series(clean)) == 6


def test_ceda_aggregate_quantity_is_used_only_once(tmp_path):
    store = Store(tmp_path / "matched.sqlite")
    day = date(2025, 5, 1)
    record(store, [
        market(day, 2300, variety="Dara"), market(day, None, 100),
        market(day, 2000, variety="Dara", market="Other APMC"),
        market(day, 2200, variety="Lokwan", market="Other APMC"),
        market(day, None, 200, market="Other APMC"),
        market(day, 2400, 200, market="Dashboard APMC", arrivals_tonnes=None,
               arrivals=20, arrival_unit="Bales"),
    ])
    rows = tracker_rows(store, Schedule(), day, None)
    assert summarize(rows)["arrivals_qtl"] == 1000
    assert summarize(rows)["missing_arrival_rows"] == 3


def test_ogd_pagination_preserves_payload_and_redacts_key(tmp_path, monkeypatch):
    store = Store(tmp_path / "ogd.sqlite")
    offsets = []

    def handler(request):
        offset = int(request.url.params["offset"])
        offsets.append(offset)
        return httpx.Response(200, json={"total": 2, "records": [
            market("2025-05-01", 2300 + offset, market=f"Market {offset}")
        ]})

    def initialize(self, store, **options):
        self.store = store
        self.next_request = self.interval = 0
        self.client = httpx.Client(transport=httpx.MockTransport(handler))

    monkeypatch.setattr(Collector, "__init__", initialize)
    monkeypatch.setenv("DATA_GOV_IN_API_KEY", "fixture-secret")
    result = ogd_prices(store, limit=1)
    assert offsets == [0, 1]
    assert sum(page["rows"] for page in result) == 2
    assert all("fixture-secret" not in row["source_url"] for row in store.read("price"))


def test_ceda_splits_capped_ranges_and_resumes(tmp_path, monkeypatch):
    store = Store(tmp_path / "ceda.sqlite")
    first, last = date(2025, 4, 1), date(2025, 4, 4)
    calls = []

    def handler(request):
        query = json.loads(request.content)
        start, end = (date.fromisoformat(query[field]) for field in ("start_date", "end_date"))
        is_price = request.url.path.endswith("/prices")
        calls.append((is_price, start, end))
        rows = [
            {"t": str(start + timedelta(days=offset)), "cmdty": "Wheat",
             "state_name": "Punjab", "district_name": "Ludhiana", "market_name": "Pilot APMC",
             **({"p_modal": 2200} if is_price else {"qty": 10})}
            for offset in range(min(3, (end - start).days + 1))
        ]
        return httpx.Response(200, json={"data": rows})

    def initialize(self, store, **options):
        self.store = store
        self.next_request = self.interval = 0
        self.client = httpx.Client(transport=httpx.MockTransport(handler))

    monkeypatch.setattr(Collector, "__init__", initialize)
    monkeypatch.setattr(sources, "CEDA_ROW_LIMIT", 3)
    ceda_backfill(store, [(3, 41, 1)], first, last)
    assert len(calls) == 6
    assert len(store.read("price")) == len(store.read("arrival")) == 4
    assert ceda_backfill(store, [(3, 41, 1)], first, last) == []
    assert ceda_backfill(store, [(3, 41, 1)], first, last, chunk_days=3) == []
    assert len(calls) == 6


def test_ceda_uses_millisecond_cooldown():
    response = httpx.Response(
        429, headers={"Retry-After": "94054"}, json={"retryAfter": 94054},
        request=httpx.Request("POST", sources.CEDA_API + "/prices"),
    )
    assert retry_delay(response) == 94.054


def test_snapshot_warning_receipt_and_fixed_outcome(tmp_path):
    store = Store(tmp_path / "mandi.sqlite")
    schedule = Schedule()
    day = date(2026, 5, 15)
    now = datetime(2026, 5, 15, 19, tzinfo=IST)
    record(store, [market(day, 2350, 10)], fetched_at=now - timedelta(hours=1))
    receipt = issue(store, schedule, now=now)
    assert len(receipt["batch"]["predictions"]) == 2
    assert receipt["batch"]["predictions"][0]["model"] == "persistence"
    pin = receipt["sha256"]
    assert pin == digest(json_bytes(receipt["batch"]))
    assert issue(store, schedule, now=now + timedelta(minutes=1))["sha256"] == pin

    target = day + timedelta(days=7)
    record(store, [market(target, 2400, 5)], fetched_at=end_of_day(target))
    record(store, [market(target, 2600, 5)], fetched_at=end_of_day(target + timedelta(days=5)))
    evaluation_day = target + timedelta(days=6)
    rows, summary = score_warnings(store, schedule, {}, evaluation_day, end_of_day(evaluation_day))
    assert rows[0]["actual_below_msp"] is True
    assert rows[0]["actual_gap_inr_qtl"] == 185 and summary[0]["n"] == 1
    assert rows[1]["status"] == "pending"

    output = tmp_path / "public"
    args = parser().parse_args(["--db", str(store.path), "export", "--out", str(output),
                                "--as-of", str(evaluation_day)])
    result = run(args)
    with TestClient(create_app(output)) as client:
        assert client.get("/v1/manifest").json()["snapshot"] == result["snapshot"]
        assert client.get("/v1/markets", params={"state": "punjab"}).json()["total"] == 2
        assert client.get("/v1/receipts/" + str(day)).json()["sha256"] == pin
        alerts = client.get("/v1/warnings", params={"horizon": 7})
        assert alerts.status_code == 200
        assert alerts.json()["total"] == 1
        assert client.get("/v1/files/observations.parquet").content[:4] == b"PAR1"


def test_daily_issues_crossing_and_persistence_warnings(tmp_path, monkeypatch):
    from functools import partial

    from below_msp import cli

    day = date(2026, 9, 15)
    now = datetime(2026, 9, 15, 19, tzinfo=IST)
    start = date(2026, 4, 1)
    store = Store(tmp_path / "mandi.sqlite")
    prices = (2495, 2475, 2525, 2575, 2585, 2645, 2690, 2670, 2630, 2600, 2550)
    history = [market(start + timedelta(days=index), prices[index % len(prices)],
                      20 + (index // 14) % 7 * 50 + index % 11)
               for index in range((day - start).days)]
    record(store, history, fetched_at=now - timedelta(days=1))

    def collect(target_store, arguments, today):
        assert today == day
        record(target_store, [market(day, 2485, 10, market="Already below"),
                              market(day, 2585, 30, market="At MSP"),
                              market(day, 2660, 50, market="Above MSP")],
               fetched_at=now - timedelta(minutes=10))
        return []

    monkeypatch.setattr(cli, "collect_daily", collect)
    monkeypatch.setattr(cli, "timestamp", lambda: now.isoformat())
    monkeypatch.setattr(cli, "issue", partial(issue, now=now))
    output = tmp_path / "public"
    args = parser().parse_args(["--db", str(store.path), "daily", "--out", str(output)])
    result = run(args)
    assert result["collection_errors"] == []
    receipt = store.warning_on(day)
    assert receipt["sha256"] == digest(json_bytes(receipt["batch"]))
    assert issue(store, Schedule(), now=now + timedelta(minutes=1)) == receipt

    with TestClient(create_app(output)) as client:
        for horizon, method in ((7, "crossing_lightgbm"), (14, "crossing_blend")):
            response = client.get("/v1/warnings", params={"horizon": horizon})
            rows = {row["market_name"]: row for row in response.json()["rows"]}
            below = rows["Already below"]
            assert below["model"] == "persistence" and below["latest_quote_below_msp"]
            assert below["probability_below_msp"] == 1 and below["expected_gap_inr_qtl"] == 100
            for market_name in ("At MSP", "Above MSP"):
                row = rows[market_name]
                assert row["model"] == method and not row["latest_quote_below_msp"]
                assert row["target_day"] == str(day + timedelta(days=horizon))
                assert row["training_rows"] >= 50
                assert 0 < row["probability_below_msp"] < 1
                assert 0 <= row["expected_gap_inr_qtl"] < row["target_msp"]


def test_benchmark_uses_exact_targets_and_earlier_label_cutoffs(tmp_path):
    start = date(2024, 3, 10)
    end = start + timedelta(days=510)
    store = Store(tmp_path / "benchmark.sqlite")
    schedule = Schedule()
    rows = [market(start + timedelta(days=index), 2100 + 55 * ((index + phase) % 9),
                   20 + 15 * ((index // 32) % 6) + index % 15, market=name)
            for index in range(511) if index % 13 != 0
            for name, phase in (("Pilot APMC", 0), ("Neighbor APMC", 2))]
    record(store, rows)
    quotes = market_series(tracker_rows(store, schedule, end, None))
    coordinates = [
        {"market_id": f"punjab/ludhiana/{market_id}", "latitude": 30.85, "longitude": longitude,
         "day": "2024-03-09", "record_id": market_id, "published_on": "2024-03-09",
         "fetched_at": "2024-03-09T00:00:00Z"}
        for market_id, longitude in (("pilot_apmc", 75.8), ("neighbor_apmc", 75.9))
    ]
    panel = FeaturePanel(quotes, {"coordinates": coordinates}, schedule, lag_days=1)
    examples = panel.examples(start, end, stride=3)
    assert any(row["graph_second_hop_gap"] is not None for row in examples)
    for row in examples:
        origin = date.fromisoformat(row["origin"])
        assert date.fromisoformat(row["last_report_day"]) < origin
        target = date.fromisoformat(row["target_day"])
        assert target == origin + timedelta(days=row["horizon"])
        assert panel.labels[(row["market_id"], row["commodity"], row["target_day"])]
    results = evaluate(examples, include_graph=True)
    assert json_bytes(results)
    assert {"persistence", "seasonal_naive", "logistic", "lightgbm", "graph_mlp"} <= {
        row["model"] for row in results["metrics"]
    }
    for fold in results["folds"]:
        expected = sum(row["horizon"] == fold["horizon"]
                       and row["target_available_on"] < fold["first_issue"] for row in examples)
        assert expected == fold["train_rows"]
    common = [row for row in results["comparison"] if row["cohort"] == "all" and row["method_set"] == "all"]
    for horizon in (7, 14):
        scored = [row for row in common if row["horizon"] == horizon]
        assert len(scored) == 5
        assert len({row["n"] for row in scored}) == 1


def test_context_temporal_availability():
    row = {"state": "Punjab", "district": "Ludhiana", "market": "Pilot APMC",
           "commodity": "Wheat", "opens_on": "2026-04-10", "closes_on": "2026-05-31",
           "published_on": "2026-04-02", "coverage_starts_on": "2026-04-01",
           "coverage_ends_on": "2026-06-15"}
    _, native_id, payload = context_rows("centre", row)[0]
    from below_msp.features import centre_status, known_rows

    named = {**payload, "record_id": native_id, "fetched_at": "2026-06-17T15:00:00Z"}
    assert known_rows([named], date(2026, 4, 1), retrieved=False) == []
    assert centre_status([named], date(2026, 4, 7)) == 0
    assert centre_status([named], date(2026, 4, 10)) == 1
    assert centre_status([named], date(2026, 6, 18)) is None


def test_merge_copies_fetches_once(tmp_path):
    source = Store(tmp_path / "source.sqlite")
    record(source, [market("2025-04-02", 2400, 10)])
    target = Store(tmp_path / "target.sqlite")
    first = target.merge(tmp_path / "source.sqlite")
    again = target.merge(tmp_path / "source.sqlite")
    assert first["fetch"] == 1 and first["observation"] >= 1
    assert again == {"fetch": 0, "observation": 0, "raw": 0}
    assert len(target.read("price")) == len(source.read("price"))


def test_district_match_resolves_renames_and_shared_names():
    from below_msp.geo import match_districts

    outlines = {"districts": [
        {"slug": "aurangabad", "c": (330, 280)}, {"slug": "aurangabad", "c": (150, 390)},
        {"slug": "gaya", "c": (335, 275)}, {"slug": "jalna", "c": (160, 385)}, {"slug": "allahabad", "c": (285, 245)},
    ]}
    index, unmatched = match_districts(outlines, [
        ("bihar", "aurangabad"), ("bihar", "gaya"), ("maharashtra", "chattrapati_sambhajinagar"),
        ("maharashtra", "jalna"), ("uttar_pradesh", "prayagraj"), ("goa", "nowhere"),
    ])
    assert index["bihar/aurangabad"] == 0
    assert index["maharashtra/chattrapati_sambhajinagar"] == 1
    assert index["uttar_pradesh/prayagraj"] == 4
    assert unmatched == ["goa/nowhere"]
