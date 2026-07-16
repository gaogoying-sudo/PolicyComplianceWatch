PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS structured_source_registry (
    source_id TEXT PRIMARY KEY,
    source_key TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    source_archetype TEXT NOT NULL CHECK(source_archetype IN (
        'project_plan_risk',
        'product_sample_baseline',
        'regulation_market',
        'test_checklist_evidence',
        'report_certificate_delivery',
        'institution_resource',
        'navigation_process_experience'
    )),
    source_kind TEXT NOT NULL CHECK(source_kind IN ('bitable','sheet','wiki')),
    source_url TEXT NOT NULL,
    access_mode TEXT NOT NULL DEFAULT 'read_only' CHECK(access_mode='read_only'),
    privacy_level TEXT NOT NULL DEFAULT 'private' CHECK(privacy_level IN ('private','restricted')),
    health_status TEXT NOT NULL CHECK(health_status IN ('healthy','partial','degraded','unavailable')),
    coverage_status TEXT NOT NULL CHECK(coverage_status IN ('metadata_only','schema_verified','records_sampled')),
    field_snapshot_status TEXT NOT NULL CHECK(field_snapshot_status IN ('screen_observed','api_verified','unavailable')),
    current_version INTEGER NOT NULL DEFAULT 1,
    latest_observed_at TEXT NOT NULL,
    latest_source_modified_at TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS structured_source_versions (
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
    UNIQUE(source_id, version_no),
    UNIQUE(source_id, content_hash)
);

CREATE INDEX IF NOT EXISTS idx_structured_sources_health_archetype
ON structured_source_registry(health_status, source_archetype, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_structured_source_versions_source
ON structured_source_versions(source_id, version_no DESC);

CREATE TRIGGER IF NOT EXISTS structured_source_versions_no_update
BEFORE UPDATE ON structured_source_versions
BEGIN
    SELECT RAISE(ABORT, 'structured_source_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS structured_source_versions_no_delete
BEFORE DELETE ON structured_source_versions
BEGIN
    SELECT RAISE(ABORT, 'structured_source_versions_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(5);
