"""Forecast-time feature assembly for both historical replay and live issuance."""

from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import date, datetime, timedelta
from statistics import mean, pstdev

import numpy as np
from sklearn.neighbors import BallTree

from .store import IST
from .tracker import by_key

HORIZONS = (7, 14)
CONTEXT = ("rainfall", "procurement", "centre", "harvest", "coordinates")
REGULAR_FEATURES = (
    "price", "msp", "signed_gap", "relative_gap", "age_days", "price_change_7d",
    "price_change_28d", "days_reported_7d", "arrivals_7d_qtl", "arrival_surge",
    "neighbor_relative_gap", "neighbor_count", "harvest_day", "rain_anomaly_mm",
    "procurement_open", "procurement_tonnes_per_day", "target_msp",
    "annual_sin", "annual_cos",
)
GRAPH_FEATURES = ("graph_relative_gap", "graph_change_7d", "graph_second_hop_gap")
CROSSING_FEATURES = (
    "target_headroom", "msp_change", "distance_in_recent_volatility",
    "relative_price_change_7d", "relative_price_change_28d",
    "recent_below_share", "past_below_share", "recent_gap_volatility",
    "recent_low_headroom", "past_report_count", "seasonal_headroom",
)
CATEGORICAL = ("commodity", "state", "msp_variant")


class Timeline:
    def __init__(self, rows):
        self.rows = sorted(rows, key=lambda row: row["day"])
        self.days = [date.fromisoformat(row["day"]) for row in self.rows]

    def window(self, first, last):
        return self.rows[bisect_left(self.days, first):bisect_right(self.days, last)]

    def last(self, day):
        index = bisect_right(self.days, day)
        return self.rows[index - 1] if index else None


def load_context(store, as_of, cutoff, aliases=None):
    aliases = aliases or {}
    return {kind: [
        {**row, "market_id": aliases.get(row["market_id"], row["market_id"])}
        if "market_id" in row else row
        for row in store.read(kind, until=as_of if kind in {"rainfall", "procurement"} else None,
                              cutoff=cutoff, versions=True)
    ] for kind in CONTEXT}


def known_rows(rows, on, *, retrieved):
    available = {}
    for row in rows:
        # Live rows have already passed the archive's actual instant cutoff.
        known = row["published_on"]
        if known is None and not retrieved:
            known = str(datetime.fromisoformat(row["fetched_at"]).astimezone(IST).date())
        if known is None or known <= str(on):
            current = available.get(row["record_id"])
            if not current or row["fetched_at"] >= current["fetched_at"]:
                available[row["record_id"]] = row
    return list(available.values())


def graph_edges(coordinates):
    codes = sorted(coordinates)
    if not codes:
        return {}
    points = np.radians([(coordinates[key]["latitude"], coordinates[key]["longitude"])
                         for key in codes])
    tree = BallTree(points, metric="haversine")
    distances, neighbors = tree.query(points, k=min(7, len(codes)))
    return {code: [(codes[j], 1 / max(10, distance * 6371))
                   for distance, j in zip(distances[i], neighbors[i], strict=True)
                   if j != i and distance * 6371 <= 150] for i, code in enumerate(codes)}


def weighted_neighbors(edges, values):
    usable = [(values[market], weight) for market, weight in edges if values.get(market) is not None]
    if not usable:
        return None
    return sum(value * weight for value, weight in usable) / sum(weight for _, weight in usable)


def available_sum(rows, field):
    values = [row[field] for row in rows if row[field] is not None]
    return sum(values) if values else None


