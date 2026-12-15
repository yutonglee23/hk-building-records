"""Export what the web page shows as one JSON file.

    uv run python -m hkbr export-web <out.json>

Everything comes from the built database (mart, qa, core), plus the sample
evaluation CSV if it exists. Coordinates stay in the HK1980 grid (EPSG:2326,
metres), rounded to 1 m, so the page can draw them without a map library.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

from .db import ROOT, connect

HEX_SIDE = 200  # metres; ST_HexagonGrid's size is the length of one side
ORDER_TYPES = ["s24", "s26", "s26a", "s28", "s30b", "s30c"]

HEX_SQL = f"""
WITH grid AS (
    SELECT h.geom
    FROM ST_HexagonGrid({HEX_SIDE}, (SELECT ST_SetSRID(ST_Extent(geom), 2326) FROM mart.building_record)) h
),
cells AS (
    SELECT g.geom AS hex, b.*
    FROM grid g
    JOIN mart.building_record b ON ST_Intersects(b.geom, g.geom)
),
-- a building on a shared edge touches two hexagons: keep it in the first one only
one_cell AS (
    SELECT DISTINCT ON (block_id) * FROM cells
    ORDER BY block_id, ST_X(ST_Centroid(hex)), ST_Y(ST_Centroid(hex))
)
SELECT round(ST_X(ST_Centroid(hex)))::int AS cx,
       round(ST_Y(ST_Centroid(hex)))::int AS cy,
       count(*) AS buildings,
       mode() WITHIN GROUP (ORDER BY district_en) AS district,
       {", ".join(f"sum({t}_issued)::int, sum({t}_closed)::int, count(*) FILTER (WHERE {t}_closed > {t}_issued)::int"
                   for t in ORDER_TYPES)}
FROM one_cell
GROUP BY hex
ORDER BY cy, cx
"""

REVIEW_SQL = """
SELECT l.method,
       o.source_key, o.block_id, o.address_en,
       round(ST_X(o.geom))::int, round(ST_Y(o.geom))::int,
       l.building_block_id, b.address_en,
       round(ST_X(b.geom))::int, round(ST_Y(b.geom))::int,
       round(l.distance_m::numeric, 1)::float
FROM core.order_link l
JOIN core.order_record o USING (order_record_id)
LEFT JOIN core.building b ON b.block_id = l.building_block_id
WHERE l.method <> 'block_id' OR l.distance_m > 50
ORDER BY l.method, l.distance_m DESC NULLS LAST, o.source_key
"""


def export_web(out: Path) -> Path:
    with connect() as conn:
        hexes = []
        for row in conn.execute(HEX_SQL):
            cx, cy, n, district, *counts = row
            hexes.append([cx, cy, n, district, *counts])

        # label position = median building point; counts in the same order as the hexagon columns
        districts = [
            {"name": name, "x": int(x), "y": int(y), "buildings": n, "counts": list(counts)}
            for name, x, y, n, *counts in conn.execute(
                f"""SELECT district_en,
                          percentile_cont(0.5) WITHIN GROUP (ORDER BY ST_X(geom)),
                          percentile_cont(0.5) WITHIN GROUP (ORDER BY ST_Y(geom)),
                          count(*),
                          {", ".join(f"sum({t}_issued)::int, sum({t}_closed)::int, count(*) FILTER (WHERE {t}_closed > {t}_issued)::int"
                                     for t in ORDER_TYPES)}
                   FROM mart.building_record WHERE district_en <> 'Out Of District'
                   GROUP BY 1 ORDER BY 1""")
        ]

        windows = [
            {"key": k, "type": t, "status": s, "since": d.isoformat() if d else None,
             "downloaded": f.isoformat(), "rows": n, "title": title}
            for k, t, s, d, f, n, title in conn.execute(
                "SELECT source_key, order_type, status, window_start, fetched_on, row_count, title"
                " FROM mart.source_window ORDER BY source_key")
        ]

        closed_gt_issued = {
            t: conn.execute(
                f"SELECT count(*) FROM mart.building_record WHERE {t}_closed > {t}_issued").fetchone()[0]
            for t in ORDER_TYPES
        }

        links = dict(conn.execute(
            "SELECT method, count(*) FROM core.order_link GROUP BY 1").fetchall())
        links["block_id_50m_to_1km"] = conn.execute(
            "SELECT count(*) FROM core.order_link WHERE method = 'block_id' AND distance_m > 50").fetchone()[0]

        review = [
            {"method": m, "source": s, "block_id": bid, "address": a, "x": x, "y": y,
             "building_block_id": bb, "building_address": ba, "bx": bx, "by": by, "distance_m": dist}
            for m, s, bid, a, x, y, bb, ba, bx, by, dist in conn.execute(REVIEW_SQL)
        ]

        checks = [
            {"name": n, "severity": sev, "rows": rows, "passed": ok, "note": note}
            for n, sev, rows, ok, note in conn.execute(
                """SELECT check_name, severity, failing_rows, passed, note FROM qa.check_result
                   WHERE run_at = (SELECT max(run_at) FROM qa.check_result)
                   ORDER BY CASE severity WHEN 'error' THEN 0 WHEN 'warn' THEN 1 ELSE 2 END, check_name""")
        ]

        totals = dict(zip(
            ("buildings", "order_rows", "review_rows", "residential", "no_op_date",
             "csuid_null", "address_differs", "linked_by_id"),
            conn.execute("""
                SELECT (SELECT count(*) FROM core.building),
                       (SELECT count(*) FROM core.order_record),
                       (SELECT count(*) FROM qa.review_queue),
                       (SELECT count(*) FROM core.building WHERE usage = 'Residential/Composite'),
                       (SELECT count(*) FROM core.building WHERE op_date IS NULL),
                       (SELECT count(*) FROM core.order_record WHERE csuids IS NULL),
                       (SELECT failing_rows FROM qa.check_result
                         WHERE check_name = 'address_differs_between_datasets'
                         ORDER BY run_at DESC LIMIT 1),
                       (SELECT count(*) FROM core.order_link WHERE method = 'block_id')
            """).fetchone()))

        example = conn.execute(
            "SELECT block_id, address_en, address_tc, s24_issued, s24_closed"
            " FROM mart.building_record WHERE block_id = '233051'").fetchone()

    evaluation = []
    sample = ROOT / "outputs" / "evaluation_addresses.csv"
    if sample.exists():
        with sample.open(encoding="utf-8-sig", newline="") as f:
            evaluation = [
                {k: row[k] for k in ("ref", "input_address", "status", "block_id", "block_type", "address_en",
                                     "address_tc", "op_date", "age_years", "orders", "note")}
                for row in csv.DictReader(f)
            ]

    data = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "crs": "EPSG:2326 (HK1980 Grid), metres",
        "hex_side_m": HEX_SIDE,
        "order_types": ORDER_TYPES,
        "hex_columns": ["cx", "cy", "buildings", "district"]
                       + [f"{t}_{m}" for t in ORDER_TYPES for m in ("issued", "closed", "closed_gt_issued")],
        "hexes": hexes,
        "districts": districts,
        "windows": windows,
        "closed_gt_issued": closed_gt_issued,
        "links": links,
        "review": review,
        "checks": checks,
        "totals": totals,
        "example_closed_gt_issued": dict(zip(
            ("block_id", "address_en", "address_tc", "issued", "closed"), example)) if example else None,
        "evaluation": evaluation,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"  wrote {out} ({out.stat().st_size / 1024:.0f} KB, {len(hexes):,} hexagons, {len(review)} review rows)")
    return out
