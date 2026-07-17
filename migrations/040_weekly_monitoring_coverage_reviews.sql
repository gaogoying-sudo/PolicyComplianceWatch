PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS weekly_monitoring_reviews (
    review_id TEXT PRIMARY KEY
        CHECK(length(review_id)=33 AND review_id GLOB 'cwweekreview_[0-9a-f]*'),
    week_start TEXT NOT NULL UNIQUE CHECK(
        length(week_start)=10
        AND date(week_start)=week_start
        AND strftime('%w',week_start)='1'
    ),
    outcome TEXT NOT NULL
        CHECK(outcome IN ('no_change_reviewed','followup_required')),
    review_summary TEXT NOT NULL CHECK(length(review_summary) BETWEEN 8 AND 1000),
    coverage_gap TEXT NOT NULL DEFAULT '' CHECK(length(coverage_gap) <= 1000),
    next_action TEXT NOT NULL DEFAULT '' CHECK(length(next_action) <= 1000),
    reviewer TEXT NOT NULL CHECK(length(reviewer) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    coverage_snapshot_hash TEXT NOT NULL
        CHECK(length(coverage_snapshot_hash)=64
              AND coverage_snapshot_hash NOT GLOB '*[^0-9a-f]*'),
    current_version_id TEXT NOT NULL
        CHECK(length(current_version_id)=34
              AND current_version_id GLOB 'cwweekreviewv_[0-9a-f]*'),
    current_version INTEGER NOT NULL CHECK(current_version >= 1),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK(outcome <> 'followup_required' OR length(next_action) >= 4),
    FOREIGN KEY(current_version_id)
        REFERENCES weekly_monitoring_review_versions(version_id)
        DEFERRABLE INITIALLY DEFERRED
);

CREATE TABLE IF NOT EXISTS weekly_monitoring_review_versions (
    version_id TEXT PRIMARY KEY
        CHECK(length(version_id)=34
              AND version_id GLOB 'cwweekreviewv_[0-9a-f]*'),
    review_id TEXT NOT NULL,
    version_no INTEGER NOT NULL CHECK(version_no >= 1),
    week_start TEXT NOT NULL CHECK(
        length(week_start)=10
        AND date(week_start)=week_start
        AND strftime('%w',week_start)='1'
    ),
    outcome TEXT NOT NULL
        CHECK(outcome IN ('no_change_reviewed','followup_required')),
    review_summary TEXT NOT NULL CHECK(length(review_summary) BETWEEN 8 AND 1000),
    coverage_gap TEXT NOT NULL DEFAULT '' CHECK(length(coverage_gap) <= 1000),
    next_action TEXT NOT NULL DEFAULT '' CHECK(length(next_action) <= 1000),
    coverage_snapshot_hash TEXT NOT NULL
        CHECK(length(coverage_snapshot_hash)=64
              AND coverage_snapshot_hash NOT GLOB '*[^0-9a-f]*'),
    coverage_snapshot_json TEXT NOT NULL CHECK(
        length(coverage_snapshot_json) BETWEEN 2 AND 200000
        AND json_valid(coverage_snapshot_json)
        AND json_type(coverage_snapshot_json)='object'
        AND json_extract(coverage_snapshot_json,'$.schema')=
            'compliance-watch-weekly-monitoring-coverage-snapshot/v1'
    ),
    changed_by TEXT NOT NULL CHECK(length(changed_by) BETWEEN 2 AND 120),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 4 AND 1000),
    created_at TEXT NOT NULL,
    UNIQUE(review_id, version_no),
    FOREIGN KEY(review_id)
        REFERENCES weekly_monitoring_reviews(review_id)
        DEFERRABLE INITIALLY DEFERRED
);

CREATE INDEX IF NOT EXISTS idx_weekly_monitoring_review_versions_history
ON weekly_monitoring_review_versions(review_id, version_no DESC);

