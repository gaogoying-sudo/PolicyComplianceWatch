PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS certification_project_nonconformities (
    nonconformity_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES certification_projects(project_id),
    gate_code TEXT NOT NULL DEFAULT ''
        CHECK(gate_code IN ('','G0','G1','G2','G3','G4','G5','G6')),
    origin_type TEXT NOT NULL
        CHECK(origin_type IN (
            'internal_test','lab_test','audit','report_review','production','other'
        )),
    title TEXT NOT NULL CHECK(length(title) BETWEEN 4 AND 240),
    observed_fact TEXT NOT NULL CHECK(length(observed_fact) BETWEEN 8 AND 3000),
    requirement_ref TEXT NOT NULL DEFAULT '' CHECK(length(requirement_ref) <= 500),
    affected_scope TEXT NOT NULL CHECK(length(affected_scope) BETWEEN 4 AND 2000),
    severity TEXT NOT NULL
        CHECK(severity IN ('unknown','low','medium','high','critical')),
    owner TEXT NOT NULL CHECK(length(owner) BETWEEN 2 AND 160),
    target_date TEXT NOT NULL DEFAULT ''
        CHECK(target_date='' OR target_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    status TEXT NOT NULL DEFAULT 'open'
        CHECK(status IN (
            'open','analysis_in_progress','corrective_action_in_progress',
            'verification_pending','closed'
        )),
    root_cause_state TEXT NOT NULL DEFAULT 'unassessed'
        CHECK(root_cause_state IN ('unassessed','hypothesis','confirmed')),
    root_cause_method TEXT NOT NULL DEFAULT '' CHECK(length(root_cause_method) <= 160),
    root_cause_summary TEXT NOT NULL DEFAULT '' CHECK(length(root_cause_summary) <= 3000),
    corrective_work_item_ids_json TEXT NOT NULL DEFAULT '[]',
    verification_summary TEXT NOT NULL DEFAULT '' CHECK(length(verification_summary) <= 3000),
    finding_evidence_refs_json TEXT NOT NULL DEFAULT '[]',
    verification_evidence_refs_json TEXT NOT NULL DEFAULT '[]',
    created_by TEXT NOT NULL CHECK(length(created_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    current_version INTEGER NOT NULL DEFAULT 1 CHECK(current_version >= 1),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK(
        (root_cause_state='unassessed'
         AND root_cause_method='' AND root_cause_summary='')
        OR
        (root_cause_state IN ('hypothesis','confirmed')
         AND length(root_cause_method) >= 2 AND length(root_cause_summary) >= 8)
    ),
    CHECK(status!='closed' OR (
        root_cause_state='confirmed'
        AND corrective_work_item_ids_json!='[]'
        AND length(verification_summary) >= 8
        AND verification_evidence_refs_json!='[]'
    ))
);

CREATE TABLE IF NOT EXISTS certification_project_nonconformity_versions (
    nonconformity_version_id TEXT PRIMARY KEY,
    nonconformity_id TEXT NOT NULL
        REFERENCES certification_project_nonconformities(nonconformity_id),
    project_id TEXT NOT NULL REFERENCES certification_projects(project_id),
    version_no INTEGER NOT NULL CHECK(version_no >= 1),
    gate_code TEXT NOT NULL DEFAULT ''
        CHECK(gate_code IN ('','G0','G1','G2','G3','G4','G5','G6')),
    origin_type TEXT NOT NULL
        CHECK(origin_type IN (
            'internal_test','lab_test','audit','report_review','production','other'
        )),
    title TEXT NOT NULL CHECK(length(title) BETWEEN 4 AND 240),
    observed_fact TEXT NOT NULL CHECK(length(observed_fact) BETWEEN 8 AND 3000),
    requirement_ref TEXT NOT NULL DEFAULT '' CHECK(length(requirement_ref) <= 500),
    affected_scope TEXT NOT NULL CHECK(length(affected_scope) BETWEEN 4 AND 2000),
    severity TEXT NOT NULL
        CHECK(severity IN ('unknown','low','medium','high','critical')),
    owner TEXT NOT NULL CHECK(length(owner) BETWEEN 2 AND 160),
    target_date TEXT NOT NULL DEFAULT ''
        CHECK(target_date='' OR target_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    status TEXT NOT NULL
        CHECK(status IN (
            'open','analysis_in_progress','corrective_action_in_progress',
            'verification_pending','closed'
        )),
    root_cause_state TEXT NOT NULL
        CHECK(root_cause_state IN ('unassessed','hypothesis','confirmed')),
    root_cause_method TEXT NOT NULL DEFAULT '' CHECK(length(root_cause_method) <= 160),
    root_cause_summary TEXT NOT NULL DEFAULT '' CHECK(length(root_cause_summary) <= 3000),
    corrective_work_item_ids_json TEXT NOT NULL DEFAULT '[]',
    verification_summary TEXT NOT NULL DEFAULT '' CHECK(length(verification_summary) <= 3000),
    finding_evidence_refs_json TEXT NOT NULL DEFAULT '[]',
    verification_evidence_refs_json TEXT NOT NULL DEFAULT '[]',
    changed_by TEXT NOT NULL CHECK(length(changed_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    created_at TEXT NOT NULL,
    UNIQUE(nonconformity_id, version_no),
    CHECK(
        (root_cause_state='unassessed'
         AND root_cause_method='' AND root_cause_summary='')
        OR
        (root_cause_state IN ('hypothesis','confirmed')
         AND length(root_cause_method) >= 2 AND length(root_cause_summary) >= 8)
    ),
    CHECK(status!='closed' OR (
        root_cause_state='confirmed'
        AND corrective_work_item_ids_json!='[]'
        AND length(verification_summary) >= 8
        AND verification_evidence_refs_json!='[]'
    ))
);

CREATE INDEX IF NOT EXISTS idx_project_nonconformities_current
ON certification_project_nonconformities(project_id, status, severity, target_date);

CREATE INDEX IF NOT EXISTS idx_project_nonconformity_versions_history
ON certification_project_nonconformity_versions(nonconformity_id, version_no DESC);

CREATE TRIGGER IF NOT EXISTS project_nonconformity_identity_no_update
BEFORE UPDATE ON certification_project_nonconformities
WHEN NEW.nonconformity_id != OLD.nonconformity_id
  OR NEW.project_id != OLD.project_id
  OR NEW.created_at != OLD.created_at
BEGIN
    SELECT RAISE(ABORT, 'project_nonconformity_identity_is_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_nonconformity_no_delete
BEFORE DELETE ON certification_project_nonconformities
BEGIN
    SELECT RAISE(ABORT, 'project_nonconformity_is_append_only');
END;

CREATE TRIGGER IF NOT EXISTS project_nonconformity_no_reinsert
BEFORE INSERT ON certification_project_nonconformities
WHEN EXISTS(
    SELECT 1 FROM certification_project_nonconformities
    WHERE nonconformity_id=NEW.nonconformity_id
)
BEGIN
    SELECT RAISE(ABORT, 'project_nonconformity_is_append_only');
END;

CREATE TRIGGER IF NOT EXISTS project_nonconformity_versions_no_update
BEFORE UPDATE ON certification_project_nonconformity_versions
BEGIN
    SELECT RAISE(ABORT, 'project_nonconformity_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_nonconformity_versions_no_delete
BEFORE DELETE ON certification_project_nonconformity_versions
BEGIN
    SELECT RAISE(ABORT, 'project_nonconformity_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_nonconformity_versions_no_reinsert
BEFORE INSERT ON certification_project_nonconformity_versions
WHEN EXISTS(
    SELECT 1 FROM certification_project_nonconformity_versions
    WHERE nonconformity_version_id=NEW.nonconformity_version_id
       OR (nonconformity_id=NEW.nonconformity_id AND version_no=NEW.version_no)
)
BEGIN
    SELECT RAISE(ABORT, 'project_nonconformity_versions_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(28);

COMMIT;
