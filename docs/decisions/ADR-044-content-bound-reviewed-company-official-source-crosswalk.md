# ADR-044：公司法规候选用内容指纹绑定的逐条官网复核扩展确定性交叉

## 状态

已接受。

## 日期

2026-07-20

## 背景

ADR-040 只允许“公司候选本身已是相同官网 URL”或“公司授权原文已绑定可信法规对象”两类确定性关系。这能阻止名称相似误关联，但公司清单中大量来源仍是公司文件夹、第三方旧资料或文件名：即使已经逐条找到并核验官方法规身份，也无法在不改写原始来源快照的前提下进入监控覆盖。

本批高价值缺口包括欧盟机械指令/法规换代和加拿大 ICES-001/ICES-003。官方资料确认：

- [Directive 2006/42/EC](https://eur-lex.europa.eu/eli/dir/2006/42/oj/eng) 与 [Regulation (EU) 2023/1230](https://eur-lex.europa.eu/eli/reg/2023/1230/oj/eng) 是两个独立法律行为；后者总体自 2027-01-20 起适用并废止前者。公司线索中的 `2023/123` 缺少末位 `0`，不能照录为正式编号。
- ISED 的 [ICES-001 Issue 5](https://ised-isde.canada.ca/site/spectrum-management-telecommunications/en/licences-and-certificates/category-ii-equipment-standards-list/ices-001-industrial-scientific-and-medical-ism-equipment) 明确包含其范围内的 ISM 设备并说明感应烹饪设备边界；[ICES-003 Issue 7](https://ised-isde.canada.ca/site/spectrum-management-telecommunications/en/devices-and-equipment/interference-causing-equipment-standards-ices/ices-003-information-technology-equipment-including-digital-apparatus) 面向 ITE/数字装置。两者都不能仅凭产品名称确认适用。

## 决定

1. 保留 owner-only `normative-company-sources.v1.json` 的原始 `source_kind`、内部 locator、标题和编号，不把第三方链接或公司文件夹改写成官网来源。
2. 新增版本控制的 `configs/compliance-watch/normative-company-reviewed-links.v1.json`。每条关系只保存：
   - opaque `item_id`；
   - 绑定候选 `item_id + jurisdiction + category + domain + identifier + title` 的 SHA-256 指纹；
   - 已进入人可审计法规表的公开官方 HTTPS URL。
3. 复核层不保存内部标题、来源链接、行号、文件 token、locator、正文、人员或产品信息。候选内容指纹变化时该关系只对该条失效；不能把旧复核静默套到新内容。
4. 服务端只有在“候选指纹仍一致”且“复核 URL 已存在于已核验监控目录”时才建立关系。未知 URL、失配指纹和缺失候选均不命中，也不回退到名称、标准号、国家或领域相似匹配。
5. 该关系只证明“这条公司候选已逐条核验到这些官方入口”。它不改变原始甄别状态，不确认法规适用性、产品范围、标准版本选择、技术签字或 Gate，也不写上游或发送消息。
6. 本批把人可审计表扩为 40 条路径、64 个表内官网入口；与可信目录复用 8 个入口合并后为 72 个运行入口。70 个自动入口已形成 owner-only last-good，2 个条件查询入口继续保持人工复核。
7. 公司 87 条候选中，确定性关联由 19 条增至 23 条；剩余 47 条待核验官方来源、12 条待发现实际来源、5 条待获取或购买资料。

## 未选择的方案

### 直接改写公司来源清单

未采用。那会把“原始资料来自哪里”与“后续核验到哪个官网”混成一个事实，并丢失第三方或公司文件夹的取证历史。

### 按编号或标题自动关联

未采用。公司线索中已经出现 `2023/123` 这类编号错误；字符串近似不能证明法律身份、版本或适用范围。

### 为每条关系新增数据库写入流程

本批未采用。当前复核量仍适合小型版本控制清单；内容指纹和已核验目录双门足以提供确定性、代码评审和回滚。若以后需要多用户审批，再独立设计身份、版本和审核状态机。

## 后果

- 公司原始资料、官网核验和产品适用性继续分层；后续可以逐批补齐公司文件夹、第三方线索和文件名来源，而不伪造上游事实。
- 前端不新增机器字段，只复用既有“监控准备”状态与计数。4 条新复核在建立基线前显示“策略已定待启用”，抓取成功后自动显示“已有自动 last-good”。
- 配置文件属于公开、可审计工程事实；私有公司清单和法规正文仍留在 owner-only 路径与完整备份中。

## 验证

- 定向单元测试覆盖 40 条连续路径、64 个唯一官网入口、内容指纹一致性、配置不含内部 locator，以及第三方线索通过显式复核后进入确定性关系。
- 首次受限网络运行留下 8 个 DNS 失败 receipt；随后经允许的唯一入口运行 `cwrun_15283a404eeda8efe097` 为 8/8 成功、8 份新快照、0 变化、0 通知、0 外部写入。
- 幂等回执 `cwrun_8a0bcb2a7ee047f26951` 复用 70 份 last-good，网络抓取为 0。
- 真实逐条回放为 87/87、23 条自动 last-good、47/12/5 条分层缺口；4 条新增关系的产品适用性仍未评估。
