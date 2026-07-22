"""Compliance Watch commands, invoked only through run_certification_refresh.py."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Optional, Sequence

from .api import create_app
from .config import RuntimePaths
from .orchestration import Orchestrator


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="run_certification_refresh.py compliance-watch")
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("inventory", help="盘点只读连接器、覆盖与健康")
    commands.add_parser("discover", help="从现有知识自动发现候选来源")
    commands.add_parser(
        "register-structured-sources",
        help="从固定私有清单登记结构化来源与字段映射版本",
    )
    commands.add_parser(
        "verify-structured-sources",
        help="只读核验固定清单中的飞书对象、字段与有限样本形状",
    )
    monitor = commands.add_parser("run", help="运行已激活监控目标")
    monitor.add_argument(
        "--dry-run",
        action="store_true",
        help="仅盘点可运行目标，不发起抓取，也不写快照、事件或通知预览",
    )
    monitor.add_argument(
        "--no-send",
        action="store_true",
        help="兼容显式安全标记；当前版本默认且固定仅生成本地通知预览",
    )
    monitor.add_argument(
        "--simulate-change",
        action="store_true",
        help="在真实 last-good 上生成本机受控演练事件；dry-run 时不执行",
    )
    fetch = commands.add_parser("test-fetch", help="对一个监控目标执行安全测试抓取")
    fetch.add_argument("--target-id", required=True)
    replay = commands.add_parser("replay", help="重建已有事件的本地通知预览")
    replay.add_argument("--event-id", required=True)
    commands.add_parser("report", help="生成私有候选与覆盖报告")
    commands.add_parser("health", help="输出不含私密正文的健康摘要")
    sync_originals = commands.add_parser(
        "sync-normative-originals",
        help="从固定官方白名单下载公开法规原文到 owner-only 本机库",
    )
    sync_originals.add_argument(
        "--asset-id",
        help="只同步一个固定原文资产；不允许提交 URL 或本机路径",
    )
    commands.add_parser(
        "register-normative-company-originals",
        help="校验并登记 owner-only 公司授权法规原文",
    )
    commands.add_parser(
        "normative-monitoring-coverage",
        help="只读列出已核验法规路径、官方入口 ID、策略和当前监控状态",
    )
    import_clause_texts = commands.add_parser(
        "import-normative-clause-texts",
        help="按固定 JSON 文件导入条款级原文/中文对照文本，逐条写审计",
    )
    import_clause_texts.add_argument(
        "--file",
        required=True,
        type=Path,
        help="JSON 文件，内容为 {items:[{clause_id,original_language,...}]}",
    )
    import_clause_texts.add_argument("--actor", required=True)
    import_clause_texts.add_argument("--reason", required=True)
    import_clause_texts.add_argument(
        "--confirm-reference-translation-labeling",
        action="store_true",
        help="确认机器参考译文已如实标注，不会冒充官方中文版本",
    )
    enable_normative = commands.add_parser(
        "enable-normative-monitor",
        help="按已核验目录一次启用一个官方入口；启用后需另行测试抓取",
    )
    enable_normative.add_argument("--source-id", required=True)
    enable_normative.add_argument("--actor", required=True)
    enable_normative.add_argument("--reason", required=True)
    enable_normative.add_argument(
        "--confirm-single-source-enablement",
        action="store_true",
        help="确认已逐项核对站点、抓取方式、频率和版权/访问边界",
    )
    bootstrap_normative = commands.add_parser(
        "bootstrap-normative-monitoring",
        help="幂等建立全部已核验自动入口并逐站抓取本机基线",
    )
    bootstrap_normative.add_argument("--actor", required=True)
    bootstrap_normative.add_argument("--reason", required=True)
    bootstrap_normative.add_argument(
        "--confirm-reviewed-scope",
        action="store_true",
        help="确认仅处理已核验表与可信法规目录，并接受逐站公开只读抓取",
    )
    bootstrap_normative.add_argument(
        "--dry-run",
        action="store_true",
        help="只盘点将建立的范围，不创建目标、不访问官网",
    )
    commands.add_parser("backup", help="创建并校验 owner-only 私有状态备份")
    verify_backup = commands.add_parser("verify-backup", help="校验指定备份的哈希与数据库完整性")
    verify_backup.add_argument("--backup-id", required=True)
    restore_drill = commands.add_parser("restore-drill", help="在隔离目录执行指定备份的恢复演练")
    restore_drill.add_argument("--backup-id", required=True)
    restore_backup = commands.add_parser("restore-backup", help="离线恢复指定备份到本机私有状态")
    restore_backup.add_argument("--backup-id", required=True)
    restore_backup.add_argument(
        "--confirm-offline-restore",
        action="store_true",
        help="确认本地服务已停止并允许替换当前私有状态；执行前会自动创建安全备份",
    )
    commands.add_parser("retention-plan", help="只读预览当前本机备份保留计划")
    prune_backups = commands.add_parser(
        "prune-backups", help="按当前精确计划显式删除本机备份候选"
    )
    prune_backups.add_argument("--plan-hash", required=True)
    prune_backups.add_argument("--actor", required=True)
    prune_backups.add_argument("--reason", required=True)
    prune_backups.add_argument(
        "--confirm-retention-prune",
        action="store_true",
        help="确认候选已核对，并允许不可逆删除当前精确计划中的本机备份",
    )
    serve = commands.add_parser("serve", help="启动本地 API 与前端")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    openapi = commands.add_parser("openapi", help="导出前端类型生成所需 OpenAPI")
    openapi.add_argument("--output", type=Path, default=Path("frontend/openapi.json"))
    return root


def _print(payload: object) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parser().parse_args(argv)
    paths = RuntimePaths.default()
    orchestrator = Orchestrator(
        paths,
        initialize=args.command
        not in {"backup", "verify-backup", "restore-drill", "restore-backup"},
    )
    if args.command == "inventory":
        _print(orchestrator.inventory())
        return 0
    if args.command == "discover":
        _print(orchestrator.discover())
        return 0
    if args.command == "register-structured-sources":
        result = orchestrator.register_structured_sources()
        _print(result)
        return 0 if result["status"] == "success" else 1
    if args.command == "verify-structured-sources":
        result = orchestrator.verify_structured_sources()
        _print(result)
        return 0 if result["status"] in {"success", "partial"} else 1
    if args.command == "run":
        _print(
            orchestrator.monitor(
                dry_run=bool(args.dry_run),
                no_send=bool(args.no_send),
                simulate_change=bool(args.simulate_change),
            )
        )
        return 0
    if args.command == "test-fetch":
        _print(orchestrator.test_fetch(args.target_id))
        return 0
    if args.command == "replay":
        _print(orchestrator.service.preview_notification(args.event_id))
        return 0
    if args.command == "report":
        path = orchestrator.write_report()
        _print({"status": "success", "report": str(path), "external_write": False})
        return 0
    if args.command == "health":
        _print(orchestrator.health())
        return 0
    if args.command == "sync-normative-originals":
        result = orchestrator.sync_normative_originals(asset_id=args.asset_id)
        _print(result)
        return 0 if result["status"] in {"success", "partial"} else 1
    if args.command == "register-normative-company-originals":
        result = orchestrator.register_normative_company_originals()
        _print(result)
        return 0 if result["status"] in {"success", "partial"} else 1
    if args.command == "normative-monitoring-coverage":
        _print(orchestrator.service.normative_monitoring_coverage())
        return 0
    if args.command == "import-normative-clause-texts":
        if not args.confirm_reference_translation_labeling:
            _print(
                {
                    "status": "blocked",
                    "reason": "missing_reference_translation_labeling_confirmation",
                }
            )
            return 1
        source = args.file.expanduser().resolve()
        if paths.root.resolve() not in source.parents:
            raise ValueError("条款文本文件只能位于项目目录内")
        payload = json.loads(source.read_text(encoding="utf-8"))
        items = payload["items"] if isinstance(payload, dict) else payload
        results = []
        for item in items:
            results.append(
                orchestrator.service.record_normative_clause_text(
                    item["clause_id"],
                    original_language=item["original_language"],
                    original_text=item["original_text"],
                    chinese_text=item["chinese_text"],
                    translation_status=item["translation_status"],
                    source_url=item["source_url"],
                    provenance_note=item.get("provenance_note", ""),
                    actor=args.actor,
                    reason=args.reason,
                )
            )
        _print(
            {
                "status": "success",
                "imported": len(results),
                "results": [
                    {
                        "clause_id": result["clause_id"],
                        "text_id": result["text_id"],
                        "status": result["status"],
                        "translation_status": result["translation_status"],
                    }
                    for result in results
                ],
                "external_write": False,
            }
        )
        return 0
    if args.command == "enable-normative-monitor":
        result = orchestrator.enable_normative_monitor(
            args.source_id,
            actor=args.actor,
            reason=args.reason,
            confirm_single_source_enablement=bool(
                args.confirm_single_source_enablement
            ),
        )
        _print(result)
        return 0 if result["status"] == "success" else 1
    if args.command == "bootstrap-normative-monitoring":
        result = orchestrator.bootstrap_normative_monitoring(
            actor=args.actor,
            reason=args.reason,
            confirm_reviewed_scope=bool(args.confirm_reviewed_scope),
            dry_run=bool(args.dry_run),
        )
        _print(result)
        return 0 if result["status"] in {"success", "partial"} else 1
    if args.command == "backup":
        result = orchestrator.backup()
        _print(result)
        return 0 if result["status"] == "success" else 1
    if args.command == "verify-backup":
        result = orchestrator.verify_backup(args.backup_id)
        _print(result)
        return 0 if result["status"] == "success" else 1
    if args.command == "restore-drill":
        result = orchestrator.restore_drill(args.backup_id)
        _print(result)
        return 0 if result["status"] == "success" else 1
    if args.command == "restore-backup":
        result = orchestrator.restore_backup(
            args.backup_id,
            confirm_offline_restore=bool(args.confirm_offline_restore),
        )
        _print(result)
        return 0 if result["status"] == "success" else 1
    if args.command == "retention-plan":
        _print(orchestrator.service.backup_retention())
        return 0
    if args.command == "prune-backups":
        result = orchestrator.prune_backups(
            plan_hash=args.plan_hash,
            actor=args.actor,
            reason=args.reason,
            confirm_retention_prune=bool(args.confirm_retention_prune),
        )
        _print(result)
        return 0 if result["status"] == "success" else 1
    if args.command == "serve":
        if args.host != "127.0.0.1":
            raise ValueError("Compliance Watch 第一版只允许绑定 127.0.0.1")
        if not 1024 <= args.port <= 65535:
            raise ValueError("端口必须位于 1024-65535")
        import uvicorn

        uvicorn.run(create_app(paths), host=args.host, port=args.port, log_level="info")
        return 0
    if args.command == "openapi":
        output = args.output.expanduser().resolve()
        root = paths.root.resolve()
        if root not in output.parents:
            raise ValueError("OpenAPI 只能导出到项目目录")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(create_app(paths, include_frontend=False).openapi(), ensure_ascii=False, indent=2)
            + "\n",
            encoding="utf-8",
        )
        os.chmod(output, 0o644)
        _print({"status": "success", "output": str(output)})
        return 0
    raise AssertionError("unreachable")
