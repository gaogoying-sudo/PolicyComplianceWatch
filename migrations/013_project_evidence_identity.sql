PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE UNIQUE INDEX IF NOT EXISTS idx_certification_project_evidence_https_identity
ON certification_project_evidence_links(
    project_id, object_type, object_key, source_url
)
WHERE source_kind='https';

CREATE UNIQUE INDEX IF NOT EXISTS idx_certification_project_evidence_internal_identity
ON certification_project_evidence_links(
    project_id, object_type, object_key, source_kind, source_ref
)
WHERE source_kind IN ('knowledge','structured_source');

INSERT OR IGNORE INTO schema_migrations(version) VALUES(13);

COMMIT;
