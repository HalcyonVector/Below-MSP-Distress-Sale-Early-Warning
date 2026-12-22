"""Network and file collectors. Raw responses are kept before publishing derived data."""

import csv
import io
import json
import os
import time
from collections import defaultdict
from datetime import date, timedelta
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

from .normalize import context_rows, market_rows

OGD_RESOURCE = "9ef84268-d588-465a-a308-a864a43d0070"
OGD_URL = f"https://api.data.gov.in/resource/{OGD_RESOURCE}"
AGMARKNET = "https://agmarknet.gov.in/daily-price-and-arrival-report"
AGMARKNET_API = "https://api.agmarknet.gov.in/v1/dashboard-data/"
AGMARKNET_PROFILE = "https://api.agmarknet.gov.in/v1/market-profile-categorywise"
CEDA_PORTAL = "https://agmarknet.ceda.ashoka.edu.in/"
CEDA_API = f"{CEDA_PORTAL}api"
CEDA_LICENSE = "CEDA data portal terms (non-commercial; attribution required)"
CEDA_ROW_LIMIT = 1000
CEDA_LIMIT_ERROR = "CEDA response reached its 1000-row download limit"
GODL = "Government Open Data License - India"
IMD_CATALOGUE = "https://nwdp.nwic.gov.in/dataset/rainfall-daily-imd/resource/8752174f-1d17-4aaf-8058-2eb396f50157"
IMD_CSV = (
    "https://nwdp.nwic.gov.in/dataset/9380580f-9bf0-4708-9773-0cea3cbc595a/"
    "resource/8752174f-1d17-4aaf-8058-2eb396f50157/download/rainfall_districtwise_daily_imd.csv"
)
FCI_WHEAT = "https://fci.gov.in/statistical-data/wheat"

IMPORTS = {
    "agmarknet": (AGMARKNET, "Agmarknet report terms", None),
    "ogd": (OGD_URL, GODL, None),
    "ceda": (CEDA_PORTAL, CEDA_LICENSE, "tonne"),
    "rainfall": (IMD_CATALOGUE, "License not supplied by catalogue", None),
    "procurement": (FCI_WHEAT, "See publisher terms", None),
    "centre": (None, "See publisher terms", None),
    "harvest": (None, "See publisher terms", None),
    "coordinates": (None, "See publisher terms", None),
}


class SourceError(RuntimeError):
    pass


class DownloadLimit(SourceError):
    pass


def retry_delay(response):
    ceda_limit = response.status_code == 429 and response.url.host == "agmarknet.ceda.ashoka.edu.in"
    if ceda_limit:
        try:
            return max(0, float(response.json()["retryAfter"]) / 1000)
        except (ValueError, KeyError, TypeError):
            pass
    header = response.headers.get("Retry-After", "")
    if header.isdecimal():
        return int(header)
    return 300 if ceda_limit else 0


def safe_url(url):
    parts = urlsplit(str(url))
    fields = {"format", "offset", "limit", "state_id", "district_id", "commodity_id",
              "from", "to", "date", "market_id", "category_id", "subcategory_id"}
    query = [(key, val) for key, val in parse_qsl(parts.query)
             if key in fields or key.startswith("filters[")]
    return urlunsplit((parts.scheme, parts.hostname or "", parts.path, urlencode(query), ""))


class Collector:
    def __init__(self, store, interval=1.5, timeout=45):
        self.store = store
        self.interval = interval
        self.next_request = 0.0
        self.client = httpx.Client(
            timeout=timeout, follow_redirects=True,
            headers={"User-Agent": f"BelowMSP/0.1 ({os.getenv('SOURCE_CONTACT', 'research data collector')})"},
        )

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.client.close()

    def request(self, method, url, **options):
        for attempt in range(3):
            time.sleep(max(0, self.next_request - time.monotonic()))
            self.next_request = time.monotonic() + self.interval
            try:
                response = self.client.request(method, url, **options)
            except httpx.RequestError as exc:
                if attempt == 2:
                    raise SourceError(f"Network failure ({type(exc).__name__})") from None
            else:
                if response.status_code not in {429, 500, 502, 503, 504} or attempt == 2:
                    return response
                retry_after = retry_delay(response)
                if retry_after > 60:
                    return response
                self.next_request = max(self.next_request, time.monotonic() + retry_after)
            self.next_request = max(self.next_request, time.monotonic() + 2 ** attempt)
        raise AssertionError("unreachable")

    def fetch(self, source, url, license_name, parser, *, method="GET", **options):
        response = None
        try:
            response = self.request(method, url, **options)
            if not response.is_success:
                delay = retry_delay(response)
                if response.status_code == 429 and delay:
                    raise SourceError(f"HTTP 429 from {safe_url(url)}. Retry after {delay:.0f} seconds.")
                raise SourceError(f"HTTP {response.status_code} from {safe_url(url)}")
            records, rejected, detail = parser(response.content)
        except (ValueError, KeyError, TypeError, SourceError) as exc:
            # HTTP client errors can contain the request URL and credentials.
            error = str(exc) if isinstance(exc, SourceError) else "Upstream response did not match the expected schema"
            self.store.record(source, safe_url(url), license_name,
                              response.content if response is not None else None, [], error=error)
            if isinstance(exc, SourceError):
                raise
            raise SourceError(error) from None
        return self.store.record(source, safe_url(response.url), license_name, response.content,
                                 records, rejected=rejected, detail=detail)


