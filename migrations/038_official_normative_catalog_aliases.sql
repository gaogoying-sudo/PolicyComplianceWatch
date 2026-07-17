PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE normative_document_aliases (
    alias_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL
        REFERENCES normative_documents(document_id) ON DELETE CASCADE,
    alias TEXT NOT NULL CHECK(length(alias) BETWEEN 1 AND 200),
    normalized_alias TEXT NOT NULL CHECK(length(normalized_alias) BETWEEN 1 AND 200),
    alias_type TEXT NOT NULL CHECK(alias_type IN (
        'identifier','abbreviation','common_name','country','market',
        'certification','standard_number','language_variant'
    )),
    language TEXT NOT NULL DEFAULT 'und' CHECK(length(language) BETWEEN 2 AND 20),
    evidence_status TEXT NOT NULL CHECK(evidence_status IN (
        'candidate','corroborated','confirmed','superseded','rejected'
    )),
    source_url TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(document_id,normalized_alias)
);

CREATE INDEX idx_normative_document_aliases_lookup
ON normative_document_aliases(normalized_alias,document_id);

INSERT INTO normative_documents(
    document_id,document_type,identifier,title,short_title,jurisdiction,issuing_body,
    lifecycle_status,evidence_status,applicability_status,current_version_id,summary,
    official_url,verified_at,requires_professional_review,created_at,updated_at
) VALUES
(
    'cwstd_eu_emc_2014_30','regulation','2014/30/EU',
    'Directive 2014/30/EU on electromagnetic compatibility',
    'EU Electromagnetic Compatibility Directive','EU',
    'European Parliament and Council of the European Union',
    'active','corroborated','unassessed','cwstdv_eu_emc_2026_05_30',
    '欧盟电磁兼容指令的官方法规对象。这里只确认法规、版本和官方来源，不代表任何具体产品已经确认适用，也不替代协调标准版本核对。',
    'https://eur-lex.europa.eu/eli/dir/2014/30/oj/eng',
    '2026-07-17T00:00:00+08:00',1,
    '2026-07-17T00:00:00+08:00','2026-07-17T00:00:00+08:00'
),
(
    'cwstd_iec_60335_1','standard','IEC 60335-1',
    'Household and similar electrical appliances - Safety - Part 1: General requirements',
    'IEC 60335-1 household appliance safety','INTERNATIONAL',
    'International Electrotechnical Commission',
    'active','corroborated','unassessed','cwstdv_iec_60335_1_2025_amd1',
    'IEC 家用和类似用途电器安全通用要求的官方元数据对象。标准正文受版权保护，系统只保存编号、版本、公开摘要和官方回链；具体产品还必须结合相应 Part 2 和目标市场要求复核。',
    'https://webstore.iec.ch/en/publication/61880',
    '2026-07-17T00:00:00+08:00',1,
    '2026-07-17T00:00:00+08:00','2026-07-17T00:00:00+08:00'
),
(
    'cwstd_cn_cnca_c07_01_2024','guidance','CNCA-C07-01:2024',
    '强制性产品认证实施规则 家用和类似用途设备',
    '家用和类似用途设备 CCC 实施规则','CN',
    '国家认证认可监督管理委员会',
    'active','corroborated','unassessed','cwstdv_cnca_c07_2024_basis_update',
    '中国家用和类似用途设备强制性产品认证实施规则及其依据标准换版公告。目录归属、产品界定、评价方式和具体型号适用性仍需责任人按当前官方目录与规则确认。',
    'https://www.cnca.gov.cn/zwxx/gg/2024/art/2024/art_0c6e57c2bb6646f4991061b278496032.html',
    '2026-07-17T00:00:00+08:00',1,
    '2026-07-17T00:00:00+08:00','2026-07-17T00:00:00+08:00'
),
(
    'cwstd_cn_gb_4706_1','standard','GB 4706.1 / GB/T 4706.1',
    '家用和类似用途电器的安全 第1部分：通用要求',
    'GB 4706.1 家用电器安全通用要求','CN',
    '国家市场监督管理总局、国家标准化管理委员会',
    'active','corroborated','unassessed','cwstdv_cn_gb4706_2005',
    '中国家用和类似用途电器安全通用要求的版本族。GB 4706.1-2005 在 2026-08-01 前实施；GB/T 4706.1-2024 已发布并自 2026-08-01 起实施。系统按查询日期解析当前版本，不据此判断具体产品或 CCC 类别适用性。',
    'https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D77C99D3A7E05397BE0A0AB82A',
    '2026-07-17T00:00:00+08:00',1,
    '2026-07-17T00:00:00+08:00','2026-07-17T00:00:00+08:00'
);

