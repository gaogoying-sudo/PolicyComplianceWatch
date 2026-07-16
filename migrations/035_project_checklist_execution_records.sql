PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE certification_project_checklist_executions (
    execution_id TEXT PRIMARY KEY
        CHECK(
            execution_id GLOB 'cwcheckexec_[0-9a-f]*'
            AND length(execution_id)=32
        ),
    project_checklist_id TEXT NOT NULL
        REFERENCES certification_project_checklists(project_checklist_id),
    project_id TEXT NOT NULL REFERENCES certification_projects(project_id),
    source_item_id TEXT NOT NULL
        CHECK(
            source_item_id GLOB 'cwcheckitem_[0-9a-f]*'
            AND length(source_item_id)=32
        ),
    source_position INTEGER NOT NULL CHECK(source_position BETWEEN 1 AND 100),
    owner TEXT NOT NULL CHECK(length(owner) BETWEEN 2 AND 160),
    planned_date TEXT NOT NULL DEFAULT '' CHECK(
        planned_date='' OR
        planned_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    status TEXT NOT NULL DEFAULT 'not_started' CHECK(status IN (
        'not_started','in_progress','blocked','completed','not_applicable'
    )),
    execution_note TEXT NOT NULL DEFAULT '' CHECK(length(execution_note) <= 3000),
    deviation_status TEXT NOT NULL DEFAULT 'none'
        CHECK(deviation_status IN ('none','open','addressed')),
    deviation_summary TEXT NOT NULL DEFAULT ''
        CHECK(length(deviation_summary) <= 3000),
    evidence_refs_json TEXT NOT NULL DEFAULT '[]' CHECK(
        json_valid(evidence_refs_json)
        AND json_type(evidence_refs_json)='array'
        AND json_array_length(evidence_refs_json) <= 20
    ),
    content_hash TEXT NOT NULL CHECK(length(content_hash)=64),
    created_by TEXT NOT NULL CHECK(length(created_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    current_version INTEGER NOT NULL DEFAULT 1 CHECK(current_version >= 1),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(project_checklist_id,source_item_id),
    CHECK(
        (status='blocked' AND length(execution_note) >= 4)
        OR status!='blocked'
    ),
    CHECK(
        (status='completed' AND length(execution_note) >= 4
         AND evidence_refs_json!='[]')
        OR status!='completed'
    ),
    CHECK(
        (status='not_applicable' AND length(execution_note) >= 4)
        OR status!='not_applicable'
    ),
    CHECK(
        (deviation_status='none' AND deviation_summary='')
        OR (deviation_status!='none' AND length(deviation_summary) >= 4)
    )
);

CREATE TABLE certification_project_checklist_execution_versions (
    execution_version_id TEXT PRIMARY KEY
        CHECK(
            execution_version_id GLOB 'cwcheckexecv_[0-9a-f]*'
            AND length(execution_version_id)=33
        ),
    execution_id TEXT NOT NULL
        REFERENCES certification_project_checklist_executions(execution_id),
    project_checklist_id TEXT NOT NULL
        REFERENCES certification_project_checklists(project_checklist_id),
    project_id TEXT NOT NULL REFERENCES certification_projects(project_id),
    source_item_id TEXT NOT NULL,
    source_position INTEGER NOT NULL CHECK(source_position BETWEEN 1 AND 100),
    version_no INTEGER NOT NULL CHECK(version_no >= 1),
    owner TEXT NOT NULL CHECK(length(owner) BETWEEN 2 AND 160),
    planned_date TEXT NOT NULL DEFAULT '' CHECK(
        planned_date='' OR
        planned_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    status TEXT NOT NULL CHECK(status IN (
        'not_started','in_progress','blocked','completed','not_applicable'
    )),
    execution_note TEXT NOT NULL DEFAULT '' CHECK(length(execution_note) <= 3000),
    deviation_status TEXT NOT NULL CHECK(deviation_status IN ('none','open','addressed')),
    deviation_summary TEXT NOT NULL DEFAULT ''
        CHECK(length(deviation_summary) <= 3000),
    evidence_refs_json TEXT NOT NULL DEFAULT '[]' CHECK(
        json_valid(evidence_refs_json)
        AND json_type(evidence_refs_json)='array'
        AND json_array_length(evidence_refs_json) <= 20
    ),
    content_hash TEXT NOT NULL CHECK(length(content_hash)=64),
    changed_by TEXT NOT NULL CHECK(length(changed_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    created_at TEXT NOT NULL,
    UNIQUE(execution_id,version_no),
    CHECK(
        (status='blocked' AND length(execution_note) >= 4)
        OR status!='blocked'
    ),
    CHECK(
        (status='completed' AND length(execution_note) >= 4
         AND evidence_refs_json!='[]')
        OR status!='completed'
    ),
    CHECK(
        (status='not_applicable' AND length(execution_note) >= 4)
        OR status!='not_applicable'
    ),
    CHECK(
        (deviation_status='none' AND deviation_summary='')
        OR (deviation_status!='none' AND length(deviation_summary) >= 4)
    )
);

CREATE INDEX idx_project_checklist_executions_current
ON certification_project_checklist_executions(
    project_id,project_checklist_id,status,source_position
);

CREATE INDEX idx_project_checklist_execution_versions_history
ON certification_project_checklist_execution_versions(execution_id,version_no DESC);

CREATE TRIGGER project_checklist_execution_scope_guard
BEFORE INSERT ON certification_project_checklist_executions
WHEN NOT EXISTS(
    SELECT 1
    FROM certification_project_checklists pc
    WHERE pc.project_checklist_id=NEW.project_checklist_id
      AND pc.project_id=NEW.project_id
      AND EXISTS(
          SELECT 1
          FROM json_each(pc.items_json) item
          WHERE json_extract(item.value,'$.source_item_id')=NEW.source_item_id
            AND CAST(json_extract(item.value,'$.source_position') AS INTEGER)=NEW.source_position
      )
)
BEGIN
    SELECT RAISE(ABORT, 'project_checklist_execution_item_scope_mismatch');
END;

CREATE TRIGGER project_checklist_execution_identity_no_update
BEFORE UPDATE ON certification_project_checklist_executions
WHEN OLD.execution_id<>NEW.execution_id
  OR OLD.project_checklist_id<>NEW.project_checklist_id
  OR OLD.project_id<>NEW.project_id
  OR OLD.source_item_id<>NEW.source_item_id
  OR OLD.source_position<>NEW.source_position
  OR OLD.created_at<>NEW.created_at
BEGIN
    SELECT RAISE(ABORT, 'project_checklist_execution_identity_is_immutable');
END;

CREATE TRIGGER project_checklist_executions_no_delete
BEFORE DELETE ON certification_project_checklist_executions
BEGIN
    SELECT RAISE(ABORT, 'project_checklist_executions_are_append_only');
END;

CREATE TRIGGER project_checklist_executions_no_reinsert
BEFORE INSERT ON certification_project_checklist_executions
WHEN EXISTS(
    SELECT 1 FROM certification_project_checklist_executions
    WHERE execution_id=NEW.execution_id
       OR (project_checklist_id=NEW.project_checklist_id
           AND source_item_id=NEW.source_item_id)
)
BEGIN
    SELECT RAISE(ABORT, 'project_checklist_executions_are_append_only');
END;

CREATE TRIGGER project_checklist_execution_versions_no_update
BEFORE UPDATE ON certification_project_checklist_execution_versions
BEGIN
    SELECT RAISE(ABORT, 'project_checklist_execution_versions_are_immutable');
END;

CREATE TRIGGER project_checklist_execution_versions_no_delete
BEFORE DELETE ON certification_project_checklist_execution_versions
BEGIN
    SELECT RAISE(ABORT, 'project_checklist_execution_versions_are_immutable');
END;

CREATE TRIGGER project_checklist_execution_versions_no_reinsert
BEFORE INSERT ON certification_project_checklist_execution_versions
WHEN EXISTS(
    SELECT 1 FROM certification_project_checklist_execution_versions
    WHERE execution_version_id=NEW.execution_version_id
       OR (execution_id=NEW.execution_id AND version_no=NEW.version_no)
)
BEGIN
    SELECT RAISE(ABORT, 'project_checklist_execution_versions_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(35);

COMMIT;
