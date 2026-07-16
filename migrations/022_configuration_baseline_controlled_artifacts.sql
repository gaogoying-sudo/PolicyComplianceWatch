PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS certification_project_configuration_baseline_artifact_refs (
    artifact_ref_id TEXT PRIMARY KEY,
    version_id TEXT NOT NULL,
    baseline_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    artifact_kind TEXT NOT NULL CHECK(artifact_kind IN ('bom','drawing','software')),
    document_title TEXT NOT NULL CHECK(length(document_title) BETWEEN 2 AND 200),
    document_identifier TEXT NOT NULL CHECK(length(document_identifier) BETWEEN 2 AND 160),
    revision TEXT NOT NULL CHECK(length(revision) BETWEEN 1 AND 120),
    source_url TEXT NOT NULL CHECK(length(source_url) BETWEEN 8 AND 2048),
    evidence_status TEXT NOT NULL CHECK(evidence_status IN ('candidate','partial','confirmed')),
    applicability_note TEXT NOT NULL CHECK(length(applicability_note) <= 500),
    created_at TEXT NOT NULL,
    UNIQUE(version_id, artifact_kind, document_identifier, revision),
    FOREIGN KEY(version_id, baseline_id, project_id)
        REFERENCES certification_project_configuration_baseline_versions(
            version_id, baseline_id, project_id
        )
);

CREATE INDEX IF NOT EXISTS idx_configuration_baseline_artifact_refs_version
ON certification_project_configuration_baseline_artifact_refs(
    project_id,
    baseline_id,
    version_id,
    artifact_kind
);

CREATE TRIGGER IF NOT EXISTS configuration_baseline_artifact_refs_no_update
BEFORE UPDATE ON certification_project_configuration_baseline_artifact_refs
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_artifact_refs_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS configuration_baseline_artifact_refs_no_delete
BEFORE DELETE ON certification_project_configuration_baseline_artifact_refs
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_artifact_refs_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS configuration_baseline_artifact_refs_no_reinsert
BEFORE INSERT ON certification_project_configuration_baseline_artifact_refs
WHEN EXISTS (
    SELECT 1 FROM certification_project_configuration_baseline_artifact_refs
    WHERE artifact_ref_id=NEW.artifact_ref_id
       OR (
          version_id=NEW.version_id
          AND artifact_kind=NEW.artifact_kind
          AND document_identifier=NEW.document_identifier
          AND revision=NEW.revision
       )
)
BEGIN
    SELECT RAISE(ABORT, 'configuration_baseline_artifact_refs_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(22);

COMMIT;