CREATE TRIGGER IF NOT EXISTS weekly_monitoring_reviews_identity_no_update
BEFORE UPDATE ON weekly_monitoring_reviews
WHEN NEW.review_id<>OLD.review_id
  OR NEW.week_start<>OLD.week_start
  OR NEW.created_at<>OLD.created_at
  OR NEW.current_version<>OLD.current_version+1
BEGIN
    SELECT RAISE(ABORT, 'weekly_monitoring_review_identity_is_immutable');
END;

CREATE TRIGGER IF NOT EXISTS weekly_monitoring_reviews_no_delete
BEFORE DELETE ON weekly_monitoring_reviews
BEGIN
    SELECT RAISE(ABORT, 'weekly_monitoring_reviews_are_append_only');
END;

CREATE TRIGGER IF NOT EXISTS weekly_monitoring_reviews_no_reinsert
BEFORE INSERT ON weekly_monitoring_reviews
WHEN EXISTS(
    SELECT 1 FROM weekly_monitoring_reviews
    WHERE review_id=NEW.review_id OR week_start=NEW.week_start
)
BEGIN
    SELECT RAISE(ABORT, 'weekly_monitoring_reviews_are_append_only');
END;

CREATE TRIGGER IF NOT EXISTS weekly_monitoring_reviews_current_version_guard_insert
AFTER INSERT ON weekly_monitoring_reviews
WHEN NOT EXISTS(
    SELECT 1 FROM weekly_monitoring_review_versions AS version
    WHERE version.version_id=NEW.current_version_id
      AND version.review_id=NEW.review_id
      AND version.version_no=NEW.current_version
      AND version.week_start=NEW.week_start
      AND version.outcome=NEW.outcome
      AND version.review_summary=NEW.review_summary
      AND version.coverage_gap=NEW.coverage_gap
      AND version.next_action=NEW.next_action
      AND version.coverage_snapshot_hash=NEW.coverage_snapshot_hash
      AND version.changed_by=NEW.reviewer
      AND version.reason=NEW.reason
)
BEGIN
    SELECT RAISE(ABORT, 'weekly_monitoring_review_current_version_mismatch');
END;

CREATE TRIGGER IF NOT EXISTS weekly_monitoring_reviews_current_version_guard_update
AFTER UPDATE ON weekly_monitoring_reviews
WHEN NOT EXISTS(
    SELECT 1 FROM weekly_monitoring_review_versions AS version
    WHERE version.version_id=NEW.current_version_id
      AND version.review_id=NEW.review_id
      AND version.version_no=NEW.current_version
      AND version.week_start=NEW.week_start
      AND version.outcome=NEW.outcome
      AND version.review_summary=NEW.review_summary
      AND version.coverage_gap=NEW.coverage_gap
      AND version.next_action=NEW.next_action
      AND version.coverage_snapshot_hash=NEW.coverage_snapshot_hash
      AND version.changed_by=NEW.reviewer
      AND version.reason=NEW.reason
)
BEGIN
    SELECT RAISE(ABORT, 'weekly_monitoring_review_current_version_mismatch');
END;

CREATE TRIGGER IF NOT EXISTS weekly_monitoring_review_versions_no_update
BEFORE UPDATE ON weekly_monitoring_review_versions
BEGIN
    SELECT RAISE(ABORT, 'weekly_monitoring_review_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS weekly_monitoring_review_versions_no_delete
BEFORE DELETE ON weekly_monitoring_review_versions
BEGIN
    SELECT RAISE(ABORT, 'weekly_monitoring_review_versions_are_immutable');
END;

CREATE TRIGGER IF NOT EXISTS weekly_monitoring_review_versions_no_reinsert
BEFORE INSERT ON weekly_monitoring_review_versions
WHEN EXISTS(
    SELECT 1 FROM weekly_monitoring_review_versions
    WHERE version_id=NEW.version_id
       OR (review_id=NEW.review_id AND version_no=NEW.version_no)
)
BEGIN
    SELECT RAISE(ABORT, 'weekly_monitoring_review_versions_are_immutable');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(40);

COMMIT;
