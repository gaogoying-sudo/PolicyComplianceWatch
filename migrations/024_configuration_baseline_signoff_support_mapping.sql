PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS certification_project_configuration_baseline_signoff_supports (
    support_id TEXT PRIMARY KEY,
    baseline_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    signoff_code TEXT NOT NULL,
    review_id TEXT NOT NULL,
    review_version_id TEXT NOT NULL,
    review_version_no INTEGER NOT NULL CHECK(review_version_no >= 1),
    baseline_version_no INTEGER NOT NULL CHECK(baseline_version_no >= 1),
    baseline_content_hash TEXT NOT NULL CHECK(length(baseline_content_hash)=64),
    support_disposition TEXT NOT NULL
        CHECK(support_disposition IN ('supports','does_not_support','needs_followup')),
    support_scope TEXT NOT NULL CHECK(length(support_scope) BETWEEN 8 AND 2000),
    limitations TEXT NOT NULL CHECK(length(limitations) BETWEEN 4 AND 2000),
    mapped_by TEXT NOT NULL CHECK(length(mapped_by) BETWEEN 2 AND 120),
    professional_role TEXT NOT NULL CHECK(length(professional_role) BETWEEN 2 AND 160),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    current_version INTEGER NOT NULL DEFAULT 1 CHECK(current_version >= 1),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(baseline_id, project_id, signoff_code),
    FOREIGN KEY(baseline_id, project_id)
        REFERENCES certification_project_configuration_baselines(baseline_id, project_id),
    FOREIGN KEY(project_id, signoff_code)
        REFERENCES certification_project_signoffs(project_id, signoff_code),
    FOREIGN KEY(review_version_id, review_id, baseline_id, project_id)
        REFERENCES certification_project_configuration_baseline_review_versions(
            review_version_id, review_id, baseline_id, project_id
        )
);

CREATE TABLE IF NOT EXISTS certification_project_configuration_baseline_signoff_support_versions (
    support_version_id TEXT PRIMARY KEY,
    support_id TEXT NOT NULL,
    baseline_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    signoff_code TEXT NOT NULL,
    version_no INTEGER NOT NULL CHECK(version_no >= 1),
    review_id TEXT NOT NULL,
    review_version_id TEXT NOT NULL,
    review_version_no INTEGER NOT NULL CHECK(review_version_no >= 1),
    baseline_version_no INTEGER NOT NULL CHECK(baseline_version_no >= 1),
    baseline_content_hash TEXT NOT NULL CHECK(length(baseline_content_hash)=64),
    support_disposition TEXT NOT NULL
        CHECK(support_disposition IN ('supports','does_not_support','needs_followup')),
    support_scope TEXT NOT NULL CHECK(length(support_scope) BETWEEN 8 AND 2000),
    limitations TEXT NOT NULL CHECK(length(limitations) BETWEEN 4 AND 2000),
    mapped_by TEXT NOT NULL CHECK(length(mapped_by) BETWEEN 2 AND 120),
    professional_role TEXT NOT NULL CHECK(length(professional_role) BETWEEN 2 AND 160),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    created_at TEXT NOT NULL,
    UNIQUE(support_id, version_no),
    UNIQUE(support_version_id, support_id, baseline_id, project_id, signoff_code),
    FOREIGN KEY(support_id)
        REFERENCES certification_project_configuration_baseline_signoff_supports(support_id),
    FOREIGN KEY(baseline_id, project_id)
        REFERENCES certification_project_configuration_baselines(baseline_id, project_id),
    FOREIGN KEY(project_id, signoff_code)
        REFERENCES certification_project_signoffs(project_id, signoff_code),
    FOREIGN KEY(review_version_id, review_id, baseline_id, project_id)
        REFERENCES certification_project_configuration_baseline_review_versions(
            review_version_id, review_id, baseline_id, project_id
        )
);

CREATE INDEX IF NOT EXISTS idx_configuration_baseline_signoff_supports_project
ON certification_project_configuration_baseline_signoff_supports(
    project_id, signoff_code, updated_at DESC
);

CREATE INDEX IF NOT EXISTS idx_configuration_baseline_signoff_support_versions_history
ON certification_project_configuration_baseline_signoff_support_versions(
    support_id, version_no DESC
);

CREATE TRIGGER IF NOT EXISTS configuration_baseline_signoff_support_identity_no_update
BEFORE UPDATE ON certification_project_configuration_baseline_signoff_supports
WHEN OLD.support_id<>NEW.support_id
  OR OLD.baseline_id<>NEW.baseline_id
  OR OLD.project_id<>NEW.project_id
  OR OLD.signoff_code<>NEW.signoff_code
  OR OLD.created_at<>NEW.created_at
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_signoff_support_identity_is_immutable');
END;

CREATE TRIGGER IF NOT EXISTS configuration_baseline_signoff_supports_no_delete
BEFORE DELETE ON certification_project_configuration_baseline_signoff_supports
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_signoff_supports_are_append_only');
END;

CREATE TRIGGER IF NOT EXISTS configuration_baseline_signoff_supports_no_reinsert
BEFORE INSERT ON certification_project_configuration_baseline_signoff_supports
WHEN EXISTS (
    SELECT 1
    FROM certification_project_configuration_baseline_signoff_supports
    WHERE support_id=NEW.support_id
       OR (
          baseline_id=NEW.baseline_id
          AND project_id=NEW.project_id
          AND signoff_code=NEW.signoff_code
       )
)
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_signoff_supports_are_append_only');
END;

CREATE TRIGGER IF NOT EXISTS configuration_baseline_signoff_support_versions_no_update
BEFORE UPDATE ON certification_project_configuration_baseline_signoff_support_versions
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_signoff_support_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS configuration_baseline_signoff_support_versions_no_delete
BEFORE DELETE ON certification_project_configuration_baseline_signoff_support_versions
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_signoff_support_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS configuration_baseline_signoff_support_versions_no_reinsert
BEFORE INSERT ON certification_project_configuration_baseline_signoff_support_versions
WHEN EXISTS (
    SELECT 1
    FROM certification_project_configuration_baseline_signoff_support_versions
    WHERE support_version_id=NEW.support_version_id
       OR (support_id=NEW.support_id AND version_no=NEW.version_no)
)
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_signoff_support_versions_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(24);

COMMIT;
