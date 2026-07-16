PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS certification_projects (
    project_id TEXT PRIMARY KEY,
    source_candidate_id TEXT NOT NULL UNIQUE,
    source_review_version INTEGER NOT NULL,
    candidate_snapshot_hash TEXT NOT NULL CHECK(length(candidate_snapshot_hash)=64),
    status TEXT NOT NULL DEFAULT 'active'
        CHECK(status IN ('active','paused','archived')),
    product TEXT NOT NULL,
    product_models_json TEXT NOT NULL DEFAULT '[]',
    target_markets_json TEXT NOT NULL DEFAULT '[]',
    reported_gate TEXT NOT NULL
        CHECK(reported_gate IN ('G0','G1','G2','G3','G4','G5','G6')),
    project_owner TEXT NOT NULL,
    evidence_scope TEXT NOT NULL,
    evidence_status TEXT NOT NULL DEFAULT 'scope_confirmed'
        CHECK(evidence_status IN ('scope_confirmed','partial','superseded')),
    confirmed_by TEXT NOT NULL,
    confirmation_reason TEXT NOT NULL,
    current_version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(source_candidate_id)
        REFERENCES certification_intake_reviews(candidate_id),
    FOREIGN KEY(source_candidate_id, source_review_version)
        REFERENCES certification_intake_review_versions(candidate_id, version_no)
);

CREATE TABLE IF NOT EXISTS certification_project_versions (
    version_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES certification_projects(project_id),
    version_no INTEGER NOT NULL,
    payload_json TEXT NOT NULL,
    changed_by TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(project_id, version_no)
);

CREATE TABLE IF NOT EXISTS certification_project_gates (
    project_id TEXT NOT NULL REFERENCES certification_projects(project_id),
    gate_code TEXT NOT NULL
        CHECK(gate_code IN ('G0','G1','G2','G3','G4','G5','G6')),
    process_status TEXT NOT NULL DEFAULT 'not_started'
        CHECK(process_status IN ('not_started','in_progress','blocked','ready_for_review','completed')),
    technical_status TEXT NOT NULL DEFAULT 'unassessed'
        CHECK(technical_status IN ('unassessed','needs_review','blocked','accepted','rejected')),
    evidence_status TEXT NOT NULL DEFAULT 'missing'
        CHECK(evidence_status IN ('missing','candidate','partial','confirmed')),
    decision_status TEXT NOT NULL DEFAULT 'pending'
        CHECK(decision_status IN ('pending','approved','rejected')),
    decided_by TEXT NOT NULL DEFAULT '',
    decision_reason TEXT NOT NULL DEFAULT '',
    decided_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    PRIMARY KEY(project_id, gate_code)
);

CREATE TABLE IF NOT EXISTS certification_project_signoffs (
    project_id TEXT NOT NULL REFERENCES certification_projects(project_id),
    signoff_code TEXT NOT NULL,
    signoff_label TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'unassigned'
        CHECK(status IN ('unassigned','assigned','pending_review','signed','rejected')),
    signer TEXT NOT NULL DEFAULT '',
    professional_role TEXT NOT NULL DEFAULT '',
    backup_signer TEXT NOT NULL DEFAULT '',
    conclusion TEXT NOT NULL DEFAULT '',
    evidence_count INTEGER NOT NULL DEFAULT 0 CHECK(evidence_count >= 0),
    signed_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    PRIMARY KEY(project_id, signoff_code)
);

CREATE TABLE IF NOT EXISTS certification_project_risks (
    risk_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES certification_projects(project_id),
    title TEXT NOT NULL,
    fact_pattern TEXT NOT NULL,
    impact TEXT NOT NULL DEFAULT '',
    severity TEXT NOT NULL DEFAULT 'unknown'
        CHECK(severity IN ('unknown','low','medium','high','critical')),
    status TEXT NOT NULL DEFAULT 'open'
        CHECK(status IN ('open','escalated','closed')),
    owner TEXT NOT NULL DEFAULT '',
    next_action TEXT NOT NULL DEFAULT '',
    due_date TEXT NOT NULL DEFAULT '',
    escalation_trigger TEXT NOT NULL DEFAULT '',
    evidence_status TEXT NOT NULL DEFAULT 'candidate'
        CHECK(evidence_status IN ('candidate','partial','confirmed')),
    reported_by TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_certification_projects_status_updated
ON certification_projects(status, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_certification_project_versions_project
ON certification_project_versions(project_id, version_no DESC);

CREATE INDEX IF NOT EXISTS idx_certification_project_gates_decision
ON certification_project_gates(project_id, decision_status, gate_code);

CREATE INDEX IF NOT EXISTS idx_certification_project_signoffs_status
ON certification_project_signoffs(project_id, status, signoff_code);

CREATE INDEX IF NOT EXISTS idx_certification_project_risks_status
ON certification_project_risks(project_id, status, severity);

CREATE TRIGGER IF NOT EXISTS certification_project_versions_no_update
BEFORE UPDATE ON certification_project_versions
BEGIN
    SELECT RAISE(ABORT, 'certification_project_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS certification_project_versions_no_delete
BEFORE DELETE ON certification_project_versions
BEGIN
    SELECT RAISE(ABORT, 'certification_project_versions_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(9);
