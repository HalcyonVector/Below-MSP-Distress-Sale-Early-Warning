"""Canonical names and unit-safe source rows."""

import csv
import math
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path

REFERENCE = Path(__file__).with_name("reference")


def slug(value):
    value = unicodedata.normalize("NFKC", str(value or "")).casefold().replace("&", " and ")
    return "_".join(re.findall(r"[^\W_]+", value))


def load_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


COMMODITIES = {
    slug(row["alias"]): (row["commodity"], row["msp_variant"])
    for row in load_csv(REFERENCE / "commodity_aliases.csv")
}
VARIANTS = {
    "paddy": {"common": "common", "paddy_common": "common", "grade_a": "grade_a"},
    "jowar": {"hybrid": "hybrid", "maldandi": "maldandi"},
    "cotton": {"medium_staple": "medium_staple", "long_staple": "long_staple"},
    "copra": {"ball": "ball", "ball_copra": "ball", "milling": "milling",
              "milling_copra": "milling"},
    "soybean": {"yellow": "yellow"},
    "jute": {"td_3": "td3", "td3": "td3", "tdn_3": "td3", "tdn3": "td3",
             "wn_3": "td3", "wn3": "td3"},
}
PLACEHOLDERS = {"", "na", "n_a", "not_available", "not_applicable", "unspecified", "none", "null", "other"}
ACCEPTABLE_GRADES = {"faq", "fair_average_quality", "standard", "standard_grade"}


def crop_identity(commodity, variety, grade):
    label = slug(commodity)
    crop, inferred = COMMODITIES.get(label, (label, ""))
    variant_map = VARIANTS.get(crop)
    grade_key = slug(grade)
    variety_key = slug(variety)
    candidates = {inferred} - {""}
    if variant_map:
        candidates.update(variant_map[key] for key in (variety_key, grade_key)
                          if key in variant_map)
    variant = next(iter(candidates)) if len(candidates) == 1 else ""
    known_grades = ACCEPTABLE_GRADES | (set(variant_map) if variant_map else set())
    grade_status = ("unreported" if grade_key in PLACEHOLDERS else
                    "compatible" if grade_key in known_grades else "ineligible")
    if crop == "groundnut" and ({"shelled", "decorticated", "kernel", "kernels"}
                                & set(variety_key.split("_"))):
        grade_status = "ineligible"
    return crop, variant if variant_map else "standard", grade_status


def state_key(value):
    key = slug(value)
    return {
        "keralam": "kerala", "orissa": "odisha", "uttaranchal": "uttarakhand",
        "nct_of_delhi": "delhi", "nct_delhi": "delhi", "pondicherry": "puducherry",
        "chattisgarh": "chhattisgarh", "andaman_and_nicobar": "andaman_and_nicobar_islands",
    }.get(key, key)


def market_key(state, district, market):
    return "/".join((state_key(state), slug(district), slug(market)))


def day_value(raw):
    raw = str(raw or "").strip()
    try:
        return date.fromisoformat(raw).isoformat()
    except ValueError:
        pass
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d %b %Y", "%d-%b-%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError("unrecognized observation date")


def number(raw):
    if raw is None or str(raw).strip().casefold() in {"", "-", "--", "na", "n/a", "null", "nr", "not reported"}:
        return None
    try:
        value = float(str(raw).replace(",", "").strip())
    except ValueError:
        raise ValueError("measurement is not numeric") from None
    if not math.isfinite(value) or value < 0:
        raise ValueError("measurement must be finite and within its allowed range")
    return value


ARRIVAL_FACTORS = {
    "t": 10, "ton": 10, "tons": 10, "tonne": 10, "tonnes": 10, "mt": 10,
    "metric_tonne": 10, "metric_tonnes": 10, "quintal": 1, "quintals": 1, "qtl": 1,
    "kg": 0.01, "kilogram": 0.01, "kilograms": 0.01,
}
PRICE_FACTORS = {
    "inr_quintal": 1, "rs_quintal": 1, "rs_per_quintal": 1, "quintal": 1,
    "inr_kg": 100, "rs_kg": 100, "inr_tonne": 0.1,
}


def get(row, *keys, default=""):
    return next((row[key] for key in keys
                 if key in row and row[key] is not None and str(row[key]).strip() != ""), default)


