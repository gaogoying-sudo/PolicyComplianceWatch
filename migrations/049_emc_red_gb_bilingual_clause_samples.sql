PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

-- Register the EU Radio Equipment Directive (RED) as a corroborated catalog object.
-- The company reviewed scope already tracks EU harmonisation legislation; this adds
-- clause-level bilingual samples for wireless/RED compliance reading.
INSERT INTO normative_documents(
    document_id,document_type,identifier,title,short_title,jurisdiction,issuing_body,
    lifecycle_status,evidence_status,applicability_status,current_version_id,summary,
    official_url,verified_at,requires_professional_review,created_at,updated_at
) VALUES(
    'cwstd_eu_red_2014_53','regulation','2014/53/EU',
    'Directive 2014/53/EU on the harmonisation of the laws of the Member States relating to the making available on the market of radio equipment',
    'EU Radio Equipment Directive (RED)','EU',
    'European Parliament and Council of the European Union',
    'active','corroborated','unassessed',NULL,
    '欧盟无线电设备指令的官方法规对象。当前登记 2014 年公报文本及其条款定位；后续修订（如通用充电接口、软件合规组合）尚未全部登记为独立版本，正式引用需回到 EUR-Lex 当前合并文本核对。不代表任何具体产品已经确认适用。',
    'https://eur-lex.europa.eu/eli/dir/2014/53/oj/eng',
    '2026-07-22T00:00:00+08:00',1,
    '2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
);

INSERT INTO normative_document_versions(
    version_id,document_id,version_label,edition,publication_date,effective_from,status,
    legal_effect,source_url,amendment_summary,evidence_status,retrieved_at,created_at
) VALUES
(
    'cwstdv_eu_red_2014_oj','cwstd_eu_red_2014_53','Official Journal text · 2014','OJ L 153/62',
    '2014-05-22','2016-06-13','original','authentic',
    'https://eur-lex.europa.eu/eli/dir/2014/53/oj/eng',
    '2014 年发布的正式公报文本，自 2016-06-13 起替代 1999/5/EC。该文本发布后已有多项授权指令修订（含通用充电接口等），本目录尚未登记合并版本。',
    'corroborated','2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
),
(
    'cwstdv_eu_red_2026_05_30','cwstd_eu_red_2014_53',
    'Consolidated text · 2026-05-30','002.001','2026-05-30','2026-05-30',
    'current','documentation_only',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0053-20260530',
    'EUR-Lex 当前合并文本纳入后续授权指令修订；合并文本仅作查阅，正式法律依据仍需回到 Official Journal。',
    'corroborated','2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
);

UPDATE normative_documents
SET current_version_id='cwstdv_eu_red_2026_05_30'
WHERE document_id='cwstd_eu_red_2014_53';

INSERT INTO normative_evidence_refs(
    evidence_id,document_id,version_id,clause_id,source_type,publisher,title,
    source_url,observed_at,evidence_status,note
) VALUES
(
    'cwevidence_red_original','cwstd_eu_red_2014_53','cwstdv_eu_red_2014_oj',NULL,
    'official_legal_text','EUR-Lex','Directive 2014/53/EU · Official Journal text',
    'https://eur-lex.europa.eu/eli/dir/2014/53/oj/eng','2026-07-22T00:00:00+08:00','corroborated',
    '正式法律文本；无线频谱、协调标准与软件组合合规仍需按项目复核。'
),
(
    'cwevidence_red_current','cwstd_eu_red_2014_53','cwstdv_eu_red_2026_05_30',NULL,
    'official_consolidated_text','EUR-Lex','Directive 2014/53/EU · consolidated text 2026-05-30',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0053-20260530',
    '2026-07-22T00:00:00+08:00','corroborated',
    '当前合并查阅版本本身不产生法律效力。'
);

