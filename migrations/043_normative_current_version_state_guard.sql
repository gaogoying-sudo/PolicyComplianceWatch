PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE migration_043_normative_integrity_guard (
    invalid_count INTEGER NOT NULL CHECK(invalid_count=0)
);

INSERT INTO migration_043_normative_integrity_guard(invalid_count)
SELECT COUNT(*)
FROM normative_documents document
WHERE document.current_version_id IS NOT NULL
  AND NOT EXISTS(
      SELECT 1
      FROM normative_document_versions version
      WHERE version.version_id=document.current_version_id
        AND version.document_id=document.document_id
        AND version.status IN ('current','original')
        AND version.evidence_status IN ('corroborated','confirmed')
  );

INSERT INTO migration_043_normative_integrity_guard(invalid_count)
SELECT COUNT(*)
FROM normative_evidence_refs evidence
WHERE (evidence.version_id IS NOT NULL AND NOT EXISTS(
          SELECT 1
          FROM normative_document_versions version
          WHERE version.version_id=evidence.version_id
            AND version.document_id=evidence.document_id
      ))
   OR (evidence.clause_id IS NOT NULL AND NOT EXISTS(
          SELECT 1
          FROM normative_clauses clause
          JOIN normative_document_versions version
            ON version.version_id=clause.version_id
          WHERE clause.clause_id=evidence.clause_id
            AND version.document_id=evidence.document_id
            AND (
                evidence.version_id IS NULL
                OR clause.version_id=evidence.version_id
            )
      ));

INSERT INTO migration_043_normative_integrity_guard(invalid_count)
SELECT COUNT(*)
FROM normative_clauses clause
WHERE clause.parent_clause_id IS NOT NULL
  AND NOT EXISTS(
      SELECT 1
      FROM normative_clauses parent
      WHERE parent.clause_id=clause.parent_clause_id
        AND parent.version_id=clause.version_id
  );

INSERT INTO migration_043_normative_integrity_guard(invalid_count)
SELECT CASE WHEN
    (SELECT current_version_id
     FROM normative_documents
     WHERE document_id='cwstd_cn_cnca_c07_01_2024')
        ='cwstdv_cnca_c07_2024_rule'
    AND
    (SELECT current_version_id
     FROM normative_documents
     WHERE document_id='cwstd_cn_cnca_2024_29')
        ='cwstdv_cnca_c07_2024_basis_update'
    AND
    (SELECT document_id
     FROM normative_document_versions
     WHERE version_id='cwstdv_cnca_c07_2024_basis_update')
        ='cwstd_cn_cnca_2024_29'
    AND
    (SELECT document_id
     FROM normative_evidence_refs
     WHERE evidence_id='cwevidence_cnca_c07_basis_update')
        ='cwstd_cn_cnca_2024_29'
    AND
    (SELECT COUNT(*)
     FROM normative_document_relations
     WHERE from_document_id='cwstd_cn_cnca_2024_29'
       AND to_document_id='cwstd_cn_cnca_c07_01_2024'
       AND relation_type='amends_basis_list_of'
       AND evidence_status IN ('corroborated','confirmed'))=1
THEN 0 ELSE 1 END;

DROP TABLE migration_043_normative_integrity_guard;

-- A document may only point at a current/original version backed by reliable
-- evidence.  Migration 042 validates the pointer when it is written; this
-- companion guard prevents the referenced version from being downgraded later.
CREATE TRIGGER normative_versions_current_state_guard_update
BEFORE UPDATE OF status,evidence_status ON normative_document_versions
WHEN EXISTS(
        SELECT 1
        FROM normative_documents document
        WHERE document.current_version_id=OLD.version_id
     )
 AND (
        NEW.status NOT IN ('current','original')
        OR NEW.evidence_status NOT IN ('corroborated','confirmed')
     )
BEGIN
    SELECT RAISE(ABORT, 'normative_current_version_state_mismatch');
END;

CREATE TRIGGER normative_versions_id_no_update
BEFORE UPDATE OF version_id ON normative_document_versions
WHEN NEW.version_id<>OLD.version_id
BEGIN
    SELECT RAISE(ABORT, 'normative_version_id_is_immutable');
END;

-- SQLite's INSERT OR REPLACE may delete the conflicting row without firing
-- DELETE triggers when recursive triggers are disabled.  Stable regulatory
-- identities therefore reject any insert that would replace an existing key
-- or natural-key row.
CREATE TRIGGER normative_documents_no_replace_insert
BEFORE INSERT ON normative_documents
WHEN EXISTS(
    SELECT 1
    FROM normative_documents existing
    WHERE existing.document_id=NEW.document_id
       OR existing.identifier=NEW.identifier
)
BEGIN
    SELECT RAISE(ABORT, 'normative_document_replace_forbidden');
END;

CREATE TRIGGER normative_versions_no_replace_insert
BEFORE INSERT ON normative_document_versions
WHEN EXISTS(
    SELECT 1
    FROM normative_document_versions existing
    WHERE existing.version_id=NEW.version_id
       OR (
           existing.document_id=NEW.document_id
           AND existing.version_label=NEW.version_label
       )
)
BEGIN
    SELECT RAISE(ABORT, 'normative_version_replace_forbidden');
END;

CREATE TRIGGER normative_clauses_no_replace_insert
BEFORE INSERT ON normative_clauses
WHEN EXISTS(
    SELECT 1
    FROM normative_clauses existing
    WHERE existing.clause_id=NEW.clause_id
       OR (
           existing.version_id=NEW.version_id
           AND existing.clause_ref=NEW.clause_ref
       )
)
BEGIN
    SELECT RAISE(ABORT, 'normative_clause_replace_forbidden');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(43);

COMMIT;
