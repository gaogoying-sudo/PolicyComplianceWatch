# Compliance Watch 备份与恢复 Runbook

## 目的与边界

本 Runbook 用于保护 Compliance Watch 的本机私有领域状态，包括：

- `compliance_watch.sqlite` 及其中的配置、版本、审计、法规监控、认证接管草稿和运行履历；
- owner-only 结构化来源清单与认证候选盘点；
- 数据库实际引用的网页原始快照和规范化文本。
- owner-only 公司法规资料甄别清单；
- 数据库登记为 `available` 的公开法规原文和公司授权副本。

它不备份、也不写入上游 `work_radar.sqlite`、飞书、邮件、Obsidian 或 Knowledge Hub。报告可重建，运行日志不作为恢复业务状态的必要输入。所有操作继续使用唯一公共入口：

```bash
python3 scripts/run_certification_refresh.py
```

## 日常备份

在代码升级、迁移或重要人工审核前创建备份：

```bash
python3 scripts/run_certification_refresh.py compliance-watch backup
```

成功条件：

- `status=success`；
- `database_integrity=ok`；
- `missing_referenced_files=0`；
- `completeness=complete`；
- manifest schema 为 `compliance-watch-backup/v2`，且可用法规原文的角色、数量、大小和 SHA-256 与备份 SQLite 一致；
- `external_writes=0`、`upstream_write=false`。

备份落在 Git 忽略的 `data/private/compliance-watch/backups/<backup_id>/`。目录必须为 `0700`，manifest 和数据文件必须为 `0600`。不要把备份 ID、manifest 或备份内容复制到公开文档、工单或聊天。

## 人工保留计划与清理

只读预览当前真实备份盘点和保护原因：

```bash
python3 scripts/run_certification_refresh.py compliance-watch retention-plan
```

也可在 loopback 页面 `/compliance-watch/system/retention` 保存版本化策略并查看强制保护、策略保留和人工删除候选。策略没有系统默认值，只有：

- `draft`：只生成计划，不允许执行；
- `manual_ready`：责任人已完成恢复基线与“仅手工执行”双确认，但仍不等于已经授权某次删除。

Web/API 没有删除端点。只有策略为 `manual_ready` 且当前计划存在经人工核对的候选时，才使用同一公共入口显式执行：

```bash
python3 scripts/run_certification_refresh.py compliance-watch prune-backups \
  --plan-hash <current_plan_hash> \
  --actor <local_audit_label> \
  --reason <review_reason> \
  --confirm-retention-prune
```

执行合同：

1. 当前计划哈希必须与策略版本、受管备份清单和 manifest 状态完全匹配；新增、删除、改动备份或策略变化后旧哈希失效；
2. 恢复前安全备份、旧格式、`incomplete`、异常目录、最新完整备份和最低完整基线始终保护；
3. 删除前完整校验全部候选；任一候选的路径、权限、大小、哈希、SQLite 或引用检查失败时，删除数量固定为 0；
4. 没有自动轮转、冷存储或系统调度。删除跨目录不具备整体回滚，因此 receipt 必须保留已删除数量，部分失败不得报告为成功。

## 独立校验

```bash
python3 scripts/run_certification_refresh.py compliance-watch verify-backup --backup-id <backup_id>
```

校验会重新检查：

1. 备份 ID、目录和相对路径不能越界或经过符号链接；
2. manifest 中的文件角色、固定归档路径、相对恢复路径、单例数量，以及 v2 三个固定可选组件的 present/absent 状态符合合同，未知角色在读取恢复目标前即拒绝；
3. 文件数量、大小和 SHA-256 与 manifest 一致；
4. 数据库通过 `PRAGMA quick_check` 和外键检查；
5. schema 版本和全部应用表数量与 manifest 一致；
6. 数据库引用的快照/规范化文件与备份清单覆盖一致。
7. 数据库登记为 `available` 的法规原文全部位于固定目录，且备份角色、相对路径、大小和 SHA-256 与 SQLite 登记一致；公司法规资料清单的时间点存在性也与 manifest 一致。

