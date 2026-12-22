"""MSP eligibility, market-day reconciliation, quality checks and tracker rollups."""

from collections import defaultdict, deque
from datetime import date, timedelta
from statistics import mean, pstdev

from .normalize import REFERENCE, load_csv

SOURCE_ORDER = {"agmarknet": 0, "ogd": 1, "ceda": 2, "agmarknet_dashboard": 3}
PRICE_KEY = ("day", "market_id", "commodity", "msp_variant", "variety_key", "grade_key")
PAIR_KEY = PRICE_KEY[:3]
CRORE = 10_000_000


class Schedule:
    def __init__(self, path=REFERENCE / "msp.csv"):
        self.rows = load_csv(path)
        self.index = defaultdict(list)
        self.crops = set()
        for row in self.rows:
            value = int(row["msp_inr_qtl"])
            if value <= 0 or not row["source_url"].startswith("https://"):
                raise ValueError("MSP entries require a positive rate and a source URL")
            for field in ("starts_on", "ends_before", "published_on"):
                date.fromisoformat(row[field])
            if row["starts_on"] >= row["ends_before"]:
                raise ValueError("Invalid MSP period")
            row["msp_inr_qtl"] = value
            self.index[(row["commodity"], row["msp_variant"])].append(row)
            self.crops.add(row["commodity"])
        for periods in self.index.values():
            periods.sort(key=lambda row: row["starts_on"])
            if any(first["ends_before"] > second["starts_on"]
                   for first, second in zip(periods, periods[1:])):
                raise ValueError("Overlapping MSP entries for a crop variant")

    def match(self, crop, variant, target, known_on):
        return next((row for row in self.index.get((crop, variant), ())
                     if row["starts_on"] <= target < row["ends_before"]
                     and row["published_on"] <= known_on), None)


def by_key(rows, fields):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[field] for field in fields)].append(row)
    return groups


def preferred(row):
    return SOURCE_ORDER.get(row["source"], 99)


def reconcile(prices, arrivals, schedule, *, known_on, aliases=None):
    """Pick a single reporting grain per crop/market/day, retaining coverage gaps."""
    aliases = aliases or {}
    def canonical(row):
        market_id = aliases.get(row["market_id"], row["market_id"])
        return {**row, "market_id": market_id, "district": market_id.split("/")[1]}

    prices = [canonical(row) for row in prices if row["commodity"] in schedule.crops]
    arrivals = [canonical(row) for row in arrivals if row["commodity"] in schedule.crops]
    arrival_index = by_key(arrivals, PRICE_KEY)
    arrival_groups = by_key(arrivals, PAIR_KEY + ("source",))
    source_groups = by_key(prices, PAIR_KEY + ("source",))
    possible = defaultdict(list)
    for group, price_rows in source_groups.items():
        same_key = by_key(price_rows, PRICE_KEY)
        grain = []
        for key, entries in same_key.items():
            row = dict(entries[-1])
            threshold = schedule.match(row["commodity"], row["msp_variant"], row["day"], known_on)
            exclusion = None
            if len({entry["modal_price"] for entry in entries}) > 1:
                exclusion = "ambiguous_price"
            elif row["grade_status"] == "ineligible":
                exclusion = "grade_ineligible"
            elif threshold is None:
                exclusion = "unresolved_variant" if not row["msp_variant"] else "msp_unavailable"

            matches = arrival_index.get(key, [])
            if row["source"] == "agmarknet_dashboard":
                matches = [match for match in matches if match["source"] == row["source"]]
            else:
                matches = [match for match in matches if match["source"] != "agmarknet_dashboard"]
            if not matches and len(same_key) == 1 and row["source"] == "ceda":
                # The CEDA price download exposes variety. Its quantity download is
                # aggregated to commodity-market-day. One price stratum must represent it.
                matches = [
                    match for match in arrival_groups.get(group, ())
                    if not match["variety_key"] and not match["grade_key"]
                    and match["msp_variant"] == row["msp_variant"]
                ]
            matches = sorted(matches, key=lambda match: (match["source"] != row["source"], preferred(match)))
            arrival = matches[0] if matches else None
            if arrival is not None:
                peers = [match["arrivals_qtl"] for match in matches if match["source"] == arrival["source"]]
                if len(set(peers)) > 1:
                    arrival = None
            gap = threshold["msp_inr_qtl"] - row["modal_price"] if not exclusion else None
            row.update(
                eligible=exclusion is None, exclusion_reason=exclusion,
                msp_inr_qtl=threshold["msp_inr_qtl"] if threshold else None,
                season=threshold["season"] if threshold else None,
                season_family=threshold["season_family"] if threshold else None,
                season_starts_on=threshold["starts_on"] if threshold else None,
                msp_source_url=threshold["source_url"] if threshold else None,
                gap_inr_qtl=gap, below_msp=gap > 0 if gap is not None else None,
                arrivals_qtl=arrival["arrivals_qtl"] if arrival else None,
                arrival_source=arrival["source"] if arrival else None,
                arrival_raw_sha256=arrival["raw_sha256"] if arrival else None,
                arrival_source_url=arrival["source_url"] if arrival else None,
                arrival_fetched_at=arrival["fetched_at"] if arrival else None,
                arrival_license=arrival["license"] if arrival else None,
                market_day_weighted_modal=row["source"] == "agmarknet_dashboard",
            )
            grain.append(row)
        possible[group[:3]].append(grain)

    def use(grain):
        eligible = [row for row in grain if row["eligible"]]
        matched = [row for row in eligible if row["arrivals_qtl"] is not None]
        return (not bool(matched), not bool(eligible), preferred(grain[0]))

    rows = [row for choices in possible.values() for row in min(choices, key=use)]
    return sorted(rows, key=lambda row: tuple(row[key] for key in PRICE_KEY))


