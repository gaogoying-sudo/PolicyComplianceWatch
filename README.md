# 不停认证工作管理

这是给认证人员、研发、项目经理和管理者使用的 EMC、安规及相关认证业务产品。它首先帮助人完成三件事：查清法规和标准、找到已有 Checklist 与认证经验、推进真实认证项目；后台再负责来源、审计和防误操作。

产品最核心的两项能力是**法规检索**和**Checklist/认证经验沉淀**。前端按人的任务和业务语言组织，schema、hash、receipt、locator、API、Outbox 和编排只属于后台管理或诊断，不作为普通页面的主要内容。页面内容合同见 [人用前端内容与交互准则](docs/frontend/human-facing-content-standard.md)。

当前阶段是“接管与建档”：已有线索和资料先供人工核对，确认后才进入正式项目。系统不会从群聊自动生成项目、风险、技术结论或签字。

当前人用入口：

- **法规检查**：按国家、市场、认证项目、标准号和检查日期核对版本、官方来源与资料缺口；
- **Checklist 原件**：直接浏览 DVT、DVT2、EVT-2 历史检查项并回到原文；
- **经验检索**：查测试整改、报告证书、审厂一致性和历史案例；
- **认证项目**：看负责人、下一步、当前卡点、测试、整改和待签事项。

认证接管台提供一键、透明、可撤销的“首批人工核对范围”：固定使用“高信号 + 有候选特异文档”两个既有条件缩小清单，同时继续明确高信号只代表规则命中强度，不评分、不推荐，也不判断项目适用性。

候选列表同时显示并可筛选本机核对进度：`未开始 / 草稿 / 待人工确认 / 证据已变化 / 已建立项目`。这些状态只来自本地审计记录、候选快照和已建项目，不会自动创建项目，也不代表法规适用性或技术结论已经确认。

首个真实试点按 [人工选择与建档验收 Runbook](docs/runbooks/certification-pilot-selection-acceptance.md) 执行：先只读筛选、最多三项比较和原始证据核对，再由公司责任人决定是否保存本机草稿和双确认建档。只读试跑不得创建草稿或项目。

## 快速开始

```bash
git clone git@github.com:gaogoying-sudo/PolicyComplianceWatch.git
cd PolicyComplianceWatch
python3 scripts/run_certification_refresh.py
```

默认只读：

`/Users/kaf/Documents/工作管理/data/work_radar.sqlite`

并生成本地私有产物：

- `data/private/certification_intake.json`
- `reports/private/certification-intake.md`

私有产物包含内部群名、最小证据摘录和飞书来源链接，已被 Git 忽略。

## 体验 Compliance Watch

首次构建前端：

```bash
cd frontend
npm ci
npm run build
cd ..
```

盘点与发现仍通过唯一公共入口：

```bash
python3 scripts/run_certification_refresh.py compliance-watch inventory
python3 scripts/run_certification_refresh.py compliance-watch discover
python3 scripts/run_certification_refresh.py compliance-watch register-structured-sources
python3 scripts/run_certification_refresh.py compliance-watch verify-structured-sources
python3 scripts/run_certification_refresh.py compliance-watch health
python3 scripts/run_certification_refresh.py compliance-watch run --no-send
python3 scripts/run_certification_refresh.py compliance-watch sync-normative-originals
python3 scripts/run_certification_refresh.py compliance-watch register-normative-company-originals
python3 scripts/run_certification_refresh.py compliance-watch normative-monitoring-coverage
python3 scripts/run_certification_refresh.py compliance-watch serve --host 127.0.0.1 --port 8765
```

`run --no-send` 会只读抓取当前启用的法规监控目标并写入本机私有运行 receipt；当前实现固定为本地通知预览，不提供外部 dispatch。每个成功目标的规范化 last-good 可从法规监控卡片或来源详情以纯文本在本机打开；页面不会执行抓取到的 HTML，公开 PDF 监控只展示文件元数据与哈希，完整正文仍使用已登记原文或公司授权副本。

`sync-normative-originals` 只从固定官方域名下载公开法规原文；官方单项页明确因采标版权不提供文本阅读服务的资产只登记为 `license_required`，不会尝试下载或缓存。`register-normative-company-originals` 只校验公司已经持有并下载到 owner-only 私有目录的授权副本，不绕过付费墙，也不把公司文件上传、外发或写回飞书。`backup` 生成的 owner-only v2 完整包会按数据库引用保存已登记可用原文与公司甄别清单，并可通过 `verify-backup`、`restore-drill` 和显式离线恢复复核；完整边界见 [ADR-037](docs/decisions/ADR-037-owner-only-normative-original-backup-and-restore.md)。