INSERT INTO normative_document_versions(
    version_id,document_id,version_label,edition,publication_date,effective_from,status,
    legal_effect,source_url,amendment_summary,evidence_status,retrieved_at,created_at
) VALUES
(
    'cwstdv_eu_emc_2014_oj','cwstd_eu_emc_2014_30','Official Journal text · 2014',
    'OJ L 96/79','2014-03-29','2016-04-20','original','authentic',
    'https://eur-lex.europa.eu/eli/dir/2014/30/oj/eng',
    '2014 年正式公报文本；EUR-Lex 显示该法案仍有效，但已经过后续修订。',
    'corroborated','2026-07-17T00:00:00+08:00','2026-07-17T00:00:00+08:00'
),
(
    'cwstdv_eu_emc_2026_05_30','cwstd_eu_emc_2014_30',
    'Consolidated text · 2026-05-30','002.001','2026-05-30','2026-05-30',
    'current','documentation_only',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0030-20260530',
    'EUR-Lex 当前合并文本纳入 Regulation (EU) 2018/1139 与 Directive (EU) 2024/2749；合并文本仅作查阅，正式法律依据仍需回到 Official Journal。',
    'corroborated','2026-07-17T00:00:00+08:00','2026-07-17T00:00:00+08:00'
),
(
    'cwstdv_iec_60335_1_2020','cwstd_iec_60335_1','IEC 60335-1:2020',
    '6.0','2020-09-02','2020-09-02','original','informative',
    'https://webstore.iec.ch/en/publication/61880',
    '第六版；IEC 官方页面说明本 Part 1 需与基于同一版次的相应 Part 2 配合使用。',
    'corroborated','2026-07-17T00:00:00+08:00','2026-07-17T00:00:00+08:00'
),
(
    'cwstdv_iec_60335_1_2025_amd1','cwstd_iec_60335_1',
    'IEC 60335-1:2020+AMD1:2025 CSV','6.1','2025-10-31','2025-10-31',
    'current','informative','https://webstore.iec.ch/en/publication/110266',
    'IEC 官方页面当前提供已并入 Amendment 1:2025 的合并版本；本索引不复制标准正文。',
    'corroborated','2026-07-17T00:00:00+08:00','2026-07-17T00:00:00+08:00'
),
(
    'cwstdv_cnca_c07_2024_rule','cwstd_cn_cnca_c07_01_2024',
    'CNCA-C07-01:2024 · 2024-07-01 实施','2024','2024-04-08','2024-07-01',
    'original','authentic',
    'https://www.cnca.gov.cn/cms_files/filemanager/953091537/attach/20244/622c2806370142de8ddaa87d72bc0087.pdf?fileName=%E9%99%84%E4%BB%B63%EF%BC%9A%E5%BC%BA%E5%88%B6%E6%80%A7%E4%BA%A7%E5%93%81%E8%AE%A4%E8%AF%81%E5%AE%9E%E6%96%BD%E8%A7%84%E5%88%99++%E5%AE%B6%E7%94%A8%E5%92%8C%E7%B1%BB%E4%BC%BC%E7%94%A8%E9%80%94%E8%AE%BE%E5%A4%87%EF%BC%88CNCA-C07-01%EF%BC%9A2024%EF%BC%89.pdf',
    '国家认监委 2024 年第 7 号公告发布的家用和类似用途设备实施规则，自 2024-07-01 实施，旧版规则同时废止。',
    'corroborated','2026-07-17T00:00:00+08:00','2026-07-17T00:00:00+08:00'
),
(
    'cwstdv_cnca_c07_2024_basis_update','cwstd_cn_cnca_c07_01_2024',
    '认证依据标准清单换版 · 2024-12-31','2024年第29号公告',
    '2024-12-31','2024-12-31','current','authentic',
    'https://www.cnca.gov.cn/zwxx/gg/2024/art/2025/art_0d9e9f299fd84490b5cf25f0343bf146.html',
    '公告修订该规则的认证依据标准清单，并明确 GB/T 4706.1-2024 及配套新版标准于 2026-08-01 实施。',
    'corroborated','2026-07-17T00:00:00+08:00','2026-07-17T00:00:00+08:00'
),
(
    'cwstdv_cn_gb4706_2005','cwstd_cn_gb_4706_1','GB 4706.1-2005',
    '2005','2005-08-26','2006-08-01','original','authentic',
    'https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D77C99D3A7E05397BE0A0AB82A',
    '全国标准信息公共服务平台当前标记为强制性、现行，并明确将由 GB/T 4706.1-2024 全部替代。',
    'corroborated','2026-07-17T00:00:00+08:00','2026-07-17T00:00:00+08:00'
),
(
    'cwstdv_cn_gbt4706_2024','cwstd_cn_gb_4706_1','GB/T 4706.1-2024',
    '2024','2024-07-24','2026-08-01','current','authentic',
    'https://std.samr.gov.cn/gb/search/gbDetailed?id=1E5A13A77FA1BC8DE06397BE0A0A87E8',
    '全国标准信息公共服务平台标记为已发布、即将实施；2026-08-01 起全部替代 GB 4706.1-2005。',
    'corroborated','2026-07-17T00:00:00+08:00','2026-07-17T00:00:00+08:00'
);

