PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS notification_reviews (
    review_id TEXT PRIMARY KEY,
    notification_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('reviewed', 'approved', 'rejected')),
    reviewer TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    payload_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(notification_id) REFERENCES notifications(notification_id)
);

CREATE INDEX IF NOT EXISTS idx_notification_reviews_notification
ON notification_reviews(notification_id, created_at DESC);

INSERT OR IGNORE INTO schema_migrations(version) VALUES(2);