def read_records(raw, *, key=None):
    content = raw.decode("utf-8-sig")
    if content.lstrip().startswith(("[", "{")):
        payload = json.loads(content)
        if key is not None:
            payload = payload[key]
        elif isinstance(payload, dict):
            payload = payload["records"] if "records" in payload else payload["data"]
        if not isinstance(payload, list) or any(not isinstance(row, dict) for row in payload):
            raise ValueError("expected an array of records")
        return payload
    reader = csv.DictReader(io.StringIO(content))
    if not reader.fieldnames or len(reader.fieldnames) < 2:
        raise ValueError("expected tabular CSV or JSON")
    return list(reader)


def normalized(rows, converter):
    accepted, conflicts, errors = {}, set(), {}
    rejected = 0
    for row in rows:
        try:
            records = converter(row)
        except (TypeError, KeyError, ValueError) as exc:
            reason = str(exc) if type(exc) is ValueError else "missing or malformed field"
            if len(errors) < 12 or reason in errors:
                errors[reason[:120]] = errors.get(reason[:120], 0) + 1
            rejected += 1
            continue
        for kind, key, payload in records:
            identity = kind, key
            previous = accepted.get(identity)
            if previous is not None and previous != payload:
                conflicts.add(identity)
            accepted[identity] = payload
    for key in conflicts:
        del accepted[key]
    if conflicts:
        errors["conflicting rows with the same source identity"] = len(conflicts)
        rejected += len(conflicts)
    if rows and not accepted and rejected:
        raise SourceError(f"No usable observations ({rejected} rejected)")
    return [(kind, key, row) for (kind, key), row in accepted.items()], rejected, (
        json.dumps(errors, sort_keys=True) if errors else None
    )


def market_converter(source, *, arrival_unit=None, day=None, commodity=None):
    def convert(row):
        if source == "ceda":
            row = {**row, **{target: row[key] for key, target in (
                ("t", "day"), ("cmdty", "commodity"), ("p_modal", "modal_price"), ("qty", "quantity"),
                ("p_min", "min_price"), ("p_max", "max_price"),
            ) if key in row}}
        return market_rows(row, default_arrival_unit=arrival_unit, default_day=day,
                           default_commodity=commodity)
    return convert


def import_data(store, source, *, path=None, url=None, citation=None, license_name=None,
                arrival_unit=None, day=None, commodity=None):
    default_citation, default_license, default_unit = IMPORTS[source]
    citation = citation or default_citation or url
    if not citation or urlsplit(citation).scheme not in {"http", "https"}:
        raise SourceError("A public source citation URL is required")
    license_name = license_name or default_license
    convert = (market_converter(source, arrival_unit=arrival_unit or default_unit,
                                day=day, commodity=commodity)
               if source in {"ogd", "agmarknet", "ceda"}
               else lambda row: context_rows(source, row))

    def parser(content):
        return normalized(read_records(content), convert)

    if url:
        with Collector(store) as collector:
            return collector.fetch(source, url, license_name, parser)
    raw = path.read_bytes()
    try:
        rows, rejected, detail = parser(raw)
    except (ValueError, SourceError, KeyError, TypeError):
        error = "Input is unreadable or contains no valid rows"
        store.record(source, safe_url(citation), license_name, raw, [], error=error)
        raise SourceError(error) from None
    return store.record(source, safe_url(citation), license_name, raw, rows,
                        rejected=rejected, detail=detail)


