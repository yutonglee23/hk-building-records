"""Evaluate an address list: match each address to Buildings Department blocks
and report what the official records say about them.

Three outcomes per address:
  matched       one building address clearly fits (it may cover a tower and its podium)
  needs review  a likely building, but the match is not clear enough to act on
  not found     no building fits; every record field is "unknown", never 0

Usage: uv run python -m hkbr evaluate samples/addresses.csv
The CSV needs an "address" column (English or Chinese) and may have a "ref" column.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path

from .db import ROOT, connect
from .sources import ORDER_TYPES

MATCH_SCORE = 0.70      # best score needed to accept a match ...
MATCH_MARGIN = 0.10     # ... and its lead over the next building address
EXACT_SCORE = 0.95      # accepted whatever the margin
REVIEW_SCORE = 0.40     # below this: not found
NUMBER_PENALTY = 0.6    # street number in the input but not in the candidate

CJK = re.compile(r"[㐀-鿿]")

# Score:
#   similarity()             : the two addresses as wholes (word order does not matter)
#   strict_word_similarity() : used only when the whole building address appears almost
#                              exactly inside a longer input, e.g. "11 YORK RD" inside
#                              "11 YORK RD KOWLOON TONG"; slightly discounted. A partial
#                              overlap ("16 TUNG ST" inside "16 YIU TUNG ST") does not count.
EN_SQL = """
WITH q AS (SELECT core.norm_addr_en(%(a)s) AS n)
SELECT b.block_id, b.addr_norm_en AS addr_key,
       CASE WHEN strict_word_similarity(b.addr_norm_en, q.n) >= 0.9
            THEN greatest(similarity(b.addr_norm_en, q.n),
                          0.95 * strict_word_similarity(b.addr_norm_en, q.n))
            ELSE similarity(b.addr_norm_en, q.n) END AS sim,
       (cardinality(core.addr_numbers(q.n)) = 0 OR b.addr_numbers && core.addr_numbers(q.n)) AS number_ok,
       b.addr_norm_en = q.n AS exact
FROM core.building b, q
WHERE b.addr_norm_en %% q.n OR b.addr_norm_en <<%% q.n
ORDER BY sim DESC
LIMIT 40
"""

TC_SQL = """
WITH q AS (SELECT core.norm_addr_tc(%(a)s) AS n),
     qb AS (SELECT n, core.bigrams(n) AS bg FROM q)
SELECT b.block_id, b.addr_norm_tc AS addr_key,
       core.dice(b.tc_bigrams, qb.bg) AS sim,
       (cardinality(core.addr_numbers(qb.n)) = 0
        OR core.addr_numbers(b.addr_norm_tc) && core.addr_numbers(qb.n)) AS number_ok,
       b.addr_norm_tc = qb.n AS exact
FROM core.building b, qb
WHERE b.tc_bigrams && qb.bg
ORDER BY sim DESC
LIMIT 40
"""

RECORD_SQL = """
SELECT block_id, address_en, address_tc, district_en, block_type, usage, op_date, age_years,
       age_30_plus, s24_issued, s24_closed, s26_issued, s26_closed, s26a_issued, s26a_closed,
       s28_issued, s28_closed, s30b_issued, s30b_closed, s30c_issued, s30c_closed, records_as_of