法规监控仍保留按站点逐项启用入口，用于后续增量核验：先从只读覆盖清单取得固定 `source_id`，核对站点、策略、频率与版权/访问边界后，一次启用一个入口，再单独建立 last-good。当前已核验全范围也可在一次显式范围确认后通过 `bootstrap-normative-monitoring` 幂等铺开；它只给新目标或缺少 last-good 的目标抓取基线，重复运行不会再次访问已有基线的官网。

```bash
python3 scripts/run_certification_refresh.py compliance-watch normative-monitoring-coverage
python3 scripts/run_certification_refresh.py compliance-watch enable-normative-monitor \
  --source-id <cwnormsource_id> \
  --actor <local_audit_label> \
  --reason <review_reason> \
  --confirm-single-source-enablement
python3 scripts/run_certification_refresh.py compliance-watch test-fetch --target-id <cwtarget_id>
python3 scripts/run_certification_refresh.py compliance-watch bootstrap-normative-monitoring \
  --actor <local_audit_label> \
  --reason <review_reason> \
  --confirm-reviewed-scope
```

启用命令只写本机来源/目标配置，不执行抓取，也不确认产品适用性；`test-fetch` 成功后才会形成 owner-only last-good。重复抓取内容相同时不会创建重复快照或变化事件。人工条件查询入口固定不可启用自动抓取。

私有状态备份和恢复仍只走同一入口：

```bash
python3 scripts/run_certification_refresh.py compliance-watch backup
python3 scripts/run_certification_refresh.py compliance-watch verify-backup --backup-id <backup_id>
python3 scripts/run_certification_refresh.py compliance-watch restore-drill --backup-id <backup_id>
python3 scripts/run_certification_refresh.py compliance-watch retention-plan
```

真实恢复只允许在本地服务已停止后显式执行；命令会先创建恢复前安全备份，完整流程见 [Compliance Watch 备份与恢复 Runbook](docs/runbooks/compliance-watch-backup-restore.md)。

备份保留策略只能在 Web 中保存和预览，Web 没有删除端点。真正清理仍需策略处于 `manual_ready`，并通过唯一入口提交当前精确计划哈希、操作人、原因和显式确认：

```bash
python3 scripts/run_certification_refresh.py compliance-watch prune-backups \
  --plan-hash <current_plan_hash> \
  --actor <local_audit_label> \
  --reason <review_reason> \
  --confirm-retention-prune
```

启动后访问：

- 监管总览：`http://127.0.0.1:8765/compliance-watch/overview`
- 法规检索：`http://127.0.0.1:8765/compliance-watch/standards`
- Checklist 原件：`http://127.0.0.1:8765/compliance-watch/checklists`
- Checklist 模板：`http://127.0.0.1:8765/compliance-watch/checklist-templates`
- 法规周摘要：`http://127.0.0.1:8765/compliance-watch/digests/weekly`
- 认证接管台：`http://127.0.0.1:8765/compliance-watch/certification-intake`
- 系统运营健康：`http://127.0.0.1:8765/compliance-watch/system/operations`
- 保留与归档：`http://127.0.0.1:8765/compliance-watch/system/retention`

系统运营健康页实时只读汇总连接器覆盖、结构化来源核验、最近运行、备份保护和上游/外部副作用边界；原 Stitch 演示稿中的 uptime、AI token 吞吐和云数据库连接数没有本机事实源，因此不进入产品。

Checklist 原件目录固定覆盖 `04.Checklist`、DVT、DVT2 和 EVT-2，不再依靠通用搜索排序推断资产数量。DVT、DVT2、EVT-2 当前各 42 项，可按关键词、领域、模块和完成状态临时只读浏览；附件地址与复杂值不会进入普通页面，行内容不落数据库、不写飞书，也不会自动升级为正式模板或项目执行副本。边界与失败语义见 [ADR-025](docs/decisions/ADR-025-ephemeral-checklist-original-browsing.md)。

