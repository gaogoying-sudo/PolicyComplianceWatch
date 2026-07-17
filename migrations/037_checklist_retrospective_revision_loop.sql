PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE checklist_template_retrospective_suggestions (
    suggestion_id TEXT PRIMARY KEY CHECK(
        substr(suggestion_id,1,length('cwcheckretro_'))='cwcheckretro_'
        AND length(suggestion_id)=length('cwcheckretro_')+20
        AND substr(suggestion_id,length('cwcheckretro_')+1)
            NOT GLOB '*[^0-9a-f]*'
    ),
    project_id TEXT NOT NULL REFERENCES certification_projects(project_id),
    project_checklist_id TEXT NOT NULL
        REFERENCES certification_project_checklists(project_checklist_id),
    execution_id TEXT NOT NULL
        REFERENCES certification_project_checklist_executions(execution_id),
    execution_version_id TEXT NOT NULL
        REFERENCES certification_project_checklist_execution_versions(
            execution_version_id
        ),
    execution_version_no INTEGER NOT NULL CHECK(execution_version_no >= 1),
    template_id TEXT NOT NULL REFERENCES checklist_templates(template_id),
    template_version_id TEXT NOT NULL,
    template_version_no INTEGER NOT NULL CHECK(template_version_no >= 1),
    original_source_item_id TEXT NOT NULL CHECK(
        substr(original_source_item_id,1,length('cwcheckitem_'))='cwcheckitem_'
        AND length(original_source_item_id)=length('cwcheckitem_')+20
        AND substr(original_source_item_id,length('cwcheckitem_')+1)
            NOT GLOB '*[^0-9a-f]*'
    ),
    original_source_position INTEGER NOT NULL CHECK(
        original_source_position BETWEEN 1 AND 100
    ),
    original_domain TEXT NOT NULL CHECK(length(original_domain) <= 500),
    original_module TEXT NOT NULL CHECK(length(original_module) <= 500),
    original_check_item TEXT NOT NULL CHECK(length(original_check_item) BETWEEN 1 AND 500),
    suggestion_type TEXT NOT NULL CHECK(
        suggestion_type IN ('update_item','remove_item','add_item')
    ),
    proposed_domain TEXT NOT NULL DEFAULT '' CHECK(length(proposed_domain) <= 500),
    proposed_module TEXT NOT NULL DEFAULT '' CHECK(length(proposed_module) <= 500),
    proposed_check_item TEXT NOT NULL DEFAULT '' CHECK(length(proposed_check_item) <= 500),
    proposal_note TEXT NOT NULL CHECK(length(proposal_note) BETWEEN 8 AND 3000),
    evidence_refs_json TEXT NOT NULL CHECK(
        json_valid(evidence_refs_json)
        AND json_type(evidence_refs_json)='array'
        AND json_array_length(evidence_refs_json) BETWEEN 1 AND 20
    ),
    content_hash TEXT NOT NULL CHECK(length(content_hash)=64),
    request_hash TEXT NOT NULL UNIQUE CHECK(length(request_hash)=64),
    created_by TEXT NOT NULL CHECK(length(created_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    created_at TEXT NOT NULL,
    FOREIGN KEY(template_version_id,template_id)
        REFERENCES checklist_template_versions(template_version_id,template_id),
    CHECK(
        (suggestion_type='remove_item'
         AND proposed_domain='' AND proposed_module='' AND proposed_check_item='')
        OR
        (suggestion_type IN ('update_item','add_item')
         AND length(proposed_check_item) BETWEEN 4 AND 500)
    )
);

CREATE TABLE checklist_template_retrospective_reviews (
    review_id TEXT PRIMARY KEY CHECK(
        substr(review_id,1,length('cwcheckretrorev_'))='cwcheckretrorev_'
        AND length(review_id)=length('cwcheckretrorev_')+20
        AND substr(review_id,length('cwcheckretrorev_')+1)
            NOT GLOB '*[^0-9a-f]*'
    ),
    suggestion_id TEXT NOT NULL UNIQUE
        REFERENCES checklist_template_retrospective_suggestions(suggestion_id),
    suggestion_content_hash TEXT NOT NULL CHECK(length(suggestion_content_hash)=64),
    decision TEXT NOT NULL CHECK(decision IN ('approved','changes_requested')),
    reviewer TEXT NOT NULL CHECK(length(reviewer) BETWEEN 2 AND 120),
    reviewer_role TEXT NOT NULL CHECK(length(reviewer_role) BETWEEN 2 AND 160),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 8 AND 1000),
    request_hash TEXT NOT NULL UNIQUE CHECK(length(request_hash)=64),
    created_at TEXT NOT NULL
);

CREATE INDEX idx_checklist_retrospective_suggestions_template
ON checklist_template_retrospective_suggestions(
    template_id,template_version_no,created_at,suggestion_id
);

CREATE INDEX idx_checklist_retrospective_suggestions_project_copy
ON checklist_template_retrospective_suggestions(
    project_id,project_checklist_id,original_source_position
);

CREATE TRIGGER checklist_retrospective_suggestion_scope_guard_v37
BEFORE INSERT ON checklist_template_retrospective_suggestions
WHEN NOT EXISTS(
    SELECT 1
    FROM certification_project_checklist_executions current
    JOIN certification_project_checklist_execution_versions version
      ON version.execution_id=current.execution_id
     AND version.execution_version_id=NEW.execution_version_id
    JOIN certification_project_checklists project_copy
      ON project_copy.project_checklist_id=current.project_checklist_id
     AND project_copy.project_id=current.project_id
    WHERE current.execution_id=NEW.execution_id
      AND current.project_id=NEW.project_id
      AND current.project_checklist_id=NEW.project_checklist_id
      AND current.source_item_id=NEW.original_source_item_id
      AND current.source_position=NEW.original_source_position
      AND current.current_version=NEW.execution_version_no
      AND version.version_no=NEW.execution_version_no
      AND version.status IN ('completed','not_applicable')
      AND project_copy.template_id=NEW.template_id
      AND project_copy.template_version_id=NEW.template_version_id
      AND project_copy.template_version_no=NEW.template_version_no
      AND EXISTS(
          SELECT 1
          FROM json_each(project_copy.items_json) item
          WHERE json_extract(item.value,'$.source_item_id')=NEW.original_source_item_id
            AND CAST(json_extract(item.value,'$.source_position') AS INTEGER)
                =NEW.original_source_position
            AND COALESCE(json_extract(item.value,'$.domain'),'')=NEW.original_domain
            AND COALESCE(json_extract(item.value,'$.module'),'')=NEW.original_module
            AND COALESCE(json_extract(item.value,'$.check_item'),'')
                =NEW.original_check_item
      )
)
BEGIN
    SELECT RAISE(ABORT, 'checklist_retrospective_suggestion_scope_invalid');
END;

CREATE TRIGGER checklist_retrospective_suggestion_evidence_guard_v37
BEFORE INSERT ON checklist_template_retrospective_suggestions
WHEN NOT EXISTS(
    SELECT 1
    FROM json_each(
        CASE WHEN json_valid(NEW.evidence_refs_json)
             THEN NEW.evidence_refs_json ELSE '[]' END
    ) evidence
    WHERE json_extract(evidence.value,'$.source_kind')='https'
      AND json_extract(evidence.value,'$.evidence_status')='confirmed'
      AND json_extract(evidence.value,'$.source_url') GLOB 'https://*'
)
BEGIN
    SELECT RAISE(ABORT, 'checklist_retrospective_confirmed_https_evidence_required');
END;

CREATE TRIGGER checklist_retrospective_suggestion_change_guard_v37
BEFORE INSERT ON checklist_template_retrospective_suggestions
WHEN NEW.suggestion_type='update_item'
 AND NEW.proposed_domain=NEW.original_domain
 AND NEW.proposed_module=NEW.original_module
 AND NEW.proposed_check_item=NEW.original_check_item
BEGIN
    SELECT RAISE(ABORT, 'checklist_retrospective_substantive_change_required');
END;

CREATE TRIGGER checklist_retrospective_suggestions_no_update_v37
BEFORE UPDATE ON checklist_template_retrospective_suggestions
BEGIN
    SELECT RAISE(ABORT, 'checklist_retrospective_suggestions_are_immutable');
END;

CREATE TRIGGER checklist_retrospective_suggestions_no_delete_v37
BEFORE DELETE ON checklist_template_retrospective_suggestions
BEGIN
    SELECT RAISE(ABORT, 'checklist_retrospective_suggestions_are_immutable');
END;

CREATE TRIGGER checklist_retrospective_reviews_scope_guard_v37
BEFORE INSERT ON checklist_template_retrospective_reviews
WHEN NOT EXISTS(
    SELECT 1
    FROM checklist_template_retrospective_suggestions suggestion
    WHERE suggestion.suggestion_id=NEW.suggestion_id
      AND suggestion.content_hash=NEW.suggestion_content_hash
)
OR (
    NEW.decision='approved'
    AND NOT EXISTS(
        SELECT 1
        FROM checklist_template_retrospective_suggestions suggestion
        JOIN certification_project_checklist_executions current
          ON current.execution_id=suggestion.execution_id
         AND current.current_version=suggestion.execution_version_no
        WHERE suggestion.suggestion_id=NEW.suggestion_id
          AND suggestion.template_version_id=(
              SELECT current_version.template_version_id
              FROM checklist_template_versions current_version
              WHERE current_version.template_id=suggestion.template_id
              ORDER BY current_version.version_no DESC
              LIMIT 1
          )
    )
)
BEGIN
    SELECT RAISE(ABORT, 'checklist_retrospective_review_scope_invalid');
END;

CREATE TRIGGER checklist_retrospective_reviews_no_update_v37
BEFORE UPDATE ON checklist_template_retrospective_reviews
BEGIN
    SELECT RAISE(ABORT, 'checklist_retrospective_reviews_are_immutable');
END;

CREATE TRIGGER checklist_retrospective_reviews_no_delete_v37
BEFORE DELETE ON checklist_template_retrospective_reviews
BEGIN
    SELECT RAISE(ABORT, 'checklist_retrospective_reviews_are_immutable');
END;

ALTER TABLE checklist_template_drafts
ADD COLUMN draft_kind TEXT NOT NULL DEFAULT 'source_selection'
    CHECK(draft_kind IN ('source_selection','retrospective_revision'));

ALTER TABLE checklist_template_drafts
ADD COLUMN revision_of_template_id TEXT REFERENCES checklist_templates(template_id);

ALTER TABLE checklist_template_drafts
ADD COLUMN base_template_version_id TEXT
    REFERENCES checklist_template_versions(template_version_id);

ALTER TABLE checklist_template_drafts
ADD COLUMN base_template_content_hash TEXT
    CHECK(base_template_content_hash IS NULL OR length(base_template_content_hash)=64);

ALTER TABLE checklist_template_drafts
ADD COLUMN applied_suggestion_ids_json TEXT NOT NULL DEFAULT '[]' CHECK(
    json_valid(applied_suggestion_ids_json)
    AND json_type(applied_suggestion_ids_json)='array'
    AND json_array_length(applied_suggestion_ids_json) <= 20
);

ALTER TABLE checklist_template_draft_versions
ADD COLUMN draft_kind TEXT NOT NULL DEFAULT 'source_selection'
    CHECK(draft_kind IN ('source_selection','retrospective_revision'));

ALTER TABLE checklist_template_draft_versions
ADD COLUMN revision_of_template_id TEXT REFERENCES checklist_templates(template_id);

ALTER TABLE checklist_template_draft_versions
ADD COLUMN base_template_version_id TEXT
    REFERENCES checklist_template_versions(template_version_id);

ALTER TABLE checklist_template_draft_versions
ADD COLUMN base_template_content_hash TEXT
    CHECK(base_template_content_hash IS NULL OR length(base_template_content_hash)=64);

ALTER TABLE checklist_template_draft_versions
ADD COLUMN applied_suggestion_ids_json TEXT NOT NULL DEFAULT '[]' CHECK(
    json_valid(applied_suggestion_ids_json)
    AND json_type(applied_suggestion_ids_json)='array'
    AND json_array_length(applied_suggestion_ids_json) <= 20
);

CREATE TRIGGER checklist_template_source_draft_shape_guard_v37
BEFORE INSERT ON checklist_template_drafts
WHEN NEW.draft_kind='source_selection'
 AND (
     NEW.revision_of_template_id IS NOT NULL
     OR NEW.base_template_version_id IS NOT NULL
     OR NEW.base_template_content_hash IS NOT NULL
     OR NEW.applied_suggestion_ids_json<>'[]'
 )
BEGIN
    SELECT RAISE(ABORT, 'checklist_template_source_draft_shape_invalid');
END;

CREATE TRIGGER checklist_template_revision_draft_scope_guard_v37
BEFORE INSERT ON checklist_template_drafts
WHEN NEW.draft_kind='retrospective_revision'
 AND (
     NEW.revision_of_template_id IS NULL
     OR NEW.base_template_version_id IS NULL
     OR NEW.base_template_content_hash IS NULL
     OR json_array_length(NEW.applied_suggestion_ids_json) NOT BETWEEN 1 AND 20
     OR EXISTS(
         SELECT 1
         FROM json_each(NEW.applied_suggestion_ids_json) item
         WHERE item.type<>'text'
     )
     OR (
         SELECT COUNT(*) FROM json_each(NEW.applied_suggestion_ids_json)
     )<>(
         SELECT COUNT(DISTINCT value)
         FROM json_each(NEW.applied_suggestion_ids_json)
     )
     OR NOT EXISTS(
         SELECT 1
         FROM checklist_template_versions base
         WHERE base.template_version_id=NEW.base_template_version_id
           AND base.template_id=NEW.revision_of_template_id
           AND base.content_hash=NEW.base_template_content_hash
           AND base.template_version_id=(
               SELECT latest.template_version_id
               FROM checklist_template_versions latest
               WHERE latest.template_id=base.template_id
               ORDER BY latest.version_no DESC
               LIMIT 1
           )
     )
     OR EXISTS(
         SELECT 1
         FROM json_each(NEW.applied_suggestion_ids_json) selected
         LEFT JOIN checklist_template_retrospective_suggestions suggestion
           ON suggestion.suggestion_id=selected.value
         LEFT JOIN checklist_template_retrospective_reviews review
           ON review.suggestion_id=suggestion.suggestion_id
         WHERE suggestion.suggestion_id IS NULL
            OR suggestion.template_id<>NEW.revision_of_template_id
            OR suggestion.template_version_id<>NEW.base_template_version_id
            OR COALESCE(review.decision,'')<>'approved'
     )
     OR EXISTS(
         SELECT 1
         FROM checklist_template_drafts existing,
              json_each(existing.applied_suggestion_ids_json) consumed,
              json_each(NEW.applied_suggestion_ids_json) selected
         WHERE existing.draft_kind='retrospective_revision'
           AND consumed.value=selected.value
     )
 )
BEGIN
    SELECT RAISE(ABORT, 'checklist_template_revision_draft_scope_invalid');
END;

CREATE TRIGGER checklist_template_revision_version_scope_guard_v37
BEFORE INSERT ON checklist_template_draft_versions
WHEN NOT EXISTS(
    SELECT 1
    FROM checklist_template_drafts draft
    WHERE draft.draft_id=NEW.draft_id
      AND draft.draft_kind=NEW.draft_kind
      AND COALESCE(draft.revision_of_template_id,'')
          =COALESCE(NEW.revision_of_template_id,'')
      AND COALESCE(draft.base_template_version_id,'')
          =COALESCE(NEW.base_template_version_id,'')
      AND COALESCE(draft.base_template_content_hash,'')
          =COALESCE(NEW.base_template_content_hash,'')
      AND draft.applied_suggestion_ids_json=NEW.applied_suggestion_ids_json
      AND draft.content_hash=NEW.content_hash
)
BEGIN
    SELECT RAISE(ABORT, 'checklist_template_revision_version_scope_invalid');
END;

CREATE TRIGGER checklist_template_root_draft_guard_v37
BEFORE INSERT ON checklist_templates
WHEN NOT EXISTS(
    SELECT 1 FROM checklist_template_drafts draft
    WHERE draft.draft_id=NEW.origin_draft_id
      AND draft.draft_kind='source_selection'
)
BEGIN
    SELECT RAISE(ABORT, 'checklist_template_root_draft_invalid');
END;

CREATE TRIGGER checklist_template_version_lineage_guard_v37
BEFORE INSERT ON checklist_template_versions
WHEN (
    NEW.version_no=1
    AND NOT EXISTS(
        SELECT 1 FROM checklist_template_drafts draft
        WHERE draft.draft_id=NEW.origin_draft_id
          AND draft.draft_kind='source_selection'
    )
)
OR (
    NEW.version_no>1
    AND NOT EXISTS(
        SELECT 1
        FROM checklist_template_drafts draft
        JOIN checklist_template_versions base
          ON base.template_version_id=draft.base_template_version_id
         AND base.template_id=draft.revision_of_template_id
         AND base.content_hash=draft.base_template_content_hash
        WHERE draft.draft_id=NEW.origin_draft_id
          AND draft.draft_kind='retrospective_revision'
          AND draft.revision_of_template_id=NEW.template_id
          AND base.version_no=NEW.version_no-1
          AND NEW.version_no=(
              SELECT COALESCE(MAX(existing.version_no),0)+1
              FROM checklist_template_versions existing
              WHERE existing.template_id=NEW.template_id
          )
    )
)
BEGIN
    SELECT RAISE(ABORT, 'checklist_template_version_lineage_invalid');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(37);

COMMIT;