任何一项失败都返回 `status=failed`，不得继续恢复。含缺失数据库引用文件的灾难现场安全备份可返回“校验成功但 `completeness=incomplete`”，用于保留事故前可用状态；它默认禁止进入演练和真实恢复，不能冒充完整可恢复备份。旧 v1 包只有在其 SQLite 没有登记可用法规原文时才能继续验证/恢复；已经登记正文却没有正文角色的 v1 包返回 `backup_legacy_normative_originals_not_covered`。校验只把 receipt 和结构化日志写入 owner-only 文件，`live_database_receipt_persisted=false`，不会为了记录校验而修改当前 SQLite。

## 隔离恢复演练

```bash
python3 scripts/run_certification_refresh.py compliance-watch restore-drill --backup-id <backup_id>
```

演练会把全部文件恢复到备份根目录下的临时 owner-only 隔离区，复核文件哈希、数据库完整性和表级数量，然后确认删除隔离区。成功时 `restored_to_live=false`、`live_database_receipt_persisted=false`，当前领域库不会改变；隔离区清理失败时固定返回失败，不得伪装演练完成。

建议每次代码迁移后至少演练一次；系统调度尚未授权，因此当前不声明自动周期或自动完成。

## 真实离线恢复

只有发生本机私有状态损坏、误改或丢失时才执行。先完成以下检查：

1. 停止本地 `serve`、监控运行和任何可能写 `compliance_watch.sqlite` 的进程；
2. 记录事故原因和拟恢复的备份 ID；
3. 先运行 `verify-backup`，确认结果成功；
4. 确认恢复会覆盖当前本机私有状态，但不会写上游或外部系统。

然后显式执行：

```bash
python3 scripts/run_certification_refresh.py compliance-watch restore-backup \
  --backup-id <backup_id> \
  --confirm-offline-restore
```

安全语义：

- 没有 `--confirm-offline-restore` 时固定返回 `blocked`；
- 当前数据库可读时，先自动生成 `pre_restore` 安全备份；
- 当前数据库已丢失或损坏时仍可恢复，但 receipt 会明确标记恢复前安全备份不可用；
- 全部文件先在 owner-only 隔离区物化并复核，再为现有目标建立本次发布专用的回滚副本；
- 内容大小和 SHA-256 已与目标一致的文件跳过重复发布；其余数据文件按固定角色顺序发布，数据库最后原子替换；任一复制、哈希或数据库复核失败时，已发布文件按逆序回滚，避免留下新旧混合状态；
- `structured-sources.v1.json`、`certification_intake.json` 或 v2 的 `normative-company-sources.v1.json` 在备份时不存在、恢复时存在，视为需要可回滚删除，避免较新的独立状态穿越到旧数据库时间点；
- 数据库登记的法规原文与抓取快照一起在数据库替换前发布；哈希一致的文件跳过，任一原文复制或复核失败都会进入同一逆序回滚；
- 旧的 WAL/SHM sidecar 只在数据库最终替换前、完成离线 checkpoint 后清理；
- 恢复后的旧 schema 只允许向当前代码已知迁移版本前进，不接受未来未知 schema；
- 不删除备份中未引用的现有快照文件；它们是无活动引用的私有孤儿，不会进入恢复后的正式状态。

恢复完成后立即执行：

```bash
python3 scripts/run_certification_refresh.py compliance-watch health
python3 scripts/run_certification_refresh.py compliance-watch verify-backup --backup-id <backup_id>
python3 -m unittest discover -s tests -v
```

再只读打开监管总览、认证接管台、标准库和运行审计，确认项目候选、配置版本、快照、变化、审核和通知预览可回放。不要用一次页面能打开代替数据库和证据链验证。

## 回滚恢复

