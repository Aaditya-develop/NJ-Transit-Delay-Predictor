"""Step 4: match scraped station names to the NJOGIS / NJ Transit station layer.

Order: exact -> normalized -> fuzzy (rapidfuzz) -> manual. Each station gets
coordinates and the nearer weather station (Newark or Trenton airport).
A full match report is written to reports/tables/station_matching.csv.

    python -m etl.match_stations
"""
import json
import math
import re

import pandas as pd
from rapidfuzz import fuzz, process

import config
from etl.db import connect, copy_df, log_step, query_df

FUZZY_MIN = 85

# Cases a string matcher cannot get right on its own
MANUAL = {
    "Middletown NJ": ("Middletown", "Monmouth"),     # two "Middletown" rows in the layer: pick by county
    "Middletown NY": ("Middletown", "Orange, NY"),
    "Philadelphia": ("30th Street Station", None),
    "Secaucus Concourse": ("Secaucus Junction Upper Level", None),
    "Atlantic City Rail Terminal": ("Atlantic City", None),
}

ABBREV = [(r"\blvl\b", "level"), (r"\bjct\b\.?", "junction"), (r"\bst\b", "street"),
          (r"\bu\b", "university"), (r"\buniv\b", "university"), (r"\brte\b", "route"),
          (r"\bmt\b", "mount"), (r"\bave\b", "avenue")]


def norm(s):
    s = s.lower().replace("&", "and")
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    for pat, rep in ABBREV:
        s = re.sub(pat, rep, s)
    s = s.replace("secaucus ", "secaucus junction ") if "junction" not in s else s
    return re.sub(r"\s+", " ", s).strip()


def haversine_km(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = (math.sin((lat2 - lat1) * p / 2) ** 2
         + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2)
    return 2 * 6371 * math.asin(math.sqrt(a))


def load_reference():
    g = json.load(open(config.RAW_STATIONS / "njt_rail_stations.geojson"))
    rows = []
    for f in g["features"]:
        p = f["properties"]
        lon, lat = f["geometry"]["coordinates"]
        rows.append({"ref_name": p["STATION_ID"].strip(), "county": (p.get("COUNTY") or "").strip(),
                     "lat": lat, "lon": lon, "line_code": p.get("LINE_CODE")})
    ref = pd.DataFrame(rows)
    ref["norm"] = ref.ref_name.map(norm)
    return ref


def match(scraped, ref):
    out = []
    unique_ref = ref.drop_duplicates("ref_name", keep=False)        # names that appear once
    by_exact = dict(zip(unique_ref.ref_name.str.lower(), unique_ref.index))
    by_norm = dict(zip(unique_ref.norm, unique_ref.index))
    choices = dict(zip(unique_ref.index, unique_ref.norm))
    for sid, name in scraped.itertuples(index=False):
        rec = {"station_id": sid, "station_name": name, "ref_idx": None, "method": "unmatched", "score": None}
        if name in MANUAL:
            target, county = MANUAL[name]
            cand = ref[(ref.ref_name == target) & ((ref.county == county) if county else True)]
            rec.update(ref_idx=cand.index[0], method="manual", score=100.0)
        elif name.lower() in by_exact:
            rec.update(ref_idx=by_exact[name.lower()], method="exact", score=100.0)
        elif norm(name) in by_norm:
            rec.update(ref_idx=by_norm[norm(name)], method="normalized", score=100.0)
        else:
            best = process.extractOne(norm(name), choices, scorer=fuzz.token_sort_ratio)
            if best and best[1] >= FUZZY_MIN:
                rec.update(ref_idx=best[2], method="fuzzy", score=round(best[1], 1))
        out.append(rec)

    # Second fuzzy pass for names that are a shortened form of the reference name
    # ("Hoboken" vs "Hoboken Terminal"): token-set score, accepted only when the best
    # candidate is clearly ahead of the runner-up and not already taken.
    taken = {r["ref_idx"] for r in out if r["ref_idx"] is not None}
    for rec in out:
        if rec["method"] != "unmatched":
            continue
        scores = sorted(((fuzz.token_set_ratio(norm(rec["station_name"]), n), i) for i, n in choices.items()
                         if i not in taken), reverse=True)
        (s1, i1), (s2, _) = scores[0], scores[1]
        if s1 >= 90 and s1 - s2 >= 10:
            rec.update(ref_idx=i1, method="fuzzy", score=round(s1, 1))
            taken.add(i1)
    m = pd.DataFrame(out)
    m = m.merge(ref[["ref_name", "county", "lat", "lon"]], left_on="ref_idx", right_index=True, how="left")
    return m


def main():
    conn = connect()
    ref = load_reference()
    scraped = query_df(conn, "SELECT station_id, station_name FROM njt.stations ORDER BY station_id")
    m = match(scraped, ref)

    # two scraped stations must never land on the same reference row by accident
    auto = m[m.ref_idx.notna() & (m.method != "manual")]
    dup = auto[auto.duplicated("ref_idx", keep=False)]
    assert dup.empty, f"ambiguous matches:\n{dup}"

    wx = query_df(conn, "SELECT wx_station_code, lat, lon FROM njt.weather_stations")
    assert len(wx) >= 1, "load weather stations first (python -m etl.load_weather)"

    def nearest(r):
        if pd.isna(r.lat):
            return None
        d = {w.wx_station_code: haversine_km(r.lat, r.lon, w.lat, w.lon) for w in wx.itertuples()}
        return min(d, key=d.get)

    m["wx_station_code"] = m.apply(nearest, axis=1)
    with conn.cursor() as cur:
        for r in m.itertuples():
            cur.execute("""UPDATE njt.stations SET ref_name=%s, match_method=%s, match_score=%s,
                                  lat=%s, lon=%s, wx_station_code=%s WHERE station_id=%s""",
                        (r.ref_name if pd.notna(r.ref_name) else None, r.method,
                         r.score if pd.notna(r.score) else None,
                         r.lat if pd.notna(r.lat) else None, r.lon if pd.notna(r.lon) else None,
                         r.wx_station_code if pd.notna(r.wx_station_code) else None, int(r.station_id)))
        cur.execute("DELETE FROM njt.station_aliases WHERE source = 'njogis'")
    conn.commit()
    al = m[m.ref_name.notna() & (m.ref_name != m.station_name)][["ref_name", "station_id"]].drop_duplicates("ref_name")
    al = al.rename(columns={"ref_name": "alias"}).assign(source="njogis")
    existing = set(query_df(conn, "SELECT alias FROM njt.station_aliases").alias)
    copy_df(conn, al[~al.alias.isin(existing)], "njt.station_aliases")

    m.drop(columns=["ref_idx"]).to_csv(config.TABLES / "station_matching.csv", index=False)
    counts = m.method.value_counts().to_dict()
    log_step(conn, "match_stations", len(m), int(m.lat.notna().sum()),
             "; ".join(f"{k}={v}" for k, v in counts.items()))
    print(m[m.method.isin(["fuzzy", "manual", "unmatched"])][["station_name", "ref_name", "method", "score"]].to_string())
    print(m.wx_station_code.value_counts(dropna=False))
    conn.close()


if __name__ == "__main__":
    main()
