PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT (datetime('now'))
);
INSERT OR IGNORE INTO schema_migrations(version) VALUES(1);

CREATE TABLE IF NOT EXISTS connector_registry (
    connector_id TEXT PRIMARY KEY,
    connector_type TEXT NOT NULL,
    label TEXT NOT NULL,
    status TEXT NOT NULL,
    coverage_status TEXT NOT NULL DEFAULT 'unknown',
    item_count INTEGER NOT NULL DEFAULT 0,
    latest_item_at TEXT NOT NULL DEFAULT '',
    checkpoint_json TEXT NOT NULL DEFAULT '{}',
    detail_json TEXT NOT NULL DEFAULT '{}',
    checked_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ingest_runs (
    run_id TEXT PRIMARY KEY,
    mode TEXT NOT NULL,
    started_at TEXT NOT NULL,
    completed_at TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    receipt_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS sync_checkpoints (
    connector_id TEXT PRIMARY KEY,
    checkpoint_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL,
    FOREIGN KEY(connector_id) REFERENCES connector_registry(connector_id)
);

CREATE TABLE IF NOT EXISTS source_refs (
    source_ref_id TEXT PRIMARY KEY,
    source_system TEXT NOT NULL,
    source_id TEXT NOT NULL,
    source_type TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    path_or_url TEXT NOT NULL DEFAULT '',
    modified_at TEXT NOT NULL DEFAULT '',
    content_hash TEXT NOT NULL DEFAULT '',
    access_scope TEXT NOT NULL DEFAULT 'private',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    evidence_locator_json TEXT NOT NULL DEFAULT '{}',
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    UNIQUE(source_system, source_id)
);

CREATE TABLE IF NOT EXISTS evidence_refs (
    evidence_id TEXT PRIMARY KEY,
    source_ref_id TEXT NOT NULL,
    locator_json TEXT NOT NULL DEFAULT '{}',
    excerpt TEXT NOT NULL DEFAULT '',
    content_hash TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY(source_ref_id) REFERENCES source_refs(source_ref_id)
);

CREATE TABLE IF NOT EXISTS source_candidates (
    candidate_id TEXT PRIMARY KEY,
    source_name TEXT NOT NULL,
    url TEXT NOT NULL,
    canonical_url TEXT NOT NULL UNIQUE,
    domain TEXT NOT NULL,
    country_or_region TEXT NOT NULL DEFAULT 'unknown',
    business_domain TEXT NOT NULL DEFAULT 'safety_emc',
    source_type TEXT NOT NULL DEFAULT 'web_page',
    official_status TEXT NOT NULL DEFAULT 'unknown',
    related_products_json TEXT NOT NULL DEFAULT '[]',
    related_markets_json TEXT NOT NULL DEFAULT '[]',
    related_standards_json TEXT NOT NULL DEFAULT '[]',
    historical_reference_count INTEGER NOT NULL DEFAULT 0,
    fetch_strategy TEXT NOT NULL DEFAULT 'http',
    suggested_frequency TEXT NOT NULL DEFAULT 'weekly',
    confidence REAL NOT NULL DEFAULT 0,
    approval_state TEXT NOT NULL DEFAULT 'candidate',
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS candidate_evidence (
    candidate_id TEXT NOT NULL,
    evidence_id TEXT NOT NULL,
    PRIMARY KEY(candidate_id, evidence_id),
    FOREIGN KEY(candidate_id) REFERENCES source_candidates(candidate_id),
    FOREIGN KEY(evidence_id) REFERENCES evidence_refs(evidence_id)
);

CREATE TABLE IF NOT EXISTS source_entities (
    source_id TEXT PRIMARY KEY,
    candidate_id TEXT,
    name TEXT NOT NULL,
    short_name TEXT NOT NULL DEFAULT '',
    source_type TEXT NOT NULL DEFAULT 'regulator',
    country TEXT NOT NULL DEFAULT 'unknown',
    official_domain TEXT NOT NULL,
    official_status TEXT NOT NULL,
    professional_domain TEXT NOT NULL DEFAULT 'safety_emc',
    owner TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active_test',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(candidate_id) REFERENCES source_candidates(candidate_id)
);

CREATE TABLE IF NOT EXISTS source_entity_versions (
    version_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    version_no INTEGER NOT NULL,
    payload_json TEXT NOT NULL,
    changed_by TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE(source_id, version_no),
    FOREIGN KEY(source_id) REFERENCES source_entities(source_id)
);

CREATE TABLE IF NOT EXISTS monitor_targets (
    target_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    canonical_url TEXT NOT NULL UNIQUE,
    monitoring_intent TEXT NOT NULL,
    topics_json TEXT NOT NULL DEFAULT '[]',
    standards_json TEXT NOT NULL DEFAULT '[]',
    products_json TEXT NOT NULL DEFAULT '[]',
    markets_json TEXT NOT NULL DEFAULT '[]',
    change_types_json TEXT NOT NULL DEFAULT '[]',
    exclusions_json TEXT NOT NULL DEFAULT '[]',
    frequency TEXT NOT NULL DEFAULT 'weekly',
    fetch_strategy TEXT NOT NULL DEFAULT 'http',
    timeout_seconds INTEGER NOT NULL DEFAULT 20,
    retry_count INTEGER NOT NULL DEFAULT 2,
    status TEXT NOT NULL DEFAULT 'active_test',
    current_version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(source_id) REFERENCES source_entities(source_id)
);

CREATE TABLE IF NOT EXISTS monitor_target_versions (
    version_id TEXT PRIMARY KEY,
    target_id TEXT NOT NULL,
    version_no INTEGER NOT NULL,
    payload_json TEXT NOT NULL,
    changed_by TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE(target_id, version_no),
    FOREIGN KEY(target_id) REFERENCES monitor_targets(target_id)
);

CREATE TABLE IF NOT EXISTS fetch_runs (
    fetch_run_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    target_id TEXT NOT NULL,
    started_at TEXT NOT NULL,
    completed_at TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    http_status INTEGER,
    response_bytes INTEGER NOT NULL DEFAULT 0,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    error_code TEXT NOT NULL DEFAULT '',
    etag TEXT NOT NULL DEFAULT '',
    last_modified TEXT NOT NULL DEFAULT '',
    snapshot_id TEXT,
    FOREIGN KEY(target_id) REFERENCES monitor_targets(target_id)
);

CREATE TABLE IF NOT EXISTS snapshots (
    snapshot_id TEXT PRIMARY KEY,
    target_id TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    raw_path TEXT NOT NULL,
    normalized_path TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    fetched_at TEXT NOT NULL,
    parser_version TEXT NOT NULL,
    is_last_good INTEGER NOT NULL DEFAULT 0,
    source_kind TEXT NOT NULL DEFAULT 'live_fetch',
    http_status INTEGER,
    etag TEXT NOT NULL DEFAULT '',
    last_modified TEXT NOT NULL DEFAULT '',
    attachments_json TEXT NOT NULL DEFAULT '[]',
    simulation INTEGER NOT NULL DEFAULT 0,
    UNIQUE(target_id, content_hash, simulation),
    FOREIGN KEY(target_id) REFERENCES monitor_targets(target_id)
);

CREATE INDEX IF NOT EXISTS idx_snapshots_target_time ON snapshots(target_id, fetched_at DESC);

CREATE TABLE IF NOT EXISTS change_events (
    event_id TEXT PRIMARY KEY,
    event_key TEXT NOT NULL UNIQUE,
    target_id TEXT NOT NULL,
    old_snapshot_id TEXT NOT NULL,
    new_snapshot_id TEXT NOT NULL,
    change_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    summary TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending_review',
    simulation INTEGER NOT NULL DEFAULT 0,
    notified INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY(target_id) REFERENCES monitor_targets(target_id),
    FOREIGN KEY(old_snapshot_id) REFERENCES snapshots(snapshot_id),
    FOREIGN KEY(new_snapshot_id) REFERENCES snapshots(snapshot_id)
);

CREATE TABLE IF NOT EXISTS change_fragments (
    fragment_id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL,
    fragment_order INTEGER NOT NULL,
    operation TEXT NOT NULL,
    before_text TEXT NOT NULL DEFAULT '',
    after_text TEXT NOT NULL DEFAULT '',
    noise_filtered INTEGER NOT NULL DEFAULT 0,
    reason TEXT NOT NULL DEFAULT '',
    FOREIGN KEY(event_id) REFERENCES change_events(event_id)
);

CREATE TABLE IF NOT EXISTS ai_interpretation_versions (
    interpretation_id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL,
    version_no INTEGER NOT NULL,
    analysis_kind TEXT NOT NULL,
    model_name TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    facts_json TEXT NOT NULL,
    potential_impact_json TEXT NOT NULL,
    uncertainties_json TEXT NOT NULL,
    human_review_json TEXT NOT NULL,
    confidence REAL NOT NULL DEFAULT 0,
    output_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(event_id, version_no),
    FOREIGN KEY(event_id) REFERENCES change_events(event_id)
);

CREATE TABLE IF NOT EXISTS event_reviews (
    review_id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL,
    status TEXT NOT NULL,
    reviewer TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY(event_id) REFERENCES change_events(event_id)
);

CREATE TABLE IF NOT EXISTS notifications (
    notification_id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL,
    channel TEXT NOT NULL,
    target_label TEXT NOT NULL DEFAULT 'local_preview',
    content_hash TEXT NOT NULL,
    status TEXT NOT NULL,
    preview_path TEXT NOT NULL,
    created_at TEXT NOT NULL,
    sent_at TEXT NOT NULL DEFAULT '',
    failure_reason TEXT NOT NULL DEFAULT '',
    receipt_json TEXT NOT NULL DEFAULT '{}',
    UNIQUE(event_id, channel, content_hash),
    FOREIGN KEY(event_id) REFERENCES change_events(event_id)
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL UNIQUE,
    event_type TEXT NOT NULL,
    actor TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    before_json TEXT NOT NULL DEFAULT '{}',
    after_json TEXT NOT NULL DEFAULT '{}',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_candidates_state ON source_candidates(approval_state, official_status, confidence DESC);
CREATE INDEX IF NOT EXISTS idx_changes_status ON change_events(status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_target ON audit_log(target_type, target_id, created_at DESC);
