PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

-- Add the product-relevant Part 2 standards only after their official metadata
-- has been corroborated. Company copies are registered separately as private,
-- version-bound assets and do not replace official source evidence.
INSERT INTO normative_documents(
    document_id,document_type,identifier,title,short_title,jurisdiction,issuing_body,
    lifecycle_status,evidence_status,applicability_status,current_version_id,summary,
    official_url,verified_at,requires_professional_review,created_at,updated_at
) VALUES
(
    'cwstd_cn_gb_4706_52','standard','GB 4706.52 / GB/T 4706.52',
    '家用和类似用途电器的安全 第52部分：商用电炉灶、烤箱、灶和灶单元的特殊要求',
    'GB 4706.52 商用电炉灶和烤箱安全','CN',
    '国家市场监督管理总局、国家标准化管理委员会',
    'active','corroborated','unassessed',NULL,
    '商用电炉灶、烤箱、灶和灶单元的中国安全专用标准版本族。GB 4706.52-2008 在 2026-08-01 前实施；GB/T 4706.52-2024 自 2026-08-01 起全部替代。是否适用于具体机器仍需结合产品分类和结构边界确认。',
    'https://std.samr.gov.cn/gb/search/gbDetailed?id=1E5A13A77FB1BC8DE06397BE0A0A87E8',
    '2026-07-19T00:00:00+08:00',1,
    '2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00'
),
(
    'cwstd_iec_60335_2_36','standard','IEC 60335-2-36',
    'Household and similar electrical appliances - Safety - Part 2-36: Particular requirements for commercial electric cooking ranges, ovens, hobs and hob elements',
    'IEC 60335-2-36 commercial cooking appliance safety','INTERNATIONAL',
    'International Electrotechnical Commission',
    'active','corroborated','unassessed',NULL,
    '商用电炉灶、烤箱、灶和灶单元的 IEC 安全专用标准。2021 第 7.0 版需与相容的 IEC 60335-1 配合使用；IEC 已于 2026-05 发布 Corrigendum 1，公司现有 2021 副本不能被误当作已纳入勘误的最新文本。',
    'https://webstore.iec.ch/en/publication/67835',
    '2026-07-19T00:00:00+08:00',1,
    '2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00'
);

INSERT INTO normative_document_versions(
    version_id,document_id,version_label,edition,publication_date,effective_from,status,
    legal_effect,source_url,amendment_summary,evidence_status,retrieved_at,created_at
) VALUES
(
    'cwstdv_cn_gb4706_52_2008','cwstd_cn_gb_4706_52','GB 4706.52-2008',
    '2008','2008-12-30','2010-04-01','original','authentic',
    'https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D7C520D3A7E05397BE0A0AB82A',
    '全国标准信息公共服务平台标记为现行，并明确将由 GB/T 4706.52-2024 于 2026-08-01 全部替代。',
    'corroborated','2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00'
),
(
    'cwstdv_cn_gbt4706_52_2024','cwstd_cn_gb_4706_52','GB/T 4706.52-2024',
    '2024','2024-07-24','2026-08-01','current','authentic',
    'https://std.samr.gov.cn/gb/search/gbDetailed?id=1E5A13A77FB1BC8DE06397BE0A0A87E8',
    '推荐性国家标准，即将实施并全部替代 GB 4706.52-2008；等同采用 IEC 60335-2-36:2017。',
    'corroborated','2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00'
),
(
    'cwstdv_iec_60335_2_36_2021','cwstd_iec_60335_2_36','IEC 60335-2-36:2021',
    '7.0','2021-12-14','2021-12-14','original','informative',
    'https://webstore.iec.ch/en/publication/67835',
    '第 7.0 版；IEC 官方元数据说明其替代 2017 第 6.0 版，并与 IEC 60335-1:2020 配合使用。',
    'corroborated','2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00'
),
(
    'cwstdv_iec_60335_2_36_2026_cor1','cwstd_iec_60335_2_36','IEC 60335-2-36:2021/COR1:2026',
    '7.0 Corrigendum 1','2026-05-22','2026-05-22','current','informative',
    'https://webstore.iec.ch/en/publication/113458',
    'IEC 于 2026-05 发布 Corrigendum 1；官方主出版物页面现标记为 corrected version。公司 2021 PDF 尚未证明已纳入该勘误。',
    'corroborated','2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00'
);