P3 现已承接“当前原件 → 人工草稿 → 责任角色审核 → 固定发布 v1 → 项目副本 → 人工逐项执行 → 证据绑定复盘建议 → 建议审核 → 人工修订草稿 → 连续发布 v2+”。草稿不复制历史负责人、完成情况、状态或附件；项目副本、执行记录、复盘建议、审核和模板版本分别保留不可变链。只有已完成或不适用的当前执行版本可以提出建议，至少需要一条 confirmed HTTPS 证据；批准建议仍不修改模板，必须由模板责任人再选择建议、核对完整结果并通过既有发布审核。模板新版本永远不回写既有项目副本，也不会自动创建风险/NCR、完成签字或批准 Gate；本机标签不等于组织身份验证。边界见 [ADR-026](docs/decisions/ADR-026-source-bound-local-checklist-template-drafts.md)、[ADR-027](docs/decisions/ADR-027-source-rechecked-checklist-template-review-and-publication.md)、[ADR-028](docs/decisions/ADR-028-version-locked-project-checklist-copies.md)、[ADR-029](docs/decisions/ADR-029-versioned-manual-project-checklist-execution.md) 和 [ADR-030](docs/decisions/ADR-030-evidence-bound-checklist-retrospective-and-manual-revision.md)。

P4 官方法规目录现覆盖 9 个对象、15 个版本、60 个有来源别名、16 条官方来源证据、9 条条款级对照文本（EU LVD / EU RoHS 样例，机器参考译文）和 1 条对象关系，并明确与公司 87 条法规/认证候选线索分层展示。新增 `GB 4706.52 / GB/T 4706.52` 与 `IEC 60335-2-36` 两个商用烹饪设备安全对象；已找到的 `GB/T 4706.1-2024`、`GB/T 4706.52-2024`、`IEC 60335-2-36:2021` 公司副本经权限、路径、SHA-256 和可信对象归属校验后可在本机详情页直接阅读。公司资料甄别结果为 3 份可直接引用、19 条公司资料待核对、19 条官网线索待核验、29 条第三方线索、12 条仅有名称和 5 条缺失或待购买；法规页现可逐条按标准号、名称、国家、领域、甄别状态和监控准备状态筛选 87 条清单，只为 3 条已核验记录提供本机原文入口，不暴露来源地址、原始行号、文件 token、私有 locator 或正文。逐条监控交叉表接受完全相同的已核验官网 URL、EUR-Lex ELI `/oj` 的显式语言变体、已登记公司原文绑定的可信法规对象，以及内容指纹仍一致且官网 URL 已进入监控目录的逐条复核；当前可证明 35 条已经接入自动监控并有 last-good，44 条待核验官方来源、4 条待发现实际来源、4 条待获取或购买资料。它不按名称相似推断覆盖，也不会把 42 条路径、76 个入口误述为 87 条逐条全覆盖。`CNCA-C07-01:2024` 规则本体与第 29 号认证依据标准换版公告仍分成两个对象；版本、条款和官方证据按范围隔离。列表、详情、版本对照和条款详情使用同一检查日期，GB/T 4706.1-2024 与 GB/T 4706.52-2024 在 2026-08-01 前保持“即将实施”，届时才切为当前版本。普通目录不展示 candidate/rejected 对象或内容；原文可读、监控关联和日期切换均不确认具体产品适用性。完整边界见 [ADR-031](docs/decisions/ADR-031-date-resolved-official-normative-catalog-and-alias-search.md)、[ADR-033](docs/decisions/ADR-033-evidence-scoped-normative-inspection-foundation.md)、[ADR-034](docs/decisions/ADR-034-owner-only-normative-originals-and-company-coverage.md)、[ADR-039](docs/decisions/ADR-039-locator-free-company-normative-screening-worklist.md)、[ADR-040](docs/decisions/ADR-040-deterministic-company-normative-monitoring-crosswalk.md)、[ADR-041](docs/decisions/ADR-041-first-reviewed-company-official-source-expansion.md)、[ADR-042](docs/decisions/ADR-042-second-reviewed-company-official-source-expansion.md)、[ADR-043](docs/decisions/ADR-043-third-reviewed-company-official-source-expansion.md)、[ADR-044](docs/decisions/ADR-044-content-bound-reviewed-company-official-source-crosswalk.md)、[ADR-045](docs/decisions/ADR-045-fifth-reviewed-china-fcm-and-rohs-source-expansion.md) 和 [法规检查体验 SOP](docs/runbooks/normative-inspection-experience.md)。