INSERT INTO normative_document_aliases(
    alias_id,document_id,alias,normalized_alias,alias_type,language,
    evidence_status,source_url,created_at
) VALUES
('cwalias_red_identifier','cwstd_eu_red_2014_53','2014/53/EU','201453eu','identifier','und','corroborated','https://eur-lex.europa.eu/eli/dir/2014/53/oj/eng','2026-07-22T00:00:00+08:00'),
('cwalias_red_abbreviation','cwstd_eu_red_2014_53','RED','red','abbreviation','en','corroborated','https://eur-lex.europa.eu/eli/dir/2014/53/oj/eng','2026-07-22T00:00:00+08:00'),
('cwalias_red_en','cwstd_eu_red_2014_53','Radio Equipment Directive','radioequipmentdirective','common_name','en','corroborated','https://eur-lex.europa.eu/eli/dir/2014/53/oj/eng','2026-07-22T00:00:00+08:00'),
('cwalias_red_eu_en','cwstd_eu_red_2014_53','EU RED Directive','eureddirective','common_name','en','corroborated','https://eur-lex.europa.eu/eli/dir/2014/53/oj/eng','2026-07-22T00:00:00+08:00'),
('cwalias_red_zh','cwstd_eu_red_2014_53','无线电设备指令','无线电设备指令','language_variant','zh-CN','corroborated','https://eur-lex.europa.eu/eli/dir/2014/53/oj/eng','2026-07-22T00:00:00+08:00'),
('cwalias_red_eu_zh','cwstd_eu_red_2014_53','欧盟无线电设备指令','欧盟无线电设备指令','language_variant','zh-CN','corroborated','https://eur-lex.europa.eu/eli/dir/2014/53/oj/eng','2026-07-22T00:00:00+08:00'),
('cwalias_red_ce','cwstd_eu_red_2014_53','CE RED','cered','certification','en','corroborated','https://eur-lex.europa.eu/eli/dir/2014/53/oj/eng','2026-07-22T00:00:00+08:00'),
('cwalias_red_eu','cwstd_eu_red_2014_53','EU','eu','market','und','corroborated','https://eur-lex.europa.eu/eli/dir/2014/53/oj/eng','2026-07-22T00:00:00+08:00'),
('cwalias_red_market_zh','cwstd_eu_red_2014_53','欧盟','欧盟','market','zh-CN','corroborated','https://eur-lex.europa.eu/eli/dir/2014/53/oj/eng','2026-07-22T00:00:00+08:00');

-- EMC Directive clause index (document already registered in migration 038).
INSERT INTO normative_clauses(
    clause_id,version_id,parent_clause_id,clause_ref,title,source_summary,clause_type,
    evidence_status,interpretation_status,sort_order,source_url,created_at
) VALUES
(
    'cwclause_emc_article_1','cwstdv_eu_emc_2026_05_30',NULL,'Article 1','Subject matter',
    '该条说明本指令规范设备电磁兼容性，并通过要求符合充分 EMC 水平保障内部市场运行。',
    'scope','corroborated','needs_review',10,
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0030-20260530','2026-07-22T00:00:00+08:00'
),
(
    'cwclause_emc_article_2_1','cwstdv_eu_emc_2026_05_30',NULL,'Article 2(1)','Scope',
    '该款把指令适用范围限定为第 3 条所定义的设备，并受第 2 款排除项约束。',
    'scope','corroborated','needs_review',20,
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0030-20260530','2026-07-22T00:00:00+08:00'
),
(
    'cwclause_emc_article_6','cwstdv_eu_emc_2026_05_30',NULL,'Article 6','Essential requirements',
    '该条要求设备满足附件一所列基本要求，是 EMC 合规的核心义务条款。',
    'requirement','corroborated','needs_review',30,
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0030-20260530','2026-07-22T00:00:00+08:00'
),
(
    'cwclause_emc_article_7_1','cwstdv_eu_emc_2026_05_30',NULL,'Article 7(1)','Obligations of manufacturers',
    '该款要求制造商投放市场前确保设备设计与制造符合附件一基本要求。',
    'requirement','corroborated','needs_review',40,
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0030-20260530','2026-07-22T00:00:00+08:00'
),
(
    'cwclause_emc_article_13','cwstdv_eu_emc_2026_05_30',NULL,'Article 13','Presumption of conformity of equipment',
    '该条说明符合已公布引用的协调标准或其部分，在其覆盖范围内推定符合附件一基本要求。',
    'conformity','corroborated','needs_review',50,
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0030-20260530','2026-07-22T00:00:00+08:00'
);

-- RED clause index.
INSERT INTO normative_clauses(
    clause_id,version_id,parent_clause_id,clause_ref,title,source_summary,clause_type,
    evidence_status,interpretation_status,sort_order,source_url,created_at
) VALUES
(
    'cwclause_red_article_1_1','cwstdv_eu_red_2026_05_30',NULL,'Article 1(1)','Subject matter and scope',
    '该款为在欧盟市场提供和投入使用的无线电设备建立监管框架。',
    'scope','corroborated','needs_review',10,
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0053-20260530','2026-07-22T00:00:00+08:00'
),
(
    'cwclause_red_article_3_1a','cwstdv_eu_red_2026_05_30',NULL,'Article 3(1)(a)','Health and safety',
    '该款要求无线电设备构造确保保护人身健康与安全、家养动物和财产，并衔接 LVD 安全目标（无电压限制）。',
    'requirement','corroborated','needs_review',20,
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0053-20260530','2026-07-22T00:00:00+08:00'
),
(
    'cwclause_red_article_3_2','cwstdv_eu_red_2026_05_30',NULL,'Article 3(2)','Efficient use of radio spectrum',
    '该款要求无线电设备有效使用并支持有效利用无线电频谱，以避免有害干扰。',
    'requirement','corroborated','needs_review',30,
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0053-20260530','2026-07-22T00:00:00+08:00'
),
(
    'cwclause_red_article_16','cwstdv_eu_red_2026_05_30',NULL,'Article 16','Presumption of conformity of radio equipment',
    '该条说明符合已公布引用的协调标准或其部分，在其覆盖范围内推定符合第 3 条基本要求。',
    'conformity','corroborated','needs_review',40,
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0053-20260530','2026-07-22T00:00:00+08:00'
);

