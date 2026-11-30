-- name: active_release
SELECT active.release_id, release.data_as_of, release.attribution
FROM geo.active_release AS active
JOIN geo.release AS release USING (release_id)
WHERE active.slot = true;

-- name: tile_features
WITH requested_release AS MATERIALIZED (
    SELECT release_id
    FROM geo.release
    WHERE release_id = %s
),
tile_bounds AS MATERIALIZED (
    SELECT tile.geom_3857, ST_Transform(tile.geom_3857, 4326) AS geom_4326
    FROM (SELECT ST_TileEnvelope(%s, %s, %s) AS geom_3857) AS tile
),
candidates AS MATERIALIZED (
    SELECT feature.id, feature.layer, feature.geom, feature.tags ->> 'name' AS name
    FROM requested_release AS requested
    JOIN geo.release_feature AS feature USING (release_id)
    CROSS JOIN tile_bounds AS tile
    WHERE feature.layer = ANY(%s::text[])
      AND feature.geom && tile.geom_4326
    LIMIT 5001
),
candidate_count AS MATERIALIZED (
    SELECT count(*)::integer AS value
    FROM candidates
),
clipped AS MATERIALIZED (
    SELECT candidate.id,
           candidate.layer,
           candidate.name,
           ST_CollectionExtract(
               ST_Intersection(candidate.geom, tile.geom_4326),
               ST_Dimension(candidate.geom) + 1
           ) AS geom
    FROM candidates AS candidate
    CROSS JOIN tile_bounds AS tile
    CROSS JOIN candidate_count AS count
    WHERE count.value <= 5000
),
features AS MATERIALIZED (
    SELECT id,
           layer,
           name,
           ST_AsGeoJSON(
               CASE WHEN ST_Dimension(geom) = 2 THEN ST_ForcePolygonCCW(geom) ELSE geom END,
               15,
               0
           ) AS geometry_json
    FROM clipped
    WHERE NOT ST_IsEmpty(geom)
)
SELECT EXISTS (SELECT 1 FROM requested_release) AS release_exists,
       candidate_count.value AS candidate_count,
       features.id,
       features.layer,
       features.name,
       features.geometry_json
FROM candidate_count
LEFT JOIN features ON true
ORDER BY features.id COLLATE "C";
