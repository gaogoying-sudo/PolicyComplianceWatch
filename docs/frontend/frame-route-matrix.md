# Stitch Frame → Route → API 矩阵

更新时间：2026-07-17（Asia/Shanghai）

## 勘察结论

- `stitch/stitch_compliance_watch_intelligence_system/` 含 82 组 `code.html + screen.png` 页面导出，以及一份 `compliance_watch/DESIGN.md` 设计系统。
- 导出没有保留可验证的 Figma Frame ID，因此以下以目录名作为稳定的 `frame_export_id`；真实 Frame ID 记为 `unavailable_in_export`，不得伪造。
- 原始 HTML 大量使用 `href="#"` 和静态演示数据。生产实现只采用其信息层级、页面结构和视觉 Token；所有已开放交互均改为 React Router + 真实本机 API。
- 当前产品已完成法规来源发现、监控、变化研判、系统运营健康、运行审计、只读备份盘点与人工保留计划，标准/版本/条款/解释的只读首版与版本证据覆盖比较，16 个结构化业务来源的注册/版本工作台及其中 11 个 API 字段快照、字段语义人工审核、受控即时记录预览和最小记录证据快照，复用 Knowledge Hub/工作管理事实层的只读知识检索，固定 4 项 Checklist 原件目录、三张 42 项 Sheet 的临时只读浏览与绑定当前原件的本机模板草稿创建/回放，以及基于真实群聊/文档候选的认证接管台、版本化人工项目行动计划、不符合项整改验证、配置基线、受控工程资料、专业复核、相邻版本人工变更说明、九签字支持映射与独立的九签字能力覆盖/缺口升级。高级管理页面保持未开放，不用空壳冒充完成。
- Stitch `weekly_digest_editor` 已重构为真实周窗口的人工摘要工作台：只回放变化、通知审核和运行聚合，误报/演练/未研判固定不可选，最多人工选择五项并生成稳定内容哈希；不自动排名、不持久化预览、不提供发送端点。
- Stitch `notification_center_detail_view` 进一步承接为正文审核与目标绑定 Outbox 两层页面：正文获批后只能从固定 allowlist 准备本机对象，目标/范围必须独立 `reviewed → approved`，发送前复核只追加 `blocked` receipt；没有 dispatch 路由、真实目标或回读能力。

