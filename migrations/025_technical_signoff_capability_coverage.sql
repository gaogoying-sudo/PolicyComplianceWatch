PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS certification_project_signoff_capability_coverage (
    coverage_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    signoff_code TEXT NOT NULL,
    assignment_fingerprint TEXT NOT NULL CHECK(length(assignment_fingerprint)=64),
    coverage_disposition TEXT NOT NULL
        CHECK(coverage_disposition IN (
            'internal_covered','external_support_required','capability_gap'
        )),
    external_support_party TEXT NOT NULL DEFAULT ''
        CHECK(length(external_support_party) <= 200),
    coverage_scope TEXT NOT NULL CHECK(length(coverage_scope) BETWEEN 8 AND 2000),
    gap_summary TEXT NOT NULL CHECK(length(gap_summary) BETWEEN 4 AND 2000),
    action_owner TEXT NOT NULL CHECK(length(action_owner) BETWEEN 2 AND 160),
    next_action TEXT NOT NULL CHECK(length(next_action) BETWEEN 4 AND 1000),
    escalation_trigger TEXT NOT NULL CHECK(length(escalation_trigger) BETWEEN 4 AND 1000),
    target_date TEXT NOT NULL DEFAULT ''
        CHECK(target_date='' OR target_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    assessed_by TEXT NOT NULL CHECK(length(assessed_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    current_version INTEGER NOT NULL DEFAULT 1 CHECK(current_version >= 1),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(project_id, signoff_code),
    CHECK(
        (coverage_disposition='internal_covered' AND external_support_party='')
        OR
        (coverage_disposition='external_support_required' AND length(external_support_party) >= 2)
        OR
        (coverage_disposition='capability_gap' AND external_support_party='')
    ),
    FOREIGN KEY(project_id, signoff_code)
        REFERENCES certification_project_signoffs(project_id, signoff_code)
);

CREATE TABLE IF NOT EXISTS certification_project_signoff_capability_coverage_versions (
    coverage_version_id TEXT PRIMARY KEY,
    coverage_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    signoff_code TEXT NOT NULL,
    version_no INTEGER NOT NULL CHECK(version_no >= 1),
    assignment_fingerprint TEXT NOT NULL CHECK(length(assignment_fingerprint)=64),
    coverage_disposition TEXT NOT NULL
        CHECK(coverage_disposition IN (
            'internal_covered','external_support_required','capability_gap'
        )),
    external_support_party TEXT NOT NULL DEFAULT ''
        CHECK(length(external_support_party) <= 200),
    coverage_scope TEXT NOT NULL CHECK(length(coverage_scope) BETWEEN 8 AND 2000),
    gap_summary TEXT NOT NULL CHECK(length(gap_summary) BETWEEN 4 AND 2000),
    action_owner TEXT NOT NULL CHECK(length(action_owner) BETWEEN 2 AND 160),
    next_action TEXT NOT NULL CHECK(length(next_action) BETWEEN 4 AND 1000),
    escalation_trigger TEXT NOT NULL CHECK(length(escalation_trigger) BETWEEN 4 AND 1000),
    target_date TEXT NOT NULL DEFAULT ''
        CHECK(target_date='' OR target_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    assessed_by TEXT NOT NULL CHECK(length(assessed_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    created_at TEXT NOT NULL,
    UNIQUE(coverage_id, version_no),
    UNIQUE(coverage_version_id, coverage_id, project_id, signoff_code),
    CHECK(
        (coverage_disposition='internal_covered' AND external_support_party='')
        OR
        (coverage_disposition='external_support_required' AND length(external_support_party) >= 2)
        OR
        (coverage_disposition='capability_gap' AND external_support_party='')
    ),
    FOREIGN KEY(coverage_id)
        REFERENCES certification_project_signoff_capability_coverage(coverage_id),
    FOREIGN KEY(project_id, signoff_code)
        REFERENCES certification_project_signoffs(project_id, signoff_code)
);

CREATE INDEX IF NOT EXISTS idx_signoff_capability_coverage_project
ON certification_project_signoff_capability_coverage(
    project_id, coverage_disposition, updated_at DESC
);

CREATE INDEX IF NOT EXISTS idx_signoff_capability_coverage_versions_history
ON certification_project_signoff_capability_coverage_versions(
    coverage_id, version_no DESC
);

CREATE TRIGGER IF NOT EXISTS signoff_capability_coverage_identity_no_update
BEFORE UPDATE ON certification_project_signoff_capability_coverage
WHEN NEW.coverage_id != OLD.coverage_id
  OR NEW.project_id != OLD.project_id
  OR NEW.signoff_code != OLD.signoff_code
  OR NEW.created_at != OLD.created_at
BEGIN
    SELECT RAISE(ABORT, 'signoff_capability_coverage_identity_is_immutable');
END;

CREATE TRIGGER IF NOT EXISTS signoff_capability_coverage_no_delete
BEFORE DELETE ON certification_project_signoff_capability_coverage
BEGIN
    SELECT RAISE(ABORT, 'signoff_capability_coverage_is_append_only');
END;

CREATE TRIGGER IF NOT EXISTS signoff_capability_coverage_no_reinsert
BEFORE INSERT ON certification_project_signoff_capability_coverage
WHEN EXISTS(
    SELECT 1
    FROM certification_project_signoff_capability_coverage
    WHERE coverage_id=NEW.coverage_id
       OR (project_id=NEW.project_id AND signoff_code=NEW.signoff_code)
)
BEGIN
    SELECT RAISE(ABORT, 'signoff_capability_coverage_is_append_only');
END;

CREATE TRIGGER IF NOT EXISTS signoff_capability_coverage_versions_no_update
BEFORE UPDATE ON certification_project_signoff_capability_coverage_versions
BEGIN
    SELECT RAISE(ABORT, 'signoff_capability_coverage_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS signoff_capability_coverage_versions_no_delete
BEFORE DELETE ON certification_project_signoff_capability_coverage_versions
BEGIN
    SELECT RAISE(ABORT, 'signoff_capability_coverage_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS signoff_capability_coverage_versions_no_reinsert
BEFORE INSERT ON certification_project_signoff_capability_coverage_versions
WHEN EXISTS(
    SELECT 1
    FROM certification_project_signoff_capability_coverage_versions
    WHERE coverage_version_id=NEW.coverage_version_id
       OR (coverage_id=NEW.coverage_id AND version_no=NEW.version_no)
)
BEGIN
    SELECT RAISE(ABORT, 'signoff_capability_coverage_versions_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(25);

COMMIT;