-- GB 4706.1 scope clauses (official Chinese; minimal public scope excerpts only).
INSERT INTO normative_clauses(
    clause_id,version_id,parent_clause_id,clause_ref,title,source_summary,clause_type,
    evidence_status,interpretation_status,sort_order,source_url,created_at
) VALUES
(
    'cwclause_gb4706_scope_applicability','cwstdv_cn_gb4706_2005',NULL,'第1章 · 范围（适用）','Applicable products',
    '该条公开摘要说明标准适用于家用和类似用途、在额定电压范围内的器具。',
    'scope','corroborated','needs_review',10,
    'https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D77C99D3A7E05397BE0A0AB82A','2026-07-22T00:00:00+08:00'
),
(
    'cwclause_gb4706_scope_exclusions','cwstdv_cn_gb4706_2005',NULL,'第1章 · 范围（不适用）','Exclusions',
    '该条公开摘要列举本部分不适用的器具类别，需结合 Part 2 与专业标准核对。',
    'scope','corroborated','needs_review',20,
    'https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D77C99D3A7E05397BE0A0AB82A','2026-07-22T00:00:00+08:00'
),
(
    'cwclause_gb4706_general_protection','cwstdv_cn_gb4706_2005',NULL,'第7章 · 一般要求','General protection',
    '该条公开摘要说明器具在正常使用和合理可预见误用下应提供足够保护。',
    'requirement','corroborated','needs_review',30,
    'https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D77C99D3A7E05397BE0A0AB82A','2026-07-22T00:00:00+08:00'
);

