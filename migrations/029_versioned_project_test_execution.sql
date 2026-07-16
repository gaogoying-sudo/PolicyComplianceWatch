PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS certification_project_test_plans (
    test_plan_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES certification_projects(project_id),
    baseline_id TEXT NOT NULL,
    baseline_version_no INTEGER NOT NULL CHECK(baseline_version_no >= 1),
    baseline_content_hash TEXT NOT NULL CHECK(length(baseline_content_hash)=64),
    gate_code TEXT NOT NULL CHECK(gate_code IN ('G2','G3')),
    title TEXT NOT NULL CHECK(length(title) BETWEEN 4 AND 240),
    test_type TEXT NOT NULL CHECK(test_type IN (
        'internal_precheck','third_party_formal','witnessed','verification','other'
    )),
    laboratory TEXT NOT NULL CHECK(length(laboratory) BETWEEN 2 AND 200),
    test_basis_json TEXT NOT NULL,
    model_scope_json TEXT NOT NULL,
    sample_configuration TEXT NOT NULL
        CHECK(length(sample_configuration) BETWEEN 8 AND 3000),
    software_version TEXT NOT NULL DEFAULT '' CHECK(length(software_version) <= 160),
    operating_modes_json TEXT NOT NULL,
    worst_case_rationale TEXT NOT NULL
        CHECK(length(worst_case_rationale) BETWEEN 8 AND 3000),
    planned_start_date TEXT NOT NULL DEFAULT '' CHECK(
        planned_start_date='' OR
        planned_start_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    planned_end_date TEXT NOT NULL DEFAULT '' CHECK(
        planned_end_date='' OR
        planned_end_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    owner TEXT NOT NULL CHECK(length(owner) BETWEEN 2 AND 160),
    status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN (
        'draft','ready_for_review','scheduled','in_execution','closed','cancelled'
    )),
    evidence_refs_json TEXT NOT NULL DEFAULT '[]',
    content_hash TEXT NOT NULL CHECK(length(content_hash)=64),
    execution_fingerprint TEXT NOT NULL CHECK(length(execution_fingerprint)=64),
    created_by TEXT NOT NULL CHECK(length(created_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    current_version INTEGER NOT NULL DEFAULT 1 CHECK(current_version >= 1),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(test_plan_id, project_id),
    FOREIGN KEY(baseline_id, project_id)
        REFERENCES certification_project_configuration_baselines(baseline_id, project_id),
    CHECK(
        planned_start_date='' OR planned_end_date='' OR
        planned_end_date >= planned_start_date
    )
);

CREATE TABLE IF NOT EXISTS certification_project_test_plan_versions (
    test_plan_version_id TEXT PRIMARY KEY,
    test_plan_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    version_no INTEGER NOT NULL CHECK(version_no >= 1),
    baseline_id TEXT NOT NULL,
    baseline_version_no INTEGER NOT NULL CHECK(baseline_version_no >= 1),
    baseline_content_hash TEXT NOT NULL CHECK(length(baseline_content_hash)=64),
    gate_code TEXT NOT NULL CHECK(gate_code IN ('G2','G3')),
    title TEXT NOT NULL CHECK(length(title) BETWEEN 4 AND 240),
    test_type TEXT NOT NULL CHECK(test_type IN (
        'internal_precheck','third_party_formal','witnessed','verification','other'
    )),
    laboratory TEXT NOT NULL CHECK(length(laboratory) BETWEEN 2 AND 200),
    test_basis_json TEXT NOT NULL,
    model_scope_json TEXT NOT NULL,
    sample_configuration TEXT NOT NULL
        CHECK(length(sample_configuration) BETWEEN 8 AND 3000),
    software_version TEXT NOT NULL DEFAULT '' CHECK(length(software_version) <= 160),
    operating_modes_json TEXT NOT NULL,
    worst_case_rationale TEXT NOT NULL
        CHECK(length(worst_case_rationale) BETWEEN 8 AND 3000),
    planned_start_date TEXT NOT NULL DEFAULT '' CHECK(
        planned_start_date='' OR
        planned_start_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    planned_end_date TEXT NOT NULL DEFAULT '' CHECK(
        planned_end_date='' OR
        planned_end_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    owner TEXT NOT NULL CHECK(length(owner) BETWEEN 2 AND 160),
    status TEXT NOT NULL CHECK(status IN (
        'draft','ready_for_review','scheduled','in_execution','closed','cancelled'
    )),
    evidence_refs_json TEXT NOT NULL DEFAULT '[]',
    content_hash TEXT NOT NULL CHECK(length(content_hash)=64),
    execution_fingerprint TEXT NOT NULL CHECK(length(execution_fingerprint)=64),
    changed_by TEXT NOT NULL CHECK(length(changed_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    created_at TEXT NOT NULL,
    UNIQUE(test_plan_id, version_no),
    UNIQUE(test_plan_version_id, test_plan_id, project_id),
    FOREIGN KEY(test_plan_id, project_id)
        REFERENCES certification_project_test_plans(test_plan_id, project_id),
    FOREIGN KEY(baseline_id, project_id)
        REFERENCES certification_project_configuration_baselines(baseline_id, project_id),
    CHECK(
        planned_start_date='' OR planned_end_date='' OR
        planned_end_date >= planned_start_date
    )
);

CREATE TABLE IF NOT EXISTS certification_project_test_runs (
    test_run_id TEXT PRIMARY KEY,
    test_plan_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    plan_version_no INTEGER NOT NULL CHECK(plan_version_no >= 1),
    plan_execution_fingerprint TEXT NOT NULL
        CHECK(length(plan_execution_fingerprint)=64),
    run_label TEXT NOT NULL CHECK(length(run_label) BETWEEN 4 AND 200),
    sample_identifier TEXT NOT NULL CHECK(length(sample_identifier) BETWEEN 2 AND 160),
    started_on TEXT NOT NULL DEFAULT '' CHECK(
        started_on='' OR started_on GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    ended_on TEXT NOT NULL DEFAULT '' CHECK(
        ended_on='' OR ended_on GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    status TEXT NOT NULL DEFAULT 'planned'
        CHECK(status IN ('planned','in_progress','completed','aborted')),
    result TEXT NOT NULL DEFAULT 'unassessed'
        CHECK(result IN ('unassessed','pass','fail','partial','invalidated')),
    factual_observation TEXT NOT NULL DEFAULT ''
        CHECK(length(factual_observation) <= 3000),
    deviation_summary TEXT NOT NULL DEFAULT ''
        CHECK(length(deviation_summary) <= 3000),
    evidence_refs_json TEXT NOT NULL DEFAULT '[]',
    operator_label TEXT NOT NULL CHECK(length(operator_label) BETWEEN 2 AND 160),
    content_hash TEXT NOT NULL CHECK(length(content_hash)=64),
    created_by TEXT NOT NULL CHECK(length(created_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    current_version INTEGER NOT NULL DEFAULT 1 CHECK(current_version >= 1),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(test_run_id, project_id),
    FOREIGN KEY(test_plan_id, project_id)
        REFERENCES certification_project_test_plans(test_plan_id, project_id),
    CHECK(started_on='' OR ended_on='' OR ended_on >= started_on),
    CHECK(
        (status='planned' AND started_on='' AND ended_on='' AND result='unassessed'
         AND factual_observation='' AND deviation_summary='' AND evidence_refs_json='[]')
        OR
        (status='in_progress' AND started_on!='' AND ended_on='' AND result='unassessed')
        OR
        (status='completed' AND started_on!='' AND ended_on!=''
         AND result IN ('pass','fail','partial')
         AND length(factual_observation) >= 8 AND evidence_refs_json!='[]')
        OR
        (status='aborted' AND result='invalidated'
         AND length(factual_observation) >= 8 AND evidence_refs_json!='[]')
    )
);

CREATE TABLE IF NOT EXISTS certification_project_test_run_versions (
    test_run_version_id TEXT PRIMARY KEY,
    test_run_id TEXT NOT NULL,
    test_plan_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    version_no INTEGER NOT NULL CHECK(version_no >= 1),
    plan_version_no INTEGER NOT NULL CHECK(plan_version_no >= 1),
    plan_execution_fingerprint TEXT NOT NULL
        CHECK(length(plan_execution_fingerprint)=64),
    run_label TEXT NOT NULL CHECK(length(run_label) BETWEEN 4 AND 200),
    sample_identifier TEXT NOT NULL CHECK(length(sample_identifier) BETWEEN 2 AND 160),
    started_on TEXT NOT NULL DEFAULT '' CHECK(
        started_on='' OR started_on GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    ended_on TEXT NOT NULL DEFAULT '' CHECK(
        ended_on='' OR ended_on GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    status TEXT NOT NULL CHECK(status IN ('planned','in_progress','completed','aborted')),
    result TEXT NOT NULL CHECK(result IN ('unassessed','pass','fail','partial','invalidated')),
    factual_observation TEXT NOT NULL DEFAULT ''
        CHECK(length(factual_observation) <= 3000),
    deviation_summary TEXT NOT NULL DEFAULT ''
        CHECK(length(deviation_summary) <= 3000),
    evidence_refs_json TEXT NOT NULL DEFAULT '[]',
    operator_label TEXT NOT NULL CHECK(length(operator_label) BETWEEN 2 AND 160),
    content_hash TEXT NOT NULL CHECK(length(content_hash)=64),
    changed_by TEXT NOT NULL CHECK(length(changed_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    created_at TEXT NOT NULL,
    UNIQUE(test_run_id, version_no),
    UNIQUE(test_run_version_id, test_run_id, project_id),
    FOREIGN KEY(test_run_id, project_id)
        REFERENCES certification_project_test_runs(test_run_id, project_id),
    FOREIGN KEY(test_plan_id, project_id)
        REFERENCES certification_project_test_plans(test_plan_id, project_id),
    CHECK(started_on='' OR ended_on='' OR ended_on >= started_on),
    CHECK(
        (status='planned' AND started_on='' AND ended_on='' AND result='unassessed'
         AND factual_observation='' AND deviation_summary='' AND evidence_refs_json='[]')
        OR
        (status='in_progress' AND started_on!='' AND ended_on='' AND result='unassessed')
        OR
        (status='completed' AND started_on!='' AND ended_on!=''
         AND result IN ('pass','fail','partial')
         AND length(factual_observation) >= 8 AND evidence_refs_json!='[]')
        OR
        (status='aborted' AND result='invalidated'
         AND length(factual_observation) >= 8 AND evidence_refs_json!='[]')
    )
);

CREATE INDEX IF NOT EXISTS idx_project_test_plans_current
ON certification_project_test_plans(project_id, status, planned_start_date, updated_at);

CREATE INDEX IF NOT EXISTS idx_project_test_plan_versions_history
ON certification_project_test_plan_versions(test_plan_id, version_no DESC);

CREATE INDEX IF NOT EXISTS idx_project_test_runs_current
ON certification_project_test_runs(project_id, test_plan_id, status, started_on, updated_at);

CREATE INDEX IF NOT EXISTS idx_project_test_run_versions_history
ON certification_project_test_run_versions(test_run_id, version_no DESC);

CREATE TRIGGER IF NOT EXISTS project_test_plan_identity_no_update
BEFORE UPDATE ON certification_project_test_plans
WHEN OLD.test_plan_id<>NEW.test_plan_id
  OR OLD.project_id<>NEW.project_id
  OR OLD.created_at<>NEW.created_at
BEGIN
    SELECT RAISE(ABORT, 'project_test_plan_identity_is_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_test_plans_no_delete
BEFORE DELETE ON certification_project_test_plans
BEGIN
    SELECT RAISE(ABORT, 'project_test_plans_are_append_only');
END;

CREATE TRIGGER IF NOT EXISTS project_test_plans_no_reinsert
BEFORE INSERT ON certification_project_test_plans
WHEN EXISTS(SELECT 1 FROM certification_project_test_plans WHERE test_plan_id=NEW.test_plan_id)
BEGIN
    SELECT RAISE(ABORT, 'project_test_plans_are_append_only');
END;

CREATE TRIGGER IF NOT EXISTS project_test_plan_versions_no_update
BEFORE UPDATE ON certification_project_test_plan_versions
BEGIN
    SELECT RAISE(ABORT, 'project_test_plan_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_test_plan_versions_no_delete
BEFORE DELETE ON certification_project_test_plan_versions
BEGIN
    SELECT RAISE(ABORT, 'project_test_plan_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_test_plan_versions_no_reinsert
BEFORE INSERT ON certification_project_test_plan_versions
WHEN EXISTS(
    SELECT 1 FROM certification_project_test_plan_versions
    WHERE test_plan_version_id=NEW.test_plan_version_id
       OR (test_plan_id=NEW.test_plan_id AND version_no=NEW.version_no)
)
BEGIN
    SELECT RAISE(ABORT, 'project_test_plan_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_test_run_identity_no_update
BEFORE UPDATE ON certification_project_test_runs
WHEN OLD.test_run_id<>NEW.test_run_id
  OR OLD.test_plan_id<>NEW.test_plan_id
  OR OLD.project_id<>NEW.project_id
  OR OLD.created_at<>NEW.created_at
BEGIN
    SELECT RAISE(ABORT, 'project_test_run_identity_is_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_test_runs_no_delete
BEFORE DELETE ON certification_project_test_runs
BEGIN
    SELECT RAISE(ABORT, 'project_test_runs_are_append_only');
END;

CREATE TRIGGER IF NOT EXISTS project_test_runs_no_reinsert
BEFORE INSERT ON certification_project_test_runs
WHEN EXISTS(SELECT 1 FROM certification_project_test_runs WHERE test_run_id=NEW.test_run_id)
BEGIN
    SELECT RAISE(ABORT, 'project_test_runs_are_append_only');
END;

CREATE TRIGGER IF NOT EXISTS project_test_run_versions_no_update
BEFORE UPDATE ON certification_project_test_run_versions
BEGIN
    SELECT RAISE(ABORT, 'project_test_run_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_test_run_versions_no_delete
BEFORE DELETE ON certification_project_test_run_versions
BEGIN
    SELECT RAISE(ABORT, 'project_test_run_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_test_run_versions_no_reinsert
BEFORE INSERT ON certification_project_test_run_versions
WHEN EXISTS(
    SELECT 1 FROM certification_project_test_run_versions
    WHERE test_run_version_id=NEW.test_run_version_id
       OR (test_run_id=NEW.test_run_id AND version_no=NEW.version_no)
)
BEGIN
    SELECT RAISE(ABORT, 'project_test_run_versions_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(29);

COMMIT;
