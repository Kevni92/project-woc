-- name: create_input_table
CREATE TEMP TABLE geo_release_input_batch (
    batch_id text PRIMARY KEY CHECK (batch_id COLLATE "C" ~ '^[0-9a-f]{64}$')
) ON COMMIT DROP;

-- name: read_input_batches
SELECT b.batch_id, b.region_id, b.source, b.data_as_of
FROM geo.import_batch AS b
JOIN pg_temp.geo_release_input_batch AS selected USING (batch_id)
ORDER BY b.batch_id COLLATE "C";

-- name: find_conflict
WITH candidate AS (
    SELECT b.region_id COLLATE "C" AS region_id,
           (b.source || '/' || feature.source_type || '/' || feature.source_key || '/' || feature.layer)
               COLLATE "C" AS id,
           feature.tags,
           ST_AsEWKB(
               CASE
                   WHEN GeometryType(feature.geom) IN ('POLYGON', 'MULTIPOLYGON')
                       THEN ST_Normalize(feature.geom)
                   ELSE feature.geom
               END,
               'XDR'
           ) AS canonical_geom
    FROM pg_temp.geo_release_input_batch AS selected
    JOIN geo.import_batch AS b USING (batch_id)
    JOIN geo.source_feature AS feature USING (batch_id)
)
, conflicting_id AS (
    SELECT id
    FROM candidate
    GROUP BY id
    HAVING count(DISTINCT tags) > 1 OR count(DISTINCT canonical_geom) > 1
)
SELECT conflicting_id.id,
       array_agg(regions.region_id ORDER BY regions.region_id COLLATE "C") AS regions
FROM conflicting_id
JOIN (
    SELECT DISTINCT id, region_id
    FROM candidate
) AS regions USING (id)
GROUP BY conflicting_id.id
ORDER BY conflicting_id.id COLLATE "C"
LIMIT 1;

-- name: insert_release
INSERT INTO geo.release (release_id, data_as_of, attribution)
VALUES (%s, %s, %s);

-- name: insert_release_regions
INSERT INTO geo.release_region (release_id, region_id, batch_id)
SELECT %s, b.region_id, b.batch_id
FROM pg_temp.geo_release_input_batch AS selected
JOIN geo.import_batch AS b USING (batch_id)
ORDER BY b.region_id COLLATE "C";

-- name: insert_release_features_single
INSERT INTO geo.release_feature (release_id, id, layer, tags, geom)
SELECT %s,
       (b.source || '/' || feature.source_type || '/' || feature.source_key || '/' || feature.layer)
           COLLATE "C",
       feature.layer,
       feature.tags,
       feature.geom
FROM pg_temp.geo_release_input_batch AS selected
JOIN geo.import_batch AS b USING (batch_id)
JOIN geo.source_feature AS feature USING (batch_id);

-- name: insert_release_features_multiple
WITH candidate AS (
    SELECT (b.source || '/' || feature.source_type || '/' || feature.source_key || '/' || feature.layer)
               COLLATE "C" AS id,
           b.region_id COLLATE "C" AS region_id,
           feature.layer,
           feature.tags,
           feature.geom
    FROM pg_temp.geo_release_input_batch AS selected
    JOIN geo.import_batch AS b USING (batch_id)
    JOIN geo.source_feature AS feature USING (batch_id)
)
INSERT INTO geo.release_feature (release_id, id, layer, tags, geom)
SELECT %s, chosen.id, chosen.layer, chosen.tags, chosen.geom
FROM (
    SELECT DISTINCT ON (id COLLATE "C") id, region_id, layer, tags, geom
    FROM candidate
    ORDER BY id COLLATE "C", region_id COLLATE "C"
) AS chosen;

-- name: activate_release
INSERT INTO geo.active_release (slot, release_id)
VALUES (true, %s)
ON CONFLICT (slot) DO UPDATE SET release_id = EXCLUDED.release_id;

-- name: read_release
SELECT data_as_of, attribution
FROM geo.release
WHERE release_id = %s;

-- name: read_release_regions
SELECT region_id, batch_id
FROM geo.release_region
WHERE release_id = %s
ORDER BY region_id COLLATE "C";

-- name: count_release_features
SELECT count(*)
FROM geo.release_feature
WHERE release_id = %s;
