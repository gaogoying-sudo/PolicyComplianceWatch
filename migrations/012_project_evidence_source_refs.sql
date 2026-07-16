PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE certification_project_evidence_links_v12 (
    evidence_link_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES certification_projects(project_id),
    object_type TEXT NOT NULL
        CHECK(object_type IN ('project','gate','signoff','risk')),
    object_key TEXT NOT NULL,
    source_kind TEXT NOT NULL DEFAULT 'https'
        CHECK(source_kind IN ('https','knowledge','structured_source')),
    source_ref TEXT NOT NULL DEFAULT '',
    source_url TEXT NOT NULL DEFAULT '',
    source_version TEXT NOT NULL DEFAULT '',
    label TEXT NOT NULL,
    evidence_status TEXT NOT NULL DEFAULT 'candidate'
        CHECK(evidence_status IN ('candidate','partial','confirmed')),
    note TEXT NOT NULL DEFAULT '',
    added_by TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(project_id, object_type, object_key, source_kind, source_ref, source_url)
);

INSERT INTO certification_project_evidence_links_v12(
    evidence_link_id,project_id,object_type,object_key,source_kind,source_ref,
    source_url,source_version,label,evidence_status,note,added_by,reason,
    created_at,updated_at
)
SELECT evidence_link_id,project_id,object_type,object_key,'https','',
       source_url,'',label,evidence_status,note,added_by,reason,created_at,updated_at
FROM certification_project_evidence_links;

DROP TABLE certification_project_evidence_links;
ALTER TABLE certification_project_evidence_links_v12
RENAME TO certification_project_evidence_links;

CREATE INDEX idx_certification_project_evidence_object
ON certification_project_evidence_links(project_id, object_type, object_key, created_at);

CREATE INDEX idx_certification_project_evidence_source_ref
ON certification_project_evidence_links(source_kind, source_ref);

INSERT OR IGNORE INTO schema_migrations(version) VALUES(12);

COMMIT;
