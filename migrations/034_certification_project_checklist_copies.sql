PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE certification_project_checklists (
    project_checklist_id TEXT PRIMARY KEY
        CHECK(
            project_checklist_id GLOB 'cwprojcheck_[0-9a-f]*'
            AND length(project_checklist_id)=32
        ),
    project_id TEXT NOT NULL REFERENCES certification_projects(project_id),
    template_id TEXT NOT NULL,
    template_version_id TEXT NOT NULL,
    template_version_no INTEGER NOT NULL CHECK(template_version_no >= 1),
    template_content_hash TEXT NOT NULL CHECK(length(template_content_hash)=64),
    source_asset_id TEXT NOT NULL
        CHECK(
            source_asset_id GLOB 'cwcheckasset_[0-9a-f]*'
            AND length(source_asset_id)=33
        ),
    source_asset_title TEXT NOT NULL CHECK(length(source_asset_title) BETWEEN 1 AND 160),
    title TEXT NOT NULL CHECK(length(title) BETWEEN 4 AND 160),
    purpose TEXT NOT NULL CHECK(length(purpose) BETWEEN 8 AND 1200),
    intended_stage TEXT NOT NULL CHECK(length(intended_stage) BETWEEN 2 AND 80),
    scope_note TEXT NOT NULL CHECK(length(scope_note) BETWEEN 8 AND 1200),
    maintainer_role TEXT NOT NULL CHECK(length(maintainer_role) BETWEEN 2 AND 160),
    items_json TEXT NOT NULL
        CHECK(json_valid(items_json) AND json_type(items_json)='array'),
    item_count INTEGER NOT NULL CHECK(item_count BETWEEN 1 AND 100),
    request_hash TEXT NOT NULL UNIQUE CHECK(length(request_hash)=64),
    created_by TEXT NOT NULL CHECK(length(created_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    created_at TEXT NOT NULL,
    FOREIGN KEY(template_version_id,template_id)
        REFERENCES checklist_template_versions(template_version_id,template_id),
    CHECK(json_array_length(items_json)=item_count),
    UNIQUE(project_id,template_version_id)
);

CREATE INDEX idx_certification_project_checklists_project_created
ON certification_project_checklists(project_id,created_at,project_checklist_id);

CREATE TRIGGER certification_project_checklists_active_project_guard
BEFORE INSERT ON certification_project_checklists
WHEN NOT EXISTS(
    SELECT 1
    FROM certification_projects p
    WHERE p.project_id=NEW.project_id AND p.status='active'
)
BEGIN
    SELECT RAISE(ABORT, 'project_checklist_active_project_required');
END;

CREATE TRIGGER certification_project_checklists_template_chain_guard
BEFORE INSERT ON certification_project_checklists
WHEN NOT EXISTS(
    SELECT 1
    FROM checklist_template_versions v
    WHERE v.template_version_id=NEW.template_version_id
      AND v.template_id=NEW.template_id
      AND v.version_no=NEW.template_version_no
      AND v.content_hash=NEW.template_content_hash
      AND v.status='published'
      AND v.source_asset_id=NEW.source_asset_id
      AND v.source_asset_title=NEW.source_asset_title
      AND v.title=NEW.title
      AND v.purpose=NEW.purpose
      AND v.intended_stage=NEW.intended_stage
      AND v.scope_note=NEW.scope_note
      AND v.maintainer_role=NEW.maintainer_role
      AND v.items_json=NEW.items_json
      AND v.item_count=NEW.item_count
)
BEGIN
    SELECT RAISE(ABORT, 'project_checklist_template_version_mismatch');
END;

CREATE TRIGGER certification_project_checklists_no_update
BEFORE UPDATE ON certification_project_checklists
BEGIN
    SELECT RAISE(ABORT, 'certification_project_checklists_are_immutable');
END;

CREATE TRIGGER certification_project_checklists_no_delete
BEFORE DELETE ON certification_project_checklists
BEGIN
    SELECT RAISE(ABORT, 'certification_project_checklists_are_immutable');
END;

CREATE TRIGGER certification_project_checklists_no_reinsert
BEFORE INSERT ON certification_project_checklists
WHEN EXISTS(
    SELECT 1
    FROM certification_project_checklists
    WHERE project_checklist_id=NEW.project_checklist_id
       OR (project_id=NEW.project_id AND template_version_id=NEW.template_version_id)
)
BEGIN
    SELECT RAISE(ABORT, 'certification_project_checklists_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(34);

COMMIT;
