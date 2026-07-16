PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

ALTER TABLE checklist_template_drafts
ADD COLUMN source_asset_title TEXT NOT NULL DEFAULT ''
    CHECK(length(source_asset_title) <= 160);

ALTER TABLE checklist_template_drafts
ADD COLUMN request_hash TEXT
    CHECK(request_hash IS NULL OR length(request_hash)=64);

ALTER TABLE checklist_template_draft_versions
ADD COLUMN source_asset_title TEXT NOT NULL DEFAULT ''
    CHECK(length(source_asset_title) <= 160);

UPDATE checklist_template_drafts
SET source_asset_title = CASE source_asset_id
    WHEN 'cwcheckasset_6d6e8492d5a6e80d6c18' THEN '04.Checklist'
    WHEN 'cwcheckasset_e912e796f1b1ebfc7806' THEN '3.0 DVT 试产 Checklist'
    WHEN 'cwcheckasset_01dce954dd9feb2ad44b' THEN '3.0 DVT2 试产 Checklist'
    WHEN 'cwcheckasset_0b7534a3310a67fa4f0d' THEN '3.0 EVT-2 试产 Checklist'
    ELSE '历史 Checklist 原件'
END
WHERE source_asset_title='';

UPDATE checklist_template_draft_versions
SET source_asset_title = CASE source_asset_id
    WHEN 'cwcheckasset_6d6e8492d5a6e80d6c18' THEN '04.Checklist'
    WHEN 'cwcheckasset_e912e796f1b1ebfc7806' THEN '3.0 DVT 试产 Checklist'
    WHEN 'cwcheckasset_01dce954dd9feb2ad44b' THEN '3.0 DVT2 试产 Checklist'
    WHEN 'cwcheckasset_0b7534a3310a67fa4f0d' THEN '3.0 EVT-2 试产 Checklist'
    ELSE '历史 Checklist 原件'
END
WHERE source_asset_title='';

DROP INDEX IF EXISTS idx_checklist_template_drafts_updated;

CREATE INDEX idx_checklist_template_drafts_updated
ON checklist_template_drafts(updated_at DESC, draft_id);

CREATE UNIQUE INDEX idx_checklist_template_drafts_request_hash
ON checklist_template_drafts(request_hash)
WHERE request_hash IS NOT NULL;

CREATE TRIGGER checklist_template_drafts_no_update
BEFORE UPDATE ON checklist_template_drafts
BEGIN
    SELECT RAISE(ABORT, 'checklist_template_drafts_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(31);

COMMIT;