FROM mart.building_record WHERE block_id = ANY(%(ids)s)
ORDER BY block_type DESC, block_id
"""


@dataclass
class Result:
    ref: str
    address: str
    status: str
    score: float | None = None
    runner_up: float | None = None
    blocks: list[dict] = field(default_factory=list)
    guess: list[dict] = field(default_factory=list)
    note: str = ""


def _groups(rows) -> list[tuple[str, float, bool, list[str]]]:
    """Group candidate blocks that share one address (a tower and its podium) and score each group."""
    groups: dict[str, dict] = {}
    for block_id, key, sim, number_ok, exact in rows:
        score = 1.0 if exact else sim * (1.0 if number_ok else NUMBER_PENALTY)
        g = groups.setdefault(key, {"score": 0.0, "exact": False, "ids": []})
        g["score"] = max(g["score"], score)
        g["exact"] = g["exact"] or exact
        g["ids"].append(block_id)
    ranked = sorted(groups.items(), key=lambda kv: kv[1]["score"], reverse=True)
    return [(k, v["score"], v["exact"], v["ids"]) for k, v in ranked]


def evaluate_address(conn, ref: str, address: str) -> Result:
    sql = TC_SQL if CJK.search(address) else EN_SQL
    groups = _groups(conn.execute(sql, {"a": address}).fetchall())
    if not groups or groups[0][1] < REVIEW_SCORE:
        return Result(ref, address, "not found",
                      score=round(groups[0][1], 2) if groups else None,
                      note="No building address fits. Records unknown.")
    best_key, best, exact, ids = groups[0]
    second = groups[1][1] if len(groups) > 1 else 0.0
    cur = conn.execute(RECORD_SQL, {"ids": ids})
    cols = [c.name for c in cur.description]
    blocks = [dict(zip(cols, r)) for r in cur.fetchall()]
    if exact or best >= EXACT_SCORE or (best >= MATCH_SCORE and best - second >= MATCH_MARGIN):
        return Result(ref, address, "matched", round(best, 2), round(second, 2), blocks=blocks)
    runner = groups[1] if len(groups) > 1 else None
    note = "Best guess shown; confirm before use."
    if runner and best - second < MATCH_MARGIN:
        n_close = sum(1 for g in groups if best - g[1] < MATCH_MARGIN)
        note = f"{n_close} building addresses score within {MATCH_MARGIN} of each other; confirm which one."
    return Result(ref, address, "needs review", round(best, 2), round(second, 2), guess=blocks, note=note)


def _orders_text(b: dict) -> str:
    parts = []
    for t in ORDER_TYPES:
        i, c = b[f"{t}_issued"], b[f"{t}_closed"]
        if i or c:
            parts.append(f"{t.upper()} {i} issued / {c} closed")
    return "; ".join(parts) or "none in either window"


def write_report(results: list[Result], windows: list[tuple], out_stem: Path) -> tuple[Path, Path]:
    out_stem.parent.mkdir(parents=True, exist_ok=True)
    csv_path = out_stem.with_suffix(".csv")
    md_path = out_stem.with_suffix(".md")
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["ref", "input_address", "status", "score", "runner_up_score", "block_id",
                    "address_en", "address_tc", "block_type", "usage", "op_date", "age_years",
                    "age_30_plus", "orders", "note"])
        for r in results:
            rows = r.blocks or r.guess
            if not rows:
                w.writerow([r.ref, r.address, r.status, r.score, r.runner_up, "", "", "", "", "",
                            "unknown", "unknown", "unknown", "unknown", r.note])
            for b in rows:
                known = r.status == "matched"
                w.writerow([r.ref, r.address, r.status, r.score, r.runner_up, b["block_id"],
                            b["address_en"], b["address_tc"], b["block_type"], b["usage"],
                            b["op_date"] if known else "unknown",
                            b["age_years"] if known else "unknown",
                            b["age_30_plus"] if known else "unknown",
                            _orders_text(b) if known else "unknown until confirmed",
                            r.note])
    lines = ["# Address-list evaluation", ""]
    lines.append("Counts are orders/notices from the Buildings Department's open data, per building:")
    for key, order_type, status, start, fetched, rows, _title in windows:
        if order_type:
            since = start or "start date not stated by the source"
            lines.append(f"- {order_type.upper()} {status}: since {since} (file downloaded {fetched} UTC, {rows:,} buildings)")
    lines += ["", "Issued and closed counts start on different dates, so issued minus closed is not "
              "the number of outstanding orders.", "",
              "| Ref | Input | Result | Building (EN / TC) | Blocks | OP date | Age | Orders | Note |",
              "|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        rows = r.blocks or r.guess
        if r.status == "matched":
            b = rows[0]
            blocks = "<br>".join(f"{x['block_type']} {x['block_id']}" for x in rows)
            op = "<br>".join(str(x["op_date"] or "unknown") for x in rows)
            age = "<br>".join("unknown" if x["age_years"] is None else str(x["age_years"]) for x in rows)
            orders = "<br>".join(f"{x['block_type']}: {_orders_text(x)}" for x in rows)
            lines.append(f"| {r.ref} | {r.address} | matched ({r.score}) | {b['address_en']} / {b['address_tc']} "
                         f"| {blocks} | {op} | {age} | {orders} | {r.note} |")
        elif r.status == "needs review":
            b = rows[0]
            lines.append(f"| {r.ref} | {r.address} | needs review ({r.score} vs {r.runner_up}) "
                         f"| best guess: {b['address_en']} / {b['address_tc']} | {b['block_id']} "
                         f"| unknown | unknown | unknown until confirmed | {r.note} |")
        else:
            lines.append(f"| {r.ref} | {r.address} | not found | – | – | unknown | unknown | unknown | {r.note} |")
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return csv_path, md_path


def evaluate_file(path: Path, out_dir: Path | None = None) -> list[Result]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    with connect() as conn:
        conn.execute("SET pg_trgm.similarity_threshold = 0.25")
        conn.execute("SET pg_trgm.strict_word_similarity_threshold = 0.9")
        results = [evaluate_address(conn, r.get("ref") or str(i), r["address"])
                   for i, r in enumerate(rows, start=1)]
        windows = conn.execute("SELECT * FROM mart.source_window").fetchall()
    out_dir = out_dir or ROOT / "outputs"
    csv_path, md_path = write_report(results, windows, out_dir / f"evaluation_{path.stem}")
    for r in results:
        name = (r.blocks or r.guess or [{"address_en": "-"}])[0]["address_en"]
        print(f"  {r.ref:<4} {r.status:<13} {str(r.score):<5} {r.address[:42]:<42} -> {name}")
    print(f"  wrote {csv_path} and {md_path}")
    return results