同一法规页现另有“监控覆盖”区域：把已核验官方表中的 42 条法规/认证/标准路径、68 个表内官方入口，以及可信法规目录直接复用的 8 个官方来源统一展示，并区分公开文件、公开页面、官方元数据、官方 API 和人工条件查询策略。当前 74 个可自动入口均已通过固定单入口幂等建立目标并形成 owner-only last-good；2 个条件查询入口固定不自动抓取，责任人在官方入口完成带条件查询后，可保存不含结果集的只追加最小回执，页面按 30 天周期显示待首次复核、当前有效或已到期。页面从真实 `monitor_targets`、抓取运行、last-good、人工回执、原文资产和可信目录分别计算正在监控、抓取受阻、监控 last-good、人工复核与可读原文状态，并提供完整性校验后的本机内容快照入口，不再把公司授权 PDF 冒充监控基线。对直接入口的 403/超时/伪装 404，只允许切换到同一主管机构、标准机构或正式法规登记处的经审核公开端点；FDA 两个主题入口因此保留人用 FDA 回链，并以美国官方 eCFR XML API 监控 21 CFR Part 174 与 Part 186。日常成功目标按频率到期抓取，失败目标一天退避后重试；已有 ETag/Last-Modified 时使用条件请求，HTTP 304 只记录成功回执。运行和人工回执都不确认产品适用性，也不发送外部通知。决定见 [ADR-035](docs/decisions/ADR-035-verified-regulation-monitoring-coverage-catalog.md)、[ADR-036](docs/decisions/ADR-036-reviewed-scope-bootstrap-and-cadence-aware-monitoring.md)、[ADR-038](docs/decisions/ADR-038-append-only-manual-normative-query-receipts.md)、[ADR-041](docs/decisions/ADR-041-first-reviewed-company-official-source-expansion.md)、[ADR-042](docs/decisions/ADR-042-second-reviewed-company-official-source-expansion.md)、[ADR-043](docs/decisions/ADR-043-third-reviewed-company-official-source-expansion.md)、[ADR-044](docs/decisions/ADR-044-content-bound-reviewed-company-official-source-crosswalk.md) 与 [ADR-045](docs/decisions/ADR-045-fifth-reviewed-china-fcm-and-rohs-source-expansion.md)。

经验检索只把会议、测试、项目和原始资料计入业务结果；自动沉淀的 `Codex 对话` 另列为默认折叠的“系统工作记录”，保留追溯但不占业务资料数量，也不会进入项目证据候选。“报告与证书”“审厂与一致性”等预设多主题入口显式匹配任一主题词，普通手输搜索继续按完整短语匹配，不暗中扩大为模糊搜索。Knowledge Hub 与工作管理事实层中的同类型、同日期会议精确镜像只显示一次并保留工作管理引用；一般同名资料仍分别显示。报告与证书入口单独显示标题明确的认证原件清单；当前 0 份不会由一般测试报告或会议提及补齐。审厂与一致性入口则把当前 1 份带原文回链的非会议原件置顶；两类入口的相关会议与经验都默认折叠。

