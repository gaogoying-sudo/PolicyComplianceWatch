PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE migration_036_project_checklist_execution_guard (
    invalid_count INTEGER NOT NULL CHECK(invalid_count=0)
);

INSERT INTO migration_036_project_checklist_execution_guard(invalid_count)
SELECT COUNT(*)
FROM certification_project_checklist_executions current
WHERE substr(current.execution_id,1,length('cwcheckexec_'))<>'cwcheckexec_'
   OR length(current.execution_id)<>length('cwcheckexec_')+20
   OR substr(current.execution_id,length('cwcheckexec_')+1)
      GLOB '*[^0-9a-f]*'
   OR substr(current.source_item_id,1,length('cwcheckitem_'))<>'cwcheckitem_'
   OR length(current.source_item_id)<>length('cwcheckitem_')+20
   OR substr(current.source_item_id,length('cwcheckitem_')+1)
      GLOB '*[^0-9a-f]*';

INSERT INTO migration_036_project_checklist_execution_guard(invalid_count)
SELECT COUNT(*)
FROM certification_project_checklist_execution_versions version
WHERE substr(version.execution_version_id,1,length('cwcheckexecv_'))
      <>'cwcheckexecv_'
   OR length(version.execution_version_id)<>length('cwcheckexecv_')+20
   OR substr(version.execution_version_id,length('cwcheckexecv_')+1)
      GLOB '*[^0-9a-f]*'
   OR NOT EXISTS(
       SELECT 1
       FROM certification_project_checklist_executions current
       WHERE current.execution_id=version.execution_id
         AND current.project_checklist_id=version.project_checklist_id
         AND current.project_id=version.project_id
         AND current.source_item_id=version.source_item_id
         AND current.source_position=version.source_position
   );

INSERT INTO migration_036_project_checklist_execution_guard(invalid_count)
SELECT COUNT(*)
FROM (
    SELECT status,deviation_status,evidence_refs_json
    FROM certification_project_checklist_executions
    UNION ALL
    SELECT status,deviation_status,evidence_refs_json
    FROM certification_project_checklist_execution_versions
) record
WHERE (record.status='completed' OR record.deviation_status='addressed')
  AND NOT EXISTS(
      SELECT 1
      FROM json_each(record.evidence_refs_json) evidence
      WHERE json_extract(evidence.value,'$.source_kind')='https'
        AND json_extract(evidence.value,'$.evidence_status')='confirmed'
        AND json_extract(evidence.value,'$.source_url') GLOB 'https://*'
  );

DROP TABLE migration_036_project_checklist_execution_guard;

CREATE TRIGGER project_checklist_execution_id_shape_guard_v36
BEFORE INSERT ON certification_project_checklist_executions
WHEN substr(NEW.execution_id,1,length('cwcheckexec_'))<>'cwcheckexec_'
  OR length(NEW.execution_id)<>length('cwcheckexec_')+20
  OR substr(NEW.execution_id,length('cwcheckexec_')+1) GLOB '*[^0-9a-f]*'
  OR substr(NEW.source_item_id,1,length('cwcheckitem_'))<>'cwcheckitem_'
  OR length(NEW.source_item_id)<>length('cwcheckitem_')+20
  OR substr(NEW.source_item_id,length('cwcheckitem_')+1) GLOB '*[^0-9a-f]*'
BEGIN
    SELECT RAISE(ABORT, 'project_checklist_execution_id_shape_invalid');
END;

CREATE TRIGGER project_checklist_execution_version_identity_guard_v36
BEFORE INSERT ON certification_project_checklist_execution_versions
WHEN substr(NEW.execution_version_id,1,length('cwcheckexecv_'))
     <>'cwcheckexecv_'
  OR length(NEW.execution_version_id)<>length('cwcheckexecv_')+20
  OR substr(NEW.execution_version_id,length('cwcheckexecv_')+1)
     GLOB '*[^0-9a-f]*'
  OR NOT EXISTS(
      SELECT 1
      FROM certification_project_checklist_executions current
      WHERE current.execution_id=NEW.execution_id
        AND current.project_checklist_id=NEW.project_checklist_id
        AND current.project_id=NEW.project_id
        AND current.source_item_id=NEW.source_item_id
        AND current.source_position=NEW.source_position
  )
BEGIN
    SELECT RAISE(ABORT, 'project_checklist_execution_version_identity_mismatch');
END;

CREATE TRIGGER project_checklist_execution_confirmed_evidence_insert_guard_v36
BEFORE INSERT ON certification_project_checklist_executions
WHEN (NEW.status='completed' OR NEW.deviation_status='addressed')
 AND NOT EXISTS(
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
    SELECT RAISE(ABORT, 'project_checklist_execution_confirmed_https_evidence_required');
END;

CREATE TRIGGER project_checklist_execution_confirmed_evidence_update_guard_v36
BEFORE UPDATE ON certification_project_checklist_executions
WHEN (NEW.status='completed' OR NEW.deviation_status='addressed')
 AND NOT EXISTS(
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
    SELECT RAISE(ABORT, 'project_checklist_execution_confirmed_https_evidence_required');
END;

CREATE TRIGGER project_checklist_execution_version_confirmed_evidence_guard_v36
BEFORE INSERT ON certification_project_checklist_execution_versions
WHEN (NEW.status='completed' OR NEW.deviation_status='addressed')
 AND NOT EXISTS(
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
    SELECT RAISE(ABORT, 'project_checklist_execution_confirmed_https_evidence_required');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(36);

COMMIT;
