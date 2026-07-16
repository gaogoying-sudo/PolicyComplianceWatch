PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS backup_retention_policies (
    policy_id TEXT PRIMARY KEY CHECK(policy_id='backup_retention'),
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK(status IN ('draft','manual_ready')),
    retain_all_days INTEGER NOT NULL CHECK(retain_all_days BETWEEN 1 AND 365),
    weekly_retention_weeks INTEGER NOT NULL
        CHECK(weekly_retention_weeks BETWEEN 0 AND 260),
    monthly_retention_months INTEGER NOT NULL
        CHECK(monthly_retention_months BETWEEN 0 AND 120),
    minimum_complete_backups INTEGER NOT NULL
        CHECK(minimum_complete_backups BETWEEN 2 AND 100),
    reviewer TEXT NOT NULL,
    reason TEXT NOT NULL,
    current_version INTEGER NOT NULL DEFAULT 1 CHECK(current_version >= 1),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS backup_retention_policy_versions (
    version_id TEXT PRIMARY KEY,
    policy_id TEXT NOT NULL REFERENCES backup_retention_policies(policy_id),
    version_no INTEGER NOT NULL CHECK(version_no >= 1),
    status TEXT NOT NULL CHECK(status IN ('draft','manual_ready')),
    retain_all_days INTEGER NOT NULL CHECK(retain_all_days BETWEEN 1 AND 365),
    weekly_retention_weeks INTEGER NOT NULL
        CHECK(weekly_retention_weeks BETWEEN 0 AND 260),
    monthly_retention_months INTEGER NOT NULL
        CHECK(monthly_retention_months BETWEEN 0 AND 120),
    minimum_complete_backups INTEGER NOT NULL
        CHECK(minimum_complete_backups BETWEEN 2 AND 100),
    changed_by TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(policy_id, version_no)
);

CREATE TRIGGER IF NOT EXISTS backup_retention_policy_versions_no_update
BEFORE UPDATE ON backup_retention_policy_versions
BEGIN
    SELECT RAISE(ABORT, 'backup_retention_policy_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS backup_retention_policy_versions_no_delete
BEFORE DELETE ON backup_retention_policy_versions
BEGIN
    SELECT RAISE(ABORT, 'backup_retention_policy_versions_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(15);

COMMIT;
