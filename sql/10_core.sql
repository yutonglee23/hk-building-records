-- core: typed tables built from the latest file of each source.
-- raw is the record of what was downloaded; core can be dropped and rebuilt from it at any time.

CREATE OR REPLACE VIEW core.latest_file AS
SELECT DISTINCT ON (source_key) *
FROM raw.source_file
ORDER BY source_key, fetched_at DESC, id DESC;

DROP TABLE IF EXISTS core.order_record CASCADE;
DROP TABLE IF EXISTS core.building CASCADE;

-- One row per building block (tower or podium), from "Building information and age records".
CREATE TABLE core.building (
    block_id        text PRIMARY KEY,           -- Buildings Department block ID
    address_en      text NOT NULL,
    address_tc      text,
    district_en     text,
    district_tc     text,
    region_en       text,
    op_no           text,                       -- occupation permit number
    op_date         date,                       -- occupation permit date; NULL = unknown, never "new"
    block_type      text,                       -- Tower / Podium
    usage           text,                       -- Residential/Composite, Office/Commercial, Industrial, Others
    geom            geometry(Point, 2326) NOT NULL,   -- HK1980 Grid, metres
    addr_norm_en    text NOT NULL,
    addr_norm_tc    text,
    addr_numbers    text[] NOT NULL,
    tc_bigrams      text[] NOT NULL,
    source_file_id  bigint NOT NULL,
    row_no          integer NOT NULL
);

INSERT INTO core.building
SELECT DISTINCT ON (block_id) *
FROM (
    SELECT core.nullish(r.data->>'NSEARCH1_E')                    AS block_id,
           core.nullish(r.data->>'ADDRESS_E')                     AS address_en,
           core.nullish(r.data->>'ADDRESS_C')                     AS address_tc,
           core.nullish(r.data->>'SEARCH1_E')                     AS district_en,
           core.nullish(r.data->>'SEARCH1_C')                     AS district_tc,
           core.nullish(r.data->>'SEARCH2_E')                     AS region_en,
           core.nullish(r.data->>'NSEARCH2_E')                    AS op_no,
           CASE WHEN r.data->>'NSEARCH3_E' ~ '^\d{4}-\d{2}-\d{2}$'
                THEN (r.data->>'NSEARCH3_E')::date END            AS op_date,
           core.nullish(r.data->>'NSEARCH4_E')                    AS block_type,
           core.nullish(r.data->>'NSEARCH5_E')                    AS usage,
           ST_Transform(ST_SetSRID(ST_MakePoint((r.data->>'LONGITUDE')::float8,
                                                (r.data->>'LATITUDE')::float8), 4326), 2326) AS geom,
           core.norm_addr_en(r.data->>'ADDRESS_E')                AS addr_norm_en,
           core.norm_addr_tc(r.data->>'ADDRESS_C')                AS addr_norm_tc,
           core.addr_numbers(core.norm_addr_en(r.data->>'ADDRESS_E')) AS addr_numbers,
           core.bigrams(core.norm_addr_tc(r.data->>'ADDRESS_C'))  AS tc_bigrams,
           r.source_file_id,
           r.row_no
    FROM core.latest_file f
    JOIN raw.source_row r ON r.source_file_id = f.id
    WHERE f.source_key = 'building_info'
      AND core.nullish(r.data->>'NSEARCH1_E') IS NOT NULL
) b
ORDER BY block_id, row_no;

CREATE INDEX building_geom_gix      ON core.building USING gist (geom);
CREATE INDEX building_addr_en_trgm  ON core.building USING gin (addr_norm_en gin_trgm_ops);
CREATE INDEX building_tc_bigrams    ON core.building USING gin (tc_bigrams);

-- One row per building per order dataset. Each count is cumulative from that
-- dataset's own start date (window_start): issued and closed start on different dates.
CREATE TABLE core.order_record (
    order_record_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_key      text    NOT NULL,
    order_type      text    NOT NULL,
    status          text    NOT NULL,
    window_start    date,
    block_id        text,
    csuid_raw       text,                       -- as in the file; NULL when it says "Null"
    csuids          text[],                     -- Lands Department building CSU IDs, split and sorted:
                                                -- one BD block can cover several LandsD buildings
    address_en      text,
    address_tc_raw  text,                       -- the file's "AddressTC" column, kept to check what it holds
    block_type      text,                       -- TOW / POD
    cum_count       integer,
    count_columns   integer NOT NULL,           -- how many Cum_*_EN columns the row had (expect 1)
    geom            geometry(Point, 2326),      -- from Easting/Northing (HK1980 Grid)
    geom_from_wgs84 geometry(Point, 2326),      -- from Latitude/Longitude, to cross-check the two
    last_update     timestamp,
    source_file_id  bigint  NOT NULL,
    row_no          integer NOT NULL,
    UNIQUE (source_key, block_id)
);

INSERT INTO core.order_record
    (source_key, order_type, status, window_start, block_id, csuid_raw, csuids, address_en, address_tc_raw,
     block_type, cum_count, count_columns, geom, geom_from_wgs84, last_update, source_file_id, row_no)
SELECT f.source_key, f.order_type, f.status, f.window_start,
       core.nullish(r.data->>'BLOCK_ID_EN'),
       core.nullish(r.data->>'CSUID_EN'),
       (SELECT array_agg(btrim(x) ORDER BY btrim(x))
        FROM unnest(string_to_array(core.nullish(r.data->>'CSUID_EN'), ',')) AS x
        WHERE btrim(x) <> ''),
       core.nullish(r.data->>'AddressEN'),
       core.nullish(r.data->>'AddressTC'),
       core.nullish(r.data->>'Block_TypeEN'),
       CASE WHEN c.count_text ~ '^\d+$' THEN c.count_text::integer END,
       c.n_columns,
       CASE WHEN r.data->>'Easting' ~ '^\d+(\.\d+)?$' AND r.data->>'Northing' ~ '^\d+(\.\d+)?$'
            THEN ST_SetSRID(ST_MakePoint((r.data->>'Easting')::float8, (r.data->>'Northing')::float8), 2326) END,
       CASE WHEN r.data->>'Latitude' ~ '^\d+(\.\d+)?$' AND r.data->>'Longitude' ~ '^\d+(\.\d+)?$'
            THEN ST_Transform(ST_SetSRID(ST_MakePoint((r.data->>'Longitude')::float8,
                                                      (r.data->>'Latitude')::float8), 4326), 2326) END,
       CASE WHEN r.data->>'LastUpdate' ~ '^\d{4}-\d{2}-\d{2}' THEN (r.data->>'LastUpdate')::timestamp END,
       r.source_file_id, r.row_no
FROM core.latest_file f
JOIN raw.source_row r ON r.source_file_id = f.id
CROSS JOIN LATERAL (
    SELECT count(*)::int AS n_columns, min(core.nullish(value)) AS count_text
    FROM jsonb_each_text(r.data)
    WHERE key ~ '^Cum_.*_EN$'
) c
WHERE f.kind = 'order';

CREATE INDEX order_record_block ON core.order_record (block_id);
CREATE INDEX order_record_geom  ON core.order_record USING gist (geom);
