PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS certification_project_record_duplicate_resolutions (
    resolution_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES certification_projects(project_id),
    pair_id TEXT NOT NULL,
    left_snapshot_id TEXT NOT NULL
        REFERENCES structured_source_record_evidence_snapshots(snapshot_id),
    right_snapshot_id TEXT NOT NULL
        REFERENCES structured_source_record_evidence_snapshots(snapshot_id),
    pair_fingerprint TEXT NOT NULL CHECK(length(pair_fingerprint)=64),
    decision TEXT NOT NULL
        CHECK(decision IN ('same_object','different_objects','needs_followup')),
    preferred_snapshot_id TEXT
        REFERENCES structured_source_record_evidence_snapshots(snapshot_id),
    decision_note TEXT NOT NULL CHECK(length(decision_note) BETWEEN 4 AND 1000),
    reviewed_by TEXT NOT NULL CHECK(length(reviewed_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    current_version INTEGER NOT NULL DEFAULT 1 CHECK(current_version >= 1),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(project_id, pair_id),
    CHECK(left_snapshot_id <> right_snapshot_id),
    CHECK(
        (decision='same_object' AND preferred_snapshot_id IN (left_snapshot_id,right_snapshot_id))
        OR (decision<>'same_object' AND preferred_snapshot_id IS NULL)
    )
);

CREATE TABLE IF NOT EXISTS certification_project_record_duplicate_resolution_versions (
    version_id TEXT PRIMARY KEY,
    resolution_id TEXT NOT NULL
        REFERENCES certification_project_record_duplicate_resolutions(resolution_id),
    project_id TEXT NOT NULL,
    pair_id TEXT NOT NULL,
    left_snapshot_id TEXT NOT NULL,
    right_snapshot_id TEXT NOT NULL,
    pair_fingerprint TEXT NOT NULL CHECK(length(pair_fingerprint)=64),
    version_no INTEGER NOT NULL CHECK(version_no >= 1),
    decision TEXT NOT NULL
        CHECK(decision IN ('same_object','different_objects','needs_followup')),
    preferred_snapshot_id TEXT,
    decision_note TEXT NOT NULL CHECK(length(decision_note) BETWEEN 4 AND 1000),
    reviewed_by TEXT NOT NULL CHECK(length(reviewed_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    created_at TEXT NOT NULL,
    UNIQUE(project_id, pair_id, version_no),
    FOREIGN KEY(project_id, pair_id)
        REFERENCES certification_project_record_duplicate_resolutions(project_id, pair_id),
    FOREIGN KEY(left_snapshot_id)
        REFERENCES structured_source_record_evidence_snapshots(snapshot_id),
    FOREIGN KEY(right_snapshot_id)
        REFERENCES structured_source_record_evidence_snapshots(snapshot_id),
    FOREIGN KEY(preferred_snapshot_id)
        REFERENCES structured_source_record_evidence_snapshots(snapshot_id),
    CHECK(left_snapshot_id <> right_snapshot_id),
    CHECK(
        (decision='same_object' AND preferred_snapshot_id IN (left_snapshot_id,right_snapshot_id))
        OR (decision<>'same_object' AND preferred_snapshot_id IS NULL)
    )
);

CREATE INDEX IF NOT EXISTS idx_project_record_duplicate_resolutions_project_decision
ON certification_project_record_duplicate_resolutions(
    project_id,
    decision,
    updated_at DESC
);

CREATE INDEX IF NOT EXISTS idx_project_record_duplicate_resolution_versions_history
ON certification_project_record_duplicate_resolution_versions(
    project_id,
    pair_id,
    version_no DESC
);

CREATE TRIGGER IF NOT EXISTS project_record_duplicate_resolution_identity_no_update
BEFORE UPDATE ON certification_project_record_duplicate_resolutions
WHEN OLD.resolution_id<>NEW.resolution_id
  OR OLD.project_id<>NEW.project_id
  OR OLD.pair_id<>NEW.pair_id
  OR OLD.left_snapshot_id<>NEW.left_snapshot_id
  OR OLD.right_snapshot_id<>NEW.right_snapshot_id
  OR OLD.created_at<>NEW.created_at
BEGIN
    SELECT RAISE(ABORT, 'project_record_duplicate_resolution_identity_is_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_record_duplicate_resolutions_no_delete
BEFORE DELETE ON certification_project_record_duplicate_resolutions
BEGIN
    SELECT RAISE(ABORT, 'project_record_duplicate_resolutions_are_append_only');
END;

CREATE TRIGGER IF NOT EXISTS project_record_duplicate_resolutions_no_reinsert
BEFORE INSERT ON certification_project_record_duplicate_resolutions
WHEN EXISTS (
    SELECT 1 FROM certification_project_record_duplicate_resolutions
    WHERE resolution_id=NEW.resolution_id
       OR (project_id=NEW.project_id AND pair_id=NEW.pair_id)
)
BEGIN
    SELECT RAISE(ABORT, 'project_record_duplicate_resolutions_are_append_only');
END;

CREATE TRIGGER IF NOT EXISTS project_record_duplicate_resolution_versions_no_update
BEFORE UPDATE ON certification_project_record_duplicate_resolution_versions
BEGIN
    SELECT RAISE(ABORT, 'project_record_duplicate_resolution_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_record_duplicate_resolution_versions_no_delete
BEFORE DELETE ON certification_project_record_duplicate_resolution_versions
BEGIN
    SELECT RAISE(ABORT, 'project_record_duplicate_resolution_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_record_duplicate_resolution_versions_no_reinsert
BEFORE INSERT ON certification_project_record_duplicate_resolution_versions
WHEN EXISTS (
    SELECT 1 FROM certification_project_record_duplicate_resolution_versions
    WHERE version_id=NEW.version_id
)
BEGIN
    SELECT RAISE(ABORT, 'project_record_duplicate_resolution_versions_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(19);

COMMIT;