def ogd_prices(store, *, states=(), days=(), limit=1000):
    key = os.getenv("DATA_GOV_IN_API_KEY")
    if not key:
        message = "Set DATA_GOV_IN_API_KEY to collect the data.gov.in feed"
        store.record("ogd", OGD_URL, GODL, None, [], error=message)
        raise SourceError(message)
    if not 1 <= limit <= 1000:
        raise ValueError("page size must be between 1 and 1000")
    results, failures = [], []
    with Collector(store) as collector:
        for state in states or [None]:
            for day in days or [None]:
                try:
                    results.extend(ogd_pages(collector, key, state, day, limit))
                except SourceError as exc:
                    failures.append(str(exc))
    if failures:
        raise SourceError(f"{len(failures)} data.gov.in partitions failed. {failures[0]}")
    return results


def ogd_pages(collector, key, state, day, limit):
    offset = 0
    seen = set()
    while True:
        params = {"api-key": key, "format": "json", "offset": offset, "limit": limit}
        if state:
            params["filters[state]"] = state
        if day:
            params["filters[arrival_date]"] = date.fromisoformat(day).strftime("%d/%m/%Y")
        count, total = 0, None

        def parse(raw):
            nonlocal count, total
            payload = json.loads(raw)
            rows = payload["records"]
            count, total = len(rows), int(payload["total"]) if "total" in payload else None
            if (not count and total is not None and offset < total) or offset >= 10_000:
                raise SourceError("data.gov.in returned an incomplete page. Reduce the state/date partition.")
            signature = tuple(sorted(json.dumps(row, sort_keys=True) for row in rows))
            if signature in seen and count:
                raise SourceError("data.gov.in repeated a page")
            seen.add(signature)
            return normalized(rows, market_converter("ogd"))

        result = collector.fetch("ogd", OGD_URL, GODL, parse, params=params)
        yield result
        offset += count
        if not count or (total is not None and offset >= total) or (total is None and count < limit):
            break


def ceda_backfill(store, selections, start, end, *, chunk_days=366, refresh=False):
    """Pull daily market downloads from the public Agri-Market data portal."""
    results, failures = [], []
    if start > end or not 1 <= chunk_days <= 1461:
        raise ValueError("Backfill requires valid dates and a chunk size of 1 to 1461 days")
    completed = {} if refresh else ceda_completed_ranges(store, selections)
    with Collector(store, interval=2, timeout=120) as collector:
        for state, district, commodity in selections:
            cursor = start
            while cursor <= end:
                last = min(cursor + timedelta(days=chunk_days - 1), end)
                for endpoint in ("prices", "quantities"):
                    try:
                        selection = state, district, commodity
                        downloaded = completed.get((selection, endpoint), ())
                        for window_start, window_end in missing_dates(cursor, last, downloaded):
                            results.extend(ceda_slice(collector, endpoint, selection,
                                                      window_start, window_end, refresh))
                    except SourceError as exc:
                        if str(exc).startswith("HTTP 429"):
                            raise SourceError(f"{exc} Completed chunks are saved. Rerun the same selection.") from None
                        failures.append(str(exc))
                cursor = last + timedelta(days=1)
    if failures:
        raise SourceError(f"{len(failures)} CEDA requests failed. {failures[0]}")
    return results


def ceda_completed_ranges(store, selections):
    completed = defaultdict(list)
    scope_fields = ("state_id", "district_id", "commodity_id")
    for url in store.completed_urls("ceda"):
        endpoint = urlsplit(url)
        if endpoint.hostname != urlsplit(CEDA_API).hostname or endpoint.path not in {
            "/api/prices", "/api/quantities"
        }:
            continue
        filters = parse_qs(endpoint.query)
        if not all(name in filters for name in (*scope_fields, "from", "to")):
            continue
        selection = tuple(int(filters[name][0]) for name in scope_fields)
        if selection not in selections:
            continue
        status, payload = store.cached_response("ceda", url, limit_error=CEDA_LIMIT_ERROR)
        if status == "ok" and len(read_records(payload, key="data")) < CEDA_ROW_LIMIT:
            completed[(selection, endpoint.path.rsplit("/", 1)[-1])].append(
                (date.fromisoformat(filters["from"][0]), date.fromisoformat(filters["to"][0]))
            )
    return completed


def missing_dates(start, end, completed):
    one_day = timedelta(days=1)
    cursor = start
    for first, last in sorted(completed):
        if last < cursor:
            continue
        if first > end:
            break
        if first > cursor:
            yield cursor, first - one_day
        cursor = max(cursor, last + one_day)
        if cursor > end:
            return
    if cursor <= end:
        yield cursor, end


