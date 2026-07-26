# 当前状态

更新时间：2026-07-26（Asia/Shanghai）

## 2026-07-26 持续执行基线

本节是当前权威检查点；下文保留的 2026-07-17 至 2026-07-22 数字用于解释演进过程，若与本节冲突，以本节和实时 owner-only 数据库为准。

- 长期交付目标保持 `Active`，总体完成定义没有缩小：必须用真实项目证明“法规 → Checklist → 执行/测试/偏差 → 复盘 → 技术签字 → Gate”，不能用页面、迁移或测试数量代替业务验收。
- 12:43 通过唯一入口 `python3 scripts/run_certification_refresh.py` 完成最新只读候选刷新：上游当前可见 536 个群、62,912 条消息、3,331 条文档、4,289 个文档证据块和 6 条“我的未完成任务”；实际扫描 62,277 条消息，得到 101 个候选群、706 条候选消息、39 份候选文档和 0 个候选任务。输出仍为 `candidate_only`，`feishu_write=false`、`upstream_write=false`。
- 认证接管台已增加透明、可撤销的“首批人工核对范围”，只复用现有“高信号 + 有候选特异文档”筛选合同；12:43 最新实时范围为 14 个候选群。该入口不改变候选状态，不生成评分或推荐，也不确认项目适用性；高信号群、文档和任务的实际人工归并仍未完成。
- 候选刷新覆盖到 2026-07-26 12:26 的消息和 2026-07-23 18:22:58 的文档。上游健康报告更新时间为 2026-07-26 12:40:54，状态已从旧快照的 `critical` 变为 `warn`；实时连接器为 `healthy / available`。`认证&知识产权` 空间在旧同步配置中仍为 `enabled=false`，因此本地候选仍不能称为认证资料全量。
- 实时领域库已为 schema v50，`quick_check=ok`、外键异常 0。法规目录现有 10 个 `corroborated` 对象、17 个版本、69 个有来源别名、18 条法规证据引用、14 个原文资产和 21 条条款文本；14 个原文资产中 9 个可用、5 个需许可、0 个待来源核验。全部 10 个法规对象的产品适用性仍为 `unassessed`。
- 实时监控表有 81 个目标：80 个 `active_test`、1 个 paused；80 个目标已有 last-good。2026-07-26 09:09 的 `--no-send` 回执 `cwrun_d9f123813274e01fd97b` 为 `success`，当时 76 项按频率延后，实际抓取、新快照、新变化、通知预览、外部写入均为 0，`upstream_write=false`、dispatch/readback 均未尝试；此后新增的 `NSF/ANSI 4-2024`、`GB/T 15706-2012`、`GB/T 16856-2015` 和 `UL 197 Edition 10` 只走逐项启用与单目标首抓，不改写该历史运行回执。
- 实时结构化来源为 16 个：11 个 `healthy / records_sampled / api_verified`，5 个 `partial / metadata_only / screen_observed`。
- 正式认证项目、Checklist 草稿、审核发布模板、项目 Checklist、执行记录、复盘建议、周度覆盖复核和人工条件查询回执仍全部为 0；项目控制能力存在，不代表真实业务已经使用或验收。
- 12:26 待整理线索页新增“首批人工核对范围”入口，透明组合“高信号 + 有候选特异文档”两个既有条件；12:43 最新数据从 101 个候选收敛到 14 个可先核对对象。入口明确说明高信号只代表规则命中强度，不评分、不推荐、不判断适用性，并可一键撤销；最多三项并排比较、查看证据、准备试点草稿和双确认建档的既有链路保持不变。正式项目仍为 0。
- 13:01 候选列表已接入本机核对进度，显示并可筛选 `未开始 / 草稿 / 待人工确认 / 证据已变化 / 已建立项目`。状态由本地草稿审计、候选快照哈希和本地项目记录派生；已建档优先于证据变化，证据变化优先于待确认。当前 101 个候选全部为 `未开始`，本地核对记录和正式项目均为 0；筛选不会创建项目或代判适用性。
- 13:37 核对进度链补齐候选消失后的列表回放：单次列表请求只读取、规范化一份不可变 intake 投影；已经保存核对记录但从当前投影消失的候选会以 `candidate_available=false / stale` 出现在默认列表和“证据已变化”筛选，完整历史上下文只为当前分页可见项加载。普通候选、历史核对记录和已建项目分别进入当前证据页、`/review` 回放页和项目页；历史项不能加入当前候选比较，已选择项中有一项失效也不会清空其他比较卡。当前实库仍为 0 条核对记录，因此该边界由隔离测试数据证明，不冒充真实历史候选已出现。
- 13:50 首个真实试点人工验收已形成可执行 Runbook 和 Obsidian 待办投影。真实浏览器只读试跑验证了“一键进入 14 项首批范围 → 三项 URL 持久化比较 → 比较卡原始证据 → 候选详情晋升阻断 → 草稿入口”的路径，并停在任何保存动作之前；复核后核对记录和正式项目仍为 0。Runbook 把只读试跑、责任人三态决定、版本化草稿和双确认建档分成四个独立门，不把页面可用性冒充真实试点已经建立。
- 本轮验证为生产构建及 bundle 预算通过（入口包 258,783 / 327,680 字节）、Python 109 项完整回归通过、前端 48 项 Playwright 完整回归通过。认证候选 7 个专项场景覆盖真实数据、文档筛选、核对进度、消失候选点击回放、正式项目后引导、透明首批范围与并排比较；进度工具栏在 1024px 为两列、768px/390px 为单列且全路由 390px 页面横向溢出为 0。`8765` 常驻 API 已按固定入口重启到当前工作树，实时回读为 101 个候选、首项 `candidate_available=true / not_started`、正式项目 0、上游写入和外部写入均为 0，页面 HTTP 200。
- 13:05 已为当前 schema v49 创建新的 owner-only `compliance-watch-backup/v2` 完整备份并完成独立校验、隔离恢复演练：169 个文件、60,512,118 字节、3 个固定可选组件齐全、缺失引用 0、数据库完整，169 个文件全部恢复复核；隔离区已清理，`restored_to_live=false`、上游写入和外部写入均为 0。live 库复核仍为 schema v49、`quick_check=ok`、外键异常 0，核对记录和正式项目均为 0。
- 14:18 依据国家标准全文公开系统的 [GB 4706.1-2005](https://openstd.samr.gov.cn/bzgk/gb/newGbInfo?hcno=EBFC09A41682AC72F3F5216DBA619A40) 与 [GB/T 4706.1-2024](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=599CF7EBF5F1D87E8C40C84FFDFE8D98) 单项页面完成 schema v50 权利边界收敛：两者均为采标标准，官方明确因版权保护不提供文本阅读服务，因此两条原文资产从 `source_review_required` 收敛为 `license_required`。迁移不生成本机文件，路径、SHA-256、字节数和抓取时间保持空值，API `content_url=null`；两个版本的产品适用性仍为 `unassessed`，不会因权利状态变化自动适用。
- 14:29 在不改写公司候选来源的前提下，使用内容指纹把公司清单中的 `GB 4706.1-2005` 第三方线索逐条绑定到已核验并已有 last-good 的全国标准信息公共服务平台官方题录入口。公司 87 条候选的确定性监控覆盖由 35 条增至 36 条，待核验官方来源由 44 条降至 43 条，另有 4 条待发现实际来源、4 条待获取或购买资料；该关系不把第三方线索升格为正式法规对象，也不确认产品适用性。
- 14:34 同样逐条核对 `GB 4706.52-2008` 的标准号、名称、现行状态及 `GB/T 4706.52-2024` 自 2026-08-01 全部替代关系，并把内容指纹仍一致的公司候选 `cwcompany_normative_0067` 连接到已存在的精确官方题录监控入口。确定性监控覆盖继续增至 37 条，待核验官方来源降至 42 条，待发现和待获取/购买仍为 4 / 4；没有新建抓取目标、确认产品适用性或改变外部状态。
- 14:35 两条内容指纹/公共 URL 定向回归与 109 项 Python 完整回归均通过；实时 API 保持 87/87 计数守恒，两条目标线索均为 `third_party_lead / automatic_last_good`，且 `source_reference_exposed=false`、`private_locator_exposed=false`、`product_applicability_confirmed=false`、`upstream_write=false`。本切片没有新增抓取、数据库迁移、上游写入或外部发送。
- 14:49 对公司资料中的 `NSF/ANSI 4-2024` 完成严格版本核验：ANSI 官方题录确认它是历史版、由 2025 版修订且正文需购买；NSF 官方发布记录确认 `NSF/ANSI 4-2025` 已发布。ANSI 题录对本机自动抓取返回 403 后，系统没有伪装浏览器或绕过限制，而是保留 ANSI URL 作为人用证据，并把抓取端点显式切换到同一标准发布方的 NSF 后继发布记录。单目标重试为 HTTP 200，形成 1 个 owner-only last-good、0 个变化事件、0 个外部写入；规范化内容仅含公开发布元数据，不含标准正文条款。
- 同期独立复核 `GB/T 15706-2012` 全国标准信息公共服务平台题录：该标准为推荐性现行标准，2021-12-29 复审结论为继续有效，等同采用 ISO 12100:2010。它与 `NSF/ANSI 4-2024` 都只通过 opaque 候选 ID、当前内容指纹和精确公共官网 URL 进入交叉表，不按名称相似建立关系，不确认产品适用性。
- 14:53 当前监控目录为 43 条路径、70 个表内官方入口，其中 68 个非人工查询入口均已建立 last-good；连同可信目录复用源，运行库共有 79 个目标、78 个 active-test last-good 和 1 个历史 paused 目标。公司 87 条候选的实时投影守恒为 39 条自动 last-good、40 条待核验官方来源、4 条待发现实际来源、4 条待获取或购买资料，候选晋升和适用性确认仍为 0。
- 14:51 通过唯一入口 `python3 scripts/run_certification_refresh.py` 重新生成私有候选投影：706 条候选消息、101 个候选群、39 份候选文档、0 个候选任务，`feishu_write=false`。常驻 `8765` 随后按当前工作树重启，实时健康为 `healthy`、schema v50、`upstream_write=false`、`external_delivery_enabled=false`。
- 本切片的目录策略、获取端点、内容指纹交叉和完整 bootstrap 定向回归通过；109 项 Python 完整回归、JSON 解析、`git diff --check`、SQLite `quick_check` 与外键检查均通过。没有前端代码或 API 合同变更，因此未重复运行上一检查点已经通过的 48 项 Playwright。
- 15:01 全国标准信息公共服务平台的 [GB/T 16856-2015](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D809BBD3A7E05397BE0A0AB82A) 页面确认该风险评估实施指南为现行推荐性国家标准，2021-12-29 复审结论为继续有效，全部代替 `GB/T 16856.2-2008`，并修改采用 ISO/TR 14121-2:2012。公司候选 `cwcompany_normative_0076` 保持 `company_material_review`，只通过当前内容指纹绑定到这一精确官方题录，不确认产品适用性。
- 第 44 条路径已通过固定入口逐项启用并形成 1 份 owner-only last-good，变化事件为 0。当前目录为 44 条路径、71 个表内官方入口，其中 69 个非人工查询入口均有 last-good；运行库有 80 个目标、79 个 active-test last-good 和 1 个历史 paused 目标。公司 87 条投影守恒为 40 条自动 last-good、39 条待核验官方来源、4 条待发现实际来源、4 条待获取或购买资料；109 项 Python 完整回归、SQLite `quick_check`、外键检查、页面 HTTP 200 和实时 API 回放通过，候选晋升、适用性确认、上游写入和外部发送仍为 0。
- 15:03 UL Standards & Engagement 的 [UL 197 Edition 10 官方题录](https://www.shopulstandards.com/ProductDetail.aspx?UniqueKey=37415) 显示状态为 `ACTIVE`，2020-07-10 发布、2023-04-07 最近修订。公司候选 `cwcompany_normative_0002` 仍绑定原始内容指纹，不把 2023 修订日期自动改写成公司采用版本，也不确认产品适用性。
- 第 45 条路径仅保存 UL 官方公开元数据、版本日期与哈希，不抓取或保存受版权保护的标准正文。目标经唯一入口逐项启用，真实首抓 HTTP 200，形成 1 份 owner-only last-good、0 个变化事件、0 个外部写入。当前目录为 45 条路径、72 个表内官方入口，其中 70 个非人工查询入口均有 last-good；运行库有 81 个目标、80 个 active-test last-good 和 1 个历史 paused 目标。公司 87 条投影守恒为 41 条自动 last-good、38 条待核验官方来源、4 条待发现实际来源、4 条待获取或购买资料。
- UL 路径的三个定向合同测试和 109 项 Python 完整回归通过；JSON、`git diff --check`、SQLite `quick_check`、外键检查与实时 API 回放通过。实时 API 只暴露 opaque 候选 ID 与证据就绪状态，不暴露私有 locator，不确认候选晋升或产品适用性。
- v50 应用前先通过唯一入口创建 schema v49 owner-only 完整恢复点，并完成独立校验与隔离恢复演练：169 个文件、60,512,118 字节、3 个固定可选组件齐全、缺失引用 0、数据库完整，169 个文件全部恢复复核；`restored_to_live=false`，上游和外部写入均为 0。随后 live 库成功迁移到 schema v50，`quick_check=ok`、外键异常 0。
- 当前共有 46 份本机备份、701,358,668 字节；保留策略尚未配置，因此 46 份全部保护，删除候选 0、异常备份 0、未受管目录 0。本轮没有执行真实恢复或备份清理，也不替责任人决定保留周期。
- 交付路线图已把“能力状态 / 完成时证据快照 / 实时运营状态”分层：路线图保留技术切片的验收历史，所有当前对象数、运行结果和真实业务计数只在本文件维护；旧的目标数、调度未开始和周度范围描述不再冒充当前事实。
- Git 仍使用本地功能分支 `feat/regulation-bilingual-compare`；本轮只形成可回滚本地检查点，整个功能分支尚未推送或合入 `main`。不得把本地文件或功能分支存在等同于正式发布验收。

## 当前持续执行目标

完整、可直接重新提交的长期目标与逐阶段验收清单见 [认证业务产品持续交付目标](plans/2026-07-17-认证业务产品持续交付目标.md)。执行语义已经明确为持续推进；每小时 heartbeat 只负责总结，不是工作启动器、暂停点或停止条件，总结后继续当前最高价值工作。

P2 首个纵向切片已经完成并通过完整回归：专用 Checklist 原件目录固定覆盖 `04.Checklist`、DVT、DVT2、EVT-2；DVT、DVT2、EVT-2 三张真实 Sheet 可在产品内逐项浏览，并按关键词、领域、模块和状态筛选。2026-07-17 的真实只读烟测再次确认三张表均为同一 7 列、42 项骨架；DVT2 是 42 项状态全部尚未填写，不是缺行。行内容只在请求期间读取，不写数据库或私有清单；附件/链接值不进入浏览器，飞书写入、外部发送和业务状态自动变化均为 0。

P3 现已完成“原件 → 草稿 → 审核发布 → 固定项目副本 → 逐项执行 → 复盘建议 → 建议审核 → 连续模板修订”的首个完整产品闭环。schema v32–v36 依次保护原件重核、发布链、项目副本、执行版本与 confirmed HTTPS 数据库硬门；schema v37 新增绑定终态执行版本的不可变复盘建议、单次人工审核、最新模板基线上的人工修订草稿和连续 `vN+1` 发布。无实质变化、未审核建议、重复消费、版本漂移和数据库直写绕过均 fail-closed；模板新版本永远不改变历史版本或既有项目副本。复盘仍不会自动创建风险/NCR、完成签字或批准 Gate。当前真实库仍为 0 份草稿、0 个审核决定、0 份已发布模板、0 个项目、0 份项目 Checklist、0 条执行记录和 0 条复盘建议；系统没有代用户做业务判断。P4 首批法规覆盖见下文；真实项目验证继续等待责任人选择。

P4 法规目录已于 2026-07-19 推进到 schema v46：现有 8 个可信对象、14 个可信版本、55 个有来源别名、15 条官方来源证据、5 条可靠 LVD 条款、5 份非 rejected 解释草稿和 1 条对象关系。schema v45 建立版本绑定的 owner-only 原文资产；schema v46 新增 `GB 4706.52 / GB/T 4706.52` 与 `IEC 60335-2-36` 两个商用烹饪设备安全对象，并把公司 87 条候选线索与正式目录分层。公司已找到 3 份版本明确的授权副本；只有权限、路径、PDF 格式、SHA-256、可信法规对象归属全部通过时才计入“可直接引用原文”。页面现可展开完整甄别聚合：3 份可直接引用、19 条公司资料待核对、19 条官网线索待核验、29 条第三方线索、12 条仅有名称、5 条缺失或待购买；并可逐条按标准号、名称、国家、领域和状态筛选全部 87 条候选。逐条接口固定不返回来源地址、原始行号、文件 token、私有 locator、原始文件名或正文，只有 3 条已核验项提供本机原文入口。公开法律文本只从固定官方域名缓存，受版权标准不绕过付费墙。schema v42–v44 的规则/公告拆分、证据范围和稳定身份硬门保持不变；candidate/rejected 内容仍不进入普通目录。GB/T 4706.1-2024 与 GB/T 4706.52-2024 在 2026-08-01 前固定为即将实施。所有对象继续为 `applicability_status=unassessed`，原文可读不替任何产品确认适用性，完整决定见 [ADR-033](decisions/ADR-033-evidence-scoped-normative-inspection-foundation.md)、[ADR-034](decisions/ADR-034-owner-only-normative-originals-and-company-coverage.md) 和 [ADR-039](decisions/ADR-039-locator-free-company-normative-screening-worklist.md)。

法规本地存储已于 2026-07-20 补齐恢复保护：备份格式升级为向后兼容的 `compliance-watch-backup/v2`，只按备份 SQLite 的 `available` 资产引用收录原文，并逐份校验固定目录、owner-only 权限、大小和 SHA-256；公司法规资料甄别清单作为时间点可选组件一起恢复。当前 schema v47 完整备份 `cwbackup_d529d20fe15ee5b94857` 共 169 个文件、60,441,413 字节，覆盖数据库、公司甄别清单、9 份法规原文及 74 份抓取 last-good；独立校验与隔离恢复演练均成功，`missing_referenced_files=0`、`completeness=complete`、`restored_to_live=false`，上游写入和外部写入均为 0。旧 v1 包若已登记可用原文但没有正文角色，会被明确拒绝冒充完整恢复点。完整决定见 [ADR-037](decisions/ADR-037-owner-only-normative-original-backup-and-restore.md) 与 [ADR-045](decisions/ADR-045-fifth-reviewed-china-fcm-and-rohs-source-expansion.md)。

2026-07-20 法规监控已从“策略目录”推进为完整运行范围：已核验表扩为 42 条路径和 68 个唯一官网入口，并把可信法规目录中 8 个已核验但未入表的官方来源直接复用到同一抓取、快照和 Diff 链。当前运行范围共 76 个入口：74 个非条件查询入口已全部幂等建立真实目标并形成 owner-only last-good；schema v47 为 2 个条件查询入口补齐只追加最小回执、30 天到期状态和人用保存入口，当前真实库 0 条回执，两个入口均忠实显示“待首次人工复核”，系统没有代责任人执行查询。当前 74/74 个自动目标均有 last-good、最近受阻入口为 0；所有替代端点都保留原人用证据 URL，未绕过登录、反自动化或版权限制。FDA 人用页面对本地监控返回 404 后，系统只切换到美国官方 eCFR XML API 的 21 CFR Part 174 与 Part 186，没有伪装浏览器。页面和 API 已把监控 last-good、人工复核状态与本机可读法规原文分开统计，公司授权 PDF 不再冒充抓取基线；每份可用 last-good 可从法规页或来源详情打开完整性校验后的本机规范化内容，浏览器不执行抓取 HTML。日常 `run --no-send` 中成功目标按每日/每周/每月频率到期，失败目标一天退避后重试；已有 ETag/Last-Modified 时发送条件请求，HTTP 304 记录成功但不重复保存正文。06:49 幂等 bootstrap 已复用 74 份 last-good，新增抓取为 0。Codex 本地自动化已配置为每天 09:00 运行唯一入口，同时汇报人工入口状态，但固定不自动查询或代填回执；首个调度时点尚未到达。决定见 [ADR-035](decisions/ADR-035-verified-regulation-monitoring-coverage-catalog.md)、[ADR-036](decisions/ADR-036-reviewed-scope-bootstrap-and-cadence-aware-monitoring.md)、[ADR-038](decisions/ADR-038-append-only-manual-normative-query-receipts.md)、[ADR-041](decisions/ADR-041-first-reviewed-company-official-source-expansion.md)、[ADR-042](decisions/ADR-042-second-reviewed-company-official-source-expansion.md)、[ADR-043](decisions/ADR-043-third-reviewed-company-official-source-expansion.md)、[ADR-044](decisions/ADR-044-content-bound-reviewed-company-official-source-crosswalk.md) 和 [ADR-045](decisions/ADR-045-fifth-reviewed-china-fcm-and-rohs-source-expansion.md)。

当前实现新增法规监控、法规原文备份和人工条件查询回执的定向回归，覆盖可信目录复用、39 个目标完整/幂等铺开、按频率延后、人工目标跳过、官方 XML 净化、v2 原文恢复，以及人工回执的确认门、到期、幂等、不可变和最小审计。2026-07-20 04:30 当前验证基线为 103 个 Python 测试、TypeScript/生产构建与 bundle 预算、39 个 Playwright 浏览器场景全部通过；入口包 258,565 字节，低于 327,680 字节预算。法规浏览器回归使用已确认空闲的独立端口启动当前代码，测试配置默认拒绝 `reuseExistingServer` 复用旧进程。live schema 为 v47；上游写入和外部发送均为 0。

2026-07-20 04:55 新增公司法规资料逐条甄别安全接口与法规页工作清单后，live 回放为 87/87 条、3 条可直接引用、3 个本机原文入口，禁返字段检查为 0，产品适用性确认和上游写入均为 0。接口与页面支持名称/标准号和六类状态筛选，390px 无页面级横向溢出；FastAPI 响应模型、OpenAPI 和 TypeScript 合同仅公开规范化业务标签。103 个 Python 测试、生产构建与 258,565 / 327,680 字节入口预算、39 个 Playwright 场景全部通过，SQLite `quick_check=ok`、外键检查 0 项，`git diff --check` 通过。完整边界见 [ADR-039](decisions/ADR-039-locator-free-company-normative-screening-worklist.md)。

2026-07-20 05:07 在同一只读接口中补齐“87 条公司候选 → 已核验监控范围”的逐条确定性交叉表。关系只来自完全相同的已核验官网 URL，或已登记公司原文绑定的可信法规对象；标准号、名称、国家和领域相似不建立关系。真实 owner-only 回放保持 87/87 条计数守恒：3 条已确定性关联自动监控且有 last-good，67 条待核验官方来源，12 条待发现实际来源，5 条待获取或购买资料，监控映射未知为 0。页面新增监控准备筛选、逐条状态和有界入口/last-good 计数，但不返回命中 URL、监控目标 ID、私有 `source_ref`、行号、token、locator 或正文。103 个 Python 测试、FastAPI 模型、OpenAPI/TypeScript 合同、生产构建、258,565 / 327,680 字节入口预算和 39 条 Playwright 场景全部通过；完整 Playwright 使用已确认空闲的 38765/34173 本机端口启动当前工作树，390px 继续无页面级横向溢出。SQLite `quick_check=ok`、外键检查 0 项、`git diff --check` 通过。上游写入、外部发送、候选自动晋升和产品适用性确认均为 0。完整边界见 [ADR-040](decisions/ADR-040-deterministic-company-normative-monitoring-crosswalk.md)。

05:12 通过唯一入口再次真实执行 `compliance-watch run --no-send`：本周期 41 个现有活动目标全部按各自频率延后，目标访问、快照、变化、通知预览和外部写入均为 0；运行回执为 `cwrun_99606817268d7592c78d`，`dispatch_available=false`、`dispatch_attempted=false`、`readback_status=not_attempted`、`upstream_write=false`。这证明当前调度不会为“每天运行”重复访问未到期官网；每天 09:00 自动化的首个计划时点仍未到，需在该时点后核对自动任务自身回执。

05:27 完成公司官网候选第一批核验扩围：加拿大 ISED 三份 RSS 与欧盟 Directive 84/500/EEC 已进入已核验表；Regulation 10/2011 新增 2026-02-23 当前合并版，公司 2023-08-31 线索继续标为待核验而未被静默替换。真实回放为 26 条路径、38 个表内入口、46 个运行入口、44/44 个自动 last-good；87 条公司候选中 8 条确定性关联并已有 last-good，62 条待核验官方来源、12 条待发现实际来源、5 条待获取或购买资料。首次联网回执 `cwrun_74fab511400ae0682fd9` 为 5/5 成功、5 份新快照、0 变化、0 通知、0 外部写入；幂等回执 `cwrun_dcfe212c18f7a6887446` 复用 44 份基线且网络访问为 0。完整备份 `cwbackup_0af93ef4a8d28531eba4` 覆盖 111 个文件、44,444,048 字节，0 缺失引用，并通过独立校验与隔离恢复演练，`restored_to_live=false`。

05:59 完成公司官网候选第二批核验扩围：工信部无〔2021〕129号、台湾 LP0002、韩国 KS X 3123、日本告示第370号和印尼食品包装法规进入版本链监控；发现 LP0002 公司链接过时、KS X 3123 已修订、日本主管入口移交消费者厅、PERBPOM No. 11/2026 已废止公司 No. 20/2019。真实回放为 34 条路径、51 个表内入口、59 个运行入口、57/57 个自动 last-good；87 条公司候选中 16 条确定性关联并已有 last-good，54 条待核验官方来源、12 条待发现来源、5 条待获取或购买。经审核替代端点回执 `cwrun_80890909f62e46da8b75` 为 3/3 成功，幂等回执 `cwrun_43361f8c2877bbdb4d48` 复用 57 份基线且网络访问为 0。完整备份 `cwbackup_98b4b3996b976f48e952` 覆盖 136 个文件、51,252,648 字节，0 缺失引用，并通过独立校验与隔离恢复演练，`restored_to_live=false`。完整边界见 [ADR-042](decisions/ADR-042-second-reviewed-company-official-source-expansion.md)。

06:08 通过唯一入口执行扩围后的 `compliance-watch run --no-send`：59 个现有活动目标全部按各自频率延后，目标访问、快照、变化、通知预览和外部写入均为 0；运行回执 `cwrun_91cda4002c05ba91bfcb` 明确记录 `dispatch_available=false`、`dispatch_attempted=false`、`readback_status=not_attempted`、`upstream_write=false`。这证明每天调度不会无视目标频率重复抓取。

06:18 完成公司官网候选第三批核验扩围：FDA 食品接触材料组分监管状态、ETSI EN 300 440 版本链和韩国 MFDS 器具/容器/包装标准进入同一监控链。真实回放为 36 条路径、56 个表内入口、64 个运行入口、62/62 个自动 last-good；87 条公司候选中 19 条确定性关联并已有 last-good，51 条待核验官方来源、12 条待发现来源、5 条待获取或购买。ETSI/MFDS 3 个入口直接抓取成功；FDA 2 个页面返回 404 后改用经审核的美国官方 eCFR XML API，回执 `cwrun_634fd07143f20a5ddf0a` 为 2/2 成功。幂等回执 `cwrun_5abd96f933d6657f308c` 复用 62 份基线且网络访问为 0。完整备份 `cwbackup_a8c335d49cebbb4caafc` 覆盖 146 个文件、52,148,328 字节，0 缺失引用，并通过独立校验与隔离恢复演练，`restored_to_live=false`。完整边界见 [ADR-043](decisions/ADR-043-third-reviewed-company-official-source-expansion.md)。

06:34 完成公司官网候选第四批核验扩围：Directive 2006/42/EC、Regulation (EU) 2023/1230、加拿大 ICES-001 Issue 5 和 ICES-003 Issue 7 进入同一监控链。新增内容指纹绑定的逐条官网复核层，不改写公司文件夹/第三方来源，也不按名称相似关联；公司线索中的 `2023/123` 已明确为编号缺位，正式法规为 2023/1230。真实回放为 40 条路径、64 个表内入口、72 个运行入口、70/70 个自动 last-good；87 条公司候选中 23 条确定性关联并已有 last-good，47 条待核验官方来源、12 条待发现来源、5 条待获取或购买。首次受限网络运行留下 8 个 DNS 失败，随后获准联网回执 `cwrun_15283a404eeda8efe097` 为 8/8 成功、8 份新快照、0 变化、0 通知、0 外部写入；幂等回执 `cwrun_8a0bcb2a7ee047f26951` 复用 70 份基线且网络访问为 0。完整边界见 [ADR-044](decisions/ADR-044-content-bound-reviewed-company-official-source-crosswalk.md)。

06:49 完成公司官网候选第五批核验扩围：国家卫健委 2016/2023/2025 三批食品安全国家标准公告与 `GB 26572-2025` 全国标准信息平台元数据进入同一监控链。公告只证明标准号、名称和发布批次，不冒充标准正文；`GB 26572-2025` 只监控公开元数据，不抓取受版权保护正文。真实回放为 42 条路径、68 个表内入口、76 个运行入口、74/74 个自动 last-good；87 条公司候选中 35 条确定性关联并已有 last-good，44 条待核验官方来源、4 条待发现来源、4 条待获取或购买。首次受限网络运行保留 4 个 DNS 失败，随后 `cwrun_3160a15a156468e16e7c` 完成剩余 3/3 官网基线，幂等回执 `cwrun_7f6d9a5257faab94a7c7` 保持 74 份 last-good 且 0 新抓取、0 新快照、0 变化、0 通知、0 外部写入。完整备份 `cwbackup_d529d20fe15ee5b94857` 覆盖 169 个文件、60,441,413 字节，0 缺失引用，并通过独立校验和隔离恢复演练，`restored_to_live=false`。完整边界见 [ADR-045](decisions/ADR-045-fifth-reviewed-china-fcm-and-rohs-source-expansion.md)。

本轮收口验证为 104 个 Python 测试、TypeScript/生产构建、258,565 / 327,680 字节入口包预算和 39 个 Playwright 浏览器场景全部通过；浏览器回归使用独立 38903/38904 端口启动当前工作树，没有复用 8765 旧服务。live SQLite `quick_check=ok`、外键检查 0 项，`git diff --check` 通过。项目法规表与 Obsidian 知识库副本 SHA-256 均为 `dc78202fc347b1063d7c00a8463db0f458255c5a7916122bd394293fa6fb062c`，字节一致，Vault 文件权限为 `0600`。

P6/P7 的周度运行留痕已于 2026-07-17 10:28 推进到 schema v40：`/compliance-watch/digests/weekly` 在不改变临时周摘要的前提下新增独立“监控覆盖复核”。服务端把周窗口、当前激活来源/目标及版本、同周最新非演练真实运行、逐目标抓取、变化数和外部写入数绑定为稳定快照；只有完整覆盖、范围在运行后未变化、变化为 0、外部写入为 0 时，人工才可选择“本周范围内未发现需处理变化”。同周新运行或范围变化后旧版本自动显示过期。10:56 的 schema v41 加固进一步把排序后的变化事实指纹纳入快照，表单任一业务字段变更都会立即撤销双确认，数据库镜像结论/周窗口/ID 约束，审计只保留结论与正文/原因哈希；历史列表不再批量传输完整内部快照，周窗口查询也已使用对齐索引。当前周有 2 个已记录误报事件（1 个受控演练、1 个 NSF 相对时间计数噪声）、0 个可选回顾项，因此只能记录“需要后续跟进”，不能把零可选项冒充无变化。复核仍不发送、不确认法规适用性、不完成签字或 Gate，完整决定见 [ADR-032](decisions/ADR-032-versioned-weekly-monitoring-coverage-review.md)。

11:16 的 P7 接入诊断加固让“系统运营健康”页直接说明降级原因和操作者下一步：上游健康 JSON 只被归纳为本仓库固定的 `attention_reason` 与有界 critical 数量，任意检查详情、路径和值都不会进入系统健康 API 或浏览器。当前真实回放仍忠实显示工作管理 `degraded / partial`，并说明需在上游处置后重新生成健康报告；本仓库没有把自命中告警忽略、改绿或跨仓库修复。

12:01 再次通过唯一入口执行 `compliance-watch run --no-send`：2/2 当时的当前目标抓取成功，0 失败、0 新快照、0 新变化、0 通知预览、0 外部写入；dispatch 不可用且未尝试，readback 未尝试。随后监控范围扩大为 39 个自动目标并完成全量 last-good，当前周又新增 1 个已审计的 NSF 相对时间计数误报；因此旧覆盖复核快照不能冒充当前 39 目标完整周期，复核记录仍为 0。

## 产品方向纠偏

用户已再次明确：问题不是页面格式或视觉风格，而是前端文字内容与交互仍偏向机器。法规检索和 Checklist/认证经验沉淀必须成为系统最先可见、最容易使用的核心能力；证据链、哈希、receipt、locator、API 和编排只能退到后台管理、诊断或按需展开区域。普通页面必须先展示真实资料、下一步和缺口，而不是展示系统如何证明自己可靠。

本轮已把产品目标从“在前端展示证据链、数据来源和运行编排”纠正为“让认证人员直接完成工作”。主顺序固定为：

1. 查法规、标准、版本和官方来源；
2. 找 Checklist、测试整改、报告证书、审厂一致性和历史项目经验；
3. 推进认证项目，直接看到负责人、下一步、卡点和待签事项；
4. 跟踪法规变化并协作处理；
5. 只有管理和诊断页面才展开来源、运行、备份和内部技术状态。

第一批前端已完成：主导航按“常用工作 / 跟进与协作 / 管理与设置”重排；首页提供“查法规与标准 / 看 Checklist 原件 / 推进认证项目”三个直接入口；法规页改为国家、市场、认证项目和标准号导向；Checklist 原件与经验检索拆成两个清晰入口；首页的系统健康和来源细节默认折叠；常用状态不再直接显示 `degraded`、`false_positive` 等内部枚举。

第二、三批前端已完成：法规版本列表、版本对照、法规变化、周度回顾和通知草稿不再把 Slice、hash、Diff、last-good、Outbox、external write 或 fail-closed 作为普通页面主叙事；周度回顾不再显示内容哈希。周度监控覆盖复核也只展示监控目标、真实运行、变化、阻断原因和人工下一步，内部哈希与 ID 不进入普通页面。待整理线索和认证项目改用“资料可用性、建档、阶段状态、原始资料、条件不足”等业务表达，晋升原因不再暴露内部代码，建档来源默认折叠；配置基线、项目资料、重复资料、不符合项、行动计划、测试运行和签字协作中的内部 ID、快照、映射、不可变、项目令牌、WBS、NCR、身份和副作用说明也改为人能理解的业务结果。评审收敛进一步修正了法规变化操作值、条款最小摘要来源边界、项目/不符合项状态翻译和同名来源资料的可区分标签，并把重复的本机操作人说明与保存结果回执抽为共享组件。通知内容与接收范围详情也已补齐加载、缺失、失败、受限状态。

2026-07-21 法规检索页已按认证工程师任务链重构：首屏改为独立主搜索、市场/产品/领域/认证项目/版本/适用性/证据条件与快捷检索，完成检索后以高密度表格展示真实版本、状态、官方来源、生效和核验时间，并可在右侧抽屉查看版本轨迹、官方证据、条款、适用性四层结构及关联对象。公司历史资料仅在显式勾选后进入结果并固定提示未完成官方版本和适用性核验；运行范围、自动监控和 last-good 不再进入法规检索主页面，底部只保留业务化“数据覆盖与可信度”及管理页跳转。现有接口仍缺结构化产品/领域/认证项目字段，以及法规加入 Checklist、关联项目、保存适用性结论的写入能力；页面已明确标注这些缺口并提供真实工作入口，不伪造保存成功。1440px 首屏与详情抽屉视觉验收、390px 无整页横向溢出、错误脱敏和 8 条专项浏览器回归均已通过；截图位于 `reports/private/compliance-watch/regulation-search-redesign-desktop.png` 与 `reports/private/compliance-watch/regulation-search-redesign-detail-drawer.png`。

2026-07-22 法规检索已支持条款级原文与中文逐条对照：schema v48 新增 `normative_clause_texts`；列表返回 `bilingual_clause_count`；`GET /api/v1/normative-documents/{document_id}/clause-texts` 按条款排序返回双语文本与译文状态；检索结果与详情抽屉在有对照文本时提供“查看原文对照”。演示样例覆盖 EU LVD 与 EU RoHS，中文均为机器参考译文并显式标注未经确认；官方中文法规走单栏展示。导入通道为 CLI `import-normative-clause-texts`。设计边界见 ADR-046。

12:09 的真实 390px 复核进一步把周度覆盖事实卡中的“外部写入”改为“对外发送 / 未发送”，保留原有服务端检测与阻断合同，但不再把内部计数术语放在普通页面首屏。当前实景回放为 2 个目标、最新运行 2/2 成功、1 个本周变化、0 个可选项、未发送，页面横向溢出 0。

12:31 的真实“EMC 测试”检索修复了另一处 P1 信息层级阻断：2 条自动沉淀的 `Codex 对话` 不再排在会议、测试和项目资料之前，也不再占用业务资料或项目证据候选数量。当前返回 20 份业务资料，另有 2 条系统工作记录单独有界返回并默认折叠；桌面和 390px 实景均从真实业务资料开始，窄屏横向溢出 0。系统记录仍可人工展开追溯，没有删除知识沉淀或修改上游。

12:34 的完整验证为 79 个 Python 测试、TypeScript/生产构建与 bundle 预算、30 个 Playwright 场景全部通过；生产和开发依赖审计均为 0 vulnerabilities，OpenAPI 重新导出前后完全一致，SQLite `quick_check=ok`、外键检查 0 项、schema v41，`git diff --check` 通过。两张 owner-only 实景截图已收紧到目录 `0700`、文件 `0600`。

12:42 继续实景核对四个经验入口时发现“报告 证书”和“审厂 一致性”曾被后端按整段字面短语检索，实际业务结果均为 0。现已为这两个预设分类增加显式 `match=any` 合同，并把预设词收敛为“认证报告或认证证书”“审厂或量产一致性”，按主题轮流合并、去重和限量；普通手输搜索仍保持完整短语语义，不启用模糊分或 AI 排名。真实回放分别返回 20 / 14 份业务资料，系统记录继续独立折叠；79 个 Python、生产构建与 bundle 预算、31 个 Playwright 全绿，390px 横向溢出 0。认证报告/证书结果仍缺少标题直达的专用清单，这是上游资料命名与覆盖缺口，不用一般测试报告冒充。

13:00 的真实只读回放进一步清理了 Knowledge Hub 与工作管理事实层中的会议镜像重复：`EMC 测试` 从 31 条收敛为 29 条，`审厂` 从 25 条收敛为 22 条，两组返回均不再有重复标题。折叠只作用于无 HTTPS 回链、跨既定两层、类型为智能纪要或文字记录且标题带明确日期的精确同标题记录，并保留更接近事实源的工作管理引用；一般同名资料仍分别显示。实现没有新增 API 字段、暴露路径或修改上游，定向 Python 回归与独立端口真实 API 烟测通过。

13:04 完整回归为 80 个 Python 测试、TypeScript/生产构建与 bundle 预算、31 个 Playwright 场景全部通过；生产和开发依赖审计均为 0 vulnerabilities，`git diff --check` 通过。经验检索 API 合同没有新增字段，工作管理、Knowledge Hub、飞书和其他外部状态均未修改。

13:07 的报告/证书资料盘点确认：工作管理标题含“报告/证书”的 22 份资料和 Knowledge Hub 的 29 份资料均为测试、研发、分析报告或其知识投影；当前“认证报告 / 认证证书”任一词搜索有 20 条业务提及，但标题明确的认证报告或证书原件为 0。页面现先显示“0 份认证原件”的专用清单和真实缺口，把 20 条相关会议与经验默认折叠，不再用一般测试报告或正文提及制造交付物已存在的印象。该变化不修改检索 API 或上游资料，定向 Playwright 与 390px 无横向溢出检查通过。

13:09 生产构建、258,450 字节入口 bundle 预算和 32 个 Playwright 场景全部通过，`git diff --check` 通过。新增回归明确阻止“认证报告评审会议”等会议标题进入认证原件清单；报告/证书原件清单在桌面与 390px 均无页面级横向溢出。本切片只有前端内容分组和真实空态变化，没有新增依赖、数据库迁移、外部发送或上游写入。

13:15 对“审厂 / 量产一致性”入口使用同一资产口径复核：当前 14 条业务结果中，1 份是标题明确、带 HTTPS 原文的非会议审厂计划，另外 13 条为正文相关经验；系统工作记录继续独立统计。页面现把这 1 份原件置顶，13 条相关会议与经验默认折叠，并复用会议类型与标题前缀双重阻断，避免会议标题冒充原件。定向 Playwright 与 390px 无横向溢出检查通过，没有修改检索 API、上游资料或任何外部状态。

13:17 生产构建、258,450 字节入口 bundle 预算和 32 个 Playwright 场景全部通过，`git diff --check` 通过。原件分类共用同一非会议合同，报告/证书与审厂/一致性两类页面均保留真实 0/1 数量、相关经验折叠和现有只读边界。

2026-07-16 23:26 的真实只读查询中，`Checklist` 返回 17 条相关结果，但不能把它们统称为 17 份 Checklist：其中 3 份是标题直接匹配且可回到飞书原文的 Checklist 原件，分别为 `04.Checklist - 原文`、`3.0 DVT试产checklist`、`3.0 EVT-2试产checklist`；其余 14 条是会议文字记录或纪要中提到 Checklist 的相关经验。页面现已分别显示“Checklist 原件”和“相关经验提及”，原件优先展开，提及内容默认折叠。

本轮先修正了通用检索的可见性与数量口径：经验检索中的 `Checklist` 结果首屏明确显示“3 份 Checklist 原件，另有 14 条相关经验提及”，不会再用 17 条搜索结果冒充完整资产数量。在此基础上，专用原件目录不再依靠搜索排序，固定列出 4 份已知资产；首页和主导航直接进入该目录，经验检索继续承接测试整改、报告证书、审厂和会议案例。

尚未完成：由真实认证人员完成首次草稿、审核、项目引用、执行、复盘和模板修订，而不是用页面或测试数量替代可用性验收；真实试点仍需要公司责任人选择并确认适用范围。首批 6 个法规对象不是完整市场覆盖，后续对象应由真实项目、目标市场和认证路径驱动继续扩充。

## P0 成果保护与当前验证基线

2026-07-17 00:55 已完成一次提交前 P0 审计和全量验证：

- P0 审计起点为 8 个已跟踪修改和 288 个未跟踪文件；私有 `data/private/`、`reports/private/` 和前端依赖/构建产物继续被 Git 忽略。
- 修复了单一入口在进入 `compliance-watch` 分派前强制加载旧工作管理脱敏器的问题；旧依赖缺失时，新产品命令不再被无关模块提前阻断。
- 连接器现在实际执行 `enabled + read_only` 配置门；本地白名单扫描落实排除规则，并拒绝文件或目录符号链接及解析后越界路径。
- loopback 前端不再因浏览器报告“无互联网”而提前拒绝本机 API；实际可达性由同源请求结果决定。
- 该时点回归为 78 个 Python 测试、TypeScript/生产构建与 bundle 预算、29 个 Playwright 场景；入口包 258,450 字节，低于 327,680 字节预算。浏览器回归覆盖周度复核阻断、编辑后确认失效、保存回执、系统健康降级下一步及 390px 页面级无横向溢出，`git diff --check` 通过。
- 该时点 OpenAPI 为 91 个 path，`design/handoff/route-map.yaml` 为 v31/41 条映射，技术基线为 schema v41；SQLite `quick_check=ok`、外键检查 0 项。
- 12:01 时点的唯一入口真实健康回放为 `degraded / partial`：工作管理 3,209、Obsidian 5,366、Knowledge Hub 4,056、本地白名单 600；结构化来源 16 个，其中 11 个 API 已核验；数据库 schema v41，上游写入和外部发送关闭。
- 11:05 经占用检查确认 advisory run lock 未被持有后，再次通过唯一入口执行 `compliance-watch inventory`：4 个连接器共扫描 13,230 条文档，运行 `partial`、错误 0、外部写入 0；随后 `compliance-watch health` 把四个连接器的 `inventory_checked_at` 刷新到当前时点。工作管理仍为 `degraded / partial`，不是本次运行失败，而是忠实继承 2026-07-16 18:28 上游健康报告的 `critical`。只读核对确认该报告唯一 critical 项为凭据扫描器自命中 `scripts/credential_safety.py:19` 的类别常量，报告只记录路径和行号，没有凭据值；本仓库不跨边界改写上游或把它伪装为健康，需由上游按自身入口修复排除规则并重跑健康报告后再刷新。
- 12:01 唯一入口无外发监控再次 2/2 成功、0 新快照、0 新变化、0 通知、0 外部写入；新运行已进入周度覆盖复核快照，但本周既有变化事件仍让“未发现需处理变化”保持阻断。
- schema v29–v43 历史完整备份继续保持可用。2026-07-17 18:02 在 v44 迁移前通过唯一入口新增 schema v43 完整备份 `cwbackup_d0bb8634bd2c140bfa3f`：9 个文件、5,393,096 字节、`complete`、0 缺失引用，manifest 完整性为 `ok`；没有恢复 live 或产生外部写入。迁移后 live SQLite 已升级到 schema v47，`quick_check=ok`、外键异常 0，当前指针、证据范围和父条款错链均为 0，v43/v44 的 7 个新增身份与替换保护触发器以及 v47 人工回执不可变触发器均存在。2026-07-20 04:30 通过唯一入口创建 schema v47 完整备份 `cwbackup_fe24bbc5becbbcf1d8be`，101 个文件、40,934,583 字节、0 缺失引用，独立校验和隔离恢复演练均成功，`restored_to_live=false`、外部写入 0。
- 私有目录保持 `0700`，私有文件已统一为 `0600`；本轮发现的 4 张旧 QA 截图权限漂移已收紧。

2026-07-17 09:01 的 P4 当前验证基线：OpenAPI 仍为 90 个 path，route-map 仍为 v31/41，live SQLite 已迁移到 schema v38；73 个 Python、TypeScript/生产构建、258,450 字节入口包预算和 29 个 Playwright 浏览器场景全部通过，`git diff --check` 通过。08:54 在迁移前创建 schema v37 完整备份 `cwbackup_e3db22f1719559a503bb`；09:00 创建 schema v38 完整备份 `cwbackup_1b4a4fabb7dfbda422b8`，9 个文件、5,257,928 字节、0 缺失引用，独立校验与隔离恢复演练均成功，`restored_to_live=false`。首次并行触发校验与演练时，演练按单运行锁以 `compliance_watch_run_locked` 阻断；顺序重跑成功，没有恢复 live 或产生外部写入。

09:09 的 P0 审查收口基线：live SQLite 为 schema v39，OpenAPI 和生成的 TypeScript 合同前后哈希一致；73 个 Python、TypeScript/生产构建、258,450 字节入口包预算和 29 个 Playwright 浏览器场景再次全部通过，SQLite `quick_check=ok`、外键检查 0 项。schema v39 完整备份 `cwbackup_4df24a4119f531143ddb` 含 9 个文件、5,257,928 字节、0 缺失引用，独立校验与隔离恢复演练均成功，`restored_to_live=false`；默认认证刷新只读扫描 661 条消息、97 个群组、21 份文档、0 个飞书任务，飞书写入、上游写入和外部发送均为 0。

10:28 的 schema v40 当前验证基线：周度覆盖复核已形成独立 GET/PUT 强类型合同、版本化数据库链和人用页面，OpenAPI 增至 91 个 path；75 个 Python 测试、TypeScript/生产构建、bundle 预算与 29 个 Playwright 场景完成回归。真实桌面和 390px 页面均已检查，无页面级横向溢出；当前周 2 个监控目标、最新真实运行 2/2 成功、1 个已记录变化、0 个可选项、0 外部写入，复核记录仍为 0，系统没有代用户留下结论。

10:56 的 schema v41 当前验证基线：周度快照已绑定变化事实指纹，双确认随字段编辑失效，数据库直写非法结论/跨周历史/非法 ID 均被拒绝，业务正文不再复制进审计；四类关键查询的 `EXPLAIN QUERY PLAN` 均命中新索引。77 个 Python、TypeScript/生产构建、258,450 字节入口包预算、29 个 Playwright 和 `npm audit` 0 vulnerabilities 全部通过；当前复核记录仍为 0，没有代用户形成业务结论。

审查还确认两类不适合混入 P0 行为保护提交的后续工程债：数据库读连接和首页候选投影存在重复工作，项目/结构化来源历史响应存在无界增长；监控抓取虽有 HTTPS、官方域和公网 DNS 校验，但 DNS 校验与实际连接之间尚未固定解析结果，不能宣称已消除 DNS rebinding 的竞态。它们需要独立测试与合同设计，不影响当前先推进 P1 的人用页面清理。

## 已完成

- 新仓库已建立项目规则、宪章、认证运营模型、来源证据规则和路线图。
- 已确认旧“工作管理”工程可作为只读上游事实层，包含群消息、文档证据、飞书任务和来源链接。
- 已建立单一只读刷新入口：`python3 scripts/run_certification_refresh.py`。
- 已将用户提供的安规/EMC岗位离职讨论整理为“待核实背景假设”，没有当作当前公司事实。
- 已形成张永彬工作内容与涉及群聊的候选盘点，按人员发言、他人提及、工作主题和来源链接保留在私有派生产物中；该盘点不等于正式职责或技术签字结论。

## Compliance Watch 产品增量

已完成第一条法规监控纵向闭环，并保持单一公共入口：

```text
4 个本机只读连接器盘点
→ 从历史知识发现候选官网并保留最小证据
→ 人工接受官方或机构候选并明确来源角色
→ 为可抓取页面创建 active_test 监控目标
→ 真实 HTTPS 测试抓取形成 last-good
→ 受控第二快照生成确定性 Diff
→ 四层解释（事实/潜在影响/不确定/人工确认）
→ 人工研判
→ 本地通知预览与 payload hash 绑定审核
→ 重跑不重复创建事件或通知
```

Slice 5b 已把 Stitch `weekly_digest_editor` 承接为 `/compliance-watch/digests/weekly`：后端按本地周一至周日窗口有界聚合真实变化事件、通知审核、激活监控和运行成败；受控演练、误报和未完成人工研判的事件固定不可选。页面不生成“Top 5”或影响分，由人工最多选择五项并显式调序，服务端重新校验资格后计算稳定内容哈希。预览只存在于本次响应，不写数据库、不创建审计、不改变事件/通知状态，也没有发布或发送端点。当前周真实回放有 2 个已标记误报事件、0 个可选项；其中 1 个是受控演练，1 个是 NSF 相对时间计数噪声，系统没有用它们填充周报。

Slice 5e 在同页新增独立、可持久化但仍为 owner-only 的“监控覆盖复核”：GET 返回当前覆盖快照、最新人工记录和最多 50 个历史版本，PUT 在同一写事务内重算快照并检查预期版本。无真实运行、范围为空/变化、运行未完整覆盖、存在任一变化或外部写入时，“本周范围内未发现需处理变化”固定不可选；人工仍可显式记录覆盖缺口和下一步。复核版本不可修改或删除，同周新运行或范围变化后旧记录显示过期。它不持久化周摘要预览，也没有发布或发送路径。

Slice 5c 已把通知控制推进为 schema v26 的本地 Outbox 与零副作用发送前复核：只有已批准、非演练的正文才能从固定 allowlist 准备 Outbox；目标/范围必须独立经历 `draft → reviewed → approved`，每步绑定 payload hash、目标配置版本/指纹和乐观并发版本。`/compliance-watch/notification-outbox/:outboxId` 可回放服务端检查、不可变审核履历和 `blocked` preflight receipt。当前固定目标仅为 `local_preview`，`delivery_enabled=false`，没有 dispatch/readback 路由，preflight 固定 `external_write=0`、`readback=not_attempted`。真实库保持 0 个 Outbox、0 次范围审核和 0 条 dispatch receipt，系统没有替用户指定接收方或发送消息。

当前私有领域库实际状态：

- 152 个来源候选，其中 148 个仍待审核、3 个已人工接受、1 个 HTML 实体重复候选已保留为 `disabled`；
- 2 个 `active_test` 来源、2 个 `active_test` 监控目标；另有 1 个机构来源及其目标因真实抓取返回 HTTP 403 而暂停，没有绕过站点反自动化；
- 3 份快照（2 份真实 last-good + 1 份受控模拟）、1 个受控变化事件、1 条人工研判、1 份本地通知预览；
- 领域库运行 receipt 持续追加；新增 TÜV Rheinland 真实抓取成功，连续复跑 `snapshot_created=false`；TÜV SÜD 失败 receipt 明确保留；2026-07-16 15:52 的结构化来源实时复跑以“仅一个合法子表”规则安全发现 1 个 Sheet locator，新增 1 个映射版本和 1 份字段快照，0 失败；16:01 再次复跑为 12 个 unchanged、0 新映射版本、0 新字段快照；20:19 的最新盘点 receipt 为 `partial` 且无错误，20:42 通过唯一入口执行 `compliance-watch run --no-send`，2/2 目标抓取成功、0 新快照、0 新变化、0 通知预览、0 外部写入，证明本周期为真实“无变化”而不是监控失败；10:28 的当前保留计划盘点为 25 份备份、25 份全部受保护、0 删除候选，其中独立校验/演练不写 live SQLite，所有当前动作的外部写入数为 0；
- 2026-07-17 12:01 再次通过唯一入口执行 `compliance-watch run --no-send`：2/2 现有目标抓取成功，0 失败、0 新快照、0 新变化、0 通知预览、0 外部写入；`dispatch_available=false`、`dispatch_attempted=false`、`readback_status=not_attempted`。这是当前最新的真实无新增周期，覆盖上文 11:20、09:46、09:14 和 20:42 的监控时点，不改变任何业务状态；周窗口仍因既有 1 个变化事件保持人工跟进门。
- 09:16 隐私与依赖复核：Git 跟踪的 `data/private/` / `reports/private/` 文件为 0，私有目录/文件权限漂移均为 0，当前提交中的凭据形状命中为 0；生产与开发依赖审计均为 0 vulnerabilities。
- `compliance_watch.sqlite` 当前 schema 为 v48，真实 Checklist 草稿、审核决定、模板身份、发布版本、项目副本、执行记录、复盘建议、复盘审核、周度监控覆盖复核和人工条件查询回执均为 0，私有目录/文件保持 `0700/0600`，上游写入和外部发送均关闭；普通法规目录为 9 个可信对象、15 个可信版本、60 个有来源别名、16 条官方来源证据、9 条条款索引、9 条条款级对照文本（均为机器参考译文）和 1 条对象关系，公司清单另有 87 条候选线索及 3 份已找到授权原文，具体产品适用性仍全部未评估。v2 完整备份已真实覆盖当前 9 份可用原文、公司清单和 schema v47 人工回执表，并通过独立校验和隔离恢复演练；这仍只是 owner-only 本机恢复保护，不等于异机或异地冷备。schema v48 对照文本需在本机库迁移后可用。
- 结构化来源注册现保存 16 个真实入口；其中 11 个当前为 `api_verified / records_sampled`，5 个保持 `metadata_only / screen_observed`，不可变历史共 33 个映射版本。新增的 Checklist/DVT 来源仍只保存字段合同、版本和有限样本形状，业务值持久化为 0；既有映射与字段快照审计历史未删除。
- schema v8 允许来源合同 A→B→A 的合法回返，并让同 schema 下的样本形状变化形成新快照而不制造映射版本；schema v9–v15 依次建立项目控制、证据、风险、稳定引用、字段语义审核和备份保留策略；schema v16–v20 依次建立最小结构化记录证据、唯一更正链、项目采用/驳回、跨来源重复候选解析和版本化产品配置基线草稿；schema v21–v29 依次建立专业复核、受控资料、变更影响、签字支持/能力覆盖、Outbox、项目行动、不符合项与样机测试；schema v30–v36 依次建立来源绑定草稿、原件重核发布、发布链、固定项目副本、逐项执行版本及数据库硬门；schema v37 建立证据绑定复盘建议、不可覆盖审核、人工修订草稿和连续模板版本；schema v38 建立有证据别名、按日期解析的当前/即将实施版本和有界检索响应；schema v39 追加一处已执行版本说明的日期限定修正；schema v40 建立绑定当前监控范围、真实运行和周窗口的人工覆盖复核版本链；schema v41 加固变化事实绑定、双确认失效、数据库完整性、最小审计与周查询索引；schema v42 拆分规则/公告对象、建立关系、证据范围和跨对象完整性门；schema v43 加固迁移前验证、当前版本状态/ID 和 REPLACE 绕过；schema v44 冻结法规对象与条款稳定 ID，并继续保持适用性、签字、Gate 和外部写入零联动。
- 2026-07-16 20:22 唯一入口与只读 SQLite 核验为 schema 28、0 个正式项目、0 个项目行动计划、0 个不符合项、0 份字段语义审核、0 个记录证据快照、0 个项目记录处置及版本、0 个重复解析及版本、0 个配置基线/版本/记录引用、0 个受控工程资料引用、0 个配置基线专业复核及版本、0 个配置变更说明及版本、0 个签字支持映射及版本、0 个签字能力覆盖评估及版本、0 个已完成签字、0 个已批准 Gate、0 个通知 Outbox、0 次范围审核和 0 条 dispatch receipt；系统没有替用户登记偏差、生成根因/整改/验证结论，也没有替用户填写、安排、读取、保存、采用、解析、复核、签字、指定通知目标、发送消息或放行真实业务配置。
- 2026-07-16 21:04 系统运营健康页的实时只读盘点更新为 3/4 连接器完整可用、8/12 结构化来源 API 核验、最近十次运行 80% `success`、10/10 份备份受保护、上游写入与外部发送关闭；这条较新盘点覆盖上文 20:42 时点的 9 份备份快照，但不改写历史运行证据。

连接器健康现由 `/api/v1/system/health` 在每次请求时实时只读检查，不再把历史盘点缓存冒充当前状态；最近一次验证中 Knowledge Hub、Obsidian 和白名单本地文件为 `healthy/available`，工作管理事实层为 `degraded/partial`，因此总覆盖为 `partial`，候选不得自动晋升。历史盘点时间仍单独保留为 `inventory_checked_at`。

前端已承接 Stitch 第一条纵向切片、Slice 2 维护闭环、Slice 5b/5c/5d/5e、Slice 6/6b，以及 Slice 7a–7v 联邦知识与认证接管首版，共 37 个真实产品路由和 404。Checklist 现包含固定原件目录/详情、草稿创建/回放/审核、固定版本回放、项目逐项执行、复盘建议审核和连续修订草稿；其他路由继续覆盖监管总览、法规周摘要与监控覆盖复核、认证候选/比较/试点草稿、认证项目/人工计划/不符合项及内联控制、法规来源/监控目标/变化/通知/Outbox、标准版本/条款/解释/证据覆盖比较、结构化来源、知识检索、系统运营健康、运行回放与保留归档。

项目详情现将开放风险、技术签字责任与决定、九签字能力覆盖、四维 Gate、项目证据、记录快照采用/驳回、跨来源重复候选解析、产品配置基线草稿、相邻版本人工变更影响说明、绑定当前版本的专业接受/驳回及专业复核到九签字点的人工支持映射分开展示；配置值不从 cells 自动填充，系统不自动 Diff 或判断法规/产品影响，变更说明、专业复核、支持映射和能力覆盖均不自动完成九签字或 Gate。结构化来源详情继续把 API 可读、字段语义确认、临时值核对、最小快照、项目范围归属和技术放行分层；读取失败或失去 locator 时降级，最后成功快照只作历史。全局搜索按当前上下文进入认证接管、标准、结构化来源或知识检索；高级分析页面保持未开放。完整映射见 `docs/frontend/frame-route-matrix.md`。

Slice 6b 已把 Stitch `standard_version_comparison` 承接为 `/compliance-watch/standards/:documentId/compare`。页面复用既有强类型法规详情 API，只接受当前响应版本目录中的 `from/to`，并排展示两个真实版本的法律效力、日期、修订摘要、官方来源与本机条款索引；逐条比较严格按 `clause_ref` 对齐。当前真实对象的原始公报版本为 0 条本机索引、合并查阅版为 5 条，因此页面固定显示“条款索引覆盖不足 / 不可判断法规新增删除”，不会把缺索引冒充法律文本差异，也不会生成 AI 产品影响。桌面和 390px 均为 5 条真实索引行、页面横向溢出 0；私有截图位于 `reports/private/compliance-watch/standard-comparison-desktop.png` 与 `reports/private/compliance-watch/standard-comparison-390.png`。

Slice 9 运行审计现已将 Stitch `system_run_details_log` 从列表内联展开升级为 `GET /api/v1/system/runs/{run_id}` 与 `/compliance-watch/system/runs/:runId` 独立回放页。页面将数据库中的运行事实、固定计数、阶段错误、允许的稳定产物 ID 和副作用边界分开展示；receipt 进入 API 前受递归深度/数量上限、敏感键脱敏和本机路径遮蔽。详情路由只读，不提供重跑或外部发送按钮；运行 ID 只接受固定 `cwrun_[0-9a-f]{20}` 形状，查询使用参数化 SQL。

Stitch `internal_infrastructure_health` 已承接为 `/compliance-watch/system/operations`：页面并行只读健康、运行和备份保留 API，把连接器完整覆盖、结构化来源 API 核验、最近十次运行成功率、备份强制保护覆盖和上游/外部副作用边界放在同一证据面。降级入口只显示服务端固定原因码对应的人用处置建议和有界数量，不回传上游自由文本、扫描内容或本机路径。原稿中的 uptime、云实例、AI token 吞吐和数据库连接数因无本机事实源而删除，Export Report 因无证据化端点而不开放；页面只提供刷新、运行回放和保留策略入口。桌面/390px 页面级横向溢出为 0，控制台错误为 0，私有截图与并排 QA 位于 `reports/private/compliance-watch/operations-health-*.png`，设计 QA 见根目录 `design-qa.md`。

Slice 7b 已开放强类型 `GET /api/v1/knowledge/search` 与 `/compliance-watch/knowledge`：查询词和结果数有硬上限，SQLite 查询参数化，Knowledge Hub 与工作管理事实层均以 immutable/read-only 模式读取；只返回文档级去重后的标题、最小脱敏摘录、更新时间和 HTTPS 原始链接。YAML/JSON 来源元数据不进入摘录，`GROUP_MESSAGES:START/END` 私有区 fail-closed 排除，查询只命中私有区时返回 0。2026-07-15 真实 `EMC` 烟雾查询在两个入口均可用时返回 10 条去重线索，总覆盖仍因工作管理健康门为 `partial`；命中不等于正式事实、法规适用性或技术结论。

Slice 7c 已开放强类型 `GET /api/v1/certification-intake`、`GET /api/v1/certification-intake/{candidate_id}` 与 `/compliance-watch/certification-intake` 列表/详情路由：直接只读 `data/private/certification_intake.json`，不把候选复制进第二套数据库；响应使用哈希候选键，不返回原始群/消息 ID 字段，只提供限长脱敏摘录和 HTTPS 原始回链。列表逐项派生可回放样本数、候选特异文档总数和其中可读数，并通过服务端枚举 `specific_documents / message_only` 与 URL 状态筛选“有候选特异文档 / 仅消息线索”；非法筛选值在 API 边界拒绝，筛选不等于推荐，“仅消息”也不等于原始资料不存在。列表同时支持人工勾选最多三个候选并排比较证据密度、近期性、方向覆盖、可回放样本/文档和共同阻断，选择使用受限 `cwintake_*` 键保存在 URL；候选文档先要求方向相交，再按候选标题标识或非通用命中词确定性关联，宽泛分类不再让不同候选重复得到同一批全局文档。每张比较卡直接回放最多两份候选特异文档的标题、原始 HTTPS 回链和匹配依据，超过两份只显示剩余数量；0 份时明确显示证据缺口但不声称原始资料不存在。比较不生成综合分、不自动推荐、不新增数据库写入。真实回放中 `3.0EMC专项 / 日本认证沟通 / 日本Iris认证需求&机器改造` 的关联文档数已从相同的 12 份分别收敛为 2 / 0 / 0；“法规要求”作为通用词不会把全局资料连接到日本 Iris 候选。这只改善试点比较证据，不确认项目归属。真实运行显示 97 个候选工作簇、39 个高信号簇、661 条候选消息、21 份候选文档，其中 17 份正文可读；正式项目数保持 0。每个详情均显示群聊不等于项目、候选证据、产品/型号/市场/Gate 缺失、九签字缺失和上游 `critical` 等晋升阻断，未提供自动晋升端点。

Slice 7d 已开放强类型 `GET/PUT /api/v1/certification-intake/{candidate_id}/review` 与 `/compliance-watch/certification-intake/{candidate_id}/review`：人工可填写产品、型号、市场、当前 Gate、证据范围、候选项目责任人和审核原因，保存到本机私有库；每次实质变化在同一事务中写当前草稿、不可变版本和审计。草稿绑定候选证据快照 hash 与当前草稿版本：同一 PUT 安全重试不新增版本，并发修改会要求刷新；旧快照只能在操作人显式勾选“已重新核对候选证据”后重绑定，旧/新 hash 与原因进入本机审计。候选从最新 intake 投影消失后，仍可以脱敏快照回放不可变版本，但固定为 `stale` 只读状态。即使试点字段齐全，正式晋升仍固定为 `false`，九签字、项目责任、上游健康和人工确认门继续阻断。真实库当前草稿数与正式项目数均为 0，本轮浏览器验证只读打开页面，没有代用户填写业务事实。

Slice 7e 已开放强类型 `POST /api/v1/certification-intake/{candidate_id}/establish-project`、`GET /api/v1/certification-projects`、`GET /api/v1/certification-projects/{project_id}` 与 `/compliance-watch/projects` 列表/详情路由：只有当前候选快照、`ready_for_confirmation` 草稿版本、非空项目负责人、确认人/原因和“范围来源已核对 / 技术状态仍未评估”双确认全部满足时，才能在同一事务中创建项目、不可变 v1、7 个 Gate、9 个签字占位和审计。`reported_gate` 与 Gate 决定严格分离；新 Gate 固定为 `not_started / unassessed / missing / pending`，签字固定为 `unassigned`，风险固定为 0。完全相同请求幂等，跨版本重复建档拒绝，建档后草稿冻结；上游写入和外部发送仍为 0。真实私有库当前仍为 0 项目，系统没有代用户选择试点或填写业务事实。

Slice 7f/7g 已在同一项目详情路由开放 6 个强类型本机写端点：人工风险登记、风险状态转换、技术签字责任分配、签字证据决定、Gate 四维准备和 Gate 人工决定。所有动作要求操作人/原因、`updated_at` 乐观并发令牌和显式确认；风险 confirmed、风险关闭、技术签字和 Gate 批准均有最小证据门。风险只允许 `open → escalated`、`open/escalated → closed`、`closed → open`，关闭必须提交本次 confirmed 证据，重开必须提交新事实证据，转换履历不可变且安全重试不重复。Gate 批准还要求流程完成、技术接受、证据 confirmed、人工选择的所需签字全部完成且前序 Gate 全部批准；决定追加不可变记录，已签/已批准状态不能直接覆盖。本机操作人文本仅为审计标签，不是 SSO 或法定电子签名；签字/Gate 撤销仍是显式缺口。真实库保持 0 项目，因此本轮没有产生任何真实风险、风险转换、签字或 Gate 决定。

Slice 7h 已开放强类型 `POST /api/v1/certification-projects/{project_id}/evidence-links` 和项目详情内联证据线索池：操作人可以从 Knowledge Hub/工作管理只读检索结果、结构化飞书来源的不可变映射版本或 HTTPS 原文中选择来源，填写引用状态、最小备注、操作人和原因，并显式确认后关联到项目范围。知识引用使用不含上游主键的 `cwsearch_*`，服务端在当前 immutable/read-only 来源中重新解析；批量解析现在每个 provider 只流式扫描一次 chunk ID，4 条真实引用基准为约 91 ms、Python 峰值约 0.02 MiB，不再整表加载约 5 万条正文。结构化来源固定到 `cwstructv_*` 并从该历史版本的 locator 解析 URL，不使用浮动“当前版本”。项目库不保存本机路径、上游 ID、检索摘录、业务单元格或行 locator，未知引用 fail-closed，相同重试在写锁内复核且不重复写。知识/结构化来源当前只能进入项目范围线索池；Slice 7l 允许 `cwrowsnap_*` 另行建立项目范围采用/驳回关系，但仍未获得控制证据资格，因此 Gate、签字和风险控制动作继续只接受对象级 HTTPS 证据。前端 Enter 键检索不会误提交旧选择，切换来源模式会清空上一来源的状态/备注，并显示最小审计人、原因和时间。真实库仍为 0 项目、0 项目证据和 0 项目记录处置，本轮没有替用户选择业务来源。

Slice 7i 已开放强类型 `PUT /api/v1/structured-sources/{source_id}/semantic-mapping` 与结构化来源详情内联审核：人工只能把当前 API 快照中存在的字段映射到该来源版本声明的标准字段族，草稿和确认均绑定 `source_version_no + schema_fingerprint` 并使用乐观并发；字段合同变化后旧审核显示 `stale`，重新绑定必须显式确认已经核对旧绑定。转为 `confirmed` 需要至少一项映射、审核人、原因及“字段含义已核对 / 业务值仍未确认”双确认；同一请求安全重试不新增版本。schema v14 只保存字段语义关系与不可变审核版本，审计只保存状态、数量和绑定摘要，业务单元格、记录 ID、行 locator 和正文均不落库。字段语义确认不会启用项目、Gate、签字或风险证据；真实库当前语义审核数仍为 0，系统没有替责任人确认任何字段含义。

Slice 7j 已开放强类型 `POST /api/v1/structured-sources/{source_id}/records/preview` 与结构化来源详情内联即时预览：只有健康、`api_verified`、当前 Bitable schema 与 `confirmed` 字段语义审核完全绑定时才可用；操作人必须选择 1–8 个已确认字段、1–20 条记录，提交受限本机审计标签与固定原因代码，并确认只读访问和业务值不持久化。连接器在读取前重新核对实时 schema，只投影所选字段且不自动翻页；响应不含原始 record ID，复杂值隐藏，简单值凭据脱敏并限长。预览业务值只停留在当前响应/页面，不写数据库、审计、项目证据或下载文件；响应中的 `cwrecord_* + preview_content_hash` 只有在 Slice 7k 保存端点重新只读核验并精确匹配后才能保存快照。

Slice 7k 已开放强类型 `POST /api/v1/structured-sources/{source_id}/records/evidence-snapshots`、按记录只读证据链查询与结构化来源详情内联最小证据快照：人工从即时预览中选择一条记录后，服务端重新读取同一 1–20 条受限窗口并重算 opaque `cwrecord_*` 与预览内容哈希，浏览器不能提交要落库的显示值；预览后值漂移固定拒绝。只保存 1–8 个选中字段的规范化、脱敏限长值、标准字段映射、版本绑定、内容哈希和固定原因代码；原始 record ID、未选字段、完整行和复杂对象原值不保存。`confirmed` 只表示“记录归属已核对（尚未关联业务对象）”，不确认业务/技术结论。schema v17 强制唯一根和唯一当前链头，只允许显式替代当前版本，并阻止更新、删除和 `INSERT OR REPLACE`；相同成功请求在二次上游读取前直接幂等回放。前端所有保存复选框均提交真实状态，字段/限额/操作人/预览/记录/绑定任一变化都会清空旧确认；保存重核不制造第二条预览审计，失败 capture receipt 不含字段名或业务值。项目/Gate/签字/风险证据门仍关闭。真实库只读核验仍为 0 份字段语义审核、0 个记录证据快照，本轮浏览器验收使用拦截响应，没有读取或保存真实业务记录。

Slice 7l 已开放强类型 `PUT /api/v1/certification-projects/{project_id}/record-evidence/{snapshot_id}/review` 与项目详情内联结构化记录证据归属工作台：只允许 active 项目和当前链头快照，要求项目 `updated_at`、操作人、原因、项目范围说明及“已核对快照 / 只用于项目范围”双确认。处置只有 `adopted / rejected`，同请求安全重放，实质改判追加不可变版本；快照产生 successor 后旧处置显示为 `superseded`，新链头重新 `pending`。浏览器只提交快照 ID 与处置字段，不回传 cells、字段名、原始 record ID 或 `record_ref`；审计只保存说明/原因哈希和固定边界。采用或驳回均不改变项目证据链接、Gate、签字、风险、通知或外部状态。真实库为 0 项目、0 记录快照、0 项目记录处置，未代用户产生业务归属。

Slice 7m 已开放强类型 `GET /api/v1/certification-projects/{project_id}/record-evidence/duplicate-candidates`、`PUT /api/v1/certification-projects/{project_id}/record-evidence/duplicate-resolutions/{pair_id}` 与项目详情内联跨来源重复证据解析工作台：只对不同 `source_id`、已被当前项目采用的当前快照，在同一标准字段上具有 NFKC/大小写/空白规范化后完全相等且长度至少 3 的展示值时生成 `pending` 候选。系统不打模糊分、不推荐、不自动合并；人工可选 `same_object / different_objects / needs_followup`，并在判定同一对象时只指定一份回放锚点。候选指纹绑定快照 content hash、项目采用审核版本和共同字段；驳回后重新采用会让旧解析失效。schema v19 保留当前解析与不可变版本，阻止删除和 `INSERT OR REPLACE` 绕过；审计不保存字段名或业务值。解析不修改快照、项目采用、Gate、签字、风险、通知或外部状态。真实库为 0 项目、0 记录快照、0 重复解析，未代用户进行任何真实业务解析。

Slice 7n 已开放强类型 `POST /api/v1/certification-projects/{project_id}/configuration-baselines`、`PUT /api/v1/certification-projects/{project_id}/configuration-baselines/{baseline_id}` 与项目详情内联产品配置基线工作台：每个版本只允许从项目已确认型号中选择 1–20 个型号，并由人工填写 1–30 个硬件、结构、软件、BOM、线束、附件、标签或其他配置项。`cwrowsnap_*` 只能引用同一 active 项目已采用的当前链头，浏览器只提交快照 ID，不回传 cells、`record_ref` 或来源原始 ID；来源值不会自动复制到声明值。基线只有 `draft / ready_for_review`，待复核至少需要一份当前已采用快照；引用后续被驳回或更正时派生为 `partial / stale`。schema v20 保留基线身份、不可变版本和按版本不可变引用，要求项目/基线双并发令牌、人工录入/非技术放行双确认和安全重放；最小审计不含配置名称、声明值、快照 cells 或原因正文。该草稿不批准 Gate、不完成签字、不创建/关闭风险，也不是量产基线。真实库为 0 项目、0 配置基线/版本/引用，未代用户填写任何业务配置。

Slice 7o 已开放强类型 `PUT /api/v1/certification-projects/{project_id}/configuration-baselines/{baseline_id}/technical-review` 与同页专业复核工作台：只允许 active 项目中 `ready_for_review` 且全部来源快照仍为当前已采用状态的基线；接受至少需要一条 `confirmed` HTTPS 对象级证据，并绑定项目 `updated_at`、基线版本/内容哈希和复核版本。接受、驳回和改判均保留不可变履历，完全相同请求安全重放；基线修订或来源证据失效后旧复核派生为 `stale`。双确认明确专业责任范围与本机标签非身份边界；审计不保存结论、专业角色、证据标签或原因正文。专业复核不完成九签字、不批准 Gate、不创建/关闭风险，也不是认证基线或量产放行。真实库仍为 0 项目、0 配置基线和 0 专业复核。

Slice 7p 已在同一配置基线 POST/PUT 与项目内联工作台增加受控工程资料：每个不可变基线版本可绑定 1–20 份 BOM、图纸或软件资料，并人工记录标题、文档号、精确版本、HTTPS 对象级来源、证据状态和最小适用范围。草稿可保持未关联；`ready_for_review` 要求至少一份且全部 `confirmed`，专业复核也在写事务中重核该门。URL 只做安全形状校验和规范化，不触发抓取/下载；审计只保存数量与哈希。资料修订会形成新的基线内容哈希和版本，旧专业复核自动 `stale`；资料引用不能自动完成九签字、Gate 或量产放行。真实库仍为 0 项目、0 配置基线、0 受控工程资料引用和 0 专业复核。

Slice 7q 已开放强类型 `PUT /api/v1/certification-projects/{project_id}/configuration-baselines/{baseline_id}/change-assessment` 与同页人工变更影响工作台：只连接当前相邻不可变版本，并绑定项目令牌、当前基线版本、两端内容哈希和评估版本。责任人必须人工填写处置、影响范围、受影响型号、变更摘要、验证计划、专业角色和 HTTPS 证据；“未识别新增影响”至少需要一条 confirmed 证据。系统不自动 Diff、不生成法规或产品影响结论；改判追加不可变评估版本，基线再次修订后新过渡重新待评估。变更说明不完成九签字、不批准 Gate、不创建风险或通知。真实库仍为 0 项目、0 配置基线和 0 变更说明。

Slice 7r 已开放强类型 `PUT /api/v1/certification-projects/{project_id}/configuration-baselines/{baseline_id}/signoff-supports/{signoff_code}` 与同页九签字支持映射工作台：人工从当前项目九个签字点中逐项选择，填写 `supports / does_not_support / needs_followup`、支持范围、限制、专业角色和原因，并绑定项目、当前基线、当前专业复核及当前映射版本。只有当前记录快照、受控工程资料与专业复核仍有效时可写；`supports` 还要求当前专业复核为 `accepted`。完全相同请求安全重放，实质改判追加不可变版本，基线或专业复核修订后旧映射派生为 `stale`。审计不保存支持范围、限制、角色或原因正文；映射不增加签字证据、不改变签字状态、不批准 Gate、不验证身份或触发外部动作。真实库仍为 0 项目、0 配置基线、0 专业复核和 0 签字支持映射。

Slice 7s 已开放强类型 `PUT /api/v1/certification-projects/{project_id}/signoffs/{signoff_code}/capability-coverage` 与同页九签字能力覆盖工作台：责任人可逐项记录 `internal_covered / external_support_required / capability_gap`、覆盖范围、限制、行动责任人、下一动作、升级触发、目标日期和外部支持方候选。`internal_covered` 由服务端重核当前主责、专业角色和备份人；评估绑定责任指纹及项目/签字/覆盖三重并发令牌，责任分配变化后旧评估自动 `stale`。双确认、幂等重放、不可变版本、防 `INSERT OR REPLACE` 与最小哈希审计均已覆盖；能力覆盖不分配或完成签字、不批准 Gate、不创建风险，也不联系外部机构。真实库仍为 0 项目和 0 份能力覆盖评估。

Slice 7u 已开放强类型 `POST /api/v1/certification-projects/{project_id}/nonconformities`、`PUT /api/v1/certification-projects/{project_id}/nonconformities/{nonconformity_id}`、项目内联清单与独立详情路由：责任人只能从人工核对的测试/审核/报告/量产事实登记偏差，并分阶段记录根因假设或确认、关联同项目人工计划整改、有效性验证和关闭。进入验证要求全部整改行动已完成；关闭还要求 confirmed HTTPS 验证证据和双确认。验证说明/证据在分析或整改状态固定拒绝；关闭后只有新增来源事实才能重开，当前根因/整改/验证被清空，旧结论只作不可变履历。状态转换绑定项目时间戳与对象版本，安全重放、防 `INSERT OR REPLACE`、最小哈希审计和 390px 独立页回归均已覆盖；关闭不批准 Gate、不完成签字、不关闭独立风险、不创建外部任务或通知。真实库仍为 0 项目、0 不符合项。

来源与监控目标现可编辑、暂停/恢复并查询不可变版本历史；每次实质变更要求操作人和原因，写入本机审计日志。来源暂停会在编排查询和单目标抓取两层阻止其目标继续抓取；目标 URL 编辑继续受 HTTPS、已审核官方域和公网 DNS 校验约束。来源实体新增仍通过人工接受候选完成，物理删除未开放。DNS 解析结果尚未固定到实际连接，相关 rebinding 加固列为独立安全债，不把当前形状校验夸大为完整网络隔离。

维护闭环已补一轮一致性与可用性加固：配置实体、不可变版本和审计日志在同一 SQLite 事务中提交；目标 v1 保存完整默认抓取配置；来源列表使用持久索引和按来源聚合查询；重复快照不再重写已有文件；运行互斥改为 advisory lock，陈旧的锁文件不会永久阻塞；三个来源嵌套目标页面会拒绝来源与目标不匹配的 URL 上下文。

候选发现现会在 URL 规范化前还原 HTML 实体，避免把 `&amp;` 当成查询参数名形成重复候选；`institutional` 候选接受后保存为 `certification_body`，不会误标为监管机构。2026-07-15 已核验 TÜV SÜD 与 TÜV Rheinland 官网，其中仅后者形成可运行 last-good；详细依据与 receipt 见 `reports/private/compliance-watch/source-review-2026-07-15.md`。

Slice 9 已补 owner-only 备份、独立校验、隔离恢复演练和显式离线恢复首版：备份使用 SQLite 在线备份，只收录领域库、三个私有清单及数据库真实引用的快照、规范化内容和法规原文；manifest 记录相对路径、SHA-256、schema、全部应用表数量、完整性和三个固定可选组件的 present/absent 状态。校验覆盖角色/固定路径合同、路径穿越/符号链接、全目录树权限、大小/哈希、`quick_check`、外键和引用覆盖，未知角色在恢复目标解析前即拒绝；`incomplete` 灾难现场备份可校验但默认不可演练或恢复。独立校验和隔离恢复演练的 receipt 只写 owner-only 文件，不改 live SQLite；演练清理失败不能报成功。真实恢复会先在隔离区完整物化并核验所有文件，为变化目标建立回滚副本、按固定顺序发布并最后替换数据库；固定可选组件的 absent 状态会形成可回滚删除，任一发布或最终复核失败会逆序恢复已替换文件。发布完成后清理失败仍保持非成功，但 receipt 明确保留 `restored_to_live=true`、文件统计和安全备份上下文。2026-07-20 04:30 当前保留 39 份备份、324,791,570 字节，策略仍未配置，因此全部保护、0 删除候选、0 非法项。最新 schema v47 备份 `cwbackup_fe24bbc5becbbcf1d8be` 覆盖 101 个文件、40,934,583 字节、三个固定可选组件和全部数据库引用，已通过独立校验及隔离恢复演练，`restored_to_live=false`。全部目录/文件保持 `0700/0600`，真实库未执行恢复。临时环境已验证未知角色前置拒绝、固定可选组件 absent 恢复、不完整备份阻断、文件型 receipt、发布中断全文件回滚、发布后清理失败上下文、无确认参数固定 blocked、恢复前安全备份、数据库丢失恢复、篡改拒绝和数据库最后替换。Runbook 见 `docs/runbooks/compliance-watch-backup-restore.md`，自动清理和冷存储仍未授权；法规监控每天 09:00 的只读抓取调度另按 ADR-036 运行。

Slice 9 进一步承接 Stitch `data_retention_archival_policy` 为 `/compliance-watch/system/retention`：schema v15 保存 `draft / manual_ready` 版本化策略，真实计划按近期全留、周恢复点、月恢复点和最低完整基线区分强制保护/策略保留/人工删除候选。恢复前安全备份、legacy/incomplete、异常目录和最低恢复基线固定保护；策略或受管目录变化会改变计划哈希。Web/API 仅允许 GET/PUT 策略和计划，不提供删除端点；真正删除只走 `prune-backups` 单一 CLI 入口，并要求当前精确哈希、操作人、原因、显式确认以及删除前全候选完整校验。2026-07-17 12:02 当前真实盘点为 27 份、129,699,339 字节，全部有效并受保护；策略实例为 0、删除候选为 0，系统没有替责任人选择保留周期或执行清理。

2026-07-17 05:48 历史验证快照：71 个 Python 测试通过，前端 TypeScript/生产构建与 bundle 预算通过，28 个 Playwright smoke 通过；入口包 258,306 字节，低于 327,680 字节预算。新增回归覆盖只允许已发布固定版本、项目/版本唯一、模板链逐字段校验、项目并发门、成功请求读前回放、更新/删除阻断、零风险/NCR/签字/Gate 联动，以及表单内固定版本回放、确认复位、未完成双确认时回车阻断和 390px 无溢出。该时点 OpenAPI 为 84 个 path、route-map 为 v31/41、live schema v34 `quick_check=ok`/外键 0，真实草稿/审核/发布模板/项目/项目 Checklist 均为 0。生产与开发依赖审计均为 0 vulnerabilities；唯一入口形成的 schema v34 完整备份 `cwbackup_233e373fd4e5cd59143c` 已通过独立校验和隔离恢复演练，上游写入与外部发送均为 0。

2026-07-17 06:15 完成项目副本切片的复用、质量、效率和清晰度四类只读审查并收敛高置信问题：项目详情改为一次有界查询校验发布链并从副本自身回放检查项，创建事务只使用事务内模板版本行；表单冻结打开时项目版本，版本漂移会清空确认；模板列表只在需要时分页读取，折叠卡片只在展开后挂载检查项。ADR 已明确 owner-only `actor` 与审计正文最小化边界，模板详情不再把“发布动作未自动创建副本”误写成全局不存在副本。修正后 71 个 Python、TypeScript/生产构建与 bundle 预算、28 条 Playwright 再次全绿；入口包 258,308 字节，生产与开发依赖审计仍为 0 vulnerabilities，`git diff --check` 通过。

schema v21 专业复核回归继续覆盖 `ready_for_review + ready` 硬门、`confirmed` 接受证据、项目/基线/复核三重并发、安全重放、接受→驳回不可变改判、基线或来源证据变化后的 `stale`、审计无结论/角色/证据标签正文、Gate 与九签字不联动。schema v22 增量另覆盖 HTTPS/私网拒绝、资料类型/文档号/精确版本、待复核全部 confirmed 门、版本不可变、审计无资料正文、三项确认复位、请求不回传 cells/`record_ref` 与 390px 无横向溢出。schema v23 回归覆盖错误内容哈希、无影响结论的 confirmed 门、项目/基线/评估三重并发、安全重放、不可变改判、再次修订后的新过渡待评估、审计无说明/证据/角色正文、Gate 与九签字零联动，以及 390px 交互。schema v24 回归覆盖未知签字点、失效/驳回复核、无效记录/资料证据、项目/基线/复核/映射四重并发、安全重放、不可变改判、防 `INSERT OR REPLACE` 绕过、基线修订后的 `stale`、审计无支持范围/限制/角色正文、签字与 Gate 零联动，以及 390px 确认复位与 0/9 回放。schema v25 回归覆盖非法日期/处置、内部覆盖责任硬门、外部支持候选语义、项目/签字/评估三重并发、安全重放、责任变化后 `stale`、不可变版本与防 `INSERT OR REPLACE`、审计不含人员/能力正文、签字/Gate/外联零副作用，以及 390px 双确认复位与 0/9 回放。schema v26 回归覆盖固定目标、payload/目标指纹、独立状态机、并发版本、安全重放、不可变审核/receipt、防 `INSERT OR REPLACE`、审计不含说明正文，以及 dispatch/readback/外部写入零能力。schema v27 回归覆盖人工计划、依赖与状态机、项目/计划项并发、安全重放、终态不可覆盖及 Gate/签字/外部任务零联动。唯一入口 2026-07-16 20:40 实时健康回放为 `degraded/partial`、数据库 schema 28、结构化来源覆盖 8/12、上游写入与外部发送均关闭；工作管理/Obsidian/Knowledge Hub/本地白名单可见数量分别为 3,209 / 5,336 / 4,038 / 600；20:42 的监控运行 2/2 抓取成功且 0 新变化、0 外部写入；生产与开发依赖审计均为 0 vulnerabilities。

## 数据基线

上游数据库：`/Users/kaf/Projects/GPTcodexProject/工作管理/data/work_radar.sqlite`（`/Users/kaf/Documents/工作管理` 为兼容路径）

首次盘点时确认：

- 上游含 510 个群、46,941 条消息（2026-01-01 至 2026-07-14）、3,209 条文档记录、4,289 个文档证据块和 6 条“我的未完成任务”；
- 宽口径认证分类命中 701 条消息、105 个群；独立核心词复核命中 546 条消息、87 个群。两个口径均是候选，不是正式项目数；
- 去重文档目录含 1,455 份资料，标题直接命中 21 份认证/安规/EMC资料；
- 飞书任务数量较少，不能代表全部认证工作；
- 认证相关信息主要散落在群聊和文档中，必须先做候选识别再人工归并；
- 上游库持续刷新，因此每份派生报告必须记录生成时间、上游更新时间和检索范围。

覆盖审计还确认：

- `认证&知识产权` Wiki 可以用用户身份只读访问，根目录下有“项目与证书交付、法规标准与调研查新、通用管理/内部执行要求、经验沉淀/基础信息”四个索引；
- 该空间在旧同步工程配置中仍为 `enabled=false`，所以当前本地文档目录不能称为认证空间全量；
- 当前上游健康总状态为 `warn`。SQLite 完整，但仍有告警且认证空间未全量同步，正式对象必须回到原始消息/文档核对；
- 认证空间索引进一步指向任务跟进看板、证书报告清单、法规标准清单、设计 Checklist、认证资源池和审厂要求等结构化资料，尚未逐表提取。

最新精确数量和认证候选以本地私有报告为准：

`reports/private/certification-intake.md`

张永彬工作盘点：

`reports/private/zhang-yongbin-work-inventory.md`

## 飞书认证过程资料勘察

2026-07-15 已对用户提供的 12 个飞书文档、Sheet/Bitable 入口做登录态只读勘察。资料覆盖项目风险/计划、产品与样机需求、法规标准与多国准入、EMC 测试要求、设计 Checklist、报告证书、机构资源、部门流程和知识导航，足以作为认证领域模型与来源适配器的业务样本。

架构上不按 12 份文件分别复制或重建，而按 7 类来源原型做版本化字段映射；每条派生对象保留标准字段、原字段映射、来源 revision、表/视图定位和证据状态。内部法规/市场清单继续作为候选索引，技术结论必须回到官方原文或机构书面意见。详细私有证据见 `reports/private/2026-07-15-飞书认证过程资料复用勘察.md`，公开决定见 `docs/decisions/ADR-003-federated-structured-certification-sources.md`。

2026-07-16 进一步使用当前用户身份完成实时只读适配器验证：12/12 个入口均能解析，真实对象为 3 个 Bitable、7 个 Sheet 和 2 个 Docx；其中 3 个 Bitable 与 5 个 Sheet 已通过稳定只读命令读取字段元数据/显式表头和有限样本形状，追加为 `api_verified / records_sampled`。第 5 个 Sheet 由“工作簿恰好只有一个合法子表”规则无歧义发现并把 locator 写入 owner-only 清单；适配器不保存子表标题。另 2 个多子表 Sheet 因仍需人工选择稳定定位、2 个 Docx 因不属于字段表，继续保持 `metadata_only / screen_observed`。15:52 唯一入口复跑新增 1 个映射版本和 1 份字段快照，0 失败、业务值持久化 0。准备度勘察依据见 `reports/private/compliance-watch/structured-source-live-readiness-2026-07-16.md`，运行证据见 owner-only run receipts。

邮箱具有补充机构要求、附件和时间线的价值，但本轮没有形成可读收件箱或可调用连接器，当前状态为 `unavailable / auth incomplete`，不计入来源覆盖，也不阻塞现有飞书文档和 SQLite 开发。外部邮件发送继续关闭。

## 结构化来源注册

已将上述 12 个真实飞书入口登记为 7 类来源原型：项目计划/风险、产品/样机基线、法规/市场准入、测试/Checklist/证据、报告/证书交付、机构资源、导航/流程/经验。私有清单位于 `data/private/compliance-watch/structured-sources.v1.json`，唯一运行入口为：

```bash
python3 scripts/run_certification_refresh.py compliance-watch register-structured-sources
python3 scripts/run_certification_refresh.py compliance-watch verify-structured-sources
```

首次运行创建 12 个注册对象和 12 个 v1 映射版本；实时验证后 8 个来源形成 API 字段合同与不可变字段快照，4 个继续保持元数据入口。两个强类型只读 API、一个本机字段语义审核 PUT API、一个受控即时记录预览 POST API、一个最小证据快照 POST API、一个按记录读取当前证据链的 GET API 与 `/compliance-watch/system/structured-sources` 列表/详情路由展示真实覆盖、字段快照、标准字段族、目标对象、来源定位和禁止自动确认项。字段合同只保存字段名、类型、schema hash、revision 与样本计数；字段语义审核绑定当前 schema，变化后 fail-closed；即时预览临时返回限量脱敏值和内容绑定哈希。只有责任人从预览中选择一条记录并完成最小留存/记录归属/非放行确认后，服务端才会二次只读精确匹配并保存选中字段的 owner-only 不可变快照。API 把观察字段、人工语义映射、临时值核对、记录归属核对和业务/技术结论分开，不把“字段可读”“语义已确认”“预览可见”或“快照已保存”冒充业务事实。

## 当前结论

1. 这不是把原岗位任务简单分给剩余人员，而是认证技术责任向研发体系迁移。
2. 流程能力可以由认证运营承接；法规适用性、设计判断、整改有效性、报告技术验收和产品一致性仍需要明确的专业签字人。
3. 飞书消息能暴露项目和风险，但不能独立证明技术结论或关闭状态。
4. 认证交付主线的第一优先级仍是“在途项目清单 + 技术签字矩阵 + 开放风险”；法规监控产品只开放已经跑通对象、API、审核门和测试的页面，不以页面数量代替业务闭环。

## 待确认

- 北美安规审厂及量产/报告一致性风险是否仍然开放；
- 当前在途 EMC、安规项目的正式清单、目标市场、型号和里程碑；
- 原岗位离开日期、交接窗口和已完成交接材料；
- 九个技术签字点对应的具体责任人及备份人；
- 外部机构/顾问的可调用范围、预算、响应时限和书面结论要求；
- 哪些飞书文档是每个项目的正式事实源，哪些只是讨论记录。
- 认证空间内嵌 Sheet/Bitable 的字段、覆盖范围和当前数据新鲜度；
- 已完成任务、其他成员任务和 2026-01-01 以前历史消息的可读取范围。
- 两代风险表和其他结构化资料的完整字段元数据、来源 revision 与稳定 API 读取方式；
- 邮箱账户、只读文件夹、历史窗口、附件权限和增量同步方式。

## 下一步

1. 当前最高价值决策门仍是首个真实试点：产品/型号、目标市场、目标 Gate、项目负责人和九个技术签字点责任边界必须由用户或公司责任人确认。确认后立即使用现有链完成首轮真实业务验收，不代填项目事实。
2. 在试点未选期间，继续完成不依赖业务代判的工作：先由责任人核对接管台当前 14 个首批候选并确认哪些属于同一真实项目，再保持候选刷新、来源覆盖核对、法规版本与官方证据维护、按频率监控、恢复验证、隐私审计和人用体验回归。
3. 以当前 10 个可信法规对象为基线，新增对象和条款优先由真实试点市场、产品类型和认证路径驱动；公司清单继续只是发现索引，不能用候选数量或监控入口数量替代适用性判断。
4. 下一次监控只在目标到期或失败退避到期时执行；成功但按频率延后要明确报告为无抓取周期。人工条件查询继续不自动化，只有责任人真实完成官方查询后才保存最小回执。
5. 备份保留策略继续保持未配置和全保护；只有责任人确定保留周期、最低完整基线并完成双确认后，才形成 `manual_ready` 计划。本系统不自动清理，也不把本次恢复演练解释为真实恢复授权。
6. 在申请合入 `main` 或正式发布前，执行与当前分支范围匹配的完整回归、真实浏览器验收和逐项完成审计；未完成真实试点前，长期目标保持 `Active`。
