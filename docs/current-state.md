# 当前状态

更新时间：2026-07-17（Asia/Shanghai）

## 当前持续执行目标

完整、可直接重新提交的长期目标与逐阶段验收清单见 [认证业务产品持续交付目标](plans/2026-07-17-认证业务产品持续交付目标.md)。执行语义已经明确为持续推进；每小时 heartbeat 只负责总结，不是工作启动器、暂停点或停止条件，总结后继续当前最高价值工作。

当前最高价值工作已进入 P1：逐页完成普通前端的人用内容、空态、错误态和交互清理。其后的 P2 明确实现断点，是把 `3.0 DVT试产checklist` 和 `3.0 EVT-2试产checklist` 两张各 42 项的真实 Sheet，通过现有白名单只读适配器做成认证人员可直接浏览、筛选和理解的 Checklist 页面。不得写回飞书，也不得把历史原件自动升级为正式模板。

## 产品方向纠偏

用户已再次明确：问题不是页面格式或视觉风格，而是前端文字内容与交互仍偏向机器。法规检索和 Checklist/认证经验沉淀必须成为系统最先可见、最容易使用的核心能力；证据链、哈希、receipt、locator、API 和编排只能退到后台管理、诊断或按需展开区域。普通页面必须先展示真实资料、下一步和缺口，而不是展示系统如何证明自己可靠。

本轮已把产品目标从“在前端展示证据链、数据来源和运行编排”纠正为“让认证人员直接完成工作”。主顺序固定为：

1. 查法规、标准、版本和官方来源；
2. 找 Checklist、测试整改、报告证书、审厂一致性和历史项目经验；
3. 推进认证项目，直接看到负责人、下一步、卡点和待签事项；
4. 跟踪法规变化并协作处理；
5. 只有管理和诊断页面才展开来源、运行、备份和内部技术状态。

第一批前端已完成：主导航按“常用工作 / 跟进与协作 / 管理与设置”重排；首页提供“查法规与标准 / 找 Checklist 与经验 / 推进认证项目”三个直接入口；法规页改为国家、市场、认证项目和标准号导向；知识页改为认证经验库并增加四类经验入口；首页的系统健康和来源细节默认折叠；常用状态不再直接显示 `degraded`、`false_positive` 等内部枚举。

2026-07-16 23:26 的真实只读查询中，`Checklist` 返回 17 条相关结果，但不能把它们统称为 17 份 Checklist：其中 3 份是标题直接匹配且可回到飞书原文的 Checklist 原件，分别为 `04.Checklist - 原文`、`3.0 DVT试产checklist`、`3.0 EVT-2试产checklist`；其余 14 条是会议文字记录或纪要中提到 Checklist 的相关经验。页面现已分别显示“Checklist 原件”和“相关经验提及”，原件优先展开，提及内容默认折叠。

本轮已先修正 Checklist 的可见性与数量口径：进入“Checklist 与经验”页面会直接查询并展示当前真实 Checklist，不再要求用户先点击分类或自行猜关键词；页面首屏明确显示“3 份 Checklist 原件，另有 14 条相关经验提及”，不会再用 17 条搜索结果冒充已有 Checklist 数量。主导航和首页也明确使用“Checklist 与经验”。

尚未完成：按 `docs/frontend/human-facing-content-standard.md` 逐页清理普通界面中的内部 ID、hash、receipt、locator、API/编排文案；把高价值 Checklist 发展为可复制模板、项目引用、执行记录和复盘回流；扩大法规检索中的真实官方对象覆盖；用真实认证人员完成任务而不是页面数量验收可用性。

## P0 成果保护与当前验证基线

2026-07-17 00:55 已完成一次提交前 P0 审计和全量验证：