def ceda_slice(collector, endpoint, selection, start, end, refresh):
    state, district, commodity = selection
    filters = {"state_id": state, "district_id": district, "commodity_id": commodity}
    query = urlencode({**filters, "from": start, "to": end})
    url = f"{CEDA_API}/{endpoint}?{query}"
    body = {**filters, "start_date": str(start), "end_date": str(end),
            "calculation_type": "d", "chart_type": "datadownload", "data_type": "m"}

    def parse(raw):
        rows = read_records(raw, key="data")
        if len(rows) >= CEDA_ROW_LIMIT:
            raise DownloadLimit(CEDA_LIMIT_ERROR)
        return normalized(rows, market_converter("ceda", arrival_unit="tonne"))

    cached = None if refresh else collector.store.cached_response(
        "ceda", safe_url(url), limit_error=CEDA_LIMIT_ERROR
    )
    if cached is None:
        try:
            yield collector.fetch("ceda", url, CEDA_LICENSE, parse, method="POST", json=body)
            return
        except DownloadLimit:
            pass
    elif cached[0] == "ok" and len(read_records(cached[1], key="data")) < CEDA_ROW_LIMIT:
        return

    if start == end:
        raise SourceError(f"{CEDA_LIMIT_ERROR} for a single day at {safe_url(url)}")
    middle = start + (end - start) // 2
    yield from ceda_slice(collector, endpoint, selection, start, middle, refresh)
    yield from ceda_slice(collector, endpoint, selection, middle + timedelta(days=1), end, refresh)


def agmarknet_daily(store, days, commodity_ids):
    """Collect the public market-details dashboard at its reported daily grain."""
    results, failures = [], []
    with Collector(store) as collector:
        for day in days:
            for commodity in commodity_ids:
                try:
                    results.extend(agmarknet_pages(collector, day, commodity))
                except SourceError as exc:
                    failures.append(str(exc))
    if failures:
        raise SourceError(f"{len(failures)} Agmarknet day/crop requests failed. {failures[0]}")
    return results


def agmarknet_pages(collector, day, commodity):
    page, total_pages = 1, 1
    seen = set()
    while page <= total_pages:
        body = {"dashboard": "market_details_sp", "commodity": [int(commodity)],
                "date": str(day), "page": page, "limit": 500, "format": "json"}
        url = f"{AGMARKNET_API}?{urlencode({'date': day, 'commodity_id': commodity, 'offset': page})}"

        def parse(raw):
            nonlocal total_pages
            payload = json.loads(raw)
            if payload["status"] != "success":
                raise SourceError("Agmarknet market details dashboard returned an error")
            pagination = payload["pagination"]
            if int(pagination["current_page"]) != page:
                raise SourceError("Agmarknet returned an unexpected page number")
            total_pages = int(pagination["total_pages"])
            rows = payload["data"]["records"]
            signature = tuple(row["mkt_id"] for row in rows)
            if signature and signature in seen:
                raise SourceError("Agmarknet repeated a page")
            seen.add(signature)
            rows = [row for row in rows if row["status"] == "Reported Markets"]

            def convert(row):
                return market_rows({
                    "day": str(day), "state": row["state_name"], "district": row["district_name"],
                    "market": row["mkt_name"], "commodity": row["cmdt_name"],
                    "publisher_market_id": row["mkt_id"],
                    "modal_price": row["modal_price_wt"], "price_unit": row["unit_name_price"],
                    "arrivals": row["arrival_qty"], "arrival_unit": row["unit_name_arrival"],
                })

            return normalized(rows, convert)

        yield collector.fetch("agmarknet_dashboard", url, "Agmarknet report terms",
                              parse, method="POST", json=body)
        page += 1


def agmarknet_coordinates(store, market_ids):
    results = []
    with Collector(store) as collector:
        for market_id in sorted(set(market_ids)):
            params = {"category_id": 1, "subcategory_id": 1, "market_id": market_id}

            def parse(raw):
                rows = json.loads(raw)["records"]["data"] or []
                candidates = [row for row in rows if row.get("latitude") and row.get("longitude")]

                def convert(row):
                    latitude, longitude = float(row["latitude"]), float(row["longitude"])
                    if not (6 <= latitude <= 38 and 67 <= longitude <= 99):
                        raise ValueError("market coordinates fall outside the expected geographic bounds")
                    return context_rows("coordinates", {
                        "state": row["state_name"], "district": row["district_name"],
                        "market": row["mkt_name"], "latitude": latitude, "longitude": longitude,
                    })

                return normalized(candidates, convert)

            results.append(collector.fetch("agmarknet_profile", AGMARKNET_PROFILE,
                                           "Agmarknet report terms", parse, params=params))
    return results
