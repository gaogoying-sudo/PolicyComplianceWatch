PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS certification_project_configuration_baselines (
    baseline_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES certification_projects(project_id),
    current_version INTEGER NOT NULL DEFAULT 1 CHECK(current_version >= 1),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(baseline_id, project_id)
);

CREATE TABLE IF NOT EXISTS certification_project_configuration_baseline_versions (
    version_id TEXT PRIMARY KEY,
    baseline_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    version_no INTEGER NOT NULL CHECK(version_no >= 1),
    baseline_name TEXT NOT NULL CHECK(length(baseline_name) BETWEEN 4 AND 200),
    model_scope_json TEXT NOT NULL,
    review_status TEXT NOT NULL
        CHECK(review_status IN ('draft','ready_for_review')),
    items_json TEXT NOT NULL,
    content_hash TEXT NOT NULL CHECK(length(content_hash)=64),
    changed_by TEXT NOT NULL CHECK(length(changed_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    created_at TEXT NOT NULL,
    UNIQUE(baseline_id, version_no),
    UNIQUE(version_id, baseline_id, project_id),
    FOREIGN KEY(baseline_id, project_id)
        REFERENCES certification_project_configuration_baselines(baseline_id, project_id)
);

CREATE TABLE IF NOT EXISTS certification_project_configuration_baseline_record_refs (
    ref_id TEXT PRIMARY KEY,
    version_id TEXT NOT NULL,
    baseline_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    snapshot_id TEXT NOT NULL
        REFERENCES structured_source_record_evidence_snapshots(snapshot_id),
    created_at TEXT NOT NULL,
    UNIQUE(version_id, item_id, snapshot_id),
    FOREIGN KEY(version_id, baseline_id, project_id)
        REFERENCES certification_project_configuration_baseline_versions(
            version_id, baseline_id, project_id
        )
);

CREATE INDEX IF NOT EXISTS idx_project_configuration_baselines_project_updated
ON certification_project_configuration_baselines(project_id, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_project_configuration_baseline_versions_history
ON certification_project_configuration_baseline_versions(
    baseline_id,
    version_no DESC
);

CREATE INDEX IF NOT EXISTS idx_project_configuration_baseline_refs_snapshot
ON certification_project_configuration_baseline_record_refs(
    project_id,
    snapshot_id,
    version_id
);

CREATE TRIGGER IF NOT EXISTS project_configuration_baseline_identity_no_update
BEFORE UPDATE ON certification_project_configuration_baselines
WHEN OLD.baseline_id<>NEW.baseline_id
  OR OLD.project_id<>NEW.project_id
  OR OLD.created_at<>NEW.created_at
BEGIN
    SELECT RAISE(ABORT, 'project_configuration_baseline_identity_is_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_configuration_baselines_no_delete
BEFORE DELETE ON certification_project_configuration_baselines
BEGIN
    SELECT RAISE(ABORT, 'project_configuration_baselines_are_append_only');
END;

CREATE TRIGGER IF NOT EXISTS project_configuration_baselines_no_reinsert
BEFORE INSERT ON certification_project_configuration_baselines
WHEN EXISTS (
    SELECT 1 FROM certification_project_configuration_baselines
    WHERE baseline_id=NEW.baseline_id
)
BEGIN
    SELECT RAISE(ABORT, 'project_configuration_baselines_are_append_only');
END;

CREATE TRIGGER IF NOT EXISTS project_configuration_baseline_versions_no_update
BEFORE UPDATE ON certification_project_configuration_baseline_versions
BEGIN
    SELECT RAISE(ABORT, 'project_configuration_baseline_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_configuration_baseline_versions_no_delete
BEFORE DELETE ON certification_project_configuration_baseline_versions
BEGIN
    SELECT RAISE(ABORT, 'project_configuration_baseline_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_configuration_baseline_versions_no_reinsert
BEFORE INSERT ON certification_project_configuration_baseline_versions
WHEN EXISTS (
    SELECT 1 FROM certification_project_configuration_baseline_versions
    WHERE version_id=NEW.version_id
       OR (baseline_id=NEW.baseline_id AND version_no=NEW.version_no)
)
BEGIN
    SELECT RAISE(ABORT, 'project_configuration_baseline_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_configuration_baseline_refs_no_update
BEFORE UPDATE ON certification_project_configuration_baseline_record_refs
BEGIN
    SELECT RAISE(ABORT, 'project_configuration_baseline_record_refs_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_configuration_baseline_refs_no_delete
BEFORE DELETE ON certification_project_configuration_baseline_record_refs
BEGIN
    SELECT RAISE(ABORT, 'project_configuration_baseline_record_refs_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_configuration_baseline_refs_no_reinsert
BEFORE INSERT ON certification_project_configuration_baseline_record_refs
WHEN EXISTS (
    SELECT 1 FROM certification_project_configuration_baseline_record_refs
    WHERE ref_id=NEW.ref_id
       OR (
          version_id=NEW.version_id
          AND item_id=NEW.item_id
          AND snapshot_id=NEW.snapshot_id
       )
)
BEGIN
    SELECT RAISE(ABORT, 'project_configuration_baseline_record_refs_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(20);

COMMIT;
