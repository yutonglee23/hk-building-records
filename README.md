# hk-building-records

Loads the Hong Kong Buildings Department's open records on private buildings into PostgreSQL/PostGIS, links every order and notice to a building, checks the data, and evaluates a list of addresses against it.

```
data.gov.hk ──► fetch ──► data/raw/<date>/          files exactly as served, plus manifest.json
                               │                     (URL, download time, sha256, dataset description)
                               ▼
                load ──► raw.source_file             one row per file; (source, sha256) is unique,
                         raw.source_row              so loading the same file twice adds nothing;
                               │                     each CSV row kept unchanged as JSON
                               ▼
               build ──► core.building               51,354 blocks (tower or podium), HK1980 grid points
                         core.order_record           32,038 rows: one per building per order dataset
                         core.order_link             each order row → one building, with method and distance
                         qa.review_queue             links a person must look at
                         mart.building_record        one row per building, ready to read
                               │
                               ▼
               check ──► qa.check_result             17 checks: error stops the run, warn routes rows
                               │                     to review or "unknown", info records a fact
                               ▼
            evaluate ──► outputs/evaluation_*.md     an address list → matched / needs review / not found
```

## Sources

All from the Buildings Department on data.gov.hk. Each order dataset has one row per building with a cumulative count, plus the BD block ID, the Lands Department CSU ID and coordinates.

| Key | Dataset | Counts from |
|---|---|---|
| `building_info` | Building information and age records (address EN/TC, block ID, occupation permit date, use) | – |
| `s24_*` | Removal orders, unauthorised building works (BO s.24) | issued 1 May 2023 · closed 1 May 2024 |
| `s26_*` | Orders on dangerous buildings (s.26) | issued 1 May 2023 · closed 1 May 2024 |
| `s26a_*` | Investigation orders, building defects (s.26A) | issued 1 May 2023 · closed **not stated** |
| `s28_*` | Orders on defective drains (s.28) | issued 1 May 2023 · closed 1 May 2024 |
| `s30b_*` | Mandatory Building Inspection Scheme notices (s.30B) | issued 1 May 2023 · closed 1 May 2024 |
| `s30c_*` | Mandatory Window Inspection Scheme notices (s.30C) | issued 1 May 2023 · closed 1 May 2024 |

"Closed" means complied with, withdrawn or superseded. The start dates are read from each dataset's description at load time, not typed in.

## Quick start