当前可体验认证候选工作簇筛选/最多三项只读比较/详情/晋升阻断、绑定候选证据快照的试点确认草稿、显式双确认的本机项目建档、认证项目列表/详情、项目级证据线索池、结构化记录快照的项目范围采用/驳回、G0–G6 四维状态、九签字和开放风险骨架、法规来源候选审核、来源/监控目标维护、配置版本、暂停/恢复、真实测试抓取预览、快照 Diff、人工研判、本地通知审核/固定目标 Outbox/独立范围审批/blocked 发送前复核、人工法规周摘要、独立周度监控覆盖复核、标准/版本/条款/解释只读证据链、标准版本证据覆盖比较、结构化业务来源注册/API 字段核验/映射版本、既有 Knowledge Hub/工作管理事实层的只读知识检索、运行 receipt 列表与独立脱敏回放页，以及真实本机备份占用、保护原因、保留策略和人工删除候选预览。法规周摘要按周聚合真实变化、通知审核和运行状态，演练/误报/未研判事件固定不可选；人工最多选择五项并显式调序，服务端生成稳定内容哈希，但不自动排名、不持久化预览、不提供发送端点。周度监控覆盖复核另行绑定当前监控目标、同周最新非演练真实运行和变化事实；只有完整覆盖、零变化、零外部写入时才允许人工选择“本周范围内未发现需处理变化”，新运行、范围变化或变化事实改变后旧记录自动显示过期，任一表单字段编辑也会撤销已有双确认。它不发送、不确认法规适用性，也不改变周摘要预览。通知 Outbox 只能从获批的非演练正文和固定 allowlist 目标建立，目标/范围审核与正文审核分离；当前仅有 `local_preview`，preflight 固定记录阻断原因、`external_write=0` 和 `readback=not_attempted`，没有 dispatch 路由。认证接管列表直接显示可回放样本数、候选特异文档总数与可读数，并允许用服务端白名单筛选“有候选特异文档 / 仅消息线索”；这只用于缩小人工核对范围，不生成评分或推荐。候选比较继续回放既有 API 的证据密度、近期性、方向覆盖和阻断条件；候选文档还必须在方向相交之外命中候选标题标识或非通用命中词，避免把全局认证资料重复显示为每个候选的特异证据。每张比较卡直接展开最多两份候选特异文档、原始回链和匹配依据；没有匹配时显示证据缺口而不推断资料不存在。筛选与比较选择保留在 URL 中，不生成综合分、不自动推荐、不写领域库。标准版本比较只对齐现有版本元数据与本机 `clause_ref` 索引；一侧索引缺失时明确阻断“新增/删除”判断，不生成法规变化或产品影响结论。项目证据池可由人工从知识检索、结构化飞书来源的不可变映射版本或 HTTPS 原文建立稳定引用；服务端重新解析脱敏 `source_ref`，不保存本机路径、上游主键或正文，且项目级关联不会批准 Gate、完成签字、创建风险或发送通知。知识/结构化引用当前只到知识块或映射版本；最小记录证据快照可在项目详情经双确认人工采用或驳回并保存不可变处置版本，但只形成项目范围关系，不能用于 Gate、签字或风险控制证据门，这些控制动作继续只接受 HTTPS 原始来源。认证接管台直接读取 owner-only 候选盘点，使用哈希候选键并隐藏原始群/消息 ID 字段；试点草稿只写本机私有库并保留不可变版本与审计，草稿本身不会创建项目。只有当前候选快照、草稿版本、项目负责人、确认人/原因和两项显式确认全部满足时才可建立本机项目；建档后 7 个 Gate 全部未评估、9 个签字点全部未分配、0 自动风险，`reported_gate` 不等于批准。草稿保存使用候选快照 hash 与版本双重并发门；证据变化后必须显式确认已重新核对，候选从当前投影消失后仍可回放脱敏历史，但不能继续保存。所有外部发送保持关闭，来源实体新增仍从人工接受候选开始，不提供物理删除；标准库中的解释保持草稿状态，且不声明任何公司产品已经适用。结构化来源字段核验只保存字段名/类型/revision/计数；只有责任人在即时预览后显式选择一条记录时，才会把 1–8 个脱敏限长值保存为 owner-only 不可变最小快照。知识检索只返回最小脱敏摘录、稳定引用和可用的原始来源链接，不建立第二套索引。备份保留策略没有默认推荐值或自动调度；未配置时全部备份固定保护，实际删除必须通过当前计划哈希和 CLI 显式确认。

项目详情现可在本机登记版本化人工计划、样机测试计划与运行、不符合项和人工确认风险，受控推进风险升级/关闭/重开，分配或记录技术签字，并准备或决定 Gate。测试计划绑定当前配置基线、G2/G3、样机、依据、最差工况、排期和对象级 HTTPS 证据；运行绑定计划执行指纹并记录观察事实与结果。失败或部分通过只形成明确的人工 NCR 后续提示和总览阻断，不自动创建不符合项、生成根因、批准 Gate、完成签字或外发。所有控制动作要求操作人、原因、乐观并发令牌、显式确认和证据硬门；风险关闭必须提交本次 confirmed 证据，重开必须提交新事实证据，Gate 批准还要求前序 Gate 与人工选择的所需签字全部完成。风险转换和 Gate 决定均保留不可变履历。本机操作人文本只是审计标签，不是 SSO 或法定电子签名；签字/Gate 撤销仍未开放。

结构化来源详情现提供字段语义人工确认门：只能把当前 API 字段快照中的原字段映射到来源合同声明的标准字段族，草稿/确认绑定来源版本和 schema fingerprint；字段合同变化后旧审核失效并要求显式重核。该审核只写本机私有库，不保存业务单元格、记录 ID 或行 locator，不确认任何业务状态，也不会让内部引用自动进入 Gate、签字或风险证据门。