- P0 审计起点为 8 个已跟踪修改和 288 个未跟踪文件；私有 `data/private/`、`reports/private/` 和前端依赖/构建产物继续被 Git 忽略。
- 修复了单一入口在进入 `compliance-watch` 分派前强制加载旧工作管理脱敏器的问题；旧依赖缺失时，新产品命令不再被无关模块提前阻断。
- 连接器现在实际执行 `enabled + read_only` 配置门；本地白名单扫描落实排除规则，并拒绝文件或目录符号链接及解析后越界路径。
- loopback 前端不再因浏览器报告“无互联网”而提前拒绝本机 API；实际可达性由同源请求结果决定。
- 当前回归为 68 个 Python 测试、TypeScript/生产构建与 bundle 预算、26 个 Playwright 全部通过；生产和开发依赖审计均为 0 vulnerabilities，`git diff --check` 通过。
- 当前 OpenAPI 为 75 个 path，`design/handoff/route-map.yaml` 为 v28/36 条映射，私有数据库为 schema v29；SQLite `quick_check=ok`、外键检查 0 项。
- 00:52 真实健康回放仍为 `degraded / partial`：工作管理 3,209、Obsidian 5,362、Knowledge Hub 4,056、本地白名单 600；结构化来源 12 个，其中 8 个 API 已核验；上游写入和外部发送关闭。
- 新增 schema v29 完整备份 `cwbackup_a58da8c3fa517e779df3`：9 个文件、4,902,849 字节、0 缺失引用；独立校验与隔离恢复演练均成功，未恢复到 live。当前 11 份备份在保留策略未配置时全部保护，0 删除候选。
- 私有目录保持 `0700`，私有文件已统一为 `0600`；本轮发现的 4 张旧 QA 截图权限漂移已收紧。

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

Slice 5b 已把 Stitch `weekly_digest_editor` 承接为 `/compliance-watch/digests/weekly`：后端按本地周一至周日窗口有界聚合真实变化事件、通知审核、激活监控和运行成败；受控演练、误报和未完成人工研判的事件固定不可选。页面不生成“Top 5”或影响分，由人工最多选择五项并显式调序，服务端重新校验资格后计算稳定内容哈希。预览只存在于本次响应，不写数据库、不创建审计、不改变事件/通知状态，也没有发布或发送端点。当前周真实回放为 1 个变化事件、0 个可选项、1 份通知预览和 44 次运行，状态正确为 `no_eligible_changes`；该事件为受控误报，系统没有用它填充周报。

Slice 5c 已把通知控制推进为 schema v26 的本地 Outbox 与零副作用发送前复核：只有已批准、非演练的正文才能从固定 allowlist 准备 Outbox；目标/范围必须独立经历 `draft → reviewed → approved`，每步绑定 payload hash、目标配置版本/指纹和乐观并发版本。`/compliance-watch/notification-outbox/:outboxId` 可回放服务端检查、不可变审核履历和 `blocked` preflight receipt。当前固定目标仅为 `local_preview`，`delivery_enabled=false`，没有 dispatch/readback 路由，preflight 固定 `external_write=0`、`readback=not_attempted`。真实库保持 0 个 Outbox、0 次范围审核和 0 条 dispatch receipt，系统没有替用户指定接收方或发送消息。

当前私有领域库实际状态：

