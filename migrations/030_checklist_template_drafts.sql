PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS checklist_template_drafts (
    draft_id TEXT PRIMARY KEY
        CHECK(draft_id GLOB 'cwcheckdraft_[0-9a-f]*' AND length(draft_id)=33),
    source_asset_id TEXT NOT NULL
        CHECK(source_asset_id GLOB 'cwcheckasset_[0-9a-f]*' AND length(source_asset_id)=33),
    source_content_fingerprint TEXT NOT NULL CHECK(length(source_content_fingerprint)=64),
    title TEXT NOT NULL CHECK(length(title) BETWEEN 4 AND 160),
    purpose TEXT NOT NULL CHECK(length(purpose) BETWEEN 8 AND 1200),
    intended_stage TEXT NOT NULL CHECK(length(intended_stage) BETWEEN 2 AND 80),
    scope_note TEXT NOT NULL CHECK(length(scope_note) BETWEEN 8 AND 1200),
    maintainer_role TEXT NOT NULL CHECK(length(maintainer_role) BETWEEN 2 AND 160),
    items_json TEXT NOT NULL
        CHECK(json_valid(items_json) AND json_type(items_json)='array'),
    item_count INTEGER NOT NULL CHECK(item_count BETWEEN 1 AND 100),
    content_hash TEXT NOT NULL CHECK(length(content_hash)=64),
    status TEXT NOT NULL DEFAULT 'draft' CHECK(status='draft'),
    created_by TEXT NOT NULL CHECK(length(created_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    current_version INTEGER NOT NULL DEFAULT 1 CHECK(current_version=1),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK(json_array_length(items_json)=item_count),
    UNIQUE(source_asset_id, content_hash)
);

CREATE TABLE IF NOT EXISTS checklist_template_draft_versions (
    draft_version_id TEXT PRIMARY KEY
        CHECK(draft_version_id GLOB 'cwcheckdraftv_[0-9a-f]*' AND length(draft_version_id)=34),
    draft_id TEXT NOT NULL REFERENCES checklist_template_drafts(draft_id),
    version_no INTEGER NOT NULL CHECK(version_no >= 1),
    source_asset_id TEXT NOT NULL,
    source_content_fingerprint TEXT NOT NULL CHECK(length(source_content_fingerprint)=64),
    title TEXT NOT NULL CHECK(length(title) BETWEEN 4 AND 160),
    purpose TEXT NOT NULL CHECK(length(purpose) BETWEEN 8 AND 1200),
    intended_stage TEXT NOT NULL CHECK(length(intended_stage) BETWEEN 2 AND 80),
    scope_note TEXT NOT NULL CHECK(length(scope_note) BETWEEN 8 AND 1200),
    maintainer_role TEXT NOT NULL CHECK(length(maintainer_role) BETWEEN 2 AND 160),
    items_json TEXT NOT NULL
        CHECK(json_valid(items_json) AND json_type(items_json)='array'),
    item_count INTEGER NOT NULL CHECK(item_count BETWEEN 1 AND 100),
    content_hash TEXT NOT NULL CHECK(length(content_hash)=64),
    status TEXT NOT NULL CHECK(status='draft'),
    changed_by TEXT NOT NULL CHECK(length(changed_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    created_at TEXT NOT NULL,
    CHECK(json_array_length(items_json)=item_count),
    UNIQUE(draft_id, version_no),
    UNIQUE(draft_version_id, draft_id)
);

CREATE INDEX IF NOT EXISTS idx_checklist_template_drafts_updated
ON checklist_template_drafts(status, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_checklist_template_draft_versions_history
ON checklist_template_draft_versions(draft_id, version_no DESC);

CREATE TRIGGER IF NOT EXISTS checklist_template_draft_identity_no_update
BEFORE UPDATE ON checklist_template_drafts
WHEN OLD.draft_id<>NEW.draft_id
  OR OLD.source_asset_id<>NEW.source_asset_id
  OR OLD.created_at<>NEW.created_at
BEGIN
    SELECT RAISE(ABORT, 'checklist_template_draft_identity_is_immutable');
END;

CREATE TRIGGER IF NOT EXISTS checklist_template_drafts_no_delete
BEFORE DELETE ON checklist_template_drafts
BEGIN
    SELECT RAISE(ABORT, 'checklist_template_drafts_are_append_only');
END;

CREATE TRIGGER IF NOT EXISTS checklist_template_drafts_no_reinsert
BEFORE INSERT ON checklist_template_drafts
WHEN EXISTS(SELECT 1 FROM checklist_template_drafts WHERE draft_id=NEW.draft_id)
BEGIN
    SELECT RAISE(ABORT, 'checklist_template_drafts_are_append_only');
END;

CREATE TRIGGER IF NOT EXISTS checklist_template_draft_versions_no_update
BEFORE UPDATE ON checklist_template_draft_versions
BEGIN
    SELECT RAISE(ABORT, 'checklist_template_draft_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS checklist_template_draft_versions_no_delete
BEFORE DELETE ON checklist_template_draft_versions
BEGIN
    SELECT RAISE(ABORT, 'checklist_template_draft_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS checklist_template_draft_versions_no_reinsert
BEFORE INSERT ON checklist_template_draft_versions
WHEN EXISTS(
    SELECT 1 FROM checklist_template_draft_versions
    WHERE draft_version_id=NEW.draft_version_id
       OR (draft_id=NEW.draft_id AND version_no=NEW.version_no)
)
BEGIN
    SELECT RAISE(ABORT, 'checklist_template_draft_versions_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(30);

COMMIT;