INSERT INTO normative_evidence_refs(
    evidence_id,document_id,version_id,clause_id,source_type,publisher,title,
    source_url,observed_at,evidence_status,note
) VALUES
(
    'cwevidence_emc_original','cwstd_eu_emc_2014_30','cwstdv_eu_emc_2014_oj',NULL,
    'official_legal_text','EUR-Lex','Directive 2014/30/EU · Official Journal text',
    'https://eur-lex.europa.eu/eli/dir/2014/30/oj/eng',
    '2026-07-17T00:00:00+08:00','corroborated',
    '正式法律文本；产品范围与协调标准仍需按项目复核。'
),
(
    'cwevidence_emc_current','cwstd_eu_emc_2014_30','cwstdv_eu_emc_2026_05_30',NULL,
    'official_consolidated_text','EUR-Lex','Directive 2014/30/EU · consolidated text 2026-05-30',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0030-20260530',
    '2026-07-17T00:00:00+08:00','corroborated',
    '当前合并查阅版本本身不产生法律效力。'
),
(
    'cwevidence_iec_60335_1','cwstd_iec_60335_1','cwstdv_iec_60335_1_2025_amd1',NULL,
    'official_guidance','International Electrotechnical Commission',
    'IEC 60335-1 official publication metadata',
    'https://webstore.iec.ch/en/publication/110266',
    '2026-07-17T00:00:00+08:00','corroborated',
    '只保留 IEC 官方公开元数据和回链，不复制受版权保护的标准正文。'
),
(
    'cwevidence_cnca_c07_announcement','cwstd_cn_cnca_c07_01_2024','cwstdv_cnca_c07_2024_rule',NULL,
    'official_guidance','国家认证认可监督管理委员会','国家认监委 2024 年第 7 号公告',
    'https://www.cnca.gov.cn/zwxx/gg/2024/art/2024/art_0c6e57c2bb6646f4991061b278496032.html',
    '2026-07-17T00:00:00+08:00','corroborated',
    '官方公告给出规则实施日期与旧版废止关系。'
),
(
    'cwevidence_cnca_c07_rule','cwstd_cn_cnca_c07_01_2024','cwstdv_cnca_c07_2024_rule',NULL,
    'official_guidance','国家认证认可监督管理委员会','CNCA-C07-01:2024 官方规则附件',
    'https://www.cnca.gov.cn/cms_files/filemanager/953091537/attach/20244/622c2806370142de8ddaa87d72bc0087.pdf?fileName=%E9%99%84%E4%BB%B63%EF%BC%9A%E5%BC%BA%E5%88%B6%E6%80%A7%E4%BA%A7%E5%93%81%E8%AE%A4%E8%AF%81%E5%AE%9E%E6%96%BD%E8%A7%84%E5%88%99++%E5%AE%B6%E7%94%A8%E5%92%8C%E7%B1%BB%E4%BC%BC%E7%94%A8%E9%80%94%E8%AE%BE%E5%A4%87%EF%BC%88CNCA-C07-01%EF%BC%9A2024%EF%BC%89.pdf',
    '2026-07-17T00:00:00+08:00','corroborated',
    '官方规则原件；具体产品目录归属仍需人工确认。'
),
(
    'cwevidence_cnca_c07_basis_update','cwstd_cn_cnca_c07_01_2024','cwstdv_cnca_c07_2024_basis_update',NULL,
    'official_guidance','国家认证认可监督管理委员会','家用和类似用途设备认证依据标准换版公告',
    'https://www.cnca.gov.cn/zwxx/gg/2024/art/2025/art_0d9e9f299fd84490b5cf25f0343bf146.html',
    '2026-07-17T00:00:00+08:00','corroborated',
    '官方公告明确新版 GB/T 4706 系列的实施日期与换版要求。'
),
(
    'cwevidence_gb4706_2005','cwstd_cn_gb_4706_1','cwstdv_cn_gb4706_2005',NULL,
    'official_guidance','全国标准信息公共服务平台','GB 4706.1-2005 官方标准信息',
    'https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D77C99D3A7E05397BE0A0AB82A',
    '2026-07-17T00:00:00+08:00','corroborated',
    '截至 2026-07-17，官方平台标记为现行，并给出 2026-08-01 的全部替代关系。'
),
(
    'cwevidence_gbt4706_2024','cwstd_cn_gb_4706_1','cwstdv_cn_gbt4706_2024',NULL,
    'official_guidance','全国标准信息公共服务平台','GB/T 4706.1-2024 官方标准信息',
    'https://std.samr.gov.cn/gb/search/gbDetailed?id=1E5A13A77FA1BC8DE06397BE0A0A87E8',
    '2026-07-17T00:00:00+08:00','corroborated',
    '官方平台给出发布日期、2026-08-01 实施日期和全部替代关系。'
);

