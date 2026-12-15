"""Data-quality checks, run after every build.

Each check counts failing rows.
  error : the build cannot be trusted; exit code 1
  warn  : a known data problem; the rows are routed to review or shown as unknown
  info  : a fact about the sources worth knowing
Results are stored in qa.check_result so runs can be compared month to month.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from .db import connect


@dataclass(frozen=True)
class Check:
    name: str
    severity: str
    sql: str
    note: str


CHECKS: list[Check] = [
    Check(
        "building_block_id_unique", "error",
        """
        SELECT count(*) - count(DISTINCT r.data->>'NSEARCH1_E')
        FROM core.latest_file f JOIN raw.source_row r ON r.source_file_id = f.id
        WHERE f.source_key = 'building_info'
        """,
        "Building rows sharing a block ID (only the first is kept).",
    ),
    Check(
        "building_points_inside_hk", "error",
        """
        SELECT count(*) FROM core.building
        WHERE NOT ST_Within(geom, ST_MakeEnvelope(795000, 795000, 875000, 850000, 2326))
        """,
        "Building points outside Hong Kong's HK1980 grid extent.",
    ),
    Check(
        "order_window_stated", "warn",
        "SELECT count(*) FROM core.latest_file WHERE kind = 'order' AND window_start IS NULL",
        "Order datasets whose description states no start date: their counts are shown "
        "as 'since: not stated', never given another dataset's date.",
    ),
    Check(
        "order_count_column_once", "error",
        "SELECT count(*) FROM core.order_record WHERE count_columns <> 1 OR cum_count IS NULL",
        "Order rows without exactly one readable Cum_*_EN count.",
    ),
    Check(
        "order_points_agree", "error",
        """
        SELECT count(*) FROM core.order_record
        WHERE geom IS NULL OR geom_from_wgs84 IS NULL OR ST_Distance(geom, geom_from_wgs84) > 5
        """,
        "Order rows whose Easting/Northing and Latitude/Longitude are more than 5 m apart.",
    ),
    Check(
        "every_order_linked_once", "error",
        """
        SELECT (SELECT count(*) FROM core.order_record) - (SELECT count(*) FROM core.order_link)
        """,
        "Order rows missing from core.order_link.",
    ),
    Check(
        "row_count_drop", "error",
        """
        SELECT count(*) FROM core.latest_file l
        JOIN LATERAL (
            SELECT p.row_count FROM raw.source_file p
            WHERE p.source_key = l.source_key AND (p.fetched_at, p.id) < (l.fetched_at, l.id)
            ORDER BY p.fetched_at DESC, p.id DESC LIMIT 1
        ) prev ON true
        WHERE l.row_count < 0.8 * prev.row_count
        """,
        "Sources whose latest file has 20% fewer rows than the file before it.",
    ),
    Check(
        "op_date_unknown", "warn",
        "SELECT count(*) FROM core.building WHERE op_date IS NULL",
        "Buildings with no occupation permit date: age is shown as unknown, not as new.",
    ),
    Check(
        "order_block_not_in_buildings", "warn",
        "SELECT count(*) FROM core.order_link WHERE method IN ('nearest_point', 'unmatched')",
        "Order rows whose block ID is not in the building list (review queue, not counted).",
    ),
    Check(
        "block_id_points_far_apart", "warn",
        "SELECT count(*) FROM core.order_link WHERE method = 'block_id_far'",
        "Same block ID but more than 1 km apart: the ID likely names another building "
        "in one file (review queue, not counted).",
    ),
    Check(
        "order_50m_to_1km_from_building", "warn",
        "SELECT count(*) FROM core.order_link WHERE method = 'block_id' AND distance_m > 50",
        "Matched by block ID, 50 m to 1 km apart, e.g. houses in an estate with one point "
        "(counted, listed for review).",
    ),
    Check(
        "csuid_placeholder", "warn",
        "SELECT count(*) FROM core.order_record WHERE csuids IS NULL",
        "Order rows whose CSU ID is empty or the text 'Null'.",
    ),
    Check(
        "csuid_conflict", "warn",
        """
        SELECT count(*) FROM (
            SELECT block_id FROM core.order_record WHERE csuids IS NOT NULL
            GROUP BY block_id HAVING count(DISTINCT csuids) > 1
        ) x
        """,
        "Block IDs whose sets of CSU IDs differ between order datasets (order ignored).",
    ),
    Check(
        "block_with_several_csuids", "info",
        "SELECT count(DISTINCT block_id) FROM core.order_record WHERE cardinality(csuids) > 1",
        "BD blocks that cover more than one Lands Department building (CSU ID).",
    ),
    Check(
        "stale_source", "warn",
        """
        SELECT count(*) FROM (
            SELECT o.source_key FROM core.order_record o
            JOIN core.latest_file f ON f.id = o.source_file_id
            GROUP BY o.source_key, f.fetched_at
            HAVING f.fetched_at::date - max(o.last_update)::date > 45
        ) x
        """,
        "Order datasets whose newest LastUpdate is more than 45 days before download.",
    ),
    Check(
        "addresstc_holds_english", "info",
        "SELECT count(*) FROM core.order_record WHERE address_tc_raw = address_en",
        "Order rows whose 'AddressTC' column holds the English address.",
    ),
    Check(
        "address_differs_between_datasets", "info",
        """
        SELECT count(*) FROM core.order_link l
        JOIN core.order_record o USING (order_record_id)
        JOIN core.building b ON b.block_id = l.building_block_id
        WHERE l.method = 'block_id'
          AND (SELECT array_agg(w ORDER BY w) FROM regexp_split_to_table(core.norm_addr_en(o.address_en), ' ') w)
           <> (SELECT array_agg(w ORDER BY w) FROM regexp_split_to_table(b.addr_norm_en, ' ') w)
        """,
        "Same block ID, different address words in the order file and the building file "
        "(even after normalising and ignoring word order).",
    ),
]


def run_checks() -> int:
    run_at = datetime.now(timezone.utc)
    worst = 0
    with connect() as conn:
        print(f"  {'check':<34} {'severity':<8} {'rows':>8}  result")
        for check in CHECKS:
            failing = conn.execute(check.sql).fetchone()[0] or 0
            passed = failing == 0
            conn.execute(
                "INSERT INTO qa.check_result VALUES (%s,%s,%s,%s,%s,%s)",
                (run_at, check.name, check.severity, failing, passed, check.note),
            )
            mark = "ok" if passed else {"error": "FAIL", "warn": "warn", "info": "note"}[check.severity]
            print(f"  {check.name:<34} {check.severity:<8} {failing:>8,}  {mark}")
            if not passed and check.severity == "error":
                worst = 1
    print("  errors found: build must not be used" if worst else "  no errors")
    return worst
