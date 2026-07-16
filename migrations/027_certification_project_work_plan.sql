PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS certification_project_work_items (
    work_item_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES certification_projects(project_id),
    item_type TEXT NOT NULL
        CHECK(item_type IN ('action','milestone','deliverable')),
    gate_code TEXT NOT NULL DEFAULT ''
        CHECK(gate_code IN ('','G0','G1','G2','G3','G4','G5','G6')),
    title TEXT NOT NULL CHECK(length(title) BETWEEN 4 AND 240),
    description TEXT NOT NULL DEFAULT '' CHECK(length(description) <= 2000),
    owner TEXT NOT NULL CHECK(length(owner) BETWEEN 2 AND 160),
    status TEXT NOT NULL DEFAULT 'planned'
        CHECK(status IN (
            'planned','in_progress','blocked','ready_for_review','completed','cancelled'
        )),
    due_date TEXT NOT NULL DEFAULT ''
        CHECK(due_date='' OR due_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    blocked_reason TEXT NOT NULL DEFAULT '' CHECK(length(blocked_reason) <= 1000),
    completion_note TEXT NOT NULL DEFAULT '' CHECK(length(completion_note) <= 2000),
    dependency_ids_json TEXT NOT NULL DEFAULT '[]',
    sequence_no INTEGER NOT NULL CHECK(sequence_no BETWEEN 1 AND 1000),
    created_by TEXT NOT NULL CHECK(length(created_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    current_version INTEGER NOT NULL DEFAULT 1 CHECK(current_version >= 1),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK(
        (status='blocked' AND length(blocked_reason) >= 4)
        OR (status!='blocked' AND blocked_reason='')
    ),
    CHECK(
        (status='completed' AND length(completion_note) >= 4)
        OR (status!='completed' AND completion_note='')
    )
);

CREATE TABLE IF NOT EXISTS certification_project_work_item_versions (
    work_item_version_id TEXT PRIMARY KEY,
    work_item_id TEXT NOT NULL REFERENCES certification_project_work_items(work_item_id),
    project_id TEXT NOT NULL REFERENCES certification_projects(project_id),
    version_no INTEGER NOT NULL CHECK(version_no >= 1),
    item_type TEXT NOT NULL
        CHECK(item_type IN ('action','milestone','deliverable')),
    gate_code TEXT NOT NULL DEFAULT ''
        CHECK(gate_code IN ('','G0','G1','G2','G3','G4','G5','G6')),
    title TEXT NOT NULL CHECK(length(title) BETWEEN 4 AND 240),
    description TEXT NOT NULL DEFAULT '' CHECK(length(description) <= 2000),
    owner TEXT NOT NULL CHECK(length(owner) BETWEEN 2 AND 160),
    status TEXT NOT NULL
        CHECK(status IN (
            'planned','in_progress','blocked','ready_for_review','completed','cancelled'
        )),
    due_date TEXT NOT NULL DEFAULT ''
        CHECK(due_date='' OR due_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    blocked_reason TEXT NOT NULL DEFAULT '' CHECK(length(blocked_reason) <= 1000),
    completion_note TEXT NOT NULL DEFAULT '' CHECK(length(completion_note) <= 2000),
    dependency_ids_json TEXT NOT NULL DEFAULT '[]',
    sequence_no INTEGER NOT NULL CHECK(sequence_no BETWEEN 1 AND 1000),
    changed_by TEXT NOT NULL CHECK(length(changed_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    created_at TEXT NOT NULL,
    UNIQUE(work_item_id, version_no),
    CHECK(
        (status='blocked' AND length(blocked_reason) >= 4)
        OR (status!='blocked' AND blocked_reason='')
    ),
    CHECK(
        (status='completed' AND length(completion_note) >= 4)
        OR (status!='completed' AND completion_note='')
    )
);

CREATE INDEX IF NOT EXISTS idx_project_work_items_current
ON certification_project_work_items(project_id, status, sequence_no, due_date);

CREATE INDEX IF NOT EXISTS idx_project_work_item_versions_history
ON certification_project_work_item_versions(work_item_id, version_no DESC);

CREATE TRIGGER IF NOT EXISTS project_work_item_identity_no_update
BEFORE UPDATE ON certification_project_work_items
WHEN NEW.work_item_id != OLD.work_item_id
  OR NEW.project_id != OLD.project_id
  OR NEW.created_at != OLD.created_at
BEGIN
    SELECT RAISE(ABORT, 'project_work_item_identity_is_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_work_item_no_delete
BEFORE DELETE ON certification_project_work_items
BEGIN
    SELECT RAISE(ABORT, 'project_work_item_is_append_only');
END;

CREATE TRIGGER IF NOT EXISTS project_work_item_no_reinsert
BEFORE INSERT ON certification_project_work_items
WHEN EXISTS(
    SELECT 1 FROM certification_project_work_items
    WHERE work_item_id=NEW.work_item_id
)
BEGIN
    SELECT RAISE(ABORT, 'project_work_item_is_append_only');
END;

CREATE TRIGGER IF NOT EXISTS project_work_item_versions_no_update
BEFORE UPDATE ON certification_project_work_item_versions
BEGIN
    SELECT RAISE(ABORT, 'project_work_item_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_work_item_versions_no_delete
BEFORE DELETE ON certification_project_work_item_versions
BEGIN
    SELECT RAISE(ABORT, 'project_work_item_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS project_work_item_versions_no_reinsert
BEFORE INSERT ON certification_project_work_item_versions
WHEN EXISTS(
    SELECT 1 FROM certification_project_work_item_versions
    WHERE work_item_version_id=NEW.work_item_version_id
       OR (work_item_id=NEW.work_item_id AND version_no=NEW.version_no)
)
BEGIN
    SELECT RAISE(ABORT, 'project_work_item_versions_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(27);

COMMIT;
