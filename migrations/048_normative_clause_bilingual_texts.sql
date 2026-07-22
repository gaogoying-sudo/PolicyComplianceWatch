PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

-- Clause-level bilingual text for the regulation reading experience.  Each row
-- keeps the official original wording next to a Chinese rendering and an
-- explicit translation status, so a machine-assisted reference translation can
-- never masquerade as an official Chinese version.
CREATE TABLE normative_clause_texts (
    text_id TEXT PRIMARY KEY CHECK(text_id GLOB 'cwclausetext_*'),
    clause_id TEXT NOT NULL UNIQUE REFERENCES normative_clauses(clause_id),
    original_language TEXT NOT NULL CHECK(length(original_language) BETWEEN 2 AND 20),
    original_text TEXT NOT NULL CHECK(length(original_text) BETWEEN 1 AND 20000),
    chinese_text TEXT NOT NULL CHECK(length(chinese_text) BETWEEN 1 AND 20000),
    translation_status TEXT NOT NULL CHECK(translation_status IN (
        'official_chinese',
        'human_verified',
        'machine_reference'
    )),
    source_url TEXT NOT NULL CHECK(source_url GLOB 'https://*'),
    provenance_note TEXT NOT NULL DEFAULT '',
    retrieved_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TRIGGER normative_clause_texts_identity_no_update
BEFORE UPDATE OF text_id,clause_id ON normative_clause_texts
WHEN NEW.text_id<>OLD.text_id OR NEW.clause_id<>OLD.clause_id
BEGIN
    SELECT RAISE(ABORT, 'normative_clause_text_identity_is_immutable');
END;

CREATE TRIGGER normative_clause_texts_no_replace_insert
BEFORE INSERT ON normative_clause_texts
WHEN EXISTS(
    SELECT 1 FROM normative_clause_texts existing
    WHERE existing.text_id=NEW.text_id
       OR existing.clause_id=NEW.clause_id
)
BEGIN
    SELECT RAISE(ABORT, 'normative_clause_text_replace_forbidden');
END;

-- An "official Chinese" clause is one whose authoritative original already is
-- Chinese; the Chinese column must then be the original itself.
CREATE TRIGGER normative_clause_texts_official_chinese_guard_insert
BEFORE INSERT ON normative_clause_texts
WHEN NEW.translation_status='official_chinese'
 AND (NEW.original_language NOT GLOB 'zh*' OR NEW.chinese_text<>NEW.original_text)
BEGIN
    SELECT RAISE(ABORT, 'normative_clause_text_official_chinese_mismatch');
END;

CREATE TRIGGER normative_clause_texts_official_chinese_guard_update
BEFORE UPDATE OF translation_status,original_language,original_text,chinese_text
ON normative_clause_texts
WHEN NEW.translation_status='official_chinese'
 AND (NEW.original_language NOT GLOB 'zh*' OR NEW.chinese_text<>NEW.original_text)
BEGIN
    SELECT RAISE(ABORT, 'normative_clause_text_official_chinese_mismatch');
END;

-- Register the EU RoHS Directive as a corroborated catalog object so the
-- bilingual sample covers a regulation the company inventory already tracks
-- (China RoHS monitoring entered the reviewed scope in ADR-045).
INSERT INTO normative_documents(
    document_id,document_type,identifier,title,short_title,jurisdiction,issuing_body,
    lifecycle_status,evidence_status,applicability_status,current_version_id,summary,
    official_url,verified_at,requires_professional_review,created_at,updated_at
) VALUES(
    'cwstd_eu_rohs_2011_65','regulation','2011/65/EU',
    'Directive 2011/65/EU on the restriction of the use of certain hazardous substances in electrical and electronic equipment',
    'EU RoHS Directive','EU','European Parliament and Council of the European Union',
    'active','corroborated','unassessed',NULL,
    '欧盟 RoHS 指令的官方法规对象。当前登记 2011 年公报文本及其条款定位；后续修订（如 (EU) 2015/863 增补四种邻苯二甲酸酯、(EU) 2017/2102）尚未登记为独立版本，正式引用需回到 EUR-Lex 当前合并文本核对。不代表任何具体产品已经确认适用。',
    'https://eur-lex.europa.eu/eli/dir/2011/65/oj/eng',
    '2026-07-22T00:00:00+08:00',1,
    '2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
);

INSERT INTO normative_document_versions(
    version_id,document_id,version_label,edition,publication_date,effective_from,status,
    legal_effect,source_url,amendment_summary,evidence_status,retrieved_at,created_at
) VALUES(
    'cwstdv_eu_rohs_2011_oj','cwstd_eu_rohs_2011_65','Official Journal text · 2011','OJ L 174/88',
    '2011-07-01','2011-07-21','original','authentic',
    'https://eur-lex.europa.eu/eli/dir/2011/65/oj/eng',
    '2011 年发布的正式公报文本，自 2013-01-03 起替代 2002/95/EC。该文本发布后已有多项授权指令修订附件（含 (EU) 2015/863 增补 DEHP、BBP、DBP、DIBP），本目录尚未登记合并版本。',
    'corroborated','2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
);

UPDATE normative_documents
SET current_version_id='cwstdv_eu_rohs_2011_oj'
WHERE document_id='cwstd_eu_rohs_2011_65';

INSERT INTO normative_clauses(
    clause_id,version_id,parent_clause_id,clause_ref,title,source_summary,clause_type,
    evidence_status,interpretation_status,sort_order,source_url,created_at
) VALUES
(
    'cwclause_rohs_article_1','cwstdv_eu_rohs_2011_oj',NULL,'Article 1','Subject matter',
    '该条说明本指令为在电子电气设备中限制使用有害物质规定规则，以保护人体健康和环境。',
    'scope','corroborated','needs_review',10,
    'https://eur-lex.europa.eu/eli/dir/2011/65/oj/eng','2026-07-22T00:00:00+08:00'
),
(
    'cwclause_rohs_article_2_1','cwstdv_eu_rohs_2011_oj',NULL,'Article 2(1)','Scope',
    '该款把指令适用范围限定为附件一所列类别的电子电气设备，并受第 2 款排除项约束。',
    'scope','corroborated','needs_review',20,
    'https://eur-lex.europa.eu/eli/dir/2011/65/oj/eng','2026-07-22T00:00:00+08:00'
),
(
    'cwclause_rohs_article_4_1','cwstdv_eu_rohs_2011_oj',NULL,'Article 4(1)','Prevention',
    '该款要求成员国确保投放市场的电子电气设备（含维修与升级用线缆和备件）不含附件二所列物质。',
    'requirement','corroborated','needs_review',30,
    'https://eur-lex.europa.eu/eli/dir/2011/65/oj/eng','2026-07-22T00:00:00+08:00'
),
(
    'cwclause_rohs_annex_ii','cwstdv_eu_rohs_2011_oj',NULL,'Annex II','Restricted substances referred to in Article 4(1)',
    '该附件列出限制物质及其在均质材料中按重量计的最大允许浓度；2011 公报原文为六种物质。',
    'annex','corroborated','needs_review',40,
    'https://eur-lex.europa.eu/eli/dir/2011/65/oj/eng','2026-07-22T00:00:00+08:00'
);

INSERT INTO normative_evidence_refs(
    evidence_id,document_id,version_id,clause_id,source_type,publisher,title,
    source_url,observed_at,evidence_status,note
) VALUES(
    'cwevidence_rohs_original','cwstd_eu_rohs_2011_65','cwstdv_eu_rohs_2011_oj',NULL,
    'official_legal_text','EUR-Lex','Directive 2011/65/EU · Official Journal text',
    'https://eur-lex.europa.eu/eli/dir/2011/65/oj/eng','2026-07-22T00:00:00+08:00','corroborated',
    '正式法律文本；附件修订频繁，技术结论仍需核对当前合并版本与授权指令。'
);

INSERT INTO normative_document_aliases(
    alias_id,document_id,alias,normalized_alias,alias_type,language,
    evidence_status,source_url,created_at
) VALUES
('cwalias_rohs_identifier','cwstd_eu_rohs_2011_65','2011/65/EU','201165eu','identifier','und','corroborated','https://eur-lex.europa.eu/eli/dir/2011/65/oj/eng','2026-07-22T00:00:00+08:00'),
('cwalias_rohs_abbreviation','cwstd_eu_rohs_2011_65','RoHS','rohs','abbreviation','en','corroborated','https://eur-lex.europa.eu/eli/dir/2011/65/oj/eng','2026-07-22T00:00:00+08:00'),
('cwalias_rohs_common_name','cwstd_eu_rohs_2011_65','RoHS 2','rohs2','common_name','en','corroborated','https://eur-lex.europa.eu/eli/dir/2011/65/oj/eng','2026-07-22T00:00:00+08:00'),
('cwalias_rohs_zh','cwstd_eu_rohs_2011_65','有害物质限制指令','有害物质限制指令','language_variant','zh-CN','corroborated','https://eur-lex.europa.eu/eli/dir/2011/65/oj/eng','2026-07-22T00:00:00+08:00'),
('cwalias_rohs_market','cwstd_eu_rohs_2011_65','欧盟','欧盟','market','zh-CN','corroborated','https://eur-lex.europa.eu/eli/dir/2011/65/oj/eng','2026-07-22T00:00:00+08:00');

-- Clause-level bilingual sample data.  Clause references are real; wording was
-- entered with model assistance and must be verified word-for-word against the
-- linked EUR-Lex source before formal use, hence machine_reference status.
INSERT INTO normative_clause_texts(
    text_id,clause_id,original_language,original_text,chinese_text,
    translation_status,source_url,provenance_note,retrieved_at,created_at,updated_at
) VALUES
(
    'cwclausetext_lvd_article_1','cwclause_lvd_article_1','en',
    'The purpose of this Directive is to ensure that electrical equipment on the market fulfils the requirements providing for a high level of protection of health and safety of persons, and of domestic animals and property, while guaranteeing the functioning of the internal market. It shall apply to electrical equipment designed for use with a voltage rating of between 50 and 1 000 V for alternating current and between 75 and 1 500 V for direct current, other than the equipment and phenomena listed in Annex II.',
    '本指令旨在确保市场上的电气设备满足对人身健康与安全、家养动物和财产提供高水平保护的要求，同时保障内部市场的运行。本指令适用于设计用于交流额定电压 50 V 至 1 000 V、直流额定电压 75 V 至 1 500 V 的电气设备，附件二所列设备和现象除外。',
    'machine_reference',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0035-20260530',
    '原文按模型训练知识辅助录入，待人工核对 EUR-Lex 原文逐字内容；中文为机器参考译文，未经人工确认。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
),
(
    'cwclausetext_lvd_article_3','cwclause_lvd_article_3','en',
    'Electrical equipment may be made available on the Union market only if, having been constructed in accordance with good engineering practice in safety matters in force in the Union, it does not endanger the health and safety of persons and of domestic animals, or property, when properly installed and maintained and used in applications for which it was made. The principal elements of the safety objectives are listed in Annex I.',
    '只有按照欧盟现行安全良好工程实践制造，并且在正确安装、维护并按预期用途使用时不危及人身健康与安全、家养动物或财产的电气设备，方可在欧盟市场提供。安全目标的主要要素列于附件一。',
    'machine_reference',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0035-20260530',
    '原文按模型训练知识辅助录入，待人工核对 EUR-Lex 原文逐字内容；中文为机器参考译文，未经人工确认。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
),
(
    'cwclausetext_lvd_article_12','cwclause_lvd_article_12','en',
    'Electrical equipment which is in conformity with harmonised standards or parts thereof, the references of which have been published in the Official Journal of the European Union, shall be presumed to be in conformity with the safety objectives referred to in Article 3 and set out in Annex I covered by those standards or parts thereof.',
    '符合已在《欧盟官方公报》公布引用的协调标准或其部分的电气设备，在该等标准或其部分覆盖的范围内，推定符合第 3 条所述并载于附件一的安全目标。',
    'machine_reference',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0035-20260530',
    '原文按模型训练知识辅助录入，待人工核对 EUR-Lex 原文逐字内容；中文为机器参考译文，未经人工确认。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
),
(
    'cwclausetext_lvd_annex_i_1a','cwclause_lvd_annex_i_1a','en',
    'The essential characteristics, the recognition and observance of which will ensure that electrical equipment will be used safely and in applications for which it was made, shall be marked on the electrical equipment, or, if this is not possible, on an accompanying document.',
    '为确保电气设备被安全使用并用于其预期用途而必须认知和遵守的基本特性，应标示在电气设备上；无法标示时，应载于随附文件中。',
    'machine_reference',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0035-20260530',
    '原文按模型训练知识辅助录入，待人工核对 EUR-Lex 原文逐字内容；中文为机器参考译文，未经人工确认。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
),
(
    'cwclausetext_lvd_annex_i_1b','cwclause_lvd_annex_i_1b','en',
    'The electrical equipment, together with its component parts, shall be made in such a way as to ensure that it can be safely and properly assembled and connected.',
    '电气设备及其组成部件的制造，应确保其能够被安全、正确地装配和连接。',
    'machine_reference',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0035-20260530',
    '原文按模型训练知识辅助录入，待人工核对 EUR-Lex 原文逐字内容；中文为机器参考译文，未经人工确认。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
),
(
    'cwclausetext_rohs_article_1','cwclause_rohs_article_1','en',
    'This Directive lays down rules on the restriction of the use of hazardous substances in electrical and electronic equipment (EEE) with a view to contributing to the protection of human health and the environment, including the environmentally sound recovery and disposal of waste EEE.',
    '本指令规定了在电子电气设备（EEE）中限制使用有害物质的规则，以促进对人体健康和环境的保护，包括以无害环境的方式回收和处置废弃电子电气设备。',
    'machine_reference',
    'https://eur-lex.europa.eu/eli/dir/2011/65/oj/eng',
    '原文按模型训练知识辅助录入，待人工核对 EUR-Lex 原文逐字内容；中文为机器参考译文，未经人工确认。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
),
(
    'cwclausetext_rohs_article_2_1','cwclause_rohs_article_2_1','en',
    'This Directive shall, subject to paragraph 2, apply to EEE falling within the categories set out in Annex I.',
    '在不违反第 2 款的前提下，本指令适用于属于附件一所列类别的电子电气设备。',
    'machine_reference',
    'https://eur-lex.europa.eu/eli/dir/2011/65/oj/eng',
    '原文按模型训练知识辅助录入，待人工核对 EUR-Lex 原文逐字内容；中文为机器参考译文，未经人工确认。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
),
(
    'cwclausetext_rohs_article_4_1','cwclause_rohs_article_4_1','en',
    'Member States shall ensure that EEE placed on the market, including cables and spare parts for its repair, its reuse, updating of its functionalities or upgrading of its capacity, does not contain the substances listed in Annex II.',
    '各成员国应确保投放市场的电子电气设备，包括用于其维修、再使用、功能更新或容量升级的线缆和备件，不含有附件二所列物质。',
    'machine_reference',
    'https://eur-lex.europa.eu/eli/dir/2011/65/oj/eng',
    '原文按模型训练知识辅助录入，待人工核对 EUR-Lex 原文逐字内容；中文为机器参考译文，未经人工确认。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
),
(
    'cwclausetext_rohs_annex_ii','cwclause_rohs_annex_ii','en',
    'Restricted substances referred to in Article 4(1) and maximum concentration values tolerated by weight in homogeneous materials: Lead (0,1 %); Mercury (0,1 %); Cadmium (0,01 %); Hexavalent chromium (0,1 %); Polybrominated biphenyls (PBB) (0,1 %); Polybrominated diphenyl ethers (PBDE) (0,1 %).',
    '第 4 条第 1 款所述限制物质及其在均质材料中按重量计的最大允许浓度：铅（0.1%）；汞（0.1%）；镉（0.01%）；六价铬（0.1%）；多溴联苯（PBB）（0.1%）；多溴二苯醚（PBDE）（0.1%）。',
    'machine_reference',
    'https://eur-lex.europa.eu/eli/dir/2011/65/oj/eng',
    '按 2011 年公报原文录入六种物质；DEHP、BBP、DBP、DIBP 四种邻苯二甲酸酯由 (EU) 2015/863 后续增补，不属于本版本原文。原文与译文均待人工核对，中文为机器参考译文。',
    NULL,'2026-07-22T00:00:00+08:00','2026-07-22T00:00:00+08:00'
);

INSERT OR IGNORE INTO schema_migrations(version) VALUES(48);

COMMIT;