如果恢复后发现目标备份不正确，先停止本地服务，找到本次 receipt 中的 `safety_backup_id`，重复“校验 → 隔离演练 → 显式离线恢复”。若 `safety_backup_status=unavailable`，表示事故发生时当前数据库已经不可读或不存在，不能声称存在可回滚的恢复前状态。

## Receipt 与排障

每次操作都会在 `reports/private/compliance-watch/runs/` 留下 owner-only JSON receipt，并在本地结构化日志中记录稳定事件名。关注字段：

- `status`：`success`、`partial`、`blocked` 或 `failed`；
- `backup_id`、`safety_backup_status`；
- `files_verified`、`files_restored`、`bytes_verified`；
- `database_schema_version`、`database_integrity`；
- `missing_referenced_files`；
- `completeness`：正常可恢复备份为 `complete`；`incomplete` 只保留灾难现场已有内容，默认不可演练或恢复；
- `files_restored`、`files_removed`、`files_unchanged` 与 `cleanup_status`；发布完成后清理失败时仍为非成功，但必须保留 `restored_to_live=true` 和安全备份上下文；
- `live_database_receipt_persisted`：独立校验和隔离演练固定为 `false`，备份和真实恢复可写 live SQLite 运行履历；
- `errors[].stage` 与稳定 `error_code`；
- `plan_hash`、`delete_candidate_count`、`backups_deleted`、`bytes_deleted`：只在人工保留清理 receipt 中出现；
- `external_writes=0`、`upstream_write=false`。

常见失败：

| error_code | 含义 | 动作 |
| --- | --- | --- |
| `invalid_backup_id` | ID 非法或含路径穿越形态 | 重新从 owner-only receipt 复制准确 ID |
| `backup_hash_mismatch` / `backup_size_mismatch` | 文件被改动或损坏 | 禁止恢复，改用另一份已校验备份 |
| `backup_manifest_role_invalid` / `backup_manifest_role_path_invalid` | manifest 含未知角色或角色与归档路径不匹配 | 视为备份包被篡改或格式不受支持，禁止恢复 |
| `backup_manifest_optional_presence_invalid` | 对应格式的固定可选组件 present/absent 合同与文件清单冲突 | 视为 manifest 不一致，禁止恢复 |
| `backup_referenced_file_missing` | 当前库引用的抓取快照、规范化文本或法规原文缺失 | 普通备份失败；先修复来源或使用已有完整备份恢复 |
| `backup_normative_original_metadata_mismatch` | 法规原文的大小或 SHA-256 与 SQLite 登记不一致 | 禁止生成/恢复该备份；重新核对文件来源与资产登记，不自动改写元数据 |
| `backup_legacy_normative_originals_not_covered` | v1 包的 SQLite 已登记可用法规原文，但旧格式没有保存正文 | 保护该历史包但不得用于恢复；改用已校验的 v2 完整备份 |
| `backup_incomplete_not_restorable` | 备份记录了缺失引用，只能作为灾难现场保留件 | 改用 `completeness=complete` 的已校验备份；不得强行恢复 |
| `offline_restore_confirmation_required` | 未通过显式恢复门 | 先停止服务、完成校验，再决定是否带确认参数执行 |
| `offline_restore_database_busy` | 数据库仍被写入或无法完成 checkpoint | 停止本地服务和运行任务后重试 |
| `backup_schema_version_not_supported` | 备份来自当前代码不认识的未来 schema | 切换到匹配代码版本，禁止强行恢复 |
| `backup_restore_rollback_failed` | 发布失败后至少一个目标未能恢复到发布前副本 | 保持服务停止，使用 `safety_backup_id` 人工核验并恢复 |
| `backup_restore_drill_cleanup_failed` / `backup_restore_cleanup_failed` | owner-only 隔离副本未能确认删除 | 不声明成功，保持目录私有并人工清理后复跑 |
| `retention_prune_confirmation_required` | 未提交显式清理确认 | 回到计划页核对候选；不要用脚本绕过确认门 |
| `retention_policy_not_manual_ready` | 策略仍为草稿或未配置 | 由责任人先定义并双确认恢复基线；系统不代填策略 |
| `retention_plan_stale` | 提交的计划哈希与当前策略/目录不一致 | 重新运行 `retention-plan` 并从头核对，不复用旧哈希 |
| `retention_candidate_not_complete` / `backup_hash_mismatch` | 至少一个候选未通过删除前完整校验 | 删除数量应为 0；保留现场并修复或重新规划 |

