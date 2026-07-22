PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE normative_original_assets (
    asset_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES normative_documents(document_id),
    version_id TEXT NOT NULL REFERENCES normative_document_versions(version_id),
    asset_kind TEXT NOT NULL CHECK(asset_kind IN (
        'official_public_pdf',
        'official_public_page_snapshot',
        'official_platform_copy',
        'licensed_company_copy'
    )),
    title TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT '',
    source_url TEXT NOT NULL,
    media_type TEXT NOT NULL CHECK(media_type IN (
        'application/pdf',
        'text/plain; charset=utf-8'
    )),
    file_extension TEXT NOT NULL CHECK(file_extension IN ('.pdf','.txt')),
    availability_status TEXT NOT NULL CHECK(availability_status IN (
        'not_cached',
        'available',
        'source_review_required',
        'license_required',
        'failed'
    )),
    local_relative_path TEXT NOT NULL DEFAULT '',
    sha256 TEXT NOT NULL DEFAULT '' CHECK(sha256='' OR length(sha256)=64),
    byte_size INTEGER NOT NULL DEFAULT 0 CHECK(byte_size>=0),
    rights_note TEXT NOT NULL DEFAULT '',
    failure_reason_code TEXT NOT NULL DEFAULT '',
    retrieved_at TEXT,
    verified_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(document_id,version_id,asset_kind)
);

CREATE INDEX idx_normative_original_assets_version_status
ON normative_original_assets(version_id,availability_status);

CREATE TRIGGER normative_original_asset_scope_guard_insert
BEFORE INSERT ON normative_original_assets
WHEN NOT EXISTS(
    SELECT 1 FROM normative_document_versions version
    WHERE version.version_id=NEW.version_id
      AND version.document_id=NEW.document_id
)
BEGIN
    SELECT RAISE(ABORT, 'normative_original_asset_scope_mismatch');
END;

CREATE TRIGGER normative_original_asset_scope_guard_update
BEFORE UPDATE OF document_id,version_id ON normative_original_assets
WHEN NOT EXISTS(
    SELECT 1 FROM normative_document_versions version
    WHERE version.version_id=NEW.version_id
      AND version.document_id=NEW.document_id
)
BEGIN
    SELECT RAISE(ABORT, 'normative_original_asset_scope_mismatch');
END;

CREATE TRIGGER normative_original_asset_identity_no_update
BEFORE UPDATE OF asset_id,document_id,version_id,asset_kind,source_url
ON normative_original_assets
WHEN NEW.asset_id<>OLD.asset_id
  OR NEW.document_id<>OLD.document_id
  OR NEW.version_id<>OLD.version_id
  OR NEW.asset_kind<>OLD.asset_kind
  OR NEW.source_url<>OLD.source_url
BEGIN
    SELECT RAISE(ABORT, 'normative_original_asset_identity_is_immutable');
END;

CREATE TRIGGER normative_original_asset_no_replace_insert
BEFORE INSERT ON normative_original_assets
WHEN EXISTS(
    SELECT 1 FROM normative_original_assets existing
    WHERE existing.asset_id=NEW.asset_id
       OR (
           existing.document_id=NEW.document_id
           AND existing.version_id=NEW.version_id
           AND existing.asset_kind=NEW.asset_kind
       )
)
BEGIN
    SELECT RAISE(ABORT, 'normative_original_asset_replace_forbidden');
END;

