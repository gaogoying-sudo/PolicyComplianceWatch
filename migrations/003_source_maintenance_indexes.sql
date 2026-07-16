PRAGMA foreign_keys = ON;

CREATE INDEX IF NOT EXISTS idx_fetch_runs_target_status_completed
ON fetch_runs(target_id, status, completed_at DESC);

INSERT OR IGNORE INTO schema_migrations(version) VALUES(3);
