PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE INDEX IF NOT EXISTS idx_ingest_runs_mode_started
ON ingest_runs(mode, started_at DESC, run_id DESC);

CREATE INDEX IF NOT EXISTS idx_ingest_runs_started
ON ingest_runs(started_at DESC, run_id DESC);

CREATE INDEX IF NOT EXISTS idx_fetch_runs_run_target_status
ON fetch_runs(run_id, target_id, status);

CREATE INDEX IF NOT EXISTS idx_change_events_created
ON change_events(created_at, event_id);

CREATE INDEX IF NOT EXISTS idx_event_reviews_event_created
ON event_reviews(event_id, created_at DESC, review_id DESC);

CREATE TRIGGER IF NOT EXISTS weekly_monitoring_reviews_hex_id_insert
BEFORE INSERT ON weekly_monitoring_reviews
WHEN substr(NEW.review_id,length('cwweekreview_')+1) GLOB '*[^0-9a-f]*'
  OR substr(NEW.current_version_id,length('cwweekreviewv_')+1)
     GLOB '*[^0-9a-f]*'
BEGIN
    SELECT RAISE(ABORT, 'weekly_monitoring_review_id_is_invalid');
END;

CREATE TRIGGER IF NOT EXISTS weekly_monitoring_review_versions_hex_id_insert
BEFORE INSERT ON weekly_monitoring_review_versions
WHEN substr(NEW.version_id,length('cwweekreviewv_')+1) GLOB '*[^0-9a-f]*'
BEGIN
    SELECT RAISE(ABORT, 'weekly_monitoring_review_version_id_is_invalid');
END;

CREATE TRIGGER IF NOT EXISTS weekly_monitoring_reviews_outcome_guard_insert
BEFORE INSERT ON weekly_monitoring_reviews
WHEN (NEW.outcome='followup_required'
      AND (length(NEW.coverage_gap)<4 OR length(NEW.next_action)<4))
  OR (NEW.outcome='no_change_reviewed' AND NEW.coverage_gap<>'')
BEGIN
    SELECT RAISE(ABORT, 'weekly_monitoring_review_outcome_is_invalid');
END;

CREATE TRIGGER IF NOT EXISTS weekly_monitoring_reviews_outcome_guard_update
BEFORE UPDATE ON weekly_monitoring_reviews
WHEN (NEW.outcome='followup_required'
      AND (length(NEW.coverage_gap)<4 OR length(NEW.next_action)<4))
  OR (NEW.outcome='no_change_reviewed' AND NEW.coverage_gap<>'')
BEGIN
    SELECT RAISE(ABORT, 'weekly_monitoring_review_outcome_is_invalid');
END;

CREATE TRIGGER IF NOT EXISTS weekly_monitoring_review_versions_outcome_guard_insert
BEFORE INSERT ON weekly_monitoring_review_versions
WHEN (NEW.outcome='followup_required'
      AND (length(NEW.coverage_gap)<4 OR length(NEW.next_action)<4))
  OR (NEW.outcome='no_change_reviewed' AND NEW.coverage_gap<>'')
BEGIN
    SELECT RAISE(ABORT, 'weekly_monitoring_review_version_outcome_is_invalid');
END;

CREATE TRIGGER IF NOT EXISTS weekly_monitoring_review_versions_week_guard_insert
BEFORE INSERT ON weekly_monitoring_review_versions
WHEN EXISTS(
        SELECT 1 FROM weekly_monitoring_reviews
        WHERE review_id=NEW.review_id
     )
 AND NOT EXISTS(
        SELECT 1 FROM weekly_monitoring_reviews
        WHERE review_id=NEW.review_id AND week_start=NEW.week_start
     )
BEGIN
    SELECT RAISE(ABORT, 'weekly_monitoring_review_week_mismatch');
END;

CREATE TRIGGER IF NOT EXISTS weekly_monitoring_reviews_week_guard_insert
AFTER INSERT ON weekly_monitoring_reviews
WHEN EXISTS(
    SELECT 1 FROM weekly_monitoring_review_versions
    WHERE review_id=NEW.review_id AND week_start<>NEW.week_start
)
BEGIN
    SELECT RAISE(ABORT, 'weekly_monitoring_review_week_mismatch');
END;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(41);

COMMIT;