## 历史验证基线

2026-07-16 真实私有目录共有 9 份备份，已完成 8 次独立校验和 8 次隔离恢复演练；最近一次完整三步演练的备份为 9 个文件、4,238,177 字节、schema v14、`complete`、2/2 固定可选组件存在、0 个缺失引用，三步均成功，live SQLite 运行履历增量依次为 `+1 / +0 / +0`，全部目录/文件为 `0700/0600`，外部写入为 0。真实库未执行恢复。schema v15 保留计划对当时 9 份、37,598,825 字节盘点返回策略未配置、全部保护、0 删除候选；未执行真实清理。当时 live SQLite 已迁移到 schema v28，代码的 65 个 Python 回归和 22 个 Playwright smoke 全部通过；临时环境额外验证了未知 manifest 角色前置拒绝、固定可选组件 absent 恢复、校验/演练不写 live SQLite、不完整备份默认禁止恢复、发布中断后全文件回滚、主操作失败时的二次清理失败证据、发布完成后清理失败仍保留 `restored_to_live`/安全备份上下文、确认门、恢复前安全备份、数据库丢失恢复、篡改拒绝、owner-only 权限、保留策略双确认、陈旧哈希拒绝、删除前全候选预检，以及新增应用表进入备份表计数。

2026-07-17 00:55 的 P0 基线新增完整备份 `cwbackup_a58da8c3fa517e779df3`：9 个文件、4,902,849 字节、schema v29、`complete`、2/2 固定可选组件存在、0 个缺失引用；独立校验和隔离恢复演练均成功，`restored_to_live=false`、上游写入与外部写入均为 0。该时点共有 11 份备份，策略仍未配置，因此 11 份全部保护、0 删除候选。该时点代码的 68 个 Python 回归、生产构建和 26 个 Playwright smoke 全部通过；私有目录/文件复核为 `0700/0600`。

2026-07-26 13:05 为当前 schema v49 新建 owner-only v2 完整备份：169 个文件、60,512,118 字节、3/3 固定可选组件存在、0 个缺失引用，数据库完整。创建后的独立校验与隔离恢复演练均成功，169 个文件全部恢复复核，`restored_to_live=false`、`live_database_receipt_persisted=false`，隔离临时目录已清理；live 库随后复核仍为 schema v49、`quick_check=ok`、外键异常 0。该时点共有 45 份备份、640,846,550 字节，策略未配置，因此全部保护、删除候选 0、异常备份 0；没有执行真实恢复或清理，上游写入和外部写入均为 0。为避免在公共文档复制私有恢复定位信息，本段不记录具体备份 ID；准确 ID 仅保存在 owner-only receipt 和保留计划中。

2026-07-26 14:18 在 schema v50 权利状态迁移前再次创建 schema v49 owner-only v2 完整恢复点：169 个文件、60,512,118 字节、3/3 固定可选组件存在、0 个缺失引用，数据库完整。独立校验与隔离恢复演练均成功，169 个文件全部恢复复核，`restored_to_live=false`、`live_database_receipt_persisted=false`；随后 live 库迁移到 schema v50 并通过 `quick_check` 和外键检查。此时共有 46 份备份、701,358,668 字节，策略仍未配置，因此 46 份全部保护、删除候选 0、异常备份 0；没有执行真实恢复或清理，上游写入和外部写入均为 0。具体备份 ID 仍只保存在 owner-only receipt 和保留计划中。
