PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TRIGGER checklist_template_versions_review_chain_guard
BEFORE INSERT ON checklist_template_versions
WHEN NOT EXISTS(
    SELECT 1
    FROM checklist_template_review_decisions r
    WHERE r.review_id=NEW.review_id
      AND r.decision='approved'
      AND r.published_template_id=NEW.template_id
      AND r.draft_id=NEW.origin_draft_id
      AND r.draft_version_id=NEW.origin_draft_version_id
      AND r.draft_content_hash=NEW.content_hash
      AND r.source_content_fingerprint=NEW.source_content_fingerprint
      AND r.reviewer=NEW.published_by
      AND r.reviewer_role=NEW.publisher_role
      AND r.reason=NEW.publication_reason
      AND r.created_at=NEW.published_at
      AND (
          NEW.version_no<>1
          OR EXISTS(
              SELECT 1
              FROM checklist_templates t
              WHERE t.template_id=NEW.template_id
                AND t.origin_draft_id=NEW.origin_draft_id
          )
      )
)
BEGIN
    SELECT RAISE(ABORT, 'checklist_template_publication_chain_invalid');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(33);

COMMIT;
