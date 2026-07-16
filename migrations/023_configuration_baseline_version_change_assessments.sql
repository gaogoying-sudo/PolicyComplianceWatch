PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS certification_project_configuration_baseline_changes (
    change_id TEXT PRIMARY KEY,
    baseline_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    from_version_no INTEGER NOT NULL CHECK(from_version_no >= 1),
    to_version_no INTEGER NOT NULL CHECK(to_version_no = from_version_no + 1),
    from_content_hash TEXT NOT NULL CHECK(length(from_content_hash)=64),
    to_content_hash TEXT NOT NULL CHECK(length(to_content_hash)=64),
    impact_disposition TEXT NOT NULL
        CHECK(impact_disposition IN (
            'no_identified_impact','review_required','verification_required','blocked'
        )),
    change_summary TEXT NOT NULL CHECK(length(change_summary) BETWEEN 8 AND 2000),
    impact_areas_json TEXT NOT NULL,
    affected_models_json TEXT NOT NULL,
    verification_plan TEXT NOT NULL CHECK(length(verification_plan) BETWEEN 8 AND 2000),
    evidence_refs_json TEXT NOT NULL,
    assessed_by TEXT NOT NULL CHECK(length(assessed_by) BETWEEN 2 AND 120),
    professional_role TEXT NOT NULL CHECK(length(professional_role) BETWEEN 2 AND 160),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    current_version INTEGER NOT NULL DEFAULT 1 CHECK(current_version >= 1),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(baseline_id, project_id, from_version_no, to_version_no),
    FOREIGN KEY(baseline_id, project_id)
        REFERENCES certification_project_configuration_baselines(baseline_id, project_id)
);

CREATE TABLE IF NOT EXISTS certification_project_configuration_baseline_change_versions (
    change_version_id TEXT PRIMARY KEY,
    change_id TEXT NOT NULL,
    baseline_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    version_no INTEGER NOT NULL CHECK(version_no >= 1),
    from_version_no INTEGER NOT NULL CHECK(from_version_no >= 1),
    to_version_no INTEGER NOT NULL CHECK(to_version_no = from_version_no + 1),
    from_content_hash TEXT NOT NULL CHECK(length(from_content_hash)=64),
    to_content_hash TEXT NOT NULL CHECK(length(to_content_hash)=64),
    impact_disposition TEXT NOT NULL
        CHECK(impact_disposition IN (
            'no_identified_impact','review_required','verification_required','blocked'
        )),
    change_summary TEXT NOT NULL CHECK(length(change_summary) BETWEEN 8 AND 2000),
    impact_areas_json TEXT NOT NULL,
    affected_models_json TEXT NOT NULL,
    verification_plan TEXT NOT NULL CHECK(length(verification_plan) BETWEEN 8 AND 2000),
    evidence_refs_json TEXT NOT NULL,
    assessed_by TEXT NOT NULL CHECK(length(assessed_by) BETWEEN 2 AND 120),
    professional_role TEXT NOT NULL CHECK(length(professional_role) BETWEEN 2 AND 160),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    created_at TEXT NOT NULL,
    UNIQUE(change_id, version_no),
    UNIQUE(change_version_id, change_id, baseline_id, project_id),
    FOREIGN KEY(change_id)
        REFERENCES certification_project_configuration_baseline_changes(change_id),
    FOREIGN KEY(baseline_id, project_id)
        REFERENCES certification_project_configuration_baselines(baseline_id, project_id)
);

CREATE INDEX IF NOT EXISTS idx_configuration_baseline_changes_project_updated
ON certification_project_configuration_baseline_changes(
    project_id, baseline_id, to_version_no DESC, updated_at DESC
);

CREATE INDEX IF NOT EXISTS idx_configuration_baseline_change_versions_history
ON certification_project_configuration_baseline_change_versions(
    change_id, version_no DESC
);

CREATE TRIGGER IF NOT EXISTS configuration_baseline_change_identity_no_update
BEFORE UPDATE ON certification_project_configuration_baseline_changes
WHEN OLD.change_id<>NEW.change_id
  OR OLD.baseline_id<>NEW.baseline_id
  OR OLD.project_id<>NEW.project_id
  OR OLD.from_version_no<>NEW.from_version_no
  OR OLD.to_version_no<>NEW.to_version_no
  OR OLD.from_content_hash<>NEW.from_content_hash
  OR OLD.to_content_hash<>NEW.to_content_hash
  OR OLD.created_at<>NEW.created_at
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_change_identity_is_immutable');
END;

CREATE TRIGGER IF NOT EXISTS configuration_baseline_changes_no_delete
BEFORE DELETE ON certification_project_configuration_baseline_changes
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_changes_are_append_only');
END;

CREATE TRIGGER IF NOT EXISTS configuration_baseline_changes_no_reinsert
BEFORE INSERT ON certification_project_configuration_baseline_changes
WHEN EXISTS (
    SELECT 1 FROM certification_project_configuration_baseline_changes
    WHERE change_id=NEW.change_id
       OR (
          baseline_id=NEW.baseline_id
          AND project_id=NEW.project_id
          AND from_version_no=NEW.from_version_no
          AND to_version_no=NEW.to_version_no
       )
)
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_changes_are_append_only');
END;

CREATE TRIGGER IF NOT EXISTS configuration_baseline_change_versions_no_update
BEFORE UPDATE ON certification_project_configuration_baseline_change_versions
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_change_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS configuration_baseline_change_versions_no_delete
BEFORE DELETE ON certification_project_configuration_baseline_change_versions
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_change_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS configuration_baseline_change_versions_no_reinsert
BEFORE INSERT ON certification_project_configuration_baseline_change_versions
WHEN EXISTS (
    SELECT 1 FROM certification_project_configuration_baseline_change_versions
    WHERE change_version_id=NEW.change_version_id
       OR (change_id=NEW.change_id AND version_no=NEW.version_no)
)
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_change_versions_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(23);

COMMIT;
