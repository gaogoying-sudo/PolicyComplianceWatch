PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS certification_project_evidence_links (
    evidence_link_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES certification_projects(project_id),
    object_type TEXT NOT NULL
        CHECK(object_type IN ('gate','signoff','risk')),
    object_key TEXT NOT NULL,
    source_url TEXT NOT NULL,
    label TEXT NOT NULL,
    evidence_status TEXT NOT NULL DEFAULT 'candidate'
        CHECK(evidence_status IN ('candidate','partial','confirmed')),
    note TEXT NOT NULL DEFAULT '',
    added_by TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(project_id, object_type, object_key, source_url)
);

CREATE INDEX IF NOT EXISTS idx_certification_project_evidence_object
ON certification_project_evidence_links(project_id, object_type, object_key, created_at);

CREATE TABLE IF NOT EXISTS certification_project_gate_decisions (
    decision_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    gate_code TEXT NOT NULL,
    decision TEXT NOT NULL CHECK(decision IN ('approved','rejected')),
    required_signoff_codes_json TEXT NOT NULL DEFAULT '[]',
    decided_by TEXT NOT NULL,
    reason TEXT NOT NULL,
    decided_at TEXT NOT NULL,
    FOREIGN KEY(project_id, gate_code)
        REFERENCES certification_project_gates(project_id, gate_code)
);

CREATE INDEX IF NOT EXISTS idx_certification_project_gate_decisions
ON certification_project_gate_decisions(project_id, gate_code, decided_at DESC);

CREATE TRIGGER IF NOT EXISTS certification_project_gate_decisions_no_update
BEFORE UPDATE ON certification_project_gate_decisions
BEGIN
    SELECT RAISE(ABORT, 'certification_project_gate_decisions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS certification_project_gate_decisions_no_delete
BEFORE DELETE ON certification_project_gate_decisions
BEGIN
    SELECT RAISE(ABORT, 'certification_project_gate_decisions_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(10);
