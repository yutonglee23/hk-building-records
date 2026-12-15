-- Schemas, raw tables and helper functions. Safe to run again.
--   raw  : files and rows exactly as downloaded
--   core : typed, cleaned tables (one building per block_id) and the order-to-building links
--   mart : one row per building, ready to read
--   qa   : data-quality results and the manual review queue

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS mart;
CREATE SCHEMA IF NOT EXISTS qa;

-- One row per downloaded file. (source_key, sha256) is unique, which makes loading idempotent.
CREATE TABLE IF NOT EXISTS raw.source_file (
    id            bigserial PRIMARY KEY,
    source_key    text        NOT NULL,
    kind          text        NOT NULL CHECK (kind IN ('building', 'order')),
    order_type    text,
    status        text        CHECK (status IN ('issued', 'closed')),
    url           text        NOT NULL,
    package       text        NOT NULL,
    title         text,
    notes         text,
    window_start  date,       -- "issued after 1 May 2023" -> 2023-05-01, read from notes
    fetched_at    timestamptz NOT NULL,
    sha256        text        NOT NULL,
    bytes         bigint      NOT NULL,
    row_count     integer     NOT NULL,
    snapshot      text        NOT NULL,  -- data/raw/<snapshot>/
    loaded_at     timestamptz NOT NULL DEFAULT now(),
    UNIQUE (source_key, sha256)
);

-- Every CSV row, unchanged, as JSON.
CREATE TABLE IF NOT EXISTS raw.source_row (
    source_file_id bigint  NOT NULL REFERENCES raw.source_file (id) ON DELETE CASCADE,
    row_no         integer NOT NULL,
    data           jsonb   NOT NULL,
    PRIMARY KEY (source_file_id, row_no)
);

CREATE TABLE IF NOT EXISTS qa.check_result (
    run_at       timestamptz NOT NULL,
    check_name   text        NOT NULL,
    severity     text        NOT NULL CHECK (severity IN ('error', 'warn', 'info')),
    failing_rows bigint      NOT NULL,
    passed       boolean     NOT NULL,
    note         text,
    PRIMARY KEY (run_at, check_name)
);

-- Empty strings and the literal text 'Null' both mean "no value" in these files.
CREATE OR REPLACE FUNCTION core.nullish(t text) RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT CASE WHEN btrim(coalesce(t, '')) = ''
                  OR upper(btrim(t)) IN ('NULL', 'N/A', 'NA', '-') THEN NULL
                ELSE btrim(t) END
$$;

-- English address -> one comparable form. The same function is applied to the
-- Buildings Department addresses and to any address a client sends.
--   * flat, room, shop and floor are dropped (we match buildings, not units)
--   * "15-16" and "15 - 16" become "15/16", as the BD writes ranges
--   * a trailing HONG KONG / KOWLOON / NEW TERRITORIES is dropped
--   * common words are abbreviated one way (ROAD -> RD, HOUSE -> HSE, ...)
CREATE OR REPLACE FUNCTION core.norm_addr_en(a text) RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    WITH s AS (
        SELECT upper(coalesce(a, '')) AS x
    ), cleaned AS (
        SELECT regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(
                   x,
                   '\m(FLAT|FLT|RM|ROOM|UNIT|SHOP|SUITE)\s*[A-Z]?[0-9]*[A-Z]?\M', ' ', 'g'),
                   '\m(\d{1,3}|G|UG|LG)\s*/\s*F\M', ' ', 'g'),
                   '\m\d{1,3}(ST|ND|RD|TH)\s+FLOOR\M|\mFLOOR\M', ' ', 'g'),
                   '(\d+)\s*[-–]\s*(\d+)', '\1/\2', 'g'),
                   '\m(NO\.?|NOS\.?)\s+(\d)', '\2', 'g') AS x
        FROM s
    ), words AS (
        SELECT regexp_replace(
                   regexp_replace(x, '[^A-Z0-9/&]+', ' ', 'g'),
                   '(\s(HONG KONG|HK|KOWLOON|KLN|NEW TERRITORIES|N T|NT))+\s*$', '') AS x
        FROM cleaned
    )
    SELECT coalesce(string_agg(coalesce(m.abbr, w.word), ' ' ORDER BY w.n), '')
    FROM words,
         regexp_split_to_table(btrim(words.x), '\s+') WITH ORDINALITY AS w(word, n)
    LEFT JOIN (VALUES
        ('ROAD', 'RD'), ('STREET', 'ST'), ('AVENUE', 'AVE'), ('BLOCK', 'BLK'),
        ('HOUSE', 'HSE'), ('BUILDING', 'BLDG'), ('BUILDINGS', 'BLDG'), ('BLDG', 'BLDG'),
        ('CENTRE', 'CTR'), ('CENTER', 'CTR'), ('MANSIONS', 'MANSION'),
        ('GARDENS', 'GDN'), ('GARDEN', 'GDN'), ('COURT', 'CT'), ('TERRACE', 'TER'),
        ('DRIVE', 'DR'), ('LANE', 'LN'), ('PLACE', 'PL'), ('INDUSTRIAL', 'IND'),
        ('TOWER', 'TWR'), ('WEST', 'W'), ('EAST', 'E'), ('NORTH', 'N'), ('SOUTH', 'S'),
        ('INVESTMENT', 'INVT')
    ) AS m(word, abbr) ON m.word = w.word
    WHERE w.word <> ''
$$;

-- Chinese address -> one comparable form: no spaces or punctuation, no leading
-- 香港/九龍/新界, no floor or flat (樓, 室, 地下). 座 is kept: it names the block.
CREATE OR REPLACE FUNCTION core.norm_addr_tc(a text) RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT regexp_replace(regexp_replace(regexp_replace(regexp_replace(
               coalesce(a, ''),
               '([0-9]+)\s*[-–至]\s*([0-9]+)', '\1/\2', 'g'),           -- 16-18號 -> 16/18號
               '[[:space:],.:;()，、。．：；（）「」『』]+', '', 'g'),      -- keep "/" in 16/18
               '^(中國)?(香港|九龍|新界)+', ''),
               '(地下|閣樓|[0-9]+樓|[A-Za-z0-9]+室|[A-Za-z0-9]+號舖)', '', 'g')
$$;

-- Street numbers in an address: "15/16 YIU TUNG ST" -> {15,16}
CREATE OR REPLACE FUNCTION core.addr_numbers(a text) RETURNS text[]
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT coalesce(array_agg(DISTINCT n), '{}')
    FROM regexp_matches(coalesce(a, ''), '\m(\d+)[A-Z]?\M', 'g') AS m(g),
         LATERAL (SELECT m.g[1] AS n) AS x
$$;

-- Character pairs, for comparing Chinese text (trigram matching does not help there).
CREATE OR REPLACE FUNCTION core.bigrams(t text) RETURNS text[]
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT coalesce(array_agg(DISTINCT substr(t, i, 2)), '{}')
    FROM generate_series(1, greatest(char_length(coalesce(t, '')) - 1, 0)) AS i
$$;

-- Dice similarity of two sets: 2|A∩B| / (|A|+|B|), from 0 to 1.
CREATE OR REPLACE FUNCTION core.dice(a text[], b text[]) RETURNS double precision
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT CASE WHEN cardinality(a) + cardinality(b) = 0 THEN 0
                ELSE 2.0 * (SELECT count(*) FROM (SELECT unnest(a) INTERSECT SELECT unnest(b)) i)
                     / (cardinality(a) + cardinality(b)) END
$$;
