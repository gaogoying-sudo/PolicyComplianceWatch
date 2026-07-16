PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS certification_project_risk_transitions (
    transition_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES certification_projects(project_id),
    risk_id TEXT NOT NULL REFERENCES certification_project_risks(risk_id),
    action TEXT NOT NULL
        CHECK(action IN ('escalate','close','reopen')),
    from_status TEXT NOT NULL
        CHECK(from_status IN ('open','escalated','closed')),
    to_status TEXT NOT NULL
        CHECK(to_status IN ('open','escalated','closed')),
    summary TEXT NOT NULL,
    evidence_refs_json TEXT NOT NULL DEFAULT '[]',
    actor TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_certification_project_risk_transitions
ON certification_project_risk_transitions(project_id, risk_id, created_at DESC);

CREATE TRIGGER IF NOT EXISTS certification_project_risk_transitions_no_update
BEFORE UPDATE ON certification_project_risk_transitions
BEGIN
    SELECT RAISE(ABORT, 'certification_project_risk_transitions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS certification_project_risk_transitions_no_delete
BEFORE DELETE ON certification_project_risk_transitions
BEGIN
    SELECT RAISE(ABORT, 'certification_project_risk_transitions_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(11);