def quality(rows):
    """Flag prolonged repeats and weak annual arrival variation using trailing reports."""
    pairs = by_key([row for row in rows if row["eligible"]], PAIR_KEY)
    series = by_key(
        [representative(group) for group in pairs.values()], ("market_id", "commodity")
    )
    flags = {}
    for key, observations in series.items():
        observations.sort(key=lambda row: row["day"])
        run = 0
        previous_day, previous_price = None, None
        volume_window = deque()
        monthly = defaultdict(lambda: [0, 0.0])
        for row in observations:
            day = date.fromisoformat(row["day"])
            price = row["modal_price"]
            skipped = previous_day is not None and (day - previous_day).days > 4
            run = run + 1 if price == previous_price and not skipped else 1
            previous_day, previous_price = day, price
            quantity = row["pair_arrivals_qtl"]
            if quantity is not None:
                volume_window.append((day, quantity))
                monthly[day.month][0] += 1
                monthly[day.month][1] += quantity
            while volume_window and (day - volume_window[0][0]).days > 364:
                old_day, old_quantity = volume_window.popleft()
                monthly[old_day.month][0] -= 1
                monthly[old_day.month][1] -= old_quantity
            month_means = [value / count for count, value in monthly.values() if count >= 3]
            flat = (len(volume_window) >= 24 and len(month_means) >= 6 and mean(month_means) > 0
                    and pstdev(month_means) / mean(month_means) < 0.05)
            flags[(row["day"], *key)] = (run >= 7, flat, skipped)
    for row in rows:
        repeat, flat, skipped = flags.get(tuple(row[key] for key in PAIR_KEY), (False, False, False))
        row.update(flag_repeated_price=repeat, flag_flat_arrivals=flat, flag_reporting_gap=skipped,
                   quality_excluded=repeat or flat)
    return rows


