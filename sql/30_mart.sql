-- mart: one row per building, ready to read.
--
-- What the counts mean, and what they do not:
--   sNN_issued = orders/notices issued to this building since that dataset's window_start
--                (1 May 2023 for the current files)
--   sNN_closed = orders/notices complied with, withdrawn or superseded since ITS window_start
--                (1 May 2024 for the current files)
-- The windows differ, and closures can belong to orders issued before either date, so
-- issued minus closed is NOT the number of outstanding orders. This table does not
-- compute one. Only links confirmed by block ID are counted.

DROP TABLE IF EXISTS mart.source_window;

CREATE TABLE mart.source_window AS
SELECT source_key, order_type, status, window_start, fetched_at::date AS fetched_on, row_count, title
FROM core.latest_file
ORDER BY source_key;

DROP TABLE IF EXISTS mart.building_record;

CREATE TABLE mart.building_record AS
WITH asof AS (
    SELECT max(fetched_at)::date AS d FROM core.latest_file
),
counts AS (
    SELECT l.building_block_id AS block_id,
           sum(o.cum_count) FILTER (WHERE o.order_type = 's24'  AND o.status = 'issued') AS s24_issued,
           sum(o.cum_count) FILTER (WHERE o.order_type = 's24'  AND o.status = 'closed') AS s24_closed,
           sum(o.cum_count) FILTER (WHERE o.order_type = 's26'  AND o.status = 'issued') AS s26_issued,
           sum(o.cum_count) FILTER (WHERE o.order_type = 's26'  AND o.status = 'closed') AS s26_closed,
           sum(o.cum_count) FILTER (WHERE o.order_type = 's26a' AND o.status = 'issued') AS s26a_issued,
           sum(o.cum_count) FILTER (WHERE o.order_type = 's26a' AND o.status = 'closed') AS s26a_closed,
           sum(o.cum_count) FILTER (WHERE o.order_type = 's28'  AND o.status = 'issued') AS s28_issued,
           sum(o.cum_count) FILTER (WHERE o.order_type = 's28'  AND o.status = 'closed') AS s28_closed,
           sum(o.cum_count) FILTER (WHERE o.order_type = 's30b' AND o.status = 'issued') AS s30b_issued,
           sum(o.cum_count) FILTER (WHERE o.order_type = 's30b' AND o.status = 'closed') AS s30b_closed,
           sum(o.cum_count) FILTER (WHERE o.order_type = 's30c' AND o.status = 'issued') AS s30c_issued,
           sum(o.cum_count) FILTER (WHERE o.order_type = 's30c' AND o.status = 'closed') AS s30c_closed
    FROM core.order_link l
    JOIN core.order_record o USING (order_record_id)
    WHERE l.confirmed
    GROUP BY l.building_block_id
)
SELECT b.block_id, b.address_en, b.address_tc, b.district_en, b.region_en,
       b.block_type, b.usage, b.op_no, b.op_date,
       CASE WHEN b.op_date IS NULL THEN NULL
            ELSE extract(year FROM age(a.d, b.op_date))::int END                 AS age_years,
       CASE WHEN b.op_date IS NULL THEN 'unknown'
            WHEN age(a.d, b.op_date) >= interval '30 years' THEN 'yes'
            ELSE 'no' END                                                        AS age_30_plus,
       coalesce(c.s24_issued, 0)  AS s24_issued,  coalesce(c.s24_closed, 0)  AS s24_closed,
       coalesce(c.s26_issued, 0)  AS s26_issued,  coalesce(c.s26_closed, 0)  AS s26_closed,
       coalesce(c.s26a_issued, 0) AS s26a_issued, coalesce(c.s26a_closed, 0) AS s26a_closed,
       coalesce(c.s28_issued, 0)  AS s28_issued,  coalesce(c.s28_closed, 0)  AS s28_closed,
       coalesce(c.s30b_issued, 0) AS s30b_issued, coalesce(c.s30b_closed, 0) AS s30b_closed,
       coalesce(c.s30c_issued, 0) AS s30c_issued, coalesce(c.s30c_closed, 0) AS s30c_closed,
       a.d AS records_as_of,
       b.geom
FROM core.building b
CROSS JOIN asof a
LEFT JOIN counts c ON c.block_id = b.block_id;

ALTER TABLE mart.building_record ADD PRIMARY KEY (block_id);