## 首条纵向切片映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `regulatory_intelligence_overview` | `unavailable_in_export` | `/compliance-watch/overview` | 真实覆盖、KPI、连接器健康、五段业务验收证据和最新变化 | KPI Card、Source Health、Evidence-backed Delivery Rail、Guardrail、Table | `GET /api/v1/overview`、`GET /api/v1/system/health` | loading/error/offline/partial/empty/blocked/waiting/operational/evidence-present | loopback，只读 | 已实现 | 删除演示图表；增加健康门、副作用门与不维护第二进度状态的五段证据轨道 | `stitch/.../regulatory_intelligence_overview/screen.png` |
| `candidate_source_audit` | `unavailable_in_export` | `/compliance-watch/sources/candidates` | 候选检索、分页和进入审核 | Filter Bar、Data Table、Status/Confidence | `GET /api/v1/source-candidates` | loading/error/offline/no-results/partial | loopback，只读 | 已实现 | 静态审核表改为真实分页与 URL 查询状态 | `stitch/.../candidate_source_audit/screen.png` |
| `candidate_source_detail_review` | `unavailable_in_export` | `/compliance-watch/sources/candidates/:candidateId` | 证据回溯、接受或忽略候选 | Evidence List、Human Review Panel | `GET candidate`、`POST accept/ignore` | loading/error/empty/blocked/pending | 只写本机私有库；人工原因必填 | 已实现 | 增加 official/institutional 后端硬门；二手来源不可激活 | `stitch/.../candidate_source_detail_review/screen.png` |
| `regulatory_source_library` | `unavailable_in_export` | `/compliance-watch/sources` | 已审核来源实体列表 | Source Card、Status Badge | `GET /api/v1/sources` | loading/error/offline/empty/partial | loopback，只读 | 已实现 | 删除演示来源；目标数按目标 ID 去重 | `stitch/.../regulatory_source_library/screen.png` |
| `source_monitoring_targets` | `unavailable_in_export` | `/compliance-watch/sources/:sourceId` | 来源详情、监控目标和安全测试抓取 | Source Profile、Target Card、Run Receipt | `GET source`、`POST target/test-fetch` | loading/error/empty/pending/success | 抓取仅已审核域名；只写本机快照 | 已实现 | 将静态目标列表连接到 live fetch 与 receipt | `stitch/.../source_monitoring_targets/screen.png` |
| `regulatory_source_library` | `unavailable_in_export` | `/compliance-watch/sources/:sourceId/edit` | 编辑来源元数据、暂停/恢复并查看版本 | Versioned Form、Lifecycle Gate、Version Timeline | `PATCH source`、`POST pause/activate`、`GET versions` | loading/error/validation/pending/paused | 只写本机；操作人和原因必填；不物理删除 | 已实现（扩展） | 来源新增仍经候选接受；域名变更受现有目标兼容门约束 | `stitch/.../regulatory_source_library/screen.png` |
| `configure_monitoring_target` | `unavailable_in_export` | `/compliance-watch/sources/:sourceId/targets/new` | 配置 URL、意图、关联范围和审计原因 | Form Sections、Validation、Guardrail | `GET source`、`POST source targets` | loading/error/validation/pending | HTTPS/同官方域/SSRF 硬门 | 已实现 | 默认 `active_test`；不允许跨官方域名 | `stitch/.../configure_monitoring_target/screen.png` |
| `configure_monitoring_target` | `unavailable_in_export` | `/compliance-watch/sources/:sourceId/targets/:targetId/edit` | 编辑目标、暂停/恢复并保存新版本 | Versioned Form、Lifecycle Gate | `GET/PATCH target`、`POST pause/activate` | loading/error/validation/pending/paused | HTTPS/同官方域/SSRF 硬门；操作人和原因必填 | 已实现 | 使用同一配置语言承接新建与编辑；不覆盖历史 | `stitch/.../configure_monitoring_target/screen.png` |
| `source_monitoring_targets` | `unavailable_in_export` | `/compliance-watch/sources/:sourceId/targets/:targetId/versions` | 回放目标配置版本 | Version Timeline、Status Badge | `GET target`、`GET target versions` | loading/error/empty | loopback，只读 | 已实现（扩展） | 将 Stitch 静态目标卡扩展为可审计版本历史 | `stitch/.../source_monitoring_targets/screen.png` |
| `configure_monitoring_target` | `unavailable_in_export` | `/compliance-watch/sources/:sourceId/targets/:targetId/test` | 执行安全测试抓取并预览结构化运行结果 | Guardrail、Target Profile、Run Preview | `GET target`、`POST test-fetch` | loading/error/blocked/pending/success/partial | 已审核域名；不显示不可信正文；外部写入为 0 | 已实现（扩展） | 独立预览页面替代静态“测试”按钮，失败不冒充无变化 | `stitch/.../configure_monitoring_target/screen.png` |
| `change_intelligence_empty_state` | `unavailable_in_export` | `/compliance-watch/changes` | 变化列表或无事件引导 | Summary Strip、Table、Empty State | `GET /api/v1/changes` | loading/error/empty/partial | loopback，只读 | 已实现 | 同一路由同时承接真实列表和空状态 | `stitch/.../change_intelligence_empty_state/screen.png` |
| `change_intelligence_diff_view` | `unavailable_in_export` | `/compliance-watch/changes/:eventId` | 前后快照、四层解释和人工研判 | Diff Viewer、AI Interpretation、Human Review | `GET change`、`POST change reviews` | loading/error/empty/pending/reviewed | 研判只写本机；网页正文是不可信数据 | 已实现 | 增加 simulation 标识与事实/影响/不确定/人工确认分层 | `stitch/.../change_intelligence_diff_view/screen.png` |
| `notification_center_detail_view` | `unavailable_in_export` | `/compliance-watch/changes/:eventId/notification-preview` | 单个事件的本地通知预览、正文审核与固定目标 Outbox 准备入口 | Preview、Hash、Review History、Approval Gate、Target Allowlist、Dual Confirmation | `GET notification-preview`、`POST notification reviews`、`POST notification outbox` | loading/error/blocked/reviewed/approved/rejected/outbox-ready | 只写本机；payload hash 绑定；目标不可自由输入；准备不发送 | 已实现（受控扩展） | 不实现通用通知收件箱或发送按钮；正文获批不等于目标/范围获批 | `stitch/.../notification_center_detail_view/screen.png` |
| `notification_center_detail_view` | `unavailable_in_export` | `/compliance-watch/notification-outbox/:outboxId` | 回放目标绑定 Outbox、独立目标/范围审核与零副作用发送前复核 | Binding Summary、Server Checks、Versioned Review、Blocked Receipt、Boundary Panel | `GET outbox`、`POST outbox reviews`、`POST dispatch-preflight` | loading/error/draft/reviewed/approved/rejected/blocked/drifted | 固定 allowlist；payload/目标指纹/版本硬门；receipt 不可变；`external_write=0`；dispatch/readback 不可用 | 已实现（Stage E 本地控制面） | 将 Stitch 的通知详情重解释为可审计的发送前控制面；只记录阻断原因，不假装测试发送或生产通知完成 | `stitch/.../notification_center_detail_view/screen.png` |
| `weekly_digest_editor` | `unavailable_in_export` | `/compliance-watch/digests/weekly?week=…&selected=…` | 按周回放真实变化、通知审核和运行事实，由人工选择最多五项并生成绑定哈希的本地摘要 | Week Navigator、Real Metrics、Eligibility Gate、Manual Order、Hash-bound Preview | `GET /api/v1/digests/weekly`、`POST /api/v1/digests/weekly/preview` | loading/error/empty/no-eligible/ready/selected/previewed | loopback；POST 仅计算响应；不排名、不持久化、不发送；外部写入 0 | 已实现（受控重构） | 删除演示“Top 5”自动排序、静态法规和 Publish Broadcast；演练、误报和未研判事件不可选，选择顺序保留在 URL | `stitch/.../weekly_digest_editor/screen.png` |
| `internal_infrastructure_health` | `unavailable_in_export` | `/compliance-watch/system/operations` | 一屏回放当前连接器覆盖、结构化来源核验、最近运行、备份保护和副作用边界 | Status Summary、Real Metrics、Run/Recovery Assurance、Connector Table、Evidence Links | `GET /api/v1/system/health`、`GET /api/v1/system/runs`、`GET /api/v1/system/backup-retention` | loading/error/healthy/degraded/critical/partial | loopback，只读；刷新只重读本机证据；上游写入和外部发送保持关闭 | 已实现（真实运营证据适配） | 删除演示 uptime、云实例、AI token 吞吐和数据库连接数；不提供无证据的导出按钮，改为运行回放与保留策略入口 | `stitch/.../internal_infrastructure_health/screen.png` |
| `system_run_monitoring` | `unavailable_in_export` | `/compliance-watch/system/runs` | 连接健康、运行状态和 receipt 入口 | Health Cards、Run List、Status/Count Signals | `GET system/health`、`GET system/runs` | loading/error/empty/partial/failed | loopback，只读 | 已实现 | 列表行进入独立回放路由，不伪装 partial/failed 为成功 | `stitch/.../system_run_monitoring/screen.png` |
| `system_run_details_log` | `unavailable_in_export` | `/compliance-watch/system/runs/:runId` | 单次运行计数、阶段错误、产物引用和副作用边界回放 | Run Summary、Metric Grid、Error Ledger、Boundary Panel、Sanitized Receipt JSON | `GET /api/v1/system/runs/:runId` | loading/error/not-found/running/partial/failed/blocked/success | loopback，只读；固定 `cwrun_*` ID；敏感键/路径脱敏；不重跑 | 已实现（独立详情） | 不展示静态日志演示；数据库头为事实，receipt 受递归大小上限和脱敏门 | `stitch/.../system_run_details_log/screen.png` |
| `data_retention_archival_policy` | `unavailable_in_export` | `/compliance-watch/system/retention` | 盘点本机备份占用、制定日/周/月恢复点并预览人工删除候选 | Retention Summary、Versioned Policy、Protected Inventory、Hash-bound Manual Queue | `GET/PUT /api/v1/system/backup-retention` | loading/error/unconfigured/draft/manual-ready/empty/candidates | loopback；Web 删除关闭；策略版本/双确认；实际删除只走单一 CLI 入口并要求当前计划哈希；外部写入 0 | 已实现（安全重解释） | 不采用 Stitch 的自动归档开关和静态占用数字；未配置策略时全部保护，页面永不提供删除端点 | `stitch/.../data_retention_archival_policy/screen.png` |
| `global_search_results_overlay` | `unavailable_in_export` | App Shell → `/compliance-watch/knowledge?q=…` | 全局知识与证据搜索入口 | Header Search | `GET /api/v1/knowledge/search?q=` | loading/no-results/error/partial | loopback，只读；最小摘录 | 已实现（路由适配） | 不做浮层演示数据；进入真实知识检索页并保留 URL 查询 | `stitch/.../global_search_results_overlay/screen.png` |
| `dashboard_loading_skeleton_state` | `unavailable_in_export` | 所有已实现路由 | 统一加载反馈 | Loading State | 对应页面 API | loading | 无副作用 | 已实现（中性样式） | 使用可访问状态面板，尚未逐帧还原 skeleton | `stitch/.../dashboard_loading_skeleton_state/screen.png` |
| `404_page_compliance_watch` | `unavailable_in_export` | `*` | 未开放或不存在页面 | 404 State、返回入口 | 无 | not-found | 无副作用 | 已实现 | 明确说明纵向切片边界，不跳到死链接 | `stitch/.../404_page_compliance_watch/screen.png` |

表中 `stitch/...` 均相对于 `stitch/stitch_compliance_watch_intelligence_system/`。