def representative(rows):
    """Return the observed quote at the median rank of price/MSP ratios."""
    rows = sorted(rows, key=lambda row: (row["modal_price"] / row["msp_inr_qtl"],
                                         row["msp_variant"], row["variety_key"], row["grade_key"]))
    matched = [row["arrivals_qtl"] for row in rows if row["arrivals_qtl"] is not None]
    total = sum(matched)
    selected = rows[(len(rows) - 1) // 2]
    if len(matched) == len(rows) and total > 0:
        cumulative = 0
        for row in rows:
            cumulative += row["arrivals_qtl"]
            if cumulative >= total / 2:
                selected = row
                break
    return {**selected, "pair_arrivals_qtl": total if len(matched) == len(rows) else None,
            "price_strata": len(rows)}


def market_series(rows):
    groups = by_key([row for row in rows if row["eligible"] and not row["quality_excluded"]], PAIR_KEY)
    return [representative(group) for group in groups.values()]


def summarize(rows):
    eligible = [row for row in rows if row["eligible"]]
    retained = [row for row in eligible if not row["quality_excluded"]]
    matched = [row for row in retained if row["arrivals_qtl"] is not None]
    below = [row for row in matched if row["below_msp"]]
    quantity = sum(row["arrivals_qtl"] for row in matched)
    below_quantity = sum(row["arrivals_qtl"] for row in below)
    suspect = [row for row in eligible if row["quality_excluded"]]
    all_pairs = {tuple(row[key] for key in PAIR_KEY) for row in eligible}
    suspect_pairs = {tuple(row[key] for key in PAIR_KEY) for row in suspect}
    return {
        "report_rows": len(rows),
        "eligible_price_rows": len(eligible),
        "unresolved_msp_rows": sum(row["exclusion_reason"] in {"msp_unavailable", "unresolved_variant"}
                                   for row in rows),
        "ineligible_grade_rows": sum(row["exclusion_reason"] == "grade_ineligible" for row in rows),
        "quality_excluded_rows": len(suspect),
        "arrival_matched_rows": len(matched),
        "missing_arrival_rows": len(retained) - len(matched),
        "below_msp_price_rows": sum(row["below_msp"] for row in retained),
        "retained_price_rows": len(retained),
        "arrival_match_rate": len(matched) / len(retained) if retained else None,
        "quality_flag_rate": len(suspect_pairs) / len(all_pairs) if all_pairs else None,
        "repeated_price_flag_rows": sum(row["flag_repeated_price"] for row in eligible),
        "flat_arrival_flag_rows": sum(row["flag_flat_arrivals"] for row in eligible),
        "reporting_gap_flag_rows": sum(row["flag_reporting_gap"] for row in eligible),
        "unreported_grade_rows": sum(row["grade_status"] == "unreported" for row in matched),
        "market_day_weighted_modal_rows": sum(row["market_day_weighted_modal"] for row in matched),
        "arrivals_qtl": quantity if matched else None,
        "below_msp_arrivals_qtl": below_quantity if matched else None,
        "below_msp_share": below_quantity / quantity if quantity > 0 else None,
        "shortfall_inr_crore": (sum(row["gap_inr_qtl"] * row["arrivals_qtl"] for row in below)
                                / CRORE if matched else None),
    }


def rollup(rows, fields):
    return [{**dict(zip(fields, key, strict=True)), **summarize(group)}
            for key, group in sorted(by_key(rows, fields).items())]


def market_aliases(path):
    if not path:
        return {}
    rows = load_csv(path)
    result = {}
    for row in rows:
        original, canonical = row["source_market_id"], row["market_id"]
        if original in result or original.count("/") != 2 or canonical.count("/") != 2:
            raise ValueError("Market concordance requires unique state/district/market aliases")
        if original.split("/")[0] != canonical.split("/")[0]:
            raise ValueError("Market concordance aliases must remain within a state")
        result[original] = canonical
    if any(target in result for target in result.values()):
        raise ValueError("Market concordance aliases must point directly to canonical IDs")
    return result


def tracker_rows(store, schedule, as_of, cutoff, aliases=None, *, since=None):
    prices = store.read("price", since=since, until=as_of, cutoff=cutoff)
    arrivals = store.read("arrival", since=since, until=as_of, cutoff=cutoff)
    return quality(reconcile(prices, arrivals, schedule, known_on=str(as_of), aliases=aliases))
