CREATE SCHEMA geo;
CREATE SCHEMA world_content;
CREATE SCHEMA gameplay;

REVOKE ALL ON SCHEMA geo, world_content, gameplay FROM PUBLIC;
DO $$
BEGIN
    EXECUTE format('REVOKE CREATE ON DATABASE %I FROM PUBLIC', current_database());
END;
$$;

CREATE TABLE geo.schema_migration (
    name text PRIMARY KEY,
    sha256 text NOT NULL CHECK (sha256 COLLATE "C" ~ '^[0-9a-f]{64}$')
);

CREATE TABLE geo.import_batch (
    batch_id text PRIMARY KEY CHECK (batch_id COLLATE "C" ~ '^[0-9a-f]{64}$'),
    region_id text NOT NULL CHECK (region_id COLLATE "C" ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    source text NOT NULL CHECK (source IN ('osm', 'breakwater')),
    pipeline_version text NOT NULL CHECK (pipeline_version <> ''),
    sha256 text NOT NULL CHECK (sha256 COLLATE "C" ~ '^[0-9a-f]{64}$'),
    source_url text NOT NULL CHECK (source_url <> ''),
    size_bytes bigint NOT NULL CHECK (size_bytes > 0),
    data_as_of timestamptz,
    replication_sequence bigint CHECK (replication_sequence IS NULL OR replication_sequence > 0),
    replication_url text CHECK (replication_url IS NULL OR replication_url <> ''),
    license text NOT NULL CHECK (license <> ''),
    diagnostics jsonb NOT NULL CHECK (jsonb_typeof(diagnostics) = 'object'),
    CHECK (
        source <> 'osm'
        OR (data_as_of IS NOT NULL AND replication_sequence IS NOT NULL AND replication_url IS NOT NULL)
    )
);

CREATE TABLE geo.source_feature (
    batch_id text NOT NULL REFERENCES geo.import_batch(batch_id),
    source_type text NOT NULL CHECK (source_type IN ('N', 'W', 'R', 'F')),
    source_key text NOT NULL CHECK (source_key COLLATE "C" ~ '^[A-Za-z0-9._-]+$'),
    layer text NOT NULL CHECK (layer IN ('address', 'building', 'landuse', 'path', 'poi', 'road', 'transport', 'water')),
    tags jsonb NOT NULL CHECK (jsonb_typeof(tags) = 'object'),
    geom geometry(Geometry, 4326) NOT NULL,
    PRIMARY KEY (batch_id, source_type, source_key, layer),
    CHECK (ST_NDims(geom) = 2),
    CHECK (NOT ST_IsEmpty(geom)),
    CHECK (ST_IsValid(geom)),
    CHECK (GeometryType(geom) IN ('POINT', 'MULTIPOINT', 'LINESTRING', 'MULTILINESTRING', 'POLYGON', 'MULTIPOLYGON'))
);
CREATE INDEX source_feature_geom_gix ON geo.source_feature USING GIST (geom);

CREATE TABLE geo.source_node (
    batch_id text NOT NULL REFERENCES geo.import_batch(batch_id),
    node_key text NOT NULL CHECK (node_key COLLATE "C" ~ '^[A-Za-z0-9._-]+$'),
    tags jsonb NOT NULL CHECK (jsonb_typeof(tags) = 'object'),
    geom geometry(Point, 4326) NOT NULL,
    PRIMARY KEY (batch_id, node_key),
    CHECK (ST_NDims(geom) = 2),
    CHECK (NOT ST_IsEmpty(geom)),
    CHECK (ST_IsValid(geom))
);

CREATE TABLE geo.source_way (
    batch_id text NOT NULL REFERENCES geo.import_batch(batch_id),
    way_key text NOT NULL CHECK (way_key COLLATE "C" ~ '^[A-Za-z0-9._-]+$'),
    node_refs text[] NOT NULL CHECK (
        cardinality(node_refs) >= 2 AND array_position(node_refs, NULL) IS NULL
    ),
    tags jsonb NOT NULL CHECK (jsonb_typeof(tags) = 'object'),
    geom geometry(LineString, 4326) NOT NULL,
    PRIMARY KEY (batch_id, way_key),
    CHECK (ST_NDims(geom) = 2),
    CHECK (NOT ST_IsEmpty(geom)),
    CHECK (ST_IsValid(geom))
);

CREATE TABLE geo.source_relation (
    batch_id text NOT NULL REFERENCES geo.import_batch(batch_id),
    relation_key text NOT NULL CHECK (relation_key COLLATE "C" ~ '^[A-Za-z0-9._-]+$'),
    members jsonb NOT NULL CHECK (jsonb_typeof(members) = 'array'),
    tags jsonb NOT NULL CHECK (jsonb_typeof(tags) = 'object'),
    PRIMARY KEY (batch_id, relation_key)
);

CREATE TABLE geo.release (
    release_id text PRIMARY KEY CHECK (release_id COLLATE "C" ~ '^[0-9a-f]{64}$'),
    data_as_of timestamptz,
    attribution jsonb NOT NULL CHECK (jsonb_typeof(attribution) = 'array')
);

CREATE TABLE geo.release_region (
    release_id text NOT NULL REFERENCES geo.release(release_id),
    region_id text NOT NULL CHECK (region_id COLLATE "C" ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    batch_id text NOT NULL REFERENCES geo.import_batch(batch_id),
    PRIMARY KEY (release_id, region_id)
);

CREATE TABLE geo.release_feature (
    release_id text NOT NULL REFERENCES geo.release(release_id),
    id text COLLATE "C" NOT NULL CHECK (id <> ''),
    layer text NOT NULL CHECK (layer IN ('address', 'building', 'landuse', 'path', 'poi', 'road', 'transport', 'water')),
    tags jsonb NOT NULL CHECK (jsonb_typeof(tags) = 'object'),
    geom geometry(Geometry, 4326) NOT NULL,
    PRIMARY KEY (release_id, id),
    CHECK (ST_NDims(geom) = 2),
    CHECK (NOT ST_IsEmpty(geom)),
    CHECK (ST_IsValid(geom)),
    CHECK (GeometryType(geom) IN ('POINT', 'MULTIPOINT', 'LINESTRING', 'MULTILINESTRING', 'POLYGON', 'MULTIPOLYGON'))
);
CREATE INDEX release_feature_release_layer_id_idx ON geo.release_feature (release_id, layer, id);
CREATE INDEX release_feature_geom_gix ON geo.release_feature USING GIST (geom);

CREATE TABLE geo.active_release (
    slot boolean PRIMARY KEY DEFAULT true CHECK (slot),
    release_id text NOT NULL REFERENCES geo.release(release_id)
);

REVOKE ALL ON ALL TABLES IN SCHEMA geo, world_content, gameplay FROM PUBLIC;
GRANT USAGE ON SCHEMA geo TO woc_geo_writer, woc_geo_reader;
GRANT SELECT, INSERT ON TABLE
    geo.import_batch,
    geo.source_feature,
    geo.source_node,
    geo.source_way,
    geo.source_relation,
    geo.release,
    geo.release_region,
    geo.release_feature,
    geo.active_release
TO woc_geo_writer;
GRANT UPDATE ON TABLE geo.active_release TO woc_geo_writer;
GRANT SELECT ON TABLE geo.release, geo.active_release, geo.release_feature TO woc_geo_reader;