## Slice 6 标准条款库映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `standard_clause_library` | `unavailable_in_export` | `/compliance-watch/standards` | 查询已建档法规/标准对象及真实版本、条款、解释和证据计数 | Search、Object Card、Boundary Notice、Real Counts | `GET /api/v1/normative-documents` | loading/error/empty/no-results/partial | loopback，只读；不声明产品适用 | 已实现 | 仅展示 schema v4 的真实对象；删除静态 IEC 示例、虚构负责人和产品影响 | `stitch/.../standard_clause_library/screen.png` |
| `standard_version_history` | `unavailable_in_export` | `/compliance-watch/standards/:documentId` | 在版本轨迹中选择真实版本，查看该版本条款和官方证据 | Version Rail、Clause List、Evidence Panel、Review Gate | `GET /api/v1/normative-documents/:documentId?version_id=` | loading/error/empty/version-without-clauses | loopback，只读；原始版与合并查阅版法律效力分开 | 已实现（融合） | 将版本历史与条款工作区融合；没有条款索引的版本显示真实空状态，不跨版本复制 | `stitch/.../standard_version_history/screen.png` |
| `standard_version_comparison` | `unavailable_in_export` | `/compliance-watch/standards/:documentId/compare?from=…&to=…` | 并排回放两个真实版本的元数据、官方来源与本机条款索引覆盖 | Version Selectors、Coverage Gate、Real Counts、Side-by-side Clause Index | 复用两次 `GET /api/v1/normative-documents/:documentId?version_id=` | loading/error/insufficient-index/empty/compared | loopback，只读；`from/to` 仅接受当前版本目录白名单；外部写入 0 | 已实现（证据覆盖重构） | 删除演示新增/删除数字、AI 影响和导出；按 `clause_ref` 精确对齐，一侧索引为空时明确不可判断法规新增/删除 | `stitch/.../standard_version_comparison/screen.png` |
| `clause_details_interpretation` | `unavailable_in_export` | `/compliance-watch/standards/:documentId/clauses/:clauseId` | 查看条款释义、解释草稿的事实/判断/不确定/待补证据和官方引用 | Source Summary、Four-layer Interpretation、Evidence List、Applicability Gate | `GET /api/v1/normative-clauses/:clauseId` | loading/error/empty/draft/review-needed | loopback，只读；解释保持 `draft`，适用性保持 `unassessed` | 已实现（边界重构） | 删除 AI 自动结论、虚构产品影响和编辑按钮；最小释义替代完整法规正文 | `stitch/.../clause_details_interpretation/screen.png` |

## Slice 7a 联邦结构化来源映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `data_connectors_management` | `unavailable_in_export` | `/compliance-watch/system/structured-sources` | 查询 12 个真实结构化入口、7 类来源原型、覆盖、API 字段快照和当前映射版本 | Boundary Notice、Real KPI、Search/Archetype Filter、Source Contract Table | `GET /api/v1/structured-sources` | loading/error/empty/no-results/metadata-only/api-verified | loopback，只读；私有 allowlist；不复制正文 | 已实现（业务边界重构） | 删除演示连接器、写权限、“同步全部/新建连接器/测试连接”等按钮；同时显示 8 个 `api_verified` 与 4 个真实缺口 | `stitch/.../data_connectors_management/screen.png` |
| `technical_source_health_dashboard` | `unavailable_in_export` | `/compliance-watch/system/structured-sources/:sourceId` | 回放单一来源的定位、标准字段族、目标对象、不可变映射版本、API 字段合同和禁止自动确认项 | Source Contract、API Snapshot、Field Chips、Version History、Locator、Confirmation Gate | `GET /api/v1/structured-sources/:sourceId` | loading/error/not-found/metadata-only/api-verified/versioned | loopback，只读；字段合同只保存字段/类型/revision/计数；外部写入 0 | 已实现（来源合同适配） | 不虚构抓取成功率、延迟或业务状态；API 字段核验本身明确显示“业务值持久化 0” | `stitch/.../technical_source_health_dashboard/screen.png` |

## Slice 7b 知识检索与 Checklist 原件映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `evidence_based_knowledge_center` | `unavailable_in_export` | `/compliance-watch/knowledge?q=…` | 从既有 Knowledge Hub 与工作管理事实层检索最小证据并回到 HTTPS 原始来源 | Search Bar、Live Provider Rail、Evidence Result、Boundary Notice | `GET /api/v1/knowledge/search` | idle/loading/error/empty/partial/unavailable/results | loopback；immutable/read-only；外部写入 0 | 已实现（证据边界重构） | 删除演示筛选数、AI 解释和虚构 verified；文档级去重，YAML/JSON 元数据与私有群正文 fail-closed 排除 | `stitch/.../evidence_based_knowledge_center/screen.png` |
| `evidence_based_knowledge_center` | `unavailable_in_export` | `/compliance-watch/checklists` | 固定列出 `04.Checklist`、DVT、DVT2、EVT-2 历史原件并说明可浏览性与模板边界 | Asset Catalog、Availability State、Source Link、Boundary Notice | `GET /api/v1/checklist-assets` | loading/error/metadata-only/ready/needs-review/unavailable | loopback；固定白名单；列表不含业务行；上游/外部写入 0 | 已实现（历史原件目录适配） | 不靠通用搜索排序定义资产数量，不把历史原件自动升级为模板 | `stitch/.../evidence_based_knowledge_center/screen.png` |
| `evidence_based_knowledge_center` | `unavailable_in_export` | `/compliance-watch/checklists/:assetId` | 临时只读浏览 DVT/DVT2/EVT-2 真实检查项，并人工选择当前项整理模板草稿 | Real Summary、Filter Bar、Scrollable Checklist Table、Draft Builder、Source Link、Boundary Notice | `GET /api/v1/checklist-assets/:assetId`、`POST /api/v1/checklist-assets/:assetId/template-drafts` | loading/error/not-found/unavailable/schema-changed/empty/results/status-unfilled/draft-selected/draft-saving/source-changed | loopback；严格 7 列/100 项；服务端重读与内容指纹门；附件地址隐藏；只写 owner-only 草稿；上游/外部写入 0 | 已实现（P2 原件浏览 + P3 草稿首切片） | 不展示内部 token/locator/附件地址；草稿不复制历史负责人、完成状态或附件，不生成风险、项目执行或放行状态 | `stitch/.../evidence_based_knowledge_center/screen.png` |
| `evidence_based_knowledge_center` | `unavailable_in_export` | `/compliance-watch/checklist-templates` | 分页查找已发布固定模板、待审草稿与不可覆盖审核结果 | Published Template Catalog、Draft/Review Catalog、Purpose/Scope Summary、Pagination、Boundary Notice | `GET /api/v1/checklist-templates`、`GET /api/v1/checklist-template-drafts` | loading/error/empty/results/previous/next/unreviewed/approved/changes-requested | loopback；owner-only 私有库；已发布版本固定；上游/外部写入 0 | 已实现（P3 审核发布切片） | 不把本机审核标签冒充身份验证、技术签字或 Gate；不把全量总数冒充当前页已加载数 | `stitch/.../evidence_based_knowledge_center/screen.png` |
| `evidence_based_knowledge_center` | `unavailable_in_export` | `/compliance-watch/checklist-templates/:draftId` | 回放草稿用途、适用范围和全部检查项，由责任角色批准发布 v1 或要求重整 | Draft Facts、Selected Item List、Review Decision Form、Immutable Review Result、Original Link | `GET /api/v1/checklist-template-drafts/:draftId`、`POST /api/v1/checklist-template-drafts/:draftId/review` | loading/error/not-found/results/review-invalid/source-changed/reviewed/approved/changes-requested | loopback；草稿版本/哈希并发门；发布前重读原件；两项显式确认；决定不可覆盖；上游/外部写入 0 | 已实现（P3 审核发布切片） | 批准只原子创建本机固定 v1；要求修改时必须另建草稿；不创建项目副本、执行、签字或放行 | `stitch/.../evidence_based_knowledge_center/screen.png` |
| `evidence_based_knowledge_center` | `unavailable_in_export` | `/compliance-watch/checklist-templates/published/:templateVersionId` | 按固定版本 ID 回放经责任角色审核后形成的模板及其审核依据 | Fixed Version Facts、Scope Notice、Selected Item List、Review Record、Origin Draft Link | `GET /api/v1/checklist-template-versions/:templateVersionId` | loading/error/not-found/results | loopback；owner-only 私有库；原件或后续模板变化不改写该版本链接；上游/外部写入 0 | 已实现（P3 固定发布版本回放） | 项目采用和执行只从项目页进入；发布页本身不创建副本，也不将发布解释为技术签字、法规适用性或 Gate 结论 | `stitch/.../evidence_based_knowledge_center/screen.png` |
| `evidence_based_knowledge_center` | `unavailable_in_export` | `/compliance-watch/projects/:projectId`（内联项目 Checklist 执行工作区） | 从已发布固定版本建立不可变项目副本，并逐项人工记录责任、计划、状态、事实、对象证据和偏差 | Version-locked Copy、Lazy Execution Detail、Manual Item Form、Status Summary、Deviation Notice、Boundary Receipt | `POST /api/v1/certification-projects/:projectId/checklists`、`GET /api/v1/certification-projects/:projectId/checklists/:projectChecklistId`、`PUT .../items/:sourceItemId/execution` | empty/copy-created/loading/unrecorded/not-started/in-progress/blocked/completed/not-applicable/open-deviation/saved/stale/error | loopback；owner-only；副本不可变；项目/执行版本并发；完成与已处理偏差需要 confirmed HTTPS 证据；风险/NCR/签字/Gate/上游/外部写入 0 | 已实现（P3 项目副本 + 人工执行） | 不继承历史负责人/状态/附件；不显示完成率或 AI 推荐；执行详情只在展开具体副本时加载，偏差不自动升级为 NCR | `stitch/.../evidence_based_knowledge_center/screen.png` |

