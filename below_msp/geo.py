"""District outlines for the tracker page.

Reads the geoBoundaries India ADM2 GeoJSON (ODbL 1.0), projects it to a fixed
SVG frame, simplifies it, and keys each outline to the state and district slugs
the tracker uses. geoBoundaries carries district names only, so a name shared
by districts in two states is assigned by distance to the other districts that
the tracker places in each state.
"""

import difflib
import json
import math
from pathlib import Path

from .normalize import slug

LON0, LON1, LAT0, LAT1 = 68.0, 97.5, 6.5, 37.2
WIDTH = 600.0
KX = WIDTH / ((LON1 - LON0) * math.cos(math.radians(22)))
HEIGHT = round((LAT1 - LAT0) * KX, 1)
TOLERANCE = 0.55

# Tracker spellings that differ from the 2021 boundaries: renamed districts map to
# their old name, districts created after 2021 map to the district they came from.
ALIASES = {
    "ananthapuramu": "anantapur", "spsr_nellore": "sri_potti_sriramulu_nellore", "vijayanagaram": "vizianagaram",
    "ysr_kadapa": "kadapa_ysr", "anakapally": "visakhapatnam", "bapatla": "guntur", "palnadu": "guntur",
    "dr_b_r_a_konaseema": "east_godavari", "kakinada": "east_godavari", "eluru": "west_godavari",
    "nandyal": "kurnool", "ntr": "krishna", "parvathipuram_manyam": "vizianagaram", "sri_sathya_sai": "anantapur",
    "dantewada": "dakshin_bastar_dantewada", "kanker": "uttar_bastar_kanker",
    "khairagarh_chhuikhadan_gandai": "rajnandgaon", "mohla_manpur_ambagarh_chouki": "rajnandgaon",
    "manendragarh_chirmiri_bhartpur": "koriya", "sarangarh_bilaigarh": "raigarh",
    "botad": "bhavnagar", "dahod": "dohad", "mehsana": "mahesana", "vadodara_baroda": "vadodara",
    "belagavi": "belgaum", "bengaluru": "bangalore", "bengaluru_rural": "bangalore_rural",
    "kalaburagi": "gulbarga", "mysuru": "mysore", "shivamogga": "shimoga", "vijayanagara": "bellary",
    "vijayapura": "bijapur", "agar_malwa": "agar", "khandwa": "khandwa_east_nimar",
    "khargone": "khargone_west_nimar", "maihar": "satna", "mauganj": "rewa", "narmadapuram": "hoshangabad",
    "narsinghpur": "narsimhapur", "niwadi": "niwari", "pandhurna": "chhindwara", "singroli": "singrauli",
    "ahilyanagar": "ahmadnagar", "amarawati": "amravati", "beed": "bid",
    "chattrapati_sambhajinagar": "aurangabad", "dharashiv": "osmanabad", "raigad": "raigarh",
    "nowarangpur": "nabarangapur", "nawanshahr": "shahid_bhagat_singh_nagar",
    "deedwana_kuchaman": "nagaur", "deeg": "bharatpur", "khairthal_tijara": "alwar",
    "bhadradri_kothagudem": "bhadradri", "bhupalapally": "jayashankar", "jogulamba_gadwal": "jogulamba",
    "amroha": "jyotiba_phule_nagar", "ayodhya": "faizabad", "badaun": "budaun",
    "bhadohi_sant_ravi_nagar": "sant_ravidas_nagar_bhadohi", "hathras": "mahamaya_nagar",
    "jalaun_orai": "jalaun", "kasganj": "kanshiram_nagar", "khiri_lakhimpur": "kheri", "lakhimpur": "kheri",
    "mau_maunathbhanjan": "mau", "prayagraj": "allahabad", "medinipur_w": "paschim_medinipur",
    "alluri_sitharama_raju": "visakhapatnam", "sakti": "janjgir_champa", "mahendragarh_narnaul": "mahendragarh",
    "pondicherry": "puducherry", "asifabad": "komaram_bheem",
    "thiruppur": "tiruppur", "kanpur": "kanpur_nagar", "delhi": "new_delhi",
}


def _xy(lon, lat):
    return (lon - LON0) * WIDTH / (LON1 - LON0), (LAT1 - lat) * WIDTH / (LON1 - LON0) / math.cos(math.radians(22))


def _rdp(points, tolerance):
    if len(points) < 4:
        return points
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        start, end = stack.pop()
        (ax, ay), (bx, by) = points[start], points[end]
        dx, dy = bx - ax, by - ay
        norm = math.hypot(dx, dy) or 1e-9
        best, index = 0.0, None
        for i in range(start + 1, end):
            px, py = points[i]
            distance = abs(dy * (px - ax) - dx * (py - ay)) / norm
            if distance > best:
                best, index = distance, i
        if index is not None and best > tolerance:
            keep[index] = True
            stack += [(start, index), (index, end)]
    return [p for p, k in zip(points, keep) if k]


def _area(points):
    return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]))) / 2


def _path(geometry):
    polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
    parts, sx, sy, n = [], 0.0, 0.0, 0
    for polygon in polygons:
        for ring in polygon:
            points = [_xy(lon, lat) for lon, lat in ring]
            if _area(points) < 0.6:
                continue
            mid = len(points) // 2
            points = _rdp(points[:mid + 1], TOLERANCE) + _rdp(points[mid:], TOLERANCE)[1:]
            if len(points) < 4:
                continue
            for x, y in points:
                sx, sy, n = sx + x, sy + y, n + 1
            parts.append("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in points[:-1]) + "Z")
    if not parts:
        return None, None
    return "".join(parts), (round(sx / n, 1), round(sy / n, 1))


def build_district_map(geojson, out):
    """Project and simplify the boundary file into the committed outline file."""
    features = json.loads(Path(geojson).read_text(encoding="utf-8"))["features"]
    districts = []
    for feature in features:
        d, centre = _path(feature["geometry"])
        if d:
            name = feature["properties"]["shapeName"]
            districts.append({"name": name, "slug": slug(name), "c": centre, "d": d})
    result = {"width": WIDTH, "height": HEIGHT,
              "source": "geoBoundaries gbOpen IND ADM2 (2021), Open Database License 1.0",
              "districts": districts}
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(result, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    return result


def match_districts(outlines, pairs):
    """Map each tracker (state, district) to an outline index.

    Returns ({"state/district": index}, [unmatched keys]). A name shared by
    outlines in several states goes to the one nearest the state's other
    unambiguous districts.
    """
    shapes = outlines["districts"]
    by_slug = {}
    for i, shape in enumerate(shapes):
        by_slug.setdefault(shape["slug"], []).append(i)

    def candidates(district):
        name = ALIASES.get(district, district)
        if name in by_slug:
            return by_slug[name]
        close = difflib.get_close_matches(name, list(by_slug), n=1, cutoff=0.84)
        return by_slug[close[0]] if close else []

    index, anchors, pending, unmatched = {}, {}, [], []
    for state, district in sorted(set(pairs)):
        key = f"{state}/{district}"
        found = candidates(district)
        if len(found) == 1:
            index[key] = found[0]
            anchors.setdefault(state, []).append(shapes[found[0]]["c"])
        elif found:
            pending.append((key, state, found))
        else:
            unmatched.append(key)
    for key, state, found in pending:
        points = anchors.get(state)
        if not points:
            unmatched.append(key)
            continue
        mx = sum(x for x, _ in points) / len(points)
        my = sum(y for _, y in points) / len(points)
        index[key] = min(found, key=lambda i: math.hypot(shapes[i]["c"][0] - mx, shapes[i]["c"][1] - my))
    return index, unmatched
