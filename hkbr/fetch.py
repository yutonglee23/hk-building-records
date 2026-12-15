"""Download every source file as-is into data/raw/<date>/ and write a manifest.

Nothing is changed on the way in: the raw file is what the government served,
so any later number can be traced back to a file, a URL and a download time.
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .db import ROOT
from .sources import CKAN, SOURCES, Source

RAW_DIR = ROOT / "data" / "raw"
USER_AGENT = "hk-building-records/0.1 (open-data demo)"


def _get(url: str, timeout: int = 180, tries: int = 3) -> bytes:
    last: Exception | None = None
    for attempt in range(1, tries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as exc:  # network errors are retried, then raised
            last = exc
            time.sleep(2 * attempt)
    raise RuntimeError(f"download failed after {tries} tries: {url}") from last


def _metadata(src: Source) -> dict:
    body = json.loads(_get(CKAN.format(package=src.package), timeout=60))
    result = body["result"]
    return {
        "title": result.get("title"),
        "notes": result.get("notes"),
        "metadata_modified": result.get("metadata_modified"),
        "update_frequency": result.get("update_frequency"),
    }


def fetch_all(day: str | None = None) -> Path:
    """Fetch all sources into data/raw/<day>/ (today in UTC by default)."""
    day = day or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out = RAW_DIR / day
    out.mkdir(parents=True, exist_ok=True)
    manifest = []
    for src in SOURCES:
        data = _get(src.url)
        ext = "zip" if src.zipped else "csv"
        path = out / f"{src.key}.{ext}"
        path.write_bytes(data)
        entry = {
            "key": src.key,
            "file": path.name,
            "url": src.url,
            "package": src.package,
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "sha256": hashlib.sha256(data).hexdigest(),
            "bytes": len(data),
            **_metadata(src),
        }
        manifest.append(entry)
        print(f"  {src.key:<14} {len(data):>10,} bytes  sha256 {entry['sha256'][:12]}")
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return out


def latest_snapshot() -> Path:
    days = sorted(p for p in RAW_DIR.glob("*") if (p / "manifest.json").exists())
    if not days:
        raise SystemExit("No snapshot in data/raw yet. Run: uv run python -m hkbr fetch")
    return days[-1]