结构化 Sheet 缺少子表定位时，适配器只在工作簿恰好包含一个合法子表时自动发现并把 `sheet` locator 写入 owner-only 清单；多子表、非法元数据或显式 locator 冲突均保持 fail-closed，不按标题或顺序猜测。当前 16 个来源中 11 个已形成 API 字段合同，另 5 个多子表或文档型来源保持元数据入口；该提升仍只保存字段名、类型、revision 和有限样本形状，不保存子表标题或业务值。

对健康、`api_verified` 且字段语义已确认的 Bitable，详情页先提供受控即时记录预览：人工选择 1–8 个已确认字段、1–20 条记录并完成双确认后，服务端重核实时 schema，再只读返回限长脱敏值和绑定该次可见内容的哈希。预览本身不落库。在人工选定一条记录并再次确认最小留存与非放行边界、且选择 `confirmed` 时额外确认“记录归属已核对（尚未关联业务对象）”后，服务端会重新只读拉取同一受限窗口、重算 opaque `cwrecord_*` 和内容哈希并保存一个 `cwrowsnap_*` 最小证据快照；值漂移时固定要求重新预览，浏览器不能提交要持久化的显示值。schema v17 保证同一记录只有一个根和一个当前链头，并阻止更新、删除及 `INSERT OR REPLACE` 绕过；更正只能显式追加 supersedes 关系。schema v18 允许责任人在 active 项目中对当前快照做 `adopted / rejected` 项目范围处置，并以项目并发令牌、双确认和不可变版本保护改判历史；旧快照不会自动继承到新链头。schema v19 只从同一项目已采用、来自不同数据源的当前快照中生成确定性重复候选，并在项目页提供双栏人工解析、回放锚点和不可变履历；值相同不会自动合并，`same_object` 也不会修改或删除任一快照。schema v20 在项目页新增版本化产品配置基线草稿：责任人只能从项目既有型号范围选择适用型号并人工填写硬件、结构、软件、BOM、线束、附件或标签值；已采用快照只作为不可变回放引用，不会自动填入声明值。基线只有 `draft / ready_for_review`，引用后来被驳回或更正时派生为 `partial / stale`，不提供技术接受、量产放行或控制证据资格。原始 record ID、未选字段、复杂对象原值和完整行始终不保存；项目采用、重复解析和配置基线均不能进入 Gate、签字或风险控制证据门。当前真实库的项目、字段语义审核、记录证据快照、项目记录处置、重复解析和配置基线均为 0，因此没有代用户填写、读取、保存、采用、解析或放行真实业务配置。

schema v21 在同一项目页新增绑定当前不可变基线版本的专业接受/驳回：只允许 `ready_for_review` 且来源快照仍全部有效的基线，接受至少需要一条 `confirmed` HTTPS 对象级证据，并要求项目/基线/复核三重并发令牌和专业责任/本机身份边界双确认。复核保留不可变版本，基线修订或证据失效后自动变为 `stale`；它不完成九个技术签字点、不批准 Gate，也不是认证基线或量产放行。当前真实库仍为 0 项目、0 配置基线和 0 专业复核。

schema v22 在配置基线版本上新增 1–20 份受控 BOM、图纸或软件资料引用：责任人必须人工核对资料标题、文档号、精确版本、HTTPS 对象级来源和适用范围；`ready_for_review` 要求至少一份且全部为 `confirmed`。资料引用随基线版本不可变，审计只保存计数与哈希，服务端不抓取或复制文件；它不会自动完成九签字、批准 Gate 或形成量产放行。当前真实库仍为 0 项目、0 配置基线、0 受控工程资料引用和 0 专业复核。

schema v23 继续把配置基线的当前相邻版本连接为人工变更关系：责任人必须逐项核对 `vN → vN+1`，填写影响处置、范围、受影响型号、变更摘要、验证计划、专业角色和对象级 HTTPS 证据，并提交项目/基线/评估并发令牌与两端内容哈希。系统不自动 Diff、不生成法规或产品影响结论；基线再次修订后，新过渡重新待评估，旧说明只作不可变回放。变更说明不完成九签字、不批准 Gate、不创建风险或通知。当前真实库仍为 0 项目、0 配置基线和 0 变更影响说明。