- 152 个来源候选，其中 148 个仍待审核、3 个已人工接受、1 个 HTML 实体重复候选已保留为 `disabled`；
- 2 个 `active_test` 来源、2 个 `active_test` 监控目标；另有 1 个机构来源及其目标因真实抓取返回 HTTP 403 而暂停，没有绕过站点反自动化；
- 3 份快照（2 份真实 last-good + 1 份受控模拟）、1 个受控变化事件、1 条人工研判、1 份本地通知预览；
- 47 条领域库运行 receipt；新增 TÜV Rheinland 真实抓取成功，连续复跑 `snapshot_created=false`；TÜV SÜD 失败 receipt 明确保留；2026-07-16 15:52 的结构化来源实时复跑以“仅一个合法子表”规则安全发现 1 个 Sheet locator，新增 1 个映射版本和 1 份字段快照，0 失败；16:01 再次复跑为 12 个 unchanged、0 新映射版本、0 新字段快照；20:19 的最新盘点 receipt 为 `partial` 且无错误，20:42 通过唯一入口执行 `compliance-watch run --no-send`，2/2 目标抓取成功、0 新快照、0 新变化、0 通知预览、0 外部写入，证明本周期为真实“无变化”而不是监控失败；当前共有 9 条备份、8 条独立校验和 8 条隔离恢复演练真实运行记录，其中独立校验/演练只落 owner-only 文件 receipt、不写 live SQLite，所有 receipt 的外部写入数为 0；
- `compliance_watch.sqlite` 当前 schema v29，私有目录/文件保持 `0700/0600`，上游写入和外部发送均关闭；标准条款库已建立最小 schema，并以一个官方法规对象验证“原始法规、合并版本、条款、解读草稿和官方证据引用”关系。
- 结构化来源注册保存 12 个真实入口；其中 8 个当前为 `api_verified / records_sampled`，4 个保持 `metadata_only / screen_observed`。不可变历史共 26 个映射版本、14 份字段快照；其中 1 份最新快照来自单子表 Sheet 的无歧义 locator 发现，6 份历史增量来自识别并修正 Bitable 非语义字段顺序漂移，未删除审计历史。
- schema v8 允许来源合同 A→B→A 的合法回返，并让同 schema 下的样本形状变化形成新快照而不制造映射版本；schema v9–v15 依次建立项目控制、证据、风险、稳定引用、字段语义审核和备份保留策略；schema v16–v20 依次建立最小结构化记录证据、唯一更正链、项目采用/驳回、跨来源重复候选解析和版本化产品配置基线草稿；schema v21 新增绑定当前基线版本的专业接受/驳回，schema v22 新增绑定基线版本的受控 BOM/图纸/软件资料引用，schema v23 新增相邻基线版本的人工变更关系与影响说明，schema v24 新增绑定当前专业复核版本的九签字人工支持映射，schema v25 新增与责任分配/正式签字分离的版本化九签字能力覆盖评估，schema v26 新增固定目标 Outbox、独立范围审核和不可变 dispatch preflight receipt，schema v27 新增版本化人工项目行动计划，schema v28 新增版本化人工不符合项与整改验证闭环，schema v29 新增版本化样机测试计划与运行。
- 2026-07-16 20:22 唯一入口与只读 SQLite 核验为 schema 28、0 个正式项目、0 个项目行动计划、0 个不符合项、0 份字段语义审核、0 个记录证据快照、0 个项目记录处置及版本、0 个重复解析及版本、0 个配置基线/版本/记录引用、0 个受控工程资料引用、0 个配置基线专业复核及版本、0 个配置变更说明及版本、0 个签字支持映射及版本、0 个签字能力覆盖评估及版本、0 个已完成签字、0 个已批准 Gate、0 个通知 Outbox、0 次范围审核和 0 条 dispatch receipt；系统没有替用户登记偏差、生成根因/整改/验证结论，也没有替用户填写、安排、读取、保存、采用、解析、复核、签字、指定通知目标、发送消息或放行真实业务配置。
- 2026-07-16 21:04 系统运营健康页的实时只读盘点更新为 3/4 连接器完整可用、8/12 结构化来源 API 核验、最近十次运行 80% `success`、10/10 份备份受保护、上游写入与外部发送关闭；这条较新盘点覆盖上文 20:42 时点的 9 份备份快照，但不改写历史运行证据。

连接器健康现由 `/api/v1/system/health` 在每次请求时实时只读检查，不再把历史盘点缓存冒充当前状态；最近一次验证中 Knowledge Hub、Obsidian 和白名单本地文件为 `healthy/available`，工作管理事实层为 `degraded/partial`，因此总覆盖为 `partial`，候选不得自动晋升。历史盘点时间仍单独保留为 `inventory_checked_at`。

前端已承接 Stitch 第一条纵向切片、Slice 2 维护闭环、Slice 5b 人工周摘要、Slice 5c 通知 Outbox/发送前复核、Slice 5d 五段业务验收证据轨道、Slice 6/6b 只读标准库与版本证据覆盖比较，以及 Slice 7a–7u 联邦知识与认证接管首版，共 32 个真实产品路由和 404。路由覆盖监管总览、法规周摘要、认证候选/比较/试点草稿、认证项目/人工计划/不符合项及内联控制、法规来源/监控目标/变化/通知/Outbox、标准版本/条款/解释/证据覆盖比较、结构化来源、知识检索、系统运营健康、运行回放与保留归档。总览的五段轨道直接聚合候选、项目人工计划与不符合项、配置/签字/Gate、非演练法规变化和 Outbox/dispatch receipt，并把“等待、阻断、运行、已有证据”与“阶段放行”明确分开。