def market_rows(raw_row, *, default_arrival_unit=None, default_day=None,
                default_commodity=None):
    row = {slug(key): value for key, value in raw_row.items()}
    day = day_value(get(row, "report_date", "arrival_date", "price_date", "date", "day",
                        "arrival_date_dd_mm_yyyy", default=default_day))
    state = str(get(row, "state", "state_name"))
    district = str(get(row, "district", "district_name"))
    market = str(get(row, "market", "market_name", "mandi", "mandi_name", "apmc"))
    commodity = str(get(row, "commodity", "commodity_name", "commodity_disp_name",
                        default=default_commodity or ""))
    variety = str(get(row, "variety", "variety_name"))
    grade = str(get(row, "grade", "grade_name"))
    if not all(slug(value) for value in (state, district, market, commodity)):
        raise ValueError("market row requires state, district, market and commodity")

    crop, variant, grade_status = crop_identity(commodity, variety, grade)
    variety_key = slug(variety)
    grade_key = slug(grade)
    if grade_key == "fair_average_quality":
        grade_key = "faq"
    identity = [
        day, market_key(state, district, market), crop, variant,
        "" if variety_key in PLACEHOLDERS else variety_key,
        "" if grade_key in PLACEHOLDERS else grade_key,
    ]
    native_id = "|".join(identity)
    base = dict(zip(("day", "market_id", "commodity", "msp_variant", "variety_key", "grade_key"),
                    identity, strict=True))
    base.update(state=state_key(state), district=slug(district), market_name=market.strip(),
                raw_commodity=commodity, variety=variety, grade=grade, grade_status=grade_status)
    publisher_id = get(row, "publisher_market_id", "mkt_id", "market_id")
    if publisher_id != "":
        base["publisher_market_id"] = str(publisher_id)

    result = []
    price = number(get(row, "modal_price", "modal_price_rs_quintal", "modal_price_in_rs_quintal",
                       "modal_price_rs", "modal_price_inr_qtl", "mode"))
    if price is not None:
        unit = slug(get(row, "price_unit", default="inr_quintal"))
        if unit not in PRICE_FACTORS:
            raise ValueError("unknown price unit")
        if price > 0:
            factor = PRICE_FACTORS[unit]
            price_row = {**base, "modal_price": price * factor}
            for bound in ("min_price", "max_price"):
                value = number(get(row, bound, f"{bound}_rs_quintal", f"{bound}_in_rs_quintal",
                                   f"{bound}_rs"))
                price_row[bound] = value * factor if value else None
            result.append(("price", native_id, price_row))

    fixed_units = {"arrivals_quintals": "quintal", "arrival_qtl": "quintal",
                   "arrivals_tonnes": "tonne", "arrival_tonnes": "tonne",
                   "quantity_tonnes": "tonne", "arrivals_mt": "tonne"}
    unit = get(row, "arrival_unit", "quantity_unit", "unit", default=default_arrival_unit)
    value = get(row, "arrivals", "arrival", "quantity", "arrival_quantity", "arrival_qty",
                "arrival_qty_as_on", "arrival_as_on")
    for column, declared_unit in fixed_units.items():
        if get(row, column) != "":
            value, unit = row[column], declared_unit
            break
    quantity = number(value)
    if quantity is not None:
        multiplier = ARRIVAL_FACTORS.get(slug(unit))
        if multiplier is None:
            if not result:
                raise ValueError("unknown or missing arrival unit")
            result[0][2]["arrival_rejection_reason"] = "unknown_or_incompatible_unit"
        else:
            result.append(("arrival", native_id, {**base, "arrivals_qtl": quantity * multiplier}))
    if not result:
        raise ValueError("market row has neither a modal price nor an arrival quantity")
    return result


def context_rows(kind, raw_row):
    row = {slug(key): value for key, value in raw_row.items()}
    state = state_key(row.get("state") or row.get("state_name"))
    district = slug(get(row, "district", "district_name"))
    market = get(row, "market", "market_name")
    crop = crop_identity(row.get("commodity"), "", "")[0]
    known_on = get(row, "published_on", "published_at", "known_on")
    base = {"state": state, "district": district}
    if not state:
        raise ValueError("context record requires state")
    if kind == "rainfall":
        if not district:
            raise ValueError("rainfall requires district")
        day = day_value(get(row, "day", "date", "data_date", "observation_date"))
        value = number(get(row, "rainfall_mm", "rainfall", "actual_rainfall", "rainfall_actual", "daily_actual"))
        if value is None:
            raise ValueError("rainfall requires a millimetre reading")
        key = state, district, day
        normal_raw = get(row, "normal_mm", "daily_normal")
        try:
            normal = number(normal_raw)
        except ValueError:
            normal = None
        base.update(day=day, rainfall_mm=value, normal_mm=normal)
    elif kind == "procurement":
        day = day_value(get(row, "day", "date", "report_date"))
        value = number(get(row, "cumulative_tonnes"))
        if not crop or value is None:
            raise ValueError("procurement requires crop and cumulative tonnes")
        key = state, crop, day
        base.update(day=day, commodity=crop, cumulative_tonnes=value)
    elif kind == "centre":
        day = day_value(get(row, "opens_on", "day"))
        closes = day_value(get(row, "closes_on"))
        if closes < day or not all((district, market, crop)):
            raise ValueError("centre requires location, crop and a valid open/close interval")
        key = market_key(state, district, market), crop, day, slug(row.get("centre_id"))
        base.update(day=day, closes_on=closes, commodity=crop, market_id=key[0])
        coverage_start = get(row, "coverage_starts_on")
        coverage_end = get(row, "coverage_ends_on")
        if bool(coverage_start) != bool(coverage_end):
            raise ValueError("Centre registry coverage requires both boundary dates")
        if coverage_start:
            start, end = day_value(coverage_start), day_value(coverage_end)
            if not start <= day <= closes <= end:
                raise ValueError("The declared registry coverage must contain the centre interval")
            base.update(coverage_starts_on=start, coverage_ends_on=end)
    elif kind == "harvest":
        day = day_value(get(row, "starts_on", "day"))
        ends = day_value(get(row, "ends_on"))
        if ends < day or not crop:
            raise ValueError("harvest requires crop and a valid interval")
        key = state, district, crop, day
        base.update(day=day, ends_on=ends, commodity=crop)
    else:
        day = day_value(get(row, "effective_on", default="2000-01-01"))
        latitude, longitude = float(row["latitude"]), float(row["longitude"])
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180 and district and market):
            raise ValueError("market coordinates require a valid location and coordinate pair")
        key = (market_key(state, district, market),)
        base.update(day=day, market_id=key[0], latitude=latitude, longitude=longitude)
    base["published_on"] = day_value(known_on) if known_on else None
    return [(kind, "|".join(key), base)]