## Slice 7c 认证接管候选审阅映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `product_launch_compliance_roadmap` | `unavailable_in_export` | `/compliance-watch/certification-intake` | 从真实群聊/文档候选中筛选并比较高信号工作簇，为人工选择首个项目试点准备证据 | Real KPI、Readiness Gate、Search/Category/Signal/Document Coverage Filter、Candidate Table、3-way Compare Grid、Candidate-specific Document Preview、Pagination | `GET /api/v1/certification-intake`、`GET /api/v1/certification-intake/:candidateId` | loading/error/empty/no-results/selected/max-3/document-gap/message-only/critical/candidate-only | loopback；owner-only 输入；查询值与候选键均为白名单；只读；外部写入 0 | 已实现（候选接管与只读比较适配） | 删除虚构市场计划、日期、完成率和自动推荐；列表先回放样本/特异文档计数并可筛选有文档或仅消息线索，最多三项比较继续展示真实覆盖/近期性、最多两份候选特异文档或明确缺口，正式项目数固定来自真实状态 0 | `stitch/.../product_launch_compliance_roadmap/screen.png` |
| `product_compliance_health_score` | `unavailable_in_export` | `/compliance-watch/certification-intake/:candidateId` | 回放单一候选工作簇的最小消息证据、候选特异关联文档和正式项目晋升缺口 | Evidence Timeline、Related Documents、Promotion Gate、Required Fields、Source Readiness | `GET /api/v1/certification-intake/:candidateId` | loading/error/not-found/candidate/blocked/partial | loopback；哈希候选键；限长脱敏；原始 HTTPS 回链；无晋升端点 | 已实现（候选准备度适配） | 删除虚构健康分、到期证书和 AI 风险结论；文档须在方向相交外命中候选标题标识或非通用词，关系仍不等于项目归属 | `stitch/.../product_compliance_health_score/screen.png` |

## Slice 7d 试点确认草稿映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `product_compliance_health_score` | `unavailable_in_export` | `/compliance-watch/certification-intake/:candidateId/review` | 由人工填写试点范围、当前 Gate、证据边界和审计原因，形成待确认草稿 | Versioned Form、Selection Readiness、Promotion Blockers、Immutable History | `GET/PUT /api/v1/certification-intake/:candidateId/review` | loading/error/not-started/draft/ready/stale/blocked | loopback；只写本机私有库；候选快照 + 草稿版本并发门；正式项目/外部写入均为 0 | 已实现（人工确认扩展并加固） | 不采用虚构健康分或一键晋升；stale 需显式复核，同一 PUT 可安全重试，候选消失后历史只读回放；所有业务字段从空白开始，草稿仍保持九签字与健康门阻断 | `stitch/.../product_compliance_health_score/screen.png` |

## Slice 7e 受控项目建档映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `product_launch_compliance_roadmap` | `unavailable_in_export` | `/compliance-watch/projects` | 展示人工确认后的正式项目台账及待决 Gate、签字和风险总量 | Real Project KPI、Project Ledger、Empty State | `GET /api/v1/certification-projects` | loading/error/empty/projects | loopback；owner-only；外部写入 0 | 已实现（项目控制适配） | 删除虚构路线、百分比和日期；真实库 0 项目时明确空态，不从候选数量冒充项目数 | `stitch/.../product_launch_compliance_roadmap/screen.png` |
| `product_compliance_health_score` | `unavailable_in_export` | `/compliance-watch/projects/:projectId` | 把人工报告位置、G0–G6 四维状态、九签字、开放风险和建档来源分开呈现 | Scope Facts、Four-state Gate Table、Signoff Matrix、Risk Ledger、Source Review | `GET /api/v1/certification-projects/:projectId` | loading/error/not-found/active/blocked | loopback；owner-only；无自动 Gate/签字；外部写入 0 | 已实现（项目详情适配） | 删除虚构健康分；`reported_gate` 不等于批准，初始 Gate/签字全部 fail-closed，0 风险不解释为无风险 | `stitch/.../product_compliance_health_score/screen.png` |

## Slice 7f 项目控制动作映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `product_compliance_health_score` | `unavailable_in_export` | `/compliance-watch/projects/:projectId`（内联控制） | 人工登记风险、分配/决定技术签字、准备四维 Gate 并记录人工决定 | Optimistic Form、Evidence Link、Signoff Assignment/Decision、Gate Decision Gate、Risk Intake | `POST risks`、`PUT signoff assignment`、`POST signoff decision`、`PUT gate`、`POST gate decision` | validation/pending/conflict/blocked/signed/approved/rejected | loopback；只写 owner-only 私有库；操作人/原因/并发令牌/显式确认；外部写入 0 | 已实现（受控扩展） | 不采用 Stitch 虚构健康分和 AI 风险；Gate 批准要求四维状态、confirmed 证据、前序 Gate 和人工选择的所需签字。操作人仅为本机审计标签，不是 SSO/电子签名 | `stitch/.../product_compliance_health_score/screen.png` |

