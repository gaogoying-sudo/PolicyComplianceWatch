PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

UPDATE normative_document_versions
SET amendment_summary = '截至 2026-07-17，全国标准信息公共服务平台标记为强制性、现行，并明确将于 2026-08-01 由 GB/T 4706.1-2024 全部替代。'
WHERE version_id = 'cwstdv_cn_gb4706_2005';

INSERT OR IGNORE INTO schema_migrations(version) VALUES(39);

COMMIT;