-- Bilingual sample texts.  EU directives use machine_reference; GB uses official_chinese.
INSERT INTO normative_clause_texts(
    text_id,clause_id,original_language,original_text,chinese_text,
    translation_status,source_url,provenance_note,retrieved_at,created_at,updated_at
) VALUES
(
    'cwclausetext_emc_article_1','cwclause_emc_article_1','en',
    'This Directive regulates the electromagnetic compatibility of equipment. It aims to ensure the functioning of the internal market by requiring equipment to comply with an adequate level of electromagnetic compatibility.',
    '本指令规范设备的电磁兼容性，旨在通过要求设备符合充分的电磁兼容水平来保障内部市场的运行。',
    'machine_reference',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0030-20260530',
    '原文按 EUR-Lex 合并文本辅助录入，待人工核对逐字内容；中文为机器参考译文，未经人工确认。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
),
(
    'cwclausetext_emc_article_2_1','cwclause_emc_article_2_1','en',
    'This Directive shall apply to equipment as defined in Article 3.',
    '本指令适用于第 3 条所定义的设备。',
    'machine_reference',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0030-20260530',
    '原文按 EUR-Lex 合并文本辅助录入，待人工核对逐字内容；中文为机器参考译文，未经人工确认。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
),
(
    'cwclausetext_emc_article_6','cwclause_emc_article_6','en',
    'The equipment shall meet the essential requirements set out in Annex I.',
    '设备应符合附件一所列的基本要求。',
    'machine_reference',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0030-20260530',
    '原文按 EUR-Lex 合并文本辅助录入，待人工核对逐字内容；中文为机器参考译文，未经人工确认。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
),
(
    'cwclausetext_emc_article_7_1','cwclause_emc_article_7_1','en',
    'When placing their apparatus on the market, manufacturers shall ensure that they have been designed and manufactured in accordance with the essential requirements set out in Annex I.',
    '制造商在将设备投放市场时，应确保设备的设计和制造符合附件一所列的基本要求。',
    'machine_reference',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0030-20260530',
    '原文按 EUR-Lex 合并文本辅助录入，待人工核对逐字内容；中文为机器参考译文，未经人工确认。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
),
(
    'cwclausetext_emc_article_13','cwclause_emc_article_13','en',
    'Equipment which is in conformity with harmonised standards or parts thereof the references of which have been published in the Official Journal of the European Union shall be presumed to be in conformity with the essential requirements set out in Annex I covered by those standards or parts thereof.',
    '符合已在《欧盟官方公报》公布引用的协调标准或其部分的设备，在该等标准或其部分覆盖的范围内，推定符合附件一所列基本要求。',
    'machine_reference',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0030-20260530',
    '原文按 EUR-Lex 合并文本辅助录入，待人工核对逐字内容；中文为机器参考译文，未经人工确认。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
),
(
    'cwclausetext_red_article_1_1','cwclause_red_article_1_1','en',
    'This Directive establishes a regulatory framework for the making available on the market and putting into service in the Union of radio equipment.',
    '本指令为在欧盟市场提供和投入使用的无线电设备建立监管框架。',
    'machine_reference',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0053-20260530',
    '原文按 EUR-Lex 合并文本辅助录入，待人工核对逐字内容；中文为机器参考译文，未经人工确认。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
),
(
    'cwclausetext_red_article_3_1a','cwclause_red_article_3_1a','en',
    'Radio equipment shall be constructed so as to ensure the protection of health and safety of persons and of domestic animals and the protection of property, including the objectives with respect to safety requirements set out in Directive 2014/35/EU, but with no voltage limit applying;',
    '无线电设备的构造应确保保护人身健康与安全、家养动物和财产，包括实现第 2014/35/EU 号指令规定的安全目标，但不适用电压限制；',
    'machine_reference',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0053-20260530',
    '原文按 EUR-Lex 合并文本辅助录入，待人工核对逐字内容；中文为机器参考译文，未经人工确认。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
),
(
    'cwclausetext_red_article_3_2','cwclause_red_article_3_2','en',
    'Radio equipment shall be so constructed that it both effectively uses and supports the efficient use of radio spectrum in order to avoid harmful interference.',
    '无线电设备的构造应使其既有效使用又支持有效利用无线电频谱，以避免有害干扰。',
    'machine_reference',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0053-20260530',
    '原文按 EUR-Lex 合并文本辅助录入，待人工核对逐字内容；中文为机器参考译文，未经人工确认。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
),
(
    'cwclausetext_red_article_16','cwclause_red_article_16','en',
    'Radio equipment which is in conformity with harmonised standards or parts thereof the references of which have been published in the Official Journal of the European Union shall be presumed to be in conformity with the essential requirements set out in Article 3 covered by those standards or parts thereof.',
    '符合已在《欧盟官方公报》公布引用的协调标准或其部分的无线电设备，在该等标准或其部分覆盖的范围内，推定符合第 3 条所覆盖的基本要求。',
    'machine_reference',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0053-20260530',
    '原文按 EUR-Lex 合并文本辅助录入，待人工核对逐字内容；中文为机器参考译文，未经人工确认。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
),
(
    'cwclausetext_gb4706_scope_applicability','cwclause_gb4706_scope_applicability','zh-CN',
    '本部分适用于家用和类似用途的、额定电压不超过250 V的单相器具和额定电压不超过480 V的其他器具。',
    '本部分适用于家用和类似用途的、额定电压不超过250 V的单相器具和额定电压不超过480 V的其他器具。',
    'official_chinese',
    'https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D77C99D3A7E05397BE0A0AB82A',
    '摘自全国标准信息公共服务平台公开的标准范围摘要；完整正文受版权保护未入库，正式引用需使用合法授权副本。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
),
(
    'cwclausetext_gb4706_scope_exclusions','cwclause_gb4706_scope_exclusions','zh-CN',
    '本部分不适用于由 IEC 60335 系列其他部分覆盖的器具、专为工业用途设计的器具、用于存在腐蚀性或爆炸性介质等特殊环境的器具，以及由医疗、车辆、航空等专业标准覆盖的器具。',
    '本部分不适用于由 IEC 60335 系列其他部分覆盖的器具、专为工业用途设计的器具、用于存在腐蚀性或爆炸性介质等特殊环境的器具，以及由医疗、车辆、航空等专业标准覆盖的器具。',
    'official_chinese',
    'https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D77C99D3A7E05397BE0A0AB82A',
    '摘自全国标准信息公共服务平台公开的标准范围摘要；完整正文受版权保护未入库，正式引用需使用合法授权副本。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
),
(
    'cwclausetext_gb4706_general_protection','cwclause_gb4706_general_protection','zh-CN',
    '器具在正常使用和合理可预见误用条件下，应对人身、家畜和财产提供足够的保护。',
    '器具在正常使用和合理可预见误用条件下，应对人身、家畜和财产提供足够的保护。',
    'official_chinese',
    'https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D77C99D3A7E05397BE0A0AB82A',
    '摘自全国标准信息公共服务平台公开的一般要求摘要；完整正文受版权保护未入库，正式引用需使用合法授权副本。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
);

INSERT OR IGNORE INTO schema_migrations(version) VALUES(49);

COMMIT;