## Slice 7g 风险状态闭环映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `product_compliance_health_score` | `unavailable_in_export` | `/compliance-watch/projects/:projectId`（内联风险控制） | 升级开放风险、用 confirmed 证据关闭，并在出现新事实时受控重开 | Risk State Form、Evidence Gate、Optimistic Token、Closed History | `POST risks/:riskId/transition` | open/escalated/closed/conflict/replayed | loopback；owner-only；显式确认；不可变履历；外部写入 0 | 已实现（受控扩展） | 不使用健康分自动关闭风险；关闭证据必须随本次动作提交，重开保留原关闭历史，状态动作不联动 Gate/签字/通知 | `stitch/.../product_compliance_health_score/screen.png` |

## Slice 7h 项目证据引用桥映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `knowledge_evidence_traceability` | `unavailable_in_export` | `/compliance-watch/projects/:projectId`（内联证据池） | 从知识检索、结构化飞书来源版本或 HTTPS 原文中人工选择来源并建立项目级稳定引用 | Source Tabs、Inline Search、Immutable Version Picker、Explicit Review Gate、Evidence List | `GET /api/v1/knowledge/search`、`GET /api/v1/structured-sources`、`POST /api/v1/certification-projects/:projectId/evidence-links` | idle/loading/error/empty/results/selected/pending/conflict/linked | loopback；owner-only；脱敏引用服务端解析；项目并发令牌；上游写入与外部发送 0 | 已实现（真实来源桥接） | 不采用 Stitch 关系图的演示节点和 AI 自动关联；不保存本机路径、上游主键或正文，项目级关联不批准 Gate、不完成签字、不改变风险 | `stitch/.../knowledge_evidence_traceability/screen.png` |

## Slice 7i 字段语义人工确认映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `technical_source_health_dashboard` | `unavailable_in_export` | `/compliance-watch/system/structured-sources/:sourceId`（内联语义审核） | 把当前 API 字段快照中的原字段人工映射到来源合同声明的标准字段族，并在 schema 变化时强制失效重核 | Snapshot Binding、Multi-select Field Map、Draft/Confirm Gate、Optimistic Token、Immutable Review History | `GET /api/v1/structured-sources/:sourceId`、`PUT /api/v1/structured-sources/:sourceId/semantic-mapping` | blocked/not-started/draft/confirmed/stale/conflict | loopback；只写 owner-only 审核表；业务值/行 locator 持久化 0；外部写入 0；控制证据关闭 | 已实现（受控语义审核扩展） | 不采用 Stitch 的虚构健康评分或自动映射；确认只证明字段语义已人工核对，不确认任一业务值、责任、日期、法规适用性或技术结论 | `stitch/.../technical_source_health_dashboard/screen.png` |

## Slice 7j 结构化记录即时预览映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `technical_source_health_dashboard` | `unavailable_in_export` | `/compliance-watch/system/structured-sources/:sourceId`（内联即时预览） | 默认不建立行快照，由人工限量核对已确认字段的当前真实值形状与隐私边界 | Current Binding、Confirmed Field Picker、Read Limit、Dual Confirmation、Ephemeral Record Cards、Minimal Receipt | `GET /api/v1/structured-sources/:sourceId`、`POST /api/v1/structured-sources/:sourceId/records/preview` | blocked/ready/pending/error/empty/results/has-more/cleared | loopback；飞书只读；1–8 字段/1–20 条；原始 record ID 不返回；预览业务值不持久化；控制证据关闭 | 已实现（临时值核对扩展） | 不采用 Stitch 的虚构健康分、全表下载或默认持久化记录；复杂值隐藏，标量脱敏限长，结果仅停留当前页面 | `stitch/.../technical_source_health_dashboard/screen.png` |

## Slice 7k 最小记录证据快照映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `technical_source_health_dashboard` | `unavailable_in_export` | `/compliance-watch/system/structured-sources/:sourceId`（内联最小快照） | 从一次受控预览中人工选择一条记录，经内容哈希绑定和服务端二次只读核验后保存最小脱敏证据并回放唯一更正链 | Record Selector、Preview Hash、Evidence Status、Retention/Scope Gate、Current Head Lookup、Server Re-read、Immutable Snapshot History | `GET /api/v1/structured-sources/:sourceId`、`GET .../records/:recordRef/evidence-snapshots`、`POST .../records/evidence-snapshots` | blocked/selected/chain-loading/drift/conflict/captured/superseded/history | loopback；owner-only；只保存 1–8 个选中字段；原始 record ID/完整行/自由原因文本/删除/控制证据均关闭 | 已实现并加固 | 不采用 Stitch 的整表同步、自动对象确认或覆盖编辑；浏览器不提交持久化值，`confirmed` 只表示记录归属已核对且尚未关联业务对象；schema v17 强制唯一根/当前链头并阻止 REPLACE 绕过 | `stitch/.../technical_source_health_dashboard/screen.png` |

## Slice 7l 项目记录证据采用映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `knowledge_evidence_traceability` | `unavailable_in_export` | `/compliance-watch/projects/:projectId`（内联记录证据归属） | 回放 owner-only 最小快照，并由人工决定采用或驳回当前项目范围 | Snapshot Replay、Disposition Form、Optimistic Token、Immutable Review History | `GET /api/v1/certification-projects/:projectId`、`PUT .../record-evidence/:snapshotId/review` | pending/adopted/rejected/superseded/conflict | loopback；owner-only；浏览器不回传 cells/`record_ref`；Gate/签字/风险/通知关闭 | 已实现（项目范围处置扩展） | 不采用 Stitch 的 AI 自动关联；采用只建立项目范围关系，旧快照产生 successor 后固定失效，新链头重新待审 | `stitch/.../knowledge_evidence_traceability/screen.png` |

## Slice 7m 跨来源重复证据解析映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `knowledge_evidence_traceability` | `unavailable_in_export` | `/compliance-watch/projects/:projectId`（内联重复解析） | 只对同项目、不同来源、当前已采用快照的共同标准字段精确值生成候选，并由人工三态解析 | Pair Candidate、Shared-field Highlight、Dual Snapshot Replay、Resolution Form、Immutable History | `GET .../record-evidence/duplicate-candidates`、`PUT .../duplicate-resolutions/:pairId` | empty/pending/same-object/different/needs-followup/historical/truncated | loopback；owner-only；无模糊分/自动推荐/物理合并；控制证据与外部写入关闭 | 已实现（人工解析扩展） | 不采用 Stitch 关系图的自动合并；`same_object` 只选择回放锚点，两份快照继续独立保留 | `stitch/.../knowledge_evidence_traceability/screen.png` |

## Slice 7n 产品配置基线草稿映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `product_compliance_health_score` | `unavailable_in_export` | `/compliance-watch/projects/:projectId`（内联配置基线） | 从项目既有型号范围人工建立/修订配置基线草稿，并回放不可变版本及引用快照新鲜度 | Model Scope Picker、Manual Configuration Items、Adopted Snapshot Picker、Dual Confirmation、Immutable Version History | `GET /api/v1/certification-projects/:projectId`、`POST .../configuration-baselines`、`PUT .../configuration-baselines/:baselineId` | empty/draft/ready/partial/stale/conflict/replayed | loopback；owner-only；浏览器只提交快照 ID；自动抽取/技术放行/控制证据/外部写入关闭 | 已实现（首个 Phase 2 业务对象） | 不采用 Stitch 虚构健康分或 AI 自动生成配置；配置值必须人工输入，`ready_for_review` 不等于技术接受或量产基线 | `stitch/.../product_compliance_health_score/screen.png` |

