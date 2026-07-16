PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS certification_intake_reviews (
    candidate_id TEXT PRIMARY KEY,
    candidate_snapshot_hash TEXT NOT NULL CHECK(length(candidate_snapshot_hash)=64),
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK(status IN ('draft','ready_for_confirmation')),
    product TEXT NOT NULL DEFAULT '',
    product_models_json TEXT NOT NULL DEFAULT '[]',
    target_markets_json TEXT NOT NULL DEFAULT '[]',
    current_gate TEXT NOT NULL DEFAULT 'unassessed'
        CHECK(current_gate IN ('unassessed','G0','G1','G2','G3','G4','G5','G6')),
    evidence_scope TEXT NOT NULL DEFAULT '',
    project_owner TEXT NOT NULL DEFAULT '',
    reviewer TEXT NOT NULL,
    current_version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS certification_intake_review_versions (
    version_id TEXT PRIMARY KEY,
    candidate_id TEXT NOT NULL REFERENCES certification_intake_reviews(candidate_id),
    version_no INTEGER NOT NULL,
    payload_json TEXT NOT NULL,
    changed_by TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(candidate_id, version_no)
);

CREATE INDEX IF NOT EXISTS idx_certification_intake_reviews_status_updated
ON certification_intake_reviews(status, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_certification_intake_review_versions_candidate
ON certification_intake_review_versions(candidate_id, version_no DESC);

CREATE TRIGGER IF NOT EXISTS certification_intake_review_versions_no_update
BEFORE UPDATE ON certification_intake_review_versions
BEGIN
    SELECT RAISE(ABORT, 'certification_intake_review_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS certification_intake_review_versions_no_delete
BEFORE DELETE ON certification_intake_review_versions
BEGIN
    SELECT RAISE(ABORT, 'certification_intake_review_versions_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(6);
