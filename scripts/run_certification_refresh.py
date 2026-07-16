#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build a read-only certification intake from the local Work Radar sources."""

from __future__ import annotations

import argparse
import html
import importlib.util
import json
import os
import re
import sqlite3
import sys
import tempfile
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = Path("/Users/kaf/Documents/工作管理/data/work_radar.sqlite")
DEFAULT_CATALOG = Path(
    "/Users/kaf/Documents/工作管理/data/document_knowledge_catalog.json"
)
DEFAULT_SPACES_CONFIG = Path("/Users/kaf/feishu-sync/spaces_config.json")
DEFAULT_HEALTH = Path("/Users/kaf/Documents/工作管理/data/work_radar_health.json")
DEFAULT_JSON = ROOT / "data/private/certification_intake.json"
DEFAULT_REPORT = ROOT / "reports/private/certification-intake.md"
PRIVATE_DATA_ROOT = ROOT / "data/private"
PRIVATE_REPORT_ROOT = ROOT / "reports/private"
LEGACY_CREDENTIAL_SAFETY = Path(
    "/Users/kaf/Documents/工作管理/scripts/credential_safety.py"
)

CATEGORY_LABELS = {
    "emc": "EMC",
    "safety": "安规",
    "certification": "认证流程",
    "factory_audit": "审厂/一致性",
    "change": "变更/关键件",
    "chemical": "化学合规",
}

TAXONOMY: dict[str, tuple[str, ...]] = {
    "emc": (
        "EMC",
        "电磁兼容",
        "传导骚扰",
        "传导测试",
        "辐射骚扰",
        "辐射测试",
        "辐射超标",
        "谐波电流",
        "电压波动",
        "闪烁测试",
        "电压波动和闪烁",
        "浪涌",
        "静电测试",
        "ESD",
        "脉冲群",
        "EFT",
        "电压跌落",
        "抗扰度",
    ),
    "safety": (
        "安规",
        "电气安全",
        "机械安全",
        "防触电",
        "爬电距离",
        "电气间隙",
        "绝缘系统",
        "绝缘测试",
        "耐压测试",
        "接地连续",
        "漏电流",
        "温升测试",
        "阻燃",
        "异常测试",
        "单故障",
    ),
    "certification": (
        "认证",
        "送测",
        "补测",
        "取证",
        "发证",
        "认证机构",
        "检测机构",
        "报告草稿",
        "证书",
        "认证报价",
        "认证方案",
        "适用标准",
        "法规要求",
        "CE认证",
        "FCC认证",
        "UL认证",
        "ETL认证",
        "CB认证",
        "PSE认证",
        "KC认证",
        "NSF认证",
    ),
    "factory_audit": (
        "审厂",
        "验厂",
        "厂检",
        "工厂审核",
        "产品一致性",
        "量产一致性",
        "关键件清单",
        "CDF清单",
        "CDF表",
        "CDF关键件",
        "例行试验",
    ),
    "change": (
        "认证变更",
        "变更报备",
        "关键件变更",
        "关键件评估",
        "替代料",
        "替代件",
        "补测范围",
        "量产切换",
    ),
    "chemical": (
        "RoHS",
        "REACH",
        "食品接触材料",
        "化学合规",
    ),
}

ALL_TERMS = tuple(dict.fromkeys(term for terms in TAXONOMY.values() for term in terms))

HTML_TAG = re.compile(r"<[^>]+>")
WHITESPACE = re.compile(r"\s+")
ASCII_TERM = re.compile(r"^[A-Za-z0-9]+$")
GENERIC_TOKEN_ASSIGNMENT = re.compile(
    r"(?i)(?<![A-Za-z0-9_.-])(?P<key>token)(?P<separator>\s*[:=]\s*)"
    r"(?P<value>[^\s,;&]{1,4096})"
)


