"""Command line: uv run python -m hkbr <command>

  fetch      download every source into data/raw/<today>/
  load       load the newest snapshot into raw.* (skips files already loaded)
  build      rebuild core.*, links, review queue and mart.* in one transaction
  check      run the data-quality checks (exit code 1 on any error)
  evaluate   evaluate an address list CSV, e.g. samples/addresses.csv
  export-web write the data behind the web page to a JSON file
  all        fetch, load, build, check
"""

from __future__ import annotations

import sys
from pathlib import Path

from .db import connect, run_sql_file


def build() -> None:
    with connect() as conn, conn.transaction():
        for name in ("00_schema.sql", "10_core.sql", "20_link.sql", "30_mart.sql"):
            run_sql_file(conn, name)
            print(f"  ran sql/{name}")
        n_b, n_o, n_r = conn.execute(
            "SELECT (SELECT count(*) FROM core.building), (SELECT count(*) FROM core.order_record),"
            " (SELECT count(*) FROM qa.review_queue)"
        ).fetchone()
        print(f"  {n_b:,} buildings, {n_o:,} order records, {n_r:,} rows in the review queue")


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "help"
    if cmd == "fetch":
        from .fetch import fetch_all
        print(f"  saved to {fetch_all()}")
    elif cmd == "load":
        from .load import load_snapshot
        load_snapshot()
    elif cmd == "build":
        build()
    elif cmd == "check":
        from .checks import run_checks
        return run_checks()
    elif cmd == "evaluate":
        from .evaluate import evaluate_file
        if len(argv) < 2:
            print("usage: python -m hkbr evaluate <addresses.csv>")
            return 2
        evaluate_file(Path(argv[1]))
    elif cmd == "export-web":
        from .web_export import export_web
        export_web(Path(argv[1]) if len(argv) > 1 else Path("outputs/web/data.json"))
    elif cmd == "all":
        from .checks import run_checks
        from .fetch import fetch_all
        from .load import load_snapshot
        print("fetch");  fetch_all()
        print("load");   load_snapshot()
        print("build");  build()
        print("check");  return run_checks()
    else:
        print(__doc__)
        return 0 if cmd in ("help", "-h", "--help") else 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
