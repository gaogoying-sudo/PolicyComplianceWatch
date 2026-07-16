PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS certification_project_record_evidence_reviews (
    review_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES certification_projects(project_id),
    snapshot_id TEXT NOT NULL
        REFERENCES structured_source_record_evidence_snapshots(snapshot_id),
    disposition TEXT NOT NULL CHECK(disposition IN ('adopted','rejected')),
    scope_note TEXT NOT NULL CHECK(length(scope_note) BETWEEN 4 AND 500),
    reviewed_by TEXT NOT NULL CHECK(length(reviewed_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    current_version INTEGER NOT NULL DEFAULT 1 CHECK(current_version >= 1),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(project_id, snapshot_id)
);

CREATE TABLE IF NOT EXISTS certification_project_record_evidence_review_versions (
    version_id TEXT PRIMARY KEY,
    review_id TEXT NOT NULL
        REFERENCES certification_project_record_evidence_reviews(review_id),
    project_id TEXT NOT NULL,
    snapshot_id TEXT NOT NULL,
    version_no INTEGER NOT NULL CHECK(version_no >= 1),
    disposition TEXT NOT NULL CHECK(disposition IN ('adopted','rejected')),
    scope_note TEXT NOT NULL CHECK(length(scope_note) BETWEEN 4 AND 500),
    reviewed_by TEXT NOT NULL CHECK(length(reviewed_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    created_at TEXT NOT NULL,
    UNIQUE(project_id, snapshot_id, version_no),
    FOREIGN KEY(project_id, snapshot_id)
        REFERENCES certification_project_record_evidence_reviews(project_id, snapshot_id)
);

CREATE INDEX IF NOT EXISTS idx_project_record_evidence_reviews_project_disposition
ON certification_project_record_evidence_reviews(
    project_id,
    disposition,
    updated_at DESC
);

CREATE INDEX IF NOT EXISTS idx_project_record_evidence_reviews_snapshot
ON certification_project_record_evidence_reviews(snapshot_id, project_id);

CREATE INDEX IF NOT EXISTS idx_project_record_evidence_review_versions_history
ON certification_project_record_evidence_review_versions(
    project_id,
    snapshot_id,
    version_no DESC
);

CREATE TRIGGER IF NOT EXISTS project_record_evidence_review_identity_no_update
BEFORE UPDATE ON certification_project_record_evidence_reviews
WHEN OLD.review_id<>NEW.review_id
  OR OLD.project_id<>NEW.project_id
  OR OLD.snapshot_id<>NEW.snapshot_id
  OR OLD.created_at<>NEW.created_at
BEGIN
    SELECT RAISE(ABORT, 'project_record_evidence_review_identity_is_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_record_evidence_reviews_no_delete
BEFORE DELETE ON certification_project_record_evidence_reviews
BEGIN
    SELECT RAISE(ABORT, 'project_record_evidence_reviews_are_append_only');
END;

CREATE TRIGGER IF NOT EXISTS project_record_evidence_review_versions_no_update
BEFORE UPDATE ON certification_project_record_evidence_review_versions
BEGIN
    SELECT RAISE(ABORT, 'project_record_evidence_review_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_record_evidence_review_versions_no_delete
BEFORE DELETE ON certification_project_record_evidence_review_versions
BEGIN
    SELECT RAISE(ABORT, 'project_record_evidence_review_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_record_evidence_review_versions_no_reinsert
BEFORE INSERT ON certification_project_record_evidence_review_versions
WHEN EXISTS (
    SELECT 1 FROM certification_project_record_evidence_review_versions
    WHERE version_id=NEW.version_id
)
BEGIN
    SELECT RAISE(ABORT, 'project_record_evidence_review_versions_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(18);

COMMIT;