## Slice 7o 配置基线专业复核映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `product_compliance_health_score` | `unavailable_in_export` | `/compliance-watch/projects/:projectId`（内联专业复核） | 由专业责任人对当前不可变配置基线版本做证据绑定的接受/驳回，回放改判履历并在基线或来源变化后显式失效 | Version Binding、HTTPS Evidence Gate、Professional Responsibility Confirmation、Optimistic Tokens、Immutable Review History | `GET /api/v1/certification-projects/:projectId`、`PUT .../configuration-baselines/:baselineId/technical-review` | blocked/pending/accepted/rejected/stale/conflict/replayed | loopback；owner-only；本机标签非身份；只接受对象级 HTTPS 证据；九签字/Gate/风险/外部写入关闭 | 已实现（专业复核扩展） | 不采用 Stitch 健康分或自动放行；专业接受只组织当前基线版本的人工结论，不等于正式技术签字、Gate 或量产基线 | `stitch/.../product_compliance_health_score/screen.png` |

## Slice 7p 配置基线受控工程资料映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `product_compliance_health_score` | `unavailable_in_export` | `/compliance-watch/projects/:projectId`（内联受控资料） | 把人工核对的 BOM、图纸和软件文档号/精确版本/HTTPS 来源绑定当前不可变配置基线版本，并在修订履历中回放 | Artifact Type、Document ID + Revision、HTTPS Evidence、Applicability Note、Triple Confirmation、Version-bound Cards | `GET /api/v1/certification-projects/:projectId`、`POST .../configuration-baselines`、`PUT .../configuration-baselines/:baselineId` | empty/candidate/partial/confirmed/versioned/conflict/replayed | loopback；owner-only；不上传/抓取文件；资料引用不完成九签字/Gate/风险/外部写入 | 已实现（受控工程资料扩展） | 不采用 Stitch 健康分或文件上传演示；只保存最小版本化引用，`confirmed` 仍不等于技术签字或量产放行 | `stitch/.../product_compliance_health_score/screen.png` |

## Slice 7q 配置基线相邻版本人工变更说明映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `product_compliance_health_score` | `unavailable_in_export` | `/compliance-watch/projects/:projectId`（内联变更说明） | 对当前相邻不可变配置版本逐项记录人工影响处置、范围、型号、验证计划和证据，不自动生成 Diff 或影响结论 | Adjacent Version Pair、Impact Disposition、Area + Model Picker、HTTPS Evidence、Dual Confirmation、Immutable History | `GET /api/v1/certification-projects/:projectId`、`PUT .../configuration-baselines/:baselineId/change-assessment` | empty/pending/no-impact/review/verification/blocked/conflict/replayed | loopback；owner-only；两端内容哈希与三重并发门；九签字/Gate/风险/通知/外部写入关闭 | 已实现（人工变更说明扩展） | 不采用 Stitch 的 AI 影响模拟；版本变化只触发人工核对，说明本身不等于测试结果、技术签字或产品放行 | `stitch/.../product_compliance_health_score/screen.png` |

## Slice 7r 专业复核到九签字人工支持映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `product_compliance_health_score` | `unavailable_in_export` | `/compliance-watch/projects/:projectId`（内联签字支持映射） | 由责任人逐项说明当前专业复核可否支持九个独立技术签字点的范围与限制，并在基线或复核修订后自动失效 | Signoff Picker、Three-state Disposition、Scope + Limitation、Four Optimistic Tokens、Dual Confirmation、Immutable History | `GET /api/v1/certification-projects/:projectId`、`PUT .../configuration-baselines/:baselineId/signoff-supports/:signoffCode` | empty/supports/not-supports/followup/stale/conflict/replayed | loopback；owner-only；当前基线/复核/记录/资料硬门；不增加签字证据、不改变签字/Gate、不验证身份、外部写入 0 | 已实现（人工责任边界扩展） | 不采用 Stitch 健康分自动完成签字；映射只组织支持关系，正式签字仍在独立工作台由已分配责任人提交对象级证据 | `stitch/.../product_compliance_health_score/screen.png` |

## Slice 7s 九签字能力覆盖与缺口升级映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `product_compliance_health_score` | `unavailable_in_export` | `/compliance-watch/projects/:projectId`（内联能力覆盖） | 在责任分配与正式签字之外，逐项记录内部覆盖、外部支持候选或能力缺口，以及下一动作和升级触发 | Coverage KPI、Three-state Disposition、Assignment Fingerprint、Scope/Gap/Owner/Target、Triple Optimistic Tokens、Dual Confirmation、Immutable History | `GET /api/v1/certification-projects/:projectId`、`PUT .../signoffs/:signoffCode/capability-coverage` | unassessed/internal-covered/external-support/capability-gap/stale/conflict/replayed | loopback；owner-only；人工评估；不分配或完成签字、不批准 Gate、不联系外部机构、上游/外部写入 0 | 已实现（W20 能力缺口扩展） | 不采用 Stitch 健康分或 AI 人员能力判断；候选机构不等于已委托，责任变化后旧评估只读失效 | `stitch/.../product_compliance_health_score/screen.png` |

## Slice 7t 版本化人工项目行动计划映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `product_launch_compliance_roadmap` | `unavailable_in_export` | `/compliance-watch/projects/:projectId`（内联行动计划） | 由责任人记录项目级或 Gate 级行动、里程碑、交付物、责任、截止、顺序、前置依赖、阻断与完成人工确认，并确定性显示当前下一动作 | Work Plan KPI、Next Action、Action/Milestone/Deliverable Rail、Dependency Gate、Status Machine、Dual Confirmation、Immutable History | `GET /api/v1/certification-projects/:projectId`、`POST .../work-items`、`PUT .../work-items/:workItemId` | empty/planned/in-progress/blocked/review/completed/cancelled/overdue/conflict/replayed | loopback；owner-only；候选不自动生成 WBS；不创建飞书任务/提醒；完成不批准 Gate、不完成签字，外部写入 0 | 已实现（WBS/下一动作扩展） | 不采用 Stitch 的虚构市场、百分比或自动关键路径；只回放人工计划和确定性依赖，不生成健康分或 AI 推荐 | `stitch/.../product_launch_compliance_roadmap/screen.png` |

## Slice 7u 版本化人工不符合项整改验证映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `non_conformity_nc_manager` | `unavailable_in_export` | `/compliance-watch/projects/:projectId`（内联清单）与 `/compliance-watch/projects/:projectId/nonconformities/:nonconformityId` | 由责任人把人工确认的测试/审核偏差按来源事实、根因假设/确认、整改计划、有效性证据、关闭与新事实重开分层回放 | NCR Summary、Finding Evidence、Root Cause State、Corrective Work Item Binding、Closure Gate、Immutable Timeline、Dual Confirmation | `GET /api/v1/certification-projects/:projectId`、`POST .../nonconformities`、`PUT .../nonconformities/:nonconformityId` | empty/open/analysis/corrective-action/verification-pending/closed/reopened/conflict/replayed | loopback；owner-only；HTTPS 对象证据；项目/对象并发；不自动生成根因/计划/风险，不批准 Gate、不完成签字、不通知，外部写入 0 | 已实现（人工 NCR 控制扩展） | 不采用 Stitch 的自由验证日志、自动 CAPA 确认、PDF 导出或一键关闭；关闭要求已完成人工计划、confirmed 验证证据和双确认，旧关闭只作不可变履历 | `stitch/.../non_conformity_nc_manager/screen.png` |