INSERT INTO normative_original_assets(
    asset_id,document_id,version_id,asset_kind,title,language,source_url,
    media_type,file_extension,availability_status,rights_note,verified_at,
    created_at,updated_at
) VALUES
(
    'cworig_eu_lvd_2014_oj','cwstd_eu_lvd_2014_35','cwstdv_eu_lvd_2014_oj',
    'official_public_pdf','Directive 2014/35/EU Official Journal text','en',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/PDF/?uri=CELEX:32014L0035',
    'application/pdf','.pdf','not_cached',
    'EUR-Lex official public legal text; keep the official source link with the local owner-only copy.',
    '2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00'
),
(
    'cworig_eu_lvd_2026_05_30','cwstd_eu_lvd_2014_35','cwstdv_eu_lvd_2026_05_30',
    'official_public_pdf','Directive 2014/35/EU consolidated text at 2026-05-30','en',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/PDF/?uri=CELEX:02014L0035-20260530',
    'application/pdf','.pdf','not_cached',
    'EUR-Lex official consolidated text for documentation; it has no independent legal effect.',
    '2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00'
),
(
    'cworig_eu_emc_2014_oj','cwstd_eu_emc_2014_30','cwstdv_eu_emc_2014_oj',
    'official_public_pdf','Directive 2014/30/EU Official Journal text','en',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/PDF/?uri=CELEX:32014L0030',
    'application/pdf','.pdf','not_cached',
    'EUR-Lex official public legal text; keep the official source link with the local owner-only copy.',
    '2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00'
),
(
    'cworig_eu_emc_2026_05_30','cwstd_eu_emc_2014_30','cwstdv_eu_emc_2026_05_30',
    'official_public_pdf','Directive 2014/30/EU consolidated text at 2026-05-30','en',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/PDF/?uri=CELEX:02014L0030-20260530',
    'application/pdf','.pdf','not_cached',
    'EUR-Lex official consolidated text for documentation; it has no independent legal effect.',
    '2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00'
),
(
    'cworig_cnca_c07_2024_rule','cwstd_cn_cnca_c07_01_2024','cwstdv_cnca_c07_2024_rule',
    'official_public_pdf','CNCA-C07-01:2024 official implementation rule','zh-CN',
    'https://www.cnca.gov.cn/cms_files/filemanager/953091537/attach/20244/622c2806370142de8ddaa87d72bc0087.pdf?fileName=%E9%99%84%E4%BB%B63%EF%BC%9A%E5%BC%BA%E5%88%B6%E6%80%A7%E4%BA%A7%E5%93%81%E8%AE%A4%E8%AF%81%E5%AE%9E%E6%96%BD%E8%A7%84%E5%88%99+%E5%AE%B6%E7%94%A8%E5%92%8C%E7%B1%BB%E4%BC%BC%E7%94%A8%E9%80%94%E8%AE%BE%E5%A4%87%EF%BC%88CNCA-C07-01%EF%BC%9A2024%EF%BC%89.pdf',
    'application/pdf','.pdf','not_cached',
    'National Certification and Accreditation Administration official public attachment.',
    '2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00'
),
(
    'cworig_cnca_2024_29','cwstd_cn_cnca_2024_29','cwstdv_cnca_c07_2024_basis_update',
    'official_public_page_snapshot','CNCA 2024 No. 29 official announcement text','zh-CN',
    'https://www.cnca.gov.cn/zwxx/gg/2024/art/2025/art_0d9e9f299fd84490b5cf25f0343bf146.html',
    'text/plain; charset=utf-8','.txt','not_cached',
    'Owner-only readable text snapshot of the public official announcement; the source page remains authoritative.',
    '2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00'
),
(
    'cworig_cn_gb4706_2005','cwstd_cn_gb_4706_1','cwstdv_cn_gb4706_2005',
    'official_platform_copy','GB 4706.1-2005 official platform copy','zh-CN',
    'https://std.samr.gov.cn/gb/search/gbDetailedCNF?id=71F772D77C99D3A7E05397BE0A0AB82A',
    'application/pdf','.pdf','source_review_required',
    'The official platform exposes preview or download UI, but the stable download contract and reuse terms require review before caching.',
    '2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00'
),
(
    'cworig_cn_gbt4706_2024','cwstd_cn_gb_4706_1','cwstdv_cn_gbt4706_2024',
    'official_platform_copy','GB/T 4706.1-2024 official platform copy','zh-CN',
    'https://std.samr.gov.cn/gb/search/gbDetailedCNF?id=1E5A13A77FA1BC8DE06397BE0A0A87E8',
    'application/pdf','.pdf','source_review_required',
    'The official platform exposes preview or download UI, but the stable download contract and reuse terms require review before caching.',
    '2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00'
),
(
    'cworig_iec_60335_1_2020','cwstd_iec_60335_1','cwstdv_iec_60335_1_2020',
    'licensed_company_copy','IEC 60335-1:2020 licensed company copy','en',
    'https://webstore.iec.ch/en/publication/61880',
    'application/pdf','.pdf','license_required',
    'IEC sells the standard as a licensed publication. Link only a company-authorized copy; do not bypass purchase or redistribution controls.',
    '2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00'
),
(
    'cworig_iec_60335_1_2025_amd1','cwstd_iec_60335_1','cwstdv_iec_60335_1_2025_amd1',
    'licensed_company_copy','IEC 60335-1:2020+AMD1:2025 CSV licensed company copy','en',
    'https://webstore.iec.ch/en/publication/110266',
    'application/pdf','.pdf','license_required',
    'IEC sells the standard as a licensed publication. Link only a company-authorized copy; do not bypass purchase or redistribution controls.',
    '2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00'
);

INSERT OR IGNORE INTO schema_migrations(version) VALUES(45);

COMMIT;
