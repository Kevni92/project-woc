-- Binary COPY pairs. The importer substitutes the validated __BATCH_ID__ token.
-- Source queries run in the isolated staging database; targets run inside one
-- transaction on the selected WOC database.

-- name: features_source
COPY (
    SELECT '__BATCH_ID__'::text, f.osm_type::text, f.osm_id::text,
           f.layer, f.tags, f.geom
    FROM geo_flex.feature AS f
    WHERE f.geom IS NOT NULL
      AND NOT ST_IsEmpty(f.geom)
      AND ST_IsValid(f.geom)
      AND ST_SRID(f.geom) = 4326
      AND ST_NDims(f.geom) = 2
      AND GeometryType(f.geom) IN (
          'POINT', 'MULTIPOINT', 'LINESTRING', 'MULTILINESTRING', 'POLYGON', 'MULTIPOLYGON'
      )
    ORDER BY f.osm_type, f.osm_id, f.layer
) TO STDOUT WITH (FORMAT BINARY);

-- name: features_target
COPY geo.source_feature (batch_id, source_type, source_key, layer, tags, geom)
FROM STDIN WITH (FORMAT BINARY);

-- name: nodes_source
COPY (
    WITH complete_ways AS (
        SELECT w.osm_id, w.nodes
        FROM geo_flex.routing_way AS w
        CROSS JOIN LATERAL jsonb_array_elements_text(w.nodes) AS n(node_key)
        LEFT JOIN geo_middle.woc_nodes AS middle_node ON middle_node.id = n.node_key::bigint
        GROUP BY w.osm_id, w.nodes, w.geom
        HAVING count(*) >= 2
           AND count(middle_node.id) = count(*)
           AND w.geom IS NOT NULL
           AND NOT ST_IsEmpty(w.geom)
           AND ST_IsValid(w.geom)
           AND ST_SRID(w.geom) = 4326
           AND ST_NDims(w.geom) = 2
           AND GeometryType(w.geom) = 'LINESTRING'
    ), referenced_nodes AS (
        SELECT n.node_key::bigint AS id
        FROM complete_ways AS w
        CROSS JOIN LATERAL jsonb_array_elements_text(w.nodes) AS n(node_key)
        UNION
        SELECT (member.value->>'key')::bigint
        FROM geo_flex.routing_relation AS r
        CROSS JOIN LATERAL jsonb_array_elements(r.members) AS member(value)
        WHERE member.value->>'type' = 'N'
        UNION
        SELECT tagged.osm_id
        FROM geo_flex.routing_tagged_node AS tagged
    )
    SELECT '__BATCH_ID__'::text, middle_node.id::text,
           COALESCE(tagged.tags, '{}'::jsonb),
           ST_SetSRID(
               ST_MakePoint(middle_node.lon::double precision / 10000000.0,
                            middle_node.lat::double precision / 10000000.0),
               4326
           )
    FROM (SELECT DISTINCT id FROM referenced_nodes) AS reference
    JOIN geo_middle.woc_nodes AS middle_node ON middle_node.id = reference.id
    LEFT JOIN geo_flex.routing_tagged_node AS tagged ON tagged.osm_id = middle_node.id
    ORDER BY middle_node.id
) TO STDOUT WITH (FORMAT BINARY);

-- name: nodes_target
COPY geo.source_node (batch_id, node_key, tags, geom)
FROM STDIN WITH (FORMAT BINARY);

-- name: ways_source
COPY (
    SELECT '__BATCH_ID__'::text, w.osm_id::text,
           ARRAY(
               SELECT n.node_key
               FROM jsonb_array_elements_text(w.nodes) WITH ORDINALITY AS n(node_key, ordinal)
               ORDER BY n.ordinal
           )::text[],
           w.tags, w.geom
    FROM geo_flex.routing_way AS w
    WHERE w.geom IS NOT NULL
      AND NOT ST_IsEmpty(w.geom)
      AND ST_IsValid(w.geom)
      AND ST_SRID(w.geom) = 4326
      AND ST_NDims(w.geom) = 2
      AND GeometryType(w.geom) = 'LINESTRING'
      AND jsonb_array_length(w.nodes) >= 2
      AND NOT EXISTS (
          SELECT 1
          FROM jsonb_array_elements_text(w.nodes) AS n(node_key)
          LEFT JOIN geo_middle.woc_nodes AS middle_node ON middle_node.id = n.node_key::bigint
          WHERE middle_node.id IS NULL
      )
    ORDER BY w.osm_id
) TO STDOUT WITH (FORMAT BINARY);

-- name: ways_target
COPY geo.source_way (batch_id, way_key, node_refs, tags, geom)
FROM STDIN WITH (FORMAT BINARY);

-- name: relations_source
COPY (
    SELECT '__BATCH_ID__'::text, r.osm_id::text, r.members, r.tags
    FROM geo_flex.routing_relation AS r
    ORDER BY r.osm_id
) TO STDOUT WITH (FORMAT BINARY);

-- name: relations_target
COPY geo.source_relation (batch_id, relation_key, members, tags)
FROM STDIN WITH (FORMAT BINARY);