schema v24 在同一项目页新增“专业复核 → 九个独立技术签字点”的人工支持映射：只有当前基线版本、当前专业复核、当前已采用记录快照和 confirmed 受控工程资料仍全部有效时，责任人才能逐项记录 `supports / does_not_support / needs_followup`、支持范围、限制、专业角色和原因。映射绑定项目、基线、复核与自身版本并保留不可变履历；基线或专业复核修订后旧映射自动 `stale`。支持映射不增加签字证据、不改变签字状态、不批准 Gate，也不验证本机操作人身份。当前真实库仍为 0 项目、0 配置基线、0 专业复核和 0 签字支持映射。

schema v25 在九个技术签字点上新增独立、版本化的能力覆盖评估：责任人可人工区分 `internal_covered / external_support_required / capability_gap`，记录覆盖范围、限制、行动责任人、下一动作、升级触发和外部支持方候选。评估绑定当前签字责任指纹；主责、专业角色或备份人变化后旧评估自动 `stale`。能力覆盖不分配签字人、不完成签字、不批准 Gate，也不联系外部机构。当前真实库仍为 0 项目和 0 份能力覆盖评估。

schema v26 在通知正文与外部动作之间新增固定目标 Outbox、独立范围审核和不可变发送前复核 receipt：payload hash、目标配置版本/指纹和 Outbox 版本任一漂移均 fail-closed；目标不能自由输入，当前没有真实飞书/邮件目标、dispatch adapter 或回读能力。真实库仍为 0 个 Outbox、0 次范围审核和 0 条 dispatch receipt。

schema v27 在项目详情新增版本化人工行动计划：责任人可记录行动、里程碑和交付物的 Gate、责任、截止、顺序与最多 10 个前置依赖；状态机、依赖完成门、项目/计划项并发令牌、双确认和不可变履历均由服务端强制。候选消息不会自动生成 WBS，计划完成不会批准 Gate、完成技术签字或创建飞书任务/提醒。真实库仍为 0 项目、0 计划项，系统没有代用户安排工作。

schema v28 在项目控制面新增版本化人工不符合项：责任人把测试、审核、报告或量产偏差按来源事实、根因假设/确认、人工计划整改、有效性验证和关闭分层记录；进入验证要求全部关联整改行动已完成，关闭还要求 confirmed HTTPS 验证证据。关闭不会批准 Gate、完成技术签字、关闭独立风险或触发通知；以新事实重开时清空当前根因/整改/验证状态，旧结论只作不可变履历。真实库仍为 0 项目、0 不符合项，系统没有代用户生成根因、整改或关闭结论。

schema v29 在项目详情新增版本化样机测试计划与运行：排期和执行要求当前配置基线已完成专业接受；已有运行后计划执行字段与证据输入锁定。测试结果只描述特定样机、工况和证据下的观察事实，不能代替独立 NCR、Gate 或签字。真实库仍为 0 项目、0 测试计划和 0 测试运行，系统没有代用户推荐实验室、填写样机或生成结果。

## 项目入口

- [项目宪章](docs/project-charter.md)
- [当前状态](docs/current-state.md)
- [认证运营模型](docs/certification-operating-model.md)
- [来源与证据规则](docs/source-and-evidence-policy.md)
- [交付路线图](docs/delivery-roadmap.md)
- [产品整合现状与分阶段验收计划](docs/plans/2026-07-16-认证业务产品整合现状与分阶段验收计划.md)
- [Stitch Frame 到 Route/API 映射](docs/frontend/frame-route-matrix.md)
- [Compliance Watch 备份与恢复 Runbook](docs/runbooks/compliance-watch-backup-restore.md)
- [背景对话消化摘要](docs/background/2026-07-14-安规EMC岗位离职影响-消化摘要.md)

## 当前架构

```text
飞书/本地同步事实层（只读）
             ↓
认证候选识别（关键词 + 来源保留）
             ↓
人工确认与归并
             ↓
项目 / 要求 / 测试 / 问题 / 变更 / 审厂 / 签字
             ↓
认证交付状态与风险升级
```