Requires [uv](https://docs.astral.sh/uv/) and a PostgreSQL 17 server with PostGIS 3 and `pg_trgm`.

```powershell
copy .env.example .env               # then set the connection values
uv sync
.\scripts\db.ps1 start               # local server (paths at the top of the script)
uv run python -m hkbr all            # fetch, load, build, check
uv run python -m hkbr evaluate samples/addresses.csv
uv run python -m hkbr export-web          # JSON behind the interactive map (outputs/web/data.json)
uv run pytest                        # 20 tests; the database tests need a built database
```

On Windows without an installer, the server used here is the EnterpriseDB binaries zip (PostgreSQL 17.12) with the OSGeo PostGIS 3.7 bundle copied into it, initialised with `initdb` and listening on localhost only. `scripts\db.ps1` and `scripts\psql.ps1` look for it in a `_tools` folder next to the repository (`..\_tools\pgsql`, `..\_tools\pgdata`); set `HKBR_PGBIN` and `HKBR_PGDATA` to use another location.

## What the data showed, and what the code does about it

| Found in the files (downloaded 15 Dec 2026 UTC) | Why it matters | What the code does |
|---|---|---|
| Issued counts start on 1 May 2023, closed counts on 1 May 2024. 3,401 buildings show more s.24 orders closed than issued (Rondall Building: 2 issued, 3 closed). | Issued minus closed is not the number of outstanding orders; for those buildings it is negative. | No "outstanding" column. Every report states each count's start date. A test fails if such a column is added. |
| The s.26A "closed" dataset's description gives no start date. | Its counts cannot be read against a period. | Shown as "start date not stated by the source", never given another dataset's date. A warning check reports it. |
| Matched by block ID, 75% of order rows (23,961 of 32,028) have different address words from the building file, even ignoring word order ("943/949 KING'S RD" vs "949 KING'S RD"). | Matching the BD's own files by address text would fail. | Order rows are linked by block ID. Text matching is used only for addresses a client sends. |
| Block ID 908255 is "ON FAT BUILDING 28 CHEUNG FAT ST" in the order files and "17/19 SAU CHUK YUEN RD" in the building file, 3.1 km apart. | A matching ID can still be wrong. | Distance is a second check: same ID more than 1 km apart is not counted and goes to the review queue. |
| 8 order rows have block IDs missing from the building file. For 7, the nearest building within 30 m has a different address: another street (97/99 KWONG FUK RD → 1/3 TUNG FAT SQUARE) or the next number (26/28 WHAMPOA ST → 24 WHAMPOA ST). | Attaching orders to the nearest point would give them to the wrong building. | Nearest-point links are suggestions in the review queue and are never counted. |
| 1,846 order rows have the CSU ID written as the text `Null`. 2,324 blocks carry several CSU IDs, listed in a different order in different files. | A BD block and a Lands Department building are not one-to-one; comparing the raw strings reports conflicts that are not real. | `Null` and blanks become NULL. CSU IDs are split and sorted before comparing. |
| The `AddressTC` column of all 12 order files holds the English address. | Chinese addresses exist only in the building file. | Chinese matching uses the building file's addresses. |
| 779 buildings have no occupation permit date. | Their age is unknown, not zero. | Age and the 30-year test show "unknown". |
| 5,769 addresses are shared by several blocks, e.g. a tower and its podium at 225 Nathan Rd, or 294 blocks under "SANTA MARIA AVE ROYAL PALMS". | A client's address can cover several blocks with separate records. | The evaluation lists every block under the address with its own records. |

## Evaluating an address list

`uv run python -m hkbr evaluate samples/addresses.csv` reads a CSV with an `address` column (English or Chinese) and writes `outputs/evaluation_addresses.md` and `.csv`. See the [sample result](outputs/evaluation_addresses.md).

1. Normalise the address the same way as the BD addresses (`core.norm_addr_en`, `core.norm_addr_tc` in `sql/00_schema.sql`): drop flat, room and floor; write ranges as `15/16`; abbreviate common words one way; for Chinese, drop 香港/九龍/新界, 樓 and 室.
2. Find candidates: English with trigram similarity (`pg_trgm`), Chinese with character-pair similarity. A street number in the input that the candidate lacks cuts the score.
3. Group candidates that share one address (tower and podium), then decide:
   - **matched**: exact, or score ≥ 0.70 and at least 0.10 ahead of the next address
   - **needs review**: score ≥ 0.40; the best guess is shown but its records are "unknown until confirmed"
   - **not found**: every field is "unknown", never 0

The thresholds were set on the 13 sample addresses only. They are a starting point, not a measured accuracy.

## Checks

`uv run python -m hkbr check` runs 17 checks after every build and stores the results in `qa.check_result`. Errors (any one stops the run): duplicate block IDs, points outside Hong Kong, a count column missing or doubled, Easting/Northing and latitude/longitude more than 5 m apart, an order row not linked, a source losing 20% of its rows since the last file. Warnings and notes are the findings in the table above.

## Limits

- Open data only: per-building counts within each dataset's window. There are no individual orders, dates or outstanding status, and what one count unit is (for example one notice per owner) is not stated in the files: Tak Lee Building, 993 King's Rd, shows 432 MBIS notices issued since May 2023.
- No hazard layers yet (slopes, flooding) and no lookup in the government Address Lookup Service.
- One snapshot so far, so the 20% row-drop check and any month-to-month comparison have nothing to compare yet.
- The tests use the same database as the pipeline.

## Next steps

1. Look up client addresses in the Address Lookup Service and keep its GeoAddress and CSU ID with each match.
2. Add hazard layers (GEO slope catalogue, DSD flooding blackspots) and query them with `ST_DWithin`.
3. Compare each month's snapshot with the last one to list what changed per building.
4. Schedule the monthly run and give the tests their own database.

## Interactive map

An interactive version (orders and notices per 200 m hexagon, the review queue, the checks and the sample evaluation) is at [yutonglee.com/demos/hk-building-records](https://yutonglee.com/demos/hk-building-records/). Its data comes from `python -m hkbr export-web`; the page draws the HK1980 grid directly as SVG, with no map library.

## Data and licence

The data comes from the Buildings Department, HKSAR Government, published on [DATA.GOV.HK](https://data.gov.hk/) under its [terms and conditions](https://data.gov.hk/en/terms-and-conditions). It is downloaded when you run the pipeline and is not stored in this repository, apart from the sample evaluation in `outputs/`. The code is under the MIT licence.

## How this was made

Written with Claude Code (Claude Opus 5.5) at Yutong Li's request, 14–15 December 2026. The findings above come from running it on the real files.
