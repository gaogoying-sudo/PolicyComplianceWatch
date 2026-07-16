PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS structured_source_field_snapshots (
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
    UNIQUE(source_id, source_version_no, upstream_revision, schema_fingerprint),
    FOREIGN KEY(source_id, source_version_no)
        REFERENCES structured_source_versions(source_id, version_no)
);

CREATE INDEX IF NOT EXISTS idx_structured_source_field_snapshots_source
ON structured_source_field_snapshots(source_id, verified_at DESC);

CREATE TRIGGER IF NOT EXISTS structured_source_field_snapshots_no_update
BEFORE UPDATE ON structured_source_field_snapshots
BEGIN
    SELECT RAISE(ABORT, 'structured_source_field_snapshots_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS structured_source_field_snapshots_no_delete
BEFORE DELETE ON structured_source_field_snapshots
BEGIN
    SELECT RAISE(ABORT, 'structured_source_field_snapshots_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(7);
