"""Load a raw snapshot into PostGIS, unchanged, one JSON object per CSV row.

Loading is idempotent: a file whose (source, sha256) is already in
raw.source_file is skipped, so running the same month twice adds nothing.
Keeping rows as JSON means a renamed or added column never breaks the load;
the mapping to typed columns happens later, in sql/10_core.sql.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile
from datetime import datetime
from pathlib import Path

from .db import connect, run_sql_file
from .fetch import latest_snapshot
from .sources import BY_KEY, window_start


def _read_rows(path: Path, zipped: bool) -> list[dict]:
    raw = path.read_bytes()
    if zipped:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
            if len(names) != 1:
                raise ValueError(f"{path.name}: expected one CSV inside, found {names}")
            raw = zf.read(names[0])
    text = raw.decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(text)))


def load_snapshot(snapshot: Path | None = None) -> None:
    snapshot = snapshot or latest_snapshot()
    manifest = json.loads((snapshot / "manifest.json").read_text(encoding="utf-8"))
    with connect() as conn:
        run_sql_file(conn, "00_schema.sql")
        for entry in manifest:
            src = BY_KEY[entry["key"]]
            path = snapshot / entry["file"]
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            if sha != entry["sha256"]:
                raise ValueError(f"{path} changed since download (sha256 differs from manifest)")
            exists = conn.execute(
                "SELECT id FROM raw.source_file WHERE source_key = %s AND sha256 = %s",
                (src.key, sha),
            ).fetchone()
            if exists:
                print(f"  {src.key:<14} already loaded (file id {exists[0]})")
                continue
            rows = _read_rows(path, src.zipped)
            with conn.transaction():
                file_id = conn.execute(
                    """
                    INSERT INTO raw.source_file
                      (source_key, kind, order_type, status, url, package, title, notes,
                       window_start, fetched_at, sha256, bytes, row_count, snapshot)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    RETURNING id
                    """,
                    (
                        src.key, src.kind, src.order_type, src.status, src.url, src.package,
                        entry.get("title"), entry.get("notes"), window_start(entry.get("notes")),
                        datetime.fromisoformat(entry["fetched_at"]), sha, entry["bytes"],
                        len(rows), snapshot.name,
                    ),
                ).fetchone()[0]
                with conn.cursor().copy(
                    "COPY raw.source_row (source_file_id, row_no, data) FROM STDIN"
                ) as copy:
                    for i, row in enumerate(rows, start=1):
                        copy.write_row((file_id, i, json.dumps(row, ensure_ascii=False)))
            print(f"  {src.key:<14} loaded {len(rows):>7,} rows (file id {file_id})")