## Slice 7v 版本化样机测试计划与执行映射

| Stitch Frame | Frame ID | Route | 页面用途 | 主要组件 | API | 数据状态 | 权限/副作用 | 状态 | 与设计差异 | 设计截图 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `lab_testing_request_workflow` | `unavailable_in_export` | `/compliance-watch/projects/:projectId`（内联测试工作台） | 由责任人把当前已专业接受的配置基线、样机、依据、最差工况、排期、测试运行、观察事实和结果连接成不可变履历；失败或部分通过只进入人工 NCR 后续提示 | Baseline Context、Manual Test Parameters、Worst-case Rationale、Laboratory/Owner、Execution Gate、Run State Machine、Evidence Lock、Immutable History | `GET /api/v1/certification-projects/:projectId`、`POST/PUT .../test-plans`、`POST/PUT .../test-plans/:testPlanId/runs` | empty/draft/review/scheduled/execution/closed/cancelled/planned/in-progress/completed/aborted/stale/followup-required | loopback；owner-only；HTTPS 对象证据；项目/计划/运行并发；不创建 NCR、不批准 Gate、不完成签字、不推荐实验室、不外发 | 已实现（schema v29） | 删除 Stitch 的 AI Request Summary、实验室优选、周期预测和一键外部提交；实验室与测试依据只接受人工计划，已有运行后执行字段和证据输入锁定 | `stitch/.../lab_testing_request_workflow/screen.png` |

## 交互关系

```text
总览 KPI / 最新变化
  ├─→ 认证接管台 → 服务端证据覆盖筛选（特异文档/仅消息）→ 候选工作簇详情 → 最小消息/标题或特异词关联文档/结构化来源准备度
  │                                      ├─→ 试点确认草稿 → 快照绑定/版本/审计/双重人工确认
  │                                      │                    └─→ 本机认证项目 → 人工行动计划 / 测试计划与运行 / 不符合项 / 项目证据线索池 / 四维 G0-G6 / 九签字 / 开放风险
  │                                      │                                         ├─→ 行动/里程碑/交付物 → 责任/截止/Gate/依赖 → 当前下一动作（不创建外部任务、不联动 Gate/签字）
  │                                      │                                         ├─→ 已接受配置基线 → 样机/依据/最差工况 → 人工测试运行 → 事实结果 → 失败/部分通过 NCR 后续提示（不自动建 NCR/Gate/签字）
  │                                      │                                         ├─→ 来源事实 → 根因假设/确认 → 关联已完成整改行动 → confirmed 有效性证据 → 关闭/新事实重开（不联动 Gate/签字/风险）
  │                                      │                                         ├─→ 知识检索/结构化来源版本/HTTPS → 脱敏引用 → 项目范围（不自动放行）
  │                                      │                                         ├─→ 当前最小快照 → 项目采用/驳回 → 跨来源重复候选人工解析（不合并）
  │                                      │                                         ├─→ 项目型号 + 人工配置值 + 已采用快照 + 受控 BOM/图纸/软件版本 → 版本化配置基线草稿 → 专业接受/驳回 → 相邻版本人工变更说明 / 九签字支持映射（版本/证据失效重核；不完成九签字/Gate）
  │                                      │                                         └─→ 风险登记→升级→证据关闭→新事实重开 / 签字责任→能力覆盖→正式决定（三维分离）/ Gate 准备与决定
  │                                      └─→ 晋升阻断：产品/型号/市场/Gate/责任/九签字/上游健康
  ├─→ 候选来源列表 → 候选详情 → 人工接受 → 来源详情 → 编辑/暂停/恢复/来源版本
  │                                      └─→ 新建监控目标 → 编辑/暂停/恢复
  │                                                            ├─→ 配置版本
  │                                                            └─→ 测试抓取预览
  ├─→ 已审核来源列表 ───────────────────────────────┘
  ├─→ 变化列表 → 变化详情 → 本地通知预览 → 内容复核/批准/驳回 → 固定目标 Outbox → 独立范围审核 → blocked preflight receipt（不发送/不回读）
  │              └─→ 法规周摘要 → 人工选择最多五项 → 绑定哈希本地预览（不持久化/不发送）
  ├─→ 标准条款库 → 法规版本/条款工作区 ─→ 版本证据覆盖比较
  │                                      └→ 条款解释与官方证据
  ├─→ 数据源注册 → 来源合同详情 → API 字段快照 → 字段语义草稿/确认/失效重核
  │                                      ├─→ 已确认字段 → 限量即时记录预览（默认临时值）
  │                                      │                  └→ 人工选择一条 → 当前链头查询/内容哈希 → 服务端二次只读 → 最小不可变快照 / 唯一 supersedes 更正 → 独立双确认的项目范围采用/驳回（仍不放行）
  │                                      └─→ 来源版本引用 → 项目证据线索池（不自动放行）
  ├─→ 全局搜索/知识检索 → 最小脱敏摘录/稳定引用 → HTTPS 原始来源或项目证据线索池
  ├─→ 运行与审计 → 展开单次 Run Receipt
  └─→ 保留与归档 → 真实备份盘点 → 版本化策略/候选预览 → 当前哈希 CLI 手工执行门
```

全局搜索会按当前路由上下文写入认证接管、标准、结构化来源或知识检索 URL；认证接管与法规来源候选列表均把筛选和页码保留在 URL。所有候选工作簇、来源、目标、变化和运行行均进入真实详情、维护页面或展开状态。项目详情已提供内联证据来源选择器；通用证据轻量抽屉尚未实现，候选详情与知识检索页仍分别以内联最小摘录显示。

## 后续 Frame 群

| 群组 | 代表 Frame | 当前决定 |
| --- | --- | --- |
| 标准高级能力 | `standard_to_policy_mapping_view`、`interpretation_review_workflow` | `standard_version_comparison` 已由 Slice 6b 以只读证据覆盖比较承接；完整法律文本差异仍需两侧官方条款索引，项目适用性和技术复核状态具备后再开放其余页面 |
| 知识中心 | `evidence_based_knowledge_center`、`knowledge_evidence_traceability`、`knowledge_relationship_graph` | 搜索中心与固定 Checklist 原件目录/详情已由 Slice 7b 承接，知识/结构化来源到项目卡的稳定引用由 Slice 7h 承接；人工模板、项目副本和复盘治理进入 P3，关系图仍需真实项目与多条真实证据后再开放，不建第二索引 |
| 来源与系统管理 | `data_connectors_management`、`technical_source_health_dashboard`、`data_retention_archival_policy`、`taxonomy_tag_management` | Slice 7a 承接只读来源注册/API 字段合同，Slice 7i 承接本机字段语义人工确认，Slice 7j 承接默认不持久化的限量即时记录预览，Slice 7k 承接服务端二次核验的最小不可变快照，Slice 9 以版本化人工保留计划承接本机备份盘点；`cwrowsnap_*` 到项目对象的采用/驳回、跨来源去重、长期私有证据保留与分类标签编辑仍需后续治理 |
| 全球门户/高级分析 | 各国家门户、热力图、趋势、成本、预测 | 第一阶段 `inactive_candidate`，无真实数据和验收前不开放 |
| 外部集成/通知 | Webhook、Salesforce、SAP、模板与周报 | 已承接本地正文审核、固定目标 Outbox、独立范围审核与 blocked preflight；真实测试目标、dispatch 适配器、回读和生产授权仍未开放 |

