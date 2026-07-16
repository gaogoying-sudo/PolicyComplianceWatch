PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE checklist_templates (
    template_id TEXT PRIMARY KEY
        CHECK(template_id GLOB 'cwchecktpl_[0-9a-f]*' AND length(template_id)=31),
    origin_draft_id TEXT NOT NULL UNIQUE
        REFERENCES checklist_template_drafts(draft_id),
    created_at TEXT NOT NULL
);

CREATE TABLE checklist_template_review_decisions (
    review_id TEXT PRIMARY KEY
        CHECK(review_id GLOB 'cwcheckreview_[0-9a-f]*' AND length(review_id)=34),
    draft_id TEXT NOT NULL UNIQUE
        REFERENCES checklist_template_drafts(draft_id),
    draft_version_id TEXT NOT NULL,
    draft_version_no INTEGER NOT NULL CHECK(draft_version_no=1),
    draft_content_hash TEXT NOT NULL CHECK(length(draft_content_hash)=64),
    source_content_fingerprint TEXT NOT NULL CHECK(length(source_content_fingerprint)=64),
    decision TEXT NOT NULL CHECK(decision IN ('approved','changes_requested')),
    reviewer TEXT NOT NULL CHECK(length(reviewer) BETWEEN 2 AND 120),
    reviewer_role TEXT NOT NULL CHECK(length(reviewer_role) BETWEEN 2 AND 160),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 8 AND 1000),
    request_hash TEXT NOT NULL UNIQUE CHECK(length(request_hash)=64),
    published_template_id TEXT
        REFERENCES checklist_templates(template_id),
    created_at TEXT NOT NULL,
    FOREIGN KEY(draft_version_id,draft_id)
        REFERENCES checklist_template_draft_versions(draft_version_id,draft_id),
    CHECK(
        (decision='approved' AND published_template_id IS NOT NULL)
        OR (decision='changes_requested' AND published_template_id IS NULL)
    )
);

CREATE TABLE checklist_template_versions (
    template_version_id TEXT PRIMARY KEY
        CHECK(template_version_id GLOB 'cwchecktplv_[0-9a-f]*' AND length(template_version_id)=32),
    template_id TEXT NOT NULL REFERENCES checklist_templates(template_id),
    version_no INTEGER NOT NULL CHECK(version_no >= 1),
    review_id TEXT NOT NULL UNIQUE
        REFERENCES checklist_template_review_decisions(review_id),
    origin_draft_id TEXT NOT NULL REFERENCES checklist_template_drafts(draft_id),
    origin_draft_version_id TEXT NOT NULL,
    source_asset_id TEXT NOT NULL,
    source_asset_title TEXT NOT NULL CHECK(length(source_asset_title) BETWEEN 1 AND 160),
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
    status TEXT NOT NULL CHECK(status='published'),
    published_by TEXT NOT NULL CHECK(length(published_by) BETWEEN 2 AND 120),
    publisher_role TEXT NOT NULL CHECK(length(publisher_role) BETWEEN 2 AND 160),
    publication_reason TEXT NOT NULL CHECK(length(publication_reason) BETWEEN 8 AND 1000),
    published_at TEXT NOT NULL,
    FOREIGN KEY(origin_draft_version_id,origin_draft_id)
        REFERENCES checklist_template_draft_versions(draft_version_id,draft_id),
    CHECK(json_array_length(items_json)=item_count),
    UNIQUE(template_id,version_no),
    UNIQUE(template_version_id,template_id)
);

CREATE INDEX idx_checklist_templates_created
ON checklist_templates(created_at DESC,template_id);

CREATE INDEX idx_checklist_template_versions_history
ON checklist_template_versions(template_id,version_no DESC);

CREATE TRIGGER checklist_templates_no_update
BEFORE UPDATE ON checklist_templates
BEGIN
    SELECT RAISE(ABORT, 'checklist_templates_are_immutable');
END;

CREATE TRIGGER checklist_templates_no_delete
BEFORE DELETE ON checklist_templates
BEGIN
    SELECT RAISE(ABORT, 'checklist_templates_are_immutable');
END;

CREATE TRIGGER checklist_templates_no_reinsert
BEFORE INSERT ON checklist_templates
WHEN EXISTS(SELECT 1 FROM checklist_templates WHERE template_id=NEW.template_id)
BEGIN
    SELECT RAISE(ABORT, 'checklist_templates_are_immutable');
END;

CREATE TRIGGER checklist_template_reviews_no_update
BEFORE UPDATE ON checklist_template_review_decisions
BEGIN
    SELECT RAISE(ABORT, 'checklist_template_reviews_are_immutable');
END;

CREATE TRIGGER checklist_template_reviews_no_delete
BEFORE DELETE ON checklist_template_review_decisions
BEGIN
    SELECT RAISE(ABORT, 'checklist_template_reviews_are_immutable');
END;

CREATE TRIGGER checklist_template_reviews_no_reinsert
BEFORE INSERT ON checklist_template_review_decisions
WHEN EXISTS(
    SELECT 1 FROM checklist_template_review_decisions
    WHERE review_id=NEW.review_id OR draft_id=NEW.draft_id
)
BEGIN
    SELECT RAISE(ABORT, 'checklist_template_reviews_are_immutable');
END;

CREATE TRIGGER checklist_template_versions_no_update
BEFORE UPDATE ON checklist_template_versions
BEGIN
    SELECT RAISE(ABORT, 'checklist_template_versions_are_immutable');
END;

CREATE TRIGGER checklist_template_versions_no_delete
BEFORE DELETE ON checklist_template_versions
BEGIN
    SELECT RAISE(ABORT, 'checklist_template_versions_are_immutable');
END;

CREATE TRIGGER checklist_template_versions_no_reinsert
BEFORE INSERT ON checklist_template_versions
WHEN EXISTS(
    SELECT 1 FROM checklist_template_versions
    WHERE template_version_id=NEW.template_version_id
       OR (template_id=NEW.template_id AND version_no=NEW.version_no)
)
BEGIN
    SELECT RAISE(ABORT, 'checklist_template_versions_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(32);

COMMIT;