INSERT INTO normative_document_aliases(
    alias_id,document_id,alias,normalized_alias,alias_type,language,
    evidence_status,source_url,created_at
) VALUES
('cwalias_lvd_identifier','cwstd_eu_lvd_2014_35','2014/35/EU','201435eu','identifier','und','corroborated','https://eur-lex.europa.eu/eli/dir/2014/35/oj/eng','2026-07-17T00:00:00+08:00'),
('cwalias_lvd_abbreviation','cwstd_eu_lvd_2014_35','LVD','lvd','abbreviation','en','corroborated','https://eur-lex.europa.eu/eli/dir/2014/35/oj/eng','2026-07-17T00:00:00+08:00'),
('cwalias_lvd_en','cwstd_eu_lvd_2014_35','Low Voltage Directive','lowvoltagedirective','common_name','en','corroborated','https://eur-lex.europa.eu/eli/dir/2014/35/oj/eng','2026-07-17T00:00:00+08:00'),
('cwalias_lvd_eu_en','cwstd_eu_lvd_2014_35','EU Low Voltage Directive','eulowvoltagedirective','common_name','en','corroborated','https://eur-lex.europa.eu/eli/dir/2014/35/oj/eng','2026-07-17T00:00:00+08:00'),
('cwalias_lvd_zh','cwstd_eu_lvd_2014_35','低电压指令','低电压指令','language_variant','zh-CN','corroborated','https://eur-lex.europa.eu/eli/dir/2014/35/oj/eng','2026-07-17T00:00:00+08:00'),
('cwalias_lvd_eu_zh','cwstd_eu_lvd_2014_35','欧盟低电压指令','欧盟低电压指令','language_variant','zh-CN','corroborated','https://eur-lex.europa.eu/eli/dir/2014/35/oj/eng','2026-07-17T00:00:00+08:00'),
('cwalias_lvd_ce','cwstd_eu_lvd_2014_35','CE LVD','celvd','certification','en','corroborated','https://eur-lex.europa.eu/eli/dir/2014/35/oj/eng','2026-07-17T00:00:00+08:00'),
('cwalias_lvd_eu','cwstd_eu_lvd_2014_35','EU','eu','market','und','corroborated','https://eur-lex.europa.eu/eli/dir/2014/35/oj/eng','2026-07-17T00:00:00+08:00'),
('cwalias_lvd_market_zh','cwstd_eu_lvd_2014_35','欧盟','欧盟','market','zh-CN','corroborated','https://eur-lex.europa.eu/eli/dir/2014/35/oj/eng','2026-07-17T00:00:00+08:00'),

