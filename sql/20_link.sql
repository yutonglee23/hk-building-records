-- Link every order record to one building.
--   block_id      : the record's BD block ID is in core.building and the two points are
--                   within 1 km. Accepted automatically.
--   block_id_far  : same block ID, but the points are more than 1 km apart, so the ID
--                   probably points at a different building in one of the files. Not counted.
--   nearest_point : the block ID is not in core.building, but a building point lies within
--                   30 m. A guess: it goes to the review queue and is NOT counted.
--   unmatched     : neither. Goes to the review queue.

DROP TABLE IF EXISTS core.order_link CASCADE;

CREATE TABLE core.order_link (
    order_record_id   bigint PRIMARY KEY REFERENCES core.order_record (order_record_id),
    method            text NOT NULL
                      CHECK (method IN ('block_id', 'block_id_far', 'nearest_point', 'unmatched')),
    building_block_id text REFERENCES core.building (block_id),
    distance_m        double precision,         -- record point to building point
    confirmed         boolean NOT NULL          -- only confirmed links are counted in mart
);

INSERT INTO core.order_link
SELECT o.order_record_id,
       CASE WHEN b.block_id IS NOT NULL AND ST_DWithin(o.geom, b.geom, 1000) THEN 'block_id'
            WHEN b.block_id IS NOT NULL THEN 'block_id_far'
            WHEN n.block_id IS NOT NULL THEN 'nearest_point'
            ELSE 'unmatched' END,
       coalesce(b.block_id, n.block_id),
       CASE WHEN b.block_id IS NOT NULL THEN ST_Distance(o.geom, b.geom) ELSE n.distance_m END,
       b.block_id IS NOT NULL AND ST_DWithin(o.geom, b.geom, 1000)
FROM core.order_record o
LEFT JOIN core.building b ON b.block_id = o.block_id
LEFT JOIN LATERAL (
    SELECT b2.block_id, ST_Distance(o.geom, b2.geom) AS distance_m
    FROM core.building b2
    WHERE b.block_id IS NULL
      AND o.geom IS NOT NULL
      AND ST_DWithin(o.geom, b2.geom, 30)
    ORDER BY o.geom <-> b2.geom
    LIMIT 1
) n ON true;

-- Everything a person should look at before it is trusted.
DROP TABLE IF EXISTS qa.review_queue;

CREATE TABLE qa.review_queue AS
SELECT CASE l.method
           WHEN 'nearest_point' THEN 'block ID not in building list; nearest building suggested (not counted)'
           WHEN 'unmatched'     THEN 'block ID not in building list; no building within 30 m (not counted)'
           WHEN 'block_id_far'  THEN 'same block ID, points more than 1 km apart (not counted)'
           ELSE 'same block ID, points 50 m to 1 km apart (counted; check estate layout)' END AS reason,
       o.source_key, o.block_id, o.csuid_raw, o.address_en,
       l.building_block_id AS suggested_block_id,
       b.address_en        AS suggested_address,
       round(l.distance_m::numeric, 1) AS distance_m
FROM core.order_link l
JOIN core.order_record o USING (order_record_id)
LEFT JOIN core.building b ON b.block_id = l.building_block_id
WHERE l.method <> 'block_id' OR l.distance_m > 50;