class FeaturePanel:
    def __init__(self, markets, context, schedule, *, lag_days=1, retrieved=False,
                 crossing_features=False):
        if not 0 <= lag_days <= 6:
            raise ValueError("Historical reporting lag must be between 0 and 6 days")
        self.timelines = {key: Timeline(group)
                          for key, group in by_key(markets, ("market_id", "commodity")).items()}
        self.labels = {(row["market_id"], row["commodity"], row["day"]): row for row in markets}
        self.context = {kind: context.get(kind, ()) for kind in CONTEXT}
        self.schedule = schedule
        self.lag = timedelta(0 if retrieved else lag_days)
        self.retrieved = retrieved
        self.crossing_features = crossing_features
        self.coordinate_cache = (None, {})

    def inputs(self, origin, *, label=False, include_unobserved=False):
        cutoff = origin - self.lag
        context = {name: known_rows(rows, origin, retrieved=self.retrieved)
                   for name, rows in self.context.items()}
        rain = {key: Timeline(group) for key, group in by_key(context["rainfall"], ("state", "district")).items()}
        procurement = {key: Timeline(group) for key, group in
                       by_key(context["procurement"], ("state", "commodity")).items()}
        harvests = by_key(context["harvest"], ("state", "commodity"))
        centres = by_key(context["centre"], ("market_id", "commodity"))
        coordinates = {row["market_id"]: row for row in sorted(context["coordinates"],
                       key=lambda row: row["day"]) if row["day"] <= str(origin)}
        signature = tuple(sorted((key, row["latitude"], row["longitude"])
                                 for key, row in coordinates.items()))
        if signature != self.coordinate_cache[0]:
            self.coordinate_cache = (signature, graph_edges(coordinates))
        edges = self.coordinate_cache[1]

        active = {}
        for (market, crop), timeline in self.timelines.items():
            latest = timeline.last(cutoff)
            if latest is None:
                continue
            age = (origin - date.fromisoformat(latest["day"])).days
            latest_msp = self.schedule.match(crop, latest["msp_variant"], latest["day"], str(origin))
            if age > 7 or latest_msp is None:
                continue
            week = timeline.window(cutoff - timedelta(days=6), cutoff)
            prior_7 = timeline.last(cutoff - timedelta(days=7))
            prior_28 = timeline.last(cutoff - timedelta(days=28))
            last_year = timeline.window(cutoff - timedelta(days=370), cutoff - timedelta(days=364))
            arrivals = available_sum(week, "pair_arrivals_qtl")
            prior_arrivals = available_sum(last_year, "pair_arrivals_qtl")
            arrivals_count = sum(row["pair_arrivals_qtl"] is not None for row in week)
            prior_count = sum(row["pair_arrivals_qtl"] is not None for row in last_year)
            surge = (arrivals / arrivals_count) / (prior_arrivals / prior_count) - 1 if (
                arrivals is not None and prior_arrivals and arrivals_count >= 2 and prior_count >= 2
            ) else None
            variant = latest["msp_variant"]
            changes = []
            for prior, lag in ((prior_7, 7), (prior_28, 28)):
                usable = prior and (cutoff - date.fromisoformat(prior["day"])).days <= lag + 7
                changes.append(latest["modal_price"] - prior["modal_price"] if usable else None)
            active[(market, crop)] = {
                "market_id": market, "commodity": crop, "state": latest["state"],
                "district": latest["district"], "market_name": latest["market_name"],
                "msp_variant": variant, "origin": str(origin), "last_report_day": latest["day"],
                "price": latest["modal_price"], "msp": latest["msp_inr_qtl"],
                "signed_gap": latest["gap_inr_qtl"],
                "relative_gap": latest["gap_inr_qtl"] / latest["msp_inr_qtl"],
                "age_days": age, "price_change_7d": changes[0], "price_change_28d": changes[1],
                "days_reported_7d": len(week), "arrivals_7d_qtl": arrivals, "arrival_surge": surge,
                "persistence_probability": float(latest["below_msp"]),
                "persistence_gap": max(0, latest["gap_inr_qtl"]),
            }
            if self.crossing_features:
                recent = timeline.window(cutoff - timedelta(days=27), cutoff)
                past = timeline.window(cutoff - timedelta(days=89), cutoff)
                margins = [-quote["gap_inr_qtl"] / quote["msp_inr_qtl"] for quote in recent]
                active[(market, crop)].update(
                    recent_below_share=mean(float(quote["below_msp"]) for quote in recent),
                    past_below_share=mean(float(quote["below_msp"]) for quote in past),
                    recent_gap_volatility=pstdev(margins) if len(margins) >= 3 else None,
                    recent_low_headroom=min(margins),
                    past_report_count=len(past),
                    relative_price_change_7d=changes[0] / latest["msp_inr_qtl"] if changes[0] is not None else None,
                    relative_price_change_28d=changes[1] / latest["msp_inr_qtl"] if changes[1] is not None else None,
                )

        values, trends, district_members = defaultdict(dict), defaultdict(dict), defaultdict(list)
        for (market, crop), row in active.items():
            values[crop][market] = row["relative_gap"]
            trends[crop][market] = row["price_change_7d"]
            district_members[(row["state"], row["district"], crop)].append(market)
        graph_lag = {crop: {market: weighted_neighbors(edges.get(market, ()), quotes)
                            for market in quotes} for crop, quotes in values.items()}
        result = []
        for (market, crop), row in active.items():
            key = row["state"], crop
            candidates = [(neighbor, weight) for neighbor, weight in edges.get(market, ())
                          if neighbor in values[crop]]
            fallback = [(other, 1) for other in district_members[(row["state"], row["district"], crop)]
                        if other != market]
            spatial = candidates or fallback
            row.update(
                neighbor_relative_gap=weighted_neighbors(spatial, values[crop]),
                neighbor_count=len(spatial),
                graph_relative_gap=graph_lag[crop].get(market),
                graph_change_7d=weighted_neighbors(candidates, trends[crop]),
                graph_second_hop_gap=weighted_neighbors(candidates, graph_lag[crop]),
                harvest_day=harvest_day(harvests.get(key, ()), row["district"], origin),
                rain_anomaly_mm=rain_anomaly(rain.get((row["state"], row["district"])), origin),
                procurement_open=centre_status(centres.get((market, crop), ()), origin),
                procurement_tonnes_per_day=procurement_pace(procurement.get(key), origin),
            )
            for horizon in HORIZONS:
                target = origin + timedelta(days=horizon)
                msp = self.schedule.match(crop, row["msp_variant"], str(target), str(origin))
                if msp is None:
                    continue
                seasonal = self.timelines[(market, crop)].window(
                    target - timedelta(days=367), target - timedelta(days=361)
                )
                seasonal_quote = min(seasonal, key=lambda past: abs(
                    (date.fromisoformat(past["day"]) - target).days + 364
                ), default=None)
                observed = self.labels.get((market, crop, str(target))) if label else None
                if label and observed is None and not include_unobserved:
                    continue
                angle = 2 * np.pi * target.timetuple().tm_yday / 365.25
                extra = {}
                if self.crossing_features:
                    target_msp = msp["msp_inr_qtl"]
                    headroom = (row["price"] - target_msp) / target_msp
                    volatility = row["recent_gap_volatility"]
                    extra = {
                        "target_headroom": headroom,
                        "msp_change": (target_msp - row["msp"]) / row["msp"],
                        "distance_in_recent_volatility": headroom / max(volatility, 0.005)
                        if volatility is not None else None,
                        "seasonal_headroom": -seasonal_quote["gap_inr_qtl"] / seasonal_quote["msp_inr_qtl"]
                        if seasonal_quote else None,
                    }
                result.append({
                    **row, "horizon": horizon, "target_day": str(target),
                    "target_available_on": str(target + self.lag),
                    "target_msp": msp["msp_inr_qtl"], "season": msp["season"],
                    "season_family": msp["season_family"], "season_starts_on": msp["starts_on"],
                    "annual_sin": float(np.sin(angle)), "annual_cos": float(np.cos(angle)),
                    "seasonal_probability": float(seasonal_quote["below_msp"]) if seasonal_quote else None,
                    "seasonal_gap": max(0, seasonal_quote["gap_inr_qtl"]) if seasonal_quote else None,
                    "actual_below_msp": int(observed["below_msp"]) if observed else None,
                    "actual_gap": max(0, observed["gap_inr_qtl"]) if observed else None,
                    **extra,
                })
        return result

    def examples(self, first, last, *, stride=7, include_unobserved=False):
        if stride < 1:
            raise ValueError("Origin stride must be positive")
        rows = []
        origin = first
        while origin <= last:
            rows.extend(self.inputs(origin, label=True, include_unobserved=include_unobserved))
            origin += timedelta(days=stride)
        return rows


