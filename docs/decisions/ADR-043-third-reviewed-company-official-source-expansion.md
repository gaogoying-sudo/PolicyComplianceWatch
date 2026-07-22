# ADR-043：第三批公司官网候选以可审计版本链接入监控

## 状态

已接受。

## 日期

2026-07-20

## 背景

ADR-042 后已有 34 条路径、51 个表内官方入口和 57 个自动 last-good，但公司 87 条候选仍有 54 条待核验官方来源。本轮按 `docs/current-state.md` 的优先级处理 FDA、ETSI 和其余主管机关身份清楚的公司官网候选，并继续把“公司旧链接”“当前官方状态”和“具体产品是否适用”分开。

官方证据确认：

- FDA 的食品接触材料监管状态页要求逐组分核对 21 CFR 174–179、182–186、prior sanction、TOR 或有效 FCN；FCN 还绑定制造商、物质和使用条件；
- ETSI EN 300 440 V2.1.1 是真实旧版原件，同一未分册工作项随后发布 V2.2.1；后续分册不能按编号相似静默替换；
- 公司 MFDS 链接是 No. 2021-76 英文资料，MFDS 当前英文资料为 No. 2024-29，且页面明确英文版无法律效力。

## 决定

1. 人可审计来源表扩为 36 条连续路径、56 个唯一官方入口：MFDS 路径补入公司旧版回链，新增 FDA 食品接触材料监管状态与 ETSI EN 300 440 版本链两条路径。
2. 公司候选与监控交叉继续只接受完全相同的已核验官网 URL、既定 EUR-Lex 语言等价或已登记可信对象；本轮不引入名称、标准号或标题相似匹配。
3. FDA 两个人用页面对本地只读监控返回 404。系统保留 FDA 证据 URL，不伪装浏览器、不绕过站点；抓取端点改为美国官方 eCFR API 的 21 CFR Part 174 与 Part 186 XML，分别承接一般间接食品添加剂与食品包装 GRAS 条目监控。FDA 页面中的其余 Parts、TOR、FCN 和制造商条件仍由人按具体材料核对，不能用这两个 API 目标冒充全部适用性。
4. ETSI 旧版 PDF 只比较公开文件哈希，工作项页监控版本状态；系统不下载或解析受版权保护的非公开标准正文，也不自动决定 V2.2.1 或后续分册适用于公司产品。
5. 与可信目录复用的 8 个入口合并后，当前运行范围为 64 个入口：62 个自动目标、2 个人工条件查询入口。人工查询仍不自动执行、不保存结果集、不代填回执。
6. 公司 87 条候选的确定性关联由 16 条增至 19 条；剩余 51 条待核验官方来源、12 条待发现实际来源、5 条待获取或购买资料。数量变化不确认任何具体产品适用性。
7. 新增 last-good 必须进入 owner-only v2 完整备份，并通过独立校验和隔离恢复演练。

## 未选择的方案

### 模拟浏览器抓取 FDA 页面

未采用。站点对当前本地监控返回 404；项目不通过伪装 User-Agent、登录或反自动化绕过获取内容。

### 把 FDA 页面简化成一个“FDA 认证”

未采用。FDA 官方说明明确要求按物质身份、授权类型、规格、制造商和使用条件核对，不能压成单一证书或笼统结论。

### 把 ETSI V2.1.1 自动升级到新版本或分册

未采用。工作项和分册的范围演进需要 RF/认证责任人结合频段与产品用途确认。

## 后果

- 法规页动态展示 36 条路径、64 个运行入口和 62 个本机可回放自动入口。
- 公司清单中 19 条候选可证明已有自动 last-good，其余 68 条继续显示真实补证动作。
- FDA、ETSI 和 MFDS 的旧链接、当前官方状态与产品适用性不再混写。
- 产品适用性仍全部保持 `unassessed`；上游写入、飞书/邮件发送和自动合规放行仍为 0。

## 验证

- 定向 Python 回归证明 36 条连续路径、56 个唯一来源、64 个运行入口、62 个自动目标和 2 个人工入口完整且幂等。
- ETSI/MFDS 首次抓取 3/3 成功；FDA 直接入口失败事实保留，切换到经审核 eCFR API 后回执 `cwrun_634fd07143f20a5ddf0a` 为 2/2 成功、2 份新快照、0 变化、0 通知、0 外部写入。
- 幂等回执 `cwrun_5abd96f933d6657f308c` 复用 62 份 last-good，0 次官网访问。
- 真实逐条回放为 87/87、19 条自动 last-good、51/12/5 条分层缺口，私有来源字段未进入 API。
- 完整备份 `cwbackup_a8c335d49cebbb4caafc` 覆盖 146 个文件、52,148,328 字节，0 缺失引用；独立校验和隔离恢复演练成功，`restored_to_live=false`。

## 官方来源

- https://www.fda.gov/food/packaging-food-contact-substances-fcs/determining-regulatory-status-components-food-contact-material
- https://www.fda.gov/food/packaging-food-contact-substances-fcs/inventory-food-contact-substances-listed-21-cfr
- https://www.ecfr.gov/developers/documentation/api/v1
- https://www.etsi.org/deliver/etsi_en/300400_300499/300440/02.01.01_60/en_300440v020101p.pdf
- https://portal.etsi.org/webapp/workprogram/Report_WorkItem.asp?WKI_ID=52892
- https://www.mfds.go.kr/eng/brd/m_15/view.do?seq=72435
- https://www.mfds.go.kr/eng/brd/m_15/view.do?seq=72452
