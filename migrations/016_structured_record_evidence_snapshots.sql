PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS structured_source_record_evidence_snapshots (
    snapshot_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES structured_source_registry(source_id),
    source_version_no INTEGER NOT NULL,
    schema_fingerprint TEXT NOT NULL CHECK(length(schema_fingerprint)=64),
    semantic_mapping_version INTEGER NOT NULL,
    record_ref TEXT NOT NULL CHECK(length(record_ref)=29),
    evidence_status TEXT NOT NULL
        CHECK(evidence_status IN ('candidate','confirmed')),
    cells_json TEXT NOT NULL,
    content_hash TEXT NOT NULL CHECK(length(content_hash)=64),
    supersedes_snapshot_id TEXT
        REFERENCES structured_source_record_evidence_snapshots(snapshot_id),
    captured_by TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(source_id, source_version_no)
        REFERENCES structured_source_versions(source_id, version_no),
    FOREIGN KEY(source_id, semantic_mapping_version)
        REFERENCES structured_source_mapping_review_versions(source_id, version_no)
);

CREATE INDEX IF NOT EXISTS idx_structured_record_evidence_source_created
ON structured_source_record_evidence_snapshots(source_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_structured_record_evidence_record_ref
ON structured_source_record_evidence_snapshots(source_id, record_ref, created_at DESC);

CREATE UNIQUE INDEX IF NOT EXISTS idx_structured_record_evidence_one_successor
ON structured_source_record_evidence_snapshots(supersedes_snapshot_id)
WHERE supersedes_snapshot_id IS NOT NULL;

CREATE TRIGGER IF NOT EXISTS structured_record_evidence_no_update
BEFORE UPDATE ON structured_source_record_evidence_snapshots
BEGIN
    SELECT RAISE(ABORT, 'structured_record_evidence_snapshots_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS structured_record_evidence_no_delete
BEFORE DELETE ON structured_source_record_evidence_snapshots
BEGIN
    SELECT RAISE(ABORT, 'structured_record_evidence_snapshots_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(16);

COMMIT;
