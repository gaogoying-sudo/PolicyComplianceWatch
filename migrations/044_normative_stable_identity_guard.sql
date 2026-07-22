PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

-- A document or clause may be created before it has child references.  Foreign
-- keys therefore cannot make these public identities immutable on their own.
-- Freeze them explicitly so future sparse rows cannot silently change API and
-- evidence-link identities.
CREATE TRIGGER normative_documents_id_no_update
BEFORE UPDATE OF document_id ON normative_documents
WHEN NEW.document_id<>OLD.document_id
BEGIN
    SELECT RAISE(ABORT, 'normative_document_id_is_immutable');
END;

CREATE TRIGGER normative_clauses_id_no_update
BEFORE UPDATE OF clause_id ON normative_clauses
WHEN NEW.clause_id<>OLD.clause_id
BEGIN
    SELECT RAISE(ABORT, 'normative_clause_id_is_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(44);

COMMIT;
