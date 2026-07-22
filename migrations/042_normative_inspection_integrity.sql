PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE migration_042_normative_integrity_guard (
    invalid_count INTEGER NOT NULL CHECK(invalid_count=0)
);

-- The split is only safe from the exact v41/v39 catalog shape.  Fail before
-- changing any ownership if the seed identities have drifted or already exist.
INSERT INTO migration_042_normative_integrity_guard(invalid_count)
SELECT CASE WHEN
    (SELECT COUNT(*)
     FROM normative_documents
     WHERE document_id='cwstd_cn_cnca_2024_29')=0
    AND
    (SELECT current_version_id
     FROM normative_documents
     WHERE document_id='cwstd_cn_cnca_c07_01_2024')
        ='cwstdv_cnca_c07_2024_basis_update'
    AND
    (SELECT document_id
     FROM normative_document_versions
     WHERE version_id='cwstdv_cnca_c07_2024_rule')
        ='cwstd_cn_cnca_c07_01_2024'
    AND
    (SELECT document_id
     FROM normative_document_versions
     WHERE version_id='cwstdv_cnca_c07_2024_basis_update')
        ='cwstd_cn_cnca_c07_01_2024'
    AND
    (SELECT document_id
     FROM normative_evidence_refs
     WHERE evidence_id='cwevidence_cnca_c07_basis_update')
        ='cwstd_cn_cnca_c07_01_2024'
    AND
    (SELECT COUNT(*)
     FROM normative_document_aliases
     WHERE alias_id IN (
         'cwalias_cnca_2024_29_identifier',
         'cwalias_cnca_2024_29_basis',
         'cwalias_cnca_2024_29_gb4706'
     ))=0
    AND
    (SELECT COUNT(*)
     FROM sqlite_master
     WHERE type='table' AND name='normative_document_relations')=0
THEN 0 ELSE 1 END;

-- The 2024 basis-list update is an official change notice related to the
-- implementation rule.  It is not a later edition of CNCA-C07-01:2024.
INSERT INTO normative_documents(
    document_id,document_type,identifier,title,short_title,jurisdiction,issuing_body,
    lifecycle_status,evidence_status,applicability_status,current_version_id,summary,
    official_url,verified_at,requires_professional_review,created_at,updated_at
) VALUES(
    'cwstd_cn_cnca_2024_29','guidance','CNCA 2024年第29号公告',
    '国家认监委关于调整部分强制性产品认证依据标准清单的公告',
    'CCC 认证依据标准换版公告','CN','国家认证认可监督管理委员会',
    'active','corroborated','unassessed',NULL,
    '该公告更新家用和类似用途设备等强制性产品认证依据标准清单，并明确相关新版标准的实施安排；它是规则的相关官方更新，不是 CNCA-C07-01:2024 的新版本。',
    'https://www.cnca.gov.cn/zwxx/gg/2024/art/2025/art_0d9e9f299fd84490b5cf25f0343bf146.html',
    '2026-07-17T00:00:00+08:00',1,
    '2026-07-17T00:00:00+08:00','2026-07-17T00:00:00+08:00'
);

UPDATE normative_document_versions
SET document_id='cwstd_cn_cnca_2024_29'
WHERE version_id='cwstdv_cnca_c07_2024_basis_update'
  AND document_id='cwstd_cn_cnca_c07_01_2024';

UPDATE normative_evidence_refs
SET document_id='cwstd_cn_cnca_2024_29'
WHERE evidence_id='cwevidence_cnca_c07_basis_update'
  AND version_id='cwstdv_cnca_c07_2024_basis_update';

UPDATE normative_documents
SET current_version_id='cwstdv_cnca_c07_2024_rule',
    summary='中国家用和类似用途设备强制性产品认证实施规则。目录归属、产品界定、评价方式和具体型号适用性仍需责任人按当前官方目录与规则确认；认证依据标准换版另以相关公告保留。',
    updated_at='2026-07-17T00:00:00+08:00'
WHERE document_id='cwstd_cn_cnca_c07_01_2024';

UPDATE normative_documents
SET current_version_id='cwstdv_cnca_c07_2024_basis_update'
WHERE document_id='cwstd_cn_cnca_2024_29';

