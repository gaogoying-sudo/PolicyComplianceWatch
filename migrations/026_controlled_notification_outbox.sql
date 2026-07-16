PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS notification_outbox (
    outbox_id TEXT PRIMARY KEY,
    notification_id TEXT NOT NULL,
    target_id TEXT NOT NULL CHECK(length(target_id) BETWEEN 2 AND 64),
    target_label TEXT NOT NULL CHECK(length(target_label) BETWEEN 2 AND 120),
    channel TEXT NOT NULL CHECK(channel IN ('local_markdown','feishu','email')),
    payload_hash TEXT NOT NULL CHECK(length(payload_hash)=64),
    target_config_fingerprint TEXT NOT NULL CHECK(length(target_config_fingerprint)=64),
    target_config_version INTEGER NOT NULL CHECK(target_config_version >= 1),
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK(status IN ('draft','reviewed','approved','rejected')),
    current_version INTEGER NOT NULL DEFAULT 1 CHECK(current_version >= 1),
    prepared_by TEXT NOT NULL CHECK(length(prepared_by) BETWEEN 2 AND 120),
    preparation_reason TEXT NOT NULL CHECK(length(preparation_reason) BETWEEN 4 AND 1000),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(notification_id, target_id, payload_hash, target_config_fingerprint),
    FOREIGN KEY(notification_id) REFERENCES notifications(notification_id)
);

CREATE TABLE IF NOT EXISTS notification_outbox_approvals (
    approval_id TEXT PRIMARY KEY,
    outbox_id TEXT NOT NULL,
    outbox_version INTEGER NOT NULL CHECK(outbox_version >= 2),
    status TEXT NOT NULL CHECK(status IN ('reviewed','approved','rejected')),
    reviewer TEXT NOT NULL CHECK(length(reviewer) BETWEEN 2 AND 120),
    note TEXT NOT NULL CHECK(length(note) BETWEEN 4 AND 1000),
    payload_hash TEXT NOT NULL CHECK(length(payload_hash)=64),
    target_config_fingerprint TEXT NOT NULL CHECK(length(target_config_fingerprint)=64),
    created_at TEXT NOT NULL,
    UNIQUE(outbox_id, outbox_version),
    FOREIGN KEY(outbox_id) REFERENCES notification_outbox(outbox_id)
);

CREATE TABLE IF NOT EXISTS notification_dispatch_receipts (
    dispatch_id TEXT PRIMARY KEY,
    outbox_id TEXT NOT NULL,
    outbox_version INTEGER NOT NULL CHECK(outbox_version >= 1),
    attempt_no INTEGER NOT NULL CHECK(attempt_no >= 1),
    outcome TEXT NOT NULL CHECK(outcome IN ('blocked','failed','sent','verified')),
    reason_code TEXT NOT NULL CHECK(length(reason_code) BETWEEN 3 AND 80),
    payload_hash TEXT NOT NULL CHECK(length(payload_hash)=64),
    target_config_fingerprint TEXT NOT NULL CHECK(length(target_config_fingerprint)=64),
    current_target_fingerprint TEXT NOT NULL CHECK(length(current_target_fingerprint)=64),
    preflight_fingerprint TEXT NOT NULL CHECK(length(preflight_fingerprint)=64),
    actor TEXT NOT NULL CHECK(length(actor) BETWEEN 2 AND 120),
    reason_hash TEXT NOT NULL CHECK(length(reason_hash)=64),
    external_write INTEGER NOT NULL DEFAULT 0 CHECK(external_write IN (0,1)),
    readback_status TEXT NOT NULL DEFAULT 'not_attempted'
        CHECK(readback_status IN ('not_attempted','pending','verified','failed')),
    duration_ms INTEGER NOT NULL DEFAULT 0 CHECK(duration_ms >= 0),
    created_at TEXT NOT NULL,
    UNIQUE(outbox_id, attempt_no),
    FOREIGN KEY(outbox_id) REFERENCES notification_outbox(outbox_id)
);