UPDATE normative_documents
SET current_version_id='cwstdv_cn_gb4706_52_2008'
WHERE document_id='cwstd_cn_gb_4706_52';

UPDATE normative_documents
SET current_version_id='cwstdv_iec_60335_2_36_2026_cor1'
WHERE document_id='cwstd_iec_60335_2_36';

INSERT INTO normative_evidence_refs(
    evidence_id,document_id,version_id,clause_id,source_type,publisher,title,
    source_url,observed_at,evidence_status,note
) VALUES
(
    'cwevidence_gb4706_52_2008','cwstd_cn_gb_4706_52','cwstdv_cn_gb4706_52_2008',NULL,
    'official_guidance','全国标准信息公共服务平台','GB 4706.52-2008 官方标准信息',
    'https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D7C520D3A7E05397BE0A0AB82A',
    '2026-07-19T00:00:00+08:00','corroborated',
    '官方平台给出发布日期、实施日期、现行状态和全部替代关系。'
),
(
    'cwevidence_gbt4706_52_2024','cwstd_cn_gb_4706_52','cwstdv_cn_gbt4706_52_2024',NULL,
    'official_guidance','全国标准信息公共服务平台','GB/T 4706.52-2024 官方标准信息',
    'https://std.samr.gov.cn/gb/search/gbDetailed?id=1E5A13A77FB1BC8DE06397BE0A0A87E8',
    '2026-07-19T00:00:00+08:00','corroborated',
    '官方平台给出 2024-07-24 发布、2026-08-01 实施和全部替代 GB 4706.52-2008 的关系。'
),
(
    'cwevidence_iec60335_2_36_2021','cwstd_iec_60335_2_36','cwstdv_iec_60335_2_36_2021',NULL,
    'official_guidance','International Electrotechnical Commission','IEC 60335-2-36:2021 official publication metadata',
    'https://webstore.iec.ch/en/publication/67835',
    '2026-07-19T00:00:00+08:00','corroborated',
    'IEC 官方页面给出发布日期、版次、范围及与 Part 1 的配合要求；正文为受许可出版物。'
),
(
    'cwevidence_iec60335_2_36_cor1','cwstd_iec_60335_2_36','cwstdv_iec_60335_2_36_2026_cor1',NULL,
    'official_guidance','International Electrotechnical Commission','IEC 60335-2-36:2021/COR1:2026 official metadata',
    'https://webstore.iec.ch/en/publication/113458',
    '2026-07-19T00:00:00+08:00','corroborated',
    'IEC 官方页面给出 Corrigendum 1 的发布日期；未授权的正文不得缓存或再分发。'
);

