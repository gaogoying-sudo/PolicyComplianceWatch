PRAGMA foreign_keys = OFF;

BEGIN IMMEDIATE;

DROP TRIGGER IF EXISTS structured_source_field_snapshots_no_update;
DROP TRIGGER IF EXISTS structured_source_field_snapshots_no_delete;
DROP TRIGGER IF EXISTS structured_source_versions_no_update;
DROP TRIGGER IF EXISTS structured_source_versions_no_delete;

ALTER TABLE structured_source_field_snapshots
RENAME TO structured_source_field_snapshots_v7;

ALTER TABLE structured_source_versions
RENAME TO structured_source_versions_v7;

CREATE TABLE structured_source_versions (
    version_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES structured_source_registry(source_id),
    version_no INTEGER NOT NULL,
    source_revision TEXT NOT NULL DEFAULT 'unavailable',
    schema_version TEXT NOT NULL,
    mapping_version TEXT NOT NULL,
    source_locator_json TEXT NOT NULL DEFAULT '{}',
    coverage_summary TEXT NOT NULL DEFAULT '',
    normalized_fields_json TEXT NOT NULL DEFAULT '[]',
    original_field_map_json TEXT NOT NULL DEFAULT '{}',
    target_object_types_json TEXT NOT NULL DEFAULT '[]',
    blocked_confirmations_json TEXT NOT NULL DEFAULT '[]',
    content_hash TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    source_modified_at TEXT NOT NULL DEFAULT '',
    health_status TEXT NOT NULL CHECK(health_status IN ('healthy','partial','degraded','unavailable')),
    coverage_status TEXT NOT NULL CHECK(coverage_status IN ('metadata_only','schema_verified','records_sampled')),
    field_snapshot_status TEXT NOT NULL CHECK(field_snapshot_status IN ('screen_observed','api_verified','unavailable')),
    created_at TEXT NOT NULL,
    UNIQUE(source_id, version_no)
);

INSERT INTO structured_source_versions(
    version_id,source_id,version_no,source_revision,schema_version,mapping_version,
    source_locator_json,coverage_summary,normalized_fields_json,
    original_field_map_json,target_object_types_json,blocked_confirmations_json,
    content_hash,observed_at,source_modified_at,health_status,coverage_status,
    field_snapshot_status,created_at
)
SELECT
    version_id,source_id,version_no,source_revision,schema_version,mapping_version,
    source_locator_json,coverage_summary,normalized_fields_json,
    original_field_map_json,target_object_types_json,blocked_confirmations_json,
    content_hash,observed_at,source_modified_at,health_status,coverage_status,
    field_snapshot_status,created_at
FROM structured_source_versions_v7;

CREATE TABLE structured_source_field_snapshots (
    snapshot_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES structured_source_registry(source_id),
    source_version_no INTEGER NOT NULL,
    resolved_object_type TEXT NOT NULL CHECK(resolved_object_type IN ('sheet','bitable')),
    upstream_revision TEXT NOT NULL,
    schema_fingerprint TEXT NOT NULL CHECK(length(schema_fingerprint)=64),
    field_schema_json TEXT NOT NULL DEFAULT '[]',
    sample_shape_json TEXT NOT NULL DEFAULT '{}',
    cli_version TEXT NOT NULL,
    verified_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(
        source_id,source_version_no,upstream_revision,
        schema_fingerprint,sample_shape_json
    ),
    FOREIGN KEY(source_id, source_version_no)
        REFERENCES structured_source_versions(source_id, version_no)
);

INSERT INTO structured_source_field_snapshots(
    snapshot_id,source_id,source_version_no,resolved_object_type,
    upstream_revision,schema_fingerprint,field_schema_json,sample_shape_json,
    cli_version,verified_at,created_at
)
SELECT
    snapshot_id,source_id,source_version_no,resolved_object_type,
    upstream_revision,schema_fingerprint,field_schema_json,sample_shape_json,
    cli_version,verified_at,created_at
FROM structured_source_field_snapshots_v7;

DROP TABLE structured_source_field_snapshots_v7;
DROP TABLE structured_source_versions_v7;

CREATE INDEX idx_structured_source_versions_source
ON structured_source_versions(source_id, version_no DESC);

CREATE INDEX idx_structured_source_field_snapshots_source
ON structured_source_field_snapshots(source_id, verified_at DESC);

CREATE TRIGGER structured_source_versions_no_update
BEFORE UPDATE ON structured_source_versions
BEGIN
    SELECT RAISE(ABORT, 'structured_source_versions_are_immutable');
END;

CREATE TRIGGER structured_source_versions_no_delete
BEFORE DELETE ON structured_source_versions
BEGIN
    SELECT RAISE(ABORT, 'structured_source_versions_are_immutable');
END;

CREATE TRIGGER structured_source_field_snapshots_no_update
BEFORE UPDATE ON structured_source_field_snapshots
BEGIN
    SELECT RAISE(ABORT, 'structured_source_field_snapshots_are_immutable');
END;

CREATE TRIGGER structured_source_field_snapshots_no_delete
BEFORE DELETE ON structured_source_field_snapshots
BEGIN
    SELECT RAISE(ABORT, 'structured_source_field_snapshots_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(8);

COMMIT;

PRAGMA foreign_keys = ON;