CREATE INDEX IF NOT EXISTS idx_notification_outbox_notification
ON notification_outbox(notification_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_notification_outbox_status
ON notification_outbox(status, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_notification_outbox_approvals_history
ON notification_outbox_approvals(outbox_id, outbox_version ASC);

CREATE INDEX IF NOT EXISTS idx_notification_dispatch_receipts_history
ON notification_dispatch_receipts(outbox_id, attempt_no ASC);

CREATE TRIGGER IF NOT EXISTS notification_outbox_identity_no_update
BEFORE UPDATE ON notification_outbox
WHEN NEW.outbox_id<>OLD.outbox_id
  OR NEW.notification_id<>OLD.notification_id
  OR NEW.target_id<>OLD.target_id
  OR NEW.target_label<>OLD.target_label
  OR NEW.channel<>OLD.channel
  OR NEW.payload_hash<>OLD.payload_hash
  OR NEW.target_config_fingerprint<>OLD.target_config_fingerprint
  OR NEW.target_config_version<>OLD.target_config_version
  OR NEW.prepared_by<>OLD.prepared_by
  OR NEW.preparation_reason<>OLD.preparation_reason
  OR NEW.created_at<>OLD.created_at
BEGIN
    SELECT RAISE(ABORT, 'notification_outbox_identity_is_immutable');
END;

CREATE TRIGGER IF NOT EXISTS notification_outbox_no_delete
BEFORE DELETE ON notification_outbox
BEGIN
    SELECT RAISE(ABORT, 'notification_outbox_is_append_only');
END;

CREATE TRIGGER IF NOT EXISTS notification_outbox_no_reinsert
BEFORE INSERT ON notification_outbox
WHEN EXISTS(
    SELECT 1 FROM notification_outbox
    WHERE outbox_id=NEW.outbox_id
       OR (
          notification_id=NEW.notification_id
          AND target_id=NEW.target_id
          AND payload_hash=NEW.payload_hash
          AND target_config_fingerprint=NEW.target_config_fingerprint
       )
)
BEGIN
    SELECT RAISE(ABORT, 'notification_outbox_is_append_only');
END;

CREATE TRIGGER IF NOT EXISTS notification_outbox_approvals_no_update
BEFORE UPDATE ON notification_outbox_approvals
BEGIN
    SELECT RAISE(ABORT, 'notification_outbox_approvals_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS notification_outbox_approvals_no_delete
BEFORE DELETE ON notification_outbox_approvals
BEGIN
    SELECT RAISE(ABORT, 'notification_outbox_approvals_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS notification_outbox_approvals_no_reinsert
BEFORE INSERT ON notification_outbox_approvals
WHEN EXISTS(
    SELECT 1 FROM notification_outbox_approvals
    WHERE approval_id=NEW.approval_id
       OR (outbox_id=NEW.outbox_id AND outbox_version=NEW.outbox_version)
)
BEGIN
    SELECT RAISE(ABORT, 'notification_outbox_approvals_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS notification_dispatch_receipts_no_update
BEFORE UPDATE ON notification_dispatch_receipts
BEGIN
    SELECT RAISE(ABORT, 'notification_dispatch_receipts_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS notification_dispatch_receipts_no_delete
BEFORE DELETE ON notification_dispatch_receipts
BEGIN
    SELECT RAISE(ABORT, 'notification_dispatch_receipts_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS notification_dispatch_receipts_no_reinsert
BEFORE INSERT ON notification_dispatch_receipts
WHEN EXISTS(
    SELECT 1 FROM notification_dispatch_receipts
    WHERE dispatch_id=NEW.dispatch_id
       OR (outbox_id=NEW.outbox_id AND attempt_no=NEW.attempt_no)
)
BEGIN
    SELECT RAISE(ABORT, 'notification_dispatch_receipts_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(26);

COMMIT;
