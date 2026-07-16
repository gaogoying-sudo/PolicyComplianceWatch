PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS structured_source_mapping_reviews (
    source_id TEXT PRIMARY KEY REFERENCES structured_source_registry(source_id),
    source_version_no INTEGER NOT NULL,
    schema_fingerprint TEXT NOT NULL CHECK(length(schema_fingerprint)=64),
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK(status IN ('draft','confirmed')),
    field_map_json TEXT NOT NULL DEFAULT '{}',
    reviewer TEXT NOT NULL,
    current_version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(source_id, source_version_no)
        REFERENCES structured_source_versions(source_id, version_no)
);

CREATE TABLE IF NOT EXISTS structured_source_mapping_review_versions (
    version_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES structured_source_mapping_reviews(source_id),
    version_no INTEGER NOT NULL,
    source_version_no INTEGER NOT NULL,
    schema_fingerprint TEXT NOT NULL CHECK(length(schema_fingerprint)=64),
    status TEXT NOT NULL CHECK(status IN ('draft','confirmed')),
    field_map_json TEXT NOT NULL DEFAULT '{}',
    changed_by TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(source_id, version_no),
    FOREIGN KEY(source_id, source_version_no)
        REFERENCES structured_source_versions(source_id, version_no)
);

CREATE INDEX IF NOT EXISTS idx_structured_source_mapping_reviews_status_updated
ON structured_source_mapping_reviews(status, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_structured_source_mapping_review_versions_source
ON structured_source_mapping_review_versions(source_id, version_no DESC);

CREATE TRIGGER IF NOT EXISTS structured_source_mapping_review_versions_no_update
BEFORE UPDATE ON structured_source_mapping_review_versions
BEGIN
    SELECT RAISE(ABORT, 'structured_source_mapping_review_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS structured_source_mapping_review_versions_no_delete
BEFORE DELETE ON structured_source_mapping_review_versions
BEGIN
    SELECT RAISE(ABORT, 'structured_source_mapping_review_versions_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(14);
