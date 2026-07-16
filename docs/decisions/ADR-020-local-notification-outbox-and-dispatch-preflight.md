# ADR-020：本地通知 Outbox 与零副作用发送前复核

## 状态

Accepted

## 日期

2026-07-16

## 背景

事件级通知已经具备本地 Markdown 预览、内容哈希和 `reviewed → approved / rejected` 审核，但批准对象仍是“正文草稿”，不是“向某个接收方发送”。当前没有真实测试群/测试邮箱、生产授权、发送适配器或回读合同，`dispatch_available=false` 与 `external_delivery_enabled=false` 必须继续成立。

完整产品要求需要把内容、目标、授权和实际副作用分开，并最终形成 `outbox → 审批 → 发送前复核 → dispatch/readback receipt`。如果现在直接把通知批准状态连接到发送按钮，会把本机审计标签冒充身份授权，也无法证明发送内容、目标和批准版本一致。

## 决定

新增 schema v26 的本地通知控制面：

1. `notification_outbox` 只从已批准、非演练通知建立，绑定通知内容哈希、固定目标 allowlist 条目、目标配置版本和目标配置指纹；不接受自由输入的收件地址、群 ID、webhook 或 URL。
2. 内容审核与 outbox 目标/范围审核分离。`notification_outbox_approvals` 只允许 `draft → reviewed → approved` 或在批准前 `rejected`，每一步绑定同一 payload hash、目标指纹和乐观并发版本。
3. `notification_dispatch_receipts` 是追加式结构化 receipt。当前仅开放“发送前复核”，不开放发送端点；每次复核记录固定 outcome、reason code、payload hash、目标指纹、outbox 版本、耗时、readback 状态和 `external_write`。
4. 当前配置只有 `local_preview`，且 `delivery_enabled=false`。因此所有发送前复核必须 fail-closed，`outcome=blocked`、`external_write=0`、`readback_status=not_attempted`。
5. 未来即使配置被改为 enabled，只要没有独立发送适配器、真实目标授权和用户明确指定的测试范围，复核仍以 `dispatch_adapter_unavailable` 阻断。新增真实飞书/邮件适配器必须另写 ADR 并取得用户授权。
6. outbox 身份、审批和 receipt 均不可覆盖或删除；`INSERT OR REPLACE` 也由数据库触发器阻断。普通审计只保存稳定 ID、状态、哈希、计数和固定原因码，不保存通知正文、收件地址、群 ID、人员信息或自由说明。

## 信任边界与滥用场景

### 信任边界

- 浏览器表单：操作人、说明、payload hash、目标指纹和确认框均是不可信输入；API 做长度、枚举、格式和布尔硬门校验。
- 目标配置：只读取项目固定 allowlist；重复 ID、非法 channel、缺失版本或未知目标均 fail-closed。
- 本机 SQLite：owner-only，但仍使用参数化 SQL、事务、不可变触发器和乐观并发，防止并发覆盖或历史改写。
- 外部系统：当前没有连接；任何外发都超出本 ADR 授权范围。

### STRIDE 摘要

- Spoofing：本机 actor/reviewer 只是审计标签，不是 SSO 或法定身份；界面和 API 必须显式声明。
- Tampering：payload hash、目标指纹、配置版本和 outbox 版本不一致时拒绝；审批和 receipt 不可变。
- Repudiation：每次状态动作和发送前复核都有稳定 ID、时间、固定 reason code 与最小审计。
- Information disclosure：API 不接受或返回真实接收地址、token、cookie、webhook、群 ID 或正文副本；receipt 不存自由说明正文。
- Denial of service：单个通知/目标/哈希/配置组合幂等；列表与输入有固定上限，不调用网络。
- Elevation of privilege：通知内容获批不等于目标获批，目标获批不等于发送授权；不存在从 Web 绕过 preflight 的 dispatch API。

## 运维可观测问题

结构化 receipt 必须能在不读取源码的情况下回答：

1. 某个 outbox 为什么不能发送；
2. 复核时绑定的是哪一版 payload、目标配置和 outbox；
3. 是否发生过任何外部写入或 readback；
4. 目标配置或通知审批是否已经漂移；
5. 同一请求重试是否制造了重复尝试。

当前不新增高基数指标或外部日志依赖；owner-only SQLite receipt 与运行回放是本机产品的权威信号。未来接入真实发送适配器时，必须增加有界 provider、outcome、reason code 和 duration 指标，禁止把目标 ID、邮箱、群 ID、正文或错误原文作为指标标签或普通日志字段。

## 替代方案

### 直接复用 `notifications.status=approved` 作为发送许可

拒绝。该状态只证明正文经过本机审核，不证明目标、接收范围、适配器、生产授权或发送时 payload 未漂移。

### 立即接入飞书或邮件测试发送

拒绝。用户尚未指定测试目标、审批人、消息范围和授权边界；安全规则也要求新增外部服务集成先取得明确批准。

### 只保留前端禁用按钮

拒绝。前端不是权限边界，也无法形成可回放的阻断 receipt；阻断必须由服务端和数据库共同证明。

## 后果

- 产品可以真实体验 outbox 准备、独立审核和发送前复核，但不能把 blocked preflight 宣称为通知闭环完成。
- schema 升级到 v26，备份/恢复会自动纳入三个新表的表级计数和完整性校验。
- 真实外发、回读验证和生产授权仍是 Stage E 的明确未完成项；在用户给出测试目标前，外部写入保持 0。
