"""Read-only connectors over the existing knowledge federation."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import zipfile
from dataclasses import asdict, dataclass
from datetime import datetime
from html import unescape
from pathlib import Path
from typing import Any, Iterable, Iterator, Protocol
from urllib.parse import urlsplit
from xml.etree import ElementTree

from .config import RuntimePaths, load_yaml
from .security import safe_excerpt, stable_id


SIGNAL_TERMS = (
    "安规",
    "EMC",
    "电磁兼容",
    "认证",
    "商用烹饪",
    "商用厨房",
    "炒菜机器人",
    "电磁加热",
    "induction",
    "safety",
    "certification",
    "regulation",
    "standard",
    "conformity",
    "IEC",
    "CISPR",
    "J55014",
    "PSE",
    "METI",
    "BSMI",
)
TEXT_EXTENSIONS = {".md", ".txt", ".html", ".htm", ".csv", ".json", ".url"}
OFFICE_EXTENSIONS = {".docx", ".xlsx"}
MAX_TEXT_BYTES = 4 * 1024 * 1024


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def contains_signal(text: str) -> bool:
    folded = text.casefold()
    return any(term.casefold() in folded for term in SIGNAL_TERMS)


def open_immutable(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise FileNotFoundError(path)
    uri = f"{path.resolve().as_uri()}?mode=ro&immutable=1"
    connection = sqlite3.connect(uri, uri=True, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")
    return connection


@dataclass(frozen=True)
class ConnectorHealth:
    connector_id: str
    connector_type: str
    label: str
    status: str
    coverage_status: str
    item_count: int
    latest_item_at: str
    checkpoint: dict[str, Any]
    detail: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SourceRecord:
    source_system: str
    source_id: str
    source_type: str
    title: str
    path_or_url: str
    modified_at: str
    content_hash: str
    access_scope: str
    text: str
    evidence_locator: dict[str, Any]
    metadata: dict[str, Any]

    @property
    def source_ref_id(self) -> str:
        return stable_id("cwref", self.source_system, self.source_id)


@dataclass(frozen=True)
class KnowledgeSearchHit:
    result_id: str
    source_ref: str
    source_system: str
    source_type: str
    title: str
    heading: str
    excerpt: str
    source_url: str | None
    modified_at: str
    evidence_status: str = "candidate"
    read_only: bool = True

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


SYSTEM_WORK_RECORD_TITLE_PREFIX = "Codex 对话 ·"
MIRRORED_MEETING_SOURCE_TYPES = {
    "knowledge_hub": {"obsidian"},
    "work_management": {"meeting_summary", "meeting_verbatim"},
}
MIRRORED_MEETING_TITLE = re.compile(
    r"^(?:智能纪要|文字记录)\s*[：:]\s*.+\s+\d{4}年\d{1,2}月\d{1,2}日$"
)


def _is_system_work_record(hit: KnowledgeSearchHit) -> bool:
    return hit.title.strip().startswith(SYSTEM_WORK_RECORD_TITLE_PREFIX)


def _meeting_mirror_key(hit: KnowledgeSearchHit) -> str:
    allowed_types = MIRRORED_MEETING_SOURCE_TYPES.get(hit.source_system, set())
    normalized_title = re.sub(r"\s+", " ", hit.title).strip()
    if (
        hit.source_url
        or hit.source_type not in allowed_types
        or not MIRRORED_MEETING_TITLE.fullmatch(normalized_title)
    ):
        return ""
    return normalized_title.casefold()


def _meeting_mirror_preference(hit: KnowledgeSearchHit) -> tuple[bool, bool, int]:
    return (
        hit.source_system == "work_management",
        not hit.excerpt.startswith("该命中仅提供来源卡定位"),
        len(hit.excerpt),
    )


def _deduplicate_knowledge_hits(
    hits: Iterable[KnowledgeSearchHit], limit: int
) -> list[KnowledgeSearchHit]:
    grouped: list[KnowledgeSearchHit] = []
    grouped_index: dict[str, int] = {}
    for hit in hits:
        key = f"{hit.source_system}\x1f{hit.title}".casefold()
        existing_index = grouped_index.get(key)
        if existing_index is None:
            grouped_index[key] = len(grouped)
            grouped.append(hit)
            continue
        current = grouped[existing_index]
        current_quality = (
            not current.excerpt.startswith("该命中仅提供来源卡定位"),
            bool(current.source_url),
            len(current.excerpt),
        )
        candidate_quality = (
            not hit.excerpt.startswith("该命中仅提供来源卡定位"),
            bool(hit.source_url),
            len(hit.excerpt),
        )
        if candidate_quality > current_quality:
            grouped[existing_index] = hit

    deduplicated: list[KnowledgeSearchHit] = []
    seen_urls: set[str] = set()
    meeting_mirror_indexes: dict[str, int] = {}
    for hit in grouped:
        url_key = hit.source_url.casefold() if hit.source_url else ""
        if url_key and url_key in seen_urls:
            continue
        meeting_mirror_key = _meeting_mirror_key(hit)
        existing_mirror_index = meeting_mirror_indexes.get(meeting_mirror_key)
        if meeting_mirror_key and existing_mirror_index is not None:
            existing = deduplicated[existing_mirror_index]
            if existing.source_system != hit.source_system:
                if _meeting_mirror_preference(hit) > _meeting_mirror_preference(existing):
                    deduplicated[existing_mirror_index] = hit
                continue
        if url_key:
            seen_urls.add(url_key)
        if meeting_mirror_key:
            meeting_mirror_indexes.setdefault(
                meeting_mirror_key, len(deduplicated)
            )
        deduplicated.append(hit)
    return deduplicated[:limit]


class ReadOnlyConnector(Protocol):
    connector_id: str
    connector_type: str
    label: str

    def health(self) -> ConnectorHealth: ...
    def inventory(self) -> Iterator[SourceRecord]: ...


def _like_clause(column: str) -> tuple[str, list[str]]:
    clause = " OR ".join(f"{column} LIKE ? COLLATE NOCASE" for _ in SIGNAL_TERMS)
    return f"({clause})", [f"%{term}%" for term in SIGNAL_TERMS]


def _literal_like_pattern(query: str) -> str:
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _visible_search_text(value: Any) -> str:
    visible: list[str] = []
    private_range = False
    frontmatter = False
    lines = str(value or "").splitlines()
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped == "---":
            if frontmatter:
                frontmatter = False
            else:
                next_line = next(
                    (item.strip() for item in lines[index + 1 :] if item.strip()),
                    "",
                )
                frontmatter = bool(re.match(r"^[A-Za-z_][A-Za-z0-9_-]*\s*:", next_line))
            continue
        if frontmatter:
            continue
        if "GROUP_MESSAGES:START" in stripped:
            private_range = True
            continue
        if "GROUP_MESSAGES:END" in stripped:
            private_range = False
            continue
        if private_range or not stripped or stripped == "---":
            continue
        if stripped.startswith("<!--") or stripped.startswith("> [!info]"):
            continue
        if stripped.startswith("> [打开飞书原文]"):
            continue
        if stripped.startswith("{") and stripped.endswith("}"):
            continue
        stripped = unescape(re.sub(r"<[^>]+>", " ", stripped))
        stripped = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", stripped)
        stripped = re.sub(r"\s+", " ", stripped).strip()
        stripped = re.sub(r"^#{1,6}\s+", "", stripped)
        if stripped and (not visible or stripped != visible[-1]):
            visible.append(stripped)
    return "\n".join(visible)


def _matching_excerpt(value: Any, query: str, limit: int = 360) -> str:
    text = _visible_search_text(value)
    folded = text.casefold()
    index = folded.find(query.casefold())
    if index < 0:
        return safe_excerpt(text, limit)
    context = max(48, (limit - len(query)) // 2)
    start = max(0, index - context)
    end = min(len(text), index + len(query) + context)
    excerpt = text[start:end]
    if start:
        excerpt = f"…{excerpt}"
    if end < len(text):
        excerpt = f"{excerpt}…"
    return safe_excerpt(excerpt, limit)


def _result_excerpt(value: Any, query: str, title: Any) -> str:
    excerpt = _matching_excerpt(value, query)
    if excerpt.casefold() == safe_excerpt(title, 360).casefold():
        return "该命中仅提供来源卡定位；请打开原始来源核对正文。"
    return excerpt


def _https_source_url(*values: Any) -> str | None:
    for value in values:
        candidate = safe_excerpt(value, 2048)
        if not candidate:
            continue
        try:
            parsed = urlsplit(candidate)
        except ValueError:
            continue
        if parsed.scheme.lower() == "https" and parsed.hostname and not parsed.username:
            return candidate
    return None


class WorkManagementConnector:
    connector_id = "work_management"
    connector_type = "sqlite"
    label = "工作管理事实层"

    def __init__(self, paths: RuntimePaths, limit: int = 2000):
        self.paths = paths
        self.limit = limit

    def health(self) -> ConnectorHealth:
        if not self.paths.work_management_db.is_file():
            return ConnectorHealth(
                self.connector_id,
                self.connector_type,
                self.label,
                "unavailable",
                "missing",
                0,
                "",
                {},
                {"reason_code": "database_missing"},
            )
        with open_immutable(self.paths.work_management_db) as connection:
            documents = connection.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            chunks = connection.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0]
            latest = connection.execute("SELECT MAX(update_time) FROM documents").fetchone()[0] or ""
        upstream_status = "unknown"
        health_generated = ""
        critical_check_count = 0
        if self.paths.work_management_health.is_file():
            try:
                payload = json.loads(self.paths.work_management_health.read_text(encoding="utf-8"))
                upstream_status = str(payload.get("status") or "unknown")
                health_generated = str(payload.get("generated_at") or "")
                checks = payload.get("checks")
                if isinstance(checks, list):
                    critical_check_count = sum(
                        isinstance(item, dict) and item.get("level") == "critical"
                        for item in checks
                    )
            except (OSError, json.JSONDecodeError):
                upstream_status = "invalid"
        status = "degraded" if upstream_status in {"critical", "invalid"} else "healthy"
        detail = {
            "documents": documents,
            "chunks": chunks,
            "upstream_status": upstream_status,
        }
        if upstream_status == "critical":
            detail["reason_code"] = "upstream_health_critical"
            detail["critical_check_count"] = critical_check_count
        elif upstream_status == "invalid":
            detail["reason_code"] = "upstream_health_report_invalid"
        return ConnectorHealth(
            self.connector_id,
            self.connector_type,
            self.label,
            status,
            "partial" if upstream_status == "critical" else "available",
            int(documents),
            latest,
            {
                "database_mtime_ns": self.paths.work_management_db.stat().st_mtime_ns,
                "health_generated_at": health_generated,
            },
            detail,
        )

    def inventory(self) -> Iterator[SourceRecord]:
        title_clause, title_params = _like_clause("title")
        content_clause, content_params = _like_clause("content")
        with open_immutable(self.paths.work_management_db) as connection:
            documents = connection.execute(
                f"""
                SELECT doc_token,title,doc_type,source_url,raw_path,update_time,content_hash
                FROM documents WHERE {title_clause}
                ORDER BY update_time DESC LIMIT ?
                """,
                (*title_params, self.limit),
            ).fetchall()
            for row in documents:
                text = " ".join((row["title"] or "", row["source_url"] or ""))
                yield SourceRecord(
                    source_system=self.connector_id,
                    source_id=row["doc_token"],
                    source_type=row["doc_type"] or "document",
                    title=safe_excerpt(row["title"], 240),
                    path_or_url=row["source_url"] or row["raw_path"] or "",
                    modified_at=row["update_time"] or "",
                    content_hash=row["content_hash"] or hashlib.sha256(text.encode()).hexdigest(),
                    access_scope="private",
                    text=text,
                    evidence_locator={"table": "documents", "primary_key": row["doc_token"]},
                    metadata={"source_url_present": bool(row["source_url"])},
                )
            chunks = connection.execute(
                f"""
                SELECT chunk_id,doc_token,heading_path,content,content_hash,source_path,source_url,updated_at
                FROM (
                    SELECT dc.*, d.update_time AS updated_at
                    FROM document_chunks dc JOIN documents d ON d.doc_token=dc.doc_token
                ) WHERE {content_clause}
                ORDER BY updated_at DESC LIMIT ?
                """,
                (*content_params, self.limit),
            ).fetchall()
            for row in chunks:
                text = str(row["content"] or "")[:MAX_TEXT_BYTES]
                yield SourceRecord(
                    source_system=self.connector_id,
                    source_id=row["chunk_id"],
                    source_type="document_chunk",
                    title=safe_excerpt(row["heading_path"] or row["doc_token"], 240),
                    path_or_url=row["source_url"] or row["source_path"] or "",
                    modified_at=row["updated_at"] or "",
                    content_hash=row["content_hash"] or hashlib.sha256(text.encode()).hexdigest(),
                    access_scope="private",
                    text=text,
                    evidence_locator={
                        "table": "document_chunks",
                        "primary_key": row["chunk_id"],
                        "heading": safe_excerpt(row["heading_path"], 160),
                    },
                    metadata={"document_id": row["doc_token"]},
                )

    def search(self, query: str, limit: int) -> list[KnowledgeSearchHit]:
        pattern = _literal_like_pattern(query)
        with open_immutable(self.paths.work_management_db) as connection:
            rows = connection.execute(
                """
                SELECT dc.chunk_id,dc.doc_token,dc.heading_path,dc.content,
                       dc.source_path,dc.source_url,d.update_time,d.title,d.doc_type
                FROM document_chunks dc
                JOIN documents d ON d.doc_token=dc.doc_token
                WHERE dc.content LIKE ? ESCAPE '\\' COLLATE NOCASE
                   OR d.title LIKE ? ESCAPE '\\' COLLATE NOCASE
                ORDER BY CASE WHEN d.title LIKE ? ESCAPE '\\' COLLATE NOCASE THEN 0 ELSE 1 END,
                         d.update_time DESC,dc.chunk_index
                LIMIT ?
                """,
                (pattern, pattern, pattern, limit),
            ).fetchall()
        hits: list[KnowledgeSearchHit] = []
        for row in rows:
            visible_text = _visible_search_text(row["content"])
            if query.casefold() not in f"{row['title']}\n{visible_text}".casefold():
                continue
            hits.append(KnowledgeSearchHit(
                result_id=stable_id("cwsearch", self.connector_id, row["chunk_id"]),
                source_ref=stable_id("cwsearch", self.connector_id, row["chunk_id"]),
                source_system=self.connector_id,
                source_type=row["doc_type"] or "document",
                title=safe_excerpt(row["title"] or row["heading_path"], 240),
                heading=safe_excerpt(row["heading_path"], 180),
                excerpt=_result_excerpt(visible_text, query, row["title"]),
                source_url=_https_source_url(row["source_url"]),
                modified_at=row["update_time"] or "",
            ))
        return hits


class ObsidianConnector:
    connector_id = "obsidian"
    connector_type = "markdown"
    label = "Obsidian 知识物化层"

    def __init__(self, paths: RuntimePaths, limit: int = 1800):
        self.paths = paths
        self.limit = limit

    def _files(self) -> list[Path]:
        if not self.paths.obsidian_vault.is_dir():
            return []
        files = [
            path
            for path in self.paths.obsidian_vault.rglob("*.md")
            if ".obsidian" not in path.parts and path.is_file()
        ]
        files.sort(key=lambda path: path.stat().st_mtime_ns, reverse=True)
        return files

    def health(self) -> ConnectorHealth:
        files = self._files()
        latest = (
            datetime.fromtimestamp(files[0].stat().st_mtime).astimezone().isoformat(timespec="seconds")
            if files
            else ""
        )
        status = "healthy" if self.paths.obsidian_vault.is_dir() else "unavailable"
        return ConnectorHealth(
            self.connector_id,
            self.connector_type,
            self.label,
            status,
            "available" if files else "missing",
            len(files),
            latest,
            {"latest_mtime_ns": files[0].stat().st_mtime_ns if files else 0},
            {"markdown_files": len(files)},
        )

    def inventory(self) -> Iterator[SourceRecord]:
        emitted = 0
        for path in self._files():
            if emitted >= self.limit or path.stat().st_size > MAX_TEXT_BYTES:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if not (contains_signal(text) or contains_signal(path.name)):
                continue
            relative = path.relative_to(self.paths.obsidian_vault).as_posix()
            heading = next(
                (line.lstrip("# ").strip() for line in text.splitlines() if line.startswith("#")),
                path.stem,
            )
            emitted += 1
            yield SourceRecord(
                source_system=self.connector_id,
                source_id=stable_id("obs", relative),
                source_type="markdown",
                title=safe_excerpt(heading, 240),
                path_or_url=relative,
                modified_at=datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec="seconds"),
                content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                access_scope="private",
                text=text,
                evidence_locator={"vault_relative_path": relative},
                metadata={"size_bytes": path.stat().st_size},
            )


class KnowledgeHubConnector:
    connector_id = "knowledge_hub"
    connector_type = "sqlite_search"
    label = "Knowledge Hub 检索层"

    def __init__(self, paths: RuntimePaths, limit: int = 1500):
        self.paths = paths
        self.limit = limit

    def health(self) -> ConnectorHealth:
        if not self.paths.knowledge_hub_db.is_file():
            return ConnectorHealth(
                self.connector_id,
                self.connector_type,
                self.label,
                "unavailable",
                "missing",
                0,
                "",
                {},
                {"reason_code": "database_missing"},
            )
        with open_immutable(self.paths.knowledge_hub_db) as connection:
            documents = connection.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            chunks = connection.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
            latest = connection.execute("SELECT MAX(updated_at) FROM documents").fetchone()[0] or ""
        return ConnectorHealth(
            self.connector_id,
            self.connector_type,
            self.label,
            "healthy",
            "available",
            int(documents),
            latest,
            {"database_mtime_ns": self.paths.knowledge_hub_db.stat().st_mtime_ns},
            {"documents": documents, "chunks": chunks, "semantic_index_reused": True},
        )

    def inventory(self) -> Iterator[SourceRecord]:
        clause, params = _like_clause("c.content")
        with open_immutable(self.paths.knowledge_hub_db) as connection:
            rows = connection.execute(
                f"""
                SELECT c.chunk_id,c.document_id,c.heading_path,c.content,c.content_hash,
                       c.file_path,c.source_url,c.updated_at,d.title,d.source_type,d.status
                FROM chunks c JOIN documents d ON d.document_id=c.document_id
                WHERE {clause}
                ORDER BY c.updated_at DESC LIMIT ?
                """,
                (*params, self.limit),
            ).fetchall()
            for row in rows:
                text = str(row["content"] or "")[:MAX_TEXT_BYTES]
                yield SourceRecord(
                    source_system=self.connector_id,
                    source_id=row["chunk_id"],
                    source_type=row["source_type"] or "knowledge_chunk",
                    title=safe_excerpt(row["title"] or row["heading_path"], 240),
                    path_or_url=row["source_url"] or row["file_path"] or "",
                    modified_at=row["updated_at"] or "",
                    content_hash=row["content_hash"] or hashlib.sha256(text.encode()).hexdigest(),
                    access_scope="private",
                    text=text,
                    evidence_locator={
                        "document_id": row["document_id"],
                        "chunk_id": row["chunk_id"],
                        "heading": safe_excerpt(row["heading_path"], 160),
                    },
                    metadata={"knowledge_status": row["status"] or "unknown"},
                )

    def search(self, query: str, limit: int) -> list[KnowledgeSearchHit]:
        pattern = _literal_like_pattern(query)
        with open_immutable(self.paths.knowledge_hub_db) as connection:
            rows = connection.execute(
                """
                SELECT c.chunk_id,c.document_id,c.heading_path,c.content,
                       c.file_path,c.source_url,c.updated_at,d.title,d.source_type,d.status
                FROM chunks c
                JOIN documents d ON d.document_id=c.document_id
                WHERE c.content LIKE ? ESCAPE '\\' COLLATE NOCASE
                   OR d.title LIKE ? ESCAPE '\\' COLLATE NOCASE
                ORDER BY CASE WHEN d.title LIKE ? ESCAPE '\\' COLLATE NOCASE THEN 0 ELSE 1 END,
                         c.updated_at DESC
                LIMIT ?
                """,
                (pattern, pattern, pattern, limit),
            ).fetchall()
        hits: list[KnowledgeSearchHit] = []
        for row in rows:
            visible_text = _visible_search_text(row["content"])
            if query.casefold() not in f"{row['title']}\n{visible_text}".casefold():
                continue
            hits.append(KnowledgeSearchHit(
                result_id=stable_id("cwsearch", self.connector_id, row["chunk_id"]),
                source_ref=stable_id("cwsearch", self.connector_id, row["chunk_id"]),
                source_system=self.connector_id,
                source_type=row["source_type"] or "knowledge_chunk",
                title=safe_excerpt(row["title"] or row["heading_path"], 240),
                heading=safe_excerpt(row["heading_path"], 180),
                excerpt=_result_excerpt(visible_text, query, row["title"]),
                source_url=_https_source_url(row["source_url"]),
                modified_at=row["updated_at"] or "",
            ))
        return hits


def _xml_text(path: Path, member_prefix: str) -> str:
    parts: list[str] = []
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            if not name.startswith(member_prefix) or not name.endswith(".xml"):
                continue
            root = ElementTree.fromstring(archive.read(name))
            parts.extend(node.text for node in root.iter() if node.text)
            if sum(len(part) for part in parts) >= MAX_TEXT_BYTES:
                break
    return "\n".join(parts)[:MAX_TEXT_BYTES]


def read_local_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in TEXT_EXTENSIONS:
        return path.read_text(encoding="utf-8", errors="replace")[:MAX_TEXT_BYTES]
    if suffix == ".docx":
        return _xml_text(path, "word/")
    if suffix == ".xlsx":
        return _xml_text(path, "xl/")
    if suffix == ".pdf" and shutil.which("pdftotext"):
        result = subprocess.run(
            ["pdftotext", "-layout", str(path), "-"],
            check=False,
            capture_output=True,
            timeout=30,
        )
        if result.returncode == 0:
            return result.stdout.decode("utf-8", errors="replace")[:MAX_TEXT_BYTES]
    return ""


class LocalFileConnector:
    connector_id = "local_files"
    connector_type = "filesystem"
    label = "本地认证资料白名单"

    def __init__(
        self,
        paths: RuntimePaths,
        roots: Iterable[Path],
        *,
        exclude: Iterable[str] = (),
        limit: int = 600,
    ):
        self.paths = paths
        configured_roots = [root.expanduser() for root in roots]
        self.configured_root_count = len(configured_roots)
        self.roots = [
            root.resolve()
            for root in configured_roots
            if not root.is_symlink()
        ]
        self.exclude = tuple(
            rule.strip().strip("/")
            for rule in exclude
            if isinstance(rule, str) and rule.strip().strip("/")
        )
        self.limit = limit

    def _excluded(self, relative: Path) -> bool:
        parts = relative.parts
        relative_posix = relative.as_posix()
        for rule in self.exclude:
            if "/" not in rule:
                if rule in parts:
                    return True
                continue
            if relative_posix == rule or relative_posix.startswith(f"{rule}/"):
                return True
        return False

    def _files(self) -> list[Path]:
        allowed = TEXT_EXTENSIONS | OFFICE_EXTENSIONS | {".pdf"}
        files: list[Path] = []
        for root in self.roots:
            if not root.is_dir() or root.is_symlink():
                continue
            for directory, directory_names, file_names in os.walk(
                root, topdown=True, followlinks=False
            ):
                current = Path(directory)
                relative_directory = current.relative_to(root)
                directory_names[:] = [
                    name
                    for name in directory_names
                    if not (current / name).is_symlink()
                    and not self._excluded(relative_directory / name)
                ]
                for name in file_names:
                    path = current / name
                    relative = path.relative_to(root)
                    if path.is_symlink() or self._excluded(relative):
                        continue
                    try:
                        resolved = path.resolve(strict=True)
                        metadata = path.lstat()
                    except OSError:
                        continue
                    if resolved != root and root not in resolved.parents:
                        continue
                    if (
                        stat.S_ISREG(metadata.st_mode)
                        and path.suffix.lower() in allowed
                        and metadata.st_size <= 50 * 1024 * 1024
                    ):
                        files.append(path)
        files.sort(key=lambda path: path.stat().st_mtime_ns, reverse=True)
        return files[: self.limit]

    def health(self) -> ConnectorHealth:
        files = self._files()
        latest = (
            datetime.fromtimestamp(files[0].stat().st_mtime).astimezone().isoformat(timespec="seconds")
            if files
            else ""
        )
        available_roots = sum(root.is_dir() and not root.is_symlink() for root in self.roots)
        return ConnectorHealth(
            self.connector_id,
            self.connector_type,
            self.label,
            "healthy" if available_roots else "unavailable",
            "partial" if available_roots < self.configured_root_count else "available",
            len(files),
            latest,
            {"latest_mtime_ns": files[0].stat().st_mtime_ns if files else 0},
            {
                "configured_roots": self.configured_root_count,
                "available_roots": available_roots,
            },
        )

    def inventory(self) -> Iterator[SourceRecord]:
        for path in self._files():
            if not contains_signal(path.name):
                continue
            try:
                text = read_local_text(path)
            except (OSError, zipfile.BadZipFile, ElementTree.ParseError, subprocess.SubprocessError):
                continue
            if not text or not contains_signal(text):
                continue
            stat = path.stat()
            fingerprint = hashlib.sha256(
                f"{stat.st_size}:{stat.st_mtime_ns}".encode("utf-8")
            ).hexdigest()
            yield SourceRecord(
                source_system=self.connector_id,
                source_id=stable_id("file", path),
                source_type=path.suffix.lower().lstrip(".") or "file",
                title=safe_excerpt(path.stem, 240),
                path_or_url=str(path),
                modified_at=datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(timespec="seconds"),
                content_hash=fingerprint,
                access_scope="private",
                text=text,
                evidence_locator={"file_name": path.name},
                metadata={"size_bytes": stat.st_size, "extension": path.suffix.lower()},
            )


def _connector_enabled(config: dict[str, Any], connector_id: str) -> bool:
    section = config.get(connector_id)
    return bool(
        isinstance(section, dict)
        and section.get("enabled") is True
        and section.get("mode") == "read_only"
    )


def build_connectors(paths: RuntimePaths) -> list[ReadOnlyConnector]:
    config = load_yaml(paths.connector_config)
    local = config.get("local_files", {}) if isinstance(config, dict) else {}
    roots = [Path(item) for item in local.get("roots", []) if isinstance(item, str)]
    exclude = [item for item in local.get("exclude", []) if isinstance(item, str)]
    if not roots:
        roots = [paths.root / "docs"]
    candidates: list[ReadOnlyConnector] = [
        WorkManagementConnector(paths),
        ObsidianConnector(paths),
        KnowledgeHubConnector(paths),
        LocalFileConnector(paths, roots, exclude=exclude),
    ]
    return [
        connector
        for connector in candidates
        if _connector_enabled(config, connector.connector_id)
    ]


def search_knowledge(
    paths: RuntimePaths,
    query: str,
    limit: int = 20,
    match_mode: str = "phrase",
) -> dict[str, Any]:
    search_terms = [query]
    if match_mode == "any":
        search_terms = list(
            dict.fromkeys(term for term in query.split() if len(term) >= 2)
        )[:5]
        if not search_terms:
            search_terms = [query]
    config = load_yaml(paths.connector_config)
    providers = [
        provider
        for provider in (KnowledgeHubConnector(paths), WorkManagementConnector(paths))
        if _connector_enabled(config, provider.connector_id)
    ]
    provider_results: list[dict[str, Any]] = []
    hits_by_term: list[list[KnowledgeSearchHit]] = [[] for _ in search_terms]
    for provider in providers:
        try:
            health = provider.health()
            provider_hits: list[KnowledgeSearchHit] = []
            if health.status in {"healthy", "degraded"}:
                for index, term in enumerate(search_terms):
                    term_hits = provider.search(term, min(limit * 2, 100))
                    provider_hits.extend(term_hits)
                    hits_by_term[index].extend(term_hits)
            provider_results.append(
                {
                    "provider_id": provider.connector_id,
                    "label": provider.label,
                    "status": health.status,
                    "coverage_status": health.coverage_status,
                    "result_count": len(provider_hits),
                    "reason_code": str(health.detail.get("reason_code") or "") or None,
                }
            )
        except (OSError, sqlite3.DatabaseError) as error:
            provider_results.append(
                {
                    "provider_id": provider.connector_id,
                    "label": provider.label,
                    "status": "degraded",
                    "coverage_status": "partial",
                    "result_count": 0,
                    "reason_code": safe_excerpt(type(error).__name__, 80),
                }
            )

    hits = [
        bucket[index]
        for index in range(max((len(bucket) for bucket in hits_by_term), default=0))
        for bucket in hits_by_term
        if index < len(bucket)
    ]
    business_items = _deduplicate_knowledge_hits(
        (hit for hit in hits if not _is_system_work_record(hit)),
        limit,
    )
    system_work_records = _deduplicate_knowledge_hits(
        (hit for hit in hits if _is_system_work_record(hit)),
        min(limit, 10),
    )

    statuses = {item["status"] for item in provider_results}
    result_counts = {
        provider_id: sum(hit.source_system == provider_id for hit in business_items)
        for provider_id in ("knowledge_hub", "work_management")
    }
    system_record_counts = {
        provider_id: sum(
            hit.source_system == provider_id for hit in system_work_records
        )
        for provider_id in ("knowledge_hub", "work_management")
    }
    for provider in provider_results:
        provider["result_count"] = result_counts.get(provider["provider_id"], 0)
        provider["system_work_record_count"] = system_record_counts.get(
            provider["provider_id"], 0
        )
    coverage_status = (
        "unavailable"
        if statuses <= {"unavailable"}
        else "available"
        if statuses == {"healthy"}
        else "partial"
    )
    return {
        "query": query,
        "match_mode": match_mode,
        "items": [hit.as_dict() for hit in business_items],
        "system_work_records": [hit.as_dict() for hit in system_work_records],
        "total": len(business_items),
        "system_work_record_total": len(system_work_records),
        "limit": limit,
        "providers": provider_results,
        "coverage_status": coverage_status,
        "generated_at": now_iso(),
        "boundary_notice": (
            "检索结果是只读线索，不等于法规适用性、技术结论、责任分配或关闭状态；"
            "正式判断必须回到原始来源并由责任人确认。"
        ),
    }


def resolve_knowledge_references(
    paths: RuntimePaths, source_refs: Iterable[str]
) -> dict[str, dict[str, str]]:
    """Resolve opaque search references with one identifier scan per provider."""

    unresolved = set(source_refs)
    if not unresolved or any(
        not re.fullmatch(r"cwsearch_[0-9a-f]{20}", value)
        for value in unresolved
    ):
        raise KeyError("knowledge_source_ref_not_found")
    config = load_yaml(paths.connector_config)
    provider_specs = (
        (
            "work_management",
            paths.work_management_db,
            "document_chunks",
            """
            SELECT dc.chunk_id,dc.content,dc.source_url,d.update_time AS modified_at,
                   d.title,d.doc_type AS source_type
            FROM document_chunks dc
            JOIN documents d ON d.doc_token=dc.doc_token
            WHERE dc.chunk_id=?
            """,
        ),
        (
            "knowledge_hub",
            paths.knowledge_hub_db,
            "chunks",
            """
            SELECT c.chunk_id,c.content,c.source_url,c.updated_at AS modified_at,
                   d.title,d.source_type
            FROM chunks c
            JOIN documents d ON d.document_id=c.document_id
            WHERE c.chunk_id=?
            """,
        ),
    )
    providers = tuple(
        provider
        for provider in provider_specs
        if _connector_enabled(config, provider[0])
    )
    resolved: dict[str, dict[str, str]] = {}
    for provider_id, database_path, chunk_table, detail_sql in providers:
        if not unresolved:
            break
        if not database_path.is_file():
            continue
        try:
            with open_immutable(database_path) as connection:
                matches: dict[str, str] = {}
                for row in connection.execute(f"SELECT chunk_id FROM {chunk_table}"):
                    source_ref = stable_id("cwsearch", provider_id, row["chunk_id"])
                    if source_ref in unresolved:
                        matches[source_ref] = row["chunk_id"]
                        if len(matches) == len(unresolved):
                            break
                for source_ref, chunk_id in matches.items():
                    row = connection.execute(detail_sql, (chunk_id,)).fetchone()
                    if not row:
                        continue
                    if not _visible_search_text(row["content"]) and not str(
                        row["title"] or ""
                    ).strip():
                        continue
                    resolved[source_ref] = {
                        "source_kind": "knowledge",
                        "source_ref": source_ref,
                        "source_url": _https_source_url(row["source_url"]) or "",
                        "source_version": safe_excerpt(row["modified_at"], 120),
                        "label": safe_excerpt(row["title"], 300),
                    }
                    unresolved.remove(source_ref)
        except (OSError, sqlite3.DatabaseError):
            continue
    if unresolved:
        raise KeyError("knowledge_source_ref_not_found")
    return resolved


def resolve_knowledge_reference(paths: RuntimePaths, source_ref: str) -> dict[str, str]:
    """Resolve one opaque search reference without exposing IDs or paths."""

    return resolve_knowledge_references(paths, [source_ref])[source_ref]