('cwalias_emc_identifier','cwstd_eu_emc_2014_30','2014/30/EU','201430eu','identifier','und','corroborated','https://eur-lex.europa.eu/eli/dir/2014/30/oj/eng','2026-07-17T00:00:00+08:00'),
('cwalias_emc_abbreviation','cwstd_eu_emc_2014_30','EMC','emc','abbreviation','en','corroborated','https://eur-lex.europa.eu/eli/dir/2014/30/oj/eng','2026-07-17T00:00:00+08:00'),
('cwalias_emc_en','cwstd_eu_emc_2014_30','Electromagnetic Compatibility Directive','electromagneticcompatibilitydirective','common_name','en','corroborated','https://eur-lex.europa.eu/eli/dir/2014/30/oj/eng','2026-07-17T00:00:00+08:00'),
('cwalias_emc_eu_en','cwstd_eu_emc_2014_30','EU EMC Directive','euemcdirective','common_name','en','corroborated','https://eur-lex.europa.eu/eli/dir/2014/30/oj/eng','2026-07-17T00:00:00+08:00'),
('cwalias_emc_zh','cwstd_eu_emc_2014_30','电磁兼容指令','电磁兼容指令','language_variant','zh-CN','corroborated','https://eur-lex.europa.eu/eli/dir/2014/30/oj/eng','2026-07-17T00:00:00+08:00'),
('cwalias_emc_eu_zh','cwstd_eu_emc_2014_30','欧盟电磁兼容指令','欧盟电磁兼容指令','language_variant','zh-CN','corroborated','https://eur-lex.europa.eu/eli/dir/2014/30/oj/eng','2026-07-17T00:00:00+08:00'),
('cwalias_emc_ce','cwstd_eu_emc_2014_30','CE EMC','ceemc','certification','en','corroborated','https://eur-lex.europa.eu/eli/dir/2014/30/oj/eng','2026-07-17T00:00:00+08:00'),
('cwalias_emc_eu','cwstd_eu_emc_2014_30','EU','eu','market','und','corroborated','https://eur-lex.europa.eu/eli/dir/2014/30/oj/eng','2026-07-17T00:00:00+08:00'),
('cwalias_emc_market_zh','cwstd_eu_emc_2014_30','欧盟','欧盟','market','zh-CN','corroborated','https://eur-lex.europa.eu/eli/dir/2014/30/oj/eng','2026-07-17T00:00:00+08:00'),

('cwalias_iec60335_identifier','cwstd_iec_60335_1','IEC 60335-1','iec603351','standard_number','und','corroborated','https://webstore.iec.ch/en/publication/61880','2026-07-17T00:00:00+08:00'),
('cwalias_iec60335_2020','cwstd_iec_60335_1','IEC 60335-1:2020','iec6033512020','standard_number','und','corroborated','https://webstore.iec.ch/en/publication/61880','2026-07-17T00:00:00+08:00'),
('cwalias_iec60335_2025','cwstd_iec_60335_1','IEC 60335-1:2020+AMD1:2025','iec6033512020amd12025','standard_number','und','corroborated','https://webstore.iec.ch/en/publication/110266','2026-07-17T00:00:00+08:00'),
('cwalias_iec60335_en','cwstd_iec_60335_1','Household appliance safety','householdappliancesafety','common_name','en','corroborated','https://webstore.iec.ch/en/publication/61880','2026-07-17T00:00:00+08:00'),
('cwalias_iec60335_zh','cwstd_iec_60335_1','家用和类似用途电器安全','家用和类似用途电器安全','language_variant','zh-CN','corroborated','https://webstore.iec.ch/en/publication/61880','2026-07-17T00:00:00+08:00'),
('cwalias_iec60335_short_zh','cwstd_iec_60335_1','家电安全','家电安全','common_name','zh-CN','corroborated','https://webstore.iec.ch/en/publication/61880','2026-07-17T00:00:00+08:00'),