项目详情现将开放风险、技术签字责任与决定、九签字能力覆盖、四维 Gate、项目证据、记录快照采用/驳回、跨来源重复候选解析、产品配置基线草稿、相邻版本人工变更影响说明、绑定当前版本的专业接受/驳回及专业复核到九签字点的人工支持映射分开展示；配置值不从 cells 自动填充，系统不自动 Diff 或判断法规/产品影响，变更说明、专业复核、支持映射和能力覆盖均不自动完成九签字或 Gate。结构化来源详情继续把 API 可读、字段语义确认、临时值核对、最小快照、项目范围归属和技术放行分层；读取失败或失去 locator 时降级，最后成功快照只作历史。全局搜索按当前上下文进入认证接管、标准、结构化来源或知识检索；高级分析页面保持未开放。完整映射见 `docs/frontend/frame-route-matrix.md`。

Slice 6b 已把 Stitch `standard_version_comparison` 承接为 `/compliance-watch/standards/:documentId/compare`。页面复用既有强类型法规详情 API，只接受当前响应版本目录中的 `from/to`，并排展示两个真实版本的法律效力、日期、修订摘要、官方来源与本机条款索引；逐条比较严格按 `clause_ref` 对齐。当前真实对象的原始公报版本为 0 条本机索引、合并查阅版为 5 条，因此页面固定显示“条款索引覆盖不足 / 不可判断法规新增删除”，不会把缺索引冒充法律文本差异，也不会生成 AI 产品影响。桌面和 390px 均为 5 条真实索引行、页面横向溢出 0；私有截图位于 `reports/private/compliance-watch/standard-comparison-desktop.png` 与 `reports/private/compliance-watch/standard-comparison-390.png`。

Slice 9 运行审计现已将 Stitch `system_run_details_log` 从列表内联展开升级为 `GET /api/v1/system/runs/{run_id}` 与 `/compliance-watch/system/runs/:runId` 独立回放页。页面将数据库中的运行事实、固定计数、阶段错误、允许的稳定产物 ID 和副作用边界分开展示；receipt 进入 API 前受递归深度/数量上限、敏感键脱敏和本机路径遮蔽。详情路由只读，不提供重跑或外部发送按钮；运行 ID 只接受固定 `cwrun_[0-9a-f]{20}` 形状，查询使用参数化 SQL。

Stitch `internal_infrastructure_health` 已承接为 `/compliance-watch/system/operations`：页面并行只读健康、运行和备份保留 API，把连接器完整覆盖、结构化来源 API 核验、最近十次运行成功率、备份强制保护覆盖和上游/外部副作用边界放在同一证据面。原稿中的 uptime、云实例、AI token 吞吐和数据库连接数因无本机事实源而删除，Export Report 因无证据化端点而不开放；页面只提供刷新、运行回放和保留策略入口。桌面/390px 页面级横向溢出为 0，控制台错误为 0，私有截图与并排 QA 位于 `reports/private/compliance-watch/operations-health-*.png`，设计 QA 见根目录 `design-qa.md`。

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

