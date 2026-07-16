PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS certification_project_configuration_baseline_reviews (
    review_id TEXT PRIMARY KEY,
    baseline_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    baseline_version_no INTEGER NOT NULL CHECK(baseline_version_no >= 1),
    baseline_content_hash TEXT NOT NULL CHECK(length(baseline_content_hash)=64),
    decision TEXT NOT NULL CHECK(decision IN ('accepted','rejected')),
    conclusion TEXT NOT NULL CHECK(length(conclusion) BETWEEN 8 AND 2000),
    evidence_refs_json TEXT NOT NULL,
    reviewed_by TEXT NOT NULL CHECK(length(reviewed_by) BETWEEN 2 AND 120),
    professional_role TEXT NOT NULL CHECK(length(professional_role) BETWEEN 2 AND 160),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    current_version INTEGER NOT NULL DEFAULT 1 CHECK(current_version >= 1),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(baseline_id, project_id),
    FOREIGN KEY(baseline_id, project_id)
        REFERENCES certification_project_configuration_baselines(baseline_id, project_id)
);

CREATE TABLE IF NOT EXISTS certification_project_configuration_baseline_review_versions (
    review_version_id TEXT PRIMARY KEY,
    review_id TEXT NOT NULL,
    baseline_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    version_no INTEGER NOT NULL CHECK(version_no >= 1),
    baseline_version_no INTEGER NOT NULL CHECK(baseline_version_no >= 1),
    baseline_content_hash TEXT NOT NULL CHECK(length(baseline_content_hash)=64),
    decision TEXT NOT NULL CHECK(decision IN ('accepted','rejected')),
    conclusion TEXT NOT NULL CHECK(length(conclusion) BETWEEN 8 AND 2000),
    evidence_refs_json TEXT NOT NULL,
    reviewed_by TEXT NOT NULL CHECK(length(reviewed_by) BETWEEN 2 AND 120),
    professional_role TEXT NOT NULL CHECK(length(professional_role) BETWEEN 2 AND 160),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    created_at TEXT NOT NULL,
    UNIQUE(review_id, version_no),
    UNIQUE(review_version_id, review_id, baseline_id, project_id),
    FOREIGN KEY(review_id) REFERENCES certification_project_configuration_baseline_reviews(review_id),
    FOREIGN KEY(baseline_id, project_id)
        REFERENCES certification_project_configuration_baselines(baseline_id, project_id)
);

CREATE INDEX IF NOT EXISTS idx_configuration_baseline_reviews_project_updated
ON certification_project_configuration_baseline_reviews(project_id, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_configuration_baseline_review_versions_history
ON certification_project_configuration_baseline_review_versions(review_id, version_no DESC);

CREATE TRIGGER IF NOT EXISTS configuration_baseline_review_identity_no_update
BEFORE UPDATE ON certification_project_configuration_baseline_reviews
WHEN OLD.review_id<>NEW.review_id
  OR OLD.baseline_id<>NEW.baseline_id
  OR OLD.project_id<>NEW.project_id
  OR OLD.created_at<>NEW.created_at
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_review_identity_is_immutable');
END;

CREATE TRIGGER IF NOT EXISTS configuration_baseline_reviews_no_delete
BEFORE DELETE ON certification_project_configuration_baseline_reviews
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_reviews_are_append_only');
END;

CREATE TRIGGER IF NOT EXISTS configuration_baseline_reviews_no_reinsert
BEFORE INSERT ON certification_project_configuration_baseline_reviews
WHEN EXISTS (
    SELECT 1 FROM certification_project_configuration_baseline_reviews
    WHERE review_id=NEW.review_id
       OR (baseline_id=NEW.baseline_id AND project_id=NEW.project_id)
)
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_reviews_are_append_only');
END;

CREATE TRIGGER IF NOT EXISTS configuration_baseline_review_versions_no_update
BEFORE UPDATE ON certification_project_configuration_baseline_review_versions
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_review_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS configuration_baseline_review_versions_no_delete
BEFORE DELETE ON certification_project_configuration_baseline_review_versions
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_review_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS configuration_baseline_review_versions_no_reinsert
BEFORE INSERT ON certification_project_configuration_baseline_review_versions
WHEN EXISTS (
    SELECT 1 FROM certification_project_configuration_baseline_review_versions
    WHERE review_version_id=NEW.review_version_id
       OR (review_id=NEW.review_id AND version_no=NEW.version_no)
)
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_review_versions_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(21);

COMMIT;