INSERT INTO normative_document_aliases(
    alias_id,document_id,alias,normalized_alias,alias_type,language,
    evidence_status,source_url,created_at
) VALUES
(
    'cwalias_cnca_2024_29_identifier','cwstd_cn_cnca_2024_29',
    '2024年第29号公告','2024年第29号公告','identifier','zh-CN','corroborated',
    'https://www.cnca.gov.cn/zwxx/gg/2024/art/2025/art_0d9e9f299fd84490b5cf25f0343bf146.html',
    '2026-07-17T00:00:00+08:00'
),
(
    'cwalias_cnca_2024_29_basis','cwstd_cn_cnca_2024_29',
    'CCC 认证依据标准换版公告','ccc认证依据标准换版公告','common_name','zh-CN','corroborated',
    'https://www.cnca.gov.cn/zwxx/gg/2024/art/2025/art_0d9e9f299fd84490b5cf25f0343bf146.html',
    '2026-07-17T00:00:00+08:00'
),
(
    'cwalias_cnca_2024_29_gb4706','cwstd_cn_cnca_2024_29',
    'GB/T 4706 换版公告','gbt4706换版公告','common_name','zh-CN','corroborated',
    'https://www.cnca.gov.cn/zwxx/gg/2024/art/2025/art_0d9e9f299fd84490b5cf25f0343bf146.html',
    '2026-07-17T00:00:00+08:00'
);

CREATE TABLE normative_document_relations (
    relation_id TEXT PRIMARY KEY,
    from_document_id TEXT NOT NULL
        REFERENCES normative_documents(document_id) ON DELETE CASCADE,
    to_document_id TEXT NOT NULL
        REFERENCES normative_documents(document_id) ON DELETE CASCADE,
    relation_type TEXT NOT NULL CHECK(relation_type IN ('amends_basis_list_of')),
    evidence_status TEXT NOT NULL
        CHECK(evidence_status IN ('candidate','corroborated','confirmed','superseded','rejected')),
    source_url TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    CHECK(from_document_id<>to_document_id),
    UNIQUE(from_document_id,to_document_id,relation_type)
);

CREATE INDEX idx_normative_document_relations_from
ON normative_document_relations(from_document_id,relation_type,to_document_id);

CREATE INDEX idx_normative_document_relations_to
ON normative_document_relations(to_document_id,relation_type,from_document_id);

INSERT INTO normative_document_relations(
    relation_id,from_document_id,to_document_id,relation_type,evidence_status,
    source_url,note,created_at
) VALUES(
    'cwstdrel_cnca_2024_29_c07',
    'cwstd_cn_cnca_2024_29','cwstd_cn_cnca_c07_01_2024',
    'amends_basis_list_of','corroborated',
    'https://www.cnca.gov.cn/zwxx/gg/2024/art/2025/art_0d9e9f299fd84490b5cf25f0343bf146.html',
    '该公告调整实施规则所引用的认证依据标准清单；规则本体与公告分别保留。',
    '2026-07-17T00:00:00+08:00'
);

-- Validate every relationship that the new triggers will enforce, plus the
-- exact announcement/rule split, before schema 42 can be recorded.
INSERT INTO migration_042_normative_integrity_guard(invalid_count)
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

INSERT INTO migration_042_normative_integrity_guard(invalid_count)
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

INSERT INTO migration_042_normative_integrity_guard(invalid_count)
SELECT COUNT(*)
FROM normative_clauses clause
WHERE clause.parent_clause_id IS NOT NULL
  AND NOT EXISTS(
      SELECT 1
      FROM normative_clauses parent
      WHERE parent.clause_id=clause.parent_clause_id
        AND parent.version_id=clause.version_id
  );

INSERT INTO migration_042_normative_integrity_guard(invalid_count)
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

DROP TABLE migration_042_normative_integrity_guard;

CREATE TRIGGER normative_documents_current_version_guard_insert
BEFORE INSERT ON normative_documents
WHEN NEW.current_version_id IS NOT NULL
 AND NOT EXISTS(
     SELECT 1 FROM normative_document_versions version
     WHERE version.version_id=NEW.current_version_id
       AND version.document_id=NEW.document_id
       AND version.status IN ('current','original')
       AND version.evidence_status IN ('corroborated','confirmed')
 )
BEGIN
    SELECT RAISE(ABORT, 'normative_current_version_document_mismatch');
END;