('cwalias_cnca_identifier','cwstd_cn_cnca_c07_01_2024','CNCA-C07-01:2024','cncac07012024','identifier','und','corroborated','https://www.cnca.gov.cn/zwxx/gg/2024/art/2024/art_0c6e57c2bb6646f4991061b278496032.html','2026-07-17T00:00:00+08:00'),
('cwalias_cnca_ccc','cwstd_cn_cnca_c07_01_2024','CCC','ccc','abbreviation','en','corroborated','https://www.cnca.gov.cn/hlwfw/ywzl/qzxcprz/index.html','2026-07-17T00:00:00+08:00'),
('cwalias_cnca_3c','cwstd_cn_cnca_c07_01_2024','3C','3c','abbreviation','und','corroborated','https://www.cnca.gov.cn/hlwfw/ywzl/qzxcprz/index.html','2026-07-17T00:00:00+08:00'),
('cwalias_cnca_zh','cwstd_cn_cnca_c07_01_2024','中国强制性产品认证','中国强制性产品认证','certification','zh-CN','corroborated','https://www.cnca.gov.cn/hlwfw/ywzl/qzxcprz/index.html','2026-07-17T00:00:00+08:00'),
('cwalias_cnca_en','cwstd_cn_cnca_c07_01_2024','China Compulsory Certification','chinacompulsorycertification','certification','en','corroborated','https://www.cnca.gov.cn/hlwfw/ywzl/qzxcprz/index.html','2026-07-17T00:00:00+08:00'),
('cwalias_cnca_appliance_zh','cwstd_cn_cnca_c07_01_2024','家用和类似用途设备 CCC','家用和类似用途设备ccc','common_name','zh-CN','corroborated','https://www.cnca.gov.cn/zwxx/gg/2024/art/2024/art_0c6e57c2bb6646f4991061b278496032.html','2026-07-17T00:00:00+08:00'),
('cwalias_cnca_appliance_short','cwstd_cn_cnca_c07_01_2024','家电 CCC','家电ccc','common_name','zh-CN','corroborated','https://www.cnca.gov.cn/zwxx/gg/2024/art/2024/art_0c6e57c2bb6646f4991061b278496032.html','2026-07-17T00:00:00+08:00'),
('cwalias_cnca_cn','cwstd_cn_cnca_c07_01_2024','CN','cn','country','und','corroborated','https://www.cnca.gov.cn/hlwfw/ywzl/qzxcprz/index.html','2026-07-17T00:00:00+08:00'),
('cwalias_cnca_china','cwstd_cn_cnca_c07_01_2024','China','china','country','en','corroborated','https://www.cnca.gov.cn/hlwfw/ywzl/qzxcprz/index.html','2026-07-17T00:00:00+08:00'),
('cwalias_cnca_china_zh','cwstd_cn_cnca_c07_01_2024','中国','中国','country','zh-CN','corroborated','https://www.cnca.gov.cn/hlwfw/ywzl/qzxcprz/index.html','2026-07-17T00:00:00+08:00'),

('cwalias_gb4706_family','cwstd_cn_gb_4706_1','GB 4706.1','gb47061','standard_number','und','corroborated','https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D77C99D3A7E05397BE0A0AB82A','2026-07-17T00:00:00+08:00'),
('cwalias_gb4706_2005','cwstd_cn_gb_4706_1','GB 4706.1-2005','gb470612005','standard_number','und','corroborated','https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D77C99D3A7E05397BE0A0AB82A','2026-07-17T00:00:00+08:00'),
('cwalias_gbt4706_2024','cwstd_cn_gb_4706_1','GB/T 4706.1-2024','gbt470612024','standard_number','und','corroborated','https://std.samr.gov.cn/gb/search/gbDetailed?id=1E5A13A77FA1BC8DE06397BE0A0A87E8','2026-07-17T00:00:00+08:00'),
('cwalias_gb4706_zh','cwstd_cn_gb_4706_1','家用和类似用途电器的安全','家用和类似用途电器的安全','language_variant','zh-CN','corroborated','https://std.samr.gov.cn/gb/search/gbDetailed?id=1E5A13A77FA1BC8DE06397BE0A0A87E8','2026-07-17T00:00:00+08:00'),
('cwalias_gb4706_short_zh','cwstd_cn_gb_4706_1','家电安全国标','家电安全国标','common_name','zh-CN','corroborated','https://std.samr.gov.cn/gb/search/gbDetailed?id=1E5A13A77FA1BC8DE06397BE0A0A87E8','2026-07-17T00:00:00+08:00'),
('cwalias_gb4706_cn','cwstd_cn_gb_4706_1','CN','cn','country','und','corroborated','https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D77C99D3A7E05397BE0A0AB82A','2026-07-17T00:00:00+08:00'),
('cwalias_gb4706_china','cwstd_cn_gb_4706_1','China','china','country','en','corroborated','https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D77C99D3A7E05397BE0A0AB82A','2026-07-17T00:00:00+08:00'),
('cwalias_gb4706_china_zh','cwstd_cn_gb_4706_1','中国','中国','country','zh-CN','corroborated','https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D77C99D3A7E05397BE0A0AB82A','2026-07-17T00:00:00+08:00');

INSERT OR IGNORE INTO schema_migrations(version) VALUES(38);

COMMIT;
