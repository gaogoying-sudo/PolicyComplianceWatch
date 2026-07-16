PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS normative_documents (
    document_id TEXT PRIMARY KEY,
    document_type TEXT NOT NULL CHECK(document_type IN ('regulation','standard','guidance')),
    identifier TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    short_title TEXT NOT NULL DEFAULT '',
    jurisdiction TEXT NOT NULL,
    issuing_body TEXT NOT NULL,
    lifecycle_status TEXT NOT NULL CHECK(lifecycle_status IN ('active','superseded','withdrawn','unknown')),
    evidence_status TEXT NOT NULL CHECK(evidence_status IN ('candidate','corroborated','confirmed','superseded','rejected')),
    applicability_status TEXT NOT NULL CHECK(applicability_status IN ('unassessed','candidate','confirmed','not_applicable')),
    current_version_id TEXT,
    summary TEXT NOT NULL DEFAULT '',
    official_url TEXT NOT NULL,
    verified_at TEXT NOT NULL,
    requires_professional_review INTEGER NOT NULL DEFAULT 1 CHECK(requires_professional_review IN (0,1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS normative_document_versions (
    version_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES normative_documents(document_id) ON DELETE CASCADE,
    version_label TEXT NOT NULL,
    edition TEXT NOT NULL DEFAULT '',
    publication_date TEXT,
    effective_from TEXT,
    status TEXT NOT NULL CHECK(status IN ('current','original','superseded','withdrawn')),
    legal_effect TEXT NOT NULL CHECK(legal_effect IN ('authentic','documentation_only','informative')),
    source_url TEXT NOT NULL,
    amendment_summary TEXT NOT NULL DEFAULT '',
    evidence_status TEXT NOT NULL CHECK(evidence_status IN ('candidate','corroborated','confirmed','superseded','rejected')),
    retrieved_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(document_id, version_label)
);

CREATE TABLE IF NOT EXISTS normative_clauses (
    clause_id TEXT PRIMARY KEY,
    version_id TEXT NOT NULL REFERENCES normative_document_versions(version_id) ON DELETE CASCADE,
    parent_clause_id TEXT REFERENCES normative_clauses(clause_id),
    clause_ref TEXT NOT NULL,
    title TEXT NOT NULL,
    source_summary TEXT NOT NULL,
    clause_type TEXT NOT NULL CHECK(clause_type IN ('scope','requirement','conformity','annex','other')),
    evidence_status TEXT NOT NULL CHECK(evidence_status IN ('candidate','corroborated','confirmed','superseded','rejected')),
    interpretation_status TEXT NOT NULL CHECK(interpretation_status IN ('not_started','needs_review','reviewed','rejected')),
    sort_order INTEGER NOT NULL,
    source_url TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(version_id, clause_ref)
);

CREATE TABLE IF NOT EXISTS clause_interpretations (
    interpretation_id TEXT PRIMARY KEY,
    clause_id TEXT NOT NULL REFERENCES normative_clauses(clause_id) ON DELETE CASCADE,
    version_no INTEGER NOT NULL,
    summary TEXT NOT NULL,
    facts_json TEXT NOT NULL DEFAULT '[]',
    judgments_json TEXT NOT NULL DEFAULT '[]',
    uncertainties_json TEXT NOT NULL DEFAULT '[]',
    evidence_requirements_json TEXT NOT NULL DEFAULT '[]',
    authored_by TEXT NOT NULL,
    review_status TEXT NOT NULL CHECK(review_status IN ('draft','reviewed','rejected')),
    reviewed_by TEXT,
    reviewed_at TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(clause_id, version_no)
);

CREATE TABLE IF NOT EXISTS normative_evidence_refs (
    evidence_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES normative_documents(document_id) ON DELETE CASCADE,
    version_id TEXT REFERENCES normative_document_versions(version_id) ON DELETE CASCADE,
    clause_id TEXT REFERENCES normative_clauses(clause_id) ON DELETE CASCADE,
    source_type TEXT NOT NULL CHECK(source_type IN ('official_legal_text','official_consolidated_text','official_guidance')),
    publisher TEXT NOT NULL,
    title TEXT NOT NULL,
    source_url TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    evidence_status TEXT NOT NULL CHECK(evidence_status IN ('candidate','corroborated','confirmed','superseded','rejected')),
    note TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_normative_versions_document_status
ON normative_document_versions(document_id, status, effective_from DESC);

CREATE INDEX IF NOT EXISTS idx_normative_clauses_version_sort
ON normative_clauses(version_id, sort_order, clause_ref);

CREATE INDEX IF NOT EXISTS idx_normative_evidence_document_clause
ON normative_evidence_refs(document_id, clause_id, observed_at DESC);

INSERT OR IGNORE INTO normative_documents(
    document_id,document_type,identifier,title,short_title,jurisdiction,issuing_body,
    lifecycle_status,evidence_status,applicability_status,current_version_id,summary,
    official_url,verified_at,requires_professional_review,created_at,updated_at
) VALUES(
    'cwstd_eu_lvd_2014_35','regulation','2014/35/EU',
    'Directive 2014/35/EU on electrical equipment designed for use within certain voltage limits',
    'EU Low Voltage Directive','EU','European Parliament and Council of the European Union',
    'active','corroborated','unassessed','cwstdv_eu_lvd_2026_05_30',
    '欧盟低电压指令的官方法规对象。当前只证明法规、版本和条款定位，不代表任何具体产品已经确认适用。',
    'https://eur-lex.europa.eu/eli/dir/2014/35/oj/eng','2026-07-15T00:00:00+08:00',1,
    '2026-07-15T00:00:00+08:00','2026-07-15T00:00:00+08:00'
);

INSERT OR IGNORE INTO normative_document_versions(
    version_id,document_id,version_label,edition,publication_date,effective_from,status,
    legal_effect,source_url,amendment_summary,evidence_status,retrieved_at,created_at
) VALUES
(
    'cwstdv_eu_lvd_2014_oj','cwstd_eu_lvd_2014_35','Official Journal text · 2014','OJ L 96/357',
    '2014-03-29','2016-04-20','original','authentic',
    'https://eur-lex.europa.eu/eli/dir/2014/35/oj/eng',
    '2014 年发布的正式公报文本；自 2016-04-20 起适用。','corroborated',
    '2026-07-15T00:00:00+08:00','2026-07-15T00:00:00+08:00'
),
(
    'cwstdv_eu_lvd_2026_05_30','cwstd_eu_lvd_2014_35','Consolidated text · 2026-05-30','001.001',
    '2026-05-30','2026-05-30','current','documentation_only',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0035-20260530',
    'EUR-Lex 当前合并文本纳入 Directive (EU) 2024/2749；合并文本仅作查阅，正式法律依据仍需回到 Official Journal。',
    'corroborated','2026-07-15T00:00:00+08:00','2026-07-15T00:00:00+08:00'
);

INSERT OR IGNORE INTO normative_clauses(
    clause_id,version_id,parent_clause_id,clause_ref,title,source_summary,clause_type,
    evidence_status,interpretation_status,sort_order,source_url,created_at
) VALUES
(
    'cwclause_lvd_article_1','cwstdv_eu_lvd_2026_05_30',NULL,'Article 1','Subject matter and scope',
    '该条说明本指令以在欧盟市场提供特定电压范围电气设备时的健康、安全和内部市场要求为目标。',
    'scope','corroborated','needs_review',10,
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0035-20260530','2026-07-15T00:00:00+08:00'
),
(
    'cwclause_lvd_article_3','cwstdv_eu_lvd_2026_05_30',NULL,'Article 3','Making available on the market and safety objectives',
    '该条把良好工程实践、正确安装维护和符合 Annex I 安全目标连接到产品在欧盟市场提供的条件。',
    'requirement','corroborated','needs_review',20,
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0035-20260530','2026-07-15T00:00:00+08:00'
),
(
    'cwclause_lvd_article_12','cwstdv_eu_lvd_2026_05_30',NULL,'Article 12','Presumption of conformity from harmonised standards',
    '该条说明：只有被欧盟官方公报引用的协调标准或其部分，才在其覆盖范围内提供对 Article 3 与 Annex I 安全目标的符合性推定。',
    'conformity','corroborated','needs_review',30,
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0035-20260530','2026-07-15T00:00:00+08:00'
),
(
    'cwclause_lvd_annex_i_1a','cwstdv_eu_lvd_2026_05_30',NULL,'Annex I · 1(a)','Essential characteristics and safe-use information',
    '该项要求把安全使用和预期用途所需的关键特性标示在设备上；无法直接标示时，应在随附文件中提供。',
    'annex','corroborated','needs_review',40,
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0035-20260530','2026-07-15T00:00:00+08:00'
),
(
    'cwclause_lvd_annex_i_1b','cwstdv_eu_lvd_2026_05_30',NULL,'Annex I · 1(b)','Safe assembly and connection',
    '该项要求设备及其组成部分具备能够安全、正确装配和连接的设计与制造条件。',
    'annex','corroborated','needs_review',50,
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0035-20260530','2026-07-15T00:00:00+08:00'
);

INSERT OR IGNORE INTO clause_interpretations(
    interpretation_id,clause_id,version_no,summary,facts_json,judgments_json,
    uncertainties_json,evidence_requirements_json,authored_by,review_status,created_at
) VALUES
(
    'cwinterp_lvd_article_1_v1','cwclause_lvd_article_1',1,
    '先确认产品额定电压、销售区域和排除项，再判断该法规对象是否进入项目适用清单。',
    '["官方文本定义了法规目标与适用对象边界"]',
    '["项目 G0 需要形成产品电压范围和目标市场证据"]',
    '["尚未确认本公司任一具体产品或型号适用"]',
    '["产品额定输入与输出电压","目标销售国家或地区","产品类别与 Annex II 排除项核对"]',
    'system_seed','draft','2026-07-15T00:00:00+08:00'
),
(
    'cwinterp_lvd_article_3_v1','cwclause_lvd_article_3',1,
    '工程评审应把 Annex I 安全目标、预期用途、安装和维护条件落实为可核验的设计输入与证据。',
    '["Article 3 将市场提供条件与 Annex I 安全目标关联"]',
    '["不能只用证书状态代替设计安全与使用条件证据"]',
    '["具体产品的良好工程实践证明方式尚待技术责任人确认"]',
    '["适用标准清单","安规设计评审记录","安装与维护条件","技术签字记录"]',
    'system_seed','draft','2026-07-15T00:00:00+08:00'
),
(
    'cwinterp_lvd_article_12_v1','cwclause_lvd_article_12',1,
    '项目引用 EN 标准时必须同时核对官方公报引用状态、版本和限制，不应仅凭标准名称宣称获得符合性推定。',
    '["符合性推定取决于欧盟官方公报已发布的协调标准引用及其覆盖范围"]',
    '["标准版本和公报限制应成为 G1 与报告验收的显式字段"]',
    '["尚未核对任何具体 EN 标准对本公司产品的适用性"]',
    '["当前 OJ 协调标准引用","采用的标准版本","标准覆盖的安全目标","限制或撤销日期"]',
    'system_seed','draft','2026-07-15T00:00:00+08:00'
),
(
    'cwinterp_lvd_annex_i_1a_v1','cwclause_lvd_annex_i_1a',1,
    '标签、说明书和随附文件应共同证明用户能够识别安全使用所需的关键特性，但具体字段仍需按产品和标准确认。',
    '["Annex I 1(a) 要求关键安全使用特性被标示或随附"]',
    '["标签与说明书一致性应进入样机基线和报告验收检查"]',
    '["具体标示字段、语言和位置尚未按产品确认"]',
    '["受控标签图样","说明书版本","额定参数","目标市场语言要求","样机照片"]',
    'system_seed','draft','2026-07-15T00:00:00+08:00'
),
(
    'cwinterp_lvd_annex_i_1b_v1','cwclause_lvd_annex_i_1b',1,
    '装配与连接安全应在产品配置、安装说明和验证记录中保持一致，不能仅由认证运营人员口头确认。',
    '["Annex I 1(b) 涉及设备及组成部分的安全装配和连接"]',
    '["结构、电气和安装接口需要明确的技术责任人评审"]',
    '["具体连接方式、关键件与最差工况尚未按产品确认"]',
    '["装配图或接线图","关键件清单","安装说明","样机配置","技术评审记录"]',
    'system_seed','draft','2026-07-15T00:00:00+08:00'
);

INSERT OR IGNORE INTO normative_evidence_refs(
    evidence_id,document_id,version_id,clause_id,source_type,publisher,title,
    source_url,observed_at,evidence_status,note
) VALUES
(
    'cwevidence_lvd_original','cwstd_eu_lvd_2014_35','cwstdv_eu_lvd_2014_oj',NULL,
    'official_legal_text','EUR-Lex','Directive 2014/35/EU · Official Journal text',
    'https://eur-lex.europa.eu/eli/dir/2014/35/oj/eng','2026-07-15T00:00:00+08:00','corroborated',
    '正式法律文本；技术结论仍需核对适用范围和版本。'
),
(
    'cwevidence_lvd_current','cwstd_eu_lvd_2014_35','cwstdv_eu_lvd_2026_05_30',NULL,
    'official_consolidated_text','EUR-Lex','Directive 2014/35/EU · consolidated text 2026-05-30',
    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02014L0035-20260530','2026-07-15T00:00:00+08:00','corroborated',
    '当前合并查阅版本；页面明确说明其本身不产生法律效力。'
),
(
    'cwevidence_lvd_harmonised','cwstd_eu_lvd_2014_35',NULL,NULL,
    'official_guidance','European Commission','Low voltage directive harmonised standards publications',
    'https://single-market-economy.ec.europa.eu/single-market/goods/european-standards/harmonised-standards/low-voltage-lvd_en',
    '2026-07-15T00:00:00+08:00','corroborated',
    '欧盟委员会对 LVD 协调标准公报发布入口的官方说明；汇总表仅供信息参考。'
);

INSERT OR IGNORE INTO schema_migrations(version) VALUES(4);
