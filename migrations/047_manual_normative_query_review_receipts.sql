PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS normative_manual_query_review_receipts (
    receipt_id TEXT PRIMARY KEY CHECK(
        length(receipt_id)=33
        AND receipt_id GLOB 'cwnormmanual_[0-9a-f]*'
    ),
    source_id TEXT NOT NULL CHECK(
        length(source_id)=33
        AND source_id GLOB 'cwnormsource_[0-9a-f]*'
    ),
    source_url TEXT NOT NULL CHECK(
        length(source_url) BETWEEN 9 AND 2000
        AND source_url GLOB 'https://*'
    ),
    reviewed_on TEXT NOT NULL CHECK(
        length(reviewed_on)=10 AND date(reviewed_on)=reviewed_on
    ),
    outcome TEXT NOT NULL CHECK(outcome IN (
        'no_relevant_change','followup_required','access_blocked'
    )),
    review_scope TEXT NOT NULL CHECK(length(review_scope) BETWEEN 8 AND 1000),
    finding_summary TEXT NOT NULL CHECK(length(finding_summary) BETWEEN 8 AND 1000),
    next_action TEXT NOT NULL DEFAULT '' CHECK(length(next_action) <= 1000),
    reviewer TEXT NOT NULL CHECK(length(reviewer) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    content_hash TEXT NOT NULL CHECK(
        length(content_hash)=64
        AND content_hash NOT GLOB '*[^0-9a-f]*'
    ),
    created_at TEXT NOT NULL,
    UNIQUE(source_id,content_hash),
    CHECK(
        outcome='no_relevant_change'
        OR length(next_action) >= 4
    )
);

CREATE INDEX IF NOT EXISTS idx_normative_manual_query_receipts_source_date
ON normative_manual_query_review_receipts(
    source_id,reviewed_on DESC,created_at DESC,receipt_id DESC
);

CREATE TRIGGER IF NOT EXISTS normative_manual_query_receipts_hex_id_insert
BEFORE INSERT ON normative_manual_query_review_receipts
WHEN substr(NEW.receipt_id,length('cwnormmanual_')+1) GLOB '*[^0-9a-f]*'
  OR substr(NEW.source_id,length('cwnormsource_')+1) GLOB '*[^0-9a-f]*'
BEGIN
    SELECT RAISE(ABORT, 'normative_manual_query_receipt_id_is_invalid');
END;

CREATE TRIGGER IF NOT EXISTS normative_manual_query_receipts_outcome_insert
BEFORE INSERT ON normative_manual_query_review_receipts
WHEN NEW.outcome<>'no_relevant_change' AND length(NEW.next_action)<4
BEGIN
    SELECT RAISE(ABORT, 'normative_manual_query_receipt_outcome_is_invalid');
END;

CREATE TRIGGER IF NOT EXISTS normative_manual_query_receipts_no_update
BEFORE UPDATE ON normative_manual_query_review_receipts
BEGIN
    SELECT RAISE(ABORT, 'normative_manual_query_receipts_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS normative_manual_query_receipts_no_delete
BEFORE DELETE ON normative_manual_query_review_receipts
BEGIN
    SELECT RAISE(ABORT, 'normative_manual_query_receipts_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS normative_manual_query_receipts_no_reinsert
BEFORE INSERT ON normative_manual_query_review_receipts
WHEN EXISTS(
    SELECT 1 FROM normative_manual_query_review_receipts
    WHERE receipt_id=NEW.receipt_id
       OR (source_id=NEW.source_id AND content_hash=NEW.content_hash)
)
BEGIN
    SELECT RAISE(ABORT, 'normative_manual_query_receipts_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(47);

COMMIT;