def harvest_day(rows, district, origin):
    active = [row for row in rows if row["district"] in {"", district}
              and row["day"] <= str(origin) <= row["ends_on"]]
    start = max(active, key=lambda row: (bool(row["district"]), row["day"]), default=None)
    return (origin - date.fromisoformat(start["day"])).days if start else None


def centre_status(rows, origin):
    if any(row["day"] <= str(origin) <= row["closes_on"] for row in rows):
        return 1
    if any(row.get("coverage_starts_on", "9999-12-31") <= str(origin)
           <= row.get("coverage_ends_on", "") for row in rows):
        return 0
    return None


def rain_anomaly(timeline, origin):
    if not timeline:
        return None
    recent = timeline.window(origin - timedelta(days=6), origin)
    paired = [row["rainfall_mm"] - row["normal_mm"] for row in recent
              if row.get("normal_mm") is not None]
    if len(paired) >= 4:
        return mean(paired)
    historic = []
    for year in (1, 2, 3):
        end = origin - timedelta(days=365 * year)
        days = timeline.window(end - timedelta(days=6), end)
        if len(days) >= 4:
            historic.append(mean(row["rainfall_mm"] for row in days))
    if len(recent) >= 4 and historic:
        return mean(row["rainfall_mm"] for row in recent) - mean(historic)
    return None


def procurement_pace(timeline, origin):
    if not timeline:
        return None
    latest = timeline.last(origin)
    if not latest:
        return None
    end = date.fromisoformat(latest["day"])
    if (origin - end).days > 21:
        return None
    previous = timeline.last(end - timedelta(days=7))
    if previous:
        days = (end - date.fromisoformat(previous["day"])).days
        increase = latest["cumulative_tonnes"] - previous["cumulative_tonnes"]
        if days <= 28 and increase >= 0:
            return increase / days
    return None