CREATE TRIGGER normative_documents_current_version_guard_update
BEFORE UPDATE OF current_version_id,document_id ON normative_documents
WHEN NEW.current_version_id IS NOT NULL
 AND NOT EXISTS(
     SELECT 1 FROM normative_document_versions version
     WHERE version.version_id=NEW.current_version_id
       AND version.document_id=NEW.document_id
       AND version.status IN ('current','original')
       AND version.evidence_status IN ('corroborated','confirmed')
 )
BEGIN
    SELECT RAISE(ABORT, 'normative_current_version_document_mismatch');
END;

CREATE TRIGGER normative_versions_document_no_update
BEFORE UPDATE OF document_id ON normative_document_versions
WHEN NEW.document_id<>OLD.document_id
BEGIN
    SELECT RAISE(ABORT, 'normative_version_document_is_immutable');
END;

CREATE TRIGGER normative_versions_current_guard_delete
BEFORE DELETE ON normative_document_versions
WHEN EXISTS(
    SELECT 1 FROM normative_documents document
    WHERE document.current_version_id=OLD.version_id
)
BEGIN
    SELECT RAISE(ABORT, 'normative_current_version_cannot_be_deleted');
END;

CREATE TRIGGER normative_clauses_version_no_update
BEFORE UPDATE OF version_id ON normative_clauses
WHEN NEW.version_id<>OLD.version_id
BEGIN
    SELECT RAISE(ABORT, 'normative_clause_version_is_immutable');
END;

CREATE TRIGGER normative_clauses_parent_guard_insert
BEFORE INSERT ON normative_clauses
WHEN NEW.parent_clause_id IS NOT NULL
 AND NOT EXISTS(
     SELECT 1 FROM normative_clauses parent
     WHERE parent.clause_id=NEW.parent_clause_id
       AND parent.version_id=NEW.version_id
 )
BEGIN
    SELECT RAISE(ABORT, 'normative_parent_clause_version_mismatch');
END;

CREATE TRIGGER normative_clauses_parent_guard_update
BEFORE UPDATE OF parent_clause_id,version_id ON normative_clauses
WHEN NEW.parent_clause_id IS NOT NULL
 AND NOT EXISTS(
     SELECT 1 FROM normative_clauses parent
     WHERE parent.clause_id=NEW.parent_clause_id
       AND parent.version_id=NEW.version_id
 )
BEGIN
    SELECT RAISE(ABORT, 'normative_parent_clause_version_mismatch');
END;

CREATE TRIGGER normative_evidence_scope_guard_insert
BEFORE INSERT ON normative_evidence_refs
WHEN (NEW.version_id IS NOT NULL AND NOT EXISTS(
          SELECT 1 FROM normative_document_versions version
          WHERE version.version_id=NEW.version_id
            AND version.document_id=NEW.document_id
      ))
  OR (NEW.clause_id IS NOT NULL AND NOT EXISTS(
          SELECT 1
          FROM normative_clauses clause
          JOIN normative_document_versions version
            ON version.version_id=clause.version_id
          WHERE clause.clause_id=NEW.clause_id
            AND version.document_id=NEW.document_id
            AND (NEW.version_id IS NULL OR clause.version_id=NEW.version_id)
      ))
BEGIN
    SELECT RAISE(ABORT, 'normative_evidence_scope_mismatch');
END;

CREATE TRIGGER normative_evidence_scope_guard_update
BEFORE UPDATE OF document_id,version_id,clause_id ON normative_evidence_refs
WHEN (NEW.version_id IS NOT NULL AND NOT EXISTS(
          SELECT 1 FROM normative_document_versions version
          WHERE version.version_id=NEW.version_id
            AND version.document_id=NEW.document_id
      ))
  OR (NEW.clause_id IS NOT NULL AND NOT EXISTS(
          SELECT 1
          FROM normative_clauses clause
          JOIN normative_document_versions version
            ON version.version_id=clause.version_id
          WHERE clause.clause_id=NEW.clause_id
            AND version.document_id=NEW.document_id
            AND (NEW.version_id IS NULL OR clause.version_id=NEW.version_id)
      ))
BEGIN
    SELECT RAISE(ABORT, 'normative_evidence_scope_mismatch');
END;

CREATE INDEX idx_normative_evidence_version_status
ON normative_evidence_refs(version_id,evidence_status,observed_at DESC);

CREATE INDEX idx_normative_evidence_clause_status
ON normative_evidence_refs(clause_id,evidence_status,observed_at DESC);

INSERT OR IGNORE INTO schema_migrations(version) VALUES(42);

COMMIT;
