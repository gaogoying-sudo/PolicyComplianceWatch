# 不停认证工作管理

这是 EMC、安规及相关认证工作的本地总控工程。它把飞书中的群消息、文档、会议和任务整理为认证项目、技术要求、测试、整改、报告、变更和审厂等可追溯对象，帮助团队在岗位调整后仍能完整交付认证工作。

当前阶段是“接管与建档”：先建立证据清单和责任边界，再把确认后的事项晋升为正式台账。自动识别结果不直接等于任务、风险或技术结论。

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

## 项目入口

- [项目宪章](docs/project-charter.md)
- [当前状态](docs/current-state.md)
- [认证运营模型](docs/certification-operating-model.md)
- [来源与证据规则](docs/source-and-evidence-policy.md)
- [交付路线图](docs/delivery-roadmap.md)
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

关键架构决定见 [ADR-001](docs/decisions/ADR-001-read-only-certification-projection.md)。

## 验证

```bash
python3 -m unittest discover -s tests -v
python3 scripts/run_certification_refresh.py
git status --short --ignored
```
