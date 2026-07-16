PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE UNIQUE INDEX IF NOT EXISTS idx_structured_record_evidence_one_root
ON structured_source_record_evidence_snapshots(source_id, record_ref)
WHERE supersedes_snapshot_id IS NULL;

CREATE INDEX IF NOT EXISTS idx_structured_record_evidence_record_history
ON structured_source_record_evidence_snapshots(
    source_id,
    record_ref,
    created_at DESC,
    snapshot_id DESC
);

CREATE TRIGGER IF NOT EXISTS structured_record_evidence_no_reinsert
BEFORE INSERT ON structured_source_record_evidence_snapshots
WHEN EXISTS (
    SELECT 1
    FROM structured_source_record_evidence_snapshots
    WHERE snapshot_id=NEW.snapshot_id
)
BEGIN
    SELECT RAISE(ABORT, 'structured_record_evidence_snapshots_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS structured_record_evidence_requires_current_predecessor
BEFORE INSERT ON structured_source_record_evidence_snapshots
WHEN NEW.supersedes_snapshot_id IS NOT NULL
 AND (
    NOT EXISTS (
        SELECT 1
        FROM structured_source_record_evidence_snapshots AS predecessor
        WHERE predecessor.snapshot_id=NEW.supersedes_snapshot_id
          AND predecessor.source_id=NEW.source_id
          AND predecessor.record_ref=NEW.record_ref
    )
    OR EXISTS (
        SELECT 1
        FROM structured_source_record_evidence_snapshots AS successor
        WHERE successor.supersedes_snapshot_id=NEW.supersedes_snapshot_id
    )
 )
BEGIN
    SELECT RAISE(ABORT, 'structured_record_evidence_requires_current_predecessor');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(17);

COMMIT;
