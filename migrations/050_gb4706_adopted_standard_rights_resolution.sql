PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE migration_050_gb4706_rights_guard (
    invalid_count INTEGER NOT NULL CHECK(invalid_count=0)
);

-- Both records were deliberately left at source_review_required until the
-- official full-text platform's access and reuse boundary had been checked.
-- Fail closed if either identity, status, or empty local-file state drifted.
INSERT INTO migration_050_gb4706_rights_guard(invalid_count)
SELECT 2 - COUNT(*)
FROM normative_original_assets
WHERE (
        (
            asset_id='cworig_cn_gb4706_2005'
            AND document_id='cwstd_cn_gb_4706_1'
            AND version_id='cwstdv_cn_gb4706_2005'
            AND source_url='https://std.samr.gov.cn/gb/search/gbDetailedCNF?id=71F772D77C99D3A7E05397BE0A0AB82A'
        )
        OR (
            asset_id='cworig_cn_gbt4706_2024'
            AND document_id='cwstd_cn_gb_4706_1'
            AND version_id='cwstdv_cn_gbt4706_2024'
            AND source_url='https://std.samr.gov.cn/gb/search/gbDetailedCNF?id=1E5A13A77FA1BC8DE06397BE0A0A87E8'
        )
      )
  AND asset_kind='official_platform_copy'
  AND media_type='application/pdf'
  AND file_extension='.pdf'
  AND availability_status='source_review_required'
  AND local_relative_path=''
  AND sha256=''
  AND byte_size=0
  AND rights_note='The official platform exposes preview or download UI, but the stable download contract and reuse terms require review before caching.'
  AND failure_reason_code=''
  AND retrieved_at IS NULL
  AND verified_at='2026-07-19T00:00:00+08:00';

UPDATE normative_original_assets
SET availability_status='license_required',
    rights_note='国家标准全文公开系统确认本标准为采标标准，并明确因版权保护不提供文本阅读服务。仅保留官方题录入口；本机使用前须取得公司授权副本，不得绕过版权限制下载、缓存、复制、翻译或传播。',
    verified_at='2026-07-26T14:15:00+08:00',
    updated_at='2026-07-26T14:15:00+08:00'
WHERE asset_id IN (
    'cworig_cn_gb4706_2005',
    'cworig_cn_gbt4706_2024'
);

INSERT INTO migration_050_gb4706_rights_guard(invalid_count)
SELECT COUNT(*)
FROM normative_original_assets
WHERE asset_id IN (
        'cworig_cn_gb4706_2005',
        'cworig_cn_gbt4706_2024'
      )
  AND (
      availability_status<>'license_required'
      OR local_relative_path<>''
      OR sha256<>''
      OR byte_size<>0
      OR failure_reason_code<>''
      OR retrieved_at IS NOT NULL
  );

DROP TABLE migration_050_gb4706_rights_guard;

INSERT OR IGNORE INTO schema_migrations(version) VALUES(50);

COMMIT;