Slice 9 已补 owner-only 备份、独立校验、隔离恢复演练和显式离线恢复首版：备份使用 SQLite 在线备份，只收录领域库、两个私有清单及数据库真实引用的快照/规范化文件；manifest 记录相对路径、SHA-256、schema、全部应用表数量、完整性和两个固定可选组件的 present/absent 状态。校验覆盖角色/固定路径合同、路径穿越/符号链接、全目录树权限、大小/哈希、`quick_check`、外键和引用覆盖，未知角色在恢复目标解析前即拒绝；`incomplete` 灾难现场备份可校验但默认不可演练或恢复。独立校验和隔离演练的 receipt 只写 owner-only 文件，不改 live SQLite；演练清理失败不能报成功。真实恢复会先在隔离区完整物化并核验，再跳过未变化文件、为变化目标建立回滚副本、按固定顺序发布并最后替换数据库；固定可选组件的 absent 状态会形成可回滚删除，任一发布或最终复核失败会逆序回滚已替换文件。发布完成后清理失败仍保持非成功，但 receipt 明确保留 `restored_to_live=true`、文件统计和安全备份上下文。真实私有状态已累计完成八轮备份—校验—隔离恢复演练；最新一轮为 9 文件、4,238,177 字节、schema v14、`complete`、2/2 固定可选组件存在、0 缺失引用，三步均成功，live 运行履历增量依次为 `+1 / +0 / +0`，且全部目录/文件为 `0700/0600`；真实库未执行恢复。临时环境已验证未知角色前置拒绝、固定可选组件 absent 恢复、不完整备份阻断、文件型 receipt、发布中断全文件回滚、发布后清理失败上下文、无确认参数固定 blocked、恢复前安全备份、数据库丢失恢复、篡改拒绝和数据库最后替换。Runbook 见 `docs/runbooks/compliance-watch-backup-restore.md`，自动轮转和系统调度仍未授权。

Slice 9 进一步承接 Stitch `data_retention_archival_policy` 为 `/compliance-watch/system/retention`：schema v15 保存 `draft / manual_ready` 版本化策略，真实计划按近期全留、周恢复点、月恢复点和最低完整基线区分强制保护/策略保留/人工删除候选。恢复前安全备份、legacy/incomplete、异常目录和最低恢复基线固定保护；策略或受管目录变化会改变计划哈希。Web/API 仅允许 GET/PUT 策略和计划，不提供删除端点；真正删除只走 `prune-backups` 单一 CLI 入口，并要求当前精确哈希、操作人、原因、显式确认以及删除前全候选完整校验。当前真实盘点为 9 份、37,598,825 字节，其中 5 份 complete、4 份 legacy；策略实例为 0，因此 9 份全部强制保护、0 删除候选，系统没有替责任人选择保留周期或执行清理。

当前验证基线：68 个 Python 测试通过，前端 TypeScript/生产构建与 bundle 预算通过，26 个 Playwright smoke 通过；回归包含人用首页入口、法规/经验检索、真实资料状态、项目控制、安全边界以及 390px 页面横向溢出门。更细的历史回归范围继续保留在测试和后续段落中，不以测试数量代替真实人员验收。唯一入口确认上游写入与外部发送均关闭。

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
- 当前上游健康总状态为 `critical`。SQLite 完整，但候选对齐和隐私审计存在告警，正式对象必须回到原始消息/文档核对；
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

1. 按人用前端准则逐页审计首页、法规检索、Checklist 与经验、认证项目、法规变化和周度回顾，补齐加载、空、错误、受限、过期、无结果与 390px 状态；机器术语退到管理或按需展开区。
2. 建立专用 Checklist 资产目录，明确列出 `04.Checklist`、DVT、DVT2、EVT-2 的内容可用性、更新时间、版本关系和待确认项；复用现有白名单只读 Sheet 适配器，把 DVT/EVT 各 42 项做成可浏览、筛选、回原文的历史原件页。
3. 在不自动升级历史资料的前提下，建立“原件候选 → 人工模板 → 项目副本 → 执行 → 复盘 → 人工更新”的经验闭环；模板审核人与适用范围仍由责任人决定。
4. 扩大真实官方法规对象和版本覆盖，补国家、市场、认证简称、中英文别名和标准号的确定性检索；内部清单继续只作为发现索引。
5. 首个真实试点、产品/型号、市场、目标 Gate、项目负责人和九签字责任仍是人工决策门；用户确认前继续本地、可逆、只读和测试工作，不代填真实项目事实。
6. 继续运行现有 2 个法规目标并保持外部写入 0；TÜV SÜD 不绕过 403。备份保留周期、邮箱范围和测试通知目标未授权前继续阻断相应外部动作。
