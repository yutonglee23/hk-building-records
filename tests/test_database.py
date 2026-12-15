"""Tests against the local database. They need a loaded and built database
(uv run python -m hkbr all) and are skipped when it cannot be reached.
They only read, except the load test, which proves that loading twice adds nothing."""

from __future__ import annotations

import csv

import pytest

from hkbr.db import connect


@pytest.fixture(scope="module")
def conn():
    try:
        c = connect(autocommit=True)
    except Exception as exc:  # no server running
        pytest.skip(f"database not reachable: {exc}")
    if not c.execute("SELECT to_regclass('mart.building_record')").fetchone()[0]:
        pytest.skip("database not built yet")
    yield c
    c.close()


def one(conn, sql, *params):
    return conn.execute(sql, params).fetchone()[0]


# --- address normalisation -------------------------------------------------

@pytest.mark.parametrize("raw, expected", [
    ("Flat B, 12/F, Rondall Building, 15-16 Yiu Tung Street, Kowloon", "RONDALL BLDG 15/16 YIU TUNG ST"),
    ("G/F, No. 1 York Road, Hong Kong", "1 YORK RD"),
    ("16 YIU TUNG ST RONDALL BUILDING", "16 YIU TUNG ST RONDALL BLDG"),
    ("Room 1203, Mai Hing Industrial Bldg, 16 - 18 Hing Yip St", "MAI HING IND BLDG 16/18 HING YIP ST"),
])
def test_norm_addr_en(conn, raw, expected):
    assert one(conn, "SELECT core.norm_addr_en(%s)", raw) == expected


@pytest.mark.parametrize("raw, expected", [
    ("香港太古城道8號太古城觀海臺東海閣15樓B室", "太古城道8號太古城觀海臺東海閣"),
    ("九龍 興業街16-18號 美興工業大廈", "興業街16/18號美興工業大廈"),
])
def test_norm_addr_tc(conn, raw, expected):
    assert one(conn, "SELECT core.norm_addr_tc(%s)", raw) == expected


def test_null_text_means_no_value(conn):
    assert one(conn, "SELECT core.nullish('Null')") is None
    assert one(conn, "SELECT core.nullish('  ')") is None
    assert one(conn, "SELECT core.nullish('3509521342T20050430')") == "3509521342T20050430"


# --- loading and building ---------------------------------------------------

def test_loading_the_same_snapshot_twice_adds_nothing(conn):
    from hkbr.load import load_snapshot
    before = (one(conn, "SELECT count(*) FROM raw.source_file"),
              one(conn, "SELECT count(*) FROM raw.source_row"))
    load_snapshot()
    after = (one(conn, "SELECT count(*) FROM raw.source_file"),
             one(conn, "SELECT count(*) FROM raw.source_row"))
    assert before == after


def test_issued_and_closed_windows_differ(conn):
    rows = dict(conn.execute(
        "SELECT source_key, window_start FROM core.latest_file WHERE source_key LIKE 's24_%'").fetchall())
    assert rows["s24_issued"] < rows["s24_closed"]


def test_one_row_per_building_in_mart(conn):
    assert one(conn, "SELECT count(*) FROM mart.building_record") == \
           one(conn, "SELECT count(DISTINCT block_id) FROM core.building")


def test_mart_has_no_outstanding_column(conn):
    # issued minus closed is not "outstanding": the windows differ. Guard against adding it.
    cols = [r[0] for r in conn.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'mart' AND table_name = 'building_record'").fetchall()]
    assert not [c for c in cols if "outstanding" in c or "open" in c]


def test_only_confirmed_links_are_counted(conn):
    counted = one(conn, """
        SELECT sum(s24_issued + s24_closed + s26_issued + s26_closed + s26a_issued + s26a_closed
                 + s28_issued + s28_closed + s30b_issued + s30b_closed + s30c_issued + s30c_closed)
        FROM mart.building_record""")
    confirmed = one(conn, """
        SELECT sum(o.cum_count) FROM core.order_link l JOIN core.order_record o USING (order_record_id)
        WHERE l.confirmed""")
    assert counted == confirmed


def test_guessed_links_are_never_confirmed(conn):
    assert one(conn, """
        SELECT count(*) FROM core.order_link
        WHERE confirmed AND method <> 'block_id'""") == 0


def test_unknown_op_date_is_not_shown_as_new(conn):
    assert one(conn, """
        SELECT count(*) FROM mart.building_record
        WHERE op_date IS NULL AND (age_years IS NOT NULL OR age_30_plus <> 'unknown')""") == 0


# --- address-list evaluation -----------------------------------------------

def _evaluate(tmp_path, rows):
    from hkbr.evaluate import evaluate_file
    path = tmp_path / "addresses.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ref", "address"])
        w.writerows(rows)
    return {r.ref: r for r in evaluate_file(path, out_dir=tmp_path)}


def test_evaluation_outcomes(conn, tmp_path):
    out = _evaluate(tmp_path, [
        ("en", "Flat B, 12/F, Rondall Building, 15-16 Yiu Tung Street, Kowloon"),
        ("tc", "九龍彌敦道225號明珠廣場"),
        ("en2", "Pearl Oriental Tower, 225 Nathan Road"),
        ("vague", "Golden Building, Fuk Wa Street"),
        ("none", "1 Nowhere Road, Hong Kong"),
    ])
    assert out["en"].status == "matched" and out["en"].blocks[0]["block_id"] == "233051"
    # Chinese and English addresses of one development reach the same blocks (tower + podium)
    assert {b["block_id"] for b in out["tc"].blocks} == {b["block_id"] for b in out["en2"].blocks}
    assert len(out["tc"].blocks) == 2
    # several Golden Buildings on Fuk Wa Street: a person must choose
    assert out["vague"].status == "needs review"
    assert out["none"].status == "not found" and not out["none"].blocks


def test_not_found_is_unknown_not_zero(conn, tmp_path):
    _evaluate(tmp_path, [("none", "1 Nowhere Road, Hong Kong")])
    with (tmp_path / "evaluation_addresses.csv").open(encoding="utf-8-sig") as f:
        row = next(r for r in csv.DictReader(f) if r["ref"] == "none")
    assert row["orders"] == "unknown" and row["age_years"] == "unknown"