def load_credential_redactor():
    """Reuse the upstream, tested credential redactor without importing its app."""
    if not LEGACY_CREDENTIAL_SAFETY.is_file():
        raise RuntimeError(f"缺少凭据脱敏模块：{LEGACY_CREDENTIAL_SAFETY}")
    spec = importlib.util.spec_from_file_location(
        "work_management_credential_safety", LEGACY_CREDENTIAL_SAFETY
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("无法加载凭据脱敏模块")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.redact_credentials


_redact_credentials = None


def legacy_credential_redactor():
    """Load the legacy-only dependency when the legacy refresh path needs it."""
    global _redact_credentials
    if _redact_credentials is None:
        _redact_credentials = load_credential_redactor()
    return _redact_credentials


def redact_for_export(value: Any) -> str:
    """Apply the shared redactor plus the stricter export rule for generic token=."""
    redacted = legacy_credential_redactor()(value)
    return GENERIC_TOKEN_ASSIGNMENT.sub(
        lambda match: f"{match.group('key')}{match.group('separator')}[redacted]",
        redacted,
    )


def term_matches(text: str, term: str) -> bool:
    if ASCII_TERM.fullmatch(term):
        return bool(
            re.search(
                rf"(?<![A-Za-z]){re.escape(term)}(?![A-Za-z])",
                text,
                re.IGNORECASE,
            )
        )
    return term.casefold() in text.casefold()


def classify_text(text: str) -> tuple[list[str], list[str]]:
    """Return matching categories and terms without making a work-state judgment."""
    categories: list[str] = []
    matched_terms: list[str] = []
    for category, terms in TAXONOMY.items():
        hits = [term for term in terms if term_matches(text, term)]
        if hits:
            categories.append(category)
            matched_terms.extend(hits)
    return categories, list(dict.fromkeys(matched_terms))


def sanitize_excerpt(value: str, limit: int = 220) -> str:
    """Strip markup, redact credential-like values, and keep only a minimal excerpt."""
    cleaned = html.unescape(HTML_TAG.sub(" ", value or ""))
    cleaned = redact_for_export(cleaned)
    cleaned = WHITESPACE.sub(" ", cleaned).strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "…"


def sanitize_source_url(value: str) -> str:
    """Keep only HTTPS source links and redact credential-bearing URL shapes."""
    raw = str(value or "").strip()
    if not raw:
        return ""
    parsed = urlsplit(raw)
    if parsed.scheme.casefold() != "https" or not parsed.netloc:
        return ""
    if parsed.username is not None or parsed.password is not None:
        return ""
    return redact_for_export(raw).replace(" ", "%20").replace(")", "%29")


def sql_match_clause(column: str, terms: Iterable[str]) -> tuple[str, list[str]]:
    terms = list(terms)
    clause = " OR ".join(f"{column} LIKE ? COLLATE NOCASE" for _ in terms)
    return f"({clause})", [f"%{term}%" for term in terms]


def open_read_only(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise FileNotFoundError(f"上游 SQLite 不存在：{path}")
    connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")
    return connection


def scalar(
    connection: sqlite3.Connection, sql: str, parameters: Iterable[Any] = ()
) -> Any:
    row = connection.execute(sql, tuple(parameters)).fetchone()
    return row[0] if row else None


def source_stats(
    connection: sqlite3.Connection, db_path: Path, since: str
) -> dict[str, Any]:
    tables = ("chats", "messages", "documents", "document_chunks", "feishu_tasks")
    counts = {
        table: scalar(connection, f"SELECT COUNT(*) FROM {table}")  # trusted constants
        for table in tables
    }
    return {
        "database_path": str(db_path),
        "database_mtime": datetime.fromtimestamp(
            db_path.stat().st_mtime, ZoneInfo("Asia/Shanghai")
        ).isoformat(timespec="seconds"),
        "counts": counts,
        "scanned_messages": scalar(
            connection,
            "SELECT COUNT(*) FROM messages WHERE deleted = 0 AND create_time >= ?",
            (since,),
        ),
        "message_earliest": scalar(connection, "SELECT MIN(create_time) FROM messages"),
        "message_latest": scalar(connection, "SELECT MAX(create_time) FROM messages"),
        "document_latest": scalar(connection, "SELECT MAX(update_time) FROM documents"),
    }


def collect_messages(
    connection: sqlite3.Connection,
    since: str,
    generated_at: datetime,
    samples_per_group: int,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    match_clause, match_params = sql_match_clause("m.content", ALL_TERMS)
    rows = connection.execute(
        f"""
        SELECT c.chat_id, c.name AS chat_name, m.message_id,
               m.create_time, m.content, m.message_link
        FROM messages AS m
        JOIN chats AS c ON c.chat_id = m.chat_id
        WHERE m.deleted = 0 AND m.create_time >= ? AND {match_clause}
        ORDER BY m.create_time DESC
        """,
        [since, *match_params],
    )

    cutoff_30d = (generated_at - timedelta(days=30)).strftime("%Y-%m-%d %H:%M")
    groups: dict[str, dict[str, Any]] = {}
    overall_categories: Counter[str] = Counter()
    for row in rows:
        categories, terms = classify_text(row["content"])
        if not categories:
            continue
        group = groups.setdefault(
            row["chat_id"],
            {
                "chat_id": row["chat_id"],
                "chat_name": row["chat_name"] or "未命名群聊",
                "hit_count": 0,
                "hit_count_30d": 0,
                "latest_hit": row["create_time"],
                "category_counts": Counter(),
                "matched_terms": Counter(),
                "samples": [],
            },
        )
        group["hit_count"] += 1
        if row["create_time"] >= cutoff_30d:
            group["hit_count_30d"] += 1
        group["category_counts"].update(categories)
        group["matched_terms"].update(terms)
        overall_categories.update(categories)
        if len(group["samples"]) < samples_per_group:
            group["samples"].append(
                {
                    "create_time": row["create_time"],
                    "excerpt": sanitize_excerpt(row["content"]),
                    "message_id": row["message_id"],
                    "source_url": sanitize_source_url(row["message_link"]),
                    "categories": categories,
                    "evidence_status": "candidate",
                }
            )

    result: list[dict[str, Any]] = []
    for group in groups.values():
        category_counts = dict(group["category_counts"].most_common())
        dominant = next(iter(category_counts), "")
        name_categories, _ = classify_text(group["chat_name"])
        if name_categories or group["hit_count"] >= 10 or len(category_counts) >= 2:
            signal_strength = "high"
        elif group["hit_count"] >= 3:
            signal_strength = "medium"
        else:
            signal_strength = "low"
        result.append(
            {
                **{
                    key: group[key]
                    for key in (
                        "chat_id",
                        "chat_name",
                        "hit_count",
                        "hit_count_30d",
                        "latest_hit",
                    )
                },
                "dominant_category": dominant,
                "signal_strength": signal_strength,
                "evidence_status": "candidate",
                "category_counts": category_counts,
                "matched_terms": [term for term, _ in group["matched_terms"].most_common(12)],
                "samples": group["samples"],
            }
        )
    result.sort(key=lambda item: (item["latest_hit"], item["hit_count"]), reverse=True)
    return result, dict(overall_categories.most_common())


def collect_documents(catalog_path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not catalog_path.is_file():
        return [], {"available": False, "catalog_path": str(catalog_path)}
    payload = json.loads(catalog_path.read_text(encoding="utf-8"))
    candidates: list[dict[str, Any]] = []
    for document in payload.get("documents", []):
        title = str(document.get("title") or "")
        categories, terms = classify_text(title)
        if not categories:
            continue
        candidates.append(
            {
                "title": title,
                "updated_at": document.get("updated_at") or "",
                "source_url": sanitize_source_url(document.get("source_url") or ""),
                "body_status": document.get("body_status") or "unknown",
                "doc_type": document.get("doc_type") or "",
                "categories": categories,
                "matched_terms": terms,
                "evidence_status": "candidate",
            }
        )
    candidates.sort(key=lambda item: item["updated_at"], reverse=True)
    return candidates, {
        "available": True,
        "catalog_path": str(catalog_path),
        "generated_at": payload.get("generated_at"),
        "scope": payload.get("scope", {}),
        "summary": payload.get("summary", {}),
        "candidate_count": len(candidates),
        "selection_note": "按去重目录标题识别；正文仍需在项目归并阶段定向复核。",
    }


def collect_tasks(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = connection.execute(
        "SELECT summary, url, created_at, due_at, completed, overdue FROM feishu_tasks"
    )
    candidates: list[dict[str, Any]] = []
    for row in rows:
        categories, terms = classify_text(row["summary"])
        if not categories:
            continue
        candidates.append(
            {
                "summary": sanitize_excerpt(row["summary"], limit=160),
                "source_url": sanitize_source_url(row["url"]),
                "created_at": row["created_at"],
                "due_at": row["due_at"],
                "completed": bool(row["completed"]),
                "overdue": bool(row["overdue"]),
                "categories": categories,
                "matched_terms": terms,
                "evidence_status": "candidate",
            }
        )
    return candidates


def collect_json_status(path: Path, allowed_fields: tuple[str, ...]) -> dict[str, Any]:
    """Read only allowlisted status fields from a local JSON artifact."""
    if not path.is_file():
        return {"available": False, "path": str(path)}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {
        "available": True,
        "path": str(path),
        **{field: payload.get(field) for field in allowed_fields},
    }


def collect_certification_space_status(path: Path) -> dict[str, Any]:
    """Report only name/enabled state; never copy space IDs or other configuration."""
    if not path.is_file():
        return {"available": False, "path": str(path), "matches": []}
    payload = json.loads(path.read_text(encoding="utf-8"))
    matches = []
    for space in payload.get("spaces", []):
        name = str(space.get("name") or "")
        if "认证" in name or "知识产权" in name:
            matches.append({"name": name, "enabled": bool(space.get("enabled"))})
    return {"available": True, "path": str(path), "matches": matches}


def build_snapshot(
    db_path: Path,
    catalog_path: Path,
    spaces_config_path: Path,
    health_path: Path,
    since: str,
    samples_per_group: int,
) -> dict[str, Any]:
    generated_at = datetime.now(ZoneInfo("Asia/Shanghai"))
    with open_read_only(db_path) as connection:
        connection.execute("BEGIN")
        messages, category_counts = collect_messages(
            connection, since, generated_at, samples_per_group
        )
        snapshot = {
            "schema_version": "certification-intake-v1",
            "generated_at": generated_at.isoformat(timespec="seconds"),
            "status": "candidate_only",
            "scope": {
                "messages_since": since,
                "feishu_write": False,
                "upstream_write": False,
                "meaning": "本地同步范围内的认证候选，不等于正式项目、风险或技术结论。",
            },
            "source": source_stats(connection, db_path, since),
            "messages": {
                "candidate_groups": len(messages),
                "candidate_messages": sum(group["hit_count"] for group in messages),
                "category_counts": category_counts,
                "groups": messages,
            },
            "tasks": collect_tasks(connection),
        }
    documents, coverage = collect_documents(catalog_path)
    snapshot["documents"] = {"coverage": coverage, "candidates": documents}
    snapshot["coverage_checks"] = {
        "certification_wiki_space": collect_certification_space_status(spaces_config_path),
        "upstream_health": collect_json_status(
            health_path, ("generated_at", "status")
        ),
    }
    snapshot["known_gaps"] = [
        "自动识别未确认项目归属、责任人、截止日期、技术签字和关闭状态。",
        "飞书任务只覆盖已同步范围，不能代表全部认证工作。",
        "文档候选先按去重目录标题识别；通用标题中的认证正文需要定向复核。",
        "法规和标准结论必须另行核对官方原文、适用版本和机构书面意见。",
    ]
    return snapshot


def md_escape(value: Any) -> str:
    return str(value or "").replace("|", "\\|").replace("\n", " ")


def md_link(label: str, url: str) -> str:
    safe_url = sanitize_source_url(url)
    return f"[{label}]({safe_url})" if safe_url else "—"


def build_report(snapshot: dict[str, Any], max_groups: int, max_documents: int) -> str:
    source = snapshot["source"]
    messages = snapshot["messages"]
    documents = snapshot["documents"]
    lines = [
        "# 认证资料候选盘点",
        "",
        f"生成时间：{snapshot['generated_at']}",
        "",
        "> 这是只读候选识别结果，不代表正式项目状态、责任分配、风险结论或技术放行。",
        "",
        "## 结果摘要",
        "",
        f"- 上游消息总量：{source['counts']['messages']} 条；有效扫描：{source['scanned_messages']} 条；认证候选消息：{messages['candidate_messages']} 条。",
        f"- 覆盖群聊：{source['counts']['chats']} 个；出现认证候选的群：{messages['candidate_groups']} 个。",
        f"- 去重文档目录：{documents['coverage'].get('summary', {}).get('documents', 0)} 份；标题候选：{len(documents['candidates'])} 份。",
        f"- 飞书任务：{source['counts']['feishu_tasks']} 条；标题候选：{len(snapshot['tasks'])} 条。",
        f"- 上游最新消息时间：{source['message_latest']}。",
        "",
        "## 近期及高信号群聊",
        "",
        "| 群聊 | 最近命中 | 全期命中 | 近30天 | 主类别 | 最近证据 |",
        "| --- | --- | ---: | ---: | --- | --- |",
    ]
    report_groups = [
        group for group in messages["groups"] if group["signal_strength"] != "low"
    ][:max_groups]
    for group in report_groups:
        sample = group["samples"][0] if group["samples"] else {}
        lines.append(
            "| {name} | {latest} | {count} | {recent} | {category} | {source} |".format(
                name=md_escape(group["chat_name"]),
                latest=md_escape(group["latest_hit"]),
                count=group["hit_count"],
                recent=group["hit_count_30d"],
                category=md_escape(CATEGORY_LABELS.get(group["dominant_category"], group["dominant_category"])),
                source=md_link("原消息", sample.get("source_url", "")),
            )
        )

    lines.extend(
        [
            "",
            "## 核心文档候选",
            "",
            "| 文档 | 更新时间 | 正文状态 | 类别 | 来源 |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    for document in documents["candidates"][:max_documents]:
        labels = "、".join(CATEGORY_LABELS.get(item, item) for item in document["categories"])
        lines.append(
            f"| {md_escape(document['title'])} | {md_escape(document['updated_at'])} | "
            f"{md_escape(document['body_status'])} | {md_escape(labels)} | "
            f"{md_link('飞书原文', document['source_url'])} |"
        )

    lines.extend(["", "## 飞书任务候选", ""])
    if snapshot["tasks"]:
        lines.extend(
            [
                "| 任务 | 截止 | 完成 | 来源 |",
                "| --- | --- | --- | --- |",
            ]
        )
        for task in snapshot["tasks"]:
            lines.append(
                f"| {md_escape(task['summary'])} | {md_escape(task['due_at'])} | "
                f"{'是' if task['completed'] else '否'} | {md_link('飞书任务', task['source_url'])} |"
            )
    else:
        lines.append("当前同步任务标题没有认证关键词命中；不能据此断言飞书中没有认证任务。")

    spaces = snapshot["coverage_checks"]["certification_wiki_space"].get("matches", [])
    coverage_lines = [
        f"- 消息检索起点：{snapshot['scope']['messages_since']}。",
        f"- 文档目录生成时间：{documents['coverage'].get('generated_at') or '不可用'}。",
        f"- 上游健康状态：{snapshot['coverage_checks']['upstream_health'].get('status') or '不可用'}。",
    ]
    if spaces:
        state = "、".join(
            f"{item['name']}={'已启用' if item['enabled'] else '未启用'}" for item in spaces
        )
        coverage_lines.append(
            f"- 认证知识空间配置：{state}；未启用时不得声称文档全量覆盖。"
        )
    coverage_lines.extend(
        [
            "- 本报告只保留最小摘录和来源链接，不复制完整群聊或文档正文。",
            "- 本轮没有发送飞书消息、修改飞书文档或写回上游 SQLite。",
        ]
    )
    lines.extend(
        [
            "",
            "## 进入正式台账前必须补齐",
            "",
            "1. 项目、产品/型号、市场和认证路径；",
            "2. 当前 Gate、下一动作、截止日期和升级条件；",
            "3. 流程负责人、技术签字人和备份人；",
            "4. 标准版本、样机/BOM/软件基线、测试和报告证据；",
            "5. 消息或文档是否仍代表当前决定。",
            "",
            "## 覆盖与隐私说明",
            "",
            *coverage_lines,
            "",
        ]
    )
    return "\n".join(lines)


def fsync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def atomic_private_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_symlink():
        raise OSError("拒绝覆盖符号链接")
    if path.parent.stat().st_mode & 0o077:
        raise PermissionError(f"私有输出目录不是 owner-only：{path.parent}")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(temporary_name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            descriptor = -1
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        os.chmod(path, 0o600)
        fsync_directory(path.parent)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        if temporary.exists():
            temporary.unlink()


def require_output_under(path: Path, allowed_root: Path) -> Path:
    resolved = path.expanduser().resolve()
    root = allowed_root.resolve()
    if resolved == root or root not in resolved.parents:
        raise ValueError(f"私有输出必须位于 {root} 下：{resolved}")
    return resolved


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="只读扫描本地 Work Radar，生成 EMC/安规认证候选清单。"
    )
    parser.add_argument("--source-db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--document-catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--spaces-config", type=Path, default=DEFAULT_SPACES_CONFIG)
    parser.add_argument("--health", type=Path, default=DEFAULT_HEALTH)
    parser.add_argument("--since", default="2026-01-01")
    parser.add_argument("--samples-per-group", type=int, default=3)
    parser.add_argument("--max-groups", type=int, default=40)
    parser.add_argument("--max-documents", type=int, default=40)
    parser.add_argument("--json-output", type=Path, default=DEFAULT_JSON)
    parser.add_argument("--report-output", type=Path, default=DEFAULT_REPORT)
    return parser.parse_args()


def validate_args(args: argparse.Namespace) -> None:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.since):
        raise ValueError("--since 必须使用 YYYY-MM-DD")
    datetime.strptime(args.since, "%Y-%m-%d")
    for name in ("samples_per_group", "max_groups", "max_documents"):
        if getattr(args, name) < 1:
            raise ValueError(f"--{name.replace('_', '-')} 必须大于 0")
    args.json_output = require_output_under(args.json_output, PRIVATE_DATA_ROOT)
    args.report_output = require_output_under(args.report_output, PRIVATE_REPORT_ROOT)
    inputs = {
        args.source_db.expanduser().resolve(),
        args.document_catalog.expanduser().resolve(),
        args.spaces_config.expanduser().resolve(),
        args.health.expanduser().resolve(),
    }
    if args.json_output in inputs or args.report_output in inputs:
        raise ValueError("输出路径不得覆盖任何输入事实源")


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "compliance-watch":
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from src.compliance_watch.cli import main as compliance_watch_main

        return compliance_watch_main(sys.argv[2:])
    args = parse_args()
    validate_args(args)
    snapshot = build_snapshot(
        args.source_db,
        args.document_catalog,
        args.spaces_config,
        args.health,
        args.since,
        args.samples_per_group,
    )
    report = build_report(snapshot, args.max_groups, args.max_documents)
    atomic_private_write(
        args.json_output, json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n"
    )
    atomic_private_write(args.report_output, report)
    print(
        "certification refresh: "
        f"messages={snapshot['messages']['candidate_messages']} "
        f"groups={snapshot['messages']['candidate_groups']} "
        f"documents={len(snapshot['documents']['candidates'])} "
        f"tasks={len(snapshot['tasks'])} "
        "feishu_write=false"
    )
    print(f"report={args.report_output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
