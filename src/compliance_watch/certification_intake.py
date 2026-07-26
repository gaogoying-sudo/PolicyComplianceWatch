"""Read-only certification intake projection for the local review workbench."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import unicodedata
from pathlib import Path
from typing import Any, Literal, Optional, TypedDict
from urllib.parse import urlsplit

from .config import RuntimePaths
from .security import safe_excerpt, stable_id


SCHEMA_VERSION = "certification-intake-v1"
CATEGORIES = (
    "certification",
    "emc",
    "safety",
    "factory_audit",
    "change",
    "chemical",
)
SIGNAL_STRENGTHS = ("high", "medium", "low")
DOCUMENT_COVERAGES = ("specific_documents", "message_only")
CertificationReviewStatus = Literal[
    "not_started",
    "draft",
    "ready_for_confirmation",
    "stale",
    "established",
]
REVIEW_STATUSES: tuple[CertificationReviewStatus, ...] = (
    "not_started",
    "draft",
    "ready_for_confirmation",
    "stale",
    "established",
)
SIGNAL_ORDER = {value: index for index, value in enumerate(SIGNAL_STRENGTHS)}
GENERIC_RELATION_PHRASES = (
    "认证机构",
    "工作群",
    "沟通群",
    "项目群",
    "代表群",
    "管理群",
    "研发组",
    "认证",
    "项目",
    "工作",
    "沟通",
    "专项",
    "需求",
    "问题",
    "进展",
    "小群",
)
GENERIC_RELATION_TERMS = frozenset(
    {
        "认证",
        "认证机构",
        "检测机构",
        "证书",
        "送测",
        "补测",
        "emc",
        "电磁兼容",
        "安规",
        "法规要求",
    }
)


class CertificationReviewProgress(TypedDict):
    saved_status: Literal["draft", "ready_for_confirmation"]
    version: int
    updated_at: str
    project_id: Optional[str]
    candidate_snapshot_hash: str


CertificationIntakeProjection = tuple[dict[str, Any], list[dict[str, Any]]]


def certification_review_status(
    *,
    review_exists: bool,
    ready_for_confirmation: bool,
    stale: bool,
    project_established: bool,
) -> CertificationReviewStatus:
    if project_established:
        return "established"
    if stale:
        return "stale"
    if ready_for_confirmation:
        return "ready_for_confirmation"
    if review_exists:
        return "draft"
    return "not_started"


def intake_path(paths: RuntimePaths) -> Path:
    """The legacy refresh output sits beside the Compliance Watch private root."""

    return paths.private_root.parent / "certification_intake.json"


def _load(paths: RuntimePaths) -> dict[str, Any]:
    path = intake_path(paths)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except FileNotFoundError as error:
        raise FileNotFoundError("认证候选盘点尚未生成，请先运行唯一刷新入口") from error
    except OSError as error:
        raise PermissionError("认证候选盘点不能通过符号链接或特殊文件读取") from error
    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise PermissionError("认证候选盘点必须是普通文件")
        if metadata.st_mode & 0o077:
            raise PermissionError("认证候选盘点权限必须为 owner-only")
        if metadata.st_size > 20 * 1024 * 1024:
            raise ValueError("认证候选盘点超过允许的本地读取上限")
        with os.fdopen(descriptor, "r", encoding="utf-8") as stream:
            descriptor = -1
            payload = json.load(stream)
    except json.JSONDecodeError as error:
        raise ValueError("认证候选盘点不是有效 JSON") from error
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    if not isinstance(payload, dict) or payload.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("认证候选盘点 schema 不受支持")
    if not isinstance(payload.get("messages"), dict) or not isinstance(
        payload.get("documents"), dict
    ):
        raise ValueError("认证候选盘点缺少消息或文档候选")
    return payload


def _string_list(value: Any, *, limit: int = 30, item_limit: int = 120) -> list[str]:
    if not isinstance(value, list):
        return []
    result: list[str] = []
    for item in value[:limit]:
        cleaned = safe_excerpt(item, item_limit)
        if cleaned and cleaned not in result:
            result.append(cleaned)
    return result


def _bounded_int(value: Any) -> int:
    if isinstance(value, bool):
        return 0
    try:
        return max(0, min(int(value), 10_000_000))
    except (TypeError, ValueError):
        return 0


def _https_url(value: Any) -> Optional[str]:
    candidate = safe_excerpt(value, 2048)
    try:
        parsed = urlsplit(candidate)
        port = parsed.port
    except ValueError:
        return None
    if (
        parsed.scheme.lower() != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or port not in (None, 443)
    ):
        return None
    return candidate


def _category_counts(value: Any) -> dict[str, int]:
    raw = value if isinstance(value, dict) else {}
    return {category: _bounded_int(raw.get(category)) for category in CATEGORIES}


def _relation_text(value: Any) -> str:
    normalized = unicodedata.normalize("NFKC", safe_excerpt(value, 240)).casefold()
    return " ".join(
        "".join(
            character if character.isalnum() or character == "." else " "
            for character in normalized
        ).split()
    )


def _specific_relation_token(value: Any) -> Optional[str]:
    token = _relation_text(value).strip(".")
    if not token or token in GENERIC_RELATION_TERMS:
        return None
    minimum_length = 3 if token.isascii() else 2
    if sum(character.isalnum() for character in token) < minimum_length:
        return None
    return token


def _candidate_relation_tokens(candidate: dict[str, Any]) -> tuple[set[str], set[str]]:
    reduced_title = _relation_text(candidate.get("title"))
    for phrase in GENERIC_RELATION_PHRASES:
        reduced_title = reduced_title.replace(phrase, " ")
    title_tokens = {
        token
        for part in reduced_title.split()
        if (token := _specific_relation_token(part)) is not None
    }
    term_tokens = {
        token
        for value in candidate.get("matched_terms", [])
        if (token := _specific_relation_token(value)) is not None
    }
    return title_tokens, term_tokens


def _document_relation_basis(
    value: dict[str, Any],
    *,
    title_tokens: set[str],
    term_tokens: set[str],
) -> Optional[str]:
    document_title = _relation_text(value.get("title"))
    if any(token in document_title for token in title_tokens):
        return "candidate_title_overlap"
    document_terms = {
        token
        for raw_term in value.get("matched_terms", [])
        if (token := _specific_relation_token(raw_term)) is not None
    }
    if any(
        token in document_title or token in document_terms for token in term_tokens
    ):
        return "candidate_term_overlap"
    return None


def _group_row(value: Any) -> Optional[dict[str, Any]]:
    if not isinstance(value, dict):
        return None
    source_key = safe_excerpt(value.get("chat_id"), 240)
    title = safe_excerpt(value.get("chat_name"), 240)
    if not source_key or not title:
        return None
    dominant_category = safe_excerpt(value.get("dominant_category"), 40)
    if dominant_category not in CATEGORIES:
        dominant_category = "certification"
    signal_strength = safe_excerpt(value.get("signal_strength"), 20)
    if signal_strength not in SIGNAL_STRENGTHS:
        signal_strength = "low"
    evidence_status = safe_excerpt(value.get("evidence_status"), 40) or "candidate"
    return {
        "candidate_id": stable_id("cwintake", source_key),
        "title": title,
        "dominant_category": dominant_category,
        "signal_strength": signal_strength,
        "evidence_status": evidence_status,
        "hit_count": _bounded_int(value.get("hit_count")),
        "hit_count_30d": _bounded_int(value.get("hit_count_30d")),
        "latest_hit": safe_excerpt(value.get("latest_hit"), 80) or None,
        "category_counts": _category_counts(value.get("category_counts")),
        "matched_terms": _string_list(value.get("matched_terms")),
        "promotion_status": "blocked",
        "_samples": value.get("samples") if isinstance(value.get("samples"), list) else [],
    }


def _groups(payload: dict[str, Any]) -> list[dict[str, Any]]:
    raw = payload.get("messages", {}).get("groups", [])
    rows = [_group_row(item) for item in raw[:5000]] if isinstance(raw, list) else []
    return sorted(
        (row for row in rows if row is not None),
        key=lambda row: (
            SIGNAL_ORDER[row["signal_strength"]],
            -row["hit_count"],
            row["title"].casefold(),
        ),
    )


def prepare_intake_projection(paths: RuntimePaths) -> CertificationIntakeProjection:
    """Read and normalize the owner-only intake projection once per request."""

    payload = _load(paths)
    return payload, _groups(payload)


def _coverage(payload: dict[str, Any]) -> dict[str, Any]:
    source = payload.get("source") if isinstance(payload.get("source"), dict) else {}
    checks = (
        payload.get("coverage_checks")
        if isinstance(payload.get("coverage_checks"), dict)
        else {}
    )
    health = checks.get("upstream_health") if isinstance(checks.get("upstream_health"), dict) else {}
    wiki = (
        checks.get("certification_wiki_space")
        if isinstance(checks.get("certification_wiki_space"), dict)
        else {}
    )
    return {
        "generated_at": safe_excerpt(payload.get("generated_at"), 80),
        "status": safe_excerpt(payload.get("status"), 40) or "candidate_only",
        "meaning": safe_excerpt(payload.get("scope", {}).get("meaning"), 320)
        if isinstance(payload.get("scope"), dict)
        else "",
        "upstream_health": safe_excerpt(health.get("status"), 40) or "unavailable",
        "upstream_health_observed_at": safe_excerpt(health.get("generated_at"), 80)
        or None,
        "database_mtime": safe_excerpt(source.get("database_mtime"), 80) or None,
        "message_earliest": safe_excerpt(source.get("message_earliest"), 80) or None,
        "message_latest": safe_excerpt(source.get("message_latest"), 80) or None,
        "document_latest": safe_excerpt(source.get("document_latest"), 80) or None,
        "wiki_available": wiki.get("available") is True,
        "known_gaps": _string_list(payload.get("known_gaps"), limit=12, item_limit=320),
        "upstream_write": False,
        "external_write": False,
    }


def _summary(payload: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    messages = payload.get("messages") if isinstance(payload.get("messages"), dict) else {}
    documents = payload.get("documents") if isinstance(payload.get("documents"), dict) else {}
    document_rows = documents.get("candidates") if isinstance(documents.get("candidates"), list) else []
    return {
        "candidate_groups": len(rows),
        "candidate_messages": _bounded_int(messages.get("candidate_messages")),
        "high_signal_groups": sum(row["signal_strength"] == "high" for row in rows),
        "recent_groups": sum(row["hit_count_30d"] > 0 for row in rows),
        "document_candidates": len(document_rows),
        "ready_documents": sum(
            isinstance(item, dict) and item.get("body_status") == "ready"
            for item in document_rows
        ),
        "category_counts": _category_counts(messages.get("category_counts")),
        "formal_projects": 0,
    }


def _candidate_samples(candidate: dict[str, Any]) -> list[dict[str, Any]]:
    samples = []
    for value in candidate.get("_samples", [])[:6]:
        if not isinstance(value, dict):
            continue
        excerpt = safe_excerpt(value.get("excerpt"), 360)
        if not excerpt:
            continue
        samples.append(
            {
                "occurred_at": safe_excerpt(value.get("create_time"), 80) or None,
                "excerpt": excerpt,
                "categories": [
                    category
                    for category in _string_list(value.get("categories"), item_limit=40)
                    if category in CATEGORIES
                ],
                "source_url": _https_url(value.get("source_url")),
                "evidence_status": safe_excerpt(value.get("evidence_status"), 40)
                or "candidate",
            }
        )
    return samples


def _related_documents(
    payload: dict[str, Any], candidate: dict[str, Any]
) -> list[dict[str, Any]]:
    group_categories = {
        category for category, count in candidate["category_counts"].items() if count > 0
    }
    title_tokens, term_tokens = _candidate_relation_tokens(candidate)
    documents_payload = payload.get("documents", {})
    raw_documents = (
        documents_payload.get("candidates", [])
        if isinstance(documents_payload, dict)
        and isinstance(documents_payload.get("candidates"), list)
        else []
    )
    related_documents = []
    for value in raw_documents[:5000]:
        if not isinstance(value, dict):
            continue
        categories = [
            category
            for category in _string_list(value.get("categories"), item_limit=40)
            if category in CATEGORIES
        ]
        if not group_categories.intersection(categories):
            continue
        relation_basis = _document_relation_basis(
            value,
            title_tokens=title_tokens,
            term_tokens=term_tokens,
        )
        if relation_basis is None:
            continue
        title = safe_excerpt(value.get("title"), 240)
        if not title:
            continue
        related_documents.append(
            {
                "title": title,
                "updated_at": safe_excerpt(value.get("updated_at"), 80) or None,
                "source_url": _https_url(value.get("source_url")),
                "body_status": safe_excerpt(value.get("body_status"), 40) or "unknown",
                "evidence_status": safe_excerpt(value.get("evidence_status"), 40)
                or "candidate",
                "categories": categories,
                "relation_basis": relation_basis,
            }
        )
    related_documents.sort(
        key=lambda item: (
            item["relation_basis"] != "candidate_title_overlap",
            item["body_status"] != "ready",
            item["title"].casefold(),
        )
    )
    return related_documents


def _candidate_snapshot_hash(
    candidate: dict[str, Any],
    samples: list[dict[str, Any]],
    related_documents: list[dict[str, Any]],
    coverage: dict[str, Any],
) -> str:
    public_candidate = dict(candidate)
    public_candidate.pop("_samples", None)
    snapshot_payload = {
        "candidate": public_candidate,
        "samples": samples,
        "related_documents": related_documents[:12],
        "generated_at": coverage["generated_at"],
        "database_mtime": coverage["database_mtime"],
    }
    return hashlib.sha256(
        json.dumps(
            snapshot_payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()


def list_intake(
    paths: RuntimePaths,
    *,
    query: Optional[str] = None,
    category: Optional[str] = None,
    signal_strength: Optional[str] = None,
    document_coverage: Optional[str] = None,
    review_status: Optional[CertificationReviewStatus] = None,
    limit: int = 50,
    offset: int = 0,
    source_registry: Optional[dict[str, int]] = None,
    review_progress: Optional[dict[str, CertificationReviewProgress]] = None,
    historical_candidates: Optional[list[dict[str, Any]]] = None,
    projection: Optional[CertificationIntakeProjection] = None,
) -> dict[str, Any]:
    payload, all_rows = projection or prepare_intake_projection(paths)
    coverage = _coverage(payload)
    current_ids = {row["candidate_id"] for row in all_rows}
    historical_rows = []
    for value in historical_candidates or []:
        if not isinstance(value, dict):
            continue
        candidate_id = value.get("candidate_id")
        if not isinstance(candidate_id, str) or candidate_id in current_ids:
            continue
        row = dict(value)
        row["_samples"] = []
        row["_missing_from_current_intake"] = True
        historical_rows.append(row)
    rows = [*all_rows, *historical_rows]
    if review_status and review_status not in REVIEW_STATUSES:
        raise ValueError("未知候选核对状态")
    cleaned_query = safe_excerpt(query, 120).casefold() if query else ""
    if cleaned_query:
        rows = [
            row
            for row in rows
            if cleaned_query in row["title"].casefold()
            or any(cleaned_query in term.casefold() for term in row["matched_terms"])
        ]
    if category:
        if category not in CATEGORIES:
            raise ValueError("未知认证候选分类")
        rows = [row for row in rows if row["category_counts"].get(category, 0) > 0]
    if signal_strength:
        if signal_strength not in SIGNAL_STRENGTHS:
            raise ValueError("未知候选信号强度")
        rows = [row for row in rows if row["signal_strength"] == signal_strength]
    if document_coverage and document_coverage not in DOCUMENT_COVERAGES:
        raise ValueError("未知候选文档覆盖筛选")
    progress_by_candidate = review_progress or {}
    related_documents_by_candidate: dict[str, list[dict[str, Any]]] = {}
    samples_by_candidate: dict[str, list[dict[str, Any]]] = {}
    status_by_candidate: dict[str, CertificationReviewStatus] = {}

    def progress_for(row: dict[str, Any]) -> dict[str, Any]:
        return progress_by_candidate.get(row["candidate_id"], {})

    def related_documents_for(row: dict[str, Any]) -> list[dict[str, Any]]:
        candidate_id = row["candidate_id"]
        if candidate_id not in related_documents_by_candidate:
            related_documents_by_candidate[candidate_id] = (
                []
                if row.get("_missing_from_current_intake")
                else _related_documents(payload, row)
            )
        return related_documents_by_candidate[candidate_id]

    def samples_for(row: dict[str, Any]) -> list[dict[str, Any]]:
        candidate_id = row["candidate_id"]
        if candidate_id not in samples_by_candidate:
            samples_by_candidate[candidate_id] = (
                []
                if row.get("_missing_from_current_intake")
                else _candidate_samples(row)
            )
        return samples_by_candidate[candidate_id]

    def status_for(row: dict[str, Any]) -> CertificationReviewStatus:
        candidate_id = row["candidate_id"]
        if candidate_id in status_by_candidate:
            return status_by_candidate[candidate_id]
        progress = progress_for(row)
        saved_review_status = progress.get("saved_status")
        stale = bool(
            progress
            and not progress.get("project_id")
            and (
                row.get("_missing_from_current_intake")
                or (
                    progress.get("candidate_snapshot_hash")
                    and progress["candidate_snapshot_hash"]
                    != _candidate_snapshot_hash(
                        row,
                        samples_for(row),
                        related_documents_for(row),
                        coverage,
                    )
                )
            )
        )
        status = certification_review_status(
            review_exists=bool(progress),
            ready_for_confirmation=saved_review_status == "ready_for_confirmation",
            stale=stale,
            project_established=bool(progress.get("project_id")),
        )
        status_by_candidate[candidate_id] = status
        return status

    if review_status == "not_started":
        rows = [row for row in rows if not progress_for(row)]
    elif review_status == "established":
        rows = [row for row in rows if progress_for(row).get("project_id")]
    elif review_status in {"draft", "ready_for_confirmation", "stale"}:
        rows = [
            row
            for row in rows
            if progress_for(row) and not progress_for(row).get("project_id")
        ]

    if document_coverage:
        rows = [
            row
            for row in rows
            if not row.get("_missing_from_current_intake")
            and (
                bool(related_documents_for(row))
                if document_coverage == "specific_documents"
                else not related_documents_for(row)
            )
        ]
    if review_status:
        rows = [row for row in rows if status_for(row) == review_status]

    total = len(rows)
    visible = []
    for row in rows[offset : offset + limit]:
        related_documents = related_documents_for(row)
        samples = samples_for(row)
        item = dict(row)
        progress = progress_for(row)
        candidate_available = not bool(row.get("_missing_from_current_intake"))
        item.pop("_samples", None)
        item.pop("_missing_from_current_intake", None)
        item["candidate_available"] = candidate_available
        item["review_status"] = status_for(row)
        item["review_version"] = progress.get("version")
        item["review_updated_at"] = progress.get("updated_at")
        item["project_id"] = progress.get("project_id")
        item["sample_count"] = len(samples)
        item["specific_document_count"] = len(related_documents)
        item["ready_specific_document_count"] = sum(
            document["body_status"] == "ready" for document in related_documents
        )
        visible.append(item)
    return {
        "schema_version": SCHEMA_VERSION,
        "coverage": coverage,
        "summary": _summary(payload, all_rows),
        "source_registry": source_registry
        or {
            "total": 0,
            "api_verified": 0,
            "mapping_versions": 0,
            "archetypes": 0,
        },
        "items": visible,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def _promotion_gate(coverage: dict[str, Any], evidence_status: str) -> dict[str, Any]:
    reasons = [
        {
            "code": "group_is_not_project",
            "label": "群聊候选尚未人工归并为认证项目",
        },
        {
            "code": "project_scope_missing",
            "label": "产品、型号、目标市场与当前 Gate 尚未确认",
        },
        {
            "code": "technical_signoff_missing",
            "label": "九个技术签字点尚未实例化到责任人与证据",
        },
    ]
    if evidence_status != "confirmed":
        reasons.insert(
            1,
            {
                "code": "candidate_evidence_only",
                "label": "当前证据状态仍为候选，不能直接进入正式台账",
            },
        )
    if coverage["upstream_health"] != "healthy":
        reasons.append(
            {
                "code": "upstream_health_gate",
                "label": f"上游健康为 {coverage['upstream_health']}，自动晋升保持关闭",
            }
        )
    return {
        "status": "blocked",
        "eligible_for_promotion": False,
        "reasons": reasons,
        "required_fields": [
            "product",
            "product_model",
            "target_market",
            "current_gate",
            "project_owner",
            "technical_signoffs",
            "confirmed_evidence_scope",
        ],
    }


def detail(
    paths: RuntimePaths,
    candidate_id: str,
    *,
    source_registry: Optional[dict[str, int]] = None,
) -> dict[str, Any]:
    payload = _load(paths)
    coverage = _coverage(payload)
    group = next((row for row in _groups(payload) if row["candidate_id"] == candidate_id), None)
    if group is None:
        raise KeyError("certification_intake_candidate_not_found")
    candidate = dict(group)
    samples = _candidate_samples(candidate)
    candidate.pop("_samples", None)
    related_documents = _related_documents(payload, candidate)
    return {
        "schema_version": SCHEMA_VERSION,
        "candidate_snapshot_hash": _candidate_snapshot_hash(
            candidate,
            samples,
            related_documents,
            coverage,
        ),
        "coverage": coverage,
        "candidate": candidate,
        "samples": samples,
        "related_documents": related_documents[:12],
        "promotion_gate": _promotion_gate(coverage, candidate["evidence_status"]),
        "source_registry": source_registry
        or {
            "total": 0,
            "api_verified": 0,
            "mapping_versions": 0,
            "archetypes": 0,
        },
    }