## 验证

- 桌面真实渲染：1440px 认证接管台、试点确认草稿、认证项目与展开的 Gate/签字控制表单，既有 1265px 切片内容宽度，页面级横向溢出为 0。三项候选比较已在真实 API 上验证 1/5/0 份候选特异文档，卡片分别显示一份、前两份加剩余数量和明确空缺，底部阻断与动作对齐；私有截图为 `reports/private/compliance-watch/candidate-comparison-evidence-desktop.png`。独立运行详情与项目控制截图仍位于同目录。
- 窄屏真实渲染：390px 视口，认证候选列表改为“比较选择 + 候选摘要”两列，不再要求在 1040px 表格内横向拖动；样本/特异文档、方向、信号、日期和 32px “核对证据”动作保持可见。候选比较的特异文档、空缺、阻断与双动作继续按单列回放；认证候选详情/试点确认草稿、总览、通知、条款解释、独立运行详情和展开的项目控制表单页面级横向溢出为 0。移动端列表私有截图为 `reports/private/compliance-watch/pilot-evidence-filter-mobile-action-390.png`，候选比较截图为 `reports/private/compliance-watch/candidate-comparison-evidence-390.png`；运行详情和项目控制截图仍位于同目录。
- 结构化来源真实渲染：列表→字段合同详情在桌面和 390px 视口均已验收；技术状态明确写为“业务未确认”，最后成功快照与当前健康分开。私有证据为 `reports/private/compliance-watch/structured-source-api-verified-desktop.png` 和 `reports/private/compliance-watch/structured-source-api-verified-390.png`（owner-only `0600`）。
- 即时记录预览与最小证据快照使用拦截响应完成 390px 浏览器验收：字段选择、双确认、限量请求、临时值、`has_more` 不自动翻页、预览内容哈希、记录链头查询、A 记录确认后切换 B 的全部复选框复位、真实布尔确认提交、记录归属核对、请求不携带显示值/record ID、保存回执、不可变历史回放、清除预览后快照仍保留，以及页面级横向溢出 0 均通过；真实库因字段语义审核为 0 保持阻断，没有读取或保存真实业务记录。
- 标准版本比较真实渲染：原始公报版本 0 条本机索引、合并查阅版 5 条索引，页面固定显示覆盖不足并禁止新增/删除结论；1440px 与 390px 均渲染 5 条真实对照行且页面级横向溢出为 0。私有证据为 `reports/private/compliance-watch/standard-comparison-desktop.png` 和 `reports/private/compliance-watch/standard-comparison-390.png`（owner-only `0600`）。
- 认证接管证据覆盖筛选在真实 API 上把 39 个高信号簇确定性拆为 10 个“有候选特异文档”和 29 个“仅消息线索”；列表回放样本/特异文档/可读数，服务端拒绝枚举外值，URL 可重放且不生成评分或推荐。桌面与旧 390px 基线截图为 `reports/private/compliance-watch/pilot-evidence-filter-desktop.png` 和 `reports/private/compliance-watch/pilot-evidence-filter-390.png`；移动端证据动作加固截图为 `reports/private/compliance-watch/pilot-evidence-filter-mobile-action-390.png`（均为 owner-only `0600`）。
- 法规周摘要真实 API 当前周回放 1 个受控误报事件、0 个可选项、1 份本地通知预览和 43 次运行，正确显示 `no_eligible_changes`；浏览器拦截用例另验证两项人工选择、显式调序、POST 选择顺序、稳定哈希预览及“发布广播”不存在。390px 路由进入统一横向溢出门。
- 通知 Outbox 使用浏览器拦截完成完整本地链路验收：正文获批后从 `local_preview` allowlist 准备、两项显式确认、目标/范围 `draft → reviewed → approved` 独立版本递进、payload/目标指纹/乐观并发请求、`blocked/local_preview_not_dispatchable` receipt、`external_write=0`、`readback=not_attempted`、请求不含自由 recipient/webhook、没有 dispatch 按钮；390px 页面级横向溢出为 0。真实库保持 0 个 Outbox、0 次审核和 0 条 dispatch receipt，没有替用户创建目标或发送消息。
- 配置基线受控工程资料、专业复核、相邻版本人工变更说明、九签字支持映射与九签字能力覆盖使用项目拦截响应完成 390px 浏览器验收：BOM 类型、标题、文档号、精确版本、HTTPS 来源、适用范围、三项确认与字段变化后复位、当前资料卡、版本回放、项目/复核/变更/映射令牌、专业接受与支持映射回执，以及能力覆盖处置/范围/缺口/下一动作/升级触发/双确认/三重并发请求均通过；能力覆盖责任变化后显示 `stale`，记录前后仍为 0/9、Gate 不联动、没有外联且页面级横向溢出为 0。真实库保持 0 项目、0 配置基线、0 受控工程资料引用、0 专业复核、0 变更说明、0 支持映射和 0 能力覆盖评估。
- 项目行动计划使用同一项目拦截响应完成浏览器验收：空态、人工计划字段、两个确认框可同时保持、任一业务字段变化后双确认复位、项目并发令牌、请求不携带自动状态、当前下一动作、开放统计、不可变 v1 履历、Gate/签字 0 联动，以及 390px 页面级横向溢出 0 均通过。真实库保持 0 项目、0 计划项，没有代用户安排责任、截止或外部任务。
- 不符合项独立详情使用受控拦截响应完成 390px 浏览器验收：来源事实、人工根因、已完成整改行动、关闭硬门、confirmed HTTPS 验证证据、项目/对象并发令牌、双确认、关闭后不可变履历和 0 页面级横向溢出均通过；请求不携带 Gate 或签字决定，页面不提供 Stitch 的 PDF 导出或一键自动验证。真实库保持 0 项目、0 不符合项，没有代用户登记或关闭业务偏差。
- `frontend/tests/smoke.spec.ts` 自动验证真实健康 API、认证接管真实列表→证据覆盖筛选→最多三项候选比较→详情→试点草稿、双确认→项目骨架、知识检索→选择稳定引用→显式确认→项目证据池、Gate 状态/签字分配/风险登记与风险升级请求合同、不符合项关闭硬门、真实空项目台账、全局搜索→知识检索、真实知识结果与入口健康、标准列表→法规详情→条款解释点击链、结构化来源列表→API 字段快照→语义确认→即时记录预览→最小记录快照、运行列表→独立 receipt 回放、备份保留策略双确认→计划哈希手工门，以及所有已实现列表/详情/编辑/版本/测试页、候选比较和展开项目证据/控制/即时预览表单的 390px 溢出门。新增移动端候选用例还独立断言清单内部 `scrollWidth <= clientWidth`、证据摘要与核对动作可见，并真实导航到晋升阻断详情。