INSERT INTO normative_document_aliases(
    alias_id,document_id,alias,normalized_alias,alias_type,language,
    evidence_status,source_url,created_at
) VALUES
('cwalias_gb4706_52_family','cwstd_cn_gb_4706_52','GB 4706.52','gb470652','standard_number','und','corroborated','https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D7C520D3A7E05397BE0A0AB82A','2026-07-19T00:00:00+08:00'),
('cwalias_gb4706_52_2008','cwstd_cn_gb_4706_52','GB 4706.52-2008','gb4706522008','standard_number','und','corroborated','https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D7C520D3A7E05397BE0A0AB82A','2026-07-19T00:00:00+08:00'),
('cwalias_gbt4706_52_2024','cwstd_cn_gb_4706_52','GB/T 4706.52-2024','gbt4706522024','standard_number','und','corroborated','https://std.samr.gov.cn/gb/search/gbDetailed?id=1E5A13A77FB1BC8DE06397BE0A0A87E8','2026-07-19T00:00:00+08:00'),
('cwalias_gb4706_52_zh','cwstd_cn_gb_4706_52','商用电炉灶安全','商用电炉灶安全','common_name','zh-CN','corroborated','https://std.samr.gov.cn/gb/search/gbDetailed?id=1E5A13A77FB1BC8DE06397BE0A0A87E8','2026-07-19T00:00:00+08:00'),
('cwalias_gb4706_52_cn','cwstd_cn_gb_4706_52','中国','中国','country','zh-CN','corroborated','https://std.samr.gov.cn/gb/search/gbDetailed?id=1E5A13A77FB1BC8DE06397BE0A0A87E8','2026-07-19T00:00:00+08:00'),
('cwalias_iec60335_2_36_family','cwstd_iec_60335_2_36','IEC 60335-2-36','iec60335236','standard_number','und','corroborated','https://webstore.iec.ch/en/publication/67835','2026-07-19T00:00:00+08:00'),
('cwalias_iec60335_2_36_2021','cwstd_iec_60335_2_36','IEC 60335-2-36:2021','iec603352362021','standard_number','und','corroborated','https://webstore.iec.ch/en/publication/67835','2026-07-19T00:00:00+08:00'),
('cwalias_iec60335_2_36_cor1','cwstd_iec_60335_2_36','IEC 60335-2-36:2021/COR1:2026','iec603352362021cor12026','standard_number','und','corroborated','https://webstore.iec.ch/en/publication/113458','2026-07-19T00:00:00+08:00'),
('cwalias_iec60335_2_36_en','cwstd_iec_60335_2_36','Commercial cooking appliance safety','commercialcookingappliancesafety','common_name','en','corroborated','https://webstore.iec.ch/en/publication/67835','2026-07-19T00:00:00+08:00'),
('cwalias_iec60335_2_36_zh','cwstd_iec_60335_2_36','商用电炉灶和烤箱安全','商用电炉灶和烤箱安全','language_variant','zh-CN','corroborated','https://webstore.iec.ch/en/publication/67835','2026-07-19T00:00:00+08:00');

INSERT INTO normative_original_assets(
    asset_id,document_id,version_id,asset_kind,title,language,source_url,
    media_type,file_extension,availability_status,rights_note,verified_at,
    created_at,updated_at
) VALUES
(
    'cworig_cn_gbt4706_2024_company','cwstd_cn_gb_4706_1','cwstdv_cn_gbt4706_2024',
    'licensed_company_copy','GB/T 4706.1-2024 公司受控副本','zh-CN',
    'https://std.samr.gov.cn/gb/search/gbDetailed?id=1E5A13A77FA1BC8DE06397BE0A0A87E8',
    'application/pdf','.pdf','license_required',
    '公司飞书中保存的内部副本；仅供本机 owner-only 使用，仍以全国标准信息公共服务平台的版本状态为准。',
    '2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00'
),
(
    'cworig_cn_gbt4706_52_2024_company','cwstd_cn_gb_4706_52','cwstdv_cn_gbt4706_52_2024',
    'licensed_company_copy','GB/T 4706.52-2024 公司受控副本','zh-CN',
    'https://std.samr.gov.cn/gb/search/gbDetailed?id=1E5A13A77FB1BC8DE06397BE0A0A87E8',
    'application/pdf','.pdf','license_required',
    '公司飞书中保存的内部副本；仅供本机 owner-only 使用，仍以全国标准信息公共服务平台的版本状态为准。',
    '2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00'
),
(
    'cworig_iec_60335_2_36_2021_company','cwstd_iec_60335_2_36','cwstdv_iec_60335_2_36_2021',
    'licensed_company_copy','IEC 60335-2-36:2021 公司许可副本（未证明包含 2026 勘误）','en',
    'https://webstore.iec.ch/en/publication/67835',
    'application/pdf','.pdf','license_required',
    '文件带许可与 uncontrolled copy 标识；只允许在 owner-only 本机库内阅读，不得对外导出或再分发，且不能替代 2026 Corrigendum 1。',
    '2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00'
),
(
    'cworig_iec_60335_2_36_2026_cor1','cwstd_iec_60335_2_36','cwstdv_iec_60335_2_36_2026_cor1',
    'licensed_company_copy','IEC 60335-2-36:2021/COR1:2026 授权副本','en',
    'https://webstore.iec.ch/en/publication/113458',
    'application/pdf','.pdf','license_required',
    '尚未在公司资料中核验到已纳入 Corrigendum 1 的授权副本；不得用 2021 文件冒充该版本。',
    '2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00','2026-07-19T00:00:00+08:00'
);

INSERT OR IGNORE INTO schema_migrations(version) VALUES(46);

COMMIT;