关键架构决定见 [ADR-001](docs/decisions/ADR-001-read-only-certification-projection.md)、[ADR-002](docs/decisions/ADR-002-compliance-watch-vertical-slice.md)、[ADR-003](docs/decisions/ADR-003-federated-structured-certification-sources.md)、[ADR-004](docs/decisions/ADR-004-controlled-certification-project-establishment.md)、[ADR-005](docs/decisions/ADR-005-fail-closed-project-control-actions.md)、[ADR-006](docs/decisions/ADR-006-controlled-risk-lifecycle.md)、[ADR-007](docs/decisions/ADR-007-opaque-project-evidence-source-refs.md)、[ADR-008](docs/decisions/ADR-008-versioned-structured-source-semantic-mapping-review.md)、[ADR-009](docs/decisions/ADR-009-ephemeral-structured-source-record-preview.md)、[ADR-010](docs/decisions/ADR-010-manual-backup-retention-planning.md)、[ADR-011](docs/decisions/ADR-011-controlled-structured-record-evidence-snapshots.md)、[ADR-012](docs/decisions/ADR-012-controlled-project-record-evidence-disposition.md)、[ADR-013](docs/decisions/ADR-013-human-resolved-cross-source-record-duplicates.md)、[ADR-014](docs/decisions/ADR-014-versioned-project-configuration-baseline-drafts.md)、[ADR-015](docs/decisions/ADR-015-version-bound-configuration-baseline-technical-reviews.md)、[ADR-016](docs/decisions/ADR-016-version-bound-controlled-engineering-artifact-references.md)、[ADR-017](docs/decisions/ADR-017-manual-adjacent-configuration-version-change-assessments.md)、[ADR-018](docs/decisions/ADR-018-version-bound-manual-signoff-support-mapping.md)、[ADR-019](docs/decisions/ADR-019-versioned-technical-signoff-capability-coverage.md)、[ADR-020](docs/decisions/ADR-020-local-notification-outbox-and-dispatch-preflight.md)、[ADR-021](docs/decisions/ADR-021-versioned-manual-certification-project-work-plan.md) 与 [ADR-022](docs/decisions/ADR-022-versioned-manual-project-nonconformity-control.md)。

样机测试计划与运行的版本、证据和副作用边界见 [ADR-023](docs/decisions/ADR-023-versioned-project-test-execution.md)。

人用法规检索与经验产品重心见 [ADR-024](docs/decisions/ADR-024-human-facing-regulatory-search-and-experience-core.md)；固定 Checklist 原件目录与临时只读行浏览见 [ADR-025](docs/decisions/ADR-025-ephemeral-checklist-original-browsing.md)；绑定当前原件的本机模板草稿见 [ADR-026](docs/decisions/ADR-026-source-bound-local-checklist-template-drafts.md)；原件重核后的责任角色审核与固定版本发布见 [ADR-027](docs/decisions/ADR-027-source-rechecked-checklist-template-review-and-publication.md)。

按日期解析官方法规版本与有证据别名检索见 [ADR-031](docs/decisions/ADR-031-date-resolved-official-normative-catalog-and-alias-search.md)。

证据分层、规则/公告关系、日期一致性和数据库范围硬门见 [ADR-033](docs/decisions/ADR-033-evidence-scoped-normative-inspection-foundation.md)。

## 法规检索页面职责（2026-07-21）

法规检索页现以认证工程师的“检索 → 当前版本 → 官方证据 → 适用性缺口 → 后续工作”作为主流程。运行范围、自动监控、last-good、抓取策略和人工查询回执不再展示在法规检索页；README 上文关于监控覆盖的事实仍用于说明后台能力，具体运行与诊断分别进入法规来源管理、系统状态和运行记录。

公司 87 条候选资料不再作为首屏统计或巨大清单。只有用户显式勾选“包含公司历史资料”时，匹配条目才进入结果表，并固定提示尚未完成官方版本和产品适用性核验。当前产品/领域/认证项目仍以已有名称、摘要和别名参与检索；法规加入 Checklist、法规关联项目和适用性结论保存尚无后端写入接口，页面只提供真实工作入口且不会伪造成功。

已登记条款级对照文本的法规，结果行与详情抽屉提供“查看原文对照”，进入左右并排（或官方中文单栏）的逐条对照页；机器参考译文固定标注“未经确认”，不得当作官方中文或正式认证依据。设计见 [ADR-046](docs/decisions/ADR-046-clause-level-bilingual-regulation-compare.md)。体验步骤见 [法规、标准与版本检索体验 SOP](docs/runbooks/normative-inspection-experience.md)。

## 验证

```bash
python3 -m unittest discover -s tests -v
python3 scripts/run_certification_refresh.py
cd frontend && npm run build && npm run test:e2e
git status --short --ignored
```

浏览器回归固定启动当前工作树的 API 与前端，不复用已经运行的旧服务；若默认回环端口被占用，先停止旧服务，或通过 `CW_TEST_API_PORT` 与 `CW_TEST_WEB_PORT` 指定两项已确认空闲的本机端口。
