"""Application service for candidates, sources, targets, events, and reviews."""

from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import stat
import tempfile
import unicodedata
from datetime import date, datetime, time, timedelta
from html.parser import HTMLParser
from itertools import combinations
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

from .backups import retention_plan
from .certification_intake import CertificationReviewStatus
from .certification_intake import certification_review_status
from .certification_intake import detail as certification_intake_detail
from .certification_intake import list_intake as list_certification_intake
from .certification_intake import prepare_intake_projection
from .config import RuntimePaths, load_yaml
from .connectors import WorkManagementConnector, resolve_knowledge_references
from .connectors import search_knowledge as search_knowledge_federation
from .monitoring import fetch_target, notification_preview
from .normative_company_reviewed_links import (
    company_normative_item_fingerprint,
    load_company_normative_reviewed_links,
)
from .normative_company_sources import load_company_normative_manifest
from .normative_monitoring_coverage import (
    load_normative_monitoring_coverage,
    monitoring_strategy,
    normative_source_identity_url,
)
from .security import (
    canonical_https_url,
    host_matches,
    redact,
    safe_excerpt,
    stable_id,
    validate_https_shape,
)
from .storage import Database, json_dump, json_load
from .structured_source_verification import (
    LarkReadClient,
    LarkReadError,
    write_manifest_atomic,
)
from .structured_sources import decode_version, import_manifest, load_manifest


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def weekly_window(week_start: Optional[str] = None) -> tuple[date, datetime, datetime]:
    """Return a local Monday-to-Monday window used by weekly digest previews."""

    current = datetime.now().astimezone()
    try:
        start_date = (
            date.fromisoformat(week_start)
            if week_start
            else current.date() - timedelta(days=current.weekday())
        )
    except ValueError as error:
        raise ValueError("周摘要起始日期必须为 YYYY-MM-DD") from error
    if start_date.weekday() != 0:
        raise ValueError("周摘要起始日期必须为周一")
    start = datetime.combine(start_date, time.min, tzinfo=current.tzinfo)
    return start_date, start, start + timedelta(days=7)


WEEKLY_CHANGE_ELIGIBLE_STATUSES = (
    "valid_update",
    "needs_followup",
    "watch",
)

MANUAL_QUERY_REVIEW_CADENCE_DAYS = 30


def _weekly_change_summary(
    connection: Any, start_iso: str, end_iso: str
) -> tuple[int, int]:
    row = connection.execute(
        """
        SELECT COUNT(*) AS total,
               SUM(CASE WHEN simulation=0 AND status IN (?,?,?)
                        THEN 1 ELSE 0 END) AS eligible
        FROM change_events
        WHERE created_at >= ? AND created_at < ?
        """,
        (*WEEKLY_CHANGE_ELIGIBLE_STATUSES, start_iso, end_iso),
    ).fetchone()
    return (
        int(row["total"] or 0) if row else 0,
        int(row["eligible"] or 0) if row else 0,
    )


def _weekly_change_facts_hash(
    connection: Any, start_iso: str, end_iso: str
) -> str:
    digest = hashlib.sha256()
    rows = connection.execute(
        """
        SELECT event.event_id,event.status,event.simulation,event.created_at,
               COALESCE((
                   SELECT review.review_id
                   FROM event_reviews review
                   WHERE review.event_id=event.event_id
                   ORDER BY review.created_at DESC,review.review_id DESC
                   LIMIT 1
               ),'') AS latest_review_id
        FROM change_events event
        WHERE event.created_at >= ? AND event.created_at < ?
        ORDER BY event.event_id
        """,
        (start_iso, end_iso),
    )
    for row in rows:
        digest.update(json_dump(dict(row)).encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


RUN_METRIC_FIELDS = (
    "connectors_checked",
    "documents_scanned",
    "sources_discovered",
    "targets_checked",
    "fetch_success",
    "fetch_failed",
    "snapshots_created",
    "changes_created",
    "noise_filtered",
    "notifications_previewed",
)
RUN_ARTIFACT_FIELDS = (
    "backup_id",
    "controlled_event_id",
)
RUN_RESULT_ARTIFACT_FIELDS = (
    "target_id",
    "snapshot_id",
    "event_id",
    "content_hash",
)
SENSITIVE_RECEIPT_KEY = re.compile(
    r"(?i)(?:authorization|cookie|password|secret|(?:access|refresh|api)[_-]?token|api[_-]?key)"
)
LOCAL_PATH_IN_RECEIPT = re.compile(
    r"/(?:Users|home|private|tmp|var)/(?:[^\s,;\]\[{}]+)"
)


def _bounded_run_integer(value: Any) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return max(0, value)
    if isinstance(value, float) and value.is_integer():
        return max(0, int(value))
    return 0


def _safe_run_receipt(value: Any, *, depth: int = 0) -> Any:
    """Return bounded, credential-redacted JSON suitable for the loopback API."""

    if depth > 6:
        return "[truncated]"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        cleaned = safe_excerpt(value, 2000)
        return LOCAL_PATH_IN_RECEIPT.sub("[local-path-redacted]", cleaned)
    if isinstance(value, list):
        items = [_safe_run_receipt(item, depth=depth + 1) for item in value[:100]]
        if len(value) > 100:
            items.append("[truncated]")
        return items
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for raw_key, raw_value in list(value.items())[:120]:
            key = safe_excerpt(raw_key, 80) or "unknown"
            cleaned[key] = (
                "[redacted]"
                if SENSITIVE_RECEIPT_KEY.search(key)
                else _safe_run_receipt(raw_value, depth=depth + 1)
            )
        if len(value) > 120:
            cleaned["_truncated"] = True
        return cleaned
    return _safe_run_receipt(str(value), depth=depth + 1)


def _run_duration_ms(started_at: Any, completed_at: Any) -> Optional[int]:
    if not started_at or not completed_at:
        return None
    try:
        started = datetime.fromisoformat(str(started_at))
        completed = datetime.fromisoformat(str(completed_at))
    except ValueError:
        return None
    return max(0, int((completed - started).total_seconds() * 1000))


JSON_FIELDS = {
    "related_products_json": "related_products",
    "related_markets_json": "related_markets",
    "related_standards_json": "related_standards",
    "topics_json": "topics",
    "standards_json": "standards",
    "products_json": "products",
    "markets_json": "markets",
    "change_types_json": "change_types",
    "exclusions_json": "exclusions",
}
INTERPRETATION_JSON_FIELDS = (
    "facts_json",
    "judgments_json",
    "uncertainties_json",
    "evidence_requirements_json",
)
CURRENT_VERSION_ALIASES = (
    "version_label",
    "edition",
    "publication_date",
    "effective_from",
    "status",
    "legal_effect",
    "source_url",
    "amendment_summary",
    "evidence_status",
    "retrieved_at",
    "created_at",
)

CHECKLIST_FIELDS = (
    "域",
    "模块",
    "负责人",
    "准备项",
    "3.0完成情况明细",
    "完成状态",
    "附件或链接",
)
CHECKLIST_ASSET_SPECS = (
    {
        "source_key": "feishu_checklist_04",
        "title": "04.Checklist",
        "stage": "通用 Checklist",
        "expected_item_count": None,
        "row_contract": False,
        "relationship_note": "当前只确认原始资料入口；尚未形成可逐项浏览的字段合同。",
    },
    {
        "source_key": "feishu_checklist_dvt",
        "title": "3.0 DVT 试产 Checklist",
        "stage": "DVT",
        "expected_item_count": 42,
        "row_contract": True,
        "relationship_note": "与 DVT2、EVT-2 共享同一 7 列、42 项历史骨架；并列展示不代表模板继承关系已确认。",
    },
    {
        "source_key": "feishu_checklist_dvt2",
        "title": "3.0 DVT2 试产 Checklist",
        "stage": "DVT2",
        "expected_item_count": 42,
        "row_contract": True,
        "relationship_note": "与 DVT、EVT-2 共享同一 7 列、42 项历史骨架；并列展示不代表模板继承关系已确认。",
    },
    {
        "source_key": "feishu_checklist_evt2",
        "title": "3.0 EVT-2 试产 Checklist",
        "stage": "EVT-2",
        "expected_item_count": 42,
        "row_contract": True,
        "relationship_note": "与 DVT、DVT2 共享同一 7 列、42 项历史骨架；并列展示不代表模板继承关系已确认。",
    },
)

SOURCE_VERSION_FIELDS = (
    "source_id",
    "candidate_id",
    "name",
    "short_name",
    "source_type",
    "country",
    "official_domain",
    "official_status",
    "professional_domain",
    "owner",
    "status",
)
TARGET_VERSION_FIELDS = (
    "target_id",
    "source_id",
    "name",
    "canonical_url",
    "monitoring_intent",
    "topics",
    "standards",
    "products",
    "markets",
    "change_types",
    "exclusions",
    "frequency",
    "fetch_strategy",
    "timeout_seconds",
    "retry_count",
    "status",
)
TARGET_LIST_FIELDS = {
    "topics",
    "standards",
    "products",
    "markets",
    "change_types",
    "exclusions",
}
CERTIFICATION_REVIEW_STATUSES = {"draft", "ready_for_confirmation"}
CERTIFICATION_REVIEW_GATES = {"unassessed", "G0", "G1", "G2", "G3", "G4", "G5", "G6"}
STRUCTURED_MAPPING_REVIEW_STATUSES = {"draft", "confirmed"}
CERTIFICATION_SELECTION_FIELDS = (
    "product",
    "product_models",
    "target_markets",
    "current_gate",
    "evidence_scope",
)
CERTIFICATION_PROJECT_GATES = (
    ("G0", "需求确认"),
    ("G1", "设计准备"),
    ("G2", "送测准备"),
    ("G3", "测试结论"),
    ("G4", "报告验收"),
    ("G5", "量产放行"),
    ("G6", "审厂准备"),
)
CERTIFICATION_SIGNOFFS = (
    ("standard_applicability", "法规、标准、版本与国家差异"),
    ("safety_design", "安规设计"),
    ("emc_design", "EMC 设计"),
    ("critical_components", "关键件适用性"),
    ("sample_worst_case", "送测样机与最差工况"),
    ("remediation_impact", "整改方案及连带影响"),
    ("report_technical_acceptance", "报告技术验收"),
    ("change_impact", "产品变更影响"),
    ("production_consistency", "量产产品与认证基线一致性"),
)
CERTIFICATION_GATE_CODES = {code for code, _ in CERTIFICATION_PROJECT_GATES}
CERTIFICATION_SIGNOFF_CODES = {code for code, _ in CERTIFICATION_SIGNOFFS}
CERTIFICATION_PROCESS_STATUSES = {
    "not_started",
    "in_progress",
    "blocked",
    "ready_for_review",
    "completed",
}
CERTIFICATION_TECHNICAL_STATUSES = {
    "unassessed",
    "needs_review",
    "blocked",
    "accepted",
    "rejected",
}
CERTIFICATION_EVIDENCE_STATUSES = {"candidate", "partial", "confirmed"}
CONFIGURATION_BASELINE_ARTIFACT_KINDS = {"bom", "drawing", "software"}
CONFIGURATION_BASELINE_CHANGE_DISPOSITIONS = {
    "no_identified_impact",
    "review_required",
    "verification_required",
    "blocked",
}
CONFIGURATION_BASELINE_SIGNOFF_SUPPORT_DISPOSITIONS = {
    "supports",
    "does_not_support",
    "needs_followup",
}
SIGNOFF_CAPABILITY_COVERAGE_DISPOSITIONS = {
    "internal_covered",
    "external_support_required",
    "capability_gap",
}
CONFIGURATION_BASELINE_CHANGE_IMPACT_AREAS = {
    "market_standard",
    "hardware",
    "structure",
    "software",
    "bom_component",
    "cable_accessory",
    "label_manual",
    "sample_test",
    "report_certificate",
    "production_consistency",
}
VERSION_TABLES = {
    "source": ("source_entities", "source_entity_versions", "source_id", "source_not_found"),
    "target": ("monitor_targets", "monitor_target_versions", "target_id", "monitor_target_not_found"),
}


def decode_fields(row: dict[str, Any]) -> dict[str, Any]:
    result = dict(row)
    for source, target in JSON_FIELDS.items():
        if source in result:
            result[target] = json_load(result.pop(source), [])
    return result


def decode_interpretation(row: dict[str, Any]) -> dict[str, Any]:
    result = dict(row)
    for field in INTERPRETATION_JSON_FIELDS:
        result[field.removesuffix("_json")] = json_load(result.pop(field), [])
    return result


def normalize_normative_search_term(value: Any) -> str:
    normalized = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return "".join(character for character in normalized if character.isalnum())[:200]


def normative_search_terms(value: Any) -> list[tuple[str, str]]:
    """Return bounded, deterministic terms for explicit multi-part searches."""

    raw_terms = re.split(r"[\s,，;；]+", str(value or "").strip())
    terms: list[tuple[str, str]] = []
    seen: set[str] = set()
    for raw_term in raw_terms:
        normalized = normalize_normative_search_term(raw_term)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        terms.append((raw_term, normalized))
        if len(terms) >= 8:
            break
    return terms


NORMATIVE_INSPECTION_REQUIRED_INPUTS = (
    ("product_or_model", "产品/型号或明确产品类别"),
    ("intended_use", "用途与使用场景"),
    ("electrical_rating", "供电方式与额定电压"),
    ("target_market", "目标国家或市场"),
    ("target_date", "目标取证、上市或出货日期"),
    ("professional_owner", "法规适用性最终确认人及专业角色"),
)

NORMATIVE_ORIGINAL_ALLOWED_HOSTS = {
    "eur-lex.europa.eu",
    "www.cnca.gov.cn",
}
NORMATIVE_ORIGINAL_MAX_BYTES = 20 * 1024 * 1024


class _OfficialPageTextParser(HTMLParser):
    """Reduce an official public page to readable text without active content."""

    block_tags = {
        "article", "br", "dd", "div", "dl", "dt", "h1", "h2", "h3",
        "h4", "h5", "h6", "li", "p", "section", "table", "td", "th", "tr",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        if tag in {"script", "style", "noscript", "svg"}:
            self.hidden_depth += 1
        elif not self.hidden_depth and tag in self.block_tags:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg"} and self.hidden_depth:
            self.hidden_depth -= 1
        elif not self.hidden_depth and tag in self.block_tags:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.hidden_depth:
            self.parts.append(data)

    def readable_text(self) -> str:
        lines = [re.sub(r"\s+", " ", line).strip() for line in "".join(self.parts).splitlines()]
        return "\n".join(line for line in lines if line).strip() + "\n"


def _download_normative_original(asset: dict[str, Any]) -> tuple[bytes, str, str]:
    source_url = str(asset.get("source_url") or "")
    parsed = urlsplit(source_url)
    if parsed.scheme != "https" or parsed.hostname not in NORMATIVE_ORIGINAL_ALLOWED_HOSTS:
        raise ValueError("normative_original_source_not_allowlisted")
    request = Request(
        source_url,
        headers={
            "User-Agent": "ComplianceWatch/1.0 (owner-only official original cache)",
            "Accept": "application/pdf,text/html;q=0.9,*/*;q=0.1",
        },
    )
    with urlopen(request, timeout=30) as response:  # nosec B310 - exact allowlist above
        final_url = response.geturl()
        final = urlsplit(final_url)
        if final.scheme != "https" or final.hostname not in NORMATIVE_ORIGINAL_ALLOWED_HOSTS:
            raise ValueError("normative_original_redirect_not_allowlisted")
        content_length = response.headers.get("Content-Length")
        if content_length and int(content_length) > NORMATIVE_ORIGINAL_MAX_BYTES:
            raise ValueError("normative_original_too_large")
        payload = response.read(NORMATIVE_ORIGINAL_MAX_BYTES + 1)
        if len(payload) > NORMATIVE_ORIGINAL_MAX_BYTES:
            raise ValueError("normative_original_too_large")
        response_media_type = response.headers.get_content_type()
    if asset["asset_kind"] == "official_public_page_snapshot":
        parser = _OfficialPageTextParser()
        parser.feed(payload.decode("utf-8", errors="replace"))
        readable = parser.readable_text()
        if len(readable) < 200:
            raise ValueError("normative_original_page_text_too_short")
        payload = (
            f"官方来源：{source_url}\n本机抓取时间：{now_iso()}\n\n{readable}"
        ).encode("utf-8")
        return payload, final_url, "text/plain; charset=utf-8"
    if response_media_type != "application/pdf" or not payload.startswith(b"%PDF-"):
        raise ValueError("normative_original_not_pdf")
    return payload, final_url, "application/pdf"


def normative_version_temporal_status(
    version: dict[str, Any],
    *,
    current_version_id: Optional[str],
    today: Optional[date] = None,
) -> str:
    if version.get("status") == "withdrawn":
        return "withdrawn"
    if version.get("status") == "superseded":
        return "historical"
    effective_from = str(
        version.get("effective_from") or version.get("publication_date") or ""
    )
    reference_date = today or datetime.now().astimezone().date()
    if effective_from:
        try:
            if date.fromisoformat(effective_from) > reference_date:
                return "upcoming"
        except ValueError:
            pass
    return "current" if version.get("version_id") == current_version_id else "historical"


def _literal_like_pattern(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def decode_normative_document(
    row: dict[str, Any], *, today: Optional[date] = None
) -> dict[str, Any]:
    result = dict(row)
    resolved_current_version_id = result.pop("resolved_current_version_id", None)
    result.pop("search_rank", None)
    result["current_version_id"] = resolved_current_version_id
    current_version_id = result.get("current_version_id")
    current_version_fields = {
        field: result.pop(f"current_version_{field}", None)
        for field in CURRENT_VERSION_ALIASES
    }
    current_version = None
    if current_version_id:
        current_version = {
            "version_id": current_version_id,
            "document_id": result["document_id"],
            "clause_count": int(result.get("clause_count") or 0),
            "interpretation_count": int(result.get("interpretation_count") or 0),
            **current_version_fields,
        }
        current_version["temporal_status"] = normative_version_temporal_status(
            current_version,
            current_version_id=current_version_id,
            today=today,
        )
    result["current_version"] = current_version
    for field in (
        "version_count",
        "upcoming_version_count",
        "clause_count",
        "interpretation_count",
        "evidence_count",
        "bilingual_clause_count",
    ):
        result[field] = int(result.get(field) or 0)
    return result


def version_payload(row: dict[str, Any], fields: tuple[str, ...]) -> dict[str, Any]:
    decoded = decode_fields(row)
    return {field: decoded.get(field) for field in fields}


def clean_string_list(values: list[Any]) -> list[str]:
    cleaned: list[str] = []
    for value in values[:30]:
        item = safe_excerpt(value, 160)
        if item and item not in cleaned:
            cleaned.append(item)
    return cleaned


def decode_structured_source(row: dict[str, Any]) -> dict[str, Any]:
    result = dict(row)
    for source, target, default in (
        ("normalized_fields_json", "normalized_fields", []),
        ("original_field_map_json", "original_field_map", {}),
        ("target_object_types_json", "target_object_types", []),
        ("blocked_confirmations_json", "blocked_confirmations", []),
    ):
        result[target] = json_load(result.pop(source), default)
    original_field_map = result.pop("original_field_map")
    result["observed_field_count"] = len(original_field_map)
    result["confirmed_mapping_count"] = sum(
        1 for targets in original_field_map.values() if targets
    )
    semantic_field_map = json_load(result.pop("semantic_field_map_json", None), {})
    review_status = result.pop("semantic_mapping_review_status", None)
    review_source_version = result.pop("semantic_mapping_source_version_no", None)
    review_fingerprint = result.pop("semantic_mapping_schema_fingerprint", None)
    current_fingerprint = result.pop("current_schema_fingerprint", None)
    if not review_status:
        semantic_status = "not_started"
    elif (
        result.get("field_snapshot_status") != "api_verified"
        or int(review_source_version or 0) != int(result.get("current_version") or 0)
        or not current_fingerprint
        or review_fingerprint != current_fingerprint
    ):
        semantic_status = "stale"
    else:
        semantic_status = review_status
    result["semantic_mapping_status"] = semantic_status
    result["semantic_mapping_count"] = sum(
        1 for targets in semantic_field_map.values() if targets
    )
    return result


def decode_structured_source_snapshot(row: dict[str, Any]) -> dict[str, Any]:
    result = dict(row)
    result["field_schema"] = json_load(result.pop("field_schema_json"), [])
    result["sample_shape"] = json_load(result.pop("sample_shape_json"), {})
    result["field_count"] = len(result["field_schema"])
    return result


def decode_structured_mapping_review(row: dict[str, Any]) -> dict[str, Any]:
    result = dict(row)
    result["field_map"] = json_load(result.pop("field_map_json"), {})
    return result


def decode_structured_record_evidence(row: dict[str, Any]) -> dict[str, Any]:
    result = dict(row)
    result["cells"] = json_load(result.pop("cells_json"), [])
    result["is_current"] = not bool(result.get("superseded_by_snapshot_id"))
    return result


def decode_certification_review(row: dict[str, Any]) -> dict[str, Any]:
    result = dict(row)
    result["product_models"] = json_load(result.pop("product_models_json"), [])
    result["target_markets"] = json_load(result.pop("target_markets_json"), [])
    result.pop("current_payload_json", None)
    return result


def decode_certification_project(row: dict[str, Any]) -> dict[str, Any]:
    result = dict(row)
    result["product_models"] = json_load(result.pop("product_models_json"), [])
    result["target_markets"] = json_load(result.pop("target_markets_json"), [])
    return result


def decode_certification_project_work_item_version(
    row: dict[str, Any],
) -> dict[str, Any]:
    result = dict(row)
    result["dependency_ids"] = json_load(result.pop("dependency_ids_json"), [])
    return result


def decode_certification_project_checklist_execution_version(
    row: dict[str, Any],
) -> dict[str, Any]:
    result = dict(row)
    result["evidence_refs"] = json_load(result.pop("evidence_refs_json"), [])
    return result


def decode_certification_project_nonconformity_version(
    row: dict[str, Any],
) -> dict[str, Any]:
    result = dict(row)
    result["corrective_work_item_ids"] = json_load(
        result.pop("corrective_work_item_ids_json"), []
    )
    result["finding_evidence_refs"] = json_load(
        result.pop("finding_evidence_refs_json"), []
    )
    result["verification_evidence_refs"] = json_load(
        result.pop("verification_evidence_refs_json"), []
    )
    return result


def decode_certification_project_test_plan_version(
    row: dict[str, Any],
) -> dict[str, Any]:
    result = dict(row)
    result["test_basis"] = json_load(result.pop("test_basis_json"), [])
    result["model_scope"] = json_load(result.pop("model_scope_json"), [])
    result["operating_modes"] = json_load(result.pop("operating_modes_json"), [])
    result["evidence_refs"] = json_load(result.pop("evidence_refs_json"), [])
    return result


def decode_certification_project_test_run_version(
    row: dict[str, Any],
) -> dict[str, Any]:
    result = dict(row)
    result["evidence_refs"] = json_load(result.pop("evidence_refs_json"), [])
    return result


def control_now_iso() -> str:
    """Use microseconds so optimistic concurrency tokens cannot alias in one second."""

    return datetime.now().astimezone().isoformat(timespec="microseconds")


PROJECT_WORK_ITEM_STATUSES = {
    "planned",
    "in_progress",
    "blocked",
    "ready_for_review",
    "completed",
    "cancelled",
}
PROJECT_WORK_ITEM_TRANSITIONS = {
    "planned": {"planned", "in_progress", "blocked", "cancelled"},
    "in_progress": {"in_progress", "blocked", "ready_for_review", "cancelled"},
    "blocked": {"blocked", "in_progress", "cancelled"},
    "ready_for_review": {
        "ready_for_review",
        "in_progress",
        "blocked",
        "completed",
        "cancelled",
    },
    "completed": {"completed"},
    "cancelled": {"cancelled"},
}

PROJECT_CHECKLIST_EXECUTION_STATUSES = {
    "not_started",
    "in_progress",
    "blocked",
    "completed",
    "not_applicable",
}
PROJECT_CHECKLIST_EXECUTION_TRANSITIONS = {
    "not_started": PROJECT_CHECKLIST_EXECUTION_STATUSES,
    "in_progress": {"in_progress", "blocked", "completed", "not_applicable"},
    "blocked": {"blocked", "in_progress", "completed", "not_applicable"},
    "completed": {"completed"},
    "not_applicable": {"not_applicable"},
}
CHECKLIST_RETROSPECTIVE_SUGGESTION_TYPES = {
    "update_item",
    "remove_item",
    "add_item",
}

PROJECT_NONCONFORMITY_ORIGINS = {
    "internal_test",
    "lab_test",
    "audit",
    "report_review",
    "production",
    "other",
}
PROJECT_NONCONFORMITY_STATUSES = {
    "open",
    "analysis_in_progress",
    "corrective_action_in_progress",
    "verification_pending",
    "closed",
}
PROJECT_NONCONFORMITY_TRANSITIONS = {
    "open": {"open", "analysis_in_progress"},
    "analysis_in_progress": {
        "analysis_in_progress",
        "corrective_action_in_progress",
    },
    "corrective_action_in_progress": {
        "analysis_in_progress",
        "corrective_action_in_progress",
        "verification_pending",
    },
    "verification_pending": {
        "corrective_action_in_progress",
        "verification_pending",
        "closed",
    },
    "closed": {"closed", "open"},
}

PROJECT_TEST_PLAN_STATUSES = {
    "draft",
    "ready_for_review",
    "scheduled",
    "in_execution",
    "closed",
    "cancelled",
}
PROJECT_TEST_PLAN_TRANSITIONS = {
    "draft": {"draft", "ready_for_review", "cancelled"},
    "ready_for_review": {"draft", "ready_for_review", "scheduled", "cancelled"},
    "scheduled": {"ready_for_review", "scheduled", "in_execution", "cancelled"},
    "in_execution": {"in_execution", "closed"},
    "closed": {"closed"},
    "cancelled": {"cancelled"},
}
PROJECT_TEST_RUN_TRANSITIONS = {
    "planned": {"planned", "in_progress", "aborted"},
    "in_progress": {"in_progress", "completed", "aborted"},
    "completed": {"completed"},
    "aborted": {"aborted"},
}


def clean_control_actor(actor: Any, reason: Any) -> tuple[str, str]:
    actor_label = safe_excerpt(actor, 120)
    reason_label = safe_excerpt(reason, 1000)
    if len(actor_label) < 2 or len(reason_label) < 4:
        raise ValueError("项目控制动作需要明确操作人和至少 4 个字符的原因")
    return actor_label, reason_label


RECORD_PREVIEW_REASON_CODES = {"verify_selected_field_values"}
RECORD_CAPTURE_REASON_CODES = {
    "capture_minimum_record_evidence",
    "correct_minimum_record_evidence",
}


def clean_record_audit_input(
    actor: Any,
    reason: Any,
    *,
    allowed_reasons: set[str],
) -> tuple[str, str]:
    """Keep record-value operations free of browser-controlled business prose."""

    if not isinstance(actor, str) or not re.fullmatch(
        r"[A-Za-z0-9_.:@-]{2,64}", actor
    ):
        raise ValueError("记录读取操作人必须是 2-64 位本机审计标签")
    if not isinstance(reason, str) or reason not in allowed_reasons:
        raise ValueError("记录读取原因代码无效")
    return actor, reason


def canonical_record_cells(cells: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        (
            {
                **cell,
                "normalized_fields": sorted(cell.get("normalized_fields") or []),
            }
            for cell in cells
        ),
        key=lambda cell: cell["source_field"],
    )


def normalize_duplicate_candidate_value(value: Any) -> str:
    """Normalize already-redacted display values for candidate matching only."""

    if not isinstance(value, str):
        return ""
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return re.sub(r"\s+", " ", normalized).strip()


def record_preview_content_hash(
    *,
    source_id: str,
    source_version_no: int,
    schema_fingerprint: str,
    semantic_mapping_version: int,
    record_ref: str,
    cells: list[dict[str, Any]],
) -> str:
    payload = {
        "source_id": source_id,
        "source_version_no": int(source_version_no),
        "schema_fingerprint": schema_fingerprint,
        "semantic_mapping_version": int(semantic_mapping_version),
        "record_ref": record_ref,
        "cells": canonical_record_cells(cells),
    }
    return hashlib.sha256(json_dump(payload).encode("utf-8")).hexdigest()


def safe_preview_value(value: Any) -> tuple[str, str]:
    """Return a bounded display value and never serialize complex cell objects."""

    if value in (None, "", [], {}):
        return "", "empty"
    truncated = False
    if isinstance(value, bool):
        text = "true" if value else "false"
    elif isinstance(value, (str, int, float)):
        text = str(value)
    elif isinstance(value, list) and all(
        isinstance(item, (str, int, float, bool)) or item is None for item in value
    ):
        visible = value[:5]
        text = " · ".join(str(item) for item in visible if item is not None)
        truncated = len(value) > len(visible)
    else:
        return "复杂值已隐藏", "hidden"
    cleaned = safe_excerpt(text, 2000)
    display = safe_excerpt(cleaned, 160)
    if len(display) < len(cleaned):
        truncated = True
    return display, "truncated" if truncated else "present"


def clean_evidence_links(values: list[Any]) -> list[dict[str, str]]:
    if len(values) > 20:
        raise ValueError("单次最多关联 20 条证据")
    cleaned: list[dict[str, str]] = []
    seen: set[str] = set()
    for raw in values:
        if not isinstance(raw, dict):
            raise ValueError("证据引用格式无效")
        source_url = safe_excerpt(raw.get("source_url"), 2048)
        validate_https_shape(source_url)
        if source_url in seen:
            continue
        label = safe_excerpt(raw.get("label"), 300)
        evidence_status = safe_excerpt(raw.get("evidence_status"), 20)
        if len(label) < 2:
            raise ValueError("证据引用需要至少 2 个字符的标签")
        if evidence_status not in CERTIFICATION_EVIDENCE_STATUSES:
            raise ValueError("证据引用状态无效")
        cleaned.append(
            {
                "source_kind": "https",
                "source_ref": "",
                "source_url": source_url,
                "source_version": "",
                "label": label,
                "evidence_status": evidence_status,
                "note": safe_excerpt(raw.get("note"), 500),
            }
        )
        seen.add(source_url)
    return cleaned


def certification_review_state(value: dict[str, Any]) -> dict[str, Any]:
    """Return only the mutable review state persisted in the current row."""

    return {
        field: value.get(field)
        for field in (
            "candidate_snapshot_hash",
            "status",
            "product",
            "product_models",
            "target_markets",
            "current_gate",
            "evidence_scope",
            "project_owner",
        )
    }


def certification_candidate_context(detail: dict[str, Any]) -> dict[str, Any]:
    """Keep the already-redacted candidate header needed for audit replay."""

    return {
        "candidate": detail["candidate"],
        "coverage": detail["coverage"],
    }


def certification_candidate_tombstone(
    candidate_id: str,
    review: dict[str, Any],
    context: dict[str, Any],
) -> dict[str, Any]:
    candidate = context.get("candidate")
    if not isinstance(candidate, dict):
        candidate = {
            "candidate_id": candidate_id,
            "title": "当前候选投影已不再包含该工作簇",
            "dominant_category": "certification",
            "signal_strength": "low",
            "evidence_status": "candidate_snapshot_unavailable",
            "hit_count": 0,
            "hit_count_30d": 0,
            "latest_hit": None,
            "category_counts": {
                "certification": 0,
                "emc": 0,
                "safety": 0,
                "factory_audit": 0,
                "change": 0,
                "chemical": 0,
            },
            "matched_terms": [],
            "promotion_status": "blocked",
        }
    coverage = context.get("coverage")
    if not isinstance(coverage, dict):
        coverage = {
            "generated_at": review.get("updated_at", ""),
            "status": "stale",
            "meaning": "候选已从当前 intake 投影消失；仅展示已保存的审核历史。",
            "upstream_health": "unavailable",
            "database_mtime": None,
            "message_earliest": None,
            "message_latest": None,
            "document_latest": None,
            "wiki_available": False,
            "known_gaps": ["candidate_missing_from_current_intake"],
            "upstream_write": False,
            "external_write": False,
        }
    else:
        coverage = dict(coverage)
        coverage["status"] = "stale"
        coverage["meaning"] = (
            "候选已从当前 intake 投影消失；仅展示上次保存的脱敏候选快照。"
        )
        gaps = list(coverage.get("known_gaps") or [])
        if "candidate_missing_from_current_intake" not in gaps:
            gaps.append("candidate_missing_from_current_intake")
        coverage["known_gaps"] = gaps
    return {
        "candidate": candidate,
        "candidate_snapshot_hash": review["candidate_snapshot_hash"],
        "coverage": coverage,
    }


NOTIFICATION_TARGET_ID = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
NOTIFICATION_TARGET_CHANNELS = {"local_markdown", "feishu", "email"}


def notification_target_registry(paths: RuntimePaths) -> dict[str, Any]:
    """Return a bounded, non-secret view of the notification target allowlist."""

    raw = load_yaml(paths.root / "configs/compliance-watch/notification-targets.yaml")
    errors: list[str] = []
    schema_version = safe_excerpt(raw.get("schema_version"), 80)
    config_version = raw.get("config_version")
    if schema_version != "compliance-watch-notification-targets/v1":
        errors.append("notification_target_schema_invalid")
    if not isinstance(config_version, int) or isinstance(config_version, bool) or config_version < 1:
        errors.append("notification_target_config_version_invalid")
        config_version = 0
    raw_targets = raw.get("targets")
    if not isinstance(raw_targets, list) or len(raw_targets) > 50:
        errors.append("notification_target_list_invalid")
        raw_targets = []

    targets: list[dict[str, Any]] = []
    seen: set[str] = set()
    delivery_enabled = raw.get("delivery_enabled") is True
    for item in raw_targets:
        if not isinstance(item, dict):
            errors.append("notification_target_entry_invalid")
            continue
        target_id = safe_excerpt(item.get("id"), 64)
        channel = safe_excerpt(item.get("channel"), 32)
        label = safe_excerpt(item.get("label") or target_id, 120)
        if not NOTIFICATION_TARGET_ID.fullmatch(target_id):
            errors.append("notification_target_id_invalid")
            continue
        if target_id in seen:
            errors.append("notification_target_id_duplicate")
            continue
        if channel not in NOTIFICATION_TARGET_CHANNELS:
            errors.append("notification_target_channel_invalid")
            continue
        if len(label) < 2:
            errors.append("notification_target_label_invalid")
            continue
        target = {
            "target_id": target_id,
            "label": label,
            "channel": channel,
            "enabled": item.get("enabled") is True,
        }
        target["target_config_fingerprint"] = hashlib.sha256(
            json_dump(
                {
                    "schema_version": schema_version,
                    "config_version": config_version,
                    "delivery_enabled": delivery_enabled,
                    "target": target,
                }
            ).encode("utf-8")
        ).hexdigest()
        targets.append(target)
        seen.add(target_id)

    return {
        "schema_version": schema_version,
        "config_version": int(config_version),
        "delivery_enabled": delivery_enabled,
        "config_valid": not errors,
        "reason_codes": sorted(set(errors)),
        "targets": targets,
        "external_write": False,
    }


def certification_selection_gate(
    detail: dict[str, Any],
    review: Optional[dict[str, Any]],
    *,
    candidate_available: bool = True,
    project: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    values = review or {}
    missing_fields = [
        field
        for field in CERTIFICATION_SELECTION_FIELDS
        if (
            not values.get(field)
            or (field == "current_gate" and values.get(field) == "unassessed")
        )
    ]
    stale = bool(
        review
        and (
            not candidate_available
            or review.get("candidate_snapshot_hash") != detail["candidate_snapshot_hash"]
        )
    )
    ready = bool(
        review
        and review.get("status") == "ready_for_confirmation"
        and not missing_fields
        and not stale
        and not project
    )
    blockers = [{"code": "technical_signoff_missing", "label": "九个技术签字点尚未完成"}]
    if project:
        blockers.insert(
            0,
            {
                "code": "project_already_established",
                "label": "该候选已建立本机认证项目，不允许重复建档",
            },
        )
    else:
        blockers.insert(
            0,
            {"code": "human_confirmation_required", "label": "试点仍需人工确认"},
        )
    if not values.get("project_owner"):
        blockers.append(
            {"code": "project_owner_missing", "label": "项目责任人尚未确认"}
        )
    if detail["coverage"].get("upstream_health") != "healthy":
        blockers.append(
            {"code": "upstream_health_gate", "label": "上游健康门未通过"}
        )
    if stale:
        blockers.insert(
            0,
            {"code": "candidate_snapshot_stale", "label": "候选证据快照已变化"},
        )
    if not candidate_available:
        blockers.insert(
            0,
            {
                "code": "candidate_missing_from_current_intake",
                "label": "候选已从当前 intake 投影消失，历史仅可回放",
            },
        )
    return {
        "status": certification_review_status(
            review_exists=bool(review),
            ready_for_confirmation=ready,
            stale=stale,
            project_established=bool(project),
        ),
        "ready_for_confirmation": ready,
        "missing_fields": missing_fields,
        "formal_promotion_eligible": False,
        "local_project_establishment_eligible": bool(
            ready and values.get("project_owner")
        ),
        "promotion_blockers": blockers,
    }


class ComplianceWatchService:
    def __init__(self, paths: Optional[RuntimePaths] = None):
        self.paths = paths or RuntimePaths.default()
        self.database = Database(self.paths)
        self.database.initialize()
        self._lark_read_client: Optional[LarkReadClient] = None

    def _lark_reader(self) -> LarkReadClient:
        """Reuse the stateless read client and its validated CLI version."""

        if self._lark_read_client is None:
            self._lark_read_client = LarkReadClient()
        return self._lark_read_client

    def list_candidates(
        self,
        *,
        approval_state: Optional[str] = None,
        official_status: Optional[str] = None,
        query: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        conditions: list[str] = []
        parameters: list[Any] = []
        if approval_state:
            conditions.append("approval_state=?")
            parameters.append(approval_state)
        if official_status:
            conditions.append("official_status=?")
            parameters.append(official_status)
        if query:
            conditions.append("(source_name LIKE ? OR domain LIKE ? OR canonical_url LIKE ?)")
            value = f"%{query}%"
            parameters.extend((value, value, value))
        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        total = self.database.scalar(f"SELECT COUNT(*) FROM source_candidates{where}", parameters)
        rows = self.database.query(
            f"""
            SELECT * FROM source_candidates{where}
            ORDER BY CASE official_status WHEN 'official' THEN 0 WHEN 'institutional' THEN 1 ELSE 2 END,
                     confidence DESC,historical_reference_count DESC,last_seen_at DESC
            LIMIT ? OFFSET ?
            """,
            (*parameters, limit, offset),
        )
        return {
            "items": [decode_fields(row) for row in rows],
            "total": int(total or 0),
            "limit": limit,
            "offset": offset,
            "generated_at": now_iso(),
        }

    def search_knowledge(
        self,
        query: str,
        limit: int = 20,
        match_mode: str = "phrase",
    ) -> dict[str, Any]:
        cleaned = safe_excerpt(query, 120).strip()
        if len(cleaned) < 2:
            raise ValueError("检索词至少需要 2 个字符")
        if match_mode not in {"phrase", "any"}:
            raise ValueError("检索匹配方式无效")
        return search_knowledge_federation(self.paths, cleaned, limit, match_mode)

    def _structured_source_readiness(self) -> dict[str, int]:
        summary = self.database.one(
            """
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN field_snapshot_status='api_verified' THEN 1 ELSE 0 END)
                       AS api_verified,
                   COUNT(DISTINCT source_archetype) AS archetypes
            FROM structured_source_registry
            """
        ) or {}
        return {
            "total": int(summary.get("total") or 0),
            "api_verified": int(summary.get("api_verified") or 0),
            "mapping_versions": int(
                self.database.scalar("SELECT COUNT(*) FROM structured_source_versions") or 0
            ),
            "archetypes": int(summary.get("archetypes") or 0),
        }

    def _certification_live_connector_health(self) -> dict[str, Any]:
        checked_at = now_iso()
        try:
            health = WorkManagementConnector(self.paths).health()
        except (OSError, sqlite3.DatabaseError):
            return {
                "connector_id": "work_management",
                "status": "unavailable",
                "coverage_status": "missing",
                "observed_upstream_status": "unavailable",
                "checked_at": checked_at,
            }
        return {
            "connector_id": health.connector_id,
            "status": health.status,
            "coverage_status": health.coverage_status,
            "observed_upstream_status": safe_excerpt(
                health.detail.get("upstream_status"), 40
            )
            or "unknown",
            "checked_at": checked_at,
        }

    def _certification_review_rows_for_candidates(
        self,
        candidate_ids: set[str],
        *,
        include_context: bool = False,
    ) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        ordered_ids = sorted(candidate_ids)
        for start in range(0, len(ordered_ids), 500):
            batch = ordered_ids[start : start + 500]
            placeholders = ",".join("?" for _ in batch)
            context_column = (
                ",version.payload_json AS current_payload_json"
                if include_context
                else ""
            )
            context_join = (
                """
                LEFT JOIN certification_intake_review_versions AS version
                  ON version.candidate_id=review.candidate_id
                 AND version.version_no=review.current_version
                """
                if include_context
                else ""
            )
            rows.extend(
                self.database.query(
                    f"""
                    SELECT review.candidate_id,review.candidate_snapshot_hash,
                           review.status,review.current_version,review.updated_at,
                           project.project_id{context_column}
                    FROM certification_intake_reviews AS review
                    LEFT JOIN certification_projects AS project
                      ON project.source_candidate_id=review.candidate_id
                    {context_join}
                    WHERE review.candidate_id IN ({placeholders})
                    """,
                    tuple(batch),
                )
            )
        return rows

    def _certification_missing_stale_review_metadata(
        self,
        current_ids: set[str],
        *,
        query: Optional[str],
        category: Optional[str],
        signal_strength: Optional[str],
    ) -> list[dict[str, Any]]:
        # Keep the list scan compact: extract only fields needed for filtering
        # and load the full redacted review context for the visible page later.
        rows = self.database.query(
            """
            SELECT review.candidate_id,review.updated_at,project.project_id,
                   json_extract(
                       version.payload_json,
                       '$._candidate_context.candidate.title'
                   ) AS candidate_title,
                   json_extract(
                       version.payload_json,
                       '$._candidate_context.candidate.signal_strength'
                   ) AS candidate_signal_strength,
                   json_extract(
                       version.payload_json,
                       '$._candidate_context.candidate.category_counts'
                   ) AS category_counts_json,
                   json_extract(
                       version.payload_json,
                       '$._candidate_context.candidate.matched_terms'
                   ) AS matched_terms_json
            FROM certification_intake_reviews AS review
            LEFT JOIN certification_intake_review_versions AS version
              ON version.candidate_id=review.candidate_id
             AND version.version_no=review.current_version
            LEFT JOIN certification_projects AS project
              ON project.source_candidate_id=review.candidate_id
            """
        )
        cleaned_query = safe_excerpt(query, 120).casefold() if query else ""
        filtered = []
        for row in rows:
            if row["candidate_id"] in current_ids or row.get("project_id"):
                continue
            title = safe_excerpt(row.get("candidate_title"), 240)
            matched_terms = json_load(row.get("matched_terms_json"), [])
            category_counts = json_load(row.get("category_counts_json"), {})
            if cleaned_query and (
                cleaned_query not in title.casefold()
                and not any(
                    cleaned_query in safe_excerpt(term, 120).casefold()
                    for term in matched_terms
                    if isinstance(term, str)
                )
            ):
                continue
            if category and (
                not isinstance(category_counts, dict)
                or int(category_counts.get(category) or 0) <= 0
            ):
                continue
            if signal_strength and row.get("candidate_signal_strength") != signal_strength:
                continue
            filtered.append(row)
        return sorted(
            filtered,
            key=lambda row: (row.get("updated_at") or "", row["candidate_id"]),
            reverse=True,
        )

    def certification_intake(
        self,
        *,
        query: Optional[str] = None,
        category: Optional[str] = None,
        signal_strength: Optional[str] = None,
        document_coverage: Optional[str] = None,
        review_status: Optional[CertificationReviewStatus] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        projection = prepare_intake_projection(self.paths)
        current_ids = {row["candidate_id"] for row in projection[1]}
        review_rows = self._certification_review_rows_for_candidates(
            current_ids,
        )
        review_progress = {
            row["candidate_id"]: {
                "saved_status": row["status"],
                "version": int(row["current_version"]),
                "updated_at": row["updated_at"],
                "project_id": row.get("project_id"),
                "candidate_snapshot_hash": row["candidate_snapshot_hash"],
            }
            for row in review_rows
        }
        result = list_certification_intake(
            self.paths,
            query=query,
            category=category,
            signal_strength=signal_strength,
            document_coverage=document_coverage,
            review_status=review_status,
            limit=limit,
            offset=offset,
            source_registry=self._structured_source_readiness(),
            review_progress=review_progress,
            projection=projection,
        )
        if review_status in {None, "stale"} and not document_coverage:
            missing_metadata = self._certification_missing_stale_review_metadata(
                current_ids,
                query=query,
                category=category,
                signal_strength=signal_strength,
            )
            current_total = result["total"]
            remaining = max(0, limit - len(result["items"]))
            historical_offset = max(0, offset - current_total)
            selected_metadata = missing_metadata[
                historical_offset : historical_offset + remaining
            ]
            if selected_metadata:
                missing_rows = self._certification_review_rows_for_candidates(
                    {row["candidate_id"] for row in selected_metadata},
                    include_context=True,
                )
                missing_rows_by_id = {
                    row["candidate_id"]: row for row in missing_rows
                }
                ordered_missing_rows = [
                    missing_rows_by_id[row["candidate_id"]]
                    for row in selected_metadata
                    if row["candidate_id"] in missing_rows_by_id
                ]
                missing_progress = {
                    row["candidate_id"]: {
                        "saved_status": row["status"],
                        "version": int(row["current_version"]),
                        "updated_at": row["updated_at"],
                        "project_id": row.get("project_id"),
                        "candidate_snapshot_hash": row[
                            "candidate_snapshot_hash"
                        ],
                    }
                    for row in ordered_missing_rows
                }
                historical_candidates = []
                for row in ordered_missing_rows:
                    current_payload = json_load(
                        row.get("current_payload_json"),
                        {},
                    )
                    context = (
                        current_payload.get("_candidate_context", {})
                        if isinstance(current_payload, dict)
                        else {}
                    )
                    tombstone = certification_candidate_tombstone(
                        row["candidate_id"],
                        row,
                        context if isinstance(context, dict) else {},
                    )
                    historical_candidates.append(tombstone["candidate"])
                historical_result = list_certification_intake(
                    self.paths,
                    query=query,
                    category=category,
                    signal_strength=signal_strength,
                    review_status="stale",
                    limit=remaining,
                    offset=0,
                    review_progress=missing_progress,
                    historical_candidates=historical_candidates,
                    projection=(projection[0], []),
                )
                result["items"].extend(historical_result["items"])
            result["total"] = current_total + len(missing_metadata)
        result["summary"]["formal_projects"] = int(
            self.database.scalar("SELECT COUNT(*) FROM certification_projects") or 0
        )
        result["coverage"]["live_connector"] = (
            self._certification_live_connector_health()
        )
        return result

    def certification_intake_candidate(self, candidate_id: str) -> dict[str, Any]:
        result = certification_intake_detail(
            self.paths,
            candidate_id,
            source_registry=self._structured_source_readiness(),
        )
        result["coverage"]["live_connector"] = (
            self._certification_live_connector_health()
        )
        return result

    def certification_intake_review(self, candidate_id: str) -> dict[str, Any]:
        row = self.database.one(
            """
            SELECT review.*,version.reason,version.payload_json AS current_payload_json
            FROM certification_intake_reviews AS review
            LEFT JOIN certification_intake_review_versions AS version
              ON version.candidate_id=review.candidate_id
             AND version.version_no=review.current_version
            WHERE review.candidate_id=?
            """,
            (candidate_id,),
        )
        review = decode_certification_review(row) if row else None
        project = self.database.one(
            """
            SELECT project_id,source_review_version,candidate_snapshot_hash,status
            FROM certification_projects WHERE source_candidate_id=?
            """,
            (candidate_id,),
        )
        candidate_available = True
        try:
            detail = self.certification_intake_candidate(candidate_id)
        except KeyError:
            if not review or not row:
                raise
            candidate_available = False
            current_payload = json_load(row.get("current_payload_json"), {})
            context = (
                current_payload.get("_candidate_context", {})
                if isinstance(current_payload, dict)
                else {}
            )
            detail = certification_candidate_tombstone(
                candidate_id,
                review,
                context if isinstance(context, dict) else {},
            )
            detail["coverage"]["live_connector"] = (
                self._certification_live_connector_health()
            )
        versions = self.database.query(
            """
            SELECT version_id,version_no,payload_json,changed_by,reason,created_at
            FROM certification_intake_review_versions
            WHERE candidate_id=? ORDER BY version_no DESC
            """,
            (candidate_id,),
        )
        return {
            "candidate": detail["candidate"],
            "candidate_snapshot_hash": detail["candidate_snapshot_hash"],
            "coverage": detail["coverage"],
            "review": review,
            "versions": [
                self._certification_review_version_response(version)
                for version in versions
            ],
            "selection_gate": certification_selection_gate(
                detail,
                review,
                candidate_available=candidate_available,
                project=project,
            ),
            "boundary": {
                "upstream_write": False,
                "external_write": False,
                "formal_project_created": bool(project),
                "project_id": project["project_id"] if project else None,
            },
        }

    @staticmethod
    def _certification_review_version_response(version: dict[str, Any]) -> dict[str, Any]:
        payload = json_load(version["payload_json"], {})
        if not isinstance(payload, dict):
            payload = {}
        payload.pop("_candidate_context", None)
        return {
            **{key: value for key, value in version.items() if key != "payload_json"},
            "payload": payload,
        }

    def save_certification_intake_review(
        self,
        candidate_id: str,
        *,
        candidate_snapshot_hash: str,
        status: str,
        product: str,
        product_models: list[Any],
        target_markets: list[Any],
        current_gate: str,
        evidence_scope: str,
        project_owner: str,
        reviewer: str,
        reason: str,
        expected_version: Optional[int] = None,
        reviewed_previous_snapshot_hash: Optional[str] = None,
    ) -> dict[str, Any]:
        if self.database.scalar(
            "SELECT 1 FROM certification_projects WHERE source_candidate_id=?",
            (candidate_id,),
        ):
            raise ValueError("该候选已经建立认证项目，试点草稿不再允许修改")
        detail = self.certification_intake_candidate(candidate_id)
        if candidate_snapshot_hash != detail["candidate_snapshot_hash"]:
            raise ValueError("候选证据快照已变化，请重新审阅后再保存")
        if status not in CERTIFICATION_REVIEW_STATUSES:
            raise ValueError("试点确认草稿状态无效")
        if current_gate not in CERTIFICATION_REVIEW_GATES:
            raise ValueError("当前 Gate 无效")
        payload = {
            "candidate_snapshot_hash": candidate_snapshot_hash,
            "status": status,
            "product": safe_excerpt(product, 240),
            "product_models": clean_string_list(product_models),
            "target_markets": clean_string_list(target_markets),
            "current_gate": current_gate,
            "evidence_scope": safe_excerpt(evidence_scope, 2000),
            "project_owner": safe_excerpt(project_owner, 160),
        }
        reviewer = safe_excerpt(reviewer, 120)
        reason = safe_excerpt(reason, 1000)
        if len(reviewer) < 2 or len(reason) < 4:
            raise ValueError("保存需要明确的审核人和至少 4 个字符的原因")
        readiness = certification_selection_gate(detail, payload)
        if status == "ready_for_confirmation" and readiness["missing_fields"]:
            raise ValueError(
                "标记待确认前仍缺：" + ", ".join(readiness["missing_fields"])
            )

        timestamp = now_iso()
        no_change = False
        with self.database.transaction() as connection:
            if connection.execute(
                "SELECT 1 FROM certification_projects WHERE source_candidate_id=?",
                (candidate_id,),
            ).fetchone():
                raise ValueError("该候选已经建立认证项目，试点草稿不再允许修改")
            existing_row = connection.execute(
                "SELECT * FROM certification_intake_reviews WHERE candidate_id=?",
                (candidate_id,),
            ).fetchone()
            existing = dict(existing_row) if existing_row else None
            current_payload: dict[str, Any] = {}
            if existing:
                current_payload = certification_review_state(
                    decode_certification_review(existing)
                )
                if current_payload == payload:
                    no_change = True
                elif expected_version != int(existing["current_version"]):
                    raise ValueError("试点确认草稿版本已变化，请刷新后再保存")
                else:
                    previous_snapshot_hash = existing["candidate_snapshot_hash"]
                    if previous_snapshot_hash != candidate_snapshot_hash:
                        if reviewed_previous_snapshot_hash != previous_snapshot_hash:
                            raise ValueError(
                                "已保存草稿绑定的候选证据已变化，"
                                "请显式确认已重新核对后再保存"
                            )
                    elif reviewed_previous_snapshot_hash:
                        raise ValueError("无需提交过期快照复核标记")
            elif expected_version is not None or reviewed_previous_snapshot_hash:
                raise ValueError("尚无草稿，不能提交历史版本或过期快照标记")

            if not no_change:
                version_no = int(existing["current_version"]) + 1 if existing else 1
                created_at = existing["created_at"] if existing else timestamp
                connection.execute(
                    """
                    INSERT INTO certification_intake_reviews(
                        candidate_id,candidate_snapshot_hash,status,product,product_models_json,target_markets_json,
                        current_gate,evidence_scope,project_owner,reviewer,current_version,
                        created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(candidate_id) DO UPDATE SET
                        candidate_snapshot_hash=excluded.candidate_snapshot_hash,
                        status=excluded.status,
                        product=excluded.product,
                        product_models_json=excluded.product_models_json,
                        target_markets_json=excluded.target_markets_json,
                        current_gate=excluded.current_gate,
                        evidence_scope=excluded.evidence_scope,
                        project_owner=excluded.project_owner,
                        reviewer=excluded.reviewer,
                        current_version=excluded.current_version,
                        updated_at=excluded.updated_at
                    """,
                    (
                        candidate_id,
                        payload["candidate_snapshot_hash"],
                        payload["status"],
                        payload["product"],
                        json_dump(payload["product_models"]),
                        json_dump(payload["target_markets"]),
                        payload["current_gate"],
                        payload["evidence_scope"],
                        payload["project_owner"],
                        reviewer,
                        version_no,
                        created_at,
                        timestamp,
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO certification_intake_review_versions(
                        version_id,candidate_id,version_no,payload_json,changed_by,reason,created_at
                    ) VALUES(?,?,?,?,?,?,?)
                    """,
                    (
                        stable_id("cwintakev", candidate_id, version_no, json_dump(payload)),
                        candidate_id,
                        version_no,
                        json_dump(
                            {
                                **payload,
                                "_candidate_context": certification_candidate_context(detail),
                            }
                        ),
                        reviewer,
                        reason,
                        timestamp,
                    ),
                )
                self.database.audit(
                    stable_id(
                        "cwaudit",
                        "certification_intake_review",
                        candidate_id,
                        version_no,
                    ),
                    "certification_intake_review_saved",
                    reviewer,
                    "certification_intake_review",
                    candidate_id,
                    current_payload,
                    payload,
                    {
                        "upstream_write": False,
                        "external_write": False,
                        "formal_project_created": False,
                        "candidate_snapshot_rebound": bool(
                            existing
                            and existing["candidate_snapshot_hash"]
                            != candidate_snapshot_hash
                        ),
                        "previous_candidate_snapshot_hash": (
                            existing["candidate_snapshot_hash"]
                            if existing
                            and existing["candidate_snapshot_hash"]
                            != candidate_snapshot_hash
                            else ""
                        ),
                        "candidate_snapshot_hash": candidate_snapshot_hash,
                    },
                    connection=connection,
                )
        return self.certification_intake_review(candidate_id)

    @staticmethod
    def _active_project_row(connection: Any, project_id: str) -> dict[str, Any]:
        row = connection.execute(
            "SELECT * FROM certification_projects WHERE project_id=?", (project_id,)
        ).fetchone()
        if not row:
            raise KeyError("certification_project_not_found")
        project = dict(row)
        if project["status"] != "active":
            raise ValueError("只有 active 项目允许执行控制动作")
        return project

    def _upsert_project_evidence_links(
        self,
        connection: Any,
        *,
        project_id: str,
        object_type: str,
        object_key: str,
        evidence_refs: list[dict[str, str]],
        actor: str,
        reason: str,
        timestamp: str,
    ) -> None:
        for item in evidence_refs:
            identity_value = (
                item["source_url"]
                if item["source_kind"] == "https"
                else item["source_ref"]
            )
            evidence_link_id = stable_id(
                "cwevidence",
                project_id,
                object_type,
                object_key,
                item["source_kind"],
                identity_value,
            )
            conflict_target = (
                "(project_id,object_type,object_key,source_url) "
                "WHERE source_kind='https'"
                if item["source_kind"] == "https"
                else "(project_id,object_type,object_key,source_kind,source_ref) "
                "WHERE source_kind IN ('knowledge','structured_source')"
            )
            connection.execute(
                f"""
                INSERT INTO certification_project_evidence_links(
                    evidence_link_id,project_id,object_type,object_key,source_kind,
                    source_ref,source_url,source_version,label,evidence_status,note,
                    added_by,reason,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT {conflict_target} DO UPDATE SET
                    source_url=excluded.source_url,
                    source_version=excluded.source_version,
                    label=excluded.label,
                    evidence_status=excluded.evidence_status,
                    note=excluded.note,
                    added_by=excluded.added_by,
                    reason=excluded.reason,
                    updated_at=excluded.updated_at
                """,
                (
                    evidence_link_id,
                    project_id,
                    object_type,
                    object_key,
                    item["source_kind"],
                    item["source_ref"],
                    item["source_url"],
                    item["source_version"],
                    item["label"],
                    item["evidence_status"],
                    item["note"],
                    actor,
                    reason,
                    timestamp,
                    timestamp,
                ),
            )

    @staticmethod
    def _project_evidence_row(
        connection: Any,
        *,
        project_id: str,
        object_type: str,
        object_key: str,
        evidence_ref: dict[str, str],
    ) -> Any:
        if evidence_ref["source_kind"] == "https":
            return connection.execute(
                """
                SELECT * FROM certification_project_evidence_links
                WHERE project_id=? AND object_type=? AND object_key=?
                  AND source_kind='https' AND source_url=?
                """,
                (project_id, object_type, object_key, evidence_ref["source_url"]),
            ).fetchone()
        return connection.execute(
            """
            SELECT * FROM certification_project_evidence_links
            WHERE project_id=? AND object_type=? AND object_key=?
              AND source_kind=? AND source_ref=?
            """,
            (
                project_id,
                object_type,
                object_key,
                evidence_ref["source_kind"],
                evidence_ref["source_ref"],
            ),
        ).fetchone()

    @staticmethod
    def _evidence_snapshot_key(item: Any) -> tuple[str, ...]:
        return tuple(
            str(item[key] or "")
            for key in (
                "source_kind",
                "source_ref",
                "source_url",
                "source_version",
                "label",
                "evidence_status",
                "note",
            )
        )

    def _resolve_project_evidence_refs(
        self, values: list[Any], *, allow_internal: bool = False
    ) -> list[dict[str, str]]:
        if len(values) > 20:
            raise ValueError("单次最多关联 20 条证据")
        source_kinds = {
            safe_excerpt(value.get("source_kind") or "https", 40)
            for value in values
            if isinstance(value, dict)
        }
        if not allow_internal and source_kinds - {"https"}:
            raise ValueError(
                "Gate、签字和风险控制只接受对象级 HTTPS 证据；"
                "知识与结构化来源当前只能加入项目范围线索池"
            )
        knowledge_refs = [
            safe_excerpt(value.get("source_ref"), 64)
            for value in values
            if isinstance(value, dict)
            and safe_excerpt(value.get("source_kind") or "https", 40) == "knowledge"
        ]
        resolved_knowledge = (
            resolve_knowledge_references(self.paths, knowledge_refs)
            if knowledge_refs
            else {}
        )
        resolved: list[dict[str, str]] = []
        seen: set[tuple[str, str]] = set()
        for raw in values:
            if not isinstance(raw, dict):
                raise ValueError("证据引用格式无效")
            source_kind = safe_excerpt(raw.get("source_kind") or "https", 40)
            if source_kind == "https":
                item = clean_evidence_links([raw])[0]
            elif source_kind == "knowledge":
                source_ref = safe_excerpt(raw.get("source_ref"), 64)
                item = dict(resolved_knowledge[source_ref])
                item.update(
                    evidence_status=safe_excerpt(raw.get("evidence_status"), 20),
                    note=safe_excerpt(raw.get("note"), 500),
                )
            elif source_kind == "structured_source":
                source_ref = safe_excerpt(raw.get("source_ref"), 64)
                row = self.database.one(
                    """
                    SELECT version.version_id,version.version_no,version.source_revision,
                           version.source_locator_json,registry.display_name
                    FROM structured_source_versions AS version
                    JOIN structured_source_registry AS registry
                      ON registry.source_id=version.source_id
                    WHERE version.version_id=?
                    """,
                    (source_ref,),
                )
                if not row:
                    raise KeyError("structured_source_ref_not_found")
                source_locator = json_load(row["source_locator_json"], {})
                source_url = safe_excerpt(source_locator.get("url"), 2048)
                validate_https_shape(source_url)
                item = {
                    "source_kind": "structured_source",
                    "source_ref": row["version_id"],
                    "source_url": source_url,
                    "source_version": safe_excerpt(
                        row["source_revision"] or f"mapping-v{row['version_no']}", 120
                    ),
                    "label": safe_excerpt(row["display_name"], 300),
                    "evidence_status": safe_excerpt(raw.get("evidence_status"), 20),
                    "note": safe_excerpt(raw.get("note"), 500),
                }
            else:
                raise ValueError("证据来源类型无效")
            if item["evidence_status"] not in CERTIFICATION_EVIDENCE_STATUSES:
                raise ValueError("证据引用状态无效")
            identity = (
                item["source_kind"],
                item["source_url"]
                if item["source_kind"] == "https"
                else item["source_ref"],
            )
            if identity not in seen:
                resolved.append(item)
                seen.add(identity)
        return resolved

    @staticmethod
    def _assert_expected_updated_at(
        row: dict[str, Any], expected_updated_at: str
    ) -> None:
        if row["updated_at"] != expected_updated_at:
            raise ValueError("项目控制状态已变化，请刷新后再提交")

    def list_certification_projects(
        self, *, limit: int = 100, offset: int = 0
    ) -> dict[str, Any]:
        rows = self.database.query(
            """
            SELECT project.*,
                   (SELECT COUNT(*) FROM certification_project_gates gate
                    WHERE gate.project_id=project.project_id
                      AND gate.decision_status='approved') AS approved_gate_count,
                   (SELECT COUNT(*) FROM certification_project_signoffs signoff
                    WHERE signoff.project_id=project.project_id
                      AND signoff.status='signed') AS completed_signoff_count,
                   (SELECT COUNT(*) FROM certification_project_risks risk
                    WHERE risk.project_id=project.project_id
                      AND risk.status!='closed') AS open_risk_count,
                   (SELECT COUNT(*) FROM certification_project_work_items work_item
                    WHERE work_item.project_id=project.project_id
                      AND work_item.status NOT IN ('completed','cancelled'))
                      AS open_work_item_count,
                   (SELECT COUNT(*) FROM certification_project_nonconformities ncr
                    WHERE ncr.project_id=project.project_id
                      AND ncr.status!='closed') AS open_nonconformity_count,
                   (SELECT work_item.title
                    FROM certification_project_work_items work_item
                    WHERE work_item.project_id=project.project_id
                      AND work_item.status NOT IN ('completed','cancelled')
                    ORDER BY CASE work_item.status
                               WHEN 'blocked' THEN 0
                               WHEN 'in_progress' THEN 1
                               WHEN 'ready_for_review' THEN 2
                               ELSE 3 END,
                             work_item.sequence_no,
                             CASE WHEN work_item.due_date='' THEN 1 ELSE 0 END,
                             work_item.due_date,work_item.work_item_id
                    LIMIT 1) AS next_action_title
            FROM certification_projects project
            ORDER BY project.updated_at DESC,project.project_id
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        )
        total = int(
            self.database.scalar("SELECT COUNT(*) FROM certification_projects") or 0
        )
        summary = self.database.one(
            """
            SELECT
                (SELECT COUNT(*) FROM certification_project_gates
                 WHERE decision_status='approved') AS approved_gates,
                (SELECT COUNT(*) FROM certification_project_gates
                 WHERE decision_status='pending') AS pending_gates,
                (SELECT COUNT(*) FROM certification_project_signoffs
                 WHERE status='signed') AS completed_signoffs,
                (SELECT COUNT(*) FROM certification_project_signoffs
                 WHERE status!='signed') AS pending_signoffs,
                (SELECT COUNT(*) FROM certification_project_risks
                 WHERE status!='closed') AS open_risks,
                (SELECT COUNT(*) FROM certification_project_work_items
                 WHERE status NOT IN ('completed','cancelled')) AS open_work_items,
                (SELECT COUNT(*) FROM certification_project_work_items
                 WHERE status='blocked') AS blocked_work_items
                ,(SELECT COUNT(*) FROM certification_project_nonconformities
                  WHERE status!='closed') AS open_nonconformities
            """
        ) or {}
        return {
            "items": [decode_certification_project(row) for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
            "summary": {
                "approved_gates": int(summary.get("approved_gates") or 0),
                "pending_gates": int(summary.get("pending_gates") or 0),
                "completed_signoffs": int(summary.get("completed_signoffs") or 0),
                "pending_signoffs": int(summary.get("pending_signoffs") or 0),
                "open_risks": int(summary.get("open_risks") or 0),
                "open_work_items": int(summary.get("open_work_items") or 0),
                "blocked_work_items": int(summary.get("blocked_work_items") or 0),
                "open_nonconformities": int(
                    summary.get("open_nonconformities") or 0
                ),
            },
            "generated_at": now_iso(),
            "boundary": {
                "upstream_write": False,
                "external_write": False,
                "automatic_gate_approval": False,
                "automatic_technical_signoff": False,
            },
        }

    def _project_record_evidence(
        self, project_id: str, *, project_active: bool
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        rows = self.database.query(
            """
            SELECT snapshot.snapshot_id,snapshot.source_id,snapshot.source_version_no,
                   snapshot.semantic_mapping_version,snapshot.record_ref,
                   snapshot.evidence_status,snapshot.cells_json,snapshot.created_at,
                   registry.display_name AS source_display_name,
                   registry.source_kind,
                   successor.snapshot_id AS superseded_by_snapshot_id,
                   review.review_id,review.disposition AS review_disposition,
                   review.scope_note AS review_scope_note,
                   review.reviewed_by AS review_reviewed_by,
                   review.reason AS review_reason,
                   review.current_version AS review_current_version,
                   review.created_at AS review_created_at,
                   review.updated_at AS review_updated_at
            FROM structured_source_record_evidence_snapshots AS snapshot
            JOIN structured_source_registry AS registry
              ON registry.source_id=snapshot.source_id
            LEFT JOIN structured_source_record_evidence_snapshots AS successor
              ON successor.supersedes_snapshot_id=snapshot.snapshot_id
            LEFT JOIN certification_project_record_evidence_reviews AS review
              ON review.project_id=? AND review.snapshot_id=snapshot.snapshot_id
            WHERE successor.snapshot_id IS NULL OR review.review_id IS NOT NULL
            ORDER BY CASE WHEN successor.snapshot_id IS NULL THEN 0 ELSE 1 END,
                     snapshot.created_at DESC,snapshot.snapshot_id DESC
            LIMIT 101
            """,
            (project_id,),
        )
        truncated = len(rows) > 100
        rows = rows[:100]
        versions = self.database.query(
            """
            SELECT version_id,review_id,project_id,snapshot_id,version_no,
                   disposition,scope_note,reviewed_by,reason,created_at
            FROM certification_project_record_evidence_review_versions
            WHERE project_id=?
            ORDER BY snapshot_id,version_no
            """,
            (project_id,),
        )
        versions_by_snapshot: dict[str, list[dict[str, Any]]] = {}
        for version in versions:
            versions_by_snapshot.setdefault(version["snapshot_id"], []).append(version)

        items: list[dict[str, Any]] = []
        counts = {"pending": 0, "adopted": 0, "rejected": 0, "superseded": 0}
        for row in rows:
            is_current = not bool(row["superseded_by_snapshot_id"])
            if not is_current:
                decision_state = "superseded"
            else:
                decision_state = row["review_disposition"] or "pending"
            counts[decision_state] += 1
            review = (
                {
                    "review_id": row["review_id"],
                    "project_id": project_id,
                    "snapshot_id": row["snapshot_id"],
                    "disposition": row["review_disposition"],
                    "scope_note": row["review_scope_note"],
                    "reviewed_by": row["review_reviewed_by"],
                    "reason": row["review_reason"],
                    "current_version": int(row["review_current_version"]),
                    "created_at": row["review_created_at"],
                    "updated_at": row["review_updated_at"],
                }
                if row["review_id"]
                else None
            )
            items.append(
                {
                    "snapshot_id": row["snapshot_id"],
                    "source_id": row["source_id"],
                    "source_display_name": row["source_display_name"],
                    "source_kind": row["source_kind"],
                    "source_version_no": int(row["source_version_no"]),
                    "semantic_mapping_version": int(
                        row["semantic_mapping_version"]
                    ),
                    "record_ref": row["record_ref"],
                    "evidence_status": row["evidence_status"],
                    "cells": json_load(row["cells_json"], []),
                    "created_at": row["created_at"],
                    "superseded_by_snapshot_id": row["superseded_by_snapshot_id"],
                    "is_current": is_current,
                    "eligible_for_review": bool(project_active and is_current),
                    "decision_state": decision_state,
                    "review": review,
                    "review_versions": versions_by_snapshot.get(
                        row["snapshot_id"], []
                    ),
                }
            )
        return items, {"total": len(items), **counts, "truncated": truncated}

    @staticmethod
    def _project_record_evidence_audit_snapshot(
        review: Optional[dict[str, Any]],
    ) -> dict[str, Any]:
        if not review:
            return {}
        return {
            "review_id": review["review_id"],
            "snapshot_id": review["snapshot_id"],
            "disposition": review["disposition"],
            "current_version": int(review["current_version"]),
            "scope_note_hash": hashlib.sha256(
                review["scope_note"].encode("utf-8")
            ).hexdigest(),
            "reason_hash": hashlib.sha256(
                review["reason"].encode("utf-8")
            ).hexdigest(),
            "updated_at": review["updated_at"],
        }

    @staticmethod
    def _duplicate_resolution_audit_snapshot(
        resolution: Optional[dict[str, Any]],
    ) -> dict[str, Any]:
        if not resolution:
            return {}
        return {
            "resolution_id": resolution["resolution_id"],
            "pair_id": resolution["pair_id"],
            "pair_fingerprint": resolution["pair_fingerprint"],
            "decision": resolution["decision"],
            "preferred_snapshot_id": resolution["preferred_snapshot_id"],
            "current_version": int(resolution["current_version"]),
            "decision_note_hash": hashlib.sha256(
                resolution["decision_note"].encode("utf-8")
            ).hexdigest(),
            "reason_hash": hashlib.sha256(
                resolution["reason"].encode("utf-8")
            ).hexdigest(),
            "updated_at": resolution["updated_at"],
        }

    def _project_record_duplicate_candidates_from_connection(
        self,
        connection: Any,
        project_id: str,
        *,
        limit: Optional[int] = 100,
    ) -> dict[str, Any]:
        rows = connection.execute(
            """
            SELECT snapshot.snapshot_id,snapshot.source_id,
                   snapshot.source_version_no,snapshot.semantic_mapping_version,
                   snapshot.evidence_status,snapshot.cells_json,
                   snapshot.content_hash,snapshot.created_at,
                   registry.display_name AS source_display_name,
                   registry.source_kind,
                   review.current_version AS project_review_version,
                   review.updated_at AS project_review_updated_at
            FROM certification_project_record_evidence_reviews AS review
            JOIN structured_source_record_evidence_snapshots AS snapshot
              ON snapshot.snapshot_id=review.snapshot_id
            JOIN structured_source_registry AS registry
              ON registry.source_id=snapshot.source_id
            LEFT JOIN structured_source_record_evidence_snapshots AS successor
              ON successor.supersedes_snapshot_id=snapshot.snapshot_id
            WHERE review.project_id=?
              AND review.disposition='adopted'
              AND successor.snapshot_id IS NULL
            ORDER BY snapshot.created_at,snapshot.snapshot_id
            LIMIT 101
            """,
            (project_id,),
        ).fetchall()
        snapshot_truncated = len(rows) > 100
        rows = rows[:100]
        snapshots: dict[str, dict[str, Any]] = {}
        value_index: dict[tuple[str, str], set[str]] = {}
        for raw_row in rows:
            row = dict(raw_row)
            cells = json_load(row.pop("cells_json"), [])
            snapshot = {**row, "cells": cells}
            snapshots[row["snapshot_id"]] = snapshot
            seen_keys: set[tuple[str, str]] = set()
            for cell in cells:
                if not isinstance(cell, dict) or cell.get("value_state") not in {
                    "present",
                    "truncated",
                }:
                    continue
                normalized_value = normalize_duplicate_candidate_value(
                    cell.get("display_value")
                )
                if len(normalized_value) < 3:
                    continue
                for raw_field in cell.get("normalized_fields") or []:
                    normalized_field = safe_excerpt(raw_field, 120)
                    if not normalized_field:
                        continue
                    key = (normalized_field, normalized_value)
                    if key in seen_keys:
                        continue
                    seen_keys.add(key)
                    value_index.setdefault(key, set()).add(row["snapshot_id"])

        matches: dict[tuple[str, str], set[str]] = {}
        for (normalized_field, _), snapshot_ids in value_index.items():
            for first_id, second_id in combinations(sorted(snapshot_ids), 2):
                if snapshots[first_id]["source_id"] == snapshots[second_id]["source_id"]:
                    continue
                pair_key = tuple(sorted((first_id, second_id)))
                matches.setdefault(pair_key, set()).add(normalized_field)

        candidate_items: list[dict[str, Any]] = []
        for pair_key, shared_fields in matches.items():
            ordered = sorted(
                (snapshots[pair_key[0]], snapshots[pair_key[1]]),
                key=lambda item: (item["created_at"], item["snapshot_id"]),
            )
            left, right = ordered
            pair_id = stable_id("cwduppair", project_id, *pair_key)
            pair_fingerprint = hashlib.sha256(
                json_dump(
                    {
                        "project_id": project_id,
                        "pair_id": pair_id,
                        "snapshots": [
                            {
                                "snapshot_id": item["snapshot_id"],
                                "content_hash": item["content_hash"],
                                "project_review_version": int(
                                    item["project_review_version"]
                                ),
                            }
                            for item in ordered
                        ],
                        "shared_fields": sorted(shared_fields),
                    }
                ).encode("utf-8")
            ).hexdigest()

            def public_snapshot(item: dict[str, Any]) -> dict[str, Any]:
                return {
                    "snapshot_id": item["snapshot_id"],
                    "source_id": item["source_id"],
                    "source_display_name": item["source_display_name"],
                    "source_kind": item["source_kind"],
                    "source_version_no": int(item["source_version_no"]),
                    "semantic_mapping_version": int(
                        item["semantic_mapping_version"]
                    ),
                    "evidence_status": item["evidence_status"],
                    "cells": item["cells"],
                    "created_at": item["created_at"],
                    "project_review_version": int(item["project_review_version"]),
                }

            candidate_items.append(
                {
                    "pair_id": pair_id,
                    "pair_fingerprint": pair_fingerprint,
                    "shared_fields": sorted(shared_fields),
                    "left": public_snapshot(left),
                    "right": public_snapshot(right),
                }
            )

        candidate_items.sort(key=lambda item: item["pair_id"])
        active_pairs = {item["pair_id"]: item for item in candidate_items}
        resolution_rows = connection.execute(
            """
            SELECT * FROM certification_project_record_duplicate_resolutions
            WHERE project_id=? ORDER BY updated_at DESC,resolution_id DESC
            """,
            (project_id,),
        ).fetchall()
        resolutions = {row["pair_id"]: dict(row) for row in resolution_rows}
        version_rows = connection.execute(
            """
            SELECT *
            FROM certification_project_record_duplicate_resolution_versions
            WHERE project_id=? ORDER BY pair_id,version_no
            """,
            (project_id,),
        ).fetchall()
        versions_by_pair: dict[str, list[dict[str, Any]]] = {}
        for row in version_rows:
            version = dict(row)
            versions_by_pair.setdefault(version["pair_id"], []).append(version)

        counts = {
            "pending": 0,
            "same_object": 0,
            "different_objects": 0,
            "needs_followup": 0,
        }
        for item in candidate_items:
            resolution = resolutions.get(item["pair_id"])
            if resolution and resolution["pair_fingerprint"] == item["pair_fingerprint"]:
                decision_state = resolution["decision"]
                current_resolution = resolution
            else:
                decision_state = "pending"
                current_resolution = None
            counts[decision_state] += 1
            item["decision_state"] = decision_state
            item["resolution"] = current_resolution
            item["resolution_versions"] = versions_by_pair.get(item["pair_id"], [])

        historical: list[dict[str, Any]] = []
        for pair_id, resolution in resolutions.items():
            active = active_pairs.get(pair_id)
            if active and active["pair_fingerprint"] == resolution["pair_fingerprint"]:
                continue
            historical.append(
                {
                    **resolution,
                    "inactive_reason": (
                        "candidate_fingerprint_changed"
                        if active
                        else "pair_no_longer_eligible"
                    ),
                    "versions": versions_by_pair.get(pair_id, []),
                }
            )

        total_pairs = len(candidate_items)
        visible_items = candidate_items if limit is None else candidate_items[:limit]
        return {
            "items": visible_items,
            "historical_resolutions": historical,
            "summary": {
                "total_pairs": total_pairs,
                "visible_pairs": len(visible_items),
                **counts,
                "historical": len(historical),
                "truncated": bool(
                    snapshot_truncated
                    or (limit is not None and total_pairs > limit)
                ),
            },
        }

    def certification_project_record_duplicate_candidates(
        self, project_id: str
    ) -> dict[str, Any]:
        project_row = self.database.one(
            "SELECT * FROM certification_projects WHERE project_id=?", (project_id,)
        )
        if not project_row:
            raise KeyError("certification_project_not_found")
        with self.database.connect() as connection:
            result = self._project_record_duplicate_candidates_from_connection(
                connection, project_id
            )
        project = decode_certification_project(project_row)
        return {
            "project": project,
            **result,
            "boundary": {
                "candidate_matching_only": True,
                "automatic_merge": False,
                "snapshot_mutation": False,
                "control_evidence_enabled": False,
                "upstream_write": False,
                "external_write": False,
            },
        }

    def review_certification_project_record_duplicate(
        self,
        project_id: str,
        *,
        pair_id: str,
        pair_fingerprint: str,
        decision: str,
        preferred_snapshot_id: Optional[str],
        decision_note: str,
        expected_project_updated_at: str,
        actor: str,
        reason: str,
        confirm_pair_reviewed: bool,
        acknowledge_no_merge_or_control_use: bool,
    ) -> dict[str, Any]:
        if not confirm_pair_reviewed:
            raise ValueError("重复候选处置前必须显式确认已逐项核对两个快照")
        if not acknowledge_no_merge_or_control_use:
            raise ValueError("必须确认处置不会合并快照或进入技术控制证据门")
        if not re.fullmatch(r"cwduppair_[0-9a-f]{20}", pair_id):
            raise KeyError("record_duplicate_pair_not_found")
        if not re.fullmatch(r"[0-9a-f]{64}", pair_fingerprint):
            raise ValueError("重复候选指纹格式无效")
        if decision not in {"same_object", "different_objects", "needs_followup"}:
            raise ValueError("重复候选处置状态无效")
        actor, reason = clean_control_actor(actor, reason)
        decision_note = safe_excerpt(decision_note, 1000)
        if len(decision_note) < 4:
            raise ValueError("重复候选处置需要至少 4 个字符的核对说明")

        timestamp = control_now_iso()
        with self.database.transaction() as connection:
            project = self._active_project_row(connection, project_id)
            candidates = self._project_record_duplicate_candidates_from_connection(
                connection, project_id, limit=None
            )
            pair = next(
                (item for item in candidates["items"] if item["pair_id"] == pair_id),
                None,
            )
            if not pair:
                raise KeyError("record_duplicate_pair_not_found")
            if pair["pair_fingerprint"] != pair_fingerprint:
                raise ValueError("重复候选已变化，请刷新后重新核对")
            snapshot_ids = {
                pair["left"]["snapshot_id"],
                pair["right"]["snapshot_id"],
            }
            if decision == "same_object":
                if preferred_snapshot_id not in snapshot_ids:
                    raise ValueError("判定为同一对象时必须选择一个当前快照作为回放锚点")
            elif preferred_snapshot_id is not None:
                raise ValueError("非同一对象处置不能指定回放锚点")

            existing_row = connection.execute(
                """
                SELECT * FROM certification_project_record_duplicate_resolutions
                WHERE project_id=? AND pair_id=?
                """,
                (project_id, pair_id),
            ).fetchone()
            existing = dict(existing_row) if existing_row else None
            replay = bool(
                existing
                and existing["pair_fingerprint"] == pair_fingerprint
                and existing["decision"] == decision
                and existing["preferred_snapshot_id"] == preferred_snapshot_id
                and existing["decision_note"] == decision_note
                and existing["reviewed_by"] == actor
                and existing["reason"] == reason
            )
            if not replay:
                self._assert_expected_updated_at(project, expected_project_updated_at)
                resolution_id = (
                    existing["resolution_id"]
                    if existing
                    else stable_id("cwdupres", project_id, pair_id)
                )
                version_no = int(existing["current_version"] if existing else 0) + 1
                if existing:
                    connection.execute(
                        """
                        UPDATE certification_project_record_duplicate_resolutions
                        SET pair_fingerprint=?,decision=?,preferred_snapshot_id=?,
                            decision_note=?,reviewed_by=?,reason=?,current_version=?,
                            updated_at=?
                        WHERE resolution_id=?
                        """,
                        (
                            pair_fingerprint,
                            decision,
                            preferred_snapshot_id,
                            decision_note,
                            actor,
                            reason,
                            version_no,
                            timestamp,
                            resolution_id,
                        ),
                    )
                else:
                    connection.execute(
                        """
                        INSERT INTO certification_project_record_duplicate_resolutions(
                            resolution_id,project_id,pair_id,left_snapshot_id,
                            right_snapshot_id,pair_fingerprint,decision,
                            preferred_snapshot_id,decision_note,reviewed_by,reason,
                            current_version,created_at,updated_at
                        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                        """,
                        (
                            resolution_id,
                            project_id,
                            pair_id,
                            pair["left"]["snapshot_id"],
                            pair["right"]["snapshot_id"],
                            pair_fingerprint,
                            decision,
                            preferred_snapshot_id,
                            decision_note,
                            actor,
                            reason,
                            version_no,
                            timestamp,
                            timestamp,
                        ),
                    )
                connection.execute(
                    """
                    INSERT INTO certification_project_record_duplicate_resolution_versions(
                        version_id,resolution_id,project_id,pair_id,left_snapshot_id,
                        right_snapshot_id,pair_fingerprint,version_no,decision,
                        preferred_snapshot_id,decision_note,reviewed_by,reason,created_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        stable_id("cwdupresv", resolution_id, version_no),
                        resolution_id,
                        project_id,
                        pair_id,
                        pair["left"]["snapshot_id"],
                        pair["right"]["snapshot_id"],
                        pair_fingerprint,
                        version_no,
                        decision,
                        preferred_snapshot_id,
                        decision_note,
                        actor,
                        reason,
                        timestamp,
                    ),
                )
                connection.execute(
                    "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                    (timestamp, project_id),
                )
                after_row = connection.execute(
                    """
                    SELECT * FROM certification_project_record_duplicate_resolutions
                    WHERE resolution_id=?
                    """,
                    (resolution_id,),
                ).fetchone()
                after = dict(after_row)
                self.database.audit(
                    stable_id(
                        "cwaudit",
                        "certification_project_record_duplicate_reviewed",
                        resolution_id,
                        version_no,
                    ),
                    "certification_project_record_duplicate_reviewed",
                    actor,
                    "certification_project",
                    project_id,
                    self._duplicate_resolution_audit_snapshot(existing),
                    self._duplicate_resolution_audit_snapshot(after),
                    {
                        "pair_id": pair_id,
                        "decision": decision,
                        "shared_field_count": len(pair["shared_fields"]),
                        "candidate_matching_only": True,
                        "automatic_merge": False,
                        "snapshot_mutation": False,
                        "control_evidence_enabled": False,
                        "upstream_write": False,
                        "external_write": False,
                    },
                    connection=connection,
                )
        return self.certification_project_record_duplicate_candidates(project_id)

    def _clean_configuration_baseline_payload(
        self,
        connection: Any,
        *,
        project: dict[str, Any],
        baseline_id: str,
        baseline_name: Any,
        model_scope: Any,
        review_status: Any,
        items: Any,
        controlled_artifacts: Any,
    ) -> tuple[dict[str, Any], str, int]:
        name = safe_excerpt(baseline_name, 200)
        if len(name) < 4:
            raise ValueError("配置基线名称至少需要 4 个字符")
        if review_status not in {"draft", "ready_for_review"}:
            raise ValueError("配置基线复核状态无效")
        if not isinstance(model_scope, list) or not 1 <= len(model_scope) <= 20:
            raise ValueError("配置基线必须选择 1-20 个项目型号")
        allowed_models = json_load(project.get("product_models_json"), [])
        cleaned_models: list[str] = []
        for value in model_scope:
            cleaned = safe_excerpt(value, 160)
            if not cleaned or cleaned not in allowed_models:
                raise ValueError("配置基线型号必须来自当前项目已确认型号范围")
            if cleaned not in cleaned_models:
                cleaned_models.append(cleaned)
        if len(cleaned_models) != len(model_scope):
            raise ValueError("配置基线型号范围不能重复")
        if not isinstance(items, list) or not 1 <= len(items) <= 30:
            raise ValueError("配置基线必须包含 1-30 个人工配置项")

        categories = {
            "hardware",
            "structure",
            "software",
            "bom",
            "cable",
            "accessory",
            "label",
            "other",
        }
        normalized_items: list[dict[str, Any]] = []
        identities: set[tuple[str, str]] = set()
        snapshot_ids: list[str] = []
        for raw in items:
            if not isinstance(raw, dict):
                raise ValueError("配置基线项目格式无效")
            category = safe_excerpt(raw.get("category"), 40)
            item_name = safe_excerpt(raw.get("item_name"), 120)
            declared_value = safe_excerpt(raw.get("declared_value"), 500)
            note = safe_excerpt(raw.get("note"), 500)
            if category not in categories:
                raise ValueError("配置基线项目分类无效")
            if len(item_name) < 2 or not declared_value:
                raise ValueError("配置基线项目需要名称和人工声明值")
            identity = (category, item_name.casefold())
            if identity in identities:
                raise ValueError("同一分类下的配置项名称不能重复")
            identities.add(identity)
            raw_snapshot_ids = raw.get("snapshot_ids") or []
            if not isinstance(raw_snapshot_ids, list) or len(raw_snapshot_ids) > 10:
                raise ValueError("单个配置项最多关联 10 份记录快照")
            item_snapshot_ids: list[str] = []
            for snapshot_id in raw_snapshot_ids:
                if not isinstance(snapshot_id, str) or not re.fullmatch(
                    r"cwrowsnap_[0-9a-f]{20}", snapshot_id
                ):
                    raise ValueError("配置基线记录快照引用格式无效")
                if snapshot_id in item_snapshot_ids:
                    raise ValueError("同一配置项不能重复关联记录快照")
                item_snapshot_ids.append(snapshot_id)
                if snapshot_id not in snapshot_ids:
                    snapshot_ids.append(snapshot_id)
            normalized_items.append(
                {
                    "item_id": stable_id(
                        "cwbaseitem",
                        baseline_id,
                        category,
                        item_name.casefold(),
                    ),
                    "category": category,
                    "item_name": item_name,
                    "declared_value": declared_value,
                    "note": note,
                    "snapshot_ids": item_snapshot_ids,
                }
            )

        if review_status == "ready_for_review" and not snapshot_ids:
            raise ValueError("待复核基线至少需要一份已采用记录快照")
        if snapshot_ids:
            placeholders = ",".join("?" for _ in snapshot_ids)
            rows = connection.execute(
                f"""
                SELECT snapshot.snapshot_id,
                       successor.snapshot_id AS successor_id,
                       review.disposition
                FROM structured_source_record_evidence_snapshots AS snapshot
                LEFT JOIN structured_source_record_evidence_snapshots AS successor
                  ON successor.supersedes_snapshot_id=snapshot.snapshot_id
                LEFT JOIN certification_project_record_evidence_reviews AS review
                  ON review.project_id=? AND review.snapshot_id=snapshot.snapshot_id
                WHERE snapshot.snapshot_id IN ({placeholders})
                """,
                (project["project_id"], *snapshot_ids),
            ).fetchall()
            by_id = {row["snapshot_id"]: dict(row) for row in rows}
            for snapshot_id in snapshot_ids:
                row = by_id.get(snapshot_id)
                if not row:
                    raise KeyError("configuration_baseline_snapshot_not_found")
                if row["successor_id"]:
                    raise ValueError("配置基线只能引用当前记录快照")
                if row["disposition"] != "adopted":
                    raise ValueError("配置基线只能引用已由当前项目采用的记录快照")

        if not isinstance(controlled_artifacts, list) or len(controlled_artifacts) > 20:
            raise ValueError("配置基线最多关联 20 份受控工程资料")
        normalized_artifacts: list[dict[str, str]] = []
        artifact_identities: set[tuple[str, str, str]] = set()
        for raw in controlled_artifacts:
            if not isinstance(raw, dict):
                raise ValueError("受控工程资料格式无效")
            artifact_kind = safe_excerpt(raw.get("artifact_kind"), 40)
            document_title = safe_excerpt(raw.get("document_title"), 200)
            document_identifier = safe_excerpt(raw.get("document_identifier"), 160)
            revision = safe_excerpt(raw.get("revision"), 120)
            evidence_status = safe_excerpt(raw.get("evidence_status"), 20)
            if artifact_kind not in CONFIGURATION_BASELINE_ARTIFACT_KINDS:
                raise ValueError("受控工程资料类型无效")
            if len(document_title) < 2 or len(document_identifier) < 2 or not revision:
                raise ValueError("受控工程资料需要标题、文档号和精确版本")
            if evidence_status not in CERTIFICATION_EVIDENCE_STATUSES:
                raise ValueError("受控工程资料证据状态无效")
            try:
                source_url = canonical_https_url(
                    safe_excerpt(raw.get("source_url"), 2048)
                )
            except ValueError as error:
                raise ValueError(
                    "受控工程资料只允许安全 HTTPS 对象级来源"
                ) from error
            identity = (
                artifact_kind,
                document_identifier.casefold(),
                revision.casefold(),
            )
            if identity in artifact_identities:
                raise ValueError("同一类型、文档号和版本的受控工程资料不能重复")
            artifact_identities.add(identity)
            normalized_artifacts.append(
                {
                    "artifact_kind": artifact_kind,
                    "document_title": document_title,
                    "document_identifier": document_identifier,
                    "revision": revision,
                    "source_url": source_url,
                    "evidence_status": evidence_status,
                    "applicability_note": safe_excerpt(
                        raw.get("applicability_note"), 500
                    ),
                }
            )
        if review_status == "ready_for_review" and (
            not normalized_artifacts
            or any(
                artifact["evidence_status"] != "confirmed"
                for artifact in normalized_artifacts
            )
        ):
            raise ValueError("待复核基线的受控工程资料必须至少一份且全部 confirmed")

        payload = {
            "baseline_name": name,
            "model_scope": cleaned_models,
            "review_status": review_status,
            "items": normalized_items,
            "controlled_artifacts": normalized_artifacts,
        }
        content_hash = hashlib.sha256(
            json_dump(payload).encode("utf-8")
        ).hexdigest()
        reference_count = sum(
            len(item["snapshot_ids"]) for item in normalized_items
        )
        return payload, content_hash, reference_count

    @staticmethod
    def _configuration_baseline_audit_snapshot(
        *,
        baseline_id: str,
        version_no: int,
        payload: dict[str, Any],
        content_hash: str,
    ) -> dict[str, Any]:
        return {
            "baseline_id": baseline_id,
            "version_no": version_no,
            "review_status": payload["review_status"],
            "model_scope_count": len(payload["model_scope"]),
            "item_count": len(payload["items"]),
            "snapshot_ref_count": sum(
                len(item["snapshot_ids"]) for item in payload["items"]
            ),
            "controlled_artifact_count": len(payload["controlled_artifacts"]),
            "confirmed_controlled_artifact_count": sum(
                artifact["evidence_status"] == "confirmed"
                for artifact in payload["controlled_artifacts"]
            ),
            "content_hash": content_hash,
        }

    def _insert_configuration_baseline_version(
        self,
        connection: Any,
        *,
        project_id: str,
        baseline_id: str,
        version_no: int,
        payload: dict[str, Any],
        content_hash: str,
        actor: str,
        reason: str,
        timestamp: str,
    ) -> str:
        version_id = stable_id("cwbasev", baseline_id, version_no, content_hash)
        connection.execute(
            """
            INSERT INTO certification_project_configuration_baseline_versions(
                version_id,baseline_id,project_id,version_no,baseline_name,
                model_scope_json,review_status,items_json,content_hash,
                changed_by,reason,created_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                version_id,
                baseline_id,
                project_id,
                version_no,
                payload["baseline_name"],
                json_dump(payload["model_scope"]),
                payload["review_status"],
                json_dump(payload["items"]),
                content_hash,
                actor,
                reason,
                timestamp,
            ),
        )
        for item in payload["items"]:
            for snapshot_id in item["snapshot_ids"]:
                connection.execute(
                    """
                    INSERT INTO certification_project_configuration_baseline_record_refs(
                        ref_id,version_id,baseline_id,project_id,item_id,
                        snapshot_id,created_at
                    ) VALUES(?,?,?,?,?,?,?)
                    """,
                    (
                        stable_id(
                            "cwbaseref",
                            version_id,
                            item["item_id"],
                            snapshot_id,
                        ),
                        version_id,
                        baseline_id,
                        project_id,
                        item["item_id"],
                        snapshot_id,
                        timestamp,
                    ),
                )
        for artifact in payload["controlled_artifacts"]:
            connection.execute(
                """
                INSERT INTO certification_project_configuration_baseline_artifact_refs(
                    artifact_ref_id,version_id,baseline_id,project_id,
                    artifact_kind,document_title,document_identifier,revision,
                    source_url,evidence_status,applicability_note,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    stable_id(
                        "cwbaseartifact",
                        version_id,
                        artifact["artifact_kind"],
                        artifact["document_identifier"].casefold(),
                        artifact["revision"].casefold(),
                    ),
                    version_id,
                    baseline_id,
                    project_id,
                    artifact["artifact_kind"],
                    artifact["document_title"],
                    artifact["document_identifier"],
                    artifact["revision"],
                    artifact["source_url"],
                    artifact["evidence_status"],
                    artifact["applicability_note"],
                    timestamp,
                ),
            )
        return version_id

    def create_certification_project_configuration_baseline(
        self,
        project_id: str,
        *,
        baseline_name: str,
        model_scope: list[str],
        review_status: str,
        items: list[dict[str, Any]],
        controlled_artifacts: list[dict[str, Any]],
        expected_project_updated_at: str,
        actor: str,
        reason: str,
        confirm_values_manually_entered: bool,
        confirm_controlled_artifacts_reviewed: bool,
        acknowledge_not_technical_release: bool,
    ) -> dict[str, Any]:
        if not confirm_values_manually_entered:
            raise ValueError("建立配置基线前必须确认配置值由人工录入")
        if not confirm_controlled_artifacts_reviewed:
            raise ValueError("建立配置基线前必须确认受控工程资料的文档号与版本已人工核对")
        if not acknowledge_not_technical_release:
            raise ValueError("必须确认当前配置基线不是技术放行或量产基线")
        actor, reason = clean_control_actor(actor, reason)
        timestamp = control_now_iso()
        with self.database.transaction() as connection:
            project = self._active_project_row(connection, project_id)
            baseline_identity = safe_excerpt(baseline_name, 200).casefold()
            baseline_id = stable_id("cwbase", project_id, baseline_identity)
            payload, content_hash, _ = self._clean_configuration_baseline_payload(
                connection,
                project=project,
                baseline_id=baseline_id,
                baseline_name=baseline_name,
                model_scope=model_scope,
                review_status=review_status,
                items=items,
                controlled_artifacts=controlled_artifacts,
            )
            existing = connection.execute(
                """
                SELECT baseline.current_version,version.content_hash,
                       version.changed_by,version.reason
                FROM certification_project_configuration_baselines AS baseline
                JOIN certification_project_configuration_baseline_versions AS version
                  ON version.baseline_id=baseline.baseline_id
                 AND version.version_no=baseline.current_version
                WHERE baseline.baseline_id=? AND baseline.project_id=?
                """,
                (baseline_id, project_id),
            ).fetchone()
            if existing:
                if (
                    existing["content_hash"] == content_hash
                    and existing["changed_by"] == actor
                    and existing["reason"] == reason
                ):
                    return self.certification_project_detail(project_id)
                raise ValueError("同名配置基线已存在，请在现有基线上追加修订")
            self._assert_expected_updated_at(project, expected_project_updated_at)
            connection.execute(
                """
                INSERT INTO certification_project_configuration_baselines(
                    baseline_id,project_id,current_version,created_at,updated_at
                ) VALUES(?,?,1,?,?)
                """,
                (baseline_id, project_id, timestamp, timestamp),
            )
            self._insert_configuration_baseline_version(
                connection,
                project_id=project_id,
                baseline_id=baseline_id,
                version_no=1,
                payload=payload,
                content_hash=content_hash,
                actor=actor,
                reason=reason,
                timestamp=timestamp,
            )
            connection.execute(
                "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                (timestamp, project_id),
            )
            self.database.audit(
                stable_id(
                    "cwaudit",
                    "certification_project_configuration_baseline_saved",
                    baseline_id,
                    1,
                ),
                "certification_project_configuration_baseline_saved",
                actor,
                "certification_project_configuration_baseline",
                baseline_id,
                {},
                self._configuration_baseline_audit_snapshot(
                    baseline_id=baseline_id,
                    version_no=1,
                    payload=payload,
                    content_hash=content_hash,
                ),
                {
                    "reason_hash": hashlib.sha256(reason.encode("utf-8")).hexdigest(),
                    "automatic_value_extraction": False,
                    "technical_release": False,
                    "control_evidence_enabled": False,
                    "upstream_write": False,
                    "external_write": False,
                },
                connection=connection,
            )
        return self.certification_project_detail(project_id)

    def update_certification_project_configuration_baseline(
        self,
        project_id: str,
        *,
        baseline_id: str,
        baseline_name: str,
        model_scope: list[str],
        review_status: str,
        items: list[dict[str, Any]],
        controlled_artifacts: list[dict[str, Any]],
        expected_project_updated_at: str,
        expected_baseline_version: int,
        actor: str,
        reason: str,
        confirm_values_manually_entered: bool,
        confirm_controlled_artifacts_reviewed: bool,
        acknowledge_not_technical_release: bool,
    ) -> dict[str, Any]:
        if not confirm_values_manually_entered:
            raise ValueError("修订配置基线前必须确认配置值由人工录入")
        if not confirm_controlled_artifacts_reviewed:
            raise ValueError("修订配置基线前必须确认受控工程资料的文档号与版本已人工核对")
        if not acknowledge_not_technical_release:
            raise ValueError("必须确认当前配置基线不是技术放行或量产基线")
        if not re.fullmatch(r"cwbase_[0-9a-f]{20}", baseline_id):
            raise KeyError("configuration_baseline_not_found")
        actor, reason = clean_control_actor(actor, reason)
        timestamp = control_now_iso()
        with self.database.transaction() as connection:
            project = self._active_project_row(connection, project_id)
            baseline = connection.execute(
                """
                SELECT * FROM certification_project_configuration_baselines
                WHERE baseline_id=? AND project_id=?
                """,
                (baseline_id, project_id),
            ).fetchone()
            if not baseline:
                raise KeyError("configuration_baseline_not_found")
            current_version = connection.execute(
                """
                SELECT * FROM certification_project_configuration_baseline_versions
                WHERE baseline_id=? AND version_no=?
                """,
                (baseline_id, baseline["current_version"]),
            ).fetchone()
            payload, content_hash, _ = self._clean_configuration_baseline_payload(
                connection,
                project=project,
                baseline_id=baseline_id,
                baseline_name=baseline_name,
                model_scope=model_scope,
                review_status=review_status,
                items=items,
                controlled_artifacts=controlled_artifacts,
            )
            if (
                current_version["content_hash"] == content_hash
                and current_version["changed_by"] == actor
                and current_version["reason"] == reason
            ):
                return self.certification_project_detail(project_id)
            self._assert_expected_updated_at(project, expected_project_updated_at)
            if int(baseline["current_version"]) != int(expected_baseline_version):
                raise ValueError("配置基线版本已变化，请刷新后重新核对")
            version_no = int(baseline["current_version"]) + 1
            self._insert_configuration_baseline_version(
                connection,
                project_id=project_id,
                baseline_id=baseline_id,
                version_no=version_no,
                payload=payload,
                content_hash=content_hash,
                actor=actor,
                reason=reason,
                timestamp=timestamp,
            )
            connection.execute(
                """
                UPDATE certification_project_configuration_baselines
                SET current_version=?,updated_at=?
                WHERE baseline_id=?
                """,
                (version_no, timestamp, baseline_id),
            )
            connection.execute(
                "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                (timestamp, project_id),
            )
            before_payload = {
                "baseline_name": current_version["baseline_name"],
                "model_scope": json_load(current_version["model_scope_json"], []),
                "review_status": current_version["review_status"],
                "items": json_load(current_version["items_json"], []),
                "controlled_artifacts": [
                    dict(row)
                    for row in connection.execute(
                        """
                        SELECT artifact_kind,document_title,document_identifier,
                               revision,source_url,evidence_status,applicability_note
                        FROM certification_project_configuration_baseline_artifact_refs
                        WHERE version_id=?
                        ORDER BY artifact_kind,document_identifier,revision
                        """,
                        (current_version["version_id"],),
                    ).fetchall()
                ],
            }
            self.database.audit(
                stable_id(
                    "cwaudit",
                    "certification_project_configuration_baseline_saved",
                    baseline_id,
                    version_no,
                ),
                "certification_project_configuration_baseline_saved",
                actor,
                "certification_project_configuration_baseline",
                baseline_id,
                self._configuration_baseline_audit_snapshot(
                    baseline_id=baseline_id,
                    version_no=version_no - 1,
                    payload=before_payload,
                    content_hash=current_version["content_hash"],
                ),
                self._configuration_baseline_audit_snapshot(
                    baseline_id=baseline_id,
                    version_no=version_no,
                    payload=payload,
                    content_hash=content_hash,
                ),
                {
                    "reason_hash": hashlib.sha256(reason.encode("utf-8")).hexdigest(),
                    "automatic_value_extraction": False,
                    "technical_release": False,
                    "control_evidence_enabled": False,
                    "upstream_write": False,
                    "external_write": False,
                },
                connection=connection,
            )
        return self.certification_project_detail(project_id)

    @staticmethod
    def _configuration_baseline_review_audit_snapshot(
        review: dict[str, Any],
    ) -> dict[str, Any]:
        evidence_refs = review.get("evidence_refs") or []
        return {
            "review_id": review["review_id"],
            "version_no": int(review["version_no"]),
            "baseline_id": review["baseline_id"],
            "baseline_version_no": int(review["baseline_version_no"]),
            "baseline_content_hash": review["baseline_content_hash"],
            "decision": review["decision"],
            "conclusion_hash": hashlib.sha256(
                review["conclusion"].encode("utf-8")
            ).hexdigest(),
            "professional_role_hash": hashlib.sha256(
                review["professional_role"].encode("utf-8")
            ).hexdigest(),
            "evidence_count": len(evidence_refs),
            "evidence_hash": hashlib.sha256(
                json_dump(evidence_refs).encode("utf-8")
            ).hexdigest(),
        }

    def review_certification_project_configuration_baseline(
        self,
        project_id: str,
        *,
        baseline_id: str,
        decision: str,
        conclusion: str,
        evidence_refs: list[Any],
        expected_project_updated_at: str,
        expected_baseline_version: int,
        expected_review_version: int,
        actor: str,
        professional_role: str,
        reason: str,
        confirm_professional_responsibility: bool,
        acknowledge_local_audit_label_only: bool,
    ) -> dict[str, Any]:
        if confirm_professional_responsibility is not True:
            raise ValueError("配置基线专业复核前必须确认专业责任与证据范围")
        if acknowledge_local_audit_label_only is not True:
            raise ValueError("必须确认本机操作人标签不是 SSO 或法定电子签名")
        if not re.fullmatch(r"cwbase_[0-9a-f]{20}", baseline_id):
            raise KeyError("configuration_baseline_not_found")
        if decision not in {"accepted", "rejected"}:
            raise ValueError("配置基线专业复核决定无效")
        actor, reason = clean_control_actor(actor, reason)
        role = safe_excerpt(professional_role, 160)
        conclusion = safe_excerpt(conclusion, 2000)
        if len(role) < 2:
            raise ValueError("配置基线专业复核需要明确专业角色")
        if len(conclusion) < 8:
            raise ValueError("配置基线专业复核结论至少需要 8 个字符")
        evidence_refs = self._resolve_project_evidence_refs(evidence_refs)
        if not evidence_refs:
            raise ValueError("配置基线专业复核至少需要一条 HTTPS 证据引用")
        if decision == "accepted" and not any(
            item["evidence_status"] == "confirmed" for item in evidence_refs
        ):
            raise ValueError("接受配置基线至少需要一条 confirmed 证据引用")
        evidence_json = json_dump(evidence_refs)
        timestamp = control_now_iso()

        with self.database.transaction() as connection:
            project = self._active_project_row(connection, project_id)
            baseline = connection.execute(
                """
                SELECT baseline.current_version,baseline.updated_at,
                       version.version_id,version.review_status,
                       version.content_hash
                FROM certification_project_configuration_baselines AS baseline
                JOIN certification_project_configuration_baseline_versions AS version
                  ON version.baseline_id=baseline.baseline_id
                 AND version.version_no=baseline.current_version
                WHERE baseline.baseline_id=? AND baseline.project_id=?
                """,
                (baseline_id, project_id),
            ).fetchone()
            if not baseline:
                raise KeyError("configuration_baseline_not_found")
            existing_row = connection.execute(
                """
                SELECT * FROM certification_project_configuration_baseline_reviews
                WHERE baseline_id=? AND project_id=?
                """,
                (baseline_id, project_id),
            ).fetchone()
            existing = dict(existing_row) if existing_row else None
            if (
                existing
                and int(existing["baseline_version_no"])
                == int(baseline["current_version"])
                and existing["baseline_content_hash"] == baseline["content_hash"]
                and existing["decision"] == decision
                and existing["conclusion"] == conclusion
                and existing["evidence_refs_json"] == evidence_json
                and existing["reviewed_by"] == actor
                and existing["professional_role"] == role
                and existing["reason"] == reason
            ):
                return self.certification_project_detail(project_id)
            self._assert_expected_updated_at(project, expected_project_updated_at)
            if int(baseline["current_version"]) != int(expected_baseline_version):
                raise ValueError("配置基线版本已变化，请刷新后重新核对")
            if baseline["review_status"] != "ready_for_review":
                raise ValueError("只有待复核配置基线可以记录专业复核")
            evidence_state = connection.execute(
                """
                SELECT COUNT(*) AS total,
                       SUM(CASE WHEN successor.snapshot_id IS NULL
                                      AND review.disposition='adopted'
                                THEN 1 ELSE 0 END) AS eligible
                FROM certification_project_configuration_baseline_record_refs AS ref
                JOIN structured_source_record_evidence_snapshots AS snapshot
                  ON snapshot.snapshot_id=ref.snapshot_id
                LEFT JOIN structured_source_record_evidence_snapshots AS successor
                  ON successor.supersedes_snapshot_id=snapshot.snapshot_id
                LEFT JOIN certification_project_record_evidence_reviews AS review
                  ON review.project_id=ref.project_id
                 AND review.snapshot_id=snapshot.snapshot_id
                WHERE ref.version_id=?
                """,
                (baseline["version_id"],),
            ).fetchone()
            if (
                not evidence_state
                or int(evidence_state["total"] or 0) == 0
                or int(evidence_state["eligible"] or 0)
                != int(evidence_state["total"] or 0)
            ):
                raise ValueError("配置基线来源证据已失效，请先修订并重新核对")
            artifact_state = connection.execute(
                """
                SELECT COUNT(*) AS total,
                       SUM(CASE WHEN evidence_status='confirmed' THEN 1 ELSE 0 END)
                           AS confirmed_count
                FROM certification_project_configuration_baseline_artifact_refs
                WHERE version_id=?
                """,
                (baseline["version_id"],),
            ).fetchone()
            if (
                not artifact_state
                or int(artifact_state["total"] or 0) == 0
                or int(artifact_state["confirmed_count"] or 0)
                != int(artifact_state["total"] or 0)
            ):
                raise ValueError("配置基线受控工程资料不完整，请先修订并重新核对")

            current_review_version = int(existing["current_version"]) if existing else 0
            if current_review_version != int(expected_review_version):
                raise ValueError("配置基线专业复核版本已变化，请刷新后重新核对")
            review_id = (
                existing["review_id"]
                if existing
                else stable_id("cwbasereview", project_id, baseline_id)
            )
            review_version_no = current_review_version + 1
            review_version_id = stable_id(
                "cwbasereviewv",
                review_id,
                review_version_no,
                baseline["content_hash"],
                decision,
                hashlib.sha256(evidence_json.encode("utf-8")).hexdigest(),
            )
            if existing:
                connection.execute(
                    """
                    UPDATE certification_project_configuration_baseline_reviews SET
                        baseline_version_no=?,baseline_content_hash=?,decision=?,
                        conclusion=?,evidence_refs_json=?,reviewed_by=?,
                        professional_role=?,reason=?,current_version=?,updated_at=?
                    WHERE review_id=?
                    """,
                    (
                        baseline["current_version"],
                        baseline["content_hash"],
                        decision,
                        conclusion,
                        evidence_json,
                        actor,
                        role,
                        reason,
                        review_version_no,
                        timestamp,
                        review_id,
                    ),
                )
            else:
                connection.execute(
                    """
                    INSERT INTO certification_project_configuration_baseline_reviews(
                        review_id,baseline_id,project_id,baseline_version_no,
                        baseline_content_hash,decision,conclusion,evidence_refs_json,
                        reviewed_by,professional_role,reason,current_version,
                        created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,1,?,?)
                    """,
                    (
                        review_id,
                        baseline_id,
                        project_id,
                        baseline["current_version"],
                        baseline["content_hash"],
                        decision,
                        conclusion,
                        evidence_json,
                        actor,
                        role,
                        reason,
                        timestamp,
                        timestamp,
                    ),
                )
            connection.execute(
                """
                INSERT INTO certification_project_configuration_baseline_review_versions(
                    review_version_id,review_id,baseline_id,project_id,version_no,
                    baseline_version_no,baseline_content_hash,decision,conclusion,
                    evidence_refs_json,reviewed_by,professional_role,reason,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    review_version_id,
                    review_id,
                    baseline_id,
                    project_id,
                    review_version_no,
                    baseline["current_version"],
                    baseline["content_hash"],
                    decision,
                    conclusion,
                    evidence_json,
                    actor,
                    role,
                    reason,
                    timestamp,
                ),
            )
            connection.execute(
                "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                (timestamp, project_id),
            )
            after = {
                "review_id": review_id,
                "version_no": review_version_no,
                "baseline_id": baseline_id,
                "baseline_version_no": int(baseline["current_version"]),
                "baseline_content_hash": baseline["content_hash"],
                "decision": decision,
                "conclusion": conclusion,
                "evidence_refs": evidence_refs,
                "professional_role": role,
            }
            before = (
                {
                    "review_id": existing["review_id"],
                    "version_no": int(existing["current_version"]),
                    "baseline_id": existing["baseline_id"],
                    "baseline_version_no": int(existing["baseline_version_no"]),
                    "baseline_content_hash": existing["baseline_content_hash"],
                    "decision": existing["decision"],
                    "conclusion": existing["conclusion"],
                    "evidence_refs": json_load(existing["evidence_refs_json"], []),
                    "professional_role": existing["professional_role"],
                }
                if existing
                else None
            )
            self.database.audit(
                stable_id(
                    "cwaudit",
                    "certification_project_configuration_baseline_reviewed",
                    review_id,
                    review_version_no,
                ),
                "certification_project_configuration_baseline_reviewed",
                actor,
                "certification_project_configuration_baseline_review",
                review_id,
                (
                    self._configuration_baseline_review_audit_snapshot(before)
                    if before
                    else {}
                ),
                self._configuration_baseline_review_audit_snapshot(after),
                {
                    "reason_hash": hashlib.sha256(reason.encode("utf-8")).hexdigest(),
                    "identity_verified": False,
                    "control_signoff_completed": False,
                    "technical_release": False,
                    "upstream_write": False,
                    "external_write": False,
                },
                connection=connection,
            )
        return self.certification_project_detail(project_id)

    @staticmethod
    def _configuration_baseline_signoff_support_audit_snapshot(
        support: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "support_id": support["support_id"],
            "version_no": int(support["version_no"]),
            "baseline_id": support["baseline_id"],
            "signoff_code": support["signoff_code"],
            "review_id": support["review_id"],
            "review_version_id": support["review_version_id"],
            "review_version_no": int(support["review_version_no"]),
            "baseline_version_no": int(support["baseline_version_no"]),
            "baseline_content_hash": support["baseline_content_hash"],
            "support_disposition": support["support_disposition"],
            "support_scope_hash": hashlib.sha256(
                support["support_scope"].encode("utf-8")
            ).hexdigest(),
            "limitations_hash": hashlib.sha256(
                support["limitations"].encode("utf-8")
            ).hexdigest(),
            "professional_role_hash": hashlib.sha256(
                support["professional_role"].encode("utf-8")
            ).hexdigest(),
        }

    def map_certification_project_configuration_baseline_signoff_support(
        self,
        project_id: str,
        *,
        baseline_id: str,
        signoff_code: str,
        support_disposition: str,
        support_scope: str,
        limitations: str,
        expected_project_updated_at: str,
        expected_baseline_version: int,
        expected_review_version: int,
        expected_support_version: int,
        actor: str,
        professional_role: str,
        reason: str,
        confirm_review_and_signoff_scope: bool,
        acknowledge_support_not_signoff_decision: bool,
    ) -> dict[str, Any]:
        if confirm_review_and_signoff_scope is not True:
            raise ValueError("记录签字支持映射前必须确认已核对专业复核与签字范围")
        if acknowledge_support_not_signoff_decision is not True:
            raise ValueError("必须确认支持映射不完成技术签字或批准 Gate")
        if not re.fullmatch(r"cwbase_[0-9a-f]{20}", baseline_id):
            raise KeyError("configuration_baseline_not_found")
        if signoff_code not in CERTIFICATION_SIGNOFF_CODES:
            raise KeyError("certification_project_signoff_not_found")
        if support_disposition not in CONFIGURATION_BASELINE_SIGNOFF_SUPPORT_DISPOSITIONS:
            raise ValueError("配置基线签字支持处置无效")
        actor, reason = clean_control_actor(actor, reason)
        role = safe_excerpt(professional_role, 160)
        scope = safe_excerpt(support_scope, 2000)
        limits = safe_excerpt(limitations, 2000)
        if len(role) < 2:
            raise ValueError("签字支持映射需要明确专业角色")
        if len(scope) < 8:
            raise ValueError("签字支持范围至少需要 8 个字符")
        if len(limits) < 4:
            raise ValueError("签字支持限制至少需要 4 个字符")
        timestamp = control_now_iso()

        with self.database.transaction() as connection:
            project = self._active_project_row(connection, project_id)
            baseline = connection.execute(
                """
                SELECT baseline.current_version,baseline.updated_at,
                       version.version_id,version.content_hash,
                       review.review_id,review.current_version AS review_current_version,
                       review.baseline_version_no AS review_baseline_version_no,
                       review.baseline_content_hash AS review_baseline_content_hash,
                       review.decision AS review_decision,
                       review_version.review_version_id
                FROM certification_project_configuration_baselines AS baseline
                JOIN certification_project_configuration_baseline_versions AS version
                  ON version.baseline_id=baseline.baseline_id
                 AND version.version_no=baseline.current_version
                LEFT JOIN certification_project_configuration_baseline_reviews AS review
                  ON review.baseline_id=baseline.baseline_id
                 AND review.project_id=baseline.project_id
                LEFT JOIN certification_project_configuration_baseline_review_versions AS review_version
                  ON review_version.review_id=review.review_id
                 AND review_version.version_no=review.current_version
                WHERE baseline.baseline_id=? AND baseline.project_id=?
                """,
                (baseline_id, project_id),
            ).fetchone()
            if not baseline:
                raise KeyError("configuration_baseline_not_found")
            signoff = connection.execute(
                """
                SELECT signoff_code FROM certification_project_signoffs
                WHERE project_id=? AND signoff_code=?
                """,
                (project_id, signoff_code),
            ).fetchone()
            if not signoff:
                raise KeyError("certification_project_signoff_not_found")
            if not baseline["review_id"] or not baseline["review_version_id"]:
                raise ValueError("配置基线尚无可绑定的专业复核")
            if (
                int(baseline["review_baseline_version_no"])
                != int(baseline["current_version"])
                or baseline["review_baseline_content_hash"] != baseline["content_hash"]
            ):
                raise ValueError("配置基线专业复核已失效，请先重新复核")

            evidence_state = connection.execute(
                """
                SELECT COUNT(*) AS total,
                       SUM(CASE WHEN successor.snapshot_id IS NULL
                                      AND review.disposition='adopted'
                                THEN 1 ELSE 0 END) AS eligible
                FROM certification_project_configuration_baseline_record_refs AS ref
                JOIN structured_source_record_evidence_snapshots AS snapshot
                  ON snapshot.snapshot_id=ref.snapshot_id
                LEFT JOIN structured_source_record_evidence_snapshots AS successor
                  ON successor.supersedes_snapshot_id=snapshot.snapshot_id
                LEFT JOIN certification_project_record_evidence_reviews AS review
                  ON review.project_id=ref.project_id
                 AND review.snapshot_id=snapshot.snapshot_id
                WHERE ref.version_id=?
                """,
                (baseline["version_id"],),
            ).fetchone()
            if (
                not evidence_state
                or int(evidence_state["total"] or 0) == 0
                or int(evidence_state["eligible"] or 0)
                != int(evidence_state["total"] or 0)
            ):
                raise ValueError("配置基线专业复核已因来源证据变化而失效")
            artifact_state = connection.execute(
                """
                SELECT COUNT(*) AS total,
                       SUM(CASE WHEN evidence_status='confirmed' THEN 1 ELSE 0 END)
                           AS confirmed_count
                FROM certification_project_configuration_baseline_artifact_refs
                WHERE version_id=?
                """,
                (baseline["version_id"],),
            ).fetchone()
            if (
                not artifact_state
                or int(artifact_state["total"] or 0) == 0
                or int(artifact_state["confirmed_count"] or 0)
                != int(artifact_state["total"] or 0)
            ):
                raise ValueError("配置基线专业复核已因受控工程资料变化而失效")
            if support_disposition == "supports" and baseline["review_decision"] != "accepted":
                raise ValueError("只有当前已接受的专业复核才能标记为支持签字范围")

            existing_row = connection.execute(
                """
                SELECT *
                FROM certification_project_configuration_baseline_signoff_supports
                WHERE baseline_id=? AND project_id=? AND signoff_code=?
                """,
                (baseline_id, project_id, signoff_code),
            ).fetchone()
            existing = dict(existing_row) if existing_row else None
            if (
                existing
                and existing["review_id"] == baseline["review_id"]
                and existing["review_version_id"] == baseline["review_version_id"]
                and int(existing["review_version_no"])
                == int(baseline["review_current_version"])
                and int(existing["baseline_version_no"])
                == int(baseline["current_version"])
                and existing["baseline_content_hash"] == baseline["content_hash"]
                and existing["support_disposition"] == support_disposition
                and existing["support_scope"] == scope
                and existing["limitations"] == limits
                and existing["mapped_by"] == actor
                and existing["professional_role"] == role
                and existing["reason"] == reason
            ):
                return self.certification_project_detail(project_id)
            self._assert_expected_updated_at(project, expected_project_updated_at)
            if int(baseline["current_version"]) != int(expected_baseline_version):
                raise ValueError("配置基线版本已变化，请刷新后重新核对")
            if int(baseline["review_current_version"]) != int(expected_review_version):
                raise ValueError("配置基线专业复核版本已变化，请刷新后重新核对")
            current_support_version = int(existing["current_version"]) if existing else 0
            if current_support_version != int(expected_support_version):
                raise ValueError("签字支持映射版本已变化，请刷新后重新核对")

            support_id = (
                existing["support_id"]
                if existing
                else stable_id("cwbasesupport", project_id, baseline_id, signoff_code)
            )
            support_version_no = current_support_version + 1
            support_version_id = stable_id(
                "cwbasesupportv",
                support_id,
                support_version_no,
                baseline["review_version_id"],
                support_disposition,
                hashlib.sha256(scope.encode("utf-8")).hexdigest(),
                hashlib.sha256(limits.encode("utf-8")).hexdigest(),
            )
            values = (
                baseline["review_id"],
                baseline["review_version_id"],
                baseline["review_current_version"],
                baseline["current_version"],
                baseline["content_hash"],
                support_disposition,
                scope,
                limits,
                actor,
                role,
                reason,
            )
            if existing:
                connection.execute(
                    """
                    UPDATE certification_project_configuration_baseline_signoff_supports SET
                        review_id=?,review_version_id=?,review_version_no=?,
                        baseline_version_no=?,baseline_content_hash=?,
                        support_disposition=?,support_scope=?,limitations=?,mapped_by=?,
                        professional_role=?,reason=?,current_version=?,updated_at=?
                    WHERE support_id=?
                    """,
                    (*values, support_version_no, timestamp, support_id),
                )
            else:
                connection.execute(
                    """
                    INSERT INTO certification_project_configuration_baseline_signoff_supports(
                        support_id,baseline_id,project_id,signoff_code,review_id,
                        review_version_id,review_version_no,baseline_version_no,
                        baseline_content_hash,support_disposition,support_scope,limitations,
                        mapped_by,professional_role,reason,current_version,created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?)
                    """,
                    (
                        support_id,
                        baseline_id,
                        project_id,
                        signoff_code,
                        *values,
                        timestamp,
                        timestamp,
                    ),
                )
            connection.execute(
                """
                INSERT INTO certification_project_configuration_baseline_signoff_support_versions(
                    support_version_id,support_id,baseline_id,project_id,signoff_code,
                    version_no,review_id,review_version_id,review_version_no,
                    baseline_version_no,baseline_content_hash,support_disposition,
                    support_scope,limitations,mapped_by,professional_role,reason,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    support_version_id,
                    support_id,
                    baseline_id,
                    project_id,
                    signoff_code,
                    support_version_no,
                    *values,
                    timestamp,
                ),
            )
            connection.execute(
                "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                (timestamp, project_id),
            )
            before = (
                {
                    **existing,
                    "version_no": int(existing["current_version"]),
                }
                if existing
                else None
            )
            after = {
                "support_id": support_id,
                "version_no": support_version_no,
                "baseline_id": baseline_id,
                "signoff_code": signoff_code,
                "review_id": baseline["review_id"],
                "review_version_id": baseline["review_version_id"],
                "review_version_no": int(baseline["review_current_version"]),
                "baseline_version_no": int(baseline["current_version"]),
                "baseline_content_hash": baseline["content_hash"],
                "support_disposition": support_disposition,
                "support_scope": scope,
                "limitations": limits,
                "professional_role": role,
            }
            self.database.audit(
                stable_id(
                    "cwaudit",
                    "certification_project_configuration_baseline_signoff_support_mapped",
                    support_id,
                    support_version_no,
                ),
                "certification_project_configuration_baseline_signoff_support_mapped",
                actor,
                "certification_project_configuration_baseline_signoff_support",
                support_id,
                (
                    self._configuration_baseline_signoff_support_audit_snapshot(before)
                    if before
                    else {}
                ),
                self._configuration_baseline_signoff_support_audit_snapshot(after),
                {
                    "reason_hash": hashlib.sha256(reason.encode("utf-8")).hexdigest(),
                    "identity_verified": False,
                    "technical_signoff_completed": False,
                    "gate_approved": False,
                    "upstream_write": False,
                    "external_write": False,
                },
                connection=connection,
            )
        return self.certification_project_detail(project_id)

    @staticmethod
    def _configuration_baseline_change_audit_snapshot(
        assessment: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "change_id": assessment["change_id"],
            "version_no": int(assessment["version_no"]),
            "baseline_id": assessment["baseline_id"],
            "from_version_no": int(assessment["from_version_no"]),
            "to_version_no": int(assessment["to_version_no"]),
            "from_content_hash": assessment["from_content_hash"],
            "to_content_hash": assessment["to_content_hash"],
            "impact_disposition": assessment["impact_disposition"],
            "change_summary_hash": hashlib.sha256(
                assessment["change_summary"].encode("utf-8")
            ).hexdigest(),
            "verification_plan_hash": hashlib.sha256(
                assessment["verification_plan"].encode("utf-8")
            ).hexdigest(),
            "professional_role_hash": hashlib.sha256(
                assessment["professional_role"].encode("utf-8")
            ).hexdigest(),
            "impact_area_count": len(assessment["impact_areas"]),
            "affected_model_count": len(assessment["affected_models"]),
            "evidence_count": len(assessment["evidence_refs"]),
            "evidence_hash": hashlib.sha256(
                json_dump(assessment["evidence_refs"]).encode("utf-8")
            ).hexdigest(),
        }

    def assess_certification_project_configuration_baseline_change(
        self,
        project_id: str,
        *,
        baseline_id: str,
        impact_disposition: str,
        change_summary: str,
        impact_areas: list[str],
        affected_models: list[str],
        verification_plan: str,
        evidence_refs: list[Any],
        expected_project_updated_at: str,
        expected_baseline_version: int,
        expected_from_content_hash: str,
        expected_to_content_hash: str,
        expected_assessment_version: int,
        actor: str,
        professional_role: str,
        reason: str,
        confirm_adjacent_versions_compared: bool,
        acknowledge_not_signoff_or_gate: bool,
    ) -> dict[str, Any]:
        if confirm_adjacent_versions_compared is not True:
            raise ValueError("记录配置变更前必须确认已逐项核对相邻版本")
        if acknowledge_not_signoff_or_gate is not True:
            raise ValueError("必须确认变更影响说明不完成技术签字或 Gate")
        if not re.fullmatch(r"cwbase_[0-9a-f]{20}", baseline_id):
            raise KeyError("configuration_baseline_not_found")
        if impact_disposition not in CONFIGURATION_BASELINE_CHANGE_DISPOSITIONS:
            raise ValueError("配置变更影响处置无效")
        actor, reason = clean_control_actor(actor, reason)
        role = safe_excerpt(professional_role, 160)
        summary = safe_excerpt(change_summary, 2000)
        plan = safe_excerpt(verification_plan, 2000)
        if len(role) < 2:
            raise ValueError("配置变更影响说明需要明确专业角色")
        if len(summary) < 8 or len(plan) < 8:
            raise ValueError("配置变更摘要与验证计划均至少需要 8 个字符")
        if not isinstance(impact_areas, list) or not 1 <= len(impact_areas) <= 10:
            raise ValueError("配置变更必须选择 1-10 个影响范围")
        cleaned_areas: list[str] = []
        for value in impact_areas:
            area = safe_excerpt(value, 80)
            if area not in CONFIGURATION_BASELINE_CHANGE_IMPACT_AREAS:
                raise ValueError("配置变更影响范围无效")
            if area in cleaned_areas:
                raise ValueError("配置变更影响范围不能重复")
            cleaned_areas.append(area)
        if not isinstance(affected_models, list) or not 1 <= len(affected_models) <= 20:
            raise ValueError("配置变更必须选择 1-20 个受影响型号")
        evidence = self._resolve_project_evidence_refs(evidence_refs)
        if not evidence:
            raise ValueError("配置变更影响说明至少需要一条 HTTPS 证据")
        if impact_disposition == "no_identified_impact" and not any(
            item["evidence_status"] == "confirmed" for item in evidence
        ):
            raise ValueError("无已识别影响的结论至少需要一条 confirmed 证据")
        evidence_json = json_dump(evidence)
        timestamp = control_now_iso()

        with self.database.transaction() as connection:
            project = self._active_project_row(connection, project_id)
            baseline = connection.execute(
                """
                SELECT * FROM certification_project_configuration_baselines
                WHERE baseline_id=? AND project_id=?
                """,
                (baseline_id, project_id),
            ).fetchone()
            if not baseline:
                raise KeyError("configuration_baseline_not_found")
            current_version_no = int(baseline["current_version"])
            if current_version_no < 2:
                raise ValueError("配置基线至少需要两个版本才能记录变更影响")
            version_rows = connection.execute(
                """
                SELECT version_no,content_hash,model_scope_json
                FROM certification_project_configuration_baseline_versions
                WHERE baseline_id=? AND project_id=? AND version_no IN (?,?)
                ORDER BY version_no
                """,
                (baseline_id, project_id, current_version_no - 1, current_version_no),
            ).fetchall()
            if len(version_rows) != 2:
                raise ValueError("配置基线相邻版本不完整，不能记录变更影响")
            previous_version, current_version = version_rows
            from_version_no = int(previous_version["version_no"])
            to_version_no = int(current_version["version_no"])
            change_id = stable_id(
                "cwbasechange",
                project_id,
                baseline_id,
                from_version_no,
                to_version_no,
            )
            existing_row = connection.execute(
                """
                SELECT * FROM certification_project_configuration_baseline_changes
                WHERE change_id=? AND project_id=?
                """,
                (change_id, project_id),
            ).fetchone()
            existing = dict(existing_row) if existing_row else None
            allowed_models = {
                *json_load(previous_version["model_scope_json"], []),
                *json_load(current_version["model_scope_json"], []),
            }
            cleaned_models: list[str] = []
            for value in affected_models:
                model = safe_excerpt(value, 160)
                if not model or model not in allowed_models:
                    raise ValueError("受影响型号必须来自相邻基线版本的型号范围")
                if model in cleaned_models:
                    raise ValueError("配置变更受影响型号不能重复")
                cleaned_models.append(model)
            area_json = json_dump(cleaned_areas)
            model_json = json_dump(cleaned_models)
            if (
                existing
                and existing["from_content_hash"] == expected_from_content_hash
                and existing["to_content_hash"] == expected_to_content_hash
                and existing["impact_disposition"] == impact_disposition
                and existing["change_summary"] == summary
                and existing["impact_areas_json"] == area_json
                and existing["affected_models_json"] == model_json
                and existing["verification_plan"] == plan
                and existing["evidence_refs_json"] == evidence_json
                and existing["assessed_by"] == actor
                and existing["professional_role"] == role
                and existing["reason"] == reason
            ):
                return self.certification_project_detail(project_id)
            self._assert_expected_updated_at(project, expected_project_updated_at)
            if current_version_no != int(expected_baseline_version):
                raise ValueError("配置基线版本已变化，请刷新后重新核对")
            if (
                previous_version["content_hash"] != expected_from_content_hash
                or current_version["content_hash"] != expected_to_content_hash
            ):
                raise ValueError("配置基线版本内容已变化，请刷新后重新核对")
            current_assessment_version = (
                int(existing["current_version"]) if existing else 0
            )
            if current_assessment_version != int(expected_assessment_version):
                raise ValueError("配置变更影响说明版本已变化，请刷新后重新核对")
            assessment_version = current_assessment_version + 1
            change_version_id = stable_id(
                "cwbasechangev",
                change_id,
                assessment_version,
                impact_disposition,
                hashlib.sha256(summary.encode("utf-8")).hexdigest(),
                hashlib.sha256(plan.encode("utf-8")).hexdigest(),
                hashlib.sha256(evidence_json.encode("utf-8")).hexdigest(),
            )
            values = (
                impact_disposition,
                summary,
                area_json,
                model_json,
                plan,
                evidence_json,
                actor,
                role,
                reason,
            )
            if existing:
                connection.execute(
                    """
                    UPDATE certification_project_configuration_baseline_changes SET
                        impact_disposition=?,change_summary=?,impact_areas_json=?,
                        affected_models_json=?,verification_plan=?,evidence_refs_json=?,
                        assessed_by=?,professional_role=?,reason=?,current_version=?,
                        updated_at=?
                    WHERE change_id=?
                    """,
                    (*values, assessment_version, timestamp, change_id),
                )
            else:
                connection.execute(
                    """
                    INSERT INTO certification_project_configuration_baseline_changes(
                        change_id,baseline_id,project_id,from_version_no,to_version_no,
                        from_content_hash,to_content_hash,impact_disposition,change_summary,
                        impact_areas_json,affected_models_json,verification_plan,
                        evidence_refs_json,assessed_by,professional_role,reason,
                        current_version,created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?)
                    """,
                    (
                        change_id,
                        baseline_id,
                        project_id,
                        from_version_no,
                        to_version_no,
                        previous_version["content_hash"],
                        current_version["content_hash"],
                        *values,
                        timestamp,
                        timestamp,
                    ),
                )
            connection.execute(
                """
                INSERT INTO certification_project_configuration_baseline_change_versions(
                    change_version_id,change_id,baseline_id,project_id,version_no,
                    from_version_no,to_version_no,from_content_hash,to_content_hash,
                    impact_disposition,change_summary,impact_areas_json,
                    affected_models_json,verification_plan,evidence_refs_json,
                    assessed_by,professional_role,reason,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    change_version_id,
                    change_id,
                    baseline_id,
                    project_id,
                    assessment_version,
                    from_version_no,
                    to_version_no,
                    previous_version["content_hash"],
                    current_version["content_hash"],
                    *values,
                    timestamp,
                ),
            )
            connection.execute(
                "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                (timestamp, project_id),
            )
            after = {
                "change_id": change_id,
                "version_no": assessment_version,
                "baseline_id": baseline_id,
                "from_version_no": from_version_no,
                "to_version_no": to_version_no,
                "from_content_hash": previous_version["content_hash"],
                "to_content_hash": current_version["content_hash"],
                "impact_disposition": impact_disposition,
                "change_summary": summary,
                "impact_areas": cleaned_areas,
                "affected_models": cleaned_models,
                "verification_plan": plan,
                "evidence_refs": evidence,
                "professional_role": role,
            }
            before = (
                {
                    "change_id": existing["change_id"],
                    "version_no": int(existing["current_version"]),
                    "baseline_id": existing["baseline_id"],
                    "from_version_no": int(existing["from_version_no"]),
                    "to_version_no": int(existing["to_version_no"]),
                    "from_content_hash": existing["from_content_hash"],
                    "to_content_hash": existing["to_content_hash"],
                    "impact_disposition": existing["impact_disposition"],
                    "change_summary": existing["change_summary"],
                    "impact_areas": json_load(existing["impact_areas_json"], []),
                    "affected_models": json_load(existing["affected_models_json"], []),
                    "verification_plan": existing["verification_plan"],
                    "evidence_refs": json_load(existing["evidence_refs_json"], []),
                    "professional_role": existing["professional_role"],
                }
                if existing
                else None
            )
            self.database.audit(
                stable_id(
                    "cwaudit",
                    "certification_project_configuration_baseline_change_assessed",
                    change_id,
                    assessment_version,
                ),
                "certification_project_configuration_baseline_change_assessed",
                actor,
                "certification_project_configuration_baseline_change",
                change_id,
                (
                    self._configuration_baseline_change_audit_snapshot(before)
                    if before
                    else {}
                ),
                self._configuration_baseline_change_audit_snapshot(after),
                {
                    "reason_hash": hashlib.sha256(reason.encode("utf-8")).hexdigest(),
                    "adjacent_versions_only": True,
                    "automatic_diff": False,
                    "control_signoff_completed": False,
                    "gate_changed": False,
                    "upstream_write": False,
                    "external_write": False,
                },
                connection=connection,
            )
        return self.certification_project_detail(project_id)

    def _project_configuration_baselines(
        self, project_id: str
    ) -> tuple[list[dict[str, Any]], dict[str, int]]:
        baseline_rows = self.database.query(
            """
            SELECT * FROM certification_project_configuration_baselines
            WHERE project_id=? ORDER BY updated_at DESC,baseline_id
            """,
            (project_id,),
        )
        if not baseline_rows:
            return [], {
                "total": 0,
                "draft": 0,
                "ready_for_review": 0,
                "stale_or_partial": 0,
                "pending_technical_review": 0,
                "accepted_current": 0,
                "rejected_current": 0,
                "review_stale": 0,
                "controlled_artifact_refs": 0,
                "baselines_with_controlled_artifacts": 0,
                "version_transitions": 0,
                "assessed_transitions": 0,
                "pending_current_transition": 0,
                "current_followup_required": 0,
                "signoff_support_mappings": 0,
                "current_signoff_supports": 0,
                "current_signoff_non_supports": 0,
                "current_signoff_followups": 0,
                "signoff_support_stale": 0,
            }
        version_rows = self.database.query(
            """
            SELECT * FROM certification_project_configuration_baseline_versions
            WHERE project_id=? ORDER BY baseline_id,version_no DESC
            """,
            (project_id,),
        )
        ref_rows = self.database.query(
            """
            SELECT ref.version_id,ref.item_id,snapshot.snapshot_id,
                   snapshot.source_id,registry.display_name AS source_display_name,
                   snapshot.created_at,
                   successor.snapshot_id AS successor_id,
                   review.disposition
            FROM certification_project_configuration_baseline_record_refs AS ref
            JOIN structured_source_record_evidence_snapshots AS snapshot
              ON snapshot.snapshot_id=ref.snapshot_id
            JOIN structured_source_registry AS registry
              ON registry.source_id=snapshot.source_id
            LEFT JOIN structured_source_record_evidence_snapshots AS successor
              ON successor.supersedes_snapshot_id=snapshot.snapshot_id
            LEFT JOIN certification_project_record_evidence_reviews AS review
              ON review.project_id=ref.project_id
             AND review.snapshot_id=snapshot.snapshot_id
            WHERE ref.project_id=?
            ORDER BY ref.version_id,ref.item_id,snapshot.created_at,snapshot.snapshot_id
            """,
            (project_id,),
        )
        artifact_rows = self.database.query(
            """
            SELECT artifact_ref_id,version_id,artifact_kind,document_title,
                   document_identifier,revision,source_url,evidence_status,
                   applicability_note,created_at
            FROM certification_project_configuration_baseline_artifact_refs
            WHERE project_id=?
            ORDER BY version_id,artifact_kind,document_identifier,revision
            """,
            (project_id,),
        )
        review_rows = self.database.query(
            """
            SELECT * FROM certification_project_configuration_baseline_reviews
            WHERE project_id=? ORDER BY updated_at DESC,review_id
            """,
            (project_id,),
        )
        review_version_rows = self.database.query(
            """
            SELECT *
            FROM certification_project_configuration_baseline_review_versions
            WHERE project_id=? ORDER BY review_id,version_no DESC
            """,
            (project_id,),
        )
        change_rows = self.database.query(
            """
            SELECT *
            FROM certification_project_configuration_baseline_changes
            WHERE project_id=?
            ORDER BY baseline_id,to_version_no DESC,updated_at DESC,change_id
            """,
            (project_id,),
        )
        change_version_rows = self.database.query(
            """
            SELECT *
            FROM certification_project_configuration_baseline_change_versions
            WHERE project_id=?
            ORDER BY change_id,version_no DESC
            """,
            (project_id,),
        )
        support_rows = self.database.query(
            """
            SELECT support.*,signoff.signoff_label,signoff.status AS signoff_status
            FROM certification_project_configuration_baseline_signoff_supports AS support
            JOIN certification_project_signoffs AS signoff
              ON signoff.project_id=support.project_id
             AND signoff.signoff_code=support.signoff_code
            WHERE support.project_id=?
            ORDER BY support.baseline_id,signoff.rowid,support.updated_at DESC
            """,
            (project_id,),
        )
        support_version_rows = self.database.query(
            """
            SELECT *
            FROM certification_project_configuration_baseline_signoff_support_versions
            WHERE project_id=?
            ORDER BY support_id,version_no DESC
            """,
            (project_id,),
        )
        refs_by_version_item: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for row in ref_rows:
            if row["successor_id"]:
                disposition = "superseded"
            elif row["disposition"] in {"adopted", "rejected"}:
                disposition = row["disposition"]
            else:
                disposition = "missing"
            ref = {
                "snapshot_id": row["snapshot_id"],
                "source_id": row["source_id"],
                "source_display_name": row["source_display_name"],
                "created_at": row["created_at"],
                "is_current": not bool(row["successor_id"]),
                "project_disposition": disposition,
                "eligible": not bool(row["successor_id"])
                and disposition == "adopted",
            }
            refs_by_version_item.setdefault(
                (row["version_id"], row["item_id"]), []
            ).append(ref)

        artifacts_by_version: dict[str, list[dict[str, Any]]] = {}
        for row in artifact_rows:
            artifacts_by_version.setdefault(row["version_id"], []).append(row)

        versions_by_baseline: dict[str, list[dict[str, Any]]] = {}
        for row in version_rows:
            items = json_load(row["items_json"], [])
            controlled_artifacts = artifacts_by_version.get(row["version_id"], [])
            normalized_items = []
            all_refs: list[dict[str, Any]] = []
            for item in items:
                refs = refs_by_version_item.get(
                    (row["version_id"], item["item_id"]), []
                )
                all_refs.extend(refs)
                normalized_items.append(
                    {
                        "item_id": item["item_id"],
                        "category": item["category"],
                        "item_name": item["item_name"],
                        "declared_value": item["declared_value"],
                        "note": item.get("note", ""),
                        "snapshot_refs": refs,
                    }
                )
            if not all_refs:
                evidence_state = "unlinked"
            else:
                eligible_count = sum(1 for ref in all_refs if ref["eligible"])
                if eligible_count == len(all_refs):
                    evidence_state = "ready"
                elif eligible_count == 0:
                    evidence_state = "stale"
                else:
                    evidence_state = "partial"
            if not controlled_artifacts:
                controlled_artifact_state = "unlinked"
            elif all(
                artifact["evidence_status"] == "confirmed"
                for artifact in controlled_artifacts
            ):
                controlled_artifact_state = "ready"
            else:
                controlled_artifact_state = "partial"
            normalized = {
                "version_id": row["version_id"],
                "baseline_id": row["baseline_id"],
                "project_id": row["project_id"],
                "version_no": row["version_no"],
                "baseline_name": row["baseline_name"],
                "model_scope": json_load(row["model_scope_json"], []),
                "review_status": row["review_status"],
                "items": normalized_items,
                "controlled_artifacts": controlled_artifacts,
                "content_hash": row["content_hash"],
                "changed_by": row["changed_by"],
                "reason": row["reason"],
                "created_at": row["created_at"],
                "evidence_state": evidence_state,
                "controlled_artifact_state": controlled_artifact_state,
            }
            versions_by_baseline.setdefault(row["baseline_id"], []).append(normalized)

        review_versions_by_review: dict[str, list[dict[str, Any]]] = {}
        for row in review_version_rows:
            normalized_review_version = {
                "review_version_id": row["review_version_id"],
                "review_id": row["review_id"],
                "baseline_id": row["baseline_id"],
                "project_id": row["project_id"],
                "version_no": row["version_no"],
                "baseline_version_no": row["baseline_version_no"],
                "baseline_content_hash": row["baseline_content_hash"],
                "decision": row["decision"],
                "conclusion": row["conclusion"],
                "evidence_refs": json_load(row["evidence_refs_json"], []),
                "reviewed_by": row["reviewed_by"],
                "professional_role": row["professional_role"],
                "reason": row["reason"],
                "created_at": row["created_at"],
            }
            review_versions_by_review.setdefault(row["review_id"], []).append(
                normalized_review_version
            )
        reviews_by_baseline: dict[str, dict[str, Any]] = {}
        for row in review_rows:
            versions = review_versions_by_review[row["review_id"]]
            reviews_by_baseline[row["baseline_id"]] = {
                **versions[0],
                "current_version": row["current_version"],
                "updated_at": row["updated_at"],
                "versions": versions,
            }

        change_versions_by_change: dict[str, list[dict[str, Any]]] = {}
        for row in change_version_rows:
            normalized_change_version = {
                "change_version_id": row["change_version_id"],
                "change_id": row["change_id"],
                "baseline_id": row["baseline_id"],
                "project_id": row["project_id"],
                "version_no": row["version_no"],
                "from_version_no": row["from_version_no"],
                "to_version_no": row["to_version_no"],
                "from_content_hash": row["from_content_hash"],
                "to_content_hash": row["to_content_hash"],
                "impact_disposition": row["impact_disposition"],
                "change_summary": row["change_summary"],
                "impact_areas": json_load(row["impact_areas_json"], []),
                "affected_models": json_load(row["affected_models_json"], []),
                "verification_plan": row["verification_plan"],
                "evidence_refs": json_load(row["evidence_refs_json"], []),
                "assessed_by": row["assessed_by"],
                "professional_role": row["professional_role"],
                "reason": row["reason"],
                "created_at": row["created_at"],
            }
            change_versions_by_change.setdefault(row["change_id"], []).append(
                normalized_change_version
            )
        changes_by_baseline: dict[str, list[dict[str, Any]]] = {}
        for row in change_rows:
            versions = change_versions_by_change[row["change_id"]]
            changes_by_baseline.setdefault(row["baseline_id"], []).append(
                {
                    **versions[0],
                    "current_version": row["current_version"],
                    "updated_at": row["updated_at"],
                    "versions": versions,
                }
            )

        support_versions_by_support: dict[str, list[dict[str, Any]]] = {}
        for row in support_version_rows:
            normalized_support_version = {
                "support_version_id": row["support_version_id"],
                "support_id": row["support_id"],
                "baseline_id": row["baseline_id"],
                "project_id": row["project_id"],
                "signoff_code": row["signoff_code"],
                "version_no": row["version_no"],
                "review_id": row["review_id"],
                "review_version_id": row["review_version_id"],
                "review_version_no": row["review_version_no"],
                "baseline_version_no": row["baseline_version_no"],
                "baseline_content_hash": row["baseline_content_hash"],
                "support_disposition": row["support_disposition"],
                "support_scope": row["support_scope"],
                "limitations": row["limitations"],
                "mapped_by": row["mapped_by"],
                "professional_role": row["professional_role"],
                "reason": row["reason"],
                "created_at": row["created_at"],
            }
            support_versions_by_support.setdefault(row["support_id"], []).append(
                normalized_support_version
            )
        supports_by_baseline: dict[str, list[dict[str, Any]]] = {}
        for row in support_rows:
            versions = support_versions_by_support[row["support_id"]]
            supports_by_baseline.setdefault(row["baseline_id"], []).append(
                {
                    **versions[0],
                    "signoff_label": row["signoff_label"],
                    "signoff_status": row["signoff_status"],
                    "current_version": row["current_version"],
                    "updated_at": row["updated_at"],
                    "versions": versions,
                }
            )

        baselines: list[dict[str, Any]] = []
        for baseline in baseline_rows:
            versions = versions_by_baseline[baseline["baseline_id"]]
            current = next(
                version
                for version in versions
                if version["version_no"] == baseline["current_version"]
            )
            technical_review = reviews_by_baseline.get(baseline["baseline_id"])
            if technical_review:
                technical_review = {
                    **technical_review,
                    "binding_state": (
                        "current"
                        if int(technical_review["baseline_version_no"])
                        == int(baseline["current_version"])
                        and technical_review["baseline_content_hash"]
                        == current["content_hash"]
                        and current["evidence_state"] == "ready"
                        and current["controlled_artifact_state"] == "ready"
                        else "stale"
                    ),
                }
            change_assessments = changes_by_baseline.get(baseline["baseline_id"], [])
            previous = next(
                (
                    version
                    for version in versions
                    if int(version["version_no"])
                    == int(baseline["current_version"]) - 1
                ),
                None,
            )
            current_change_assessment = next(
                (
                    assessment
                    for assessment in change_assessments
                    if previous
                    and int(assessment["to_version_no"])
                    == int(baseline["current_version"])
                    and assessment["from_content_hash"] == previous["content_hash"]
                    and assessment["to_content_hash"] == current["content_hash"]
                ),
                None,
            )
            signoff_supports = []
            for support in supports_by_baseline.get(baseline["baseline_id"], []):
                binding_state = (
                    "current"
                    if technical_review
                    and technical_review["binding_state"] == "current"
                    and support["review_id"] == technical_review["review_id"]
                    and support["review_version_id"]
                    == technical_review["review_version_id"]
                    and int(support["review_version_no"])
                    == int(technical_review["current_version"])
                    and int(support["baseline_version_no"])
                    == int(baseline["current_version"])
                    and support["baseline_content_hash"] == current["content_hash"]
                    else "stale"
                )
                signoff_supports.append(
                    {**support, "binding_state": binding_state}
                )
            baselines.append(
                {
                    **current,
                    "current_version": baseline["current_version"],
                    "updated_at": baseline["updated_at"],
                    "versions": versions,
                    "technical_review": technical_review,
                    "change_assessments": change_assessments,
                    "current_change_assessment": current_change_assessment,
                    "signoff_supports": signoff_supports,
                }
            )
        return baselines, {
            "total": len(baselines),
            "draft": sum(
                1 for item in baselines if item["review_status"] == "draft"
            ),
            "ready_for_review": sum(
                1
                for item in baselines
                if item["review_status"] == "ready_for_review"
            ),
            "stale_or_partial": sum(
                1
                for item in baselines
                if item["evidence_state"] in {"stale", "partial"}
            ),
            "pending_technical_review": sum(
                1
                for item in baselines
                if item["review_status"] == "ready_for_review"
                and item["evidence_state"] == "ready"
                and item["controlled_artifact_state"] == "ready"
                and (
                    not item["technical_review"]
                    or item["technical_review"]["binding_state"] == "stale"
                )
            ),
            "accepted_current": sum(
                1
                for item in baselines
                if item["technical_review"]
                and item["technical_review"]["binding_state"] == "current"
                and item["technical_review"]["decision"] == "accepted"
            ),
            "rejected_current": sum(
                1
                for item in baselines
                if item["technical_review"]
                and item["technical_review"]["binding_state"] == "current"
                and item["technical_review"]["decision"] == "rejected"
            ),
            "review_stale": sum(
                1
                for item in baselines
                if item["technical_review"]
                    and item["technical_review"]["binding_state"] == "stale"
            ),
            "controlled_artifact_refs": sum(
                len(item["controlled_artifacts"]) for item in baselines
            ),
            "baselines_with_controlled_artifacts": sum(
                bool(item["controlled_artifacts"]) for item in baselines
            ),
            "version_transitions": sum(
                max(0, int(item["current_version"]) - 1) for item in baselines
            ),
            "assessed_transitions": sum(
                len(item["change_assessments"]) for item in baselines
            ),
            "pending_current_transition": sum(
                1
                for item in baselines
                if int(item["current_version"]) > 1
                and not item["current_change_assessment"]
            ),
            "current_followup_required": sum(
                1
                for item in baselines
                if item["current_change_assessment"]
                and item["current_change_assessment"]["impact_disposition"]
                != "no_identified_impact"
            ),
            "signoff_support_mappings": sum(
                len(item["signoff_supports"]) for item in baselines
            ),
            "current_signoff_supports": sum(
                1
                for item in baselines
                for support in item["signoff_supports"]
                if support["binding_state"] == "current"
                and support["support_disposition"] == "supports"
            ),
            "current_signoff_non_supports": sum(
                1
                for item in baselines
                for support in item["signoff_supports"]
                if support["binding_state"] == "current"
                and support["support_disposition"] == "does_not_support"
            ),
            "current_signoff_followups": sum(
                1
                for item in baselines
                for support in item["signoff_supports"]
                if support["binding_state"] == "current"
                and support["support_disposition"] == "needs_followup"
            ),
            "signoff_support_stale": sum(
                1
                for item in baselines
                for support in item["signoff_supports"]
                if support["binding_state"] == "stale"
            ),
        }

    def _project_work_plan(
        self, project_id: str
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        rows = self.database.query(
            """
            SELECT * FROM certification_project_work_items
            WHERE project_id=?
            ORDER BY sequence_no,
                     CASE WHEN due_date='' THEN 1 ELSE 0 END,
                     due_date,created_at,work_item_id
            """,
            (project_id,),
        )
        version_rows = self.database.query(
            """
            SELECT * FROM certification_project_work_item_versions
            WHERE project_id=?
            ORDER BY work_item_id,version_no DESC
            """,
            (project_id,),
        )
        versions_by_id: dict[str, list[dict[str, Any]]] = {}
        for version in version_rows:
            versions_by_id.setdefault(version["work_item_id"], []).append(
                decode_certification_project_work_item_version(version)
            )
        status_by_id = {row["work_item_id"]: row["status"] for row in rows}
        items: list[dict[str, Any]] = []
        for row in rows:
            versions = versions_by_id.get(row["work_item_id"], [])
            if not versions:
                raise RuntimeError("project_work_item_version_missing")
            dependency_ids = json_load(row["dependency_ids_json"], [])
            blocking_dependency_ids = [
                dependency_id
                for dependency_id in dependency_ids
                if status_by_id.get(dependency_id) != "completed"
            ]
            items.append(
                {
                    **versions[0],
                    "current_version": row["current_version"],
                    "updated_at": row["updated_at"],
                    "dependencies_ready": not blocking_dependency_ids,
                    "blocking_dependency_ids": blocking_dependency_ids,
                    "versions": versions,
                }
            )
        open_items = [
            item for item in items if item["status"] not in {"completed", "cancelled"}
        ]
        today = date.today().isoformat()
        status_priority = {
            "blocked": 0,
            "in_progress": 1,
            "ready_for_review": 2,
            "planned": 3,
        }
        next_action = min(
            open_items,
            key=lambda item: (
                0 if item["status"] == "blocked" or item["dependencies_ready"] else 1,
                status_priority.get(item["status"], 9),
                item["sequence_no"],
                item["due_date"] or "9999-12-31",
                item["work_item_id"],
            ),
            default=None,
        )
        summary = {
            "total": len(items),
            "open": len(open_items),
            "planned": sum(item["status"] == "planned" for item in items),
            "in_progress": sum(item["status"] == "in_progress" for item in items),
            "blocked": sum(item["status"] == "blocked" for item in items),
            "ready_for_review": sum(
                item["status"] == "ready_for_review" for item in items
            ),
            "completed": sum(item["status"] == "completed" for item in items),
            "cancelled": sum(item["status"] == "cancelled" for item in items),
            "overdue": sum(
                bool(item["due_date"])
                and item["due_date"] < today
                and item["status"] not in {"completed", "cancelled"}
                for item in items
            ),
            "next_action_item_id": (
                next_action["work_item_id"] if next_action else None
            ),
        }
        return items, summary

    def _project_nonconformities(
        self, project_id: str
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        rows = self.database.query(
            """
            SELECT * FROM certification_project_nonconformities
            WHERE project_id=?
            ORDER BY CASE status WHEN 'closed' THEN 1 ELSE 0 END,
                     CASE severity
                       WHEN 'critical' THEN 0 WHEN 'high' THEN 1
                       WHEN 'medium' THEN 2 WHEN 'low' THEN 3 ELSE 4 END,
                     CASE WHEN target_date='' THEN 1 ELSE 0 END,
                     target_date,created_at,nonconformity_id
            """,
            (project_id,),
        )
        version_rows = self.database.query(
            """
            SELECT * FROM certification_project_nonconformity_versions
            WHERE project_id=?
            ORDER BY nonconformity_id,version_no DESC
            """,
            (project_id,),
        )
        work_item_rows = self.database.query(
            """
            SELECT work_item_id,title,owner,status,due_date,updated_at
            FROM certification_project_work_items
            WHERE project_id=?
            """,
            (project_id,),
        )
        work_items_by_id = {
            row["work_item_id"]: row for row in work_item_rows
        }
        versions_by_id: dict[str, list[dict[str, Any]]] = {}
        for version in version_rows:
            versions_by_id.setdefault(version["nonconformity_id"], []).append(
                decode_certification_project_nonconformity_version(version)
            )
        items: list[dict[str, Any]] = []
        for row in rows:
            versions = versions_by_id.get(row["nonconformity_id"], [])
            if not versions:
                raise RuntimeError("project_nonconformity_version_missing")
            current = versions[0]
            corrective_work_items = [
                work_items_by_id[item_id]
                for item_id in current["corrective_work_item_ids"]
                if item_id in work_items_by_id
            ]
            corrective_actions_complete = bool(corrective_work_items) and all(
                item["status"] == "completed" for item in corrective_work_items
            )
            confirmed_verification_evidence = any(
                evidence.get("evidence_status") == "confirmed"
                for evidence in current["verification_evidence_refs"]
            )
            closure_gate = {
                "root_cause_confirmed": current["root_cause_state"] == "confirmed",
                "corrective_actions_linked": bool(corrective_work_items),
                "corrective_actions_completed": corrective_actions_complete,
                "verification_summary_present": len(current["verification_summary"]) >= 8,
                "confirmed_verification_evidence": confirmed_verification_evidence,
            }
            closure_gate["ready_for_closure"] = all(closure_gate.values())
            items.append(
                {
                    **current,
                    "current_version": row["current_version"],
                    "updated_at": row["updated_at"],
                    "corrective_work_items": corrective_work_items,
                    "closure_gate": closure_gate,
                    "versions": versions,
                }
            )
        today = date.today().isoformat()
        summary = {
            "total": len(items),
            "open": sum(item["status"] != "closed" for item in items),
            "analysis_in_progress": sum(
                item["status"] == "analysis_in_progress" for item in items
            ),
            "corrective_action_in_progress": sum(
                item["status"] == "corrective_action_in_progress" for item in items
            ),
            "verification_pending": sum(
                item["status"] == "verification_pending" for item in items
            ),
            "closed": sum(item["status"] == "closed" for item in items),
            "overdue": sum(
                bool(item["target_date"])
                and item["target_date"] < today
                and item["status"] != "closed"
                for item in items
            ),
        }
        return items, summary

    def _project_test_execution(
        self, project_id: str
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        plan_rows = self.database.query(
            """
            SELECT * FROM certification_project_test_plans
            WHERE project_id=?
            ORDER BY CASE status
                       WHEN 'in_execution' THEN 0 WHEN 'scheduled' THEN 1
                       WHEN 'ready_for_review' THEN 2 WHEN 'draft' THEN 3
                       WHEN 'closed' THEN 4 ELSE 5 END,
                     CASE WHEN planned_start_date='' THEN 1 ELSE 0 END,
                     planned_start_date,created_at,test_plan_id
            """,
            (project_id,),
        )
        plan_version_rows = self.database.query(
            """
            SELECT * FROM certification_project_test_plan_versions
            WHERE project_id=? ORDER BY test_plan_id,version_no DESC
            """,
            (project_id,),
        )
        run_rows = self.database.query(
            """
            SELECT * FROM certification_project_test_runs
            WHERE project_id=?
            ORDER BY test_plan_id,created_at,test_run_id
            """,
            (project_id,),
        )
        run_version_rows = self.database.query(
            """
            SELECT * FROM certification_project_test_run_versions
            WHERE project_id=? ORDER BY test_run_id,version_no DESC
            """,
            (project_id,),
        )
        baseline_rows = self.database.query(
            """
            SELECT baseline.baseline_id,baseline.current_version,
                   version.content_hash,version.review_status,
                   review.baseline_version_no AS reviewed_baseline_version_no,
                   review.baseline_content_hash AS reviewed_baseline_content_hash,
                   review.decision AS review_decision
            FROM certification_project_configuration_baselines AS baseline
            JOIN certification_project_configuration_baseline_versions AS version
              ON version.baseline_id=baseline.baseline_id
             AND version.version_no=baseline.current_version
            LEFT JOIN certification_project_configuration_baseline_reviews AS review
              ON review.baseline_id=baseline.baseline_id
             AND review.project_id=baseline.project_id
            WHERE baseline.project_id=?
            """,
            (project_id,),
        )
        baselines = {row["baseline_id"]: row for row in baseline_rows}
        plan_versions: dict[str, list[dict[str, Any]]] = {}
        for row in plan_version_rows:
            plan_versions.setdefault(row["test_plan_id"], []).append(
                decode_certification_project_test_plan_version(row)
            )
        run_versions: dict[str, list[dict[str, Any]]] = {}
        for row in run_version_rows:
            run_versions.setdefault(row["test_run_id"], []).append(
                decode_certification_project_test_run_version(row)
            )
        runs_by_plan: dict[str, list[dict[str, Any]]] = {}
        plan_rows_by_id = {row["test_plan_id"]: row for row in plan_rows}
        for row in run_rows:
            versions = run_versions.get(row["test_run_id"], [])
            if not versions:
                raise RuntimeError("project_test_run_version_missing")
            current = versions[0]
            plan = plan_rows_by_id.get(row["test_plan_id"])
            binding_state = (
                "current"
                if plan
                and current["plan_execution_fingerprint"]
                == plan["execution_fingerprint"]
                else "stale"
            )
            runs_by_plan.setdefault(row["test_plan_id"], []).append(
                {
                    **current,
                    "current_version": row["current_version"],
                    "updated_at": row["updated_at"],
                    "binding_state": binding_state,
                    "ncr_followup_required": (
                        current["status"] == "completed"
                        and current["result"] in {"fail", "partial"}
                    ),
                    "versions": versions,
                }
            )

        plans: list[dict[str, Any]] = []
        for row in plan_rows:
            versions = plan_versions.get(row["test_plan_id"], [])
            if not versions:
                raise RuntimeError("project_test_plan_version_missing")
            current = versions[0]
            baseline = baselines.get(row["baseline_id"])
            baseline_current = bool(
                baseline
                and int(baseline["current_version"]) == int(row["baseline_version_no"])
                and baseline["content_hash"] == row["baseline_content_hash"]
            )
            review_binding_current = bool(
                baseline_current
                and baseline.get("reviewed_baseline_version_no") is not None
                and int(baseline["reviewed_baseline_version_no"])
                == int(row["baseline_version_no"])
                and baseline["reviewed_baseline_content_hash"]
                == row["baseline_content_hash"]
            )
            review_state = (
                f"{baseline['review_decision']}_current"
                if review_binding_current
                else "stale"
                if baseline and baseline.get("review_decision")
                else "missing"
            )
            plan_runs = runs_by_plan.get(row["test_plan_id"], [])
            confirmed_plan_evidence = any(
                evidence.get("evidence_status") == "confirmed"
                for evidence in current["evidence_refs"]
            )
            close_gate = {
                "has_runs": bool(plan_runs),
                "has_completed_run": any(
                    run["status"] == "completed" for run in plan_runs
                ),
                "all_runs_terminal": bool(plan_runs)
                and all(run["status"] in {"completed", "aborted"} for run in plan_runs),
                "all_run_bindings_current": all(
                    run["binding_state"] == "current" for run in plan_runs
                ),
            }
            close_gate["ready_for_closure"] = all(close_gate.values())
            execution_gate = {
                "baseline_current": baseline_current,
                "baseline_ready_for_review": bool(
                    baseline_current and baseline["review_status"] == "ready_for_review"
                ),
                "baseline_technical_review_accepted": review_state == "accepted_current",
                "confirmed_plan_evidence": confirmed_plan_evidence,
                "status_allows_run": row["status"] in {"scheduled", "in_execution"},
            }
            execution_gate["ready_for_run"] = all(execution_gate.values())
            plans.append(
                {
                    **current,
                    "current_version": row["current_version"],
                    "updated_at": row["updated_at"],
                    "baseline_binding_state": "current" if baseline_current else "stale",
                    "baseline_review_state": review_state,
                    "execution_gate": execution_gate,
                    "close_gate": close_gate,
                    "runs": plan_runs,
                    "versions": versions,
                }
            )
        all_runs = [run for plan in plans for run in plan["runs"]]
        return plans, {
            "total_plans": len(plans),
            "open_plans": sum(
                plan["status"] not in {"closed", "cancelled"} for plan in plans
            ),
            "scheduled_or_running_plans": sum(
                plan["status"] in {"scheduled", "in_execution"} for plan in plans
            ),
            "closed_plans": sum(plan["status"] == "closed" for plan in plans),
            "stale_plan_bindings": sum(
                plan["baseline_binding_state"] == "stale" for plan in plans
            ),
            "total_runs": len(all_runs),
            "active_runs": sum(run["status"] == "in_progress" for run in all_runs),
            "completed_runs": sum(run["status"] == "completed" for run in all_runs),
            "failed_or_partial_runs": sum(
                run["status"] == "completed" and run["result"] in {"fail", "partial"}
                for run in all_runs
            ),
        }

    def _project_checklists(
        self,
        project_id: str,
        *,
        project_checklist_id: str | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, int]]:
        scope_filter = "WHERE pc.project_id=?"
        parameters: tuple[Any, ...] = (project_id,)
        row_limit = 51
        if project_checklist_id is not None:
            scope_filter += " AND pc.project_checklist_id=?"
            parameters = (project_id, project_checklist_id)
            row_limit = 1
        rows = self.database.query(
            f"""
            SELECT pc.*,
                   t.template_id AS chain_template_record_id,
                   v.template_version_id AS chain_template_version_id,
                   v.template_id AS chain_template_id,
                   v.version_no AS chain_version_no,
                   v.origin_draft_id AS chain_origin_draft_id,
                   v.origin_draft_version_id AS chain_origin_draft_version_id,
                   v.source_asset_id AS chain_source_asset_id,
                   v.source_asset_title AS chain_source_asset_title,
                   v.source_content_fingerprint AS chain_source_content_fingerprint,
                   v.title AS chain_title,
                   v.purpose AS chain_purpose,
                   v.intended_stage AS chain_intended_stage,
                   v.scope_note AS chain_scope_note,
                   v.maintainer_role AS chain_maintainer_role,
                   v.items_json AS chain_items_json,
                   v.item_count AS chain_item_count,
                   v.content_hash AS chain_content_hash,
                   v.status AS chain_status,
                   v.published_by AS chain_published_by,
                   v.publisher_role AS chain_publisher_role,
                   v.publication_reason AS chain_publication_reason,
                   v.published_at AS chain_published_at,
                   r.review_id AS chain_review_id,
                   r.draft_id AS chain_review_draft_id,
                   r.draft_version_id AS chain_review_draft_version_id,
                   r.draft_content_hash AS chain_review_draft_content_hash,
                   r.source_content_fingerprint AS chain_review_source_fingerprint,
                   r.decision AS chain_review_decision,
                   r.reviewer AS chain_reviewer,
                   r.reviewer_role AS chain_reviewer_role,
                   r.reason AS chain_review_reason,
                   r.published_template_id AS chain_published_template_id,
                   r.created_at AS chain_review_created_at
            FROM certification_project_checklists pc
            LEFT JOIN checklist_template_versions v
              ON v.template_version_id=pc.template_version_id
             AND v.template_id=pc.template_id
            LEFT JOIN checklist_templates t ON t.template_id=v.template_id
            LEFT JOIN checklist_template_review_decisions r
              ON r.review_id=v.review_id
            {scope_filter}
            ORDER BY pc.created_at,pc.project_checklist_id
            LIMIT {row_limit}
            """,
            parameters,
        )
        if len(rows) > 50:
            raise ValueError("项目 Checklist 数量超过当前回放上限，请停止新增并整理范围")
        project_checklists: list[dict[str, Any]] = []
        for row in rows:
            if (
                row["chain_template_record_id"] is None
                or row["chain_template_version_id"] is None
                or row["chain_review_id"] is None
            ):
                raise ValueError("项目 Checklist 的固定模板发布链不完整，请停止使用")
            version = {
                "template_id": row["chain_template_id"],
                "origin_draft_id": row["chain_origin_draft_id"],
                "origin_draft_version_id": row["chain_origin_draft_version_id"],
                "content_hash": row["chain_content_hash"],
                "source_content_fingerprint": row[
                    "chain_source_content_fingerprint"
                ],
                "published_by": row["chain_published_by"],
                "publisher_role": row["chain_publisher_role"],
                "publication_reason": row["chain_publication_reason"],
                "published_at": row["chain_published_at"],
            }
            review = {
                "published_template_id": row["chain_published_template_id"],
                "draft_id": row["chain_review_draft_id"],
                "draft_version_id": row["chain_review_draft_version_id"],
                "draft_content_hash": row["chain_review_draft_content_hash"],
                "source_content_fingerprint": row[
                    "chain_review_source_fingerprint"
                ],
                "decision": row["chain_review_decision"],
                "reviewer": row["chain_reviewer"],
                "reviewer_role": row["chain_reviewer_role"],
                "reason": row["chain_review_reason"],
                "created_at": row["chain_review_created_at"],
            }
            self._validate_checklist_template_publication_chain(version, review)
            expected_pairs = (
                (row["chain_template_version_id"], row["template_version_id"]),
                (row["chain_template_id"], row["template_id"]),
                (int(row["chain_version_no"]), int(row["template_version_no"])),
                (row["chain_content_hash"], row["template_content_hash"]),
                (row["chain_source_asset_id"], row["source_asset_id"]),
                (row["chain_source_asset_title"], row["source_asset_title"]),
                (row["chain_title"], row["title"]),
                (row["chain_purpose"], row["purpose"]),
                (row["chain_intended_stage"], row["intended_stage"]),
                (row["chain_scope_note"], row["scope_note"]),
                (row["chain_maintainer_role"], row["maintainer_role"]),
                (int(row["chain_item_count"]), int(row["item_count"])),
                (row["chain_items_json"], row["items_json"]),
                ("published", row["chain_status"]),
            )
            if any(expected != actual for expected, actual in expected_pairs):
                raise ValueError("项目 Checklist 与固定模板版本不一致，请停止使用")
            items = json_load(row["items_json"], [])
            if not isinstance(items, list) or len(items) != int(row["item_count"]):
                raise ValueError("项目 Checklist 副本内容不完整，请停止使用")
            project_checklists.append(
                {
                    "project_checklist_id": row["project_checklist_id"],
                    "project_id": row["project_id"],
                    "template_id": row["template_id"],
                    "template_version_id": row["template_version_id"],
                    "template_version_no": int(row["template_version_no"]),
                    "template_content_hash": row["template_content_hash"],
                    "source_asset_id": row["source_asset_id"],
                    "source_asset_title": row["source_asset_title"],
                    "title": row["title"],
                    "purpose": row["purpose"],
                    "intended_stage": row["intended_stage"],
                    "scope_note": row["scope_note"],
                    "maintainer_role": row["maintainer_role"],
                    "item_count": int(row["item_count"]),
                    "items": items,
                    "created_by": row["created_by"],
                    "reason": row["reason"],
                    "created_at": row["created_at"],
                    "version_locked": True,
                }
            )
        return project_checklists, {
            "total": len(project_checklists),
            "total_items": sum(item["item_count"] for item in project_checklists),
        }

    def certification_project_detail(self, project_id: str) -> dict[str, Any]:
        row = self.database.one(
            "SELECT * FROM certification_projects WHERE project_id=?", (project_id,)
        )
        if not row:
            raise KeyError("certification_project_not_found")
        project = decode_certification_project(row)
        gate_labels = dict(CERTIFICATION_PROJECT_GATES)
        gates = self.database.query(
            """
            SELECT * FROM certification_project_gates
            WHERE project_id=? ORDER BY gate_code
            """,
            (project_id,),
        )
        signoffs = self.database.query(
            """
            SELECT * FROM certification_project_signoffs
            WHERE project_id=? ORDER BY rowid
            """,
            (project_id,),
        )
        coverage_rows = self.database.query(
            """
            SELECT * FROM certification_project_signoff_capability_coverage
            WHERE project_id=? ORDER BY signoff_code,updated_at DESC
            """,
            (project_id,),
        )
        coverage_version_rows = self.database.query(
            """
            SELECT * FROM certification_project_signoff_capability_coverage_versions
            WHERE project_id=? ORDER BY coverage_id,version_no DESC
            """,
            (project_id,),
        )
        risks = self.database.query(
            """
            SELECT * FROM certification_project_risks
            WHERE project_id=?
            ORDER BY CASE status WHEN 'closed' THEN 1 ELSE 0 END,
                     CASE severity
                       WHEN 'critical' THEN 0 WHEN 'high' THEN 1
                       WHEN 'medium' THEN 2 WHEN 'low' THEN 3 ELSE 4 END,
                     updated_at DESC
            """,
            (project_id,),
        )
        evidence_links = self.database.query(
            """
            SELECT evidence_link_id,project_id,object_type,object_key,source_kind,
                   source_ref,source_url,source_version,label,evidence_status,note,
                   added_by,reason,created_at,updated_at
            FROM certification_project_evidence_links
            WHERE project_id=?
            ORDER BY created_at,evidence_link_id
            """,
            (project_id,),
        )
        links_by_object: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for link in evidence_links:
            if not link["source_url"]:
                link["source_url"] = None
            links_by_object.setdefault(
                (link["object_type"], link["object_key"]), []
            ).append(link)
        decision_rows = self.database.query(
            """
            SELECT * FROM certification_project_gate_decisions
            WHERE project_id=? ORDER BY decided_at DESC,decision_id DESC
            """,
            (project_id,),
        )
        latest_decisions: dict[str, dict[str, Any]] = {}
        for decision in decision_rows:
            latest_decisions.setdefault(decision["gate_code"], decision)
        transition_rows = self.database.query(
            """
            SELECT * FROM certification_project_risk_transitions
            WHERE project_id=? ORDER BY created_at,transition_id
            """,
            (project_id,),
        )
        transitions_by_risk: dict[str, list[dict[str, Any]]] = {}
        for transition in transition_rows:
            transition_evidence = json_load(transition["evidence_refs_json"], [])
            for evidence_ref in transition_evidence:
                if not evidence_ref.get("source_url"):
                    evidence_ref["source_url"] = None
            normalized_transition = {
                **transition,
                "evidence_refs": transition_evidence,
            }
            normalized_transition.pop("evidence_refs_json", None)
            transitions_by_risk.setdefault(transition["risk_id"], []).append(
                normalized_transition
            )
        normalized_gates = [
            {
                **gate,
                "gate_label": gate_labels.get(gate["gate_code"], gate["gate_code"]),
                "evidence_refs": links_by_object.get(
                    ("gate", gate["gate_code"]), []
                ),
                "required_signoff_codes": json_load(
                    latest_decisions.get(gate["gate_code"], {}).get(
                        "required_signoff_codes_json"
                    ),
                    [],
                ),
            }
            for gate in gates
        ]
        coverage_versions_by_id: dict[str, list[dict[str, Any]]] = {}
        for version in coverage_version_rows:
            coverage_versions_by_id.setdefault(version["coverage_id"], []).append(
                version
            )
        coverage_by_signoff: dict[str, dict[str, Any]] = {}
        signoffs_by_code = {signoff["signoff_code"]: signoff for signoff in signoffs}
        for coverage in coverage_rows:
            versions = coverage_versions_by_id[coverage["coverage_id"]]
            signoff = signoffs_by_code[coverage["signoff_code"]]
            binding_state = (
                "current"
                if coverage["assignment_fingerprint"]
                == self._signoff_assignment_fingerprint(signoff)
                else "stale"
            )
            coverage_by_signoff[coverage["signoff_code"]] = {
                **versions[0],
                "current_version": coverage["current_version"],
                "updated_at": coverage["updated_at"],
                "binding_state": binding_state,
                "versions": versions,
            }
        normalized_signoffs = [
            {
                **signoff,
                "evidence_refs": links_by_object.get(
                    ("signoff", signoff["signoff_code"]), []
                ),
                "capability_coverage": coverage_by_signoff.get(
                    signoff["signoff_code"]
                ),
            }
            for signoff in signoffs
        ]
        current_coverages = [
            signoff["capability_coverage"]
            for signoff in normalized_signoffs
            if signoff["capability_coverage"]
            and signoff["capability_coverage"]["binding_state"] == "current"
        ]
        coverage_summary = {
            "total_signoffs": len(normalized_signoffs),
            "assessed": sum(
                1 for signoff in normalized_signoffs if signoff["capability_coverage"]
            ),
            "unassessed": sum(
                1 for signoff in normalized_signoffs if not signoff["capability_coverage"]
            ),
            "internal_covered": sum(
                1
                for coverage in current_coverages
                if coverage["coverage_disposition"] == "internal_covered"
            ),
            "external_support_required": sum(
                1
                for coverage in current_coverages
                if coverage["coverage_disposition"] == "external_support_required"
            ),
            "capability_gap": sum(
                1
                for coverage in current_coverages
                if coverage["coverage_disposition"] == "capability_gap"
            ),
            "stale": sum(
                1
                for signoff in normalized_signoffs
                if signoff["capability_coverage"]
                and signoff["capability_coverage"]["binding_state"] == "stale"
            ),
        }
        normalized_risks = [
            {
                **risk,
                "evidence_refs": links_by_object.get(("risk", risk["risk_id"]), []),
                "transition_history": transitions_by_risk.get(risk["risk_id"], []),
            }
            for risk in risks
        ]
        work_items, work_plan_summary = self._project_work_plan(project_id)
        nonconformities, nonconformity_summary = self._project_nonconformities(
            project_id
        )
        test_plans, test_execution_summary = self._project_test_execution(project_id)
        record_evidence, record_evidence_summary = self._project_record_evidence(
            project_id,
            project_active=project["status"] == "active",
        )
        configuration_baselines, configuration_baseline_summary = (
            self._project_configuration_baselines(project_id)
        )
        project_checklists, project_checklist_summary = self._project_checklists(
            project_id
        )
        return {
            "project": project,
            "gates": normalized_gates,
            "technical_signoffs": normalized_signoffs,
            "signoff_capability_coverage_summary": coverage_summary,
            "open_risks": [
                risk for risk in normalized_risks if risk["status"] != "closed"
            ],
            "closed_risks": [
                risk for risk in normalized_risks if risk["status"] == "closed"
            ],
            "work_items": work_items,
            "work_plan_summary": work_plan_summary,
            "nonconformities": nonconformities,
            "nonconformity_summary": nonconformity_summary,
            "test_plans": test_plans,
            "test_execution_summary": test_execution_summary,
            "project_evidence": links_by_object.get(("project", "scope"), []),
            "structured_record_evidence": record_evidence,
            "structured_record_evidence_summary": record_evidence_summary,
            "configuration_baselines": configuration_baselines,
            "configuration_baseline_summary": configuration_baseline_summary,
            "project_checklists": project_checklists,
            "project_checklist_summary": project_checklist_summary,
            "source_review": {
                "candidate_id": project["source_candidate_id"],
                "review_version": project["source_review_version"],
                "candidate_snapshot_hash": project["candidate_snapshot_hash"],
                "evidence_scope": project["evidence_scope"],
            },
            "boundary": {
                "upstream_write": False,
                "external_write": False,
                "reported_gate_is_approval": False,
                "any_gate_approved": any(
                    gate["decision_status"] == "approved" for gate in normalized_gates
                ),
                "any_technical_signoff_completed": any(
                    signoff["status"] == "signed" for signoff in normalized_signoffs
                ),
                "project_evidence_does_not_approve_gate": True,
                "record_evidence_project_scope_only": True,
                "record_evidence_control_use_enabled": False,
                "configuration_baseline_draft_only": True,
                "configuration_baseline_automatic_extraction": False,
                "configuration_baseline_technical_release": False,
                "configuration_baseline_control_use_enabled": False,
                "configuration_baseline_technical_review_available": True,
                "configuration_baseline_review_is_control_signoff": False,
                "configuration_baseline_review_identity_verified": False,
                "configuration_baseline_controlled_artifacts_version_bound": True,
                "configuration_baseline_artifacts_complete_signoff": False,
                "configuration_baseline_change_assessment_manual": True,
                "configuration_baseline_change_assessment_is_signoff": False,
                "configuration_baseline_change_assessment_auto_diff": False,
                "configuration_baseline_signoff_support_manual": True,
                "configuration_baseline_signoff_support_completes_signoff": False,
                "configuration_baseline_signoff_support_approves_gate": False,
                "configuration_baseline_signoff_support_identity_verified": False,
                "signoff_capability_coverage_manual": True,
                "signoff_capability_coverage_completes_signoff": False,
                "signoff_capability_coverage_approves_gate": False,
                "signoff_capability_coverage_external_outreach": False,
                "work_plan_manual_only": True,
                "work_plan_creates_external_tasks": False,
                "work_item_completion_approves_gate": False,
                "work_item_completion_completes_signoff": False,
                "nonconformity_manual_only": True,
                "nonconformity_closure_approves_gate": False,
                "nonconformity_closure_completes_signoff": False,
                "nonconformity_closure_closes_risk": False,
                "test_execution_manual_only": True,
                "test_result_creates_nonconformity": False,
                "test_result_approves_gate": False,
                "test_result_completes_signoff": False,
                "test_execution_external_write": False,
                "project_checklist_version_locked": True,
                "project_checklist_execution_enabled": True,
                "project_checklist_execution_manual_only": True,
                "project_checklist_execution_completion_approves_gate": False,
                "project_checklist_creates_risk": False,
                "project_checklist_creates_nonconformity": False,
                "project_checklist_completes_signoff": False,
                "project_checklist_approves_gate": False,
            },
        }

    def create_certification_project_checklist(
        self,
        project_id: str,
        *,
        template_version_id: str,
        expected_project_updated_at: str,
        actor: str,
        reason: str,
        confirm_template_version_and_scope_reviewed: bool,
        acknowledge_copy_has_no_execution_or_approval: bool,
    ) -> dict[str, Any]:
        if (
            confirm_template_version_and_scope_reviewed is not True
            or acknowledge_copy_has_no_execution_or_approval is not True
        ):
            raise ValueError("建立项目 Checklist 副本前必须完成两项人工确认")
        if not re.fullmatch(r"cwchecktplv_[0-9a-f]{20}", template_version_id):
            raise ValueError("Checklist 固定模板版本引用无效")
        actor, reason = clean_control_actor(actor, reason)
        request_payload = {
            "project_id": project_id,
            "template_version_id": template_version_id,
            "expected_project_updated_at": expected_project_updated_at,
            "actor": actor,
            "reason": reason,
        }
        request_hash = hashlib.sha256(
            json_dump(request_payload).encode("utf-8")
        ).hexdigest()
        existing = self.database.one(
            """
            SELECT request_hash FROM certification_project_checklists
            WHERE project_id=? AND template_version_id=?
            """,
            (project_id, template_version_id),
        )
        if existing:
            if existing["request_hash"] == request_hash:
                return self.certification_project_detail(project_id)
            raise ValueError("该固定模板版本已建立项目副本，不能重复创建")

        project_checklist_id = stable_id(
            "cwprojcheck", project_id, template_version_id
        )
        timestamp = control_now_iso()
        replay = False
        with self.database.transaction() as connection:
            concurrent = connection.execute(
                """
                SELECT request_hash FROM certification_project_checklists
                WHERE project_id=? AND template_version_id=?
                """,
                (project_id, template_version_id),
            ).fetchone()
            if concurrent:
                if concurrent["request_hash"] == request_hash:
                    replay = True
                else:
                    raise ValueError("该固定模板版本已建立项目副本，不能重复创建")
            if not replay:
                project = self._active_project_row(connection, project_id)
                self._assert_expected_updated_at(project, expected_project_updated_at)
                current_count = int(
                    connection.execute(
                        """
                        SELECT COUNT(*) FROM certification_project_checklists
                        WHERE project_id=?
                        """,
                        (project_id,),
                    ).fetchone()[0]
                )
                if current_count >= 50:
                    raise ValueError("每个项目最多建立 50 份 Checklist，请先整理范围")
                current_version = connection.execute(
                    """
                    SELECT t.template_id,v.*
                    FROM checklist_template_versions v
                    JOIN checklist_templates t ON t.template_id=v.template_id
                    WHERE v.template_version_id=?
                    """,
                    (template_version_id,),
                ).fetchone()
                if not current_version:
                    raise KeyError("checklist_template_version_not_found")
                current_review = connection.execute(
                    """
                    SELECT * FROM checklist_template_review_decisions
                    WHERE review_id=?
                    """,
                    (current_version["review_id"],),
                ).fetchone()
                if not current_review:
                    raise ValueError("模板发布审核记录不完整，请停止使用")
                self._validate_checklist_template_publication_chain(
                    dict(current_version), dict(current_review)
                )
                template = self._checklist_template_summary(dict(current_version))
                items_json = current_version["items_json"]
                connection.execute(
                    """
                    INSERT INTO certification_project_checklists(
                        project_checklist_id,project_id,template_id,
                        template_version_id,template_version_no,
                        template_content_hash,source_asset_id,source_asset_title,
                        title,purpose,intended_stage,scope_note,maintainer_role,
                        items_json,item_count,request_hash,created_by,reason,created_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        project_checklist_id,
                        project_id,
                        template["template_id"],
                        template_version_id,
                        template["version_no"],
                        template["content_hash"],
                        template["source_asset_id"],
                        template["source_asset_title"],
                        template["title"],
                        template["purpose"],
                        template["intended_stage"],
                        template["scope_note"],
                        template["maintainer_role"],
                        items_json,
                        template["item_count"],
                        request_hash,
                        actor,
                        reason,
                        timestamp,
                    ),
                )
                connection.execute(
                    "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                    (timestamp, project_id),
                )
                self.database.audit(
                    stable_id(
                        "cwaudit",
                        "project_checklist_created",
                        project_checklist_id,
                    ),
                    "certification_project_checklist_created",
                    actor,
                    "certification_project_checklist",
                    project_checklist_id,
                    {},
                    {
                        "project_id": project_id,
                        "template_id": template["template_id"],
                        "template_version_id": template_version_id,
                        "template_version_no": template["version_no"],
                        "template_content_hash": template["content_hash"],
                        "item_count": template["item_count"],
                    },
                    {
                        "reason_hash": hashlib.sha256(
                            reason.encode("utf-8")
                        ).hexdigest(),
                        "version_locked": True,
                        "owner_assigned": False,
                        "due_date_created": False,
                        "execution_result_created": False,
                        "risk_created": False,
                        "nonconformity_created": False,
                        "signoff_mutated": False,
                        "gate_mutated": False,
                        "upstream_write": False,
                        "external_write": False,
                    },
                    connection=connection,
                )
        return self.certification_project_detail(project_id)

    def _clean_project_checklist_execution_fields(
        self,
        *,
        owner: str,
        planned_date: str,
        status: str,
        execution_note: str,
        deviation_status: str,
        deviation_summary: str,
        evidence_refs: list[Any],
    ) -> dict[str, Any]:
        owner = safe_excerpt(owner, 160)
        if len(owner) < 2:
            raise ValueError("Checklist 执行责任人至少需要 2 个字符")
        planned_date = safe_excerpt(planned_date, 10)
        if planned_date:
            try:
                date.fromisoformat(planned_date)
            except ValueError as error:
                raise ValueError("Checklist 计划日期必须为有效的 YYYY-MM-DD") from error
        if status not in PROJECT_CHECKLIST_EXECUTION_STATUSES:
            raise ValueError("Checklist 执行状态无效")
        execution_note = safe_excerpt(execution_note, 3000)
        if status in {"blocked", "not_applicable"} and len(execution_note) < 4:
            raise ValueError("阻断或不适用状态必须说明至少 4 个字符的原因")
        deviation_status = safe_excerpt(deviation_status, 20)
        if deviation_status not in {"none", "open", "addressed"}:
            raise ValueError("Checklist 偏差状态无效")
        deviation_summary = safe_excerpt(deviation_summary, 3000)
        if deviation_status == "none" and deviation_summary:
            raise ValueError("无偏差状态不能填写偏差说明")
        if deviation_status != "none" and len(deviation_summary) < 4:
            raise ValueError("偏差状态需要至少 4 个字符的偏差说明")
        resolved_evidence = self._resolve_project_evidence_refs(evidence_refs)
        confirmed_evidence = any(
            item["evidence_status"] == "confirmed" for item in resolved_evidence
        )
        if status == "completed" and (
            len(execution_note) < 4 or not confirmed_evidence
        ):
            raise ValueError("完成检查项需要人工说明和至少一条 confirmed 证据")
        if deviation_status == "addressed" and not confirmed_evidence:
            raise ValueError("已处理偏差至少需要一条 confirmed 证据")
        return {
            "owner": owner,
            "planned_date": planned_date,
            "status": status,
            "execution_note": execution_note,
            "deviation_status": deviation_status,
            "deviation_summary": deviation_summary,
            "evidence_refs": resolved_evidence,
        }

    def certification_project_checklist_detail(
        self,
        project_id: str,
        project_checklist_id: str,
    ) -> dict[str, Any]:
        project_row = self.database.one(
            "SELECT status,updated_at FROM certification_projects WHERE project_id=?",
            (project_id,),
        )
        if not project_row:
            raise KeyError("certification_project_not_found")
        project_checklists, _ = self._project_checklists(
            project_id,
            project_checklist_id=project_checklist_id,
        )
        project_checklist = project_checklists[0] if project_checklists else None
        if not project_checklist:
            raise KeyError("certification_project_checklist_not_found")
        current_rows = self.database.query(
            """
            SELECT * FROM certification_project_checklist_executions
            WHERE project_id=? AND project_checklist_id=?
            ORDER BY source_position,execution_id
            """,
            (project_id, project_checklist_id),
        )
        version_rows = self.database.query(
            """
            SELECT version.*
            FROM certification_project_checklist_execution_versions version
            JOIN certification_project_checklist_executions current
              ON current.execution_id=version.execution_id
            WHERE version.project_id=? AND version.project_checklist_id=?
              AND version.version_no > current.current_version - 20
            ORDER BY version.execution_id,version.version_no
            """,
            (project_id, project_checklist_id),
        )
        versions_by_execution: dict[str, list[dict[str, Any]]] = {}
        for row in version_rows:
            decoded = decode_certification_project_checklist_execution_version(row)
            versions_by_execution.setdefault(decoded["execution_id"], []).append(decoded)
        executions: list[dict[str, Any]] = []
        comparable_fields = (
            "project_checklist_id",
            "project_id",
            "source_item_id",
            "source_position",
            "owner",
            "planned_date",
            "status",
            "execution_note",
            "deviation_status",
            "deviation_summary",
            "content_hash",
        )
        for row in current_rows:
            current = dict(row)
            versions = versions_by_execution.get(current["execution_id"], [])
            current_version = int(current["current_version"])
            expected_version_nos = list(
                range(max(1, current_version - 19), current_version + 1)
            )
            actual_version_nos = [int(item["version_no"]) for item in versions]
            if actual_version_nos != expected_version_nos:
                raise ValueError("项目 Checklist 执行版本链不完整，请停止使用")
            latest = versions[-1]
            if any(latest[field] != current[field] for field in comparable_fields) or (
                json_dump(latest["evidence_refs"]) != current["evidence_refs_json"]
            ):
                raise ValueError("项目 Checklist 当前执行记录与版本链不一致，请停止使用")
            executions.append(
                {
                    **latest,
                    "current_version": current_version,
                    "updated_at": current["updated_at"],
                    "versions": versions,
                    "version_history_truncated": current_version > 20,
                }
            )
        counts = {
            status: sum(item["status"] == status for item in executions)
            for status in PROJECT_CHECKLIST_EXECUTION_STATUSES
        }
        recorded = len(executions)
        retrospective_suggestions = [
            self._checklist_retrospective_suggestion_summary(row)
            for row in self._checklist_retrospective_suggestion_rows(
                project_id=project_id,
                project_checklist_id=project_checklist_id,
                limit=100,
            )
        ]
        return {
            "project_checklist": project_checklist,
            "project_status": project_row["status"],
            "project_updated_at": project_row["updated_at"],
            "executions": executions,
            "retrospective_suggestions": retrospective_suggestions,
            "execution_summary": {
                "total_items": project_checklist["item_count"],
                "recorded": recorded,
                "not_started": counts["not_started"],
                "in_progress": counts["in_progress"],
                "blocked": counts["blocked"],
                "completed": counts["completed"],
                "not_applicable": counts["not_applicable"],
                "unrecorded": project_checklist["item_count"] - recorded,
                "open_deviations": sum(
                    item["deviation_status"] == "open" for item in executions
                ),
                "retrospective_suggestions": len(retrospective_suggestions),
                "approved_retrospective_suggestions": sum(
                    item["review_status"] == "approved"
                    for item in retrospective_suggestions
                ),
            },
            "boundary": {
                "copy_snapshot_immutable": True,
                "execution_manual_only": True,
                "object_evidence_https_only": True,
                "automatic_risk_creation": False,
                "automatic_nonconformity_creation": False,
                "automatic_signoff_completion": False,
                "automatic_gate_approval": False,
                "retrospective_suggestion_requires_review": True,
                "automatic_template_change": False,
                "upstream_write": False,
                "external_write": False,
            },
        }

    def upsert_certification_project_checklist_execution(
        self,
        project_id: str,
        project_checklist_id: str,
        source_item_id: str,
        *,
        owner: str,
        planned_date: str,
        status: str,
        execution_note: str,
        deviation_status: str,
        deviation_summary: str,
        evidence_refs: list[Any],
        expected_project_updated_at: str,
        expected_execution_version: int,
        actor: str,
        reason: str,
        confirm_item_scope_and_evidence_reviewed: bool,
        acknowledge_execution_not_ncr_signoff_or_gate: bool,
    ) -> dict[str, Any]:
        if confirm_item_scope_and_evidence_reviewed is not True:
            raise ValueError("保存 Checklist 执行记录前必须核对检查项范围与证据")
        if acknowledge_execution_not_ncr_signoff_or_gate is not True:
            raise ValueError("必须确认执行记录不会自动创建 NCR、完成签字或批准 Gate")
        if not re.fullmatch(r"cwprojcheck_[0-9a-f]{20}", project_checklist_id):
            raise KeyError("certification_project_checklist_not_found")
        if not re.fullmatch(r"cwcheckitem_[0-9a-f]{20}", source_item_id):
            raise KeyError("certification_project_checklist_item_not_found")
        actor, reason = clean_control_actor(actor, reason)
        content = self._clean_project_checklist_execution_fields(
            owner=owner,
            planned_date=planned_date,
            status=status,
            execution_note=execution_note,
            deviation_status=deviation_status,
            deviation_summary=deviation_summary,
            evidence_refs=evidence_refs,
        )
        content_hash = hashlib.sha256(json_dump(content).encode("utf-8")).hexdigest()
        evidence_refs_json = json_dump(content["evidence_refs"])
        execution_id = stable_id(
            "cwcheckexec", project_checklist_id, source_item_id
        )
        with self.database.transaction() as connection:
            project_row = connection.execute(
                "SELECT * FROM certification_projects WHERE project_id=?",
                (project_id,),
            ).fetchone()
            if not project_row:
                raise KeyError("certification_project_not_found")
            project = dict(project_row)
            checklist_row = connection.execute(
                """
                SELECT * FROM certification_project_checklists
                WHERE project_id=? AND project_checklist_id=?
                """,
                (project_id, project_checklist_id),
            ).fetchone()
            if not checklist_row:
                raise KeyError("certification_project_checklist_not_found")
            items = json_load(checklist_row["items_json"], [])
            source_item = next(
                (
                    item
                    for item in items
                    if isinstance(item, dict)
                    and item.get("source_item_id") == source_item_id
                ),
                None,
            )
            if not source_item:
                raise KeyError("certification_project_checklist_item_not_found")
            source_position = int(source_item["source_position"])
            existing_row = connection.execute(
                """
                SELECT * FROM certification_project_checklist_executions
                WHERE project_checklist_id=? AND source_item_id=?
                """,
                (project_checklist_id, source_item_id),
            ).fetchone()
            existing = dict(existing_row) if existing_row else None
            replay = False
            if existing:
                existing_content = {
                    "owner": existing["owner"],
                    "planned_date": existing["planned_date"],
                    "status": existing["status"],
                    "execution_note": existing["execution_note"],
                    "deviation_status": existing["deviation_status"],
                    "deviation_summary": existing["deviation_summary"],
                    "evidence_refs": json_load(existing["evidence_refs_json"], []),
                }
                if existing_content == content and int(existing["current_version"]) in {
                    expected_execution_version,
                    expected_execution_version + 1,
                }:
                    replay = True
            if not replay:
                if project["status"] != "active":
                    raise ValueError("只有 active 项目可以更新 Checklist 执行记录")
                self._assert_expected_updated_at(project, expected_project_updated_at)
                current_version = int(existing["current_version"]) if existing else 0
                if current_version != expected_execution_version:
                    raise ValueError("Checklist 执行记录版本已变化，请刷新后重新核对")
                if existing:
                    if content[
                        "status"
                    ] not in PROJECT_CHECKLIST_EXECUTION_TRANSITIONS[
                        existing["status"]
                    ]:
                        raise ValueError("Checklist 执行状态转换无效")
                    if existing["status"] in {"completed", "not_applicable"}:
                        raise ValueError("已完成或不适用的检查项不可直接覆盖")
                next_version = current_version + 1
                timestamp = control_now_iso()
                if existing:
                    connection.execute(
                        """
                        UPDATE certification_project_checklist_executions SET
                            owner=?,planned_date=?,status=?,execution_note=?,
                            deviation_status=?,deviation_summary=?,evidence_refs_json=?,
                            content_hash=?,reason=?,current_version=?,updated_at=?
                        WHERE execution_id=? AND current_version=?
                        """,
                        (
                            content["owner"],
                            content["planned_date"],
                            content["status"],
                            content["execution_note"],
                            content["deviation_status"],
                            content["deviation_summary"],
                            evidence_refs_json,
                            content_hash,
                            reason,
                            next_version,
                            timestamp,
                            execution_id,
                            current_version,
                        ),
                    )
                else:
                    connection.execute(
                        """
                        INSERT INTO certification_project_checklist_executions(
                            execution_id,project_checklist_id,project_id,source_item_id,
                            source_position,owner,planned_date,status,execution_note,
                            deviation_status,deviation_summary,evidence_refs_json,
                            content_hash,created_by,reason,current_version,created_at,updated_at
                        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?)
                        """,
                        (
                            execution_id,
                            project_checklist_id,
                            project_id,
                            source_item_id,
                            source_position,
                            content["owner"],
                            content["planned_date"],
                            content["status"],
                            content["execution_note"],
                            content["deviation_status"],
                            content["deviation_summary"],
                            evidence_refs_json,
                            content_hash,
                            actor,
                            reason,
                            timestamp,
                            timestamp,
                        ),
                    )
                execution_version_id = stable_id(
                    "cwcheckexecv", execution_id, next_version, content_hash
                )
                connection.execute(
                    """
                    INSERT INTO certification_project_checklist_execution_versions(
                        execution_version_id,execution_id,project_checklist_id,project_id,
                        source_item_id,source_position,version_no,owner,planned_date,status,
                        execution_note,deviation_status,deviation_summary,evidence_refs_json,
                        content_hash,changed_by,reason,created_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        execution_version_id,
                        execution_id,
                        project_checklist_id,
                        project_id,
                        source_item_id,
                        source_position,
                        next_version,
                        content["owner"],
                        content["planned_date"],
                        content["status"],
                        content["execution_note"],
                        content["deviation_status"],
                        content["deviation_summary"],
                        evidence_refs_json,
                        content_hash,
                        actor,
                        reason,
                        timestamp,
                    ),
                )
                connection.execute(
                    "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                    (timestamp, project_id),
                )
                self.database.audit(
                    stable_id(
                        "cwaudit",
                        "project_checklist_execution_saved",
                        execution_id,
                        next_version,
                    ),
                    "certification_project_checklist_execution_saved",
                    actor,
                    "certification_project_checklist_execution",
                    execution_id,
                    (
                        {
                            "version": current_version,
                            "status": existing["status"],
                            "content_hash": existing["content_hash"],
                        }
                        if existing
                        else {}
                    ),
                    {
                        "project_id": project_id,
                        "project_checklist_id": project_checklist_id,
                        "source_item_id": source_item_id,
                        "source_position": source_position,
                        "version": next_version,
                        "status": content["status"],
                        "deviation_status": content["deviation_status"],
                        "content_hash": content_hash,
                    },
                    {
                        "reason_hash": hashlib.sha256(
                            reason.encode("utf-8")
                        ).hexdigest(),
                        "owner_hash": hashlib.sha256(
                            content["owner"].encode("utf-8")
                        ).hexdigest(),
                        "evidence_count": len(content["evidence_refs"]),
                        "evidence_hash": hashlib.sha256(
                            evidence_refs_json.encode("utf-8")
                        ).hexdigest(),
                        "risk_created": False,
                        "nonconformity_created": False,
                        "signoff_mutated": False,
                        "gate_mutated": False,
                        "upstream_write": False,
                        "external_write": False,
                    },
                    connection=connection,
                )
        return self.certification_project_checklist_detail(
            project_id, project_checklist_id
        )

    @staticmethod
    def _checklist_retrospective_suggestion_summary(
        row: dict[str, Any],
    ) -> dict[str, Any]:
        review = None
        if row.get("review_id"):
            review = {
                "review_id": row["review_id"],
                "decision": row["review_decision"],
                "reviewer": row["reviewer"],
                "reviewer_role": row["reviewer_role"],
                "reason": row["review_reason"],
                "created_at": row["review_created_at"],
            }
        return {
            "suggestion_id": row["suggestion_id"],
            "project_id": row["project_id"],
            "project_checklist_id": row["project_checklist_id"],
            "execution_id": row["execution_id"],
            "execution_version_id": row["execution_version_id"],
            "execution_version_no": int(row["execution_version_no"]),
            "template_id": row["template_id"],
            "template_version_id": row["template_version_id"],
            "template_version_no": int(row["template_version_no"]),
            "original_source_item_id": row["original_source_item_id"],
            "original_source_position": int(row["original_source_position"]),
            "original_domain": row["original_domain"],
            "original_module": row["original_module"],
            "original_check_item": row["original_check_item"],
            "suggestion_type": row["suggestion_type"],
            "proposed_domain": row["proposed_domain"],
            "proposed_module": row["proposed_module"],
            "proposed_check_item": row["proposed_check_item"],
            "proposal_note": row["proposal_note"],
            "evidence_refs": json_load(row["evidence_refs_json"], []),
            "content_hash": row["content_hash"],
            "created_by": row["created_by"],
            "reason": row["reason"],
            "created_at": row["created_at"],
            "review_status": row.get("review_decision") or "unreviewed",
            "review": review,
            "consumed_draft_id": row.get("consumed_draft_id"),
            "boundary": {
                "execution_snapshot_immutable": True,
                "confirmed_https_evidence_required": True,
                "automatic_template_change": False,
                "automatic_project_copy_update": False,
                "technical_signoff_completed": False,
                "gate_approved": False,
                "upstream_write": False,
                "external_write": False,
            },
        }

    def _checklist_retrospective_suggestion_rows(
        self,
        *,
        suggestion_id: str | None = None,
        template_id: str | None = None,
        project_id: str | None = None,
        project_checklist_id: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        conditions: list[str] = []
        parameters: list[Any] = []
        for column, value in (
            ("suggestion.suggestion_id", suggestion_id),
            ("suggestion.template_id", template_id),
            ("suggestion.project_id", project_id),
            ("suggestion.project_checklist_id", project_checklist_id),
        ):
            if value is not None:
                conditions.append(f"{column}=?")
                parameters.append(value)
        where = " AND ".join(conditions) if conditions else "1=1"
        parameters.extend((limit, offset))
        return self.database.query(
            f"""
            SELECT suggestion.*,
                   review.review_id,
                   review.decision AS review_decision,
                   review.reviewer,
                   review.reviewer_role,
                   review.reason AS review_reason,
                   review.created_at AS review_created_at,
                   (
                       SELECT draft.draft_id
                       FROM checklist_template_drafts draft,
                            json_each(draft.applied_suggestion_ids_json) applied
                       WHERE draft.draft_kind='retrospective_revision'
                         AND applied.value=suggestion.suggestion_id
                       ORDER BY draft.created_at,draft.draft_id
                       LIMIT 1
                   ) AS consumed_draft_id
            FROM checklist_template_retrospective_suggestions suggestion
            LEFT JOIN checklist_template_retrospective_reviews review
              ON review.suggestion_id=suggestion.suggestion_id
            WHERE {where}
            ORDER BY suggestion.created_at,suggestion.suggestion_id
            LIMIT ? OFFSET ?
            """,
            tuple(parameters),
        )

    def checklist_retrospective_suggestion(self, suggestion_id: str) -> dict[str, Any]:
        rows = self._checklist_retrospective_suggestion_rows(
            suggestion_id=suggestion_id,
            limit=1,
        )
        if not rows:
            raise KeyError("checklist_retrospective_suggestion_not_found")
        return self._checklist_retrospective_suggestion_summary(rows[0])

    def checklist_template_retrospective_suggestions(
        self,
        template_id: str,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        if not re.fullmatch(r"cwchecktpl_[0-9a-f]{20}", template_id):
            raise KeyError("checklist_template_not_found")
        current_template = self._checklist_template_current_row(template_id)
        if not current_template:
            raise KeyError("checklist_template_not_found")
        total = int(
            self.database.scalar(
                """
                SELECT COUNT(*)
                FROM checklist_template_retrospective_suggestions
                WHERE template_id=?
                """,
                (template_id,),
            )
            or 0
        )
        items = [
            self._checklist_retrospective_suggestion_summary(row)
            for row in self._checklist_retrospective_suggestion_rows(
                template_id=template_id,
                limit=limit,
                offset=offset,
            )
        ]
        return {
            "items": items,
            "total": total,
            "limit": limit,
            "offset": offset,
            "current_template_version_id": current_template["template_version_id"],
            "current_template_version_no": int(current_template["version_no"]),
            "summary": {
                "unreviewed": sum(item["review_status"] == "unreviewed" for item in items),
                "approved": sum(item["review_status"] == "approved" for item in items),
                "changes_requested": sum(
                    item["review_status"] == "changes_requested" for item in items
                ),
                "available_for_revision": sum(
                    item["review_status"] == "approved"
                    and item["consumed_draft_id"] is None
                    and item["template_version_id"]
                    == current_template["template_version_id"]
                    for item in items
                ),
            },
            "boundary": {
                "manual_review_required": True,
                "approved_suggestion_is_not_template_change": True,
                "revision_draft_required": True,
                "published_version_required": True,
                "existing_project_copies_immutable": True,
                "upstream_write": False,
                "external_write": False,
            },
        }

    def create_checklist_retrospective_suggestion(
        self,
        project_id: str,
        project_checklist_id: str,
        *,
        execution_version_id: str,
        expected_execution_version: int,
        suggestion_type: str,
        proposed_domain: str,
        proposed_module: str,
        proposed_check_item: str,
        proposal_note: str,
        evidence_refs: list[Any],
        expected_project_updated_at: str,
        actor: str,
        reason: str,
        confirm_execution_and_evidence_reviewed: bool,
        acknowledge_suggestion_does_not_change_template: bool,
    ) -> dict[str, Any]:
        if confirm_execution_and_evidence_reviewed is not True:
            raise ValueError("形成复盘建议前必须核对执行版本与证据")
        if acknowledge_suggestion_does_not_change_template is not True:
            raise ValueError("必须确认复盘建议不会自动修改模板或项目副本")
        if not re.fullmatch(r"cwprojcheck_[0-9a-f]{20}", project_checklist_id):
            raise KeyError("certification_project_checklist_not_found")
        if not re.fullmatch(r"cwcheckexecv_[0-9a-f]{20}", execution_version_id):
            raise KeyError("certification_project_checklist_execution_version_not_found")
        if suggestion_type not in CHECKLIST_RETROSPECTIVE_SUGGESTION_TYPES:
            raise ValueError("Checklist 复盘建议类型无效")
        actor, reason = clean_control_actor(actor, reason)
        proposed = {
            "proposed_domain": safe_excerpt(proposed_domain, 500).strip(),
            "proposed_module": safe_excerpt(proposed_module, 500).strip(),
            "proposed_check_item": safe_excerpt(proposed_check_item, 500).strip(),
            "proposal_note": safe_excerpt(proposal_note, 3000).strip(),
        }
        if len(proposed["proposal_note"]) < 8:
            raise ValueError("复盘建议需要至少 8 个字符的事实与改进说明")
        if suggestion_type == "remove_item":
            if any(proposed[field] for field in (
                "proposed_domain",
                "proposed_module",
                "proposed_check_item",
            )):
                raise ValueError("删除检查项的建议不能同时填写替代内容")
        elif len(proposed["proposed_check_item"]) < 4:
            raise ValueError("新增或修改建议需要至少 4 个字符的检查项内容")
        evidence = self._resolve_project_evidence_refs(evidence_refs)
        if not evidence or not any(
            item["evidence_status"] == "confirmed" for item in evidence
        ):
            raise ValueError("复盘建议至少需要一条 confirmed HTTPS 证据")
        evidence_json = json_dump(evidence)
        timestamp = control_now_iso()
        suggestion_id = ""
        with self.database.transaction() as connection:
            project = self._active_project_row(connection, project_id)
            anchor = connection.execute(
                """
                SELECT current.execution_id,current.current_version,
                       version.execution_version_id,version.version_no,
                       version.status,project_copy.template_id,
                       project_copy.template_version_id,
                       project_copy.template_version_no,
                       project_copy.items_json
                FROM certification_project_checklist_executions current
                JOIN certification_project_checklist_execution_versions version
                  ON version.execution_id=current.execution_id
                 AND version.execution_version_id=?
                JOIN certification_project_checklists project_copy
                  ON project_copy.project_checklist_id=current.project_checklist_id
                 AND project_copy.project_id=current.project_id
                WHERE current.project_id=? AND current.project_checklist_id=?
                """,
                (execution_version_id, project_id, project_checklist_id),
            ).fetchone()
            if not anchor:
                raise KeyError(
                    "certification_project_checklist_execution_version_not_found"
                )
            if (
                int(anchor["current_version"]) != int(expected_execution_version)
                or int(anchor["version_no"]) != int(expected_execution_version)
            ):
                raise ValueError("Checklist 执行版本已变化，请刷新后重新核对")
            if anchor["status"] not in {"completed", "not_applicable"}:
                raise ValueError("只有已完成或不适用的检查项可以形成复盘建议")
            current_template_version = connection.execute(
                """
                SELECT template_version_id
                FROM checklist_template_versions
                WHERE template_id=?
                ORDER BY version_no DESC LIMIT 1
                """,
                (anchor["template_id"],),
            ).fetchone()
            if (
                not current_template_version
                or current_template_version["template_version_id"]
                != anchor["template_version_id"]
            ):
                raise ValueError("模板已发布新版本，当前项目副本不能直接形成待应用建议")
            project_items = json_load(anchor["items_json"], [])
            execution_row = connection.execute(
                """
                SELECT source_item_id,source_position
                FROM certification_project_checklist_execution_versions
                WHERE execution_version_id=?
                """,
                (execution_version_id,),
            ).fetchone()
            original = next(
                (
                    item
                    for item in project_items
                    if isinstance(item, dict)
                    and item.get("source_item_id") == execution_row["source_item_id"]
                    and int(item.get("source_position") or 0)
                    == int(execution_row["source_position"])
                ),
                None,
            )
            if not original:
                raise ValueError("项目 Checklist 执行项与固定副本不一致，请停止使用")
            original_content = {
                "proposed_domain": str(original.get("domain") or "").strip(),
                "proposed_module": str(original.get("module") or "").strip(),
                "proposed_check_item": str(original.get("check_item") or "").strip(),
            }
            if suggestion_type == "update_item" and all(
                proposed[field] == original_content[field]
                for field in original_content
            ):
                raise ValueError("修改建议必须形成检查项内容的实质变化")
            payload = {
                "project_id": project_id,
                "project_checklist_id": project_checklist_id,
                "execution_id": anchor["execution_id"],
                "execution_version_id": execution_version_id,
                "execution_version_no": int(anchor["version_no"]),
                "template_id": anchor["template_id"],
                "template_version_id": anchor["template_version_id"],
                "template_version_no": int(anchor["template_version_no"]),
                "original_source_item_id": original["source_item_id"],
                "original_source_position": int(original["source_position"]),
                "original_domain": str(original.get("domain") or ""),
                "original_module": str(original.get("module") or ""),
                "original_check_item": str(original.get("check_item") or ""),
                "suggestion_type": suggestion_type,
                **proposed,
                "evidence_refs": evidence,
            }
            content_hash = hashlib.sha256(
                json_dump(payload).encode("utf-8")
            ).hexdigest()
            request_hash = hashlib.sha256(
                json_dump({**payload, "actor": actor, "reason": reason}).encode("utf-8")
            ).hexdigest()
            replay = connection.execute(
                """
                SELECT suggestion_id
                FROM checklist_template_retrospective_suggestions
                WHERE request_hash=?
                """,
                (request_hash,),
            ).fetchone()
            if replay:
                suggestion_id = str(replay["suggestion_id"])
            else:
                self._assert_expected_updated_at(project, expected_project_updated_at)
                suggestion_id = stable_id(
                    "cwcheckretro", execution_version_id, suggestion_type, content_hash
                )
                connection.execute(
                    """
                    INSERT INTO checklist_template_retrospective_suggestions(
                        suggestion_id,project_id,project_checklist_id,execution_id,
                        execution_version_id,execution_version_no,template_id,
                        template_version_id,template_version_no,
                        original_source_item_id,original_source_position,
                        original_domain,original_module,original_check_item,
                        suggestion_type,proposed_domain,proposed_module,
                        proposed_check_item,proposal_note,evidence_refs_json,
                        content_hash,request_hash,created_by,reason,created_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        suggestion_id,
                        project_id,
                        project_checklist_id,
                        payload["execution_id"],
                        execution_version_id,
                        payload["execution_version_no"],
                        payload["template_id"],
                        payload["template_version_id"],
                        payload["template_version_no"],
                        payload["original_source_item_id"],
                        payload["original_source_position"],
                        payload["original_domain"],
                        payload["original_module"],
                        payload["original_check_item"],
                        suggestion_type,
                        proposed["proposed_domain"],
                        proposed["proposed_module"],
                        proposed["proposed_check_item"],
                        proposed["proposal_note"],
                        evidence_json,
                        content_hash,
                        request_hash,
                        actor,
                        reason,
                        timestamp,
                    ),
                )
                self.database.audit(
                    stable_id("cwaudit", "checklist_retrospective_suggestion_created", suggestion_id),
                    "checklist_retrospective_suggestion_created",
                    actor,
                    "checklist_template_retrospective_suggestion",
                    suggestion_id,
                    {},
                    {
                        "template_id": payload["template_id"],
                        "template_version_id": payload["template_version_id"],
                        "execution_version_id": execution_version_id,
                        "suggestion_type": suggestion_type,
                        "content_hash": content_hash,
                    },
                    {
                        "reason_hash": hashlib.sha256(reason.encode("utf-8")).hexdigest(),
                        "evidence_count": len(evidence),
                        "evidence_hash": hashlib.sha256(evidence_json.encode("utf-8")).hexdigest(),
                        "template_changed": False,
                        "project_copy_changed": False,
                        "signoff_mutated": False,
                        "gate_mutated": False,
                        "upstream_write": False,
                        "external_write": False,
                    },
                    connection=connection,
                )
        return self.checklist_retrospective_suggestion(suggestion_id)

    def review_checklist_retrospective_suggestion(
        self,
        suggestion_id: str,
        *,
        suggestion_content_hash: str,
        decision: str,
        reviewer: str,
        reviewer_role: str,
        reason: str,
        confirm_suggestion_and_evidence_reviewed: bool,
        acknowledge_review_does_not_publish_template: bool,
    ) -> dict[str, Any]:
        if confirm_suggestion_and_evidence_reviewed is not True:
            raise ValueError("审核复盘建议前必须核对建议内容与证据")
        if acknowledge_review_does_not_publish_template is not True:
            raise ValueError("必须确认建议审核不会直接发布模板版本")
        if not re.fullmatch(r"cwcheckretro_[0-9a-f]{20}", suggestion_id):
            raise KeyError("checklist_retrospective_suggestion_not_found")
        if not re.fullmatch(r"[0-9a-f]{64}", suggestion_content_hash):
            raise ValueError("复盘建议内容校验值无效")
        if decision not in {"approved", "changes_requested"}:
            raise ValueError("复盘建议审核决定无效")
        reviewer = safe_excerpt(reviewer, 120).strip()
        reviewer_role = safe_excerpt(reviewer_role, 160).strip()
        reason = safe_excerpt(reason, 1000).strip()
        if len(reviewer) < 2 or len(reviewer_role) < 2 or len(reason) < 8:
            raise ValueError("复盘建议审核信息不完整")
        request_payload = {
            "suggestion_id": suggestion_id,
            "suggestion_content_hash": suggestion_content_hash,
            "decision": decision,
            "reviewer": reviewer,
            "reviewer_role": reviewer_role,
            "reason": reason,
        }
        request_hash = hashlib.sha256(
            json_dump(request_payload).encode("utf-8")
        ).hexdigest()
        review_id = stable_id("cwcheckretrorev", suggestion_id, request_hash)
        timestamp = control_now_iso()
        with self.database.transaction() as connection:
            existing = connection.execute(
                """
                SELECT request_hash
                FROM checklist_template_retrospective_reviews
                WHERE suggestion_id=?
                """,
                (suggestion_id,),
            ).fetchone()
            if existing:
                if existing["request_hash"] != request_hash:
                    raise ValueError("这条复盘建议已留下审核决定，不能覆盖")
            else:
                suggestion = connection.execute(
                    """
                    SELECT suggestion.*,
                           current.current_version,
                           latest.template_version_id AS latest_template_version_id
                    FROM checklist_template_retrospective_suggestions suggestion
                    JOIN certification_project_checklist_executions current
                      ON current.execution_id=suggestion.execution_id
                    JOIN checklist_template_versions latest
                      ON latest.template_id=suggestion.template_id
                     AND latest.version_no=(
                         SELECT MAX(version.version_no)
                         FROM checklist_template_versions version
                         WHERE version.template_id=suggestion.template_id
                     )
                    WHERE suggestion.suggestion_id=?
                    """,
                    (suggestion_id,),
                ).fetchone()
                if not suggestion:
                    raise KeyError("checklist_retrospective_suggestion_not_found")
                if suggestion["content_hash"] != suggestion_content_hash:
                    raise ValueError("复盘建议内容已变化，请刷新后重新核对")
                if decision == "approved" and (
                    int(suggestion["current_version"])
                    != int(suggestion["execution_version_no"])
                    or suggestion["latest_template_version_id"]
                    != suggestion["template_version_id"]
                ):
                    raise ValueError("执行或模板版本已变化，不能批准这条复盘建议")
                connection.execute(
                    """
                    INSERT INTO checklist_template_retrospective_reviews(
                        review_id,suggestion_id,suggestion_content_hash,decision,
                        reviewer,reviewer_role,reason,request_hash,created_at
                    ) VALUES(?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        review_id,
                        suggestion_id,
                        suggestion_content_hash,
                        decision,
                        reviewer,
                        reviewer_role,
                        reason,
                        request_hash,
                        timestamp,
                    ),
                )
                self.database.audit(
                    stable_id("cwaudit", "checklist_retrospective_review_recorded", review_id),
                    "checklist_retrospective_review_recorded",
                    reviewer,
                    "checklist_template_retrospective_suggestion",
                    suggestion_id,
                    {"review_status": "unreviewed"},
                    {"review_status": decision},
                    {
                        "suggestion_content_hash": suggestion_content_hash,
                        "reason_hash": hashlib.sha256(reason.encode("utf-8")).hexdigest(),
                        "template_published": False,
                        "project_copy_changed": False,
                        "signoff_mutated": False,
                        "gate_mutated": False,
                        "upstream_write": False,
                        "external_write": False,
                    },
                    connection=connection,
                )
        return self.checklist_retrospective_suggestion(suggestion_id)

    def link_certification_project_evidence(
        self,
        project_id: str,
        *,
        evidence_ref: dict[str, Any],
        expected_project_updated_at: str,
        actor: str,
        reason: str,
        confirm_source_reviewed: bool,
    ) -> dict[str, Any]:
        if not confirm_source_reviewed:
            raise ValueError("关联项目证据前必须显式确认已核对来源")
        actor, reason = clean_control_actor(actor, reason)
        resolved = self._resolve_project_evidence_refs(
            [evidence_ref], allow_internal=True
        )[0]
        timestamp = control_now_iso()
        replay = False
        with self.database.transaction() as connection:
            project = self._active_project_row(connection, project_id)
            before_row = self._project_evidence_row(
                connection,
                project_id=project_id,
                object_type="project",
                object_key="scope",
                evidence_ref=resolved,
            )
            before = dict(before_row) if before_row else {}
            replay = bool(
                before
                and self._evidence_snapshot_key(before)
                == self._evidence_snapshot_key(resolved)
                and before["added_by"] == actor
                and before["reason"] == reason
            )
            if not replay:
                self._assert_expected_updated_at(project, expected_project_updated_at)
                self._upsert_project_evidence_links(
                    connection,
                    project_id=project_id,
                    object_type="project",
                    object_key="scope",
                    evidence_refs=[resolved],
                    actor=actor,
                    reason=reason,
                    timestamp=timestamp,
                )
                connection.execute(
                    "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                    (timestamp, project_id),
                )
                after_row = self._project_evidence_row(
                    connection,
                    project_id=project_id,
                    object_type="project",
                    object_key="scope",
                    evidence_ref=resolved,
                )
                after = dict(after_row)
                self.database.audit(
                    stable_id(
                        "cwaudit",
                        "certification_project_evidence_linked",
                        after["evidence_link_id"],
                        timestamp,
                    ),
                    "certification_project_evidence_linked",
                    actor,
                    "certification_project",
                    project_id,
                    before,
                    after,
                    {
                        "reason": reason,
                        "source_kind": resolved["source_kind"],
                        "upstream_write": False,
                        "external_write": False,
                        "automatic_gate_approval": False,
                        "automatic_technical_signoff": False,
                    },
                    connection=connection,
                )
        return self.certification_project_detail(project_id)

    def review_certification_project_record_evidence(
        self,
        project_id: str,
        *,
        snapshot_id: str,
        disposition: str,
        scope_note: str,
        expected_project_updated_at: str,
        actor: str,
        reason: str,
        confirm_snapshot_reviewed: bool,
        acknowledge_project_scope_only: bool,
    ) -> dict[str, Any]:
        if not confirm_snapshot_reviewed:
            raise ValueError("采用或驳回记录证据前必须显式确认已核对快照")
        if not acknowledge_project_scope_only:
            raise ValueError("必须确认记录证据只用于项目范围，不进入控制证据门")
        if not re.fullmatch(r"cwrowsnap_[0-9a-f]{20}", snapshot_id):
            raise KeyError("record_evidence_snapshot_not_found")
        if disposition not in {"adopted", "rejected"}:
            raise ValueError("记录证据处置状态无效")
        actor, reason = clean_control_actor(actor, reason)
        scope_note = safe_excerpt(scope_note, 500)
        if len(scope_note) < 4:
            raise ValueError("记录证据处置需要至少 4 个字符的项目范围说明")

        timestamp = control_now_iso()
        with self.database.transaction() as connection:
            project = self._active_project_row(connection, project_id)
            snapshot_row = connection.execute(
                """
                SELECT snapshot.snapshot_id,successor.snapshot_id AS successor_id
                FROM structured_source_record_evidence_snapshots AS snapshot
                LEFT JOIN structured_source_record_evidence_snapshots AS successor
                  ON successor.supersedes_snapshot_id=snapshot.snapshot_id
                WHERE snapshot.snapshot_id=?
                """,
                (snapshot_id,),
            ).fetchone()
            if not snapshot_row:
                raise KeyError("record_evidence_snapshot_not_found")
            if snapshot_row["successor_id"]:
                raise ValueError("只能采用或驳回当前快照，请刷新后核对最新版本")

            existing_row = connection.execute(
                """
                SELECT * FROM certification_project_record_evidence_reviews
                WHERE project_id=? AND snapshot_id=?
                """,
                (project_id, snapshot_id),
            ).fetchone()
            existing = dict(existing_row) if existing_row else None
            replay = bool(
                existing
                and existing["disposition"] == disposition
                and existing["scope_note"] == scope_note
                and existing["reviewed_by"] == actor
                and existing["reason"] == reason
            )
            if not replay:
                self._assert_expected_updated_at(project, expected_project_updated_at)
                review_id = (
                    existing["review_id"]
                    if existing
                    else stable_id("cwprojrec", project_id, snapshot_id)
                )
                version_no = int(existing["current_version"] if existing else 0) + 1
                if existing:
                    connection.execute(
                        """
                        UPDATE certification_project_record_evidence_reviews
                        SET disposition=?,scope_note=?,reviewed_by=?,reason=?,
                            current_version=?,updated_at=?
                        WHERE review_id=?
                        """,
                        (
                            disposition,
                            scope_note,
                            actor,
                            reason,
                            version_no,
                            timestamp,
                            review_id,
                        ),
                    )
                else:
                    connection.execute(
                        """
                        INSERT INTO certification_project_record_evidence_reviews(
                            review_id,project_id,snapshot_id,disposition,scope_note,
                            reviewed_by,reason,current_version,created_at,updated_at
                        ) VALUES(?,?,?,?,?,?,?,?,?,?)
                        """,
                        (
                            review_id,
                            project_id,
                            snapshot_id,
                            disposition,
                            scope_note,
                            actor,
                            reason,
                            version_no,
                            timestamp,
                            timestamp,
                        ),
                    )
                connection.execute(
                    """
                    INSERT INTO certification_project_record_evidence_review_versions(
                        version_id,review_id,project_id,snapshot_id,version_no,
                        disposition,scope_note,reviewed_by,reason,created_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        stable_id("cwprojrecv", review_id, version_no),
                        review_id,
                        project_id,
                        snapshot_id,
                        version_no,
                        disposition,
                        scope_note,
                        actor,
                        reason,
                        timestamp,
                    ),
                )
                connection.execute(
                    "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                    (timestamp, project_id),
                )
                after_row = connection.execute(
                    """
                    SELECT * FROM certification_project_record_evidence_reviews
                    WHERE review_id=?
                    """,
                    (review_id,),
                ).fetchone()
                after = dict(after_row)
                self.database.audit(
                    stable_id(
                        "cwaudit",
                        "certification_project_record_evidence_reviewed",
                        review_id,
                        version_no,
                    ),
                    "certification_project_record_evidence_reviewed",
                    actor,
                    "certification_project",
                    project_id,
                    self._project_record_evidence_audit_snapshot(existing),
                    self._project_record_evidence_audit_snapshot(after),
                    {
                        "snapshot_id": snapshot_id,
                        "disposition": disposition,
                        "review_version": version_no,
                        "project_scope_only": True,
                        "control_evidence_enabled": False,
                        "upstream_write": False,
                        "external_write": False,
                    },
                    connection=connection,
                )
        return self.certification_project_detail(project_id)

    def establish_certification_project(
        self,
        candidate_id: str,
        *,
        candidate_snapshot_hash: str,
        expected_review_version: int,
        actor: str,
        reason: str,
        confirm_scope_and_sources: bool,
        acknowledge_unassessed_technical_state: bool,
    ) -> dict[str, Any]:
        if confirm_scope_and_sources is not True:
            raise ValueError("建档前必须显式确认项目范围与来源证据")
        if acknowledge_unassessed_technical_state is not True:
            raise ValueError("建档前必须确认 Gate 与技术签字仍保持未评估")
        actor = safe_excerpt(actor, 120)
        reason = safe_excerpt(reason, 1000)
        if len(actor) < 2 or len(reason) < 4:
            raise ValueError("项目建档需要明确确认人和至少 4 个字符的原因")

        existing = self.database.one(
            "SELECT * FROM certification_projects WHERE source_candidate_id=?",
            (candidate_id,),
        )
        if existing:
            if (
                int(existing["source_review_version"]) == expected_review_version
                and existing["candidate_snapshot_hash"] == candidate_snapshot_hash
            ):
                return self.certification_project_detail(existing["project_id"])
            raise ValueError("该候选已经基于其他审核版本建立认证项目")

        detail = self.certification_intake_candidate(candidate_id)
        if candidate_snapshot_hash != detail["candidate_snapshot_hash"]:
            raise ValueError("候选证据快照已变化，请重新审阅后再建档")
        review_row = self.database.one(
            "SELECT * FROM certification_intake_reviews WHERE candidate_id=?",
            (candidate_id,),
        )
        if not review_row:
            raise ValueError("尚无试点确认草稿，不能建立认证项目")
        review = decode_certification_review(review_row)
        if int(review["current_version"]) != expected_review_version:
            raise ValueError("试点确认草稿版本已变化，请刷新后再建档")
        if review["candidate_snapshot_hash"] != candidate_snapshot_hash:
            raise ValueError("试点确认草稿未绑定当前候选证据快照")
        readiness = certification_selection_gate(detail, review)
        if not readiness["ready_for_confirmation"]:
            raise ValueError("试点确认草稿尚未达到待人工确认状态")
        if not review["project_owner"]:
            raise ValueError("建立认证项目必须先确认项目责任人")

        project_id = stable_id("cwproject", candidate_id)
        timestamp = now_iso()
        payload = {
            "project_id": project_id,
            "source_candidate_id": candidate_id,
            "source_review_version": expected_review_version,
            "candidate_snapshot_hash": candidate_snapshot_hash,
            "status": "active",
            "product": review["product"],
            "product_models": review["product_models"],
            "target_markets": review["target_markets"],
            "reported_gate": review["current_gate"],
            "project_owner": review["project_owner"],
            "evidence_scope": review["evidence_scope"],
            "evidence_status": "scope_confirmed",
            "confirmed_by": actor,
            "confirmation_reason": reason,
            "current_version": 1,
        }
        replay_project_id: Optional[str] = None
        with self.database.transaction() as connection:
            concurrent = connection.execute(
                "SELECT * FROM certification_projects WHERE source_candidate_id=?",
                (candidate_id,),
            ).fetchone()
            if concurrent:
                concurrent = dict(concurrent)
                if (
                    int(concurrent["source_review_version"]) != expected_review_version
                    or concurrent["candidate_snapshot_hash"] != candidate_snapshot_hash
                ):
                    raise ValueError("该候选已经基于其他审核版本建立认证项目")
                replay_project_id = concurrent["project_id"]
            else:
                current_review = connection.execute(
                    "SELECT * FROM certification_intake_reviews WHERE candidate_id=?",
                    (candidate_id,),
                ).fetchone()
                if (
                    not current_review
                    or int(current_review["current_version"]) != expected_review_version
                    or current_review["candidate_snapshot_hash"] != candidate_snapshot_hash
                    or current_review["status"] != "ready_for_confirmation"
                ):
                    raise ValueError("试点确认草稿已变化，请刷新后再建档")
                connection.execute(
                    """
                    INSERT INTO certification_projects(
                        project_id,source_candidate_id,source_review_version,
                        candidate_snapshot_hash,status,product,product_models_json,
                        target_markets_json,reported_gate,project_owner,evidence_scope,
                        evidence_status,confirmed_by,confirmation_reason,current_version,
                        created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        project_id,
                        candidate_id,
                        expected_review_version,
                        candidate_snapshot_hash,
                        "active",
                        review["product"],
                        json_dump(review["product_models"]),
                        json_dump(review["target_markets"]),
                        review["current_gate"],
                        review["project_owner"],
                        review["evidence_scope"],
                        "scope_confirmed",
                        actor,
                        reason,
                        1,
                        timestamp,
                        timestamp,
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO certification_project_versions(
                        version_id,project_id,version_no,payload_json,changed_by,reason,created_at
                    ) VALUES(?,?,?,?,?,?,?)
                    """,
                    (
                        stable_id("cwprojectv", project_id, 1, json_dump(payload)),
                        project_id,
                        1,
                        json_dump(payload),
                        actor,
                        reason,
                        timestamp,
                    ),
                )
                connection.executemany(
                    """
                    INSERT INTO certification_project_gates(
                        project_id,gate_code,updated_at
                    ) VALUES(?,?,?)
                    """,
                    [(project_id, code, timestamp) for code, _ in CERTIFICATION_PROJECT_GATES],
                )
                connection.executemany(
                    """
                    INSERT INTO certification_project_signoffs(
                        project_id,signoff_code,signoff_label,updated_at
                    ) VALUES(?,?,?,?)
                    """,
                    [
                        (project_id, code, label, timestamp)
                        for code, label in CERTIFICATION_SIGNOFFS
                    ],
                )
                self.database.audit(
                    stable_id("cwaudit", "certification_project_established", project_id, 1),
                    "certification_project_established",
                    actor,
                    "certification_project",
                    project_id,
                    {},
                    payload,
                    {
                        "reason": reason,
                        "source_review_version": expected_review_version,
                        "candidate_snapshot_hash": candidate_snapshot_hash,
                        "gates_created": len(CERTIFICATION_PROJECT_GATES),
                        "signoffs_created": len(CERTIFICATION_SIGNOFFS),
                        "risks_created": 0,
                        "upstream_write": False,
                        "external_write": False,
                        "automatic_gate_approval": False,
                        "automatic_technical_signoff": False,
                    },
                    connection=connection,
                )
        return self.certification_project_detail(replay_project_id or project_id)

    @staticmethod
    def _clean_project_work_item_fields(
        *,
        item_type: str,
        gate_code: str,
        title: str,
        description: str,
        owner: str,
        due_date: str,
        dependency_ids: list[Any],
        sequence_no: int,
        status: str = "planned",
        blocked_reason: str = "",
        completion_note: str = "",
    ) -> dict[str, Any]:
        if item_type not in {"action", "milestone", "deliverable"}:
            raise ValueError("项目行动计划类型无效")
        if gate_code not in {"", "G0", "G1", "G2", "G3", "G4", "G5", "G6"}:
            raise ValueError("项目行动计划 Gate 无效")
        if status not in PROJECT_WORK_ITEM_STATUSES:
            raise ValueError("项目行动计划状态无效")
        cleaned = {
            "item_type": item_type,
            "gate_code": gate_code,
            "title": safe_excerpt(title, 240),
            "description": safe_excerpt(description, 2000),
            "owner": safe_excerpt(owner, 160),
            "status": status,
            "due_date": safe_excerpt(due_date, 10),
            "blocked_reason": safe_excerpt(blocked_reason, 1000),
            "completion_note": safe_excerpt(completion_note, 2000),
            "dependency_ids": [safe_excerpt(value, 31) for value in dependency_ids],
            "sequence_no": int(sequence_no),
        }
        if len(cleaned["title"]) < 4 or len(cleaned["owner"]) < 2:
            raise ValueError("项目行动计划标题至少 4 个字符，责任人至少 2 个字符")
        if not 1 <= cleaned["sequence_no"] <= 1000:
            raise ValueError("项目行动计划顺序必须在 1 到 1000 之间")
        if cleaned["due_date"]:
            try:
                date.fromisoformat(cleaned["due_date"])
            except ValueError as error:
                raise ValueError("项目行动计划截止日期无效") from error
        dependencies = cleaned["dependency_ids"]
        if len(dependencies) > 10 or len(dependencies) != len(set(dependencies)):
            raise ValueError("项目行动计划最多包含 10 个不重复依赖项")
        if any(
            not re.fullmatch(r"cwworkitem_[0-9a-f]{20}", dependency_id)
            for dependency_id in dependencies
        ):
            raise ValueError("项目行动计划依赖项 ID 无效")
        if status == "blocked":
            if len(cleaned["blocked_reason"]) < 4:
                raise ValueError("阻断状态必须说明至少 4 个字符的阻断原因")
        elif cleaned["blocked_reason"]:
            raise ValueError("只有阻断状态才能记录阻断原因")
        if status == "completed":
            if len(cleaned["completion_note"]) < 4:
                raise ValueError("完成状态必须说明至少 4 个字符的完成人工确认")
        elif cleaned["completion_note"]:
            raise ValueError("只有完成状态才能记录完成人工确认")
        return cleaned

    @staticmethod
    def _assert_project_work_item_dependencies(
        connection: Any,
        *,
        project_id: str,
        dependency_ids: list[str],
        desired_status: str,
        work_item_id: Optional[str] = None,
    ) -> None:
        rows = [
            dict(row)
            for row in connection.execute(
                """
                SELECT work_item_id,status,dependency_ids_json
                FROM certification_project_work_items
                WHERE project_id=?
                """,
                (project_id,),
            ).fetchall()
        ]
        by_id = {row["work_item_id"]: row for row in rows}
        if work_item_id and work_item_id in dependency_ids:
            raise ValueError("项目行动计划不能依赖自身")
        missing = [item_id for item_id in dependency_ids if item_id not in by_id]
        if missing:
            raise ValueError("项目行动计划依赖项不存在或不属于当前项目")
        cancelled = [
            item_id for item_id in dependency_ids if by_id[item_id]["status"] == "cancelled"
        ]
        if cancelled:
            raise ValueError("已取消的行动项不能作为当前依赖")
        graph = {
            row["work_item_id"]: json_load(row["dependency_ids_json"], [])
            for row in rows
        }
        if work_item_id:
            graph[work_item_id] = dependency_ids
        visited: set[str] = set()
        active: set[str] = set()

        def visit(node: str) -> None:
            if node in active:
                raise ValueError("项目行动计划依赖关系不能形成循环")
            if node in visited:
                return
            active.add(node)
            for dependency_id in graph.get(node, []):
                visit(dependency_id)
            active.remove(node)
            visited.add(node)

        for node in graph:
            visit(node)
        blocking = [
            item_id for item_id in dependency_ids if by_id[item_id]["status"] != "completed"
        ]
        if desired_status in {"in_progress", "ready_for_review", "completed"} and blocking:
            raise ValueError("依赖项全部完成后才能进入当前状态")

    def create_certification_project_work_item(
        self,
        project_id: str,
        *,
        item_type: str,
        gate_code: str,
        title: str,
        description: str,
        owner: str,
        due_date: str,
        dependency_ids: list[Any],
        sequence_no: int,
        expected_project_updated_at: str,
        actor: str,
        reason: str,
        confirm_plan_scope_and_dependencies: bool,
        acknowledge_local_plan_only_no_external_task: bool,
    ) -> dict[str, Any]:
        if confirm_plan_scope_and_dependencies is not True:
            raise ValueError("建立项目行动项前必须确认范围与依赖")
        if acknowledge_local_plan_only_no_external_task is not True:
            raise ValueError("必须确认行动计划只写本机且不会创建外部任务")
        actor, reason = clean_control_actor(actor, reason)
        content = self._clean_project_work_item_fields(
            item_type=item_type,
            gate_code=gate_code,
            title=title,
            description=description,
            owner=owner,
            due_date=due_date,
            dependency_ids=dependency_ids,
            sequence_no=sequence_no,
        )
        content_hash = hashlib.sha256(
            json_dump(content).encode("utf-8")
        ).hexdigest()
        work_item_id = stable_id(
            "cwworkitem",
            project_id,
            expected_project_updated_at,
            content_hash,
        )
        work_item_version_id = stable_id("cwworkitemv", work_item_id, 1)
        timestamp = control_now_iso()
        with self.database.transaction() as connection:
            existing = connection.execute(
                "SELECT * FROM certification_project_work_items WHERE work_item_id=?",
                (work_item_id,),
            ).fetchone()
            if existing:
                return self.certification_project_detail(project_id)
            project_row = connection.execute(
                "SELECT * FROM certification_projects WHERE project_id=?", (project_id,)
            ).fetchone()
            if not project_row:
                raise KeyError("certification_project_not_found")
            project = dict(project_row)
            if project["status"] != "active":
                raise ValueError("只有 active 项目可以建立行动计划")
            self._assert_expected_updated_at(project, expected_project_updated_at)
            self._assert_project_work_item_dependencies(
                connection,
                project_id=project_id,
                dependency_ids=content["dependency_ids"],
                desired_status="planned",
            )
            dependency_ids_json = json_dump(content["dependency_ids"])
            connection.execute(
                """
                INSERT INTO certification_project_work_items(
                    work_item_id,project_id,item_type,gate_code,title,description,
                    owner,status,due_date,blocked_reason,completion_note,
                    dependency_ids_json,sequence_no,created_by,reason,
                    current_version,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    work_item_id,
                    project_id,
                    content["item_type"],
                    content["gate_code"],
                    content["title"],
                    content["description"],
                    content["owner"],
                    content["status"],
                    content["due_date"],
                    content["blocked_reason"],
                    content["completion_note"],
                    dependency_ids_json,
                    content["sequence_no"],
                    actor,
                    reason,
                    1,
                    timestamp,
                    timestamp,
                ),
            )
            connection.execute(
                """
                INSERT INTO certification_project_work_item_versions(
                    work_item_version_id,work_item_id,project_id,version_no,
                    item_type,gate_code,title,description,owner,status,due_date,
                    blocked_reason,completion_note,dependency_ids_json,sequence_no,
                    changed_by,reason,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    work_item_version_id,
                    work_item_id,
                    project_id,
                    1,
                    content["item_type"],
                    content["gate_code"],
                    content["title"],
                    content["description"],
                    content["owner"],
                    content["status"],
                    content["due_date"],
                    content["blocked_reason"],
                    content["completion_note"],
                    dependency_ids_json,
                    content["sequence_no"],
                    actor,
                    reason,
                    timestamp,
                ),
            )
            connection.execute(
                "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                (timestamp, project_id),
            )
            self.database.audit(
                stable_id("cwaudit", "project_work_item_created", work_item_id, 1),
                "certification_project_work_item_created",
                actor,
                "certification_project_work_item",
                work_item_id,
                {},
                {
                    "project_id": project_id,
                    "item_type": content["item_type"],
                    "gate_code": content["gate_code"],
                    "status": "planned",
                    "sequence_no": content["sequence_no"],
                    "content_hash": content_hash,
                },
                {
                    "reason_hash": hashlib.sha256(reason.encode("utf-8")).hexdigest(),
                    "dependency_count": len(content["dependency_ids"]),
                    "external_task_created": False,
                    "upstream_write": False,
                    "external_write": False,
                },
                connection=connection,
            )
        return self.certification_project_detail(project_id)

    def update_certification_project_work_item(
        self,
        project_id: str,
        work_item_id: str,
        *,
        item_type: str,
        gate_code: str,
        title: str,
        description: str,
        owner: str,
        status: str,
        due_date: str,
        blocked_reason: str,
        completion_note: str,
        dependency_ids: list[Any],
        sequence_no: int,
        expected_project_updated_at: str,
        expected_item_version: int,
        actor: str,
        reason: str,
        confirm_plan_scope_and_dependencies: bool,
        acknowledge_completion_not_gate_or_signoff: bool,
    ) -> dict[str, Any]:
        if confirm_plan_scope_and_dependencies is not True:
            raise ValueError("更新项目行动项前必须确认范围与依赖")
        if acknowledge_completion_not_gate_or_signoff is not True:
            raise ValueError("必须确认行动项完成不会批准 Gate 或完成技术签字")
        actor, reason = clean_control_actor(actor, reason)
        content = self._clean_project_work_item_fields(
            item_type=item_type,
            gate_code=gate_code,
            title=title,
            description=description,
            owner=owner,
            status=status,
            due_date=due_date,
            blocked_reason=blocked_reason,
            completion_note=completion_note,
            dependency_ids=dependency_ids,
            sequence_no=sequence_no,
        )
        content_hash = hashlib.sha256(
            json_dump(content).encode("utf-8")
        ).hexdigest()
        wrote_version = False
        with self.database.transaction() as connection:
            project_row = connection.execute(
                "SELECT * FROM certification_projects WHERE project_id=?", (project_id,)
            ).fetchone()
            if not project_row:
                raise KeyError("certification_project_not_found")
            project = dict(project_row)
            if project["status"] != "active":
                raise ValueError("只有 active 项目可以更新行动计划")
            item_row = connection.execute(
                """
                SELECT * FROM certification_project_work_items
                WHERE project_id=? AND work_item_id=?
                """,
                (project_id, work_item_id),
            ).fetchone()
            if not item_row:
                raise KeyError("certification_project_work_item_not_found")
            item = dict(item_row)
            current_content = {
                "item_type": item["item_type"],
                "gate_code": item["gate_code"],
                "title": item["title"],
                "description": item["description"],
                "owner": item["owner"],
                "status": item["status"],
                "due_date": item["due_date"],
                "blocked_reason": item["blocked_reason"],
                "completion_note": item["completion_note"],
                "dependency_ids": json_load(item["dependency_ids_json"], []),
                "sequence_no": item["sequence_no"],
            }
            if current_content == content and item["current_version"] in {
                expected_item_version,
                expected_item_version + 1,
            }:
                return self.certification_project_detail(project_id)
            self._assert_expected_updated_at(project, expected_project_updated_at)
            if item["current_version"] != expected_item_version:
                raise ValueError("项目行动项版本已变化，请刷新后再提交")
            if content["status"] not in PROJECT_WORK_ITEM_TRANSITIONS[item["status"]]:
                raise ValueError("项目行动项状态转换无效")
            if item["status"] in {"completed", "cancelled"}:
                raise ValueError("已完成或已取消的行动项不可直接覆盖，请建立后续行动项")
            self._assert_project_work_item_dependencies(
                connection,
                project_id=project_id,
                dependency_ids=content["dependency_ids"],
                desired_status=content["status"],
                work_item_id=work_item_id,
            )
            next_version = item["current_version"] + 1
            timestamp = control_now_iso()
            dependency_ids_json = json_dump(content["dependency_ids"])
            connection.execute(
                """
                UPDATE certification_project_work_items
                SET item_type=?,gate_code=?,title=?,description=?,owner=?,status=?,
                    due_date=?,blocked_reason=?,completion_note=?,dependency_ids_json=?,
                    sequence_no=?,reason=?,current_version=?,updated_at=?
                WHERE project_id=? AND work_item_id=? AND current_version=?
                """,
                (
                    content["item_type"],
                    content["gate_code"],
                    content["title"],
                    content["description"],
                    content["owner"],
                    content["status"],
                    content["due_date"],
                    content["blocked_reason"],
                    content["completion_note"],
                    dependency_ids_json,
                    content["sequence_no"],
                    reason,
                    next_version,
                    timestamp,
                    project_id,
                    work_item_id,
                    expected_item_version,
                ),
            )
            connection.execute(
                """
                INSERT INTO certification_project_work_item_versions(
                    work_item_version_id,work_item_id,project_id,version_no,
                    item_type,gate_code,title,description,owner,status,due_date,
                    blocked_reason,completion_note,dependency_ids_json,sequence_no,
                    changed_by,reason,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    stable_id("cwworkitemv", work_item_id, next_version),
                    work_item_id,
                    project_id,
                    next_version,
                    content["item_type"],
                    content["gate_code"],
                    content["title"],
                    content["description"],
                    content["owner"],
                    content["status"],
                    content["due_date"],
                    content["blocked_reason"],
                    content["completion_note"],
                    dependency_ids_json,
                    content["sequence_no"],
                    actor,
                    reason,
                    timestamp,
                ),
            )
            connection.execute(
                "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                (timestamp, project_id),
            )
            before_hash = hashlib.sha256(
                json_dump(current_content).encode("utf-8")
            ).hexdigest()
            self.database.audit(
                stable_id(
                    "cwaudit", "project_work_item_updated", work_item_id, next_version
                ),
                "certification_project_work_item_updated",
                actor,
                "certification_project_work_item",
                work_item_id,
                {
                    "version": item["current_version"],
                    "status": item["status"],
                    "content_hash": before_hash,
                },
                {
                    "version": next_version,
                    "status": content["status"],
                    "content_hash": content_hash,
                },
                {
                    "reason_hash": hashlib.sha256(reason.encode("utf-8")).hexdigest(),
                    "dependency_count": len(content["dependency_ids"]),
                    "completion_approves_gate": False,
                    "completion_completes_signoff": False,
                    "external_task_created": False,
                    "upstream_write": False,
                    "external_write": False,
                },
                connection=connection,
            )
            wrote_version = True
        if not wrote_version:
            return self.certification_project_detail(project_id)
        return self.certification_project_detail(project_id)

    @staticmethod
    def _clean_project_nonconformity_fields(
        *,
        gate_code: str,
        origin_type: str,
        title: str,
        observed_fact: str,
        requirement_ref: str,
        affected_scope: str,
        severity: str,
        owner: str,
        target_date: str,
        status: str,
        root_cause_state: str,
        root_cause_method: str,
        root_cause_summary: str,
        corrective_work_item_ids: list[Any],
        verification_summary: str,
        finding_evidence_refs: list[dict[str, Any]],
        verification_evidence_refs: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if gate_code not in {"", "G0", "G1", "G2", "G3", "G4", "G5", "G6"}:
            raise ValueError("不符合项 Gate 无效")
        if origin_type not in PROJECT_NONCONFORMITY_ORIGINS:
            raise ValueError("不符合项来源类型无效")
        if severity not in {"unknown", "low", "medium", "high", "critical"}:
            raise ValueError("不符合项严重度无效")
        if status not in PROJECT_NONCONFORMITY_STATUSES:
            raise ValueError("不符合项状态无效")
        if root_cause_state not in {"unassessed", "hypothesis", "confirmed"}:
            raise ValueError("根因状态无效")
        cleaned = {
            "gate_code": gate_code,
            "origin_type": origin_type,
            "title": safe_excerpt(title, 240),
            "observed_fact": safe_excerpt(observed_fact, 3000),
            "requirement_ref": safe_excerpt(requirement_ref, 500),
            "affected_scope": safe_excerpt(affected_scope, 2000),
            "severity": severity,
            "owner": safe_excerpt(owner, 160),
            "target_date": safe_excerpt(target_date, 10),
            "status": status,
            "root_cause_state": root_cause_state,
            "root_cause_method": safe_excerpt(root_cause_method, 160),
            "root_cause_summary": safe_excerpt(root_cause_summary, 3000),
            "corrective_work_item_ids": [
                safe_excerpt(value, 31) for value in corrective_work_item_ids
            ],
            "verification_summary": safe_excerpt(verification_summary, 3000),
            "finding_evidence_refs": finding_evidence_refs,
            "verification_evidence_refs": verification_evidence_refs,
        }
        if (
            len(cleaned["title"]) < 4
            or len(cleaned["observed_fact"]) < 8
            or len(cleaned["affected_scope"]) < 4
            or len(cleaned["owner"]) < 2
        ):
            raise ValueError("不符合项标题、来源事实、影响范围和责任人不完整")
        if cleaned["target_date"]:
            try:
                date.fromisoformat(cleaned["target_date"])
            except ValueError as error:
                raise ValueError("不符合项目标日期无效") from error
        work_item_ids = cleaned["corrective_work_item_ids"]
        if len(work_item_ids) > 20 or len(work_item_ids) != len(set(work_item_ids)):
            raise ValueError("整改行动最多关联 20 个不重复项目计划项")
        if any(
            not re.fullmatch(r"cwworkitem_[0-9a-f]{20}", item_id)
            for item_id in work_item_ids
        ):
            raise ValueError("整改行动计划项 ID 无效")
        if not cleaned["finding_evidence_refs"]:
            raise ValueError("登记不符合项至少需要一条来源事实证据")
        if root_cause_state == "unassessed":
            if cleaned["root_cause_method"] or cleaned["root_cause_summary"]:
                raise ValueError("根因未评估时不能填写根因方法或结论")
        elif (
            len(cleaned["root_cause_method"]) < 2
            or len(cleaned["root_cause_summary"]) < 8
        ):
            raise ValueError("根因假设或确认需要方法和至少 8 个字符的说明")
        if status == "open":
            if root_cause_state != "unassessed" or work_item_ids:
                raise ValueError("开放状态必须保持根因未评估且不关联整改行动")
        elif status == "analysis_in_progress":
            if root_cause_state not in {"hypothesis", "confirmed"}:
                raise ValueError("进入根因分析必须记录根因假设或人工确认")
        else:
            if root_cause_state != "confirmed":
                raise ValueError("进入整改、验证或关闭前必须人工确认根因")
            if not work_item_ids:
                raise ValueError("进入整改、验证或关闭前至少关联一个项目计划项")
        if status not in {"verification_pending", "closed"} and cleaned[
            "verification_summary"
        ]:
            raise ValueError("只有待验证或已关闭状态可以记录验证说明")
        if status not in {"verification_pending", "closed"} and cleaned[
            "verification_evidence_refs"
        ]:
            raise ValueError("只有待验证或已关闭状态可以记录验证证据")
        if status == "closed":
            if len(cleaned["verification_summary"]) < 8:
                raise ValueError("关闭不符合项需要至少 8 个字符的验证结论")
            if not any(
                item.get("evidence_status") == "confirmed"
                for item in cleaned["verification_evidence_refs"]
            ):
                raise ValueError("关闭不符合项至少需要一条 confirmed 验证证据")
        return cleaned

    @staticmethod
    def _assert_nonconformity_corrective_work_items(
        connection: Any,
        *,
        project_id: str,
        work_item_ids: list[str],
        desired_status: str,
    ) -> None:
        if not work_item_ids:
            return
        rows = [
            dict(row)
            for row in connection.execute(
                """
                SELECT work_item_id,status FROM certification_project_work_items
                WHERE project_id=?
                """,
                (project_id,),
            ).fetchall()
        ]
        by_id = {row["work_item_id"]: row for row in rows}
        if any(item_id not in by_id for item_id in work_item_ids):
            raise ValueError("整改行动计划项不存在或不属于当前项目")
        if any(by_id[item_id]["status"] == "cancelled" for item_id in work_item_ids):
            raise ValueError("已取消的计划项不能作为整改行动")
        if desired_status in {"verification_pending", "closed"} and any(
            by_id[item_id]["status"] != "completed" for item_id in work_item_ids
        ):
            raise ValueError("全部整改行动完成后才能进入验证或关闭状态")

    def create_certification_project_nonconformity(
        self,
        project_id: str,
        *,
        gate_code: str,
        origin_type: str,
        title: str,
        observed_fact: str,
        requirement_ref: str,
        affected_scope: str,
        severity: str,
        owner: str,
        target_date: str,
        finding_evidence_refs: list[Any],
        expected_project_updated_at: str,
        actor: str,
        reason: str,
        confirm_finding_scope_and_evidence: bool,
        acknowledge_manual_ncr_not_gate_or_risk: bool,
    ) -> dict[str, Any]:
        if confirm_finding_scope_and_evidence is not True:
            raise ValueError("登记不符合项前必须确认来源事实、范围与证据")
        if acknowledge_manual_ncr_not_gate_or_risk is not True:
            raise ValueError("必须确认不符合项不会自动改变 Gate、签字或风险")
        actor, reason = clean_control_actor(actor, reason)
        finding_evidence = self._resolve_project_evidence_refs(
            finding_evidence_refs
        )
        content = self._clean_project_nonconformity_fields(
            gate_code=gate_code,
            origin_type=origin_type,
            title=title,
            observed_fact=observed_fact,
            requirement_ref=requirement_ref,
            affected_scope=affected_scope,
            severity=severity,
            owner=owner,
            target_date=target_date,
            status="open",
            root_cause_state="unassessed",
            root_cause_method="",
            root_cause_summary="",
            corrective_work_item_ids=[],
            verification_summary="",
            finding_evidence_refs=finding_evidence,
            verification_evidence_refs=[],
        )
        content_hash = hashlib.sha256(json_dump(content).encode("utf-8")).hexdigest()
        nonconformity_id = stable_id(
            "cwncr", project_id, expected_project_updated_at, content_hash
        )
        timestamp = control_now_iso()
        with self.database.transaction() as connection:
            existing = connection.execute(
                """
                SELECT 1 FROM certification_project_nonconformities
                WHERE nonconformity_id=?
                """,
                (nonconformity_id,),
            ).fetchone()
            if existing:
                return self.certification_project_detail(project_id)
            project = self._active_project_row(connection, project_id)
            self._assert_expected_updated_at(project, expected_project_updated_at)
            finding_json = json_dump(content["finding_evidence_refs"])
            values = (
                nonconformity_id,
                project_id,
                content["gate_code"],
                content["origin_type"],
                content["title"],
                content["observed_fact"],
                content["requirement_ref"],
                content["affected_scope"],
                content["severity"],
                content["owner"],
                content["target_date"],
                "open",
                "unassessed",
                "",
                "",
                "[]",
                "",
                finding_json,
                "[]",
                actor,
                reason,
                timestamp,
                timestamp,
            )
            connection.execute(
                """
                INSERT INTO certification_project_nonconformities(
                    nonconformity_id,project_id,gate_code,origin_type,title,
                    observed_fact,requirement_ref,affected_scope,severity,owner,
                    target_date,status,root_cause_state,root_cause_method,
                    root_cause_summary,corrective_work_item_ids_json,
                    verification_summary,finding_evidence_refs_json,
                    verification_evidence_refs_json,created_by,reason,
                    current_version,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?)
                """,
                values,
            )
            connection.execute(
                """
                INSERT INTO certification_project_nonconformity_versions(
                    nonconformity_version_id,nonconformity_id,project_id,version_no,
                    gate_code,origin_type,title,observed_fact,requirement_ref,
                    affected_scope,severity,owner,target_date,status,root_cause_state,
                    root_cause_method,root_cause_summary,corrective_work_item_ids_json,
                    verification_summary,finding_evidence_refs_json,
                    verification_evidence_refs_json,changed_by,reason,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    stable_id("cwncrv", nonconformity_id, 1),
                    nonconformity_id,
                    project_id,
                    1,
                    *values[2:19],
                    actor,
                    reason,
                    timestamp,
                ),
            )
            connection.execute(
                "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                (timestamp, project_id),
            )
            self.database.audit(
                stable_id("cwaudit", "project_nonconformity_created", nonconformity_id, 1),
                "certification_project_nonconformity_created",
                actor,
                "certification_project_nonconformity",
                nonconformity_id,
                {},
                {
                    "project_id": project_id,
                    "gate_code": content["gate_code"],
                    "origin_type": content["origin_type"],
                    "severity": content["severity"],
                    "status": "open",
                    "content_hash": content_hash,
                },
                {
                    "reason_hash": hashlib.sha256(reason.encode("utf-8")).hexdigest(),
                    "finding_evidence_count": len(finding_evidence),
                    "automatic_root_cause": False,
                    "automatic_risk_created": False,
                    "gate_mutated": False,
                    "signoff_mutated": False,
                    "upstream_write": False,
                    "external_write": False,
                },
                connection=connection,
            )
        return self.certification_project_detail(project_id)

    def update_certification_project_nonconformity(
        self,
        project_id: str,
        nonconformity_id: str,
        *,
        gate_code: str,
        origin_type: str,
        title: str,
        observed_fact: str,
        requirement_ref: str,
        affected_scope: str,
        severity: str,
        owner: str,
        target_date: str,
        status: str,
        root_cause_state: str,
        root_cause_method: str,
        root_cause_summary: str,
        corrective_work_item_ids: list[Any],
        verification_summary: str,
        finding_evidence_refs: list[Any],
        verification_evidence_refs: list[Any],
        expected_project_updated_at: str,
        expected_nonconformity_version: int,
        actor: str,
        reason: str,
        confirm_analysis_actions_and_evidence: bool,
        acknowledge_closure_not_gate_signoff_or_risk: bool,
    ) -> dict[str, Any]:
        if confirm_analysis_actions_and_evidence is not True:
            raise ValueError("更新不符合项前必须确认分析、整改行动与证据")
        if acknowledge_closure_not_gate_signoff_or_risk is not True:
            raise ValueError("必须确认不符合项关闭不会改变 Gate、签字或风险")
        actor, reason = clean_control_actor(actor, reason)
        finding_evidence = self._resolve_project_evidence_refs(
            finding_evidence_refs
        )
        verification_evidence = self._resolve_project_evidence_refs(
            verification_evidence_refs
        )
        content = self._clean_project_nonconformity_fields(
            gate_code=gate_code,
            origin_type=origin_type,
            title=title,
            observed_fact=observed_fact,
            requirement_ref=requirement_ref,
            affected_scope=affected_scope,
            severity=severity,
            owner=owner,
            target_date=target_date,
            status=status,
            root_cause_state=root_cause_state,
            root_cause_method=root_cause_method,
            root_cause_summary=root_cause_summary,
            corrective_work_item_ids=corrective_work_item_ids,
            verification_summary=verification_summary,
            finding_evidence_refs=finding_evidence,
            verification_evidence_refs=verification_evidence,
        )
        content_hash = hashlib.sha256(json_dump(content).encode("utf-8")).hexdigest()
        with self.database.transaction() as connection:
            project = self._active_project_row(connection, project_id)
            row = connection.execute(
                """
                SELECT * FROM certification_project_nonconformities
                WHERE project_id=? AND nonconformity_id=?
                """,
                (project_id, nonconformity_id),
            ).fetchone()
            if not row:
                raise KeyError("certification_project_nonconformity_not_found")
            current = decode_certification_project_nonconformity_version(dict(row))
            current.pop("created_by", None)
            current.pop("current_version", None)
            current.pop("created_at", None)
            current.pop("updated_at", None)
            current.pop("reason", None)
            current.pop("nonconformity_id", None)
            current.pop("project_id", None)
            if current == content and int(row["current_version"]) in {
                expected_nonconformity_version,
                expected_nonconformity_version + 1,
            }:
                return self.certification_project_detail(project_id)
            self._assert_expected_updated_at(project, expected_project_updated_at)
            if int(row["current_version"]) != expected_nonconformity_version:
                raise ValueError("不符合项版本已变化，请刷新后再提交")
            if status not in PROJECT_NONCONFORMITY_TRANSITIONS[row["status"]]:
                raise ValueError("不符合项状态转换无效")
            if row["status"] == "closed" and status == "closed":
                raise ValueError("已关闭不符合项不可直接覆盖；出现新事实时请重开")
            if row["status"] == "closed" and status == "open":
                previous_finding = json_load(row["finding_evidence_refs_json"], [])
                if finding_evidence == previous_finding:
                    raise ValueError("重开不符合项必须提交说明新事实的来源证据")
            self._assert_nonconformity_corrective_work_items(
                connection,
                project_id=project_id,
                work_item_ids=content["corrective_work_item_ids"],
                desired_status=status,
            )
            next_version = int(row["current_version"]) + 1
            timestamp = control_now_iso()
            work_items_json = json_dump(content["corrective_work_item_ids"])
            finding_json = json_dump(content["finding_evidence_refs"])
            verification_json = json_dump(content["verification_evidence_refs"])
            connection.execute(
                """
                UPDATE certification_project_nonconformities
                SET gate_code=?,origin_type=?,title=?,observed_fact=?,requirement_ref=?,
                    affected_scope=?,severity=?,owner=?,target_date=?,status=?,
                    root_cause_state=?,root_cause_method=?,root_cause_summary=?,
                    corrective_work_item_ids_json=?,verification_summary=?,
                    finding_evidence_refs_json=?,verification_evidence_refs_json=?,
                    reason=?,current_version=?,updated_at=?
                WHERE project_id=? AND nonconformity_id=? AND current_version=?
                """,
                (
                    content["gate_code"],
                    content["origin_type"],
                    content["title"],
                    content["observed_fact"],
                    content["requirement_ref"],
                    content["affected_scope"],
                    content["severity"],
                    content["owner"],
                    content["target_date"],
                    content["status"],
                    content["root_cause_state"],
                    content["root_cause_method"],
                    content["root_cause_summary"],
                    work_items_json,
                    content["verification_summary"],
                    finding_json,
                    verification_json,
                    reason,
                    next_version,
                    timestamp,
                    project_id,
                    nonconformity_id,
                    expected_nonconformity_version,
                ),
            )
            connection.execute(
                """
                INSERT INTO certification_project_nonconformity_versions(
                    nonconformity_version_id,nonconformity_id,project_id,version_no,
                    gate_code,origin_type,title,observed_fact,requirement_ref,
                    affected_scope,severity,owner,target_date,status,root_cause_state,
                    root_cause_method,root_cause_summary,corrective_work_item_ids_json,
                    verification_summary,finding_evidence_refs_json,
                    verification_evidence_refs_json,changed_by,reason,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    stable_id("cwncrv", nonconformity_id, next_version),
                    nonconformity_id,
                    project_id,
                    next_version,
                    content["gate_code"],
                    content["origin_type"],
                    content["title"],
                    content["observed_fact"],
                    content["requirement_ref"],
                    content["affected_scope"],
                    content["severity"],
                    content["owner"],
                    content["target_date"],
                    content["status"],
                    content["root_cause_state"],
                    content["root_cause_method"],
                    content["root_cause_summary"],
                    work_items_json,
                    content["verification_summary"],
                    finding_json,
                    verification_json,
                    actor,
                    reason,
                    timestamp,
                ),
            )
            connection.execute(
                "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                (timestamp, project_id),
            )
            before_content = {
                key: current[key] for key in content if key in current
            }
            self.database.audit(
                stable_id(
                    "cwaudit",
                    "project_nonconformity_updated",
                    nonconformity_id,
                    next_version,
                ),
                "certification_project_nonconformity_updated",
                actor,
                "certification_project_nonconformity",
                nonconformity_id,
                {
                    "version": row["current_version"],
                    "status": row["status"],
                    "content_hash": hashlib.sha256(
                        json_dump(before_content).encode("utf-8")
                    ).hexdigest(),
                },
                {
                    "version": next_version,
                    "status": content["status"],
                    "content_hash": content_hash,
                },
                {
                    "reason_hash": hashlib.sha256(reason.encode("utf-8")).hexdigest(),
                    "root_cause_state": content["root_cause_state"],
                    "corrective_work_item_count": len(
                        content["corrective_work_item_ids"]
                    ),
                    "finding_evidence_count": len(finding_evidence),
                    "verification_evidence_count": len(verification_evidence),
                    "closure_approves_gate": False,
                    "closure_completes_signoff": False,
                    "closure_closes_risk": False,
                    "upstream_write": False,
                    "external_write": False,
                },
                connection=connection,
            )
        return self.certification_project_detail(project_id)

    @staticmethod
    def _bounded_unique_test_values(
        values: Any, *, label: str, minimum: int = 1, maximum: int = 20
    ) -> list[str]:
        if not isinstance(values, list) or not minimum <= len(values) <= maximum:
            raise ValueError(f"{label}必须包含 {minimum}-{maximum} 项")
        cleaned: list[str] = []
        for value in values:
            item = safe_excerpt(value, 160)
            if len(item) < 2:
                raise ValueError(f"{label}每项至少需要 2 个字符")
            if item in cleaned:
                raise ValueError(f"{label}不能重复")
            cleaned.append(item)
        return cleaned

    def _test_plan_baseline_context(
        self,
        connection: Any,
        *,
        project_id: str,
        baseline_id: str,
        expected_baseline_version: int,
    ) -> dict[str, Any]:
        row = connection.execute(
            """
            SELECT baseline.baseline_id,baseline.current_version,
                   version.content_hash,version.review_status,
                   review.baseline_version_no AS reviewed_baseline_version_no,
                   review.baseline_content_hash AS reviewed_baseline_content_hash,
                   review.decision AS review_decision
            FROM certification_project_configuration_baselines AS baseline
            JOIN certification_project_configuration_baseline_versions AS version
              ON version.baseline_id=baseline.baseline_id
             AND version.version_no=baseline.current_version
            LEFT JOIN certification_project_configuration_baseline_reviews AS review
              ON review.baseline_id=baseline.baseline_id
             AND review.project_id=baseline.project_id
            WHERE baseline.baseline_id=? AND baseline.project_id=?
            """,
            (baseline_id, project_id),
        ).fetchone()
        if not row:
            raise KeyError("configuration_baseline_not_found")
        context = dict(row)
        if int(context["current_version"]) != int(expected_baseline_version):
            raise ValueError("配置基线版本已变化，请刷新后重新核对送测计划")
        context["technical_review_accepted"] = bool(
            context.get("review_decision") == "accepted"
            and context.get("reviewed_baseline_version_no") is not None
            and int(context["reviewed_baseline_version_no"])
            == int(context["current_version"])
            and context.get("reviewed_baseline_content_hash") == context["content_hash"]
        )
        return context

    def _clean_project_test_plan_fields(
        self,
        connection: Any,
        *,
        project: dict[str, Any],
        baseline_id: str,
        expected_baseline_version: int,
        gate_code: str,
        title: str,
        test_type: str,
        laboratory: str,
        test_basis: list[Any],
        model_scope: list[Any],
        sample_configuration: str,
        software_version: str,
        operating_modes: list[Any],
        worst_case_rationale: str,
        planned_start_date: str,
        planned_end_date: str,
        owner: str,
        status: str,
        evidence_refs: list[Any],
    ) -> tuple[dict[str, Any], str, str, dict[str, Any]]:
        if not re.fullmatch(r"cwbase_[0-9a-f]{20}", baseline_id):
            raise KeyError("configuration_baseline_not_found")
        if gate_code not in {"G2", "G3"}:
            raise ValueError("送测计划只能绑定 G2 或 G3")
        if test_type not in {
            "internal_precheck",
            "third_party_formal",
            "witnessed",
            "verification",
            "other",
        }:
            raise ValueError("送测计划类型无效")
        if status not in PROJECT_TEST_PLAN_STATUSES:
            raise ValueError("送测计划状态无效")
        title = safe_excerpt(title, 240)
        laboratory = safe_excerpt(laboratory, 200)
        sample_configuration = safe_excerpt(sample_configuration, 3000)
        software_version = safe_excerpt(software_version, 160)
        worst_case_rationale = safe_excerpt(worst_case_rationale, 3000)
        owner = safe_excerpt(owner, 160)
        if (
            len(title) < 4
            or len(laboratory) < 2
            or len(sample_configuration) < 8
            or len(worst_case_rationale) < 8
            or len(owner) < 2
        ):
            raise ValueError("送测计划的标题、实验室、样机配置、最差工况和责任人不完整")
        basis = self._bounded_unique_test_values(test_basis, label="测试依据")
        modes = self._bounded_unique_test_values(operating_modes, label="运行工况")
        models = self._bounded_unique_test_values(model_scope, label="适用型号")
        allowed_models = set(json_load(project.get("product_models_json"), []))
        if any(model not in allowed_models for model in models):
            raise ValueError("送测计划型号必须来自当前项目已确认型号范围")
        for value, label in (
            (planned_start_date, "计划开始日期"),
            (planned_end_date, "计划结束日期"),
        ):
            if value:
                try:
                    datetime.strptime(value, "%Y-%m-%d")
                except ValueError as error:
                    raise ValueError(f"{label}必须为有效的 YYYY-MM-DD") from error
        if planned_start_date and planned_end_date and planned_end_date < planned_start_date:
            raise ValueError("计划结束日期不能早于开始日期")
        evidence = self._resolve_project_evidence_refs(evidence_refs)
        baseline = self._test_plan_baseline_context(
            connection,
            project_id=project["project_id"],
            baseline_id=baseline_id,
            expected_baseline_version=expected_baseline_version,
        )
        if status in {"ready_for_review", "scheduled", "in_execution", "closed"}:
            if baseline["review_status"] != "ready_for_review":
                raise ValueError("送测计划进入复核后必须绑定待复核配置基线")
            if not any(item["evidence_status"] == "confirmed" for item in evidence):
                raise ValueError("送测计划进入复核后至少需要一条 confirmed HTTPS 证据")
        if status in {"scheduled", "in_execution", "closed"}:
            if not baseline["technical_review_accepted"]:
                raise ValueError("送测排期前配置基线必须完成当前版本专业接受")
            if not planned_start_date or not planned_end_date:
                raise ValueError("送测排期必须记录计划开始和结束日期")
        payload = {
            "baseline_id": baseline_id,
            "baseline_version_no": int(baseline["current_version"]),
            "baseline_content_hash": baseline["content_hash"],
            "gate_code": gate_code,
            "title": title,
            "test_type": test_type,
            "laboratory": laboratory,
            "test_basis": basis,
            "model_scope": models,
            "sample_configuration": sample_configuration,
            "software_version": software_version,
            "operating_modes": modes,
            "worst_case_rationale": worst_case_rationale,
            "planned_start_date": planned_start_date,
            "planned_end_date": planned_end_date,
            "owner": owner,
            "status": status,
            "evidence_refs": evidence,
        }
        content_hash = hashlib.sha256(json_dump(payload).encode("utf-8")).hexdigest()
        execution_payload = {key: value for key, value in payload.items() if key != "status"}
        execution_fingerprint = hashlib.sha256(
            json_dump(execution_payload).encode("utf-8")
        ).hexdigest()
        return payload, content_hash, execution_fingerprint, baseline

    @staticmethod
    def _test_plan_sql_values(
        payload: dict[str, Any], content_hash: str, execution_fingerprint: str
    ) -> tuple[Any, ...]:
        return (
            payload["baseline_id"],
            payload["baseline_version_no"],
            payload["baseline_content_hash"],
            payload["gate_code"],
            payload["title"],
            payload["test_type"],
            payload["laboratory"],
            json_dump(payload["test_basis"]),
            json_dump(payload["model_scope"]),
            payload["sample_configuration"],
            payload["software_version"],
            json_dump(payload["operating_modes"]),
            payload["worst_case_rationale"],
            payload["planned_start_date"],
            payload["planned_end_date"],
            payload["owner"],
            payload["status"],
            json_dump(payload["evidence_refs"]),
            content_hash,
            execution_fingerprint,
        )

    @staticmethod
    def _test_plan_audit_snapshot(
        *,
        test_plan_id: str,
        version_no: int,
        payload: dict[str, Any],
        content_hash: str,
        execution_fingerprint: str,
    ) -> dict[str, Any]:
        return {
            "test_plan_id": test_plan_id,
            "version_no": version_no,
            "baseline_id": payload["baseline_id"],
            "baseline_version_no": payload["baseline_version_no"],
            "gate_code": payload["gate_code"],
            "test_type": payload["test_type"],
            "status": payload["status"],
            "test_basis_count": len(payload["test_basis"]),
            "model_scope_count": len(payload["model_scope"]),
            "operating_mode_count": len(payload["operating_modes"]),
            "evidence_count": len(payload["evidence_refs"]),
            "content_hash": content_hash,
            "execution_fingerprint": execution_fingerprint,
        }

    def _insert_project_test_plan_version(
        self,
        connection: Any,
        *,
        test_plan_id: str,
        project_id: str,
        version_no: int,
        payload: dict[str, Any],
        content_hash: str,
        execution_fingerprint: str,
        actor: str,
        reason: str,
        timestamp: str,
    ) -> None:
        connection.execute(
            """
            INSERT INTO certification_project_test_plan_versions(
                test_plan_version_id,test_plan_id,project_id,version_no,
                baseline_id,baseline_version_no,baseline_content_hash,gate_code,
                title,test_type,laboratory,test_basis_json,model_scope_json,
                sample_configuration,software_version,operating_modes_json,
                worst_case_rationale,planned_start_date,planned_end_date,owner,status,
                evidence_refs_json,content_hash,execution_fingerprint,
                changed_by,reason,created_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                stable_id("cwtestplanv", test_plan_id, version_no, content_hash),
                test_plan_id,
                project_id,
                version_no,
                *self._test_plan_sql_values(payload, content_hash, execution_fingerprint),
                actor,
                reason,
                timestamp,
            ),
        )

    def create_certification_project_test_plan(
        self,
        project_id: str,
        *,
        baseline_id: str,
        expected_baseline_version: int,
        gate_code: str,
        title: str,
        test_type: str,
        laboratory: str,
        test_basis: list[Any],
        model_scope: list[Any],
        sample_configuration: str,
        software_version: str,
        operating_modes: list[Any],
        worst_case_rationale: str,
        planned_start_date: str,
        planned_end_date: str,
        owner: str,
        evidence_refs: list[Any],
        expected_project_updated_at: str,
        actor: str,
        reason: str,
        confirm_sample_basis_and_worst_case: bool,
        acknowledge_plan_not_gate_signoff_or_dispatch: bool,
    ) -> dict[str, Any]:
        if confirm_sample_basis_and_worst_case is not True:
            raise ValueError("建立送测计划前必须确认样机、依据和最差工况")
        if acknowledge_plan_not_gate_signoff_or_dispatch is not True:
            raise ValueError("必须确认送测计划不会自动批准 Gate、完成签字或外发")
        actor, reason = clean_control_actor(actor, reason)
        timestamp = control_now_iso()
        with self.database.transaction() as connection:
            project = self._active_project_row(connection, project_id)
            payload, content_hash, execution_fingerprint, _ = (
                self._clean_project_test_plan_fields(
                    connection,
                    project=project,
                    baseline_id=baseline_id,
                    expected_baseline_version=expected_baseline_version,
                    gate_code=gate_code,
                    title=title,
                    test_type=test_type,
                    laboratory=laboratory,
                    test_basis=test_basis,
                    model_scope=model_scope,
                    sample_configuration=sample_configuration,
                    software_version=software_version,
                    operating_modes=operating_modes,
                    worst_case_rationale=worst_case_rationale,
                    planned_start_date=planned_start_date,
                    planned_end_date=planned_end_date,
                    owner=owner,
                    status="draft",
                    evidence_refs=evidence_refs,
                )
            )
            test_plan_id = stable_id(
                "cwtestplan", project_id, title.casefold(), baseline_id
            )
            existing = connection.execute(
                "SELECT * FROM certification_project_test_plans WHERE test_plan_id=?",
                (test_plan_id,),
            ).fetchone()
            if existing:
                if (
                    existing["content_hash"] == content_hash
                    and existing["created_by"] == actor
                    and existing["reason"] == reason
                ):
                    return self.certification_project_detail(project_id)
                raise ValueError("同名送测计划已存在，请在现有计划上追加修订")
            self._assert_expected_updated_at(project, expected_project_updated_at)
            values = self._test_plan_sql_values(
                payload, content_hash, execution_fingerprint
            )
            connection.execute(
                """
                INSERT INTO certification_project_test_plans(
                    test_plan_id,project_id,baseline_id,baseline_version_no,
                    baseline_content_hash,gate_code,title,test_type,laboratory,
                    test_basis_json,model_scope_json,sample_configuration,
                    software_version,operating_modes_json,worst_case_rationale,
                    planned_start_date,planned_end_date,owner,status,evidence_refs_json,
                    content_hash,execution_fingerprint,created_by,reason,current_version,
                    created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?)
                """,
                (test_plan_id, project_id, *values, actor, reason, timestamp, timestamp),
            )
            self._insert_project_test_plan_version(
                connection,
                test_plan_id=test_plan_id,
                project_id=project_id,
                version_no=1,
                payload=payload,
                content_hash=content_hash,
                execution_fingerprint=execution_fingerprint,
                actor=actor,
                reason=reason,
                timestamp=timestamp,
            )
            connection.execute(
                "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                (timestamp, project_id),
            )
            self.database.audit(
                stable_id("cwaudit", "project_test_plan_saved", test_plan_id, 1),
                "certification_project_test_plan_saved",
                actor,
                "certification_project_test_plan",
                test_plan_id,
                {},
                self._test_plan_audit_snapshot(
                    test_plan_id=test_plan_id,
                    version_no=1,
                    payload=payload,
                    content_hash=content_hash,
                    execution_fingerprint=execution_fingerprint,
                ),
                {
                    "reason_hash": hashlib.sha256(reason.encode("utf-8")).hexdigest(),
                    "manual_plan_only": True,
                    "automatic_ncr": False,
                    "gate_mutated": False,
                    "signoff_mutated": False,
                    "upstream_write": False,
                    "external_write": False,
                },
                connection=connection,
            )
        return self.certification_project_detail(project_id)

    def update_certification_project_test_plan(
        self,
        project_id: str,
        test_plan_id: str,
        *,
        baseline_id: str,
        expected_baseline_version: int,
        gate_code: str,
        title: str,
        test_type: str,
        laboratory: str,
        test_basis: list[Any],
        model_scope: list[Any],
        sample_configuration: str,
        software_version: str,
        operating_modes: list[Any],
        worst_case_rationale: str,
        planned_start_date: str,
        planned_end_date: str,
        owner: str,
        status: str,
        evidence_refs: list[Any],
        expected_project_updated_at: str,
        expected_test_plan_version: int,
        actor: str,
        reason: str,
        confirm_sample_basis_and_worst_case: bool,
        acknowledge_plan_not_gate_signoff_or_dispatch: bool,
    ) -> dict[str, Any]:
        if confirm_sample_basis_and_worst_case is not True:
            raise ValueError("修订送测计划前必须确认样机、依据和最差工况")
        if acknowledge_plan_not_gate_signoff_or_dispatch is not True:
            raise ValueError("必须确认送测计划不会自动批准 Gate、完成签字或外发")
        if not re.fullmatch(r"cwtestplan_[0-9a-f]{20}", test_plan_id):
            raise KeyError("certification_project_test_plan_not_found")
        actor, reason = clean_control_actor(actor, reason)
        with self.database.transaction() as connection:
            project = self._active_project_row(connection, project_id)
            row = connection.execute(
                """
                SELECT * FROM certification_project_test_plans
                WHERE project_id=? AND test_plan_id=?
                """,
                (project_id, test_plan_id),
            ).fetchone()
            if not row:
                raise KeyError("certification_project_test_plan_not_found")
            payload, content_hash, execution_fingerprint, _ = (
                self._clean_project_test_plan_fields(
                    connection,
                    project=project,
                    baseline_id=baseline_id,
                    expected_baseline_version=expected_baseline_version,
                    gate_code=gate_code,
                    title=title,
                    test_type=test_type,
                    laboratory=laboratory,
                    test_basis=test_basis,
                    model_scope=model_scope,
                    sample_configuration=sample_configuration,
                    software_version=software_version,
                    operating_modes=operating_modes,
                    worst_case_rationale=worst_case_rationale,
                    planned_start_date=planned_start_date,
                    planned_end_date=planned_end_date,
                    owner=owner,
                    status=status,
                    evidence_refs=evidence_refs,
                )
            )
            if (
                row["content_hash"] == content_hash
                and row["reason"] == reason
                and int(row["current_version"]) in {
                    int(expected_test_plan_version),
                    int(expected_test_plan_version) + 1,
                }
            ):
                return self.certification_project_detail(project_id)
            self._assert_expected_updated_at(project, expected_project_updated_at)
            if int(row["current_version"]) != int(expected_test_plan_version):
                raise ValueError("送测计划版本已变化，请刷新后重新核对")
            if status not in PROJECT_TEST_PLAN_TRANSITIONS[row["status"]]:
                raise ValueError("送测计划状态转换无效")
            if row["status"] in {"closed", "cancelled"}:
                raise ValueError("终态送测计划不可直接覆盖")
            run_rows = connection.execute(
                """
                SELECT status,plan_execution_fingerprint
                FROM certification_project_test_runs WHERE test_plan_id=?
                """,
                (test_plan_id,),
            ).fetchall()
            if run_rows and row["execution_fingerprint"] != execution_fingerprint:
                raise ValueError("已有测试运行后不能改写样机、依据、工况、日期或证据")
            if status == "in_execution" and not run_rows:
                raise ValueError("至少建立一条测试运行后才能进入执行中")
            if status == "closed":
                if (
                    not run_rows
                    or not any(run["status"] == "completed" for run in run_rows)
                    or any(run["status"] not in {"completed", "aborted"} for run in run_rows)
                    or any(
                        run["plan_execution_fingerprint"] != execution_fingerprint
                        for run in run_rows
                    )
                ):
                    raise ValueError("计划关闭要求至少一次完成运行且全部运行终态、绑定未漂移")
            next_version = int(row["current_version"]) + 1
            timestamp = control_now_iso()
            values = self._test_plan_sql_values(
                payload, content_hash, execution_fingerprint
            )
            connection.execute(
                """
                UPDATE certification_project_test_plans SET
                    baseline_id=?,baseline_version_no=?,baseline_content_hash=?,gate_code=?,
                    title=?,test_type=?,laboratory=?,test_basis_json=?,model_scope_json=?,
                    sample_configuration=?,software_version=?,operating_modes_json=?,
                    worst_case_rationale=?,planned_start_date=?,planned_end_date=?,owner=?,
                    status=?,evidence_refs_json=?,content_hash=?,execution_fingerprint=?,
                    reason=?,current_version=?,updated_at=?
                WHERE project_id=? AND test_plan_id=? AND current_version=?
                """,
                (
                    *values,
                    reason,
                    next_version,
                    timestamp,
                    project_id,
                    test_plan_id,
                    expected_test_plan_version,
                ),
            )
            self._insert_project_test_plan_version(
                connection,
                test_plan_id=test_plan_id,
                project_id=project_id,
                version_no=next_version,
                payload=payload,
                content_hash=content_hash,
                execution_fingerprint=execution_fingerprint,
                actor=actor,
                reason=reason,
                timestamp=timestamp,
            )
            connection.execute(
                "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                (timestamp, project_id),
            )
            self.database.audit(
                stable_id("cwaudit", "project_test_plan_saved", test_plan_id, next_version),
                "certification_project_test_plan_saved",
                actor,
                "certification_project_test_plan",
                test_plan_id,
                {
                    "version_no": row["current_version"],
                    "status": row["status"],
                    "content_hash": row["content_hash"],
                    "execution_fingerprint": row["execution_fingerprint"],
                },
                self._test_plan_audit_snapshot(
                    test_plan_id=test_plan_id,
                    version_no=next_version,
                    payload=payload,
                    content_hash=content_hash,
                    execution_fingerprint=execution_fingerprint,
                ),
                {
                    "reason_hash": hashlib.sha256(reason.encode("utf-8")).hexdigest(),
                    "run_count": len(run_rows),
                    "manual_plan_only": True,
                    "automatic_ncr": False,
                    "gate_mutated": False,
                    "signoff_mutated": False,
                    "upstream_write": False,
                    "external_write": False,
                },
                connection=connection,
            )
        return self.certification_project_detail(project_id)

    def _clean_project_test_run_fields(
        self,
        *,
        run_label: str,
        sample_identifier: str,
        started_on: str,
        ended_on: str,
        status: str,
        result: str,
        factual_observation: str,
        deviation_summary: str,
        evidence_refs: list[Any],
        operator_label: str,
    ) -> tuple[dict[str, Any], str]:
        if status not in PROJECT_TEST_RUN_TRANSITIONS:
            raise ValueError("测试运行状态无效")
        if result not in {"unassessed", "pass", "fail", "partial", "invalidated"}:
            raise ValueError("测试运行结果无效")
        run_label = safe_excerpt(run_label, 200)
        sample_identifier = safe_excerpt(sample_identifier, 160)
        factual_observation = safe_excerpt(factual_observation, 3000)
        deviation_summary = safe_excerpt(deviation_summary, 3000)
        operator_label = safe_excerpt(operator_label, 160)
        if len(run_label) < 4 or len(sample_identifier) < 2 or len(operator_label) < 2:
            raise ValueError("测试运行需要标签、样机标识和操作人标签")
        for value, label in ((started_on, "开始日期"), (ended_on, "结束日期")):
            if value:
                try:
                    datetime.strptime(value, "%Y-%m-%d")
                except ValueError as error:
                    raise ValueError(f"测试运行{label}必须为有效的 YYYY-MM-DD") from error
        if started_on and ended_on and ended_on < started_on:
            raise ValueError("测试运行结束日期不能早于开始日期")
        evidence = self._resolve_project_evidence_refs(evidence_refs)
        if status == "planned":
            if started_on or ended_on or result != "unassessed" or factual_observation or deviation_summary or evidence:
                raise ValueError("计划中运行不能提前填写结果、日期、观察或证据")
        elif status == "in_progress":
            if not started_on or ended_on or result != "unassessed":
                raise ValueError("执行中运行需要开始日期且不能提前填写结束日期或结果")
        elif status == "completed":
            if (
                not started_on
                or not ended_on
                or result not in {"pass", "fail", "partial"}
                or len(factual_observation) < 8
                or not any(item["evidence_status"] == "confirmed" for item in evidence)
            ):
                raise ValueError("完成运行需要日期、事实观察、明确结果和 confirmed HTTPS 证据")
        elif (
            result != "invalidated"
            or len(factual_observation) < 8
            or not evidence
        ):
            raise ValueError("中止运行需要 invalidated 结果、事实说明和来源证据")
        payload = {
            "run_label": run_label,
            "sample_identifier": sample_identifier,
            "started_on": started_on,
            "ended_on": ended_on,
            "status": status,
            "result": result,
            "factual_observation": factual_observation,
            "deviation_summary": deviation_summary,
            "evidence_refs": evidence,
            "operator_label": operator_label,
        }
        return payload, hashlib.sha256(json_dump(payload).encode("utf-8")).hexdigest()

    @staticmethod
    def _test_run_sql_values(
        *,
        plan_version_no: int,
        plan_execution_fingerprint: str,
        payload: dict[str, Any],
        content_hash: str,
    ) -> tuple[Any, ...]:
        return (
            plan_version_no,
            plan_execution_fingerprint,
            payload["run_label"],
            payload["sample_identifier"],
            payload["started_on"],
            payload["ended_on"],
            payload["status"],
            payload["result"],
            payload["factual_observation"],
            payload["deviation_summary"],
            json_dump(payload["evidence_refs"]),
            payload["operator_label"],
            content_hash,
        )

    def _insert_project_test_run_version(
        self,
        connection: Any,
        *,
        test_run_id: str,
        test_plan_id: str,
        project_id: str,
        version_no: int,
        plan_version_no: int,
        plan_execution_fingerprint: str,
        payload: dict[str, Any],
        content_hash: str,
        actor: str,
        reason: str,
        timestamp: str,
    ) -> None:
        connection.execute(
            """
            INSERT INTO certification_project_test_run_versions(
                test_run_version_id,test_run_id,test_plan_id,project_id,version_no,
                plan_version_no,plan_execution_fingerprint,run_label,sample_identifier,
                started_on,ended_on,status,result,factual_observation,deviation_summary,
                evidence_refs_json,operator_label,content_hash,changed_by,reason,created_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                stable_id("cwtestrunv", test_run_id, version_no, content_hash),
                test_run_id,
                test_plan_id,
                project_id,
                version_no,
                *self._test_run_sql_values(
                    plan_version_no=plan_version_no,
                    plan_execution_fingerprint=plan_execution_fingerprint,
                    payload=payload,
                    content_hash=content_hash,
                ),
                actor,
                reason,
                timestamp,
            ),
        )

    @staticmethod
    def _test_run_audit_snapshot(
        *, test_run_id: str, version_no: int, payload: dict[str, Any], content_hash: str
    ) -> dict[str, Any]:
        return {
            "test_run_id": test_run_id,
            "version_no": version_no,
            "status": payload["status"],
            "result": payload["result"],
            "evidence_count": len(payload["evidence_refs"]),
            "has_deviation": bool(payload["deviation_summary"]),
            "content_hash": content_hash,
            "ncr_followup_required": (
                payload["status"] == "completed"
                and payload["result"] in {"fail", "partial"}
            ),
        }

    def create_certification_project_test_run(
        self,
        project_id: str,
        test_plan_id: str,
        *,
        run_label: str,
        sample_identifier: str,
        operator_label: str,
        expected_project_updated_at: str,
        expected_test_plan_version: int,
        actor: str,
        reason: str,
        confirm_plan_sample_and_operator: bool,
        acknowledge_result_not_ncr_gate_or_signoff: bool,
    ) -> dict[str, Any]:
        if confirm_plan_sample_and_operator is not True:
            raise ValueError("建立测试运行前必须确认计划、样机和操作人")
        if acknowledge_result_not_ncr_gate_or_signoff is not True:
            raise ValueError("必须确认测试结果不会自动创建 NCR、批准 Gate 或完成签字")
        actor, reason = clean_control_actor(actor, reason)
        payload, content_hash = self._clean_project_test_run_fields(
            run_label=run_label,
            sample_identifier=sample_identifier,
            started_on="",
            ended_on="",
            status="planned",
            result="unassessed",
            factual_observation="",
            deviation_summary="",
            evidence_refs=[],
            operator_label=operator_label,
        )
        timestamp = control_now_iso()
        with self.database.transaction() as connection:
            project = self._active_project_row(connection, project_id)
            plan = connection.execute(
                """
                SELECT * FROM certification_project_test_plans
                WHERE project_id=? AND test_plan_id=?
                """,
                (project_id, test_plan_id),
            ).fetchone()
            if not plan:
                raise KeyError("certification_project_test_plan_not_found")
            self._assert_expected_updated_at(project, expected_project_updated_at)
            if int(plan["current_version"]) != int(expected_test_plan_version):
                raise ValueError("送测计划版本已变化，请刷新后重新核对")
            if plan["status"] not in {"scheduled", "in_execution"}:
                raise ValueError("只有已排期或执行中的送测计划可以建立测试运行")
            baseline = self._test_plan_baseline_context(
                connection,
                project_id=project_id,
                baseline_id=plan["baseline_id"],
                expected_baseline_version=plan["baseline_version_no"],
            )
            if (
                baseline["content_hash"] != plan["baseline_content_hash"]
                or not baseline["technical_review_accepted"]
            ):
                raise ValueError("配置基线或专业复核已变化，测试运行保持阻断")
            test_run_id = stable_id(
                "cwtestrun", test_plan_id, run_label.casefold(), sample_identifier.casefold()
            )
            existing = connection.execute(
                "SELECT * FROM certification_project_test_runs WHERE test_run_id=?",
                (test_run_id,),
            ).fetchone()
            if existing:
                if (
                    existing["content_hash"] == content_hash
                    and existing["created_by"] == actor
                    and existing["reason"] == reason
                ):
                    return self.certification_project_detail(project_id)
                raise ValueError("同一计划下的运行标签与样机标识已存在")
            values = self._test_run_sql_values(
                plan_version_no=plan["current_version"],
                plan_execution_fingerprint=plan["execution_fingerprint"],
                payload=payload,
                content_hash=content_hash,
            )
            connection.execute(
                """
                INSERT INTO certification_project_test_runs(
                    test_run_id,test_plan_id,project_id,plan_version_no,
                    plan_execution_fingerprint,run_label,sample_identifier,started_on,
                    ended_on,status,result,factual_observation,deviation_summary,
                    evidence_refs_json,operator_label,content_hash,created_by,reason,
                    current_version,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?)
                """,
                (
                    test_run_id,
                    test_plan_id,
                    project_id,
                    *values,
                    actor,
                    reason,
                    timestamp,
                    timestamp,
                ),
            )
            self._insert_project_test_run_version(
                connection,
                test_run_id=test_run_id,
                test_plan_id=test_plan_id,
                project_id=project_id,
                version_no=1,
                plan_version_no=plan["current_version"],
                plan_execution_fingerprint=plan["execution_fingerprint"],
                payload=payload,
                content_hash=content_hash,
                actor=actor,
                reason=reason,
                timestamp=timestamp,
            )
            connection.execute(
                "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                (timestamp, project_id),
            )
            self.database.audit(
                stable_id("cwaudit", "project_test_run_saved", test_run_id, 1),
                "certification_project_test_run_saved",
                actor,
                "certification_project_test_run",
                test_run_id,
                {},
                self._test_run_audit_snapshot(
                    test_run_id=test_run_id,
                    version_no=1,
                    payload=payload,
                    content_hash=content_hash,
                ),
                {
                    "reason_hash": hashlib.sha256(reason.encode("utf-8")).hexdigest(),
                    "plan_version_no": plan["current_version"],
                    "plan_execution_fingerprint": plan["execution_fingerprint"],
                    "automatic_ncr": False,
                    "gate_mutated": False,
                    "signoff_mutated": False,
                    "upstream_write": False,
                    "external_write": False,
                },
                connection=connection,
            )
        return self.certification_project_detail(project_id)

    def update_certification_project_test_run(
        self,
        project_id: str,
        test_plan_id: str,
        test_run_id: str,
        *,
        run_label: str,
        sample_identifier: str,
        started_on: str,
        ended_on: str,
        status: str,
        result: str,
        factual_observation: str,
        deviation_summary: str,
        evidence_refs: list[Any],
        operator_label: str,
        expected_project_updated_at: str,
        expected_test_plan_version: int,
        expected_test_run_version: int,
        actor: str,
        reason: str,
        confirm_observation_result_and_evidence: bool,
        acknowledge_result_not_ncr_gate_or_signoff: bool,
    ) -> dict[str, Any]:
        if confirm_observation_result_and_evidence is not True:
            raise ValueError("更新测试运行前必须确认事实观察、结果和证据")
        if acknowledge_result_not_ncr_gate_or_signoff is not True:
            raise ValueError("必须确认测试结果不会自动创建 NCR、批准 Gate 或完成签字")
        actor, reason = clean_control_actor(actor, reason)
        payload, content_hash = self._clean_project_test_run_fields(
            run_label=run_label,
            sample_identifier=sample_identifier,
            started_on=started_on,
            ended_on=ended_on,
            status=status,
            result=result,
            factual_observation=factual_observation,
            deviation_summary=deviation_summary,
            evidence_refs=evidence_refs,
            operator_label=operator_label,
        )
        with self.database.transaction() as connection:
            project = self._active_project_row(connection, project_id)
            plan = connection.execute(
                """
                SELECT * FROM certification_project_test_plans
                WHERE project_id=? AND test_plan_id=?
                """,
                (project_id, test_plan_id),
            ).fetchone()
            if not plan:
                raise KeyError("certification_project_test_plan_not_found")
            row = connection.execute(
                """
                SELECT * FROM certification_project_test_runs
                WHERE project_id=? AND test_plan_id=? AND test_run_id=?
                """,
                (project_id, test_plan_id, test_run_id),
            ).fetchone()
            if not row:
                raise KeyError("certification_project_test_run_not_found")
            if (
                row["content_hash"] == content_hash
                and row["reason"] == reason
                and int(row["current_version"]) in {
                    int(expected_test_run_version),
                    int(expected_test_run_version) + 1,
                }
            ):
                return self.certification_project_detail(project_id)
            self._assert_expected_updated_at(project, expected_project_updated_at)
            if int(plan["current_version"]) != int(expected_test_plan_version):
                raise ValueError("送测计划版本已变化，请刷新后重新核对")
            if int(row["current_version"]) != int(expected_test_run_version):
                raise ValueError("测试运行版本已变化，请刷新后重新核对")
            if plan["status"] not in {"scheduled", "in_execution"}:
                raise ValueError("只有已排期或执行中的送测计划可以推进测试运行")
            if row["status"] in {"completed", "aborted"}:
                raise ValueError("终态测试运行不可直接覆盖")
            if status not in PROJECT_TEST_RUN_TRANSITIONS[row["status"]]:
                raise ValueError("测试运行状态转换无效")
            if row["plan_execution_fingerprint"] != plan["execution_fingerprint"]:
                raise ValueError("送测计划执行内容已变化，旧运行不能继续推进")
            baseline = self._test_plan_baseline_context(
                connection,
                project_id=project_id,
                baseline_id=plan["baseline_id"],
                expected_baseline_version=plan["baseline_version_no"],
            )
            if (
                baseline["content_hash"] != plan["baseline_content_hash"]
                or not baseline["technical_review_accepted"]
            ):
                raise ValueError("配置基线或专业复核已变化，测试运行保持阻断")
            next_version = int(row["current_version"]) + 1
            timestamp = control_now_iso()
            values = self._test_run_sql_values(
                plan_version_no=plan["current_version"],
                plan_execution_fingerprint=plan["execution_fingerprint"],
                payload=payload,
                content_hash=content_hash,
            )
            connection.execute(
                """
                UPDATE certification_project_test_runs SET
                    plan_version_no=?,plan_execution_fingerprint=?,run_label=?,
                    sample_identifier=?,started_on=?,ended_on=?,status=?,result=?,
                    factual_observation=?,deviation_summary=?,evidence_refs_json=?,
                    operator_label=?,content_hash=?,reason=?,current_version=?,updated_at=?
                WHERE project_id=? AND test_plan_id=? AND test_run_id=?
                  AND current_version=?
                """,
                (
                    *values,
                    reason,
                    next_version,
                    timestamp,
                    project_id,
                    test_plan_id,
                    test_run_id,
                    expected_test_run_version,
                ),
            )
            self._insert_project_test_run_version(
                connection,
                test_run_id=test_run_id,
                test_plan_id=test_plan_id,
                project_id=project_id,
                version_no=next_version,
                plan_version_no=plan["current_version"],
                plan_execution_fingerprint=plan["execution_fingerprint"],
                payload=payload,
                content_hash=content_hash,
                actor=actor,
                reason=reason,
                timestamp=timestamp,
            )
            connection.execute(
                "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                (timestamp, project_id),
            )
            self.database.audit(
                stable_id("cwaudit", "project_test_run_saved", test_run_id, next_version),
                "certification_project_test_run_saved",
                actor,
                "certification_project_test_run",
                test_run_id,
                {
                    "version_no": row["current_version"],
                    "status": row["status"],
                    "result": row["result"],
                    "content_hash": row["content_hash"],
                },
                self._test_run_audit_snapshot(
                    test_run_id=test_run_id,
                    version_no=next_version,
                    payload=payload,
                    content_hash=content_hash,
                ),
                {
                    "reason_hash": hashlib.sha256(reason.encode("utf-8")).hexdigest(),
                    "plan_version_no": plan["current_version"],
                    "plan_execution_fingerprint": plan["execution_fingerprint"],
                    "automatic_ncr": False,
                    "gate_mutated": False,
                    "signoff_mutated": False,
                    "upstream_write": False,
                    "external_write": False,
                },
                connection=connection,
            )
        return self.certification_project_detail(project_id)

    def create_certification_project_risk(
        self,
        project_id: str,
        *,
        title: str,
        fact_pattern: str,
        impact: str,
        severity: str,
        owner: str,
        next_action: str,
        due_date: str,
        escalation_trigger: str,
        evidence_status: str,
        evidence_refs: list[Any],
        actor: str,
        reason: str,
        confirm_risk_scope_and_evidence: bool,
    ) -> dict[str, Any]:
        if confirm_risk_scope_and_evidence is not True:
            raise ValueError("登记风险前必须显式确认风险范围与证据状态")
        actor, reason = clean_control_actor(actor, reason)
        title = safe_excerpt(title, 240)
        fact_pattern = safe_excerpt(fact_pattern, 2000)
        impact = safe_excerpt(impact, 1000)
        owner = safe_excerpt(owner, 160)
        next_action = safe_excerpt(next_action, 1000)
        due_date = safe_excerpt(due_date, 10)
        escalation_trigger = safe_excerpt(escalation_trigger, 1000)
        evidence_refs = self._resolve_project_evidence_refs(evidence_refs)
        if len(title) < 4 or len(fact_pattern) < 8:
            raise ValueError("风险标题至少 4 个字符，事实描述至少 8 个字符")
        if severity not in {"unknown", "low", "medium", "high", "critical"}:
            raise ValueError("风险严重度无效")
        if evidence_status not in CERTIFICATION_EVIDENCE_STATUSES:
            raise ValueError("风险证据状态无效")
        if due_date:
            try:
                datetime.strptime(due_date, "%Y-%m-%d")
            except ValueError as error:
                raise ValueError("风险截止日期必须为 YYYY-MM-DD") from error
        if evidence_status == "confirmed" and not any(
            item["evidence_status"] == "confirmed" for item in evidence_refs
        ):
            raise ValueError("风险标记 confirmed 前至少需要一条 confirmed 证据引用")

        risk_id = stable_id("cwrisk", project_id, title, fact_pattern)
        timestamp = control_now_iso()
        after = {
            "risk_id": risk_id,
            "project_id": project_id,
            "title": title,
            "fact_pattern": fact_pattern,
            "impact": impact,
            "severity": severity,
            "status": "open",
            "owner": owner,
            "next_action": next_action,
            "due_date": due_date,
            "escalation_trigger": escalation_trigger,
            "evidence_status": evidence_status,
            "reported_by": actor,
            "reason": reason,
        }
        replay = False
        with self.database.transaction() as connection:
            self._active_project_row(connection, project_id)
            existing_row = connection.execute(
                "SELECT * FROM certification_project_risks WHERE risk_id=?", (risk_id,)
            ).fetchone()
            if existing_row:
                existing = dict(existing_row)
                comparable = {key: existing.get(key) for key in after}
                if comparable != after:
                    raise ValueError("同一风险事实已经登记，请刷新后处理")
                replay = True
            else:
                connection.execute(
                    """
                    INSERT INTO certification_project_risks(
                        risk_id,project_id,title,fact_pattern,impact,severity,status,owner,
                        next_action,due_date,escalation_trigger,evidence_status,reported_by,
                        reason,created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        risk_id,
                        project_id,
                        title,
                        fact_pattern,
                        impact,
                        severity,
                        "open",
                        owner,
                        next_action,
                        due_date,
                        escalation_trigger,
                        evidence_status,
                        actor,
                        reason,
                        timestamp,
                        timestamp,
                    ),
                )
            if not replay:
                self._upsert_project_evidence_links(
                    connection,
                    project_id=project_id,
                    object_type="risk",
                    object_key=risk_id,
                    evidence_refs=evidence_refs,
                    actor=actor,
                    reason=reason,
                    timestamp=timestamp,
                )
                connection.execute(
                    "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                    (timestamp, project_id),
                )
                self.database.audit(
                    stable_id("cwaudit", "certification_project_risk_created", risk_id),
                    "certification_project_risk_created",
                    actor,
                    "certification_project_risk",
                    risk_id,
                    {},
                    after,
                    {
                        "reason": reason,
                        "evidence_link_count": len(evidence_refs),
                        "upstream_write": False,
                        "external_write": False,
                        "automatic_risk_inference": False,
                    },
                    connection=connection,
                )
        return self.certification_project_detail(project_id)

    def transition_certification_project_risk(
        self,
        project_id: str,
        risk_id: str,
        *,
        action: str,
        summary: str,
        evidence_refs: list[Any],
        expected_updated_at: str,
        actor: str,
        reason: str,
        confirm_transition_scope_and_evidence: bool,
    ) -> dict[str, Any]:
        if confirm_transition_scope_and_evidence is not True:
            raise ValueError("变更风险状态前必须显式确认范围、原因与证据")
        if action not in {"escalate", "close", "reopen"}:
            raise ValueError("风险状态动作无效")
        actor, reason = clean_control_actor(actor, reason)
        summary = safe_excerpt(summary, 2000)
        evidence_refs = self._resolve_project_evidence_refs(evidence_refs)
        if len(summary) < 8:
            raise ValueError("风险状态说明至少需要 8 个字符")
        if action == "close" and not any(
            item["evidence_status"] == "confirmed" for item in evidence_refs
        ):
            raise ValueError("关闭风险至少需要一条本次提交的 confirmed 证据引用")
        if action == "reopen" and not evidence_refs:
            raise ValueError("重开风险至少需要一条说明新事实的证据引用")

        transition_id = stable_id(
            "cwrisktransition",
            project_id,
            risk_id,
            action,
            expected_updated_at,
            actor,
            reason,
            summary,
            json_dump(evidence_refs),
        )
        timestamp = control_now_iso()
        with self.database.transaction() as connection:
            self._active_project_row(connection, project_id)
            replay = connection.execute(
                """
                SELECT 1 FROM certification_project_risk_transitions
                WHERE transition_id=? AND project_id=? AND risk_id=?
                """,
                (transition_id, project_id, risk_id),
            ).fetchone()
            if replay:
                return self.certification_project_detail(project_id)

            row = connection.execute(
                """
                SELECT * FROM certification_project_risks
                WHERE project_id=? AND risk_id=?
                """,
                (project_id, risk_id),
            ).fetchone()
            if not row:
                raise KeyError("certification_project_risk_not_found")
            before = dict(row)
            self._assert_expected_updated_at(before, expected_updated_at)
            allowed = {
                ("open", "escalate"): "escalated",
                ("open", "close"): "closed",
                ("escalated", "close"): "closed",
                ("closed", "reopen"): "open",
            }
            to_status = allowed.get((before["status"], action))
            if not to_status:
                raise ValueError("当前风险状态不允许执行该动作，请刷新后核对")

            self._upsert_project_evidence_links(
                connection,
                project_id=project_id,
                object_type="risk",
                object_key=risk_id,
                evidence_refs=evidence_refs,
                actor=actor,
                reason=reason,
                timestamp=timestamp,
            )
            connection.execute(
                """
                UPDATE certification_project_risks
                SET status=?,updated_at=?
                WHERE project_id=? AND risk_id=?
                """,
                (to_status, timestamp, project_id, risk_id),
            )
            connection.execute(
                """
                INSERT INTO certification_project_risk_transitions(
                    transition_id,project_id,risk_id,action,from_status,to_status,
                    summary,evidence_refs_json,actor,reason,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    transition_id,
                    project_id,
                    risk_id,
                    action,
                    before["status"],
                    to_status,
                    summary,
                    json_dump(evidence_refs),
                    actor,
                    reason,
                    timestamp,
                ),
            )
            connection.execute(
                "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                (timestamp, project_id),
            )
            after = {**before, "status": to_status, "updated_at": timestamp}
            self.database.audit(
                stable_id("cwaudit", "certification_project_risk_transitioned", transition_id),
                "certification_project_risk_transitioned",
                actor,
                "certification_project_risk",
                risk_id,
                before,
                after,
                {
                    "reason": reason,
                    "action": action,
                    "summary": summary,
                    "transition_id": transition_id,
                    "evidence_link_count": len(evidence_refs),
                    "upstream_write": False,
                    "external_write": False,
                    "automatic_risk_transition": False,
                },
                connection=connection,
            )
        return self.certification_project_detail(project_id)

    def assign_certification_project_signoff(
        self,
        project_id: str,
        signoff_code: str,
        *,
        signer: str,
        professional_role: str,
        backup_signer: str,
        expected_updated_at: str,
        actor: str,
        reason: str,
        confirm_signer_scope: bool,
    ) -> dict[str, Any]:
        if confirm_signer_scope is not True:
            raise ValueError("分配签字前必须显式确认签字范围与专业角色")
        if signoff_code not in CERTIFICATION_SIGNOFF_CODES:
            raise KeyError("certification_project_signoff_not_found")
        actor, reason = clean_control_actor(actor, reason)
        signer = safe_excerpt(signer, 160)
        professional_role = safe_excerpt(professional_role, 160)
        backup_signer = safe_excerpt(backup_signer, 160)
        if len(signer) < 2 or len(professional_role) < 2:
            raise ValueError("签字人和专业角色均至少需要 2 个字符")
        timestamp = control_now_iso()
        with self.database.transaction() as connection:
            self._active_project_row(connection, project_id)
            row = connection.execute(
                """
                SELECT * FROM certification_project_signoffs
                WHERE project_id=? AND signoff_code=?
                """,
                (project_id, signoff_code),
            ).fetchone()
            if not row:
                raise KeyError("certification_project_signoff_not_found")
            before = dict(row)
            after = {
                **before,
                "status": "assigned",
                "signer": signer,
                "professional_role": professional_role,
                "backup_signer": backup_signer,
                "conclusion": "",
                "signed_at": "",
                "updated_at": timestamp,
            }
            comparable_fields = (
                "status",
                "signer",
                "professional_role",
                "backup_signer",
                "conclusion",
                "signed_at",
            )
            if all(before[field] == after[field] for field in comparable_fields):
                return self.certification_project_detail(project_id)
            if before["status"] in {"signed", "pending_review"}:
                raise ValueError("签字已进入技术复核或完成状态，不能直接重新分配")
            self._assert_expected_updated_at(before, expected_updated_at)
            connection.execute(
                """
                UPDATE certification_project_signoffs SET
                    status='assigned',signer=?,professional_role=?,backup_signer=?,
                    conclusion='',signed_at='',updated_at=?
                WHERE project_id=? AND signoff_code=?
                """,
                (
                    signer,
                    professional_role,
                    backup_signer,
                    timestamp,
                    project_id,
                    signoff_code,
                ),
            )
            connection.execute(
                "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                (timestamp, project_id),
            )
            self.database.audit(
                stable_id(
                    "cwaudit",
                    "certification_project_signoff_assigned",
                    project_id,
                    signoff_code,
                    timestamp,
                ),
                "certification_project_signoff_assigned",
                actor,
                "certification_project_signoff",
                f"{project_id}:{signoff_code}",
                before,
                after,
                {
                    "reason": reason,
                    "upstream_write": False,
                    "external_write": False,
                    "technical_signoff_completed": False,
                },
                connection=connection,
            )
        return self.certification_project_detail(project_id)

    @staticmethod
    def _signoff_assignment_fingerprint(signoff: dict[str, Any]) -> str:
        payload = {
            "signer": str(signoff.get("signer") or ""),
            "professional_role": str(signoff.get("professional_role") or ""),
            "backup_signer": str(signoff.get("backup_signer") or ""),
        }
        return hashlib.sha256(json_dump(payload).encode("utf-8")).hexdigest()

    @staticmethod
    def _signoff_capability_coverage_audit_snapshot(
        coverage: dict[str, Any],
    ) -> dict[str, Any]:
        hashed_fields = (
            "external_support_party",
            "coverage_scope",
            "gap_summary",
            "action_owner",
            "next_action",
            "escalation_trigger",
        )
        return {
            "coverage_id": coverage["coverage_id"],
            "version_no": int(coverage["version_no"]),
            "project_id": coverage["project_id"],
            "signoff_code": coverage["signoff_code"],
            "assignment_fingerprint": coverage["assignment_fingerprint"],
            "coverage_disposition": coverage["coverage_disposition"],
            "target_date": coverage["target_date"],
            **{
                f"{field}_hash": hashlib.sha256(
                    str(coverage[field]).encode("utf-8")
                ).hexdigest()
                for field in hashed_fields
            },
        }

    def assess_certification_project_signoff_capability_coverage(
        self,
        project_id: str,
        signoff_code: str,
        *,
        coverage_disposition: str,
        external_support_party: str,
        coverage_scope: str,
        gap_summary: str,
        action_owner: str,
        next_action: str,
        escalation_trigger: str,
        target_date: str,
        expected_project_updated_at: str,
        expected_signoff_updated_at: str,
        expected_coverage_version: int,
        actor: str,
        reason: str,
        confirm_coverage_scope_and_assignment: bool,
        acknowledge_plan_not_signoff_or_outreach: bool,
    ) -> dict[str, Any]:
        if confirm_coverage_scope_and_assignment is not True:
            raise ValueError("记录能力覆盖评估前必须确认已核对责任与覆盖范围")
        if acknowledge_plan_not_signoff_or_outreach is not True:
            raise ValueError("必须确认覆盖评估不会完成签字、批准 Gate 或联系外部机构")
        if signoff_code not in CERTIFICATION_SIGNOFF_CODES:
            raise KeyError("certification_project_signoff_not_found")
        if coverage_disposition not in SIGNOFF_CAPABILITY_COVERAGE_DISPOSITIONS:
            raise ValueError("技术签字能力覆盖处置无效")

        actor, reason = clean_control_actor(actor, reason)
        external_party = safe_excerpt(external_support_party, 200)
        scope = safe_excerpt(coverage_scope, 2000)
        gap = safe_excerpt(gap_summary, 2000)
        owner = safe_excerpt(action_owner, 160)
        action = safe_excerpt(next_action, 1000)
        escalation = safe_excerpt(escalation_trigger, 1000)
        target = safe_excerpt(target_date, 10)
        if len(scope) < 8:
            raise ValueError("能力覆盖范围至少需要 8 个字符")
        if len(gap) < 4:
            raise ValueError("能力限制或缺口至少需要 4 个字符")
        if len(owner) < 2:
            raise ValueError("能力覆盖评估需要明确行动责任人")
        if len(action) < 4 or len(escalation) < 4:
            raise ValueError("下一动作和升级触发均至少需要 4 个字符")
        if target:
            try:
                date.fromisoformat(target)
            except ValueError as error:
                raise ValueError("能力覆盖目标日期必须为有效的 YYYY-MM-DD") from error
        if coverage_disposition == "external_support_required":
            if len(external_party) < 2:
                raise ValueError("需要外部支持时必须明确外部支持方候选")
        elif external_party:
            raise ValueError("只有需要外部支持时才能记录外部支持方候选")

        timestamp = control_now_iso()
        with self.database.transaction() as connection:
            project = self._active_project_row(connection, project_id)
            signoff_row = connection.execute(
                """
                SELECT * FROM certification_project_signoffs
                WHERE project_id=? AND signoff_code=?
                """,
                (project_id, signoff_code),
            ).fetchone()
            if not signoff_row:
                raise KeyError("certification_project_signoff_not_found")
            signoff = dict(signoff_row)
            assignment_fingerprint = self._signoff_assignment_fingerprint(signoff)
            if coverage_disposition == "internal_covered" and (
                not signoff["signer"]
                or not signoff["professional_role"]
                or not signoff["backup_signer"]
            ):
                raise ValueError("内部已覆盖需要当前签字人、专业角色和备份人均已分配")

            existing_row = connection.execute(
                """
                SELECT * FROM certification_project_signoff_capability_coverage
                WHERE project_id=? AND signoff_code=?
                """,
                (project_id, signoff_code),
            ).fetchone()
            existing = dict(existing_row) if existing_row else None
            comparable = {
                "assignment_fingerprint": assignment_fingerprint,
                "coverage_disposition": coverage_disposition,
                "external_support_party": external_party,
                "coverage_scope": scope,
                "gap_summary": gap,
                "action_owner": owner,
                "next_action": action,
                "escalation_trigger": escalation,
                "target_date": target,
                "assessed_by": actor,
                "reason": reason,
            }
            if existing and all(existing[field] == value for field, value in comparable.items()):
                return self.certification_project_detail(project_id)

            self._assert_expected_updated_at(project, expected_project_updated_at)
            self._assert_expected_updated_at(signoff, expected_signoff_updated_at)
            current_version = int(existing["current_version"]) if existing else 0
            if current_version != int(expected_coverage_version):
                raise ValueError("能力覆盖评估版本已变化，请刷新后重新核对")

            coverage_id = (
                existing["coverage_id"]
                if existing
                else stable_id("cwcoverage", project_id, signoff_code)
            )
            version_no = current_version + 1
            coverage_version_id = stable_id(
                "cwcoveragev",
                coverage_id,
                version_no,
                assignment_fingerprint,
                coverage_disposition,
                hashlib.sha256(scope.encode("utf-8")).hexdigest(),
                hashlib.sha256(gap.encode("utf-8")).hexdigest(),
            )
            values = (
                assignment_fingerprint,
                coverage_disposition,
                external_party,
                scope,
                gap,
                owner,
                action,
                escalation,
                target,
                actor,
                reason,
            )
            if existing:
                connection.execute(
                    """
                    UPDATE certification_project_signoff_capability_coverage SET
                        assignment_fingerprint=?,coverage_disposition=?,
                        external_support_party=?,coverage_scope=?,gap_summary=?,
                        action_owner=?,next_action=?,escalation_trigger=?,target_date=?,
                        assessed_by=?,reason=?,current_version=?,updated_at=?
                    WHERE coverage_id=?
                    """,
                    (*values, version_no, timestamp, coverage_id),
                )
            else:
                connection.execute(
                    """
                    INSERT INTO certification_project_signoff_capability_coverage(
                        coverage_id,project_id,signoff_code,assignment_fingerprint,
                        coverage_disposition,external_support_party,coverage_scope,
                        gap_summary,action_owner,next_action,escalation_trigger,
                        target_date,assessed_by,reason,current_version,created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?)
                    """,
                    (
                        coverage_id,
                        project_id,
                        signoff_code,
                        *values,
                        timestamp,
                        timestamp,
                    ),
                )
            connection.execute(
                """
                INSERT INTO certification_project_signoff_capability_coverage_versions(
                    coverage_version_id,coverage_id,project_id,signoff_code,version_no,
                    assignment_fingerprint,coverage_disposition,external_support_party,
                    coverage_scope,gap_summary,action_owner,next_action,
                    escalation_trigger,target_date,assessed_by,reason,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    coverage_version_id,
                    coverage_id,
                    project_id,
                    signoff_code,
                    version_no,
                    *values,
                    timestamp,
                ),
            )
            connection.execute(
                "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                (timestamp, project_id),
            )
            before = (
                {**existing, "version_no": int(existing["current_version"])}
                if existing
                else None
            )
            after = {
                "coverage_id": coverage_id,
                "version_no": version_no,
                "project_id": project_id,
                "signoff_code": signoff_code,
                **comparable,
            }
            self.database.audit(
                stable_id(
                    "cwaudit",
                    "certification_project_signoff_capability_coverage_assessed",
                    coverage_id,
                    version_no,
                ),
                "certification_project_signoff_capability_coverage_assessed",
                actor,
                "certification_project_signoff_capability_coverage",
                coverage_id,
                (
                    self._signoff_capability_coverage_audit_snapshot(before)
                    if before
                    else {}
                ),
                self._signoff_capability_coverage_audit_snapshot(after),
                {
                    "reason_hash": hashlib.sha256(reason.encode("utf-8")).hexdigest(),
                    "identity_verified": False,
                    "technical_signoff_completed": False,
                    "gate_approved": False,
                    "external_outreach": False,
                    "upstream_write": False,
                    "external_write": False,
                },
                connection=connection,
            )
        return self.certification_project_detail(project_id)

    def decide_certification_project_signoff(
        self,
        project_id: str,
        signoff_code: str,
        *,
        decision: str,
        conclusion: str,
        evidence_refs: list[Any],
        expected_updated_at: str,
        actor: str,
        reason: str,
        confirm_professional_responsibility: bool,
    ) -> dict[str, Any]:
        if confirm_professional_responsibility is not True:
            raise ValueError("技术签字前必须显式确认专业责任与证据范围")
        if signoff_code not in CERTIFICATION_SIGNOFF_CODES:
            raise KeyError("certification_project_signoff_not_found")
        if decision not in {"signed", "rejected"}:
            raise ValueError("技术签字决定无效")
        actor, reason = clean_control_actor(actor, reason)
        conclusion = safe_excerpt(conclusion, 2000)
        evidence_refs = self._resolve_project_evidence_refs(evidence_refs)
        if len(conclusion) < 8:
            raise ValueError("技术签字结论至少需要 8 个字符")
        if not evidence_refs:
            raise ValueError("技术签字至少需要一条 HTTPS 证据引用")
        if decision == "signed" and not any(
            item["evidence_status"] == "confirmed" for item in evidence_refs
        ):
            raise ValueError("完成技术签字至少需要一条 confirmed 证据引用")
        timestamp = control_now_iso()
        with self.database.transaction() as connection:
            self._active_project_row(connection, project_id)
            row = connection.execute(
                """
                SELECT * FROM certification_project_signoffs
                WHERE project_id=? AND signoff_code=?
                """,
                (project_id, signoff_code),
            ).fetchone()
            if not row:
                raise KeyError("certification_project_signoff_not_found")
            before = dict(row)
            if not before["signer"] or not before["professional_role"]:
                raise ValueError("技术签字必须先分配签字人和专业角色")
            if actor != before["signer"]:
                raise ValueError("技术签字操作人必须与已分配签字人一致")
            if before["status"] == decision and before["conclusion"] == conclusion:
                current_links = connection.execute(
                    """
                    SELECT source_kind,source_ref,source_url,source_version,
                           label,evidence_status,note
                    FROM certification_project_evidence_links
                    WHERE project_id=? AND object_type='signoff' AND object_key=?
                    """,
                    (project_id, signoff_code),
                ).fetchall()
                submitted = {
                    self._evidence_snapshot_key(item) for item in evidence_refs
                }
                current = {
                    self._evidence_snapshot_key(item) for item in current_links
                }
                if submitted == current:
                    return self.certification_project_detail(project_id)
            if before["status"] == "signed":
                raise ValueError("已完成的技术签字不能直接覆盖")
            self._assert_expected_updated_at(before, expected_updated_at)
            self._upsert_project_evidence_links(
                connection,
                project_id=project_id,
                object_type="signoff",
                object_key=signoff_code,
                evidence_refs=evidence_refs,
                actor=actor,
                reason=reason,
                timestamp=timestamp,
            )
            evidence_count = int(
                connection.execute(
                    """
                    SELECT COUNT(*) FROM certification_project_evidence_links
                    WHERE project_id=? AND object_type='signoff' AND object_key=?
                    """,
                    (project_id, signoff_code),
                ).fetchone()[0]
            )
            signed_at = timestamp if decision == "signed" else ""
            after = {
                **before,
                "status": decision,
                "conclusion": conclusion,
                "evidence_count": evidence_count,
                "signed_at": signed_at,
                "updated_at": timestamp,
            }
            connection.execute(
                """
                UPDATE certification_project_signoffs SET
                    status=?,conclusion=?,evidence_count=?,signed_at=?,updated_at=?
                WHERE project_id=? AND signoff_code=?
                """,
                (
                    decision,
                    conclusion,
                    evidence_count,
                    signed_at,
                    timestamp,
                    project_id,
                    signoff_code,
                ),
            )
            connection.execute(
                "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                (timestamp, project_id),
            )
            self.database.audit(
                stable_id(
                    "cwaudit",
                    "certification_project_signoff_decided",
                    project_id,
                    signoff_code,
                    timestamp,
                ),
                "certification_project_signoff_decided",
                actor,
                "certification_project_signoff",
                f"{project_id}:{signoff_code}",
                before,
                after,
                {
                    "reason": reason,
                    "evidence_link_count": evidence_count,
                    "upstream_write": False,
                    "external_write": False,
                    "automatic_technical_signoff": False,
                },
                connection=connection,
            )
        return self.certification_project_detail(project_id)

    def update_certification_project_gate(
        self,
        project_id: str,
        gate_code: str,
        *,
        process_status: str,
        technical_status: str,
        evidence_status: str,
        evidence_refs: list[Any],
        expected_updated_at: str,
        actor: str,
        reason: str,
        confirm_status_and_evidence_reviewed: bool,
    ) -> dict[str, Any]:
        if confirm_status_and_evidence_reviewed is not True:
            raise ValueError("更新 Gate 前必须显式确认四维状态与证据")
        if gate_code not in CERTIFICATION_GATE_CODES:
            raise KeyError("certification_project_gate_not_found")
        if process_status not in CERTIFICATION_PROCESS_STATUSES:
            raise ValueError("Gate 流程状态无效")
        if technical_status not in CERTIFICATION_TECHNICAL_STATUSES:
            raise ValueError("Gate 技术状态无效")
        if evidence_status not in {"missing", *CERTIFICATION_EVIDENCE_STATUSES}:
            raise ValueError("Gate 证据状态无效")
        actor, reason = clean_control_actor(actor, reason)
        evidence_refs = self._resolve_project_evidence_refs(evidence_refs)
        timestamp = control_now_iso()
        with self.database.transaction() as connection:
            self._active_project_row(connection, project_id)
            row = connection.execute(
                """
                SELECT * FROM certification_project_gates
                WHERE project_id=? AND gate_code=?
                """,
                (project_id, gate_code),
            ).fetchone()
            if not row:
                raise KeyError("certification_project_gate_not_found")
            before = dict(row)
            same_state = (
                before["process_status"] == process_status
                and before["technical_status"] == technical_status
                and before["evidence_status"] == evidence_status
                and before["decision_status"] != "rejected"
            )
            if same_state:
                if not evidence_refs:
                    return self.certification_project_detail(project_id)
                current_links = connection.execute(
                    """
                    SELECT source_kind,source_ref,source_url,source_version,
                           label,evidence_status,note
                    FROM certification_project_evidence_links
                    WHERE project_id=? AND object_type='gate' AND object_key=?
                    """,
                    (project_id, gate_code),
                ).fetchall()
                submitted = {
                    self._evidence_snapshot_key(item) for item in evidence_refs
                }
                current = {
                    self._evidence_snapshot_key(item) for item in current_links
                }
                if submitted == current:
                    return self.certification_project_detail(project_id)
            if before["decision_status"] == "approved":
                raise ValueError("已批准 Gate 不能直接修改；需要后续撤销流程")
            self._assert_expected_updated_at(before, expected_updated_at)
            self._upsert_project_evidence_links(
                connection,
                project_id=project_id,
                object_type="gate",
                object_key=gate_code,
                evidence_refs=evidence_refs,
                actor=actor,
                reason=reason,
                timestamp=timestamp,
            )
            confirmed_evidence = int(
                connection.execute(
                    """
                    SELECT COUNT(*) FROM certification_project_evidence_links
                    WHERE project_id=? AND object_type='gate' AND object_key=?
                      AND evidence_status='confirmed'
                    """,
                    (project_id, gate_code),
                ).fetchone()[0]
            )
            if evidence_status == "confirmed" and confirmed_evidence < 1:
                raise ValueError("Gate 标记证据 confirmed 前至少需要一条 confirmed 引用")
            after = {
                **before,
                "process_status": process_status,
                "technical_status": technical_status,
                "evidence_status": evidence_status,
                "decision_status": "pending",
                "decided_by": "",
                "decision_reason": "",
                "decided_at": "",
                "updated_at": timestamp,
            }
            connection.execute(
                """
                UPDATE certification_project_gates SET
                    process_status=?,technical_status=?,evidence_status=?,
                    decision_status='pending',decided_by='',decision_reason='',decided_at='',
                    updated_at=?
                WHERE project_id=? AND gate_code=?
                """,
                (
                    process_status,
                    technical_status,
                    evidence_status,
                    timestamp,
                    project_id,
                    gate_code,
                ),
            )
            connection.execute(
                "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                (timestamp, project_id),
            )
            self.database.audit(
                stable_id(
                    "cwaudit",
                    "certification_project_gate_updated",
                    project_id,
                    gate_code,
                    timestamp,
                ),
                "certification_project_gate_updated",
                actor,
                "certification_project_gate",
                f"{project_id}:{gate_code}",
                before,
                after,
                {
                    "reason": reason,
                    "confirmed_evidence_count": confirmed_evidence,
                    "upstream_write": False,
                    "external_write": False,
                    "automatic_gate_approval": False,
                },
                connection=connection,
            )
        return self.certification_project_detail(project_id)

    def decide_certification_project_gate(
        self,
        project_id: str,
        gate_code: str,
        *,
        decision: str,
        required_signoff_codes: list[Any],
        expected_updated_at: str,
        actor: str,
        reason: str,
        confirm_gate_scope_and_evidence: bool,
    ) -> dict[str, Any]:
        if confirm_gate_scope_and_evidence is not True:
            raise ValueError("Gate 决定前必须显式确认范围、证据与所需签字")
        if gate_code not in CERTIFICATION_GATE_CODES:
            raise KeyError("certification_project_gate_not_found")
        if decision not in {"approved", "rejected"}:
            raise ValueError("Gate 决定无效")
        actor, reason = clean_control_actor(actor, reason)
        required_codes = clean_string_list(required_signoff_codes)
        if any(code not in CERTIFICATION_SIGNOFF_CODES for code in required_codes):
            raise ValueError("Gate 所需签字点包含无效代码")
        timestamp = control_now_iso()
        with self.database.transaction() as connection:
            self._active_project_row(connection, project_id)
            row = connection.execute(
                """
                SELECT * FROM certification_project_gates
                WHERE project_id=? AND gate_code=?
                """,
                (project_id, gate_code),
            ).fetchone()
            if not row:
                raise KeyError("certification_project_gate_not_found")
            before = dict(row)
            latest_decision = connection.execute(
                """
                SELECT * FROM certification_project_gate_decisions
                WHERE project_id=? AND gate_code=?
                ORDER BY decided_at DESC,decision_id DESC LIMIT 1
                """,
                (project_id, gate_code),
            ).fetchone()
            if (
                before["decision_status"] == decision
                and before["decided_by"] == actor
                and before["decision_reason"] == reason
                and latest_decision
                and json_load(latest_decision["required_signoff_codes_json"], [])
                == required_codes
            ):
                return self.certification_project_detail(project_id)
            if before["decision_status"] == "approved":
                raise ValueError("已批准 Gate 不能直接覆盖；需要后续撤销流程")
            self._assert_expected_updated_at(before, expected_updated_at)
            if decision == "approved":
                if (
                    before["process_status"] != "completed"
                    or before["technical_status"] != "accepted"
                    or before["evidence_status"] != "confirmed"
                ):
                    raise ValueError("Gate 批准要求流程完成、技术接受且证据 confirmed")
                confirmed_evidence = int(
                    connection.execute(
                        """
                        SELECT COUNT(*) FROM certification_project_evidence_links
                        WHERE project_id=? AND object_type='gate' AND object_key=?
                          AND evidence_status='confirmed'
                        """,
                        (project_id, gate_code),
                    ).fetchone()[0]
                )
                if confirmed_evidence < 1:
                    raise ValueError("Gate 批准至少需要一条 confirmed 证据引用")
                if not required_codes:
                    raise ValueError("Gate 批准必须显式选择至少一个所需技术签字点")
                placeholders = ",".join("?" for _ in required_codes)
                signed_rows = connection.execute(
                    f"""
                    SELECT signoff_code,status FROM certification_project_signoffs
                    WHERE project_id=? AND signoff_code IN ({placeholders})
                    """,
                    (project_id, *required_codes),
                ).fetchall()
                signed = {
                    item["signoff_code"]
                    for item in signed_rows
                    if item["status"] == "signed"
                }
                missing = [code for code in required_codes if code not in signed]
                if missing:
                    raise ValueError("Gate 所需技术签字尚未完成：" + ", ".join(missing))
                previous_codes = [
                    code
                    for code, _ in CERTIFICATION_PROJECT_GATES
                    if code < gate_code
                ]
                if previous_codes:
                    placeholders = ",".join("?" for _ in previous_codes)
                    approved_previous = {
                        item["gate_code"]
                        for item in connection.execute(
                            f"""
                            SELECT gate_code FROM certification_project_gates
                            WHERE project_id=? AND gate_code IN ({placeholders})
                              AND decision_status='approved'
                            """,
                            (project_id, *previous_codes),
                        ).fetchall()
                    }
                    blocked = [code for code in previous_codes if code not in approved_previous]
                    if blocked:
                        raise ValueError("前序 Gate 尚未批准：" + ", ".join(blocked))

            after = {
                **before,
                "decision_status": decision,
                "decided_by": actor,
                "decision_reason": reason,
                "decided_at": timestamp,
                "updated_at": timestamp,
            }
            decision_id = stable_id(
                "cwgate",
                project_id,
                gate_code,
                decision,
                actor,
                reason,
                timestamp,
            )
            connection.execute(
                """
                INSERT INTO certification_project_gate_decisions(
                    decision_id,project_id,gate_code,decision,
                    required_signoff_codes_json,decided_by,reason,decided_at
                ) VALUES(?,?,?,?,?,?,?,?)
                """,
                (
                    decision_id,
                    project_id,
                    gate_code,
                    decision,
                    json_dump(required_codes),
                    actor,
                    reason,
                    timestamp,
                ),
            )
            connection.execute(
                """
                UPDATE certification_project_gates SET
                    decision_status=?,decided_by=?,decision_reason=?,decided_at=?,updated_at=?
                WHERE project_id=? AND gate_code=?
                """,
                (
                    decision,
                    actor,
                    reason,
                    timestamp,
                    timestamp,
                    project_id,
                    gate_code,
                ),
            )
            connection.execute(
                "UPDATE certification_projects SET updated_at=? WHERE project_id=?",
                (timestamp, project_id),
            )
            self.database.audit(
                stable_id("cwaudit", "certification_project_gate_decided", decision_id),
                "certification_project_gate_decided",
                actor,
                "certification_project_gate",
                f"{project_id}:{gate_code}",
                before,
                after,
                {
                    "reason": reason,
                    "required_signoff_codes": required_codes,
                    "upstream_write": False,
                    "external_write": False,
                    "automatic_gate_approval": False,
                },
                connection=connection,
            )
        return self.certification_project_detail(project_id)

    @staticmethod
    def _checklist_asset_id(source_key: str) -> str:
        return stable_id("cwcheckasset", source_key)

    def _checklist_asset_spec(self, asset_id: str) -> dict[str, Any]:
        spec = next(
            (
                candidate
                for candidate in CHECKLIST_ASSET_SPECS
                if self._checklist_asset_id(candidate["source_key"]) == asset_id
            ),
            None,
        )
        if spec is None:
            raise KeyError("checklist_asset_not_found")
        return spec

    @staticmethod
    def _checklist_source_content_fingerprint(
        asset_id: str,
        rows: list[dict[str, Any]],
    ) -> str:
        payload = {
            "asset_id": asset_id,
            "rows": rows,
        }
        return hashlib.sha256(json_dump(payload).encode("utf-8")).hexdigest()

    def _checklist_asset_catalog_item(
        self,
        spec: dict[str, Any],
        source: Optional[dict[str, Any]],
    ) -> dict[str, Any]:
        asset_id = self._checklist_asset_id(spec["source_key"])
        availability = "unavailable"
        availability_reason = "当前固定资料目录中找不到这份原件。"
        row_browsing_available = False
        if source is not None and not spec["row_contract"]:
            availability = "metadata_only"
            availability_reason = "已找到原始资料入口，但当前没有可安全逐项读取的字段合同。"
        elif source is not None:
            observed_fields = source["observed_fields"]
            if (
                source["health_status"] == "healthy"
                and source["field_snapshot_status"] == "api_verified"
                and tuple(observed_fields) == CHECKLIST_FIELDS
            ):
                availability = "ready"
                availability_reason = "当前 7 列字段合同已核验，可只读浏览历史原件。"
                row_browsing_available = True
            else:
                availability = "needs_review"
                availability_reason = "当前字段或资料状态已变化，需要重新核对后才能逐项浏览。"

        return {
            "asset_id": asset_id,
            "title": spec["title"],
            "stage": spec["stage"],
            "asset_type": "historical_original",
            "availability": availability,
            "availability_reason": availability_reason,
            "row_browsing_available": row_browsing_available,
            "expected_item_count": spec["expected_item_count"],
            "field_names": list(CHECKLIST_FIELDS) if spec["row_contract"] else [],
            "source_url": source["source_url"] if source is not None else None,
            "source_checked_at": source["latest_observed_at"] if source is not None else None,
            "source_modified_at": source["latest_source_modified_at"] if source is not None else None,
            "relationship_note": spec["relationship_note"],
            "template_status": "not_promoted",
        }

    def _checklist_source_states(self) -> dict[str, dict[str, Any]]:
        """Load only the four allowlisted source states and current field contracts."""

        source_keys = tuple(spec["source_key"] for spec in CHECKLIST_ASSET_SPECS)
        placeholders = ",".join("?" for _ in source_keys)
        rows = self.database.query(
            f"""
            SELECT r.source_id,r.source_key,r.health_status,r.field_snapshot_status,
                   r.source_url,r.latest_observed_at,r.latest_source_modified_at,
                   v.source_locator_json,snapshot.field_schema_json
            FROM structured_source_registry AS r
            JOIN structured_source_versions AS v
              ON v.source_id=r.source_id AND v.version_no=r.current_version
            LEFT JOIN structured_source_field_snapshots AS snapshot
              ON snapshot.snapshot_id=(
                  SELECT current_snapshot.snapshot_id
                  FROM structured_source_field_snapshots AS current_snapshot
                  WHERE current_snapshot.source_id=r.source_id
                    AND current_snapshot.source_version_no=r.current_version
                  ORDER BY current_snapshot.verified_at DESC,
                           current_snapshot.created_at DESC,
                           current_snapshot.snapshot_id DESC
                  LIMIT 1
              )
            WHERE r.source_key IN ({placeholders})
            """,
            source_keys,
        )
        result: dict[str, dict[str, Any]] = {}
        for row in rows:
            field_schema = json_load(row.pop("field_schema_json", None), [])
            source_locator = json_load(row.pop("source_locator_json", None), {})
            result[str(row["source_key"])] = {
                **row,
                "source_locator": source_locator,
                "observed_fields": [
                    field["name"]
                    for field in field_schema
                    if isinstance(field, dict) and isinstance(field.get("name"), str)
                ],
            }
        return result

    def _manifest_source_for_locator(
        self,
        source_key: str,
        current_locator: dict[str, Any],
        *,
        missing_message: str,
        mismatch_message: str,
    ) -> tuple[dict[str, Any], list[dict[str, Any]], int]:
        """Resolve one owner-only source and require its current locator to match."""

        sources = load_manifest(
            self.paths.private_root / "structured-sources.v1.json"
        )
        source_index = next(
            (
                index
                for index, source in enumerate(sources)
                if source["source_key"] == source_key
            ),
            -1,
        )
        if source_index < 0:
            raise ValueError(missing_message)
        manifest_source = sources[source_index]
        expected_locator = {
            "url": manifest_source["source_url"],
            **manifest_source.get("locator", {}),
        }
        if current_locator != expected_locator:
            raise ValueError(mismatch_message)
        return manifest_source, sources, source_index

    def checklist_assets(self) -> dict[str, Any]:
        """Return the fixed public Checklist catalog without live business rows."""

        sources = self._checklist_source_states()
        items = [
            self._checklist_asset_catalog_item(spec, sources.get(spec["source_key"]))
            for spec in CHECKLIST_ASSET_SPECS
        ]
        return {
            "items": items,
            "total": len(items),
            "summary": {
                "row_browsable": sum(
                    1 for item in items if item["row_browsing_available"]
                ),
                "metadata_only": sum(
                    1 for item in items if item["availability"] == "metadata_only"
                ),
                "needs_review": sum(
                    1
                    for item in items
                    if item["availability"] == "needs_review"
                ),
                "unavailable": sum(
                    1 for item in items if item["availability"] == "unavailable"
                ),
            },
            "generated_at": now_iso(),
            "boundary": {
                "fixed_allowlist_only": True,
                "live_rows_included": False,
                "historical_originals_only": True,
                "automatic_template_promotion": False,
                "project_execution_enabled": False,
                "upstream_write": False,
                "external_write": False,
                "business_values_persisted": False,
            },
        }

    def checklist_asset_detail(
        self,
        asset_id: str,
        *,
        client: Optional[LarkReadClient] = None,
    ) -> dict[str, Any]:
        """Read one fixed Checklist Sheet live without persisting returned rows."""

        spec = self._checklist_asset_spec(asset_id)

        source = self._checklist_source_states().get(spec["source_key"])
        asset = self._checklist_asset_catalog_item(spec, source)
        boundary = {
            "fixed_allowlist_only": True,
            "live_read_only": True,
            "max_rows": 100,
            "historical_original": True,
            "automatic_template_promotion": False,
            "project_execution_enabled": False,
            "source_tokens_exposed": False,
            "raw_cells_exposed": False,
            "upstream_write": False,
            "external_write": False,
            "business_values_persisted": False,
        }
        if not asset["row_browsing_available"] or source is None:
            return {
                "asset": asset,
                "rows": [],
                "summary": {
                    "total_items": 0,
                    "expected_item_count": spec["expected_item_count"],
                    "item_count_matches_expected": False,
                    "filled_status_count": 0,
                    "blank_status_count": 0,
                    "domains": [],
                    "modules": [],
                    "status_values": [],
                    "warnings": ["row_browsing_unavailable"],
                },
                "receipt": {
                    "status": "not_read",
                    "row_count": 0,
                    "field_count": 0,
                    "hidden_value_count": 0,
                    "truncated_value_count": 0,
                    "read_at": now_iso(),
                    "has_more": False,
                    "content_fingerprint": None,
                },
                "boundary": boundary,
            }

        manifest_source, _, _ = self._manifest_source_for_locator(
            spec["source_key"],
            source["source_locator"],
            missing_message="当前 Checklist 原件不在 owner-only 固定清单中",
            mismatch_message="Checklist 原件清单尚未登记到当前版本，请先运行唯一入口登记命令",
        )
        reader = client or self._lark_reader()
        live = reader.read_checklist_rows(
            manifest_source,
            expected_fields=list(CHECKLIST_FIELDS),
        )
        if (
            live.get("fields") != list(CHECKLIST_FIELDS)
            or not isinstance(live.get("rows"), list)
            or live.get("has_more") is not False
        ):
            raise LarkReadError("checklist_live_contract_invalid")
        keys = (
            "domain",
            "module",
            "owner",
            "preparation_item",
            "completion_detail",
            "completion_status",
            "attachment_or_link",
        )
        rows: list[dict[str, Any]] = []
        service_hidden_value_count = 0
        for item in live["rows"]:
            if not isinstance(item, dict) or not isinstance(item.get("row_number"), int):
                raise LarkReadError("checklist_live_row_invalid")
            values = item.get("values")
            if (
                not isinstance(values, list)
                or len(values) != len(CHECKLIST_FIELDS)
                or any(not isinstance(value, str) for value in values)
            ):
                raise LarkReadError("checklist_live_row_invalid")
            safe_values = [safe_excerpt(value, 500) for value in values[:6]]
            attachment = safe_excerpt(values[6], 500)
            if attachment:
                if attachment != "请回原始资料查看":
                    service_hidden_value_count += 1
                attachment = "请回原始资料查看"
            safe_values.append(attachment)
            row = dict(zip(keys, safe_values))
            rows.append(
                {
                    "item_id": stable_id(
                        "cwcheckitem",
                        asset_id,
                        item["row_number"],
                        row["preparation_item"],
                    ),
                    "position": len(rows) + 1,
                    **row,
                }
            )

        expected_count = spec["expected_item_count"]
        filled_status_count = sum(1 for row in rows if row["completion_status"])
        warnings: list[str] = []
        if expected_count is not None and len(rows) != expected_count:
            warnings.append("item_count_changed")
        if rows and filled_status_count == 0:
            warnings.append("status_values_unfilled")

        def options(field: str) -> list[str]:
            return sorted(
                {
                    safe_excerpt(row[field], 120)
                    for row in rows
                    if row[field]
                },
                key=str.casefold,
            )[:50]

        content_fingerprint = self._checklist_source_content_fingerprint(
            asset_id,
            rows,
        )
        return {
            "asset": asset,
            "rows": rows,
            "summary": {
                "total_items": len(rows),
                "expected_item_count": expected_count,
                "item_count_matches_expected": (
                    expected_count is not None and len(rows) == expected_count
                ),
                "filled_status_count": filled_status_count,
                "blank_status_count": len(rows) - filled_status_count,
                "domains": options("domain"),
                "modules": options("module"),
                "status_values": options("completion_status"),
                "warnings": warnings,
            },
            "receipt": {
                "status": "success",
                "row_count": len(rows),
                "field_count": len(CHECKLIST_FIELDS),
                "hidden_value_count": (
                    int(live["hidden_value_count"]) + service_hidden_value_count
                ),
                "truncated_value_count": int(live["truncated_value_count"]),
                "read_at": live["observed_at"],
                "has_more": bool(live["has_more"]),
                "content_fingerprint": content_fingerprint,
            },
            "boundary": boundary,
        }

    def checklist_template_drafts(
        self,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        total = int(
            self.database.scalar("SELECT COUNT(*) FROM checklist_template_drafts")
            or 0
        )
        rows = self.database.query(
            """
            SELECT d.draft_id,d.source_asset_id,d.title,d.purpose,d.intended_stage,
                   d.scope_note,d.source_asset_title,d.maintainer_role,d.item_count,
                   d.status,d.created_by,d.current_version,d.created_at,d.updated_at,
                   d.draft_kind,d.revision_of_template_id,
                   d.base_template_version_id,d.base_template_content_hash,
                   d.applied_suggestion_ids_json,
                   base.version_no AS base_template_version_no,
                   r.decision AS review_decision,
                   r.published_template_id
            FROM checklist_template_drafts d
            LEFT JOIN checklist_template_versions base
              ON base.template_version_id=d.base_template_version_id
            LEFT JOIN checklist_template_review_decisions r ON r.draft_id=d.draft_id
            ORDER BY d.updated_at DESC,d.draft_id
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        )
        return {
            "items": [self._checklist_template_draft_summary(row) for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
            "boundary": self._checklist_template_draft_collection_boundary(),
        }

    def checklist_template_draft(self, draft_id: str) -> dict[str, Any]:
        row = self.database.one(
            """
            SELECT * FROM checklist_template_drafts WHERE draft_id=?
            """,
            (draft_id,),
        )
        if not row:
            raise KeyError("checklist_template_draft_not_found")
        if row.get("base_template_version_id"):
            base_version = self.database.one(
                """
                SELECT version_no FROM checklist_template_versions
                WHERE template_version_id=?
                """,
                (row["base_template_version_id"],),
            )
            if not base_version:
                raise ValueError("模板修订草稿的基线版本不完整，请停止审核")
            row["base_template_version_no"] = int(base_version["version_no"])
        version = self.database.one(
            """
            SELECT draft_version_id,version_no,content_hash
            FROM checklist_template_draft_versions
            WHERE draft_id=? AND version_no=?
            """,
            (draft_id, row["current_version"]),
        )
        if not version:
            raise ValueError("模板草稿版本不完整，请先停止审核")
        review = self.database.one(
            """
            SELECT review_id,draft_id,draft_version_id,draft_version_no,
                   draft_content_hash,source_content_fingerprint,decision,
                   reviewer,reviewer_role,reason,published_template_id,created_at
            FROM checklist_template_review_decisions
            WHERE draft_id=?
            """,
            (draft_id,),
        )
        publication_row = (
            self.database.one(
                """
                SELECT t.template_id,v.*
                FROM checklist_template_versions v
                JOIN checklist_templates t ON t.template_id=v.template_id
                WHERE v.review_id=?
                """,
                (review["review_id"],),
            )
            if review and review.get("published_template_id")
            else None
        )
        publication = (
            self._checklist_template_summary(publication_row)
            if publication_row
            else None
        )
        if review and publication_row:
            self._validate_checklist_template_publication_chain(
                publication_row,
                review,
            )
        if review and review.get("published_template_id") and publication is None:
            raise ValueError("模板已审核但发布版本不完整，请停止使用")
        row["review_decision"] = review["decision"] if review else None
        row["published_template_id"] = (
            review.get("published_template_id") if review else None
        )
        items = json_load(row["items_json"], [])
        if not isinstance(items, list):
            items = []
        return {
            "draft": self._checklist_template_draft_summary(row),
            "items": items,
            "applied_suggestion_ids": json_load(
                row.get("applied_suggestion_ids_json"), []
            ),
            "review_state": {
                "draft_version_id": version["draft_version_id"],
                "draft_version_no": int(version["version_no"]),
                "draft_content_hash": version["content_hash"],
            },
            "review": self._checklist_template_review_summary(review) if review else None,
            "publication": publication,
            "boundary": self._checklist_template_draft_boundary(
                review=review,
                publication=publication,
                draft_kind=str(row.get("draft_kind") or "source_selection"),
            ),
        }

    def _checklist_template_draft_summary(
        self,
        row: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "draft_id": row["draft_id"],
            "source_asset_id": row["source_asset_id"],
            "source_asset_title": (
                str(row.get("source_asset_title") or "历史 Checklist 原件")
            ),
            "draft_kind": str(row.get("draft_kind") or "source_selection"),
            "revision_of_template_id": row.get("revision_of_template_id"),
            "base_template_version_id": row.get("base_template_version_id"),
            "base_template_version_no": (
                int(row["base_template_version_no"])
                if row.get("base_template_version_no") is not None
                else None
            ),
            "base_template_content_hash": row.get("base_template_content_hash"),
            "applied_suggestion_count": len(
                json_load(row.get("applied_suggestion_ids_json"), [])
            ),
            "title": row["title"],
            "purpose": row["purpose"],
            "intended_stage": row["intended_stage"],
            "scope_note": row["scope_note"],
            "maintainer_role": row["maintainer_role"],
            "item_count": int(row["item_count"]),
            "status": row["status"],
            "created_by": row["created_by"],
            "current_version": int(row["current_version"]),
            "review_status": str(row.get("review_decision") or "unreviewed"),
            "published_template_id": row.get("published_template_id"),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def _checklist_template_draft_boundary(
        *,
        review: Optional[dict[str, Any]] = None,
        publication: Optional[dict[str, Any]] = None,
        draft_kind: str = "source_selection",
    ) -> dict[str, bool]:
        return {
            "local_private_draft": True,
            "source_original_modified": False,
            "historical_owner_copied": False,
            "historical_execution_state_copied": False,
            "attachment_copied": False,
            "review_recorded": review is not None,
            "published": publication is not None,
            "approved": bool(review and review.get("decision") == "approved"),
            "template_version_fixed": publication is not None,
            "retrospective_revision": draft_kind == "retrospective_revision",
            "automatic_template_change": False,
            "existing_project_copies_unchanged": True,
            "project_copy_created": False,
            "execution_enabled": False,
            "upstream_write": False,
            "external_write": False,
        }

    @staticmethod
    def _checklist_template_draft_collection_boundary() -> dict[str, bool]:
        return {
            "local_private_drafts": True,
            "source_original_modified": False,
            "historical_owner_copied": False,
            "historical_execution_state_copied": False,
            "attachment_copied": False,
            "project_copy_created": False,
            "execution_enabled": False,
            "upstream_write": False,
            "external_write": False,
        }

    @staticmethod
    def _checklist_template_review_summary(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "review_id": row["review_id"],
            "draft_id": row["draft_id"],
            "draft_version_id": row["draft_version_id"],
            "draft_version_no": int(row["draft_version_no"]),
            "decision": row["decision"],
            "reviewer": row["reviewer"],
            "reviewer_role": row["reviewer_role"],
            "reason": row["reason"],
            "published_template_id": row.get("published_template_id"),
            "created_at": row["created_at"],
        }

    @staticmethod
    def _checklist_template_summary(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "template_id": row["template_id"],
            "template_version_id": row["template_version_id"],
            "version_no": int(row["version_no"]),
            "origin_draft_id": row["origin_draft_id"],
            "review_id": row["review_id"],
            "source_asset_id": row["source_asset_id"],
            "source_asset_title": row["source_asset_title"],
            "title": row["title"],
            "purpose": row["purpose"],
            "intended_stage": row["intended_stage"],
            "scope_note": row["scope_note"],
            "maintainer_role": row["maintainer_role"],
            "item_count": int(row["item_count"]),
            "content_hash": row["content_hash"],
            "status": row["status"],
            "published_by": row["published_by"],
            "publisher_role": row["publisher_role"],
            "publication_reason": row["publication_reason"],
            "published_at": row["published_at"],
        }

    @staticmethod
    def _validate_checklist_template_publication_chain(
        version: dict[str, Any],
        review: dict[str, Any],
    ) -> None:
        expected_pairs = (
            (review.get("published_template_id"), version.get("template_id")),
            (review.get("draft_id"), version.get("origin_draft_id")),
            (review.get("draft_version_id"), version.get("origin_draft_version_id")),
            (review.get("draft_content_hash"), version.get("content_hash")),
            (
                review.get("source_content_fingerprint"),
                version.get("source_content_fingerprint"),
            ),
            (review.get("reviewer"), version.get("published_by")),
            (review.get("reviewer_role"), version.get("publisher_role")),
            (review.get("reason"), version.get("publication_reason")),
            (review.get("created_at"), version.get("published_at")),
        )
        if review.get("decision") != "approved" or any(
            expected != actual for expected, actual in expected_pairs
        ):
            raise ValueError("模板发布审核链不完整，请停止使用")

    @staticmethod
    def _checklist_template_boundary() -> dict[str, bool]:
        return {
            "local_private_template": True,
            "published_version_fixed": True,
            "source_original_modified": False,
            "project_copy_created": False,
            "execution_enabled": False,
            "technical_signoff_completed": False,
            "gate_approved": False,
            "upstream_write": False,
            "external_write": False,
        }

    def _checklist_template_current_row(
        self,
        template_id: str,
    ) -> Optional[dict[str, Any]]:
        return self.database.one(
            """
            SELECT t.template_id,v.*
            FROM checklist_templates t
            JOIN checklist_template_versions v ON v.template_id=t.template_id
            WHERE t.template_id=?
              AND v.version_no=(
                  SELECT MAX(v2.version_no)
                  FROM checklist_template_versions v2
                  WHERE v2.template_id=t.template_id
              )
            """,
            (template_id,),
        )

    def checklist_templates(
        self,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        total = int(self.database.scalar("SELECT COUNT(*) FROM checklist_templates") or 0)
        rows = self.database.query(
            """
            SELECT t.template_id,v.*
            FROM checklist_templates t
            JOIN checklist_template_versions v ON v.template_id=t.template_id
            WHERE v.version_no=(
                SELECT MAX(v2.version_no)
                FROM checklist_template_versions v2
                WHERE v2.template_id=t.template_id
            )
            ORDER BY v.published_at DESC,t.template_id
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        )
        return {
            "items": [self._checklist_template_summary(row) for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
            "boundary": self._checklist_template_boundary(),
        }

    def checklist_template_version(self, template_version_id: str) -> dict[str, Any]:
        row = self.database.one(
            """
            SELECT t.template_id,v.*
            FROM checklist_template_versions v
            JOIN checklist_templates t ON t.template_id=v.template_id
            WHERE v.template_version_id=?
            """,
            (template_version_id,),
        )
        if not row:
            raise KeyError("checklist_template_version_not_found")
        items = json_load(row["items_json"], [])
        if not isinstance(items, list):
            items = []
        review = self.database.one(
            """
            SELECT review_id,draft_id,draft_version_id,draft_version_no,
                   draft_content_hash,source_content_fingerprint,decision,
                   reviewer,reviewer_role,reason,published_template_id,created_at
            FROM checklist_template_review_decisions
            WHERE review_id=?
            """,
            (row["review_id"],),
        )
        if not review:
            raise ValueError("模板发布审核记录不完整，请停止使用")
        self._validate_checklist_template_publication_chain(row, review)
        return {
            "template": self._checklist_template_summary(row),
            "items": items,
            "review": self._checklist_template_review_summary(review),
            "boundary": self._checklist_template_boundary(),
        }

    @staticmethod
    def _build_checklist_template_revision_items(
        base_items: list[dict[str, Any]],
        suggestions: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        normalized_base: list[dict[str, Any]] = []
        base_by_id: dict[str, dict[str, Any]] = {}
        for item in base_items:
            if not isinstance(item, dict):
                raise ValueError("固定模板检查项不完整，请停止修订")
            normalized = {
                "source_item_id": str(item.get("source_item_id") or ""),
                "source_position": int(item.get("source_position") or 0),
                "domain": safe_excerpt(item.get("domain"), 500),
                "module": safe_excerpt(item.get("module"), 500),
                "check_item": safe_excerpt(item.get("check_item"), 500),
            }
            if item.get("origin_kind"):
                normalized["origin_kind"] = str(item["origin_kind"])
            if item.get("origin_suggestion_id"):
                normalized["origin_suggestion_id"] = str(
                    item["origin_suggestion_id"]
                )
            source_item_id = normalized["source_item_id"]
            if (
                not re.fullmatch(r"cwcheckitem_[0-9a-f]{20}", source_item_id)
                or not normalized["check_item"]
                or source_item_id in base_by_id
            ):
                raise ValueError("固定模板检查项身份不完整，请停止修订")
            normalized_base.append(normalized)
            base_by_id[source_item_id] = normalized

        changes_by_target: dict[str, dict[str, Any]] = {}
        additions: list[dict[str, Any]] = []
        for suggestion in suggestions:
            suggestion_type = suggestion["suggestion_type"]
            target_id = suggestion["original_source_item_id"]
            target = base_by_id.get(target_id)
            if not target:
                raise ValueError("复盘建议对应的检查项已不在当前模板中")
            if any(
                target[field] != suggestion[f"original_{field}"]
                for field in ("domain", "module", "check_item")
            ):
                raise ValueError("复盘建议与当前模板检查项不一致，请重新整理")
            if suggestion_type in {"update_item", "remove_item"}:
                if target_id in changes_by_target:
                    raise ValueError("同一检查项不能在一次修订中应用多条修改或删除建议")
                changes_by_target[target_id] = suggestion
            else:
                additions.append(suggestion)

        revised: list[dict[str, Any]] = []
        for item in normalized_base:
            suggestion = changes_by_target.get(item["source_item_id"])
            if not suggestion:
                revised.append(dict(item))
                continue
            if suggestion["suggestion_type"] == "remove_item":
                continue
            replacement = {
                "source_item_id": item["source_item_id"],
                "source_position": item["source_position"],
                "domain": suggestion["proposed_domain"],
                "module": suggestion["proposed_module"],
                "check_item": suggestion["proposed_check_item"],
                "origin_kind": "retrospective_update",
                "origin_suggestion_id": suggestion["suggestion_id"],
            }
            if all(
                replacement[field] == item[field]
                for field in ("domain", "module", "check_item")
            ):
                raise ValueError("复盘修改建议没有形成实质内容变化")
            revised.append(replacement)

        for suggestion in additions:
            revised.append(
                {
                    "source_item_id": stable_id(
                        "cwcheckitem",
                        suggestion["suggestion_id"],
                        suggestion["proposed_domain"],
                        suggestion["proposed_module"],
                        suggestion["proposed_check_item"],
                    ),
                    "source_position": len(revised) + 1,
                    "domain": suggestion["proposed_domain"],
                    "module": suggestion["proposed_module"],
                    "check_item": suggestion["proposed_check_item"],
                    "origin_kind": "retrospective_add",
                    "origin_suggestion_id": suggestion["suggestion_id"],
                }
            )

        if not 1 <= len(revised) <= 100:
            raise ValueError("修订后的模板必须保留 1–100 个检查项")
        identities: set[str] = set()
        contents: set[tuple[str, str, str]] = set()
        for position, item in enumerate(revised, 1):
            item["source_position"] = position
            identity = item["source_item_id"]
            content = tuple(
                str(item[field]).strip().casefold()
                for field in ("domain", "module", "check_item")
            )
            if identity in identities or content in contents:
                raise ValueError("修订后的模板包含重复检查项，请先合并建议")
            identities.add(identity)
            contents.add(content)
        return revised

    def create_checklist_template_revision_draft(
        self,
        template_id: str,
        *,
        base_template_version_id: str,
        approved_suggestion_ids: list[str],
        actor: str,
        reason: str,
        confirm_approved_suggestions_and_result_reviewed: bool,
        acknowledge_existing_project_copies_unchanged: bool,
    ) -> dict[str, Any]:
        if confirm_approved_suggestions_and_result_reviewed is not True:
            raise ValueError("建立修订草稿前必须核对已批准建议与修订结果")
        if acknowledge_existing_project_copies_unchanged is not True:
            raise ValueError("必须确认模板修订不会回写既有项目副本")
        if not re.fullmatch(r"cwchecktpl_[0-9a-f]{20}", template_id):
            raise KeyError("checklist_template_not_found")
        if not re.fullmatch(r"cwchecktplv_[0-9a-f]{20}", base_template_version_id):
            raise KeyError("checklist_template_version_not_found")
        if not 1 <= len(approved_suggestion_ids) <= 20:
            raise ValueError("请选择 1–20 条已批准复盘建议")
        if len(set(approved_suggestion_ids)) != len(approved_suggestion_ids) or any(
            not re.fullmatch(r"cwcheckretro_[0-9a-f]{20}", suggestion_id)
            for suggestion_id in approved_suggestion_ids
        ):
            raise ValueError("复盘建议引用无效或重复")
        actor, reason = clean_control_actor(actor, reason)
        selected_ids = sorted(approved_suggestion_ids)
        timestamp = now_iso()
        draft_id = ""
        with self.database.transaction() as connection:
            base = connection.execute(
                """
                SELECT template.*
                FROM checklist_template_versions template
                WHERE template.template_id=?
                  AND template.template_version_id=?
                  AND template.version_no=(
                      SELECT MAX(latest.version_no)
                      FROM checklist_template_versions latest
                      WHERE latest.template_id=template.template_id
                  )
                """,
                (template_id, base_template_version_id),
            ).fetchone()
            if not base:
                raise ValueError("模板基线版本已变化，请刷新后重新核对")
            placeholders = ",".join("?" for _ in selected_ids)
            suggestion_rows = connection.execute(
                f"""
                SELECT suggestion.*,review.decision
                FROM checklist_template_retrospective_suggestions suggestion
                JOIN checklist_template_retrospective_reviews review
                  ON review.suggestion_id=suggestion.suggestion_id
                WHERE suggestion.suggestion_id IN ({placeholders})
                ORDER BY suggestion.suggestion_id
                """,
                tuple(selected_ids),
            ).fetchall()
            if len(suggestion_rows) != len(selected_ids):
                raise ValueError("所选复盘建议不存在或尚未审核")
            suggestions = [dict(row) for row in suggestion_rows]
            if any(
                suggestion["decision"] != "approved"
                or suggestion["template_id"] != template_id
                or suggestion["template_version_id"] != base_template_version_id
                for suggestion in suggestions
            ):
                raise ValueError("只能应用当前模板版本下已批准的复盘建议")
            consumed = connection.execute(
                f"""
                SELECT applied.value AS suggestion_id
                FROM checklist_template_drafts draft,
                     json_each(draft.applied_suggestion_ids_json) applied
                WHERE draft.draft_kind='retrospective_revision'
                  AND applied.value IN ({placeholders})
                LIMIT 1
                """,
                tuple(selected_ids),
            ).fetchone()
            if consumed:
                raise ValueError("所选复盘建议已进入修订草稿，不能重复应用")
            base_items = json_load(base["items_json"], [])
            if not isinstance(base_items, list):
                raise ValueError("固定模板检查项不完整，请停止修订")
            items = self._build_checklist_template_revision_items(
                base_items,
                suggestions,
            )
            payload = {
                "source_asset_id": base["source_asset_id"],
                "source_content_fingerprint": base["source_content_fingerprint"],
                "title": base["title"],
                "purpose": base["purpose"],
                "intended_stage": base["intended_stage"],
                "scope_note": base["scope_note"],
                "maintainer_role": base["maintainer_role"],
                "items": items,
            }
            content_hash = hashlib.sha256(
                json_dump(payload).encode("utf-8")
            ).hexdigest()
            if content_hash == base["content_hash"]:
                raise ValueError("所选建议没有形成实质模板变化")
            request_hash = hashlib.sha256(
                json_dump(
                    {
                        "template_id": template_id,
                        "base_template_version_id": base_template_version_id,
                        "approved_suggestion_ids": selected_ids,
                        "content_hash": content_hash,
                    }
                ).encode("utf-8")
            ).hexdigest()
            replay = connection.execute(
                "SELECT draft_id FROM checklist_template_drafts WHERE request_hash=?",
                (request_hash,),
            ).fetchone()
            if replay:
                draft_id = str(replay["draft_id"])
            else:
                draft_id = stable_id(
                    "cwcheckdraft",
                    template_id,
                    base_template_version_id,
                    content_hash,
                )
                items_json = json_dump(items)
                applied_json = json_dump(selected_ids)
                common = (
                    base["source_asset_id"],
                    base["source_asset_title"],
                    base["source_content_fingerprint"],
                    base["title"],
                    base["purpose"],
                    base["intended_stage"],
                    base["scope_note"],
                    base["maintainer_role"],
                    items_json,
                    len(items),
                    content_hash,
                )
                connection.execute(
                    """
                    INSERT INTO checklist_template_drafts(
                        draft_id,source_asset_id,source_asset_title,request_hash,
                        source_content_fingerprint,title,purpose,intended_stage,
                        scope_note,maintainer_role,items_json,item_count,content_hash,
                        status,created_by,reason,current_version,created_at,updated_at,
                        draft_kind,revision_of_template_id,base_template_version_id,
                        base_template_content_hash,applied_suggestion_ids_json
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'draft',?,?,1,?,?,
                             'retrospective_revision',?,?,?,?)
                    """,
                    (
                        draft_id,
                        common[0],
                        common[1],
                        request_hash,
                        *common[2:],
                        actor,
                        reason,
                        timestamp,
                        timestamp,
                        template_id,
                        base_template_version_id,
                        base["content_hash"],
                        applied_json,
                    ),
                )
                version_id = stable_id("cwcheckdraftv", draft_id, 1, content_hash)
                connection.execute(
                    """
                    INSERT INTO checklist_template_draft_versions(
                        draft_version_id,draft_id,version_no,source_asset_id,
                        source_asset_title,source_content_fingerprint,title,purpose,
                        intended_stage,scope_note,maintainer_role,items_json,item_count,
                        content_hash,status,changed_by,reason,created_at,draft_kind,
                        revision_of_template_id,base_template_version_id,
                        base_template_content_hash,applied_suggestion_ids_json
                    ) VALUES(?,?,1,?,?,?,?,?,?,?,?,?,?,?,'draft',?,?,?,
                             'retrospective_revision',?,?,?,?)
                    """,
                    (
                        version_id,
                        draft_id,
                        *common,
                        actor,
                        reason,
                        timestamp,
                        template_id,
                        base_template_version_id,
                        base["content_hash"],
                        applied_json,
                    ),
                )
                self.database.audit(
                    stable_id("cwaudit", "checklist_template_revision_draft_created", draft_id),
                    "checklist_template_revision_draft_created",
                    actor,
                    "checklist_template_draft",
                    draft_id,
                    {},
                    {
                        "status": "draft",
                        "draft_kind": "retrospective_revision",
                        "base_template_version_id": base_template_version_id,
                        "item_count": len(items),
                        "suggestion_count": len(selected_ids),
                        "content_hash": content_hash,
                    },
                    {
                        "reason_hash": hashlib.sha256(reason.encode("utf-8")).hexdigest(),
                        "existing_project_copies_changed": False,
                        "template_published": False,
                        "technical_signoff_completed": False,
                        "gate_approved": False,
                        "upstream_write": False,
                        "external_write": False,
                    },
                    connection=connection,
                )
        return self.checklist_template_draft(draft_id)

    def review_checklist_template_draft(
        self,
        draft_id: str,
        *,
        draft_version_id: str,
        draft_content_hash: str,
        decision: str,
        reviewer: str,
        reviewer_role: str,
        reason: str,
        confirm_content_and_scope_reviewed: bool,
        acknowledge_publication_boundary: bool,
        client: Optional[LarkReadClient] = None,
    ) -> dict[str, Any]:
        if not confirm_content_and_scope_reviewed or not acknowledge_publication_boundary:
            raise ValueError("记录审核决定前必须完成两项人工确认")
        if not re.fullmatch(r"cwcheckdraftv_[0-9a-f]{20}", draft_version_id):
            raise ValueError("模板草稿版本引用无效")
        if not re.fullmatch(r"[0-9a-f]{64}", draft_content_hash):
            raise ValueError("模板草稿内容校验值无效")
        if decision not in {"approved", "changes_requested"}:
            raise ValueError("模板审核决定无效")

        cleaned = {
            "reviewer": safe_excerpt(reviewer, 120).strip(),
            "reviewer_role": safe_excerpt(reviewer_role, 160).strip(),
            "reason": safe_excerpt(reason, 1000).strip(),
        }
        minimum_lengths = {"reviewer": 2, "reviewer_role": 2, "reason": 8}
        missing = [
            field
            for field, minimum in minimum_lengths.items()
            if len(cleaned[field]) < minimum
        ]
        if missing:
            raise ValueError("模板审核信息不完整：" + "、".join(missing))

        request_payload = {
            "draft_id": draft_id,
            "draft_version_id": draft_version_id,
            "draft_content_hash": draft_content_hash,
            "decision": decision,
            "reviewer": cleaned["reviewer"],
            "reviewer_role": cleaned["reviewer_role"],
            "reason": cleaned["reason"],
        }
        request_hash = hashlib.sha256(
            json_dump(request_payload).encode("utf-8")
        ).hexdigest()
        existing_review = self.database.one(
            """
            SELECT request_hash FROM checklist_template_review_decisions
            WHERE draft_id=?
            """,
            (draft_id,),
        )
        if existing_review:
            if existing_review["request_hash"] == request_hash:
                return self.checklist_template_draft(draft_id)
            raise ValueError("这份模板草稿已留下审核决定，不能覆盖")

        draft = self.database.one(
            """
            SELECT d.*,v.draft_version_id,v.version_no AS draft_version_no,
                   v.content_hash AS draft_version_content_hash
            FROM checklist_template_drafts d
            JOIN checklist_template_draft_versions v
              ON v.draft_id=d.draft_id AND v.version_no=d.current_version
            WHERE d.draft_id=?
            """,
            (draft_id,),
        )
        if not draft:
            raise KeyError("checklist_template_draft_not_found")
        if (
            draft["draft_version_id"] != draft_version_id
            or draft["draft_version_content_hash"] != draft_content_hash
        ):
            raise ValueError("模板草稿版本已变化，请刷新并重新核对")

        stored_items = json_load(draft["items_json"], [])
        if not isinstance(stored_items, list) or not stored_items:
            raise ValueError("模板草稿检查项不完整，不能记录审核")
        draft_kind = str(draft.get("draft_kind") or "source_selection")
        current_fingerprint = str(draft["source_content_fingerprint"])
        published_version_no = 1
        revision_template_id: str | None = None
        if draft_kind == "source_selection":
            current = self.checklist_asset_detail(
                str(draft["source_asset_id"]), client=client
            )
            if current["receipt"]["status"] != "success":
                raise ValueError("当前原件不可逐项读取，不能记录模板审核")
            if not current["summary"]["item_count_matches_expected"]:
                raise ValueError("原件检查项数量已变化，请先重新整理草稿")
            current_fingerprint = current["receipt"]["content_fingerprint"]
            if current_fingerprint != draft["source_content_fingerprint"]:
                raise ValueError("原件内容已变化，请刷新并重新整理草稿")
            current_by_id = {row["item_id"]: row for row in current["rows"]}
            current_selected = []
            for stored in stored_items:
                source_item_id = str(stored.get("source_item_id") or "")
                live = current_by_id.get(source_item_id)
                if not live:
                    raise ValueError("草稿检查项已不在当前原件中，请重新整理")
                current_selected.append(
                    {
                        "source_item_id": live["item_id"],
                        "source_position": live["position"],
                        "domain": live["domain"],
                        "module": live["module"],
                        "check_item": live["preparation_item"],
                    }
                )
            if current_selected != stored_items:
                raise ValueError("草稿检查项已与当前原件不一致，请重新整理")
        elif draft_kind == "retrospective_revision":
            revision_template_id = str(draft["revision_of_template_id"] or "")
            base = self._checklist_template_current_row(revision_template_id)
            if (
                not base
                or base["template_version_id"] != draft["base_template_version_id"]
                or base["content_hash"] != draft["base_template_content_hash"]
            ):
                raise ValueError("模板基线版本已变化，请刷新并重新整理修订草稿")
            applied_ids = json_load(draft["applied_suggestion_ids_json"], [])
            if not isinstance(applied_ids, list) or not applied_ids:
                raise ValueError("模板修订草稿未绑定已批准建议，请停止审核")
            placeholders = ",".join("?" for _ in applied_ids)
            suggestion_rows = self.database.query(
                f"""
                SELECT suggestion.*,review.decision
                FROM checklist_template_retrospective_suggestions suggestion
                JOIN checklist_template_retrospective_reviews review
                  ON review.suggestion_id=suggestion.suggestion_id
                WHERE suggestion.suggestion_id IN ({placeholders})
                ORDER BY suggestion.suggestion_id
                """,
                tuple(sorted(applied_ids)),
            )
            if len(suggestion_rows) != len(applied_ids) or any(
                row["decision"] != "approved"
                or row["template_id"] != revision_template_id
                or row["template_version_id"] != draft["base_template_version_id"]
                for row in suggestion_rows
            ):
                raise ValueError("模板修订草稿绑定的建议已失效，请停止审核")
            base_items = json_load(base["items_json"], [])
            if not isinstance(base_items, list):
                raise ValueError("模板基线检查项不完整，请停止审核")
            rebuilt_items = self._build_checklist_template_revision_items(
                base_items,
                suggestion_rows,
            )
            if rebuilt_items != stored_items:
                raise ValueError("模板修订草稿与已批准建议不一致，请停止审核")
            published_version_no = int(base["version_no"]) + 1
        else:
            raise ValueError("模板草稿类型无效，请停止审核")

        review_id = stable_id("cwcheckreview", draft_id, request_hash)
        template_id = (
            (
                revision_template_id
                if draft_kind == "retrospective_revision"
                else stable_id("cwchecktpl", draft_id, draft_content_hash)
            )
            if decision == "approved"
            else None
        )
        timestamp = now_iso()
        with self.database.transaction() as connection:
            concurrent = connection.execute(
                """
                SELECT request_hash FROM checklist_template_review_decisions
                WHERE draft_id=?
                """,
                (draft_id,),
            ).fetchone()
            if concurrent:
                if concurrent["request_hash"] != request_hash:
                    raise ValueError("这份模板草稿已留下审核决定，不能覆盖")
            else:
                if template_id and draft_kind == "source_selection":
                    connection.execute(
                        """
                        INSERT INTO checklist_templates(
                            template_id,origin_draft_id,created_at
                        ) VALUES(?,?,?)
                        """,
                        (template_id, draft_id, timestamp),
                    )
                connection.execute(
                    """
                    INSERT INTO checklist_template_review_decisions(
                        review_id,draft_id,draft_version_id,draft_version_no,
                        draft_content_hash,source_content_fingerprint,decision,
                        reviewer,reviewer_role,reason,request_hash,
                        published_template_id,created_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        review_id,
                        draft_id,
                        draft_version_id,
                        int(draft["draft_version_no"]),
                        draft_content_hash,
                        current_fingerprint,
                        decision,
                        cleaned["reviewer"],
                        cleaned["reviewer_role"],
                        cleaned["reason"],
                        request_hash,
                        template_id,
                        timestamp,
                    ),
                )
                if template_id:
                    template_version_id = stable_id(
                        "cwchecktplv",
                        template_id,
                        published_version_no,
                        draft_content_hash,
                    )
                    connection.execute(
                        """
                        INSERT INTO checklist_template_versions(
                            template_version_id,template_id,version_no,review_id,
                            origin_draft_id,origin_draft_version_id,
                            source_asset_id,source_asset_title,source_content_fingerprint,
                            title,purpose,intended_stage,scope_note,maintainer_role,
                            items_json,item_count,content_hash,status,published_by,
                            publisher_role,publication_reason,published_at
                        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                        """,
                        (
                            template_version_id,
                            template_id,
                            published_version_no,
                            review_id,
                            draft_id,
                            draft_version_id,
                            draft["source_asset_id"],
                            draft["source_asset_title"],
                            current_fingerprint,
                            draft["title"],
                            draft["purpose"],
                            draft["intended_stage"],
                            draft["scope_note"],
                            draft["maintainer_role"],
                            draft["items_json"],
                            int(draft["item_count"]),
                            draft_content_hash,
                            "published",
                            cleaned["reviewer"],
                            cleaned["reviewer_role"],
                            cleaned["reason"],
                            timestamp,
                        ),
                    )
                self.database.audit(
                    stable_id("cwaudit", "checklist_template_review_recorded", review_id),
                    "checklist_template_review_recorded",
                    cleaned["reviewer"],
                    "checklist_template_draft",
                    draft_id,
                    {"status": "draft", "review_status": "unreviewed"},
                    {
                        "status": "draft",
                        "review_status": decision,
                        "published_version_no": (
                            published_version_no if template_id else None
                        ),
                        "item_count": int(draft["item_count"]),
                    },
                    {
                        "draft_version_id": draft_version_id,
                        "draft_content_hash": draft_content_hash,
                        "source_content_fingerprint": current_fingerprint,
                        "published_template_id": template_id,
                        "draft_kind": draft_kind,
                        "base_template_version_id": draft.get(
                            "base_template_version_id"
                        ),
                        "reason_hash": hashlib.sha256(
                            cleaned["reason"].encode("utf-8")
                        ).hexdigest(),
                        "project_copy_created": False,
                        "execution_enabled": False,
                        "technical_signoff_completed": False,
                        "gate_approved": False,
                        "upstream_write": False,
                        "external_write": False,
                    },
                    connection=connection,
                )
        return self.checklist_template_draft(draft_id)

    def create_checklist_template_draft(
        self,
        asset_id: str,
        *,
        source_content_fingerprint: str,
        selected_item_ids: list[str],
        title: str,
        purpose: str,
        intended_stage: str,
        scope_note: str,
        maintainer_role: str,
        actor: str,
        reason: str,
        confirm_selected_items_reviewed: bool,
        acknowledge_draft_only: bool,
        client: Optional[LarkReadClient] = None,
    ) -> dict[str, Any]:
        if not confirm_selected_items_reviewed or not acknowledge_draft_only:
            raise ValueError("保存模板草稿前必须完成两项人工确认")
        if not re.fullmatch(r"[0-9a-f]{64}", source_content_fingerprint):
            raise ValueError("原件内容校验值无效，请刷新后重试")
        if not 1 <= len(selected_item_ids) <= 100:
            raise ValueError("请选择 1–100 个检查项")
        if any(
            not re.fullmatch(r"cwcheckitem_[0-9a-f]{20}", item_id)
            for item_id in selected_item_ids
        ):
            raise ValueError("检查项引用格式无效")
        if len(set(selected_item_ids)) != len(selected_item_ids):
            raise ValueError("选择的检查项不能重复")

        cleaned = {
            "title": safe_excerpt(title, 160).strip(),
            "purpose": safe_excerpt(purpose, 1200).strip(),
            "intended_stage": safe_excerpt(intended_stage, 80).strip(),
            "scope_note": safe_excerpt(scope_note, 1200).strip(),
            "maintainer_role": safe_excerpt(maintainer_role, 160).strip(),
            "actor": safe_excerpt(actor, 120).strip(),
            "reason": safe_excerpt(reason, 1000).strip(),
        }
        minimum_lengths = {
            "title": 4,
            "purpose": 8,
            "intended_stage": 2,
            "scope_note": 8,
            "maintainer_role": 2,
            "actor": 2,
            "reason": 4,
        }
        missing = [
            field
            for field, minimum in minimum_lengths.items()
            if len(cleaned[field]) < minimum
        ]
        if missing:
            raise ValueError("模板草稿信息不完整：" + "、".join(missing))

        request_payload = {
            "source_asset_id": asset_id,
            "source_content_fingerprint": source_content_fingerprint,
            "selected_item_ids": sorted(selected_item_ids),
            "title": cleaned["title"],
            "purpose": cleaned["purpose"],
            "intended_stage": cleaned["intended_stage"],
            "scope_note": cleaned["scope_note"],
            "maintainer_role": cleaned["maintainer_role"],
        }
        request_hash = hashlib.sha256(
            json_dump(request_payload).encode("utf-8")
        ).hexdigest()
        replay = self.database.one(
            "SELECT draft_id FROM checklist_template_drafts WHERE request_hash=?",
            (request_hash,),
        )
        if replay:
            return self.checklist_template_draft(str(replay["draft_id"]))

        current = self.checklist_asset_detail(asset_id, client=client)
        if current["receipt"]["status"] != "success":
            raise ValueError("当前原件不可逐项读取，不能整理模板草稿")
        if not current["summary"]["item_count_matches_expected"]:
            raise ValueError("原件检查项数量已变化，请先核对原件")
        current_fingerprint = current["receipt"]["content_fingerprint"]
        if source_content_fingerprint != current_fingerprint:
            raise ValueError("原件内容已变化，请刷新并重新核对所选检查项")

        selected = set(selected_item_ids)
        current_by_id = {row["item_id"]: row for row in current["rows"]}
        unknown = sorted(selected - current_by_id.keys())
        if unknown:
            raise ValueError("所选检查项已变化，请刷新并重新选择")
        items = [
            {
                "source_item_id": row["item_id"],
                "source_position": row["position"],
                "domain": row["domain"],
                "module": row["module"],
                "check_item": row["preparation_item"],
            }
            for row in current["rows"]
            if row["item_id"] in selected
        ]
        payload = {
            "source_asset_id": asset_id,
            "source_content_fingerprint": current_fingerprint,
            "title": cleaned["title"],
            "purpose": cleaned["purpose"],
            "intended_stage": cleaned["intended_stage"],
            "scope_note": cleaned["scope_note"],
            "maintainer_role": cleaned["maintainer_role"],
            "items": items,
        }
        content_hash = hashlib.sha256(json_dump(payload).encode("utf-8")).hexdigest()
        draft_id = stable_id("cwcheckdraft", asset_id, content_hash)
        source_asset_title = str(current["asset"]["title"])
        timestamp = now_iso()

        with self.database.transaction() as connection:
            existing = connection.execute(
                """
                SELECT draft_id FROM checklist_template_drafts
                WHERE source_asset_id=? AND content_hash=?
                """,
                (asset_id, content_hash),
            ).fetchone()
            if existing:
                draft_id = str(existing["draft_id"])
            else:
                items_json = json_dump(items)
                connection.execute(
                    """
                    INSERT INTO checklist_template_drafts(
                        draft_id,source_asset_id,source_asset_title,request_hash,
                        source_content_fingerprint,title,
                        purpose,intended_stage,scope_note,maintainer_role,items_json,
                        item_count,content_hash,status,created_by,reason,current_version,
                        created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        draft_id,
                        asset_id,
                        source_asset_title,
                        request_hash,
                        current_fingerprint,
                        cleaned["title"],
                        cleaned["purpose"],
                        cleaned["intended_stage"],
                        cleaned["scope_note"],
                        cleaned["maintainer_role"],
                        items_json,
                        len(items),
                        content_hash,
                        "draft",
                        cleaned["actor"],
                        cleaned["reason"],
                        1,
                        timestamp,
                        timestamp,
                    ),
                )
                version_id = stable_id("cwcheckdraftv", draft_id, 1, content_hash)
                connection.execute(
                    """
                    INSERT INTO checklist_template_draft_versions(
                        draft_version_id,draft_id,version_no,source_asset_id,source_asset_title,
                        source_content_fingerprint,title,purpose,intended_stage,
                        scope_note,maintainer_role,items_json,item_count,content_hash,
                        status,changed_by,reason,created_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        version_id,
                        draft_id,
                        1,
                        asset_id,
                        source_asset_title,
                        current_fingerprint,
                        cleaned["title"],
                        cleaned["purpose"],
                        cleaned["intended_stage"],
                        cleaned["scope_note"],
                        cleaned["maintainer_role"],
                        items_json,
                        len(items),
                        content_hash,
                        "draft",
                        cleaned["actor"],
                        cleaned["reason"],
                        timestamp,
                    ),
                )
                self.database.audit(
                    stable_id("cwaudit", "checklist_template_draft_created", draft_id),
                    "checklist_template_draft_created",
                    cleaned["actor"],
                    "checklist_template_draft",
                    draft_id,
                    {},
                    {
                        "status": "draft",
                        "version_no": 1,
                        "item_count": len(items),
                    },
                    {
                        "source_asset_id": asset_id,
                        "source_content_fingerprint": current_fingerprint,
                        "content_hash": content_hash,
                        "reason_hash": hashlib.sha256(
                            cleaned["reason"].encode("utf-8")
                        ).hexdigest(),
                        "historical_owner_copied": False,
                        "historical_execution_state_copied": False,
                        "attachment_copied": False,
                        "published": False,
                        "project_copy_created": False,
                        "execution_enabled": False,
                        "upstream_write": False,
                        "external_write": False,
                    },
                    connection=connection,
                )
        return self.checklist_template_draft(draft_id)

    def list_structured_sources(
        self,
        *,
        query: Optional[str] = None,
        source_archetype: Optional[str] = None,
        health_status: Optional[str] = None,
        source_id: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        conditions: list[str] = []
        parameters: list[Any] = []
        if source_id:
            conditions.append("r.source_id=?")
            parameters.append(source_id)
        if query:
            conditions.append(
                "(r.display_name LIKE ? OR r.source_key LIKE ? OR v.coverage_summary LIKE ?)"
            )
            value = f"%{query}%"
            parameters.extend((value, value, value))
        if source_archetype:
            conditions.append("r.source_archetype=?")
            parameters.append(source_archetype)
        if health_status:
            conditions.append("r.health_status=?")
            parameters.append(health_status)
        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        from_clause = """
            FROM structured_source_registry r
            JOIN structured_source_versions v
              ON v.source_id=r.source_id AND v.version_no=r.current_version
            LEFT JOIN structured_source_mapping_reviews mr
              ON mr.source_id=r.source_id
        """
        total = self.database.scalar(
            f"SELECT COUNT(*) {from_clause}{where}", parameters
        )
        rows = self.database.query(
            f"""
            SELECT r.source_id,r.source_key,r.display_name,r.source_archetype,r.source_kind,
                   r.source_url,r.access_mode,r.privacy_level,r.health_status,
                   r.coverage_status,r.field_snapshot_status,r.current_version,
                   r.latest_observed_at,r.latest_source_modified_at,r.created_at,r.updated_at,
                   v.version_id AS current_version_ref,
                   v.source_revision,v.schema_version,v.mapping_version,v.coverage_summary,
                   v.normalized_fields_json,v.original_field_map_json,
                   v.target_object_types_json,v.blocked_confirmations_json,
                   mr.status AS semantic_mapping_review_status,
                   mr.source_version_no AS semantic_mapping_source_version_no,
                   mr.schema_fingerprint AS semantic_mapping_schema_fingerprint,
                   mr.field_map_json AS semantic_field_map_json,
                   (
                       SELECT snapshot.schema_fingerprint
                       FROM structured_source_field_snapshots AS snapshot
                       WHERE snapshot.source_id=r.source_id
                         AND snapshot.source_version_no=r.current_version
                       ORDER BY snapshot.verified_at DESC,snapshot.created_at DESC,
                                snapshot.snapshot_id DESC
                       LIMIT 1
                   ) AS current_schema_fingerprint
            {from_clause}
            {where}
            ORDER BY CASE r.health_status
                       WHEN 'degraded' THEN 0 WHEN 'unavailable' THEN 1
                       WHEN 'partial' THEN 2 ELSE 3 END,
                     r.source_archetype,r.display_name
            LIMIT ? OFFSET ?
            """,
            (*parameters, limit, offset),
        )
        items = [decode_structured_source(row) for row in rows]
        summary = self.database.one(
            f"""
            SELECT SUM(CASE WHEN r.health_status='healthy' THEN 1 ELSE 0 END) AS healthy,
                   SUM(CASE WHEN r.health_status!='healthy' THEN 1 ELSE 0 END) AS attention,
                   SUM(CASE WHEN r.field_snapshot_status='api_verified' THEN 1 ELSE 0 END) AS api_verified,
                   SUM(CASE WHEN r.coverage_status='metadata_only' THEN 1 ELSE 0 END) AS metadata_only,
                   SUM(r.current_version) AS mapping_versions
            {from_clause}
            {where}
            """,
            parameters,
        ) or {}
        archetype_rows = self.database.query(
            f"""
            SELECT r.source_archetype,COUNT(*) AS item_count
            {from_clause}
            {where}
            GROUP BY r.source_archetype
            ORDER BY r.source_archetype
            """,
            parameters,
        )
        return {
            "items": items,
            "total": int(total or 0),
            "limit": limit,
            "offset": offset,
            "summary": {
                "healthy": int(summary.get("healthy") or 0),
                "attention": int(summary.get("attention") or 0),
                "api_verified": int(summary.get("api_verified") or 0),
                "metadata_only": int(summary.get("metadata_only") or 0),
                "mapping_versions": int(summary.get("mapping_versions") or 0),
                "archetypes": {
                    row["source_archetype"]: int(row["item_count"])
                    for row in archetype_rows
                },
            },
            "generated_at": now_iso(),
        }

    def _structured_source_manifest_state(
        self,
        source_id: str,
    ) -> tuple[dict[str, Any], list[dict[str, Any]], int]:
        detail = self.structured_source_detail(source_id)
        _, sources, source_index = self._manifest_source_for_locator(
            detail["source"]["source_key"],
            detail["versions"][0]["source_locator"],
            missing_message="当前结构化来源不在 owner-only 固定清单中",
            mismatch_message="结构化来源清单尚未登记到当前版本，请先运行唯一入口登记命令",
        )
        return detail, sources, source_index

    @staticmethod
    def _has_sheet_locator(source: dict[str, Any]) -> bool:
        locator = source.get("locator")
        if isinstance(locator, dict) and locator.get("sheet"):
            return True
        query = parse_qs(
            urlsplit(str(source.get("source_url") or "")).query,
            keep_blank_values=False,
        )
        return bool(query.get("sheet"))

    def structured_source_sheet_locator_candidates(
        self,
        source_id: str,
        *,
        client: Optional[LarkReadClient] = None,
    ) -> dict[str, Any]:
        """Enumerate ambiguous Sheet metadata without reading business cells."""

        detail, sources, source_index = self._structured_source_manifest_state(source_id)
        source = sources[source_index]
        if self._has_sheet_locator(source):
            raise ValueError("当前来源已经有稳定子表定位，无需重新选择")
        reader = client or self._lark_reader()
        live = reader.sheet_locator_candidates(source, source_id=source_id)
        return {
            "source_id": source_id,
            "source_version_no": int(detail["source"]["current_version"]),
            "selection_context_hash": live["selection_context_hash"],
            "items": [
                {
                    "candidate_ref": item["candidate_ref"],
                    "label": item["label"],
                    "position": item["position"],
                }
                for item in live["items"]
            ],
            "total": len(live["items"]),
            "generated_at": now_iso(),
            "boundary": {
                "live_metadata_read_only": True,
                "business_cells_read": False,
                "sheet_titles_persisted": False,
                "upstream_write": False,
                "external_write": False,
            },
        }

    def select_structured_source_sheet_locator(
        self,
        source_id: str,
        *,
        source_version_no: int,
        selection_context_hash: str,
        candidate_ref: str,
        actor: str,
        reason: str,
        confirm_original_workbook_reviewed: bool,
        acknowledge_locator_only: bool,
        client: Optional[LarkReadClient] = None,
    ) -> dict[str, Any]:
        """Persist one live-revalidated Sheet locator into the private manifest."""

        raw_actor = str(actor or "")
        raw_reason = str(reason or "")
        if redact(raw_actor) != raw_actor or redact(raw_reason) != raw_reason:
            raise ValueError("定位审核信息不得包含凭据形状")
        actor = safe_excerpt(raw_actor, 120)
        reason = safe_excerpt(raw_reason, 1000)
        if not 2 <= len(actor) <= 120:
            raise ValueError("定位审核人格式无效")
        if not 4 <= len(reason) <= 1000:
            raise ValueError("定位选择原因格式无效")
        if not re.fullmatch(r"[0-9a-f]{64}", selection_context_hash):
            raise ValueError("子表候选上下文格式无效")
        if not re.fullmatch(r"cwsheetloc_[0-9a-f]{20}", candidate_ref):
            raise ValueError("子表候选引用格式无效")
        if not confirm_original_workbook_reviewed or not acknowledge_locator_only:
            raise ValueError("必须确认已核对原始工作簿且本动作只保存定位")

        detail, sources, source_index = self._structured_source_manifest_state(source_id)
        source = sources[source_index]
        reader = client or self._lark_reader()
        live = reader.sheet_locator_candidates(source, source_id=source_id)
        selected = next(
            (item for item in live["items"] if item["candidate_ref"] == candidate_ref),
            None,
        )
        current_sheet = str(source.get("locator", {}).get("sheet") or "")
        if current_sheet:
            if selected and current_sheet == selected["sheet_id"]:
                return detail
            raise ValueError("当前来源已选择其他子表；本切片不允许覆盖既有定位")
        if int(detail["source"]["current_version"]) != int(source_version_no):
            raise ValueError("结构化来源版本已变化，请刷新后重新选择")
        if live["selection_context_hash"] != selection_context_hash or not selected:
            raise ValueError("子表候选已变化，请重新读取并核对")

        selected_source = dict(source)
        selected_source.update(
            {
                "locator": {
                    **source.get("locator", {}),
                    "sheet": selected["sheet_id"],
                },
                "observed_at": now_iso(),
                "source_revision": "unavailable",
                "schema_version": "screen-observed-v1",
                "mapping_version": "v1",
                "coverage_summary": (
                    "已由人工从当前工作簿元数据中选择稳定子表定位；尚未运行唯一入口字段核验，"
                    "未读取或保存业务单元格。"
                ),
                "original_field_map": {},
                "observed_field_schema": [],
                "health_status": "partial",
                "coverage_status": "metadata_only",
                "field_snapshot_status": "screen_observed",
                "verification": {},
            }
        )
        sources[source_index] = selected_source
        manifest_path = self.paths.private_root / "structured-sources.v1.json"
        write_manifest_atomic(manifest_path, sources)
        imported = import_manifest(self.database, manifest_path)
        updated = self.structured_source_detail(source_id)
        if imported["versioned"]:
            with self.database.transaction() as connection:
                self.database.audit(
                    stable_id(
                        "cwaudit",
                        "structured_source_sheet_locator_selected",
                        source_id,
                        updated["source"]["current_version"],
                    ),
                    "structured_source_sheet_locator_selected",
                    actor,
                    "structured_source",
                    source_id,
                    {
                        "source_version_no": source_version_no,
                        "locator_selected": False,
                    },
                    {
                        "source_version_no": updated["source"]["current_version"],
                        "locator_selected": True,
                        "candidate_ref": candidate_ref,
                        "selection_context_hash": selection_context_hash,
                    },
                    {
                        "reason": reason,
                        "business_cells_read": False,
                        "sheet_titles_persisted": False,
                        "upstream_write": False,
                        "external_write": False,
                    },
                    connection=connection,
                )
        return updated

    def structured_source_detail(self, source_id: str) -> dict[str, Any]:
        listing = self.list_structured_sources(source_id=source_id, limit=1)
        if not listing["items"]:
            raise KeyError("structured_source_not_found")
        versions = self.database.query(
            """
            SELECT * FROM structured_source_versions
            WHERE source_id=? ORDER BY version_no DESC
            """,
            (source_id,),
        )
        snapshots = self.database.query(
            """
            SELECT * FROM structured_source_field_snapshots
            WHERE source_id=?
            ORDER BY verified_at DESC,created_at DESC,snapshot_id DESC LIMIT 20
            """,
            (source_id,),
        )
        mapping_review_row = self.database.one(
            """
            SELECT review.*,version.reason
            FROM structured_source_mapping_reviews AS review
            JOIN structured_source_mapping_review_versions AS version
              ON version.source_id=review.source_id
             AND version.version_no=review.current_version
            WHERE review.source_id=?
            """,
            (source_id,),
        )
        mapping_versions = self.database.query(
            """
            SELECT version_id,source_id,version_no,source_version_no,
                   schema_fingerprint,status,field_map_json,changed_by,reason,created_at
            FROM structured_source_mapping_review_versions
            WHERE source_id=? ORDER BY version_no DESC
            """,
            (source_id,),
        )
        record_evidence_rows = self.database.query(
            """
            SELECT snapshot.*,
                   successor.snapshot_id AS superseded_by_snapshot_id
            FROM structured_source_record_evidence_snapshots AS snapshot
            LEFT JOIN structured_source_record_evidence_snapshots AS successor
              ON successor.supersedes_snapshot_id=snapshot.snapshot_id
            WHERE snapshot.source_id=?
            ORDER BY snapshot.created_at DESC,snapshot.snapshot_id DESC
            LIMIT 20
            """,
            (source_id,),
        )
        source = listing["items"][0]
        current_snapshot = next(
            (
                snapshot
                for snapshot in snapshots
                if int(snapshot["source_version_no"]) == int(source["current_version"])
            ),
            None,
        )
        observed_fields = (
            [
                field["name"]
                for field in json_load(current_snapshot["field_schema_json"], [])
                if isinstance(field, dict) and isinstance(field.get("name"), str)
            ]
            if current_snapshot
            else []
        )
        blockers: list[str] = []
        if source["field_snapshot_status"] != "api_verified":
            blockers.append("field_snapshot_not_api_verified")
        if not current_snapshot:
            blockers.append("current_schema_snapshot_missing")
        if not source["normalized_fields"]:
            blockers.append("normalized_fields_missing")
        mapping_review = (
            decode_structured_mapping_review(mapping_review_row)
            if mapping_review_row
            else None
        )
        mapping_status = source["semantic_mapping_status"]
        preview_fields = sorted(
            field
            for field, targets in (mapping_review or {}).get("field_map", {}).items()
            if targets and field in observed_fields
        )
        preview_blockers: list[str] = []
        if mapping_status != "confirmed":
            preview_blockers.append("semantic_mapping_not_confirmed")
        if not current_snapshot or current_snapshot["resolved_object_type"] != "bitable":
            preview_blockers.append("record_preview_requires_bitable")
        if source["health_status"] != "healthy":
            preview_blockers.append("structured_source_not_healthy")
        if not preview_fields:
            preview_blockers.append("confirmed_preview_fields_missing")
        return {
            "source": source,
            "versions": [decode_version(row) for row in versions],
            "field_snapshots": [
                decode_structured_source_snapshot(row) for row in snapshots
            ],
            "semantic_mapping_review": mapping_review,
            "semantic_mapping_versions": [
                decode_structured_mapping_review(row) for row in mapping_versions
            ],
            "semantic_mapping_gate": {
                "status": mapping_status,
                "editable": not blockers,
                "source_version_no": int(source["current_version"]),
                "schema_fingerprint": (
                    current_snapshot["schema_fingerprint"] if current_snapshot else ""
                ),
                "observed_fields": observed_fields,
                "normalized_fields": source["normalized_fields"],
                "blockers": blockers,
            },
            "semantic_mapping_boundary": {
                "upstream_write": False,
                "external_write": False,
                "business_values_persisted": False,
                "project_control_evidence_enabled": False,
            },
            "record_preview_gate": {
                "status": "ready" if not preview_blockers else "blocked",
                "available": not preview_blockers,
                "source_version_no": int(source["current_version"]),
                "schema_fingerprint": (
                    current_snapshot["schema_fingerprint"] if current_snapshot else ""
                ),
                "semantic_mapping_version": int(
                    (mapping_review or {}).get("current_version") or 0
                ),
                "available_fields": preview_fields,
                "max_fields": 8,
                "max_records": 20,
                "blockers": preview_blockers,
            },
            "record_preview_boundary": {
                "live_read_only": True,
                "upstream_write": False,
                "external_write": False,
                "business_values_persisted": False,
                "upstream_record_ids_exposed": False,
                "project_control_evidence_enabled": False,
            },
            "record_evidence_snapshots": [
                decode_structured_record_evidence(row)
                for row in record_evidence_rows
            ],
            "record_evidence_gate": {
                "status": "ready" if not preview_blockers else "blocked",
                "available": not preview_blockers,
                "source_version_no": int(source["current_version"]),
                "schema_fingerprint": (
                    current_snapshot["schema_fingerprint"] if current_snapshot else ""
                ),
                "semantic_mapping_version": int(
                    (mapping_review or {}).get("current_version") or 0
                ),
                "available_fields": preview_fields,
                "max_fields": 8,
                "max_records": 20,
                "blockers": preview_blockers,
            },
            "record_evidence_boundary": {
                "live_read_only": True,
                "upstream_write": False,
                "external_write": False,
                "minimal_value_persistence_enabled": True,
                "persisted_values_are_bounded_and_redacted": True,
                "upstream_record_ids_exposed": False,
                "complete_rows_persisted": False,
                "audit_contains_business_values": False,
                "project_control_evidence_enabled": False,
                "deletion_available": False,
                "correction_via_supersession": True,
            },
        }

    def structured_source_record_evidence_chain(
        self,
        source_id: str,
        record_ref: str,
        *,
        limit: int = 100,
    ) -> dict[str, Any]:
        if not re.fullmatch(r"cwrecord_[0-9a-f]{20}", record_ref):
            raise ValueError("记录引用格式无效")
        if not 1 <= int(limit) <= 100:
            raise ValueError("记录证据链回放上限必须是 1-100")
        if not self.database.one(
            "SELECT source_id FROM structured_source_registry WHERE source_id=?",
            (source_id,),
        ):
            raise KeyError("structured_source_not_found")
        rows = self.database.query(
            """
            SELECT snapshot.*,
                   successor.snapshot_id AS superseded_by_snapshot_id
            FROM structured_source_record_evidence_snapshots AS snapshot
            LEFT JOIN structured_source_record_evidence_snapshots AS successor
              ON successor.supersedes_snapshot_id=snapshot.snapshot_id
            WHERE snapshot.source_id=? AND snapshot.record_ref=?
            ORDER BY snapshot.created_at DESC,snapshot.snapshot_id DESC
            LIMIT ?
            """,
            (source_id, record_ref, int(limit)),
        )
        total = int(
            self.database.scalar(
                """
                SELECT COUNT(*) FROM structured_source_record_evidence_snapshots
                WHERE source_id=? AND record_ref=?
                """,
                (source_id, record_ref),
            )
            or 0
        )
        items = [decode_structured_record_evidence(row) for row in rows]
        current_row = self.database.one(
            """
            SELECT snapshot.*,successor.snapshot_id AS superseded_by_snapshot_id
            FROM structured_source_record_evidence_snapshots AS snapshot
            LEFT JOIN structured_source_record_evidence_snapshots AS successor
              ON successor.supersedes_snapshot_id=snapshot.snapshot_id
            WHERE snapshot.source_id=? AND snapshot.record_ref=?
              AND successor.snapshot_id IS NULL
            """,
            (source_id, record_ref),
        )
        if current_row and all(
            item["snapshot_id"] != current_row["snapshot_id"] for item in items
        ):
            items.insert(0, decode_structured_record_evidence(current_row))
        current = [item for item in items if item["is_current"]]
        if len(current) > 1:
            raise RuntimeError("structured_record_evidence_multiple_current_heads")
        return {
            "source_id": source_id,
            "record_ref": record_ref,
            "items": items,
            "current_snapshot_id": (
                current[0]["snapshot_id"] if current else None
            ),
            "total": total,
            "truncated": total > len(items),
        }

    def save_structured_source_semantic_mapping(
        self,
        source_id: str,
        *,
        source_version_no: int,
        schema_fingerprint: str,
        status: str,
        field_map: dict[str, list[str]],
        actor: str,
        reason: str,
        expected_version: Optional[int] = None,
        confirm_semantic_mapping: bool = False,
        acknowledge_business_values_unconfirmed: bool = False,
        reviewed_previous_source_version_no: Optional[int] = None,
        reviewed_previous_schema_fingerprint: Optional[str] = None,
    ) -> dict[str, Any]:
        if status not in STRUCTURED_MAPPING_REVIEW_STATUSES:
            raise ValueError("字段语义审核状态无效")
        actor_label, reason_label = clean_control_actor(actor, reason)
        if not isinstance(field_map, dict) or len(field_map) > 100:
            raise ValueError("字段语义映射必须是最多 100 项的对象")
        cleaned_map: dict[str, list[str]] = {}
        for source_field, raw_targets in field_map.items():
            if (
                not isinstance(source_field, str)
                or source_field != source_field.strip()
                or not 1 <= len(source_field) <= 160
                or not isinstance(raw_targets, list)
                or len(raw_targets) > 20
            ):
                raise ValueError("字段语义映射形状无效")
            targets: list[str] = []
            for target in raw_targets:
                if (
                    not isinstance(target, str)
                    or target != target.strip()
                    or not 1 <= len(target) <= 160
                ):
                    raise ValueError("字段语义映射值无效")
                if target not in targets:
                    targets.append(target)
            if targets:
                cleaned_map[source_field] = targets
        if status == "confirmed":
            if not cleaned_map:
                raise ValueError("确认字段语义前至少需要一项映射")
            if not confirm_semantic_mapping:
                raise ValueError("确认字段语义需要显式勾选已核对字段含义")
            if not acknowledge_business_values_unconfirmed:
                raise ValueError("确认字段语义需要承认业务值与业务状态仍未确认")

        timestamp = control_now_iso()
        with self.database.transaction() as connection:
            context_row = connection.execute(
                """
                SELECT r.source_id,r.current_version,r.field_snapshot_status,
                       v.normalized_fields_json,
                       snapshot.schema_fingerprint,snapshot.field_schema_json
                FROM structured_source_registry AS r
                JOIN structured_source_versions AS v
                  ON v.source_id=r.source_id AND v.version_no=r.current_version
                LEFT JOIN structured_source_field_snapshots AS snapshot
                  ON snapshot.snapshot_id=(
                      SELECT current_snapshot.snapshot_id
                      FROM structured_source_field_snapshots AS current_snapshot
                      WHERE current_snapshot.source_id=r.source_id
                        AND current_snapshot.source_version_no=r.current_version
                      ORDER BY current_snapshot.verified_at DESC,
                               current_snapshot.created_at DESC,
                               current_snapshot.snapshot_id DESC
                      LIMIT 1
                  )
                WHERE r.source_id=?
                """,
                (source_id,),
            ).fetchone()
            if not context_row:
                raise KeyError("structured_source_not_found")
            context = dict(context_row)
            if context["field_snapshot_status"] != "api_verified" or not context.get(
                "schema_fingerprint"
            ):
                raise ValueError("当前来源没有可审核的 API 字段快照")
            if (
                int(source_version_no) != int(context["current_version"])
                or schema_fingerprint != context["schema_fingerprint"]
            ):
                raise ValueError("字段合同已变化，请刷新并重新核对当前快照")
            observed_fields = {
                field["name"]
                for field in json_load(context["field_schema_json"], [])
                if isinstance(field, dict) and isinstance(field.get("name"), str)
            }
            normalized_fields = set(
                json_load(context["normalized_fields_json"], [])
            )
            if not normalized_fields:
                raise ValueError("当前来源没有可审核的标准字段族")
            if not set(cleaned_map).issubset(observed_fields):
                raise ValueError("映射包含当前字段快照中不存在的原字段")
            if any(
                target not in normalized_fields
                for targets in cleaned_map.values()
                for target in targets
            ):
                raise ValueError("映射包含当前来源合同未允许的标准字段")

            payload = {
                "source_version_no": int(source_version_no),
                "schema_fingerprint": schema_fingerprint,
                "status": status,
                "field_map": cleaned_map,
            }
            existing_row = connection.execute(
                "SELECT * FROM structured_source_mapping_reviews WHERE source_id=?",
                (source_id,),
            ).fetchone()
            existing = dict(existing_row) if existing_row else None
            no_change = False
            before_payload: dict[str, Any] = {}
            if existing:
                before_payload = {
                    "source_version_no": int(existing["source_version_no"]),
                    "schema_fingerprint": existing["schema_fingerprint"],
                    "status": existing["status"],
                    "field_map": json_load(existing["field_map_json"], {}),
                }
                if before_payload == payload:
                    no_change = True
                elif expected_version != int(existing["current_version"]):
                    raise ValueError("字段语义审核版本已变化，请刷新后再保存")
                else:
                    previous_binding = (
                        int(existing["source_version_no"]),
                        existing["schema_fingerprint"],
                    )
                    current_binding = (int(source_version_no), schema_fingerprint)
                    if previous_binding != current_binding:
                        if (
                            reviewed_previous_source_version_no
                            != previous_binding[0]
                            or reviewed_previous_schema_fingerprint
                            != previous_binding[1]
                        ):
                            raise ValueError(
                                "字段合同绑定已变化，请显式确认已重新核对旧映射"
                            )
                    elif (
                        reviewed_previous_source_version_no is not None
                        or reviewed_previous_schema_fingerprint is not None
                    ):
                        raise ValueError("当前字段合同未变化，无需提交旧绑定复核")
            elif (
                expected_version is not None
                or reviewed_previous_source_version_no is not None
                or reviewed_previous_schema_fingerprint is not None
            ):
                raise ValueError("尚无字段语义审核，不能提交历史版本或旧绑定复核")

            if not no_change:
                version_no = int(existing["current_version"]) + 1 if existing else 1
                created_at = existing["created_at"] if existing else timestamp
                field_map_json = json_dump(cleaned_map)
                connection.execute(
                    """
                    INSERT INTO structured_source_mapping_reviews(
                        source_id,source_version_no,schema_fingerprint,status,
                        field_map_json,reviewer,current_version,created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(source_id) DO UPDATE SET
                        source_version_no=excluded.source_version_no,
                        schema_fingerprint=excluded.schema_fingerprint,
                        status=excluded.status,
                        field_map_json=excluded.field_map_json,
                        reviewer=excluded.reviewer,
                        current_version=excluded.current_version,
                        updated_at=excluded.updated_at
                    """,
                    (
                        source_id,
                        source_version_no,
                        schema_fingerprint,
                        status,
                        field_map_json,
                        actor_label,
                        version_no,
                        created_at,
                        timestamp,
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO structured_source_mapping_review_versions(
                        version_id,source_id,version_no,source_version_no,
                        schema_fingerprint,status,field_map_json,changed_by,reason,created_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        stable_id(
                            "cwstructmapv", source_id, version_no, json_dump(payload)
                        ),
                        source_id,
                        version_no,
                        source_version_no,
                        schema_fingerprint,
                        status,
                        field_map_json,
                        actor_label,
                        reason_label,
                        timestamp,
                    ),
                )
                self.database.audit(
                    stable_id(
                        "cwaudit", "structured_source_semantic_mapping", source_id, version_no
                    ),
                    "structured_source_semantic_mapping_saved",
                    actor_label,
                    "structured_source_semantic_mapping",
                    source_id,
                    {
                        "status": before_payload.get("status", "not_started"),
                        "source_version_no": before_payload.get("source_version_no", 0),
                        "mapping_count": len(before_payload.get("field_map", {})),
                    },
                    {
                        "status": status,
                        "source_version_no": source_version_no,
                        "mapping_count": len(cleaned_map),
                    },
                    {
                        "reason": reason_label,
                        "schema_fingerprint": schema_fingerprint,
                        "schema_rebound": bool(
                            existing
                            and (
                                int(existing["source_version_no"]),
                                existing["schema_fingerprint"],
                            )
                            != (int(source_version_no), schema_fingerprint)
                        ),
                        "upstream_write": False,
                        "external_write": False,
                        "business_values_persisted": False,
                        "project_control_evidence_enabled": False,
                    },
                    connection=connection,
                )
        return self.structured_source_detail(source_id)

    def _read_structured_source_records(
        self,
        source_id: str,
        *,
        source_version_no: int,
        schema_fingerprint: str,
        semantic_mapping_version: int,
        fields: list[str],
        limit: int,
        client: Optional[Any] = None,
    ) -> dict[str, Any]:
        if not isinstance(fields, list) or not 1 <= len(fields) <= 8:
            raise ValueError("即时记录预览必须选择 1-8 个已确认字段")
        cleaned_fields: list[str] = []
        for field in fields:
            cleaned = safe_excerpt(field, 160)
            if not isinstance(field, str) or cleaned != field or field in cleaned_fields:
                raise ValueError("即时记录预览字段无效或重复")
            cleaned_fields.append(field)
        if not 1 <= int(limit) <= 20:
            raise ValueError("即时记录预览单次只允许 1-20 条")

        context = self.database.one(
            """
            SELECT r.source_id,r.source_kind,r.source_url,r.health_status,
                   r.field_snapshot_status,r.current_version,
                   snapshot.resolved_object_type,snapshot.schema_fingerprint,
                   review.status AS review_status,
                   review.source_version_no AS review_source_version_no,
                   review.schema_fingerprint AS review_schema_fingerprint,
                   review.field_map_json,review.current_version AS review_version
            FROM structured_source_registry AS r
            JOIN structured_source_mapping_reviews AS review
              ON review.source_id=r.source_id
            LEFT JOIN structured_source_field_snapshots AS snapshot
              ON snapshot.snapshot_id=(
                  SELECT current_snapshot.snapshot_id
                  FROM structured_source_field_snapshots AS current_snapshot
                  WHERE current_snapshot.source_id=r.source_id
                    AND current_snapshot.source_version_no=r.current_version
                  ORDER BY current_snapshot.verified_at DESC,
                           current_snapshot.created_at DESC,
                           current_snapshot.snapshot_id DESC
                  LIMIT 1
              )
            WHERE r.source_id=?
            """,
            (source_id,),
        )
        if not context:
            raise KeyError("structured_source_not_found")
        if (
            context["health_status"] != "healthy"
            or context["field_snapshot_status"] != "api_verified"
            or context["resolved_object_type"] != "bitable"
        ):
            raise ValueError("当前来源不满足即时记录预览的健康与对象类型门")
        if context["review_status"] != "confirmed":
            raise ValueError("字段语义尚未确认，不能读取业务记录预览")
        if (
            int(source_version_no) != int(context["current_version"])
            or int(source_version_no) != int(context["review_source_version_no"])
            or schema_fingerprint != context["schema_fingerprint"]
            or schema_fingerprint != context["review_schema_fingerprint"]
            or int(semantic_mapping_version) != int(context["review_version"])
        ):
            raise ValueError("来源、字段快照或语义审核版本已变化，请刷新后重试")
        field_map = json_load(context["field_map_json"], {})
        if any(not field_map.get(field) for field in cleaned_fields):
            raise ValueError("即时记录预览只能读取已确认语义映射的字段")

        reader = client or self._lark_reader()
        raw = reader.preview_records(
            {
                "source_id": source_id,
                "source_kind": context["source_kind"],
                "source_url": context["source_url"],
            },
            field_names=cleaned_fields,
            limit=int(limit),
            expected_schema_fingerprint=schema_fingerprint,
        )
        raw_records = raw.get("records") if isinstance(raw, dict) else None
        if (
            not isinstance(raw, dict)
            or raw.get("fields") != cleaned_fields
            or not isinstance(raw_records, list)
            or len(raw_records) > int(limit)
        ):
            raise LarkReadError("structured_source_preview_contract_invalid")
        records: list[dict[str, Any]] = []
        hidden_values = 0
        truncated_values = 0
        for raw_record in raw_records:
            if not isinstance(raw_record, dict):
                raise LarkReadError("structured_source_preview_row_invalid")
            record_id = raw_record.get("record_id")
            values = raw_record.get("values")
            if (
                not isinstance(record_id, str)
                or not record_id
                or not isinstance(values, list)
                or len(values) != len(cleaned_fields)
            ):
                raise LarkReadError("structured_source_preview_row_invalid")
            cells: list[dict[str, Any]] = []
            for field, value in zip(cleaned_fields, values):
                display, state = safe_preview_value(value)
                hidden_values += int(state == "hidden")
                truncated_values += int(state == "truncated")
                cells.append(
                    {
                        "source_field": field,
                        "normalized_fields": list(field_map[field]),
                        "display_value": display,
                        "value_state": state,
                    }
                )
            record_ref = stable_id(
                "cwrecord",
                source_id,
                source_version_no,
                schema_fingerprint,
                record_id,
            )
            records.append(
                {
                    "record_ref": record_ref,
                    "preview_content_hash": record_preview_content_hash(
                        source_id=source_id,
                        source_version_no=source_version_no,
                        schema_fingerprint=schema_fingerprint,
                        semantic_mapping_version=semantic_mapping_version,
                        record_ref=record_ref,
                        cells=cells,
                    ),
                    "cells": cells,
                }
            )
        return {
            "fields": cleaned_fields,
            "records": records,
            "has_more": bool(raw.get("has_more")),
            "hidden_value_count": hidden_values,
            "truncated_value_count": truncated_values,
        }

    def preview_structured_source_records(
        self,
        source_id: str,
        *,
        source_version_no: int,
        schema_fingerprint: str,
        semantic_mapping_version: int,
        fields: list[str],
        limit: int,
        actor: str,
        reason: str,
        confirm_live_read: bool = False,
        acknowledge_values_ephemeral: bool = False,
        client: Optional[Any] = None,
    ) -> dict[str, Any]:
        actor_label, reason_code = clean_record_audit_input(
            actor,
            reason,
            allowed_reasons=RECORD_PREVIEW_REASON_CODES,
        )
        if not confirm_live_read or not acknowledge_values_ephemeral:
            raise ValueError("即时记录预览需要显式确认只读访问与业务值不持久化边界")

        timestamp = control_now_iso()
        audit_id = stable_id(
            "cwaudit", "structured_source_record_preview", source_id, timestamp
        )
        try:
            result = self._read_structured_source_records(
                source_id,
                source_version_no=source_version_no,
                schema_fingerprint=schema_fingerprint,
                semantic_mapping_version=semantic_mapping_version,
                fields=fields,
                limit=limit,
                client=client,
            )
        except LarkReadError as error:
            self.database.audit(
                audit_id,
                "structured_source_record_preview_failed",
                actor_label,
                "structured_source_record_preview",
                source_id,
                {"status": "requested"},
                {"status": "failed"},
                {
                    "reason_code": reason_code,
                    "error_code": error.code,
                    "requested_field_count": len(fields),
                    "requested_record_limit": int(limit),
                    "upstream_read": True,
                    "upstream_write": False,
                    "external_write": False,
                    "business_values_persisted": False,
                    "upstream_record_ids_exposed": False,
                },
            )
            raise

        receipt = {
            "status": "success",
            "record_count": len(result["records"]),
            "field_count": len(result["fields"]),
            "hidden_value_count": result["hidden_value_count"],
            "truncated_value_count": result["truncated_value_count"],
            "observed_at": timestamp,
        }
        self.database.audit(
            audit_id,
            "structured_source_record_preview_completed",
            actor_label,
            "structured_source_record_preview",
            source_id,
            {"status": "requested"},
            receipt,
            {
                "reason_code": reason_code,
                "source_version_no": int(source_version_no),
                "semantic_mapping_version": int(semantic_mapping_version),
                "requested_field_count": len(result["fields"]),
                "requested_record_limit": int(limit),
                "upstream_read": True,
                "upstream_write": False,
                "external_write": False,
                "business_values_persisted": False,
                "upstream_record_ids_exposed": False,
                "project_control_evidence_enabled": False,
            },
        )
        return {
            "source_id": source_id,
            "source_version_no": int(source_version_no),
            "schema_fingerprint": schema_fingerprint,
            "semantic_mapping_version": int(semantic_mapping_version),
            "fields": result["fields"],
            "records": result["records"],
            "has_more": result["has_more"],
            "receipt": receipt,
            "boundary": {
                "live_read_only": True,
                "upstream_write": False,
                "external_write": False,
                "business_values_persisted": False,
                "upstream_record_ids_exposed": False,
                "project_control_evidence_enabled": False,
            },
        }

    def capture_structured_source_record_evidence(
        self,
        source_id: str,
        *,
        source_version_no: int,
        schema_fingerprint: str,
        semantic_mapping_version: int,
        fields: list[str],
        preview_limit: int,
        record_ref: str,
        preview_content_hash: str,
        evidence_status: str,
        actor: str,
        reason: str,
        confirm_live_read: bool = False,
        acknowledge_unselected_values_ephemeral: bool = False,
        confirm_minimal_snapshot_retention: bool = False,
        acknowledge_not_control_evidence: bool = False,
        confirm_object_scope: bool = False,
        supersedes_snapshot_id: Optional[str] = None,
        confirm_supersession: bool = False,
        client: Optional[Any] = None,
    ) -> dict[str, Any]:
        actor_label, reason_code = clean_record_audit_input(
            actor,
            reason,
            allowed_reasons=RECORD_CAPTURE_REASON_CODES,
        )
        if evidence_status not in {"candidate", "confirmed"}:
            raise ValueError("记录证据快照状态无效")
        if not re.fullmatch(r"cwrecord_[0-9a-f]{20}", record_ref):
            raise ValueError("记录引用格式无效")
        if not re.fullmatch(r"[0-9a-f]{64}", preview_content_hash):
            raise ValueError("预览内容哈希格式无效")
        if not (
            confirm_live_read
            and acknowledge_unselected_values_ephemeral
            and confirm_minimal_snapshot_retention
            and acknowledge_not_control_evidence
        ):
            raise ValueError("保存记录证据快照需要确认只读、最小留存和非放行边界")
        if (evidence_status == "confirmed") != bool(confirm_object_scope):
            raise ValueError("confirmed 记录证据需要单独确认对象范围")
        if bool(supersedes_snapshot_id) != bool(confirm_supersession):
            raise ValueError("更正既有快照需要同时提交上一快照和显式确认")
        if supersedes_snapshot_id and not re.fullmatch(
            r"cwrowsnap_[0-9a-f]{20}", supersedes_snapshot_id
        ):
            raise ValueError("上一记录证据快照 ID 格式无效")
        expected_reason = (
            "correct_minimum_record_evidence"
            if supersedes_snapshot_id
            else "capture_minimum_record_evidence"
        )
        if reason_code != expected_reason:
            raise ValueError("记录证据原因代码与新建/更正动作不匹配")

        snapshot_id = stable_id(
            "cwrowsnap",
            source_id,
            source_version_no,
            schema_fingerprint,
            semantic_mapping_version,
            record_ref,
            evidence_status,
            preview_content_hash,
            actor_label,
            reason_code,
            supersedes_snapshot_id or "",
        )
        existing = self.database.one(
            """
            SELECT snapshot_id FROM structured_source_record_evidence_snapshots
            WHERE snapshot_id=?
            """,
            (snapshot_id,),
        )
        if existing:
            return self.structured_source_detail(source_id)

        timestamp = control_now_iso()
        failure_audit_id = stable_id(
            "cwaudit", "structured_record_evidence_capture_failed", snapshot_id
        )
        upstream_read_attempted = False
        try:
            current_head = self.database.one(
                """
                SELECT snapshot.snapshot_id
                FROM structured_source_record_evidence_snapshots AS snapshot
                LEFT JOIN structured_source_record_evidence_snapshots AS successor
                  ON successor.supersedes_snapshot_id=snapshot.snapshot_id
                WHERE snapshot.source_id=? AND snapshot.record_ref=?
                  AND successor.snapshot_id IS NULL
                """,
                (source_id, record_ref),
            )
            if current_head and not supersedes_snapshot_id:
                raise ValueError("该记录已有当前快照，必须显式选择当前版本进行更正")
            if supersedes_snapshot_id and (
                not current_head
                or current_head["snapshot_id"] != supersedes_snapshot_id
            ):
                raise ValueError("所选上一快照不是该记录的当前版本")

            # The browser supplies only the preview-bound hash. Re-read the bounded
            # window without creating a second preview audit, then reject any drift.
            upstream_read_attempted = True
            preview = self._read_structured_source_records(
                source_id,
                source_version_no=source_version_no,
                schema_fingerprint=schema_fingerprint,
                semantic_mapping_version=semantic_mapping_version,
                fields=fields,
                limit=preview_limit,
                client=client,
            )
            target = next(
                (
                    item
                    for item in preview["records"]
                    if item.get("record_ref") == record_ref
                ),
                None,
            )
            if not target:
                raise ValueError("目标记录已不在当前受限读取窗口，请重新预览后选择")
            if target["preview_content_hash"] != preview_content_hash:
                raise ValueError("预览后的记录内容已变化，请重新预览并再次确认")
            cells = canonical_record_cells(target["cells"])
            content_hash = hashlib.sha256(json_dump(cells).encode("utf-8")).hexdigest()

            with self.database.transaction() as connection:
                binding = connection.execute(
                """
                SELECT registry.current_version,registry.health_status,
                       registry.field_snapshot_status,
                       snapshot.resolved_object_type,snapshot.schema_fingerprint,
                       review.status AS review_status,
                       review.source_version_no AS review_source_version_no,
                       review.schema_fingerprint AS review_schema_fingerprint,
                       review.current_version AS review_version
                FROM structured_source_registry AS registry
                JOIN structured_source_mapping_reviews AS review
                  ON review.source_id=registry.source_id
                LEFT JOIN structured_source_field_snapshots AS snapshot
                  ON snapshot.snapshot_id=(
                      SELECT current_snapshot.snapshot_id
                      FROM structured_source_field_snapshots AS current_snapshot
                      WHERE current_snapshot.source_id=registry.source_id
                        AND current_snapshot.source_version_no=registry.current_version
                      ORDER BY current_snapshot.verified_at DESC,
                               current_snapshot.created_at DESC,
                               current_snapshot.snapshot_id DESC
                      LIMIT 1
                  )
                WHERE registry.source_id=?
                """,
                (source_id,),
                ).fetchone()
                if not binding:
                    raise KeyError("structured_source_not_found")
                if (
                    binding["health_status"] != "healthy"
                    or binding["field_snapshot_status"] != "api_verified"
                    or binding["resolved_object_type"] != "bitable"
                    or binding["review_status"] != "confirmed"
                    or int(binding["current_version"]) != int(source_version_no)
                    or int(binding["review_source_version_no"]) != int(source_version_no)
                    or binding["schema_fingerprint"] != schema_fingerprint
                    or binding["review_schema_fingerprint"] != schema_fingerprint
                    or int(binding["review_version"]) != int(semantic_mapping_version)
                ):
                    raise ValueError("来源、字段快照或语义审核已变化，请刷新后重新预览")

                existing = connection.execute(
                    """
                    SELECT snapshot_id FROM structured_source_record_evidence_snapshots
                    WHERE snapshot_id=?
                    """,
                    (snapshot_id,),
                ).fetchone()
                if existing:
                    raise ValueError("structured_record_evidence_retry")

                head_rows = connection.execute(
                    """
                    SELECT snapshot.snapshot_id,snapshot.evidence_status,
                           snapshot.content_hash
                    FROM structured_source_record_evidence_snapshots AS snapshot
                    LEFT JOIN structured_source_record_evidence_snapshots AS successor
                      ON successor.supersedes_snapshot_id=snapshot.snapshot_id
                    WHERE snapshot.source_id=? AND snapshot.record_ref=?
                      AND successor.snapshot_id IS NULL
                    """,
                    (source_id, record_ref),
                ).fetchall()
                if len(head_rows) > 1:
                    raise RuntimeError("structured_record_evidence_multiple_current_heads")
                current_head = head_rows[0] if head_rows else None
                if current_head and not supersedes_snapshot_id:
                    raise ValueError("该记录已有当前快照，必须显式选择当前版本进行更正")
                if supersedes_snapshot_id:
                    if (
                        not current_head
                        or current_head["snapshot_id"] != supersedes_snapshot_id
                    ):
                        raise ValueError("所选上一快照不是该记录的当前版本")
                    if (
                        current_head["evidence_status"] == evidence_status
                        and current_head["content_hash"] == content_hash
                    ):
                        raise ValueError("当前值与确认状态未变化，不需要创建更正快照")

                connection.execute(
                    """
                    INSERT INTO structured_source_record_evidence_snapshots(
                        snapshot_id,source_id,source_version_no,schema_fingerprint,
                        semantic_mapping_version,record_ref,evidence_status,cells_json,
                        content_hash,supersedes_snapshot_id,captured_by,reason,created_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        snapshot_id,
                        source_id,
                        int(source_version_no),
                        schema_fingerprint,
                        int(semantic_mapping_version),
                        record_ref,
                        evidence_status,
                        json_dump(cells),
                        content_hash,
                        supersedes_snapshot_id,
                        actor_label,
                        reason_code,
                        timestamp,
                    ),
                )
                self.database.audit(
                    stable_id("cwaudit", "structured_record_evidence", snapshot_id),
                    "structured_source_record_evidence_captured",
                    actor_label,
                    "structured_source_record_evidence",
                    snapshot_id,
                    {
                        "status": "superseded"
                        if supersedes_snapshot_id
                        else "not_created"
                    },
                    {
                        "status": evidence_status,
                        "content_hash": content_hash,
                        "field_count": len(cells),
                    },
                    {
                        "reason_code": reason_code,
                        "source_id": source_id,
                        "source_version_no": int(source_version_no),
                        "semantic_mapping_version": int(semantic_mapping_version),
                        "record_ref": record_ref,
                        "supersedes_snapshot_id": supersedes_snapshot_id,
                        "upstream_read": True,
                        "upstream_write": False,
                        "external_write": False,
                        "business_values_persisted": True,
                        "persisted_values_are_bounded_and_redacted": True,
                        "upstream_record_ids_exposed": False,
                        "audit_contains_business_values": False,
                        "project_control_evidence_enabled": False,
                    },
                    connection=connection,
                )
        except (KeyError, ValueError, LarkReadError) as error:
            if self.database.one(
                """
                SELECT snapshot_id FROM structured_source_record_evidence_snapshots
                WHERE snapshot_id=?
                """,
                (snapshot_id,),
            ):
                return self.structured_source_detail(source_id)
            self.database.audit(
                failure_audit_id,
                "structured_source_record_evidence_capture_failed",
                actor_label,
                "structured_source_record_evidence",
                snapshot_id,
                {"status": "requested"},
                {"status": "failed"},
                {
                    "reason_code": reason_code,
                    "error_code": (
                        error.code
                        if isinstance(error, LarkReadError)
                        else "capture_contract_rejected"
                    ),
                    "source_id": source_id,
                    "source_version_no": int(source_version_no),
                    "semantic_mapping_version": int(semantic_mapping_version),
                    "record_ref": record_ref,
                    "requested_field_count": len(fields),
                    "requested_record_limit": int(preview_limit),
                    "upstream_read": upstream_read_attempted,
                    "upstream_write": False,
                    "external_write": False,
                    "business_values_persisted": False,
                    "audit_contains_business_values": False,
                    "project_control_evidence_enabled": False,
                },
            )
            raise
        return self.structured_source_detail(source_id)

    def candidate_detail(self, candidate_id: str) -> dict[str, Any]:
        candidate = self.database.one(
            "SELECT * FROM source_candidates WHERE candidate_id=?", (candidate_id,)
        )
        if not candidate:
            raise KeyError("source_candidate_not_found")
        evidence = self.database.query(
            """
            SELECT e.evidence_id,e.excerpt,e.created_at,s.source_system,s.source_type,
                   s.title,s.modified_at,e.locator_json
            FROM candidate_evidence ce
            JOIN evidence_refs e ON e.evidence_id=ce.evidence_id
            JOIN source_refs s ON s.source_ref_id=e.source_ref_id
            WHERE ce.candidate_id=? ORDER BY e.created_at DESC LIMIT 50
            """,
            (candidate_id,),
        )
        safe_evidence = []
        for item in evidence:
            safe_evidence.append(
                {
                    "evidence_id": item["evidence_id"],
                    "source_system": item["source_system"],
                    "source_type": item["source_type"],
                    "title": item["title"],
                    "modified_at": item["modified_at"],
                    "excerpt": item["excerpt"],
                    "locator": json_load(item["locator_json"], {}),
                }
            )
        result = decode_fields(candidate)
        result["evidence"] = safe_evidence
        return result

    def accept_candidate(
        self,
        candidate_id: str,
        *,
        actor: str,
        reason: str,
        status: str = "active_test",
    ) -> dict[str, Any]:
        candidate = self.candidate_detail(candidate_id)
        if candidate["official_status"] not in {"official", "institutional"}:
            raise ValueError("二手来源不能直接进入 active_test；请先回溯官方页面")
        if status not in {"active_test", "active"}:
            raise ValueError("来源状态必须是 active_test 或 active")
        source_id = stable_id("cwsource", candidate["domain"])
        timestamp = now_iso()
        source_type = (
            "regulator" if candidate["official_status"] == "official" else "certification_body"
        )
        payload = {
            "source_id": source_id,
            "candidate_id": candidate_id,
            "name": candidate["source_name"],
            "short_name": candidate["source_name"],
            "source_type": source_type,
            "official_domain": candidate["domain"],
            "official_status": candidate["official_status"],
            "country": candidate["country_or_region"],
            "professional_domain": "safety_emc",
            "owner": "",
            "status": status,
        }
        with self.database.transaction() as connection:
            connection.execute(
                """
                INSERT INTO source_entities(
                    source_id,candidate_id,name,short_name,source_type,country,official_domain,
                    official_status,status,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(source_id) DO UPDATE SET
                    source_type=excluded.source_type,status=excluded.status,updated_at=excluded.updated_at
                """,
                (
                    source_id,
                    candidate_id,
                    candidate["source_name"],
                    candidate["source_name"],
                    source_type,
                    candidate["country_or_region"],
                    candidate["domain"],
                    candidate["official_status"],
                    status,
                    timestamp,
                    timestamp,
                ),
            )
            connection.execute(
                "UPDATE source_candidates SET approval_state=? WHERE candidate_id=?",
                (status, candidate_id),
            )
            connection.execute(
                """
                INSERT OR IGNORE INTO source_entity_versions(
                    version_id,source_id,version_no,payload_json,changed_by,reason,created_at
                ) VALUES(?,?,?,?,?,?,?)
                """,
                (
                    stable_id("cwsourcev", source_id, 1),
                    source_id,
                    1,
                    json_dump(payload),
                    safe_excerpt(actor, 120),
                    safe_excerpt(reason, 500),
                    timestamp,
                ),
            )
            self.database.audit(
                stable_id("cwaudit", "candidate_accept", candidate_id, timestamp),
                "candidate_accept",
                safe_excerpt(actor, 120),
                "source_candidate",
                candidate_id,
                {"approval_state": "candidate"},
                {"approval_state": status, "source_id": source_id},
                {"reason": safe_excerpt(reason, 500)},
                connection=connection,
            )
        return self.source_detail(source_id)

    def ignore_candidate(self, candidate_id: str, actor: str, reason: str) -> dict[str, Any]:
        before = self.candidate_detail(candidate_id)
        timestamp = now_iso()
        with self.database.transaction() as connection:
            connection.execute(
                "UPDATE source_candidates SET approval_state='disabled' WHERE candidate_id=?",
                (candidate_id,),
            )
            self.database.audit(
                stable_id("cwaudit", "candidate_ignore", candidate_id, timestamp),
                "candidate_ignore",
                safe_excerpt(actor, 120),
                "source_candidate",
                candidate_id,
                {"approval_state": before["approval_state"]},
                {"approval_state": "disabled"},
                {"reason": safe_excerpt(reason, 500)},
                connection=connection,
            )
        return self.candidate_detail(candidate_id)

    def list_sources(self) -> dict[str, Any]:
        rows = self.database.query(
            """
            SELECT s.*,
                   (SELECT COUNT(*) FROM monitor_targets t
                    WHERE t.source_id=s.source_id) AS target_count,
                   (SELECT COUNT(*) FROM monitor_targets t
                    WHERE t.source_id=s.source_id
                      AND s.status IN ('active_test','active')
                      AND t.status IN ('active_test','active')) AS active_targets,
                   (SELECT MAX(fr.completed_at)
                    FROM monitor_targets t
                    JOIN fetch_runs fr ON fr.target_id=t.target_id AND fr.status='success'
                    WHERE t.source_id=s.source_id) AS last_fetch_at,
                   COALESCE((
                       SELECT MAX(sv.version_no) FROM source_entity_versions sv
                       WHERE sv.source_id=s.source_id
                   ),0) AS current_version
            FROM source_entities s
            ORDER BY s.updated_at DESC
            """
        )
        return {"items": rows, "total": len(rows), "generated_at": now_iso()}

    def source_detail(self, source_id: str) -> dict[str, Any]:
        source = self.database.one("SELECT * FROM source_entities WHERE source_id=?", (source_id,))
        if not source:
            raise KeyError("source_not_found")
        targets = [decode_fields(row) for row in self.database.query(
            "SELECT * FROM monitor_targets WHERE source_id=? ORDER BY updated_at DESC", (source_id,)
        )]
        result = dict(source)
        result["targets"] = targets
        result["current_version"] = int(
            self.database.scalar(
                "SELECT COALESCE(MAX(version_no),0) FROM source_entity_versions WHERE source_id=?",
                (source_id,),
            )
            or 0
        )
        return result

    def update_source(
        self,
        source_id: str,
        *,
        changes: dict[str, Any],
        actor: str,
        reason: str,
    ) -> dict[str, Any]:
        before = self.source_detail(source_id)
        allowed = {
            "name",
            "short_name",
            "country",
            "official_domain",
            "official_status",
            "professional_domain",
            "owner",
        }
        unknown = set(changes) - allowed
        if unknown:
            raise ValueError(f"不支持的来源字段：{', '.join(sorted(unknown))}")
        after = version_payload(before, SOURCE_VERSION_FIELDS)
        for field, raw_value in changes.items():
            value = safe_excerpt(raw_value, 200 if field != "name" else 300)
            if field == "name" and not 2 <= len(value) <= 300:
                raise ValueError("来源名称长度不符合要求")
            if field == "official_status" and value not in {"official", "institutional"}:
                raise ValueError("正式来源只能标记为 official 或 institutional")
            if field == "official_domain":
                parsed = urlsplit(canonical_https_url(f"https://{value.rstrip('.')}/"))
                value = parsed.hostname or ""
                for target in before["targets"]:
                    host = urlsplit(target["canonical_url"]).hostname or ""
                    if not host_matches(host, value):
                        raise ValueError("新官方域名与现有监控目标不兼容，请先调整目标 URL")
            after[field] = value
        if not changes or all(after.get(field) == before.get(field) for field in changes):
            raise ValueError("没有产生配置变化")

        timestamp = now_iso()
        with self.database.transaction() as connection:
            current = int(
                connection.execute(
                    "SELECT COALESCE(MAX(version_no),0) FROM source_entity_versions WHERE source_id=?",
                    (source_id,),
                ).fetchone()[0]
            )
            next_version = current + 1
            connection.execute(
                """
                UPDATE source_entities SET
                    name=?,short_name=?,country=?,official_domain=?,official_status=?,
                    professional_domain=?,owner=?,updated_at=?
                WHERE source_id=?
                """,
                (
                    after["name"],
                    after["short_name"],
                    after["country"],
                    after["official_domain"],
                    after["official_status"],
                    after["professional_domain"],
                    after["owner"],
                    timestamp,
                    source_id,
                ),
            )
            connection.execute(
                """
                INSERT INTO source_entity_versions(
                    version_id,source_id,version_no,payload_json,changed_by,reason,created_at
                ) VALUES(?,?,?,?,?,?,?)
                """,
                (
                    stable_id("cwsourcev", source_id, next_version),
                    source_id,
                    next_version,
                    json_dump(after),
                    safe_excerpt(actor, 120),
                    safe_excerpt(reason, 500),
                    timestamp,
                ),
            )
            self.database.audit(
                stable_id("cwaudit", "source_update", source_id, next_version),
                "source_update",
                safe_excerpt(actor, 120),
                "source_entity",
                source_id,
                version_payload(before, SOURCE_VERSION_FIELDS),
                after,
                {"reason": safe_excerpt(reason, 500), "version_no": next_version},
                connection=connection,
            )
        return self.source_detail(source_id)

    def source_versions(self, source_id: str) -> dict[str, Any]:
        return self._version_history("source", source_id)

    def pause_source(self, source_id: str, *, actor: str, reason: str) -> dict[str, Any]:
        return self._set_source_status(source_id, "paused", actor=actor, reason=reason)

    def activate_source(self, source_id: str, *, actor: str, reason: str) -> dict[str, Any]:
        current = self.source_detail(source_id)
        status = self._resume_status("source_entity_versions", "source_id", source_id)
        if current["status"] in {"active_test", "active"}:
            return current
        if current["status"] != "paused":
            raise ValueError("只有 paused 来源可以恢复")
        return self._set_source_status(source_id, status, actor=actor, reason=reason)

    def _set_source_status(
        self, source_id: str, status: str, *, actor: str, reason: str
    ) -> dict[str, Any]:
        before = self.source_detail(source_id)
        if before["status"] == status:
            return before
        if status == "paused" and before["status"] not in {"active_test", "active"}:
            raise ValueError("只有激活来源可以暂停")
        after = version_payload(before, SOURCE_VERSION_FIELDS)
        after["status"] = status
        timestamp = now_iso()
        with self.database.transaction() as connection:
            current = int(
                connection.execute(
                    "SELECT COALESCE(MAX(version_no),0) FROM source_entity_versions WHERE source_id=?",
                    (source_id,),
                ).fetchone()[0]
            )
            next_version = current + 1
            connection.execute(
                "UPDATE source_entities SET status=?,updated_at=? WHERE source_id=?",
                (status, timestamp, source_id),
            )
            connection.execute(
                """
                INSERT INTO source_entity_versions(
                    version_id,source_id,version_no,payload_json,changed_by,reason,created_at
                ) VALUES(?,?,?,?,?,?,?)
                """,
                (
                    stable_id("cwsourcev", source_id, next_version),
                    source_id,
                    next_version,
                    json_dump(after),
                    safe_excerpt(actor, 120),
                    safe_excerpt(reason, 500),
                    timestamp,
                ),
            )
            self.database.audit(
                stable_id("cwaudit", f"source_{status}", source_id, next_version),
                f"source_{status}",
                safe_excerpt(actor, 120),
                "source_entity",
                source_id,
                {"status": before["status"]},
                {"status": status},
                {"reason": safe_excerpt(reason, 500), "version_no": next_version},
                connection=connection,
            )
        return self.source_detail(source_id)

    def create_target(
        self,
        source_id: str,
        *,
        name: str,
        url: str,
        monitoring_intent: str,
        topics: list[str],
        standards: list[str],
        products: list[str],
        markets: list[str],
        change_types: list[str],
        exclusions: list[str],
        frequency: str,
        actor: str,
        reason: str,
    ) -> dict[str, Any]:
        source = self.source_detail(source_id)
        canonical = canonical_https_url(url)
        host = urlsplit(canonical).hostname or ""
        if not host_matches(host, source["official_domain"]):
            raise ValueError("监控目标主机必须属于已审核来源实体的官方域名")
        clean_name = safe_excerpt(name, 160)
        clean_intent = safe_excerpt(monitoring_intent, 1000)
        if not 3 <= len(clean_name) <= 160 or not 8 <= len(clean_intent) <= 1000:
            raise ValueError("监控目标名称或监控意图长度不符合要求")
        if frequency not in {"daily", "weekly", "monthly", "manual"}:
            raise ValueError("不支持的检查频率")
        clean_lists = {
            "topics": clean_string_list(topics),
            "standards": clean_string_list(standards),
            "products": clean_string_list(products),
            "markets": clean_string_list(markets),
            "change_types": clean_string_list(change_types),
            "exclusions": clean_string_list(exclusions),
        }
        target_id = stable_id("cwtarget", source_id, canonical)
        timestamp = now_iso()
        payload = {
            "target_id": target_id,
            "source_id": source_id,
            "name": clean_name,
            "canonical_url": canonical,
            "monitoring_intent": clean_intent,
            **clean_lists,
            "frequency": frequency,
            "fetch_strategy": "http",
            "timeout_seconds": 20,
            "retry_count": 2,
            "status": "active_test",
        }
        if self.database.one(
            "SELECT target_id FROM monitor_targets WHERE canonical_url=?", (canonical,)
        ):
            raise ValueError("该监控 URL 已存在，请编辑现有目标")
        with self.database.transaction() as connection:
            connection.execute(
                """
                INSERT INTO monitor_targets(
                    target_id,source_id,name,url,canonical_url,monitoring_intent,
                    topics_json,standards_json,products_json,markets_json,
                    change_types_json,exclusions_json,frequency,status,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    target_id,
                    source_id,
                    clean_name,
                    canonical,
                    canonical,
                    clean_intent,
                    json_dump(clean_lists["topics"]),
                    json_dump(clean_lists["standards"]),
                    json_dump(clean_lists["products"]),
                    json_dump(clean_lists["markets"]),
                    json_dump(clean_lists["change_types"]),
                    json_dump(clean_lists["exclusions"]),
                    frequency,
                    "active_test",
                    timestamp,
                    timestamp,
                ),
            )
            connection.execute(
                """
                INSERT OR IGNORE INTO monitor_target_versions(
                    version_id,target_id,version_no,payload_json,changed_by,reason,created_at
                ) VALUES(?,?,?,?,?,?,?)
                """,
                (
                    stable_id("cwtargetv", target_id, 1),
                    target_id,
                    1,
                    json_dump(payload),
                    safe_excerpt(actor, 120),
                    safe_excerpt(reason, 500),
                    timestamp,
                ),
            )
            self.database.audit(
                stable_id("cwaudit", "target_create", target_id, timestamp),
                "target_create",
                safe_excerpt(actor, 120),
                "monitor_target",
                target_id,
                {},
                payload,
                {"external_write": False},
                connection=connection,
            )
        return self.target_detail(target_id)

    def target_detail(self, target_id: str) -> dict[str, Any]:
        target = self.database.one(
            """
            SELECT t.*,s.name AS source_name,s.official_domain,s.official_status,
                   s.status AS source_status
            FROM monitor_targets t JOIN source_entities s ON s.source_id=t.source_id
            WHERE t.target_id=?
            """,
            (target_id,),
        )
        if not target:
            raise KeyError("monitor_target_not_found")
        result = decode_fields(target)
        result["last_good"] = self.database.one(
            """
            SELECT snapshot_id,content_hash,title,fetched_at,http_status,source_kind
            FROM snapshots WHERE target_id=? AND is_last_good=1
            ORDER BY fetched_at DESC LIMIT 1
            """,
            (target_id,),
        )
        if result["last_good"]:
            result["last_good"]["content_url"] = (
                f"/api/v1/targets/{target_id}/last-good/content"
            )
            result["last_good"]["content_type"] = "text/plain"
        result["recent_runs"] = self.database.query(
            """
            SELECT fetch_run_id,started_at,completed_at,status,http_status,response_bytes,
                   duration_ms,error_code,snapshot_id
            FROM fetch_runs WHERE target_id=? ORDER BY started_at DESC LIMIT 10
            """,
            (target_id,),
        )
        return result

    def target_last_good_content(self, target_id: str) -> dict[str, Any]:
        """Return one verified normalized last-good snapshot for local reading."""

        target = self.database.one(
            "SELECT target_id FROM monitor_targets WHERE target_id=?", (target_id,)
        )
        if not target:
            raise KeyError("monitor_target_not_found")
        snapshot = self.database.one(
            """
            SELECT snapshot_id,content_hash,normalized_path,title,fetched_at,source_kind
            FROM snapshots
            WHERE target_id=? AND is_last_good=1 AND simulation=0
            ORDER BY fetched_at DESC LIMIT 1
            """,
            (target_id,),
        )
        if not snapshot:
            raise KeyError("monitor_target_last_good_not_found")

        raw_path = Path(str(snapshot.get("normalized_path") or ""))
        cache_root = self.paths.cache_root.resolve()
        try:
            resolved_path = raw_path.resolve(strict=True)
        except OSError as error:
            raise ValueError("monitor_target_last_good_file_missing") from error
        if (
            not raw_path.is_absolute()
            or raw_path.is_symlink()
            or not resolved_path.is_relative_to(cache_root)
            or not resolved_path.is_file()
            or resolved_path.stat().st_mode & 0o077
        ):
            raise ValueError("monitor_target_last_good_file_invalid")
        payload = resolved_path.read_bytes()
        if len(payload) > 64 * 1024 * 1024:
            raise ValueError("monitor_target_last_good_file_too_large")
        if hashlib.sha256(payload).hexdigest() != snapshot["content_hash"]:
            raise ValueError("monitor_target_last_good_hash_mismatch")
        try:
            payload.decode("utf-8")
        except UnicodeDecodeError as error:
            raise ValueError("monitor_target_last_good_text_invalid") from error
        return {
            "snapshot_id": snapshot["snapshot_id"],
            "title": snapshot.get("title") or "法规监控内容快照",
            "fetched_at": snapshot["fetched_at"],
            "source_kind": snapshot["source_kind"],
            "payload": payload,
        }

    def update_target(
        self,
        target_id: str,
        *,
        changes: dict[str, Any],
        actor: str,
        reason: str,
    ) -> dict[str, Any]:
        before = self.target_detail(target_id)
        allowed = {
            "name",
            "url",
            "monitoring_intent",
            "topics",
            "standards",
            "products",
            "markets",
            "change_types",
            "exclusions",
            "frequency",
        }
        unknown = set(changes) - allowed
        if unknown:
            raise ValueError(f"不支持的目标字段：{', '.join(sorted(unknown))}")
        after = version_payload(before, TARGET_VERSION_FIELDS)
        for field, raw_value in changes.items():
            if field in TARGET_LIST_FIELDS:
                if not isinstance(raw_value, list):
                    raise ValueError(f"{field} 必须是列表")
                after[field] = clean_string_list(raw_value)
            elif field == "url":
                canonical = canonical_https_url(str(raw_value))
                host = urlsplit(canonical).hostname or ""
                if not host_matches(host, before["official_domain"]):
                    raise ValueError("监控目标主机必须属于已审核来源实体的官方域名")
                duplicate = self.database.one(
                    "SELECT target_id FROM monitor_targets WHERE canonical_url=? AND target_id<>?",
                    (canonical, target_id),
                )
                if duplicate:
                    raise ValueError("该监控 URL 已由其他目标使用")
                after["canonical_url"] = canonical
            elif field == "frequency":
                value = str(raw_value)
                if value not in {"daily", "weekly", "monthly", "manual"}:
                    raise ValueError("不支持的检查频率")
                after[field] = value
            else:
                limit = 1000 if field == "monitoring_intent" else 160
                value = safe_excerpt(raw_value, limit)
                if field == "name" and not 3 <= len(value) <= 160:
                    raise ValueError("监控目标名称长度不符合要求")
                if field == "monitoring_intent" and not 8 <= len(value) <= 1000:
                    raise ValueError("监控意图长度不符合要求")
                after[field] = value
        changed = any(
            after.get("canonical_url" if field == "url" else field)
            != before.get("canonical_url" if field == "url" else field)
            for field in changes
        )
        if not changes or not changed:
            raise ValueError("没有产生配置变化")

        timestamp = now_iso()
        with self.database.transaction() as connection:
            stored_version = int(before.get("current_version") or 0)
            history_version = int(
                connection.execute(
                    "SELECT COALESCE(MAX(version_no),0) FROM monitor_target_versions WHERE target_id=?",
                    (target_id,),
                ).fetchone()[0]
            )
            next_version = max(stored_version, history_version) + 1
            connection.execute(
                """
                UPDATE monitor_targets SET
                    name=?,url=?,canonical_url=?,monitoring_intent=?,topics_json=?,
                    standards_json=?,products_json=?,markets_json=?,change_types_json=?,
                    exclusions_json=?,frequency=?,current_version=?,updated_at=?
                WHERE target_id=?
                """,
                (
                    after["name"],
                    after["canonical_url"],
                    after["canonical_url"],
                    after["monitoring_intent"],
                    json_dump(after["topics"]),
                    json_dump(after["standards"]),
                    json_dump(after["products"]),
                    json_dump(after["markets"]),
                    json_dump(after["change_types"]),
                    json_dump(after["exclusions"]),
                    after["frequency"],
                    next_version,
                    timestamp,
                    target_id,
                ),
            )
            connection.execute(
                """
                INSERT INTO monitor_target_versions(
                    version_id,target_id,version_no,payload_json,changed_by,reason,created_at
                ) VALUES(?,?,?,?,?,?,?)
                """,
                (
                    stable_id("cwtargetv", target_id, next_version),
                    target_id,
                    next_version,
                    json_dump(after),
                    safe_excerpt(actor, 120),
                    safe_excerpt(reason, 500),
                    timestamp,
                ),
            )
            self.database.audit(
                stable_id("cwaudit", "target_update", target_id, next_version),
                "target_update",
                safe_excerpt(actor, 120),
                "monitor_target",
                target_id,
                version_payload(before, TARGET_VERSION_FIELDS),
                after,
                {"reason": safe_excerpt(reason, 500), "version_no": next_version},
                connection=connection,
            )
        return self.target_detail(target_id)

    def target_versions(self, target_id: str) -> dict[str, Any]:
        return self._version_history("target", target_id)

    def _version_history(self, kind: str, object_id: str) -> dict[str, Any]:
        if kind not in VERSION_TABLES:
            raise ValueError("unsupported_version_kind")
        entity_table, version_table, id_column, not_found = VERSION_TABLES[kind]
        if not self.database.scalar(
            f"SELECT 1 FROM {entity_table} WHERE {id_column}=?", (object_id,)
        ):
            raise KeyError(not_found)
        rows = self.database.query(
            f"""
            SELECT version_id,version_no,payload_json,changed_by,reason,created_at
            FROM {version_table} WHERE {id_column}=? ORDER BY version_no DESC
            """,
            (object_id,),
        )
        return {
            "items": [
                {**{key: value for key, value in row.items() if key != "payload_json"},
                 "payload": json_load(row["payload_json"], {})}
                for row in rows
            ],
            "total": len(rows),
        }

    def pause_target(self, target_id: str, *, actor: str, reason: str) -> dict[str, Any]:
        return self._set_target_status(target_id, "paused", actor=actor, reason=reason)

    def activate_target(self, target_id: str, *, actor: str, reason: str) -> dict[str, Any]:
        current = self.target_detail(target_id)
        status = self._resume_status("monitor_target_versions", "target_id", target_id)
        if current["status"] in {"active_test", "active"}:
            return current
        if current["status"] != "paused":
            raise ValueError("只有 paused 目标可以恢复")
        return self._set_target_status(target_id, status, actor=actor, reason=reason)

    def _set_target_status(
        self, target_id: str, status: str, *, actor: str, reason: str
    ) -> dict[str, Any]:
        before = self.target_detail(target_id)
        if before["status"] == status:
            return before
        if status == "paused" and before["status"] not in {"active_test", "active"}:
            raise ValueError("只有激活目标可以暂停")
        after = version_payload(before, TARGET_VERSION_FIELDS)
        after["status"] = status
        timestamp = now_iso()
        with self.database.transaction() as connection:
            history_version = int(
                connection.execute(
                    "SELECT COALESCE(MAX(version_no),0) FROM monitor_target_versions WHERE target_id=?",
                    (target_id,),
                ).fetchone()[0]
            )
            next_version = max(int(before.get("current_version") or 0), history_version) + 1
            connection.execute(
                "UPDATE monitor_targets SET status=?,current_version=?,updated_at=? WHERE target_id=?",
                (status, next_version, timestamp, target_id),
            )
            connection.execute(
                """
                INSERT INTO monitor_target_versions(
                    version_id,target_id,version_no,payload_json,changed_by,reason,created_at
                ) VALUES(?,?,?,?,?,?,?)
                """,
                (
                    stable_id("cwtargetv", target_id, next_version),
                    target_id,
                    next_version,
                    json_dump(after),
                    safe_excerpt(actor, 120),
                    safe_excerpt(reason, 500),
                    timestamp,
                ),
            )
            self.database.audit(
                stable_id("cwaudit", f"target_{status}", target_id, next_version),
                f"target_{status}",
                safe_excerpt(actor, 120),
                "monitor_target",
                target_id,
                {"status": before["status"]},
                {"status": status},
                {"reason": safe_excerpt(reason, 500), "version_no": next_version},
                connection=connection,
            )
        return self.target_detail(target_id)

    def _resume_status(
        self, versions_table: str, object_column: str, object_id: str
    ) -> str:
        if (versions_table, object_column) not in {
            ("source_entity_versions", "source_id"),
            ("monitor_target_versions", "target_id"),
        }:
            raise ValueError("unsupported_version_table")
        rows = self.database.query(
            f"SELECT payload_json FROM {versions_table} WHERE {object_column}=? ORDER BY version_no DESC",
            (object_id,),
        )
        for row in rows:
            status = json_load(row["payload_json"], {}).get("status")
            if status in {"active_test", "active"}:
                return status
        return "active_test"

    def normative_original_assets_for_version(
        self, version_id: str
    ) -> list[dict[str, Any]]:
        rows = self.database.query(
            """
            SELECT asset_id,document_id,version_id,asset_kind,title,language,
                   source_url,media_type,availability_status,sha256,byte_size,
                   rights_note,failure_reason_code,retrieved_at,verified_at
            FROM normative_original_assets
            WHERE version_id=?
            ORDER BY CASE availability_status
                       WHEN 'available' THEN 0
                       WHEN 'not_cached' THEN 1
                       WHEN 'source_review_required' THEN 2
                       WHEN 'license_required' THEN 3
                       ELSE 4
                     END,
                     asset_id
            """,
            (version_id,),
        )
        for row in rows:
            row["byte_size"] = int(row.get("byte_size") or 0)
            row["content_url"] = (
                f"/api/v1/normative-original-assets/{row['asset_id']}/content"
                if row.get("availability_status") == "available"
                else None
            )
        return rows

    def normative_company_source_summary(self) -> dict[str, Any]:
        """Return aggregate-only coverage for the owner-only company manifest."""

        empty_screening = {
            "directly_reusable_original_count": 0,
            "company_material_review_count": 0,
            "official_reference_candidate_count": 0,
            "third_party_lead_count": 0,
            "filename_only_count": 0,
            "missing_or_purchase_count": 0,
        }
        manifest_path = (
            self.paths.private_root / "normative-company-sources.v1.json"
        )
        if not manifest_path.exists():
            return {
                "status": "not_configured",
                "candidate_count": 0,
                "original_asset_count": 0,
                "available_original_count": 0,
                "linked_document_count": 0,
                "observed_at": None,
                **empty_screening,
            }
        try:
            manifest = load_company_normative_manifest(manifest_path)
        except (OSError, ValueError):
            return {
                "status": "invalid",
                "candidate_count": 0,
                "original_asset_count": 0,
                "available_original_count": 0,
                "linked_document_count": 0,
                "observed_at": None,
                **empty_screening,
            }
        asset_ids = [item["asset_id"] for item in manifest["original_assets"]]
        registered: list[dict[str, Any]] = []
        if asset_ids:
            placeholders = ",".join("?" for _ in asset_ids)
            registered = self.database.query(
                f"""
                SELECT originals.asset_id,originals.document_id,
                       originals.availability_status,
                       documents.evidence_status AS document_evidence_status,
                       documents.lifecycle_status AS document_lifecycle_status
                FROM normative_original_assets originals
                JOIN normative_documents documents
                  ON documents.document_id=originals.document_id
                WHERE originals.asset_id IN ({placeholders})
                """,
                asset_ids,
            )
        registered_by_asset = {item["asset_id"]: item for item in registered}
        directly_reusable_asset_ids: set[str] = set()
        directly_reusable_item_ids: set[str] = set()
        for item in manifest["items"]:
            asset_id = item.get("original_asset_id")
            registered_asset = registered_by_asset.get(asset_id)
            if (
                item["source_kind"] == "company_folder"
                and registered_asset
                and registered_asset["availability_status"] == "available"
                and registered_asset["document_id"] == item.get("formal_document_id")
                and registered_asset["document_evidence_status"]
                in {"corroborated", "confirmed"}
                and registered_asset["document_lifecycle_status"]
                in {"active", "superseded"}
            ):
                directly_reusable_asset_ids.add(asset_id)
                directly_reusable_item_ids.add(item["item_id"])
        source_kind_counts = {
            source_kind: sum(
                item["source_kind"] == source_kind for item in manifest["items"]
            )
            for source_kind in (
                "official",
                "company_folder",
                "third_party",
                "filename_only",
                "missing_or_purchase",
            )
        }
        return {
            "status": "available",
            "candidate_count": int(manifest["source"]["source_row_count"]),
            "original_asset_count": len(asset_ids),
            "available_original_count": sum(
                item["availability_status"] == "available" for item in registered
            ),
            "linked_document_count": len(
                {item["document_id"] for item in registered}
            ),
            "observed_at": manifest["observed_at"],
            "directly_reusable_original_count": len(
                directly_reusable_asset_ids
            ),
            "company_material_review_count": (
                source_kind_counts["company_folder"]
                - len(directly_reusable_item_ids)
            ),
            "official_reference_candidate_count": source_kind_counts[
                "official"
            ],
            "third_party_lead_count": source_kind_counts["third_party"],
            "filename_only_count": source_kind_counts["filename_only"],
            "missing_or_purchase_count": source_kind_counts[
                "missing_or_purchase"
            ],
        }

    def normative_company_source_inventory(self) -> dict[str, Any]:
        """Return a locator-free review list for the owner-only company index."""

        summary = self.normative_company_source_summary()
        monitoring_status_names = (
            "automatic_last_good",
            "automatic_pending",
            "manual_review",
            "paused",
            "strategy_ready",
            "official_source_verification_required",
            "source_discovery_required",
            "acquisition_required",
            "coverage_unavailable",
        )

        def monitoring_summary(
            *, projection_status: str, counts: Optional[dict[str, int]] = None
        ) -> dict[str, Any]:
            resolved = counts or dict.fromkeys(monitoring_status_names, 0)
            return {
                "projection_status": projection_status,
                "deterministically_linked_item_count": sum(
                    resolved[name]
                    for name in (
                        "automatic_last_good",
                        "automatic_pending",
                        "manual_review",
                        "paused",
                        "strategy_ready",
                    )
                ),
                **{
                    f"{name}_item_count": resolved[name]
                    for name in monitoring_status_names
                },
            }

        boundary = {
            "source_reference_exposed": False,
            "private_locator_exposed": False,
            "product_applicability_confirmed": False,
            "candidate_auto_promoted": False,
            "deterministic_crosswalk_only": True,
            "upstream_write": False,
        }
        if summary["status"] != "available":
            return {
                "status": summary["status"],
                "observed_at": summary.get("observed_at"),
                "summary": summary,
                "monitoring_summary": monitoring_summary(
                    projection_status="unavailable"
                ),
                "items": [],
                "generated_at": now_iso(),
                "boundary": boundary,
            }

        manifest = load_company_normative_manifest(
            self.paths.private_root / "normative-company-sources.v1.json"
        )
        asset_ids = [item["asset_id"] for item in manifest["original_assets"]]
        registered: list[dict[str, Any]] = []
        if asset_ids:
            placeholders = ",".join("?" for _ in asset_ids)
            registered = self.database.query(
                f"""
                SELECT originals.asset_id,originals.document_id,
                       originals.availability_status,
                       documents.evidence_status AS document_evidence_status,
                       documents.lifecycle_status AS document_lifecycle_status
                FROM normative_original_assets originals
                JOIN normative_documents documents
                  ON documents.document_id=originals.document_id
                WHERE originals.asset_id IN ({placeholders})
                """,
                asset_ids,
            )
        registered_by_asset = {item["asset_id"]: item for item in registered}

        monitoring_projection_available = True
        monitoring_sources_by_url: dict[str, dict[str, Any]] = {}
        monitoring_sources_by_document: dict[str, dict[str, dict[str, Any]]] = {}
        reviewed_sources_by_item: dict[str, list[dict[str, Any]]] = {}
        try:
            coverage = self.normative_monitoring_coverage()
            operational_sources = [
                source
                for coverage_item in coverage["items"]
                for source in coverage_item["sources"]
            ] + list(coverage["catalog_reuse"]["items"])
            for source in operational_sources:
                source_id = str(source["source_id"])
                try:
                    source_url = normative_source_identity_url(
                        str(source["url"])
                    )
                except ValueError:
                    continue
                monitoring_sources_by_url[source_url] = source
                for document_id in source.get("linked_document_ids", []):
                    monitoring_sources_by_document.setdefault(
                        str(document_id), {}
                    )[source_id] = source
            reviewed_links = load_company_normative_reviewed_links(
                self.paths.root
            )
            manifest_items = {
                str(item["item_id"]): item for item in manifest["items"]
            }
            for reviewed in reviewed_links["items"]:
                manifest_item = manifest_items.get(reviewed["item_id"])
                if (
                    not manifest_item
                    or company_normative_item_fingerprint(manifest_item)
                    != reviewed["item_fingerprint"]
                ):
                    continue
                matched: list[dict[str, Any]] = []
                for reviewed_url in reviewed["official_urls"]:
                    source = monitoring_sources_by_url.get(
                        normative_source_identity_url(reviewed_url)
                    )
                    if source:
                        matched.append(source)
                if matched:
                    reviewed_sources_by_item[reviewed["item_id"]] = matched
        except (OSError, ValueError):
            monitoring_projection_available = False

        def safe_label(value: Any) -> str:
            text = " ".join(
                re.sub(r"[\x00-\x1f\x7f]", " ", str(value or "")).split()
            )
            if (
                "://" in text
                or text.startswith(("/", "../"))
                or "\\" in text
                or re.match(r"^[A-Za-z]:[/\\]", text)
            ):
                return ""
            return re.sub(
                r"\.(?:pdf|docx?|xlsx?|pptx?)$", "", text, flags=re.IGNORECASE
            )

        items: list[dict[str, Any]] = []
        status_counts = {
            "directly_reusable_original": 0,
            "company_material_review": 0,
            "official_reference_candidate": 0,
            "third_party_lead": 0,
            "filename_only": 0,
            "missing_or_purchase": 0,
        }
        monitoring_counts = dict.fromkeys(monitoring_status_names, 0)
        for item in manifest["items"]:
            asset_id = item.get("original_asset_id")
            registered_asset = registered_by_asset.get(asset_id)
            directly_reusable = bool(
                item["source_kind"] == "company_folder"
                and registered_asset
                and registered_asset["availability_status"] == "available"
                and registered_asset["document_id"]
                == item.get("formal_document_id")
                and registered_asset["document_evidence_status"]
                in {"corroborated", "confirmed"}
                and registered_asset["document_lifecycle_status"]
                in {"active", "superseded"}
            )
            if directly_reusable:
                screening_status = "directly_reusable_original"
            elif item["source_kind"] == "company_folder":
                screening_status = "company_material_review"
            elif item["source_kind"] == "official":
                screening_status = "official_reference_candidate"
            elif item["source_kind"] == "third_party":
                screening_status = "third_party_lead"
            elif item["source_kind"] == "filename_only":
                screening_status = "filename_only"
            else:
                screening_status = "missing_or_purchase"
            status_counts[screening_status] += 1

            matched_sources: dict[str, dict[str, Any]] = {}
            if monitoring_projection_available:
                if directly_reusable and item.get("formal_document_id"):
                    matched_sources.update(
                        monitoring_sources_by_document.get(
                            str(item["formal_document_id"]), {}
                        )
                    )
                if item["source_kind"] == "official":
                    try:
                        source_url = normative_source_identity_url(
                            item["source_ref"]
                        )
                    except ValueError:
                        source_url = ""
                    matched_source = monitoring_sources_by_url.get(source_url)
                    if matched_source:
                        matched_sources[str(matched_source["source_id"])] = (
                            matched_source
                        )
                for reviewed_source in reviewed_sources_by_item.get(
                    item["item_id"], []
                ):
                    matched_sources[str(reviewed_source["source_id"])] = (
                        reviewed_source
                    )

            matched_source_values = list(matched_sources.values())
            automatic_sources = [
                source
                for source in matched_source_values
                if source["capture_mode"] != "manual_query"
            ]
            manual_sources = [
                source
                for source in matched_source_values
                if source["capture_mode"] == "manual_query"
            ]
            last_good_sources = [
                source
                for source in automatic_sources
                if source["last_good_snapshot_status"] == "available"
            ]
            if not monitoring_projection_available:
                monitoring_readiness = "coverage_unavailable"
            elif any(
                source["monitoring_status"] == "active"
                and source["last_good_snapshot_status"] == "available"
                for source in automatic_sources
            ):
                monitoring_readiness = "automatic_last_good"
            elif any(
                source["monitoring_status"] == "active"
                for source in automatic_sources
            ):
                monitoring_readiness = "automatic_pending"
            elif manual_sources:
                monitoring_readiness = "manual_review"
            elif any(
                source["monitoring_status"] == "paused"
                for source in automatic_sources
            ):
                monitoring_readiness = "paused"
            elif automatic_sources:
                monitoring_readiness = "strategy_ready"
            elif item["source_kind"] == "filename_only":
                monitoring_readiness = "source_discovery_required"
            elif item["source_kind"] == "missing_or_purchase":
                monitoring_readiness = "acquisition_required"
            else:
                monitoring_readiness = "official_source_verification_required"
            monitoring_counts[monitoring_readiness] += 1
            items.append(
                {
                    "item_id": item["item_id"],
                    "jurisdiction": safe_label(item["jurisdiction"]),
                    "category": safe_label(item["category"]),
                    "domain": safe_label(item["domain"]),
                    "identifier": safe_label(item["identifier"]),
                    "title": safe_label(item["title"]),
                    "screening_status": screening_status,
                    "catalog_document_id": (
                        registered_asset["document_id"]
                        if directly_reusable and registered_asset
                        else None
                    ),
                    "original_content_url": (
                        "/api/v1/normative-original-assets/"
                        f"{asset_id}/content"
                        if directly_reusable
                        else None
                    ),
                    "monitoring_readiness": monitoring_readiness,
                    "monitoring_source_count": len(matched_source_values),
                    "automatic_monitoring_source_count": len(
                        automatic_sources
                    ),
                    "manual_review_source_count": len(manual_sources),
                    "last_good_source_count": len(last_good_sources),
                }
            )

        expected_counts = {
            "directly_reusable_original": summary[
                "directly_reusable_original_count"
            ],
            "company_material_review": summary["company_material_review_count"],
            "official_reference_candidate": summary[
                "official_reference_candidate_count"
            ],
            "third_party_lead": summary["third_party_lead_count"],
            "filename_only": summary["filename_only_count"],
            "missing_or_purchase": summary["missing_or_purchase_count"],
        }
        if status_counts != expected_counts or len(items) != summary["candidate_count"]:
            raise ValueError("normative_company_inventory_count_mismatch")
        if sum(monitoring_counts.values()) != summary["candidate_count"]:
            raise ValueError("normative_company_monitoring_count_mismatch")

        order = {name: index for index, name in enumerate(status_counts)}
        items.sort(
            key=lambda item: (
                order[item["screening_status"]],
                item["jurisdiction"],
                item["identifier"],
                item["item_id"],
            )
        )
        return {
            "status": "available",
            "observed_at": manifest["observed_at"],
            "summary": summary,
            "monitoring_summary": monitoring_summary(
                projection_status=(
                    "available"
                    if monitoring_projection_available
                    else "unavailable"
                ),
                counts=monitoring_counts,
            ),
            "items": items,
            "generated_at": now_iso(),
            "boundary": boundary,
        }

    def register_normative_company_original_assets(self) -> dict[str, Any]:
        """Verify and bind already downloaded licensed company originals."""

        manifest = load_company_normative_manifest(
            self.paths.private_root / "normative-company-sources.v1.json"
        )
        originals_root = (
            self.paths.private_root / "normative-originals"
        ).resolve()
        result: dict[str, Any] = {
            "status": "success",
            "registered": 0,
            "unchanged": 0,
            "failed": 0,
            "items": [],
            "company_candidate_count": int(
                manifest["source"]["source_row_count"]
            ),
            "private_output": True,
            "upstream_write": False,
            "external_delivery": False,
        }
        for original in manifest["original_assets"]:
            asset_id = original["asset_id"]
            try:
                asset = self.database.one(
                    "SELECT * FROM normative_original_assets WHERE asset_id=?",
                    (asset_id,),
                )
                if not asset:
                    raise ValueError("normative_company_asset_not_registered")
                if asset["asset_kind"] != "licensed_company_copy":
                    raise ValueError("normative_company_asset_kind_mismatch")
                relative_path = Path(original["local_relative_path"])
                unresolved_candidate = self.paths.private_root / relative_path
                candidate = unresolved_candidate.resolve()
                if (
                    relative_path.is_absolute()
                    or ".." in relative_path.parts
                    or not candidate.is_relative_to(originals_root)
                    or unresolved_candidate.is_symlink()
                    or not candidate.is_file()
                ):
                    raise ValueError("normative_company_asset_file_invalid")
                mode = candidate.stat().st_mode
                if not stat.S_ISREG(mode) or mode & 0o077:
                    raise ValueError("normative_company_asset_not_owner_only")
                payload = candidate.read_bytes()
                if (
                    not payload.startswith(b"%PDF-")
                    or not payload
                    or len(payload) > NORMATIVE_ORIGINAL_MAX_BYTES
                ):
                    raise ValueError("normative_company_asset_not_pdf")
                digest = hashlib.sha256(payload).hexdigest()
                if digest != original["expected_sha256"]:
                    raise ValueError("normative_company_asset_hash_mismatch")
                if (
                    asset["availability_status"] == "available"
                    and asset.get("local_relative_path") == relative_path.as_posix()
                    and asset.get("sha256") == digest
                    and int(asset.get("byte_size") or 0) == len(payload)
                ):
                    self.normative_original_asset_file(asset_id)
                    result["unchanged"] += 1
                    result["items"].append(
                        {"asset_id": asset_id, "status": "unchanged"}
                    )
                    continue
                timestamp = now_iso()
                with self.database.transaction() as connection:
                    connection.execute(
                        """
                        UPDATE normative_original_assets
                        SET availability_status='available',local_relative_path=?,
                            sha256=?,byte_size=?,failure_reason_code='',retrieved_at=?,
                            updated_at=?
                        WHERE asset_id=?
                        """,
                        (
                            relative_path.as_posix(),
                            digest,
                            len(payload),
                            manifest["observed_at"],
                            timestamp,
                            asset_id,
                        ),
                    )
                    self.database.audit(
                        stable_id(
                            "cwaudit",
                            "normative_company_original_registered",
                            asset_id,
                            digest,
                        ),
                        "normative_company_original_registered",
                        "system_normative_company_original_registration",
                        "normative_original_asset",
                        asset_id,
                        {
                            "availability_status": asset["availability_status"],
                            "sha256": asset.get("sha256") or "",
                        },
                        {
                            "availability_status": "available",
                            "sha256": digest,
                            "byte_size": len(payload),
                        },
                        {
                            "source_revision": manifest["source"][
                                "source_revision"
                            ],
                            "upstream_write": False,
                            "external_delivery": False,
                        },
                        connection=connection,
                    )
                result["registered"] += 1
                result["items"].append(
                    {
                        "asset_id": asset_id,
                        "status": "available",
                        "sha256": digest,
                        "byte_size": len(payload),
                    }
                )
            except Exception as error:
                reason_code = (
                    str(error)
                    if isinstance(error, ValueError)
                    and str(error).startswith("normative_company_")
                    else type(error).__name__
                )
                with self.database.transaction() as connection:
                    connection.execute(
                        """
                        UPDATE normative_original_assets
                        SET availability_status='failed',failure_reason_code=?,
                            updated_at=?
                        WHERE asset_id=?
                        """,
                        (safe_excerpt(reason_code, 80), now_iso(), asset_id),
                    )
                result["failed"] += 1
                result["items"].append(
                    {
                        "asset_id": asset_id,
                        "status": "failed",
                        "reason_code": safe_excerpt(reason_code, 80),
                    }
                )
        if result["failed"]:
            result["status"] = (
                "partial" if result["registered"] or result["unchanged"] else "failed"
            )
        return result

    def sync_normative_original_assets(
        self,
        *,
        asset_id: Optional[str] = None,
        fetcher: Any = None,
    ) -> dict[str, Any]:
        conditions = [
            "asset_kind IN ('official_public_pdf','official_public_page_snapshot')"
        ]
        parameters: list[Any] = []
        if asset_id:
            conditions.append("asset_id=?")
            parameters.append(asset_id)
        rows = self.database.query(
            "SELECT * FROM normative_original_assets WHERE "
            + " AND ".join(conditions)
            + " ORDER BY asset_id",
            parameters,
        )
        if asset_id and not rows:
            known = self.database.one(
                "SELECT availability_status FROM normative_original_assets WHERE asset_id=?",
                (asset_id,),
            )
            if known:
                raise ValueError("normative_original_asset_not_downloadable")
            raise KeyError("normative_original_asset_not_found")
        downloader = fetcher or _download_normative_original
        originals_root = self.paths.private_root / "normative-originals"
        originals_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(originals_root, 0o700)
        result = {
            "status": "success",
            "downloaded": 0,
            "unchanged": 0,
            "failed": 0,
            "items": [],
            "private_output": True,
            "external_read": True,
            "upstream_write": False,
            "external_delivery": False,
        }
        for asset in rows:
            try:
                if asset["availability_status"] == "available":
                    self.normative_original_asset_file(asset["asset_id"])
                    result["unchanged"] += 1
                    result["items"].append(
                        {"asset_id": asset["asset_id"], "status": "unchanged"}
                    )
                    continue
                payload, final_url, media_type = downloader(asset)
                if media_type != asset["media_type"]:
                    raise ValueError("normative_original_media_type_mismatch")
                if not payload or len(payload) > NORMATIVE_ORIGINAL_MAX_BYTES:
                    raise ValueError("normative_original_size_invalid")
                if media_type == "application/pdf" and not payload.startswith(b"%PDF-"):
                    raise ValueError("normative_original_not_pdf")
                final = urlsplit(str(final_url))
                if final.scheme != "https" or final.hostname not in NORMATIVE_ORIGINAL_ALLOWED_HOSTS:
                    raise ValueError("normative_original_redirect_not_allowlisted")
                digest = hashlib.sha256(payload).hexdigest()
                relative_path = Path("normative-originals") / (
                    asset["asset_id"] + asset["file_extension"]
                )
                destination = self.paths.private_root / relative_path
                temporary_path: Optional[Path] = None
                try:
                    with tempfile.NamedTemporaryFile(
                        mode="wb",
                        dir=originals_root,
                        prefix=f".{asset['asset_id']}.",
                        delete=False,
                    ) as temporary:
                        temporary.write(payload)
                        temporary.flush()
                        os.fsync(temporary.fileno())
                        temporary_path = Path(temporary.name)
                    os.chmod(temporary_path, 0o600)
                    os.replace(temporary_path, destination)
                    os.chmod(destination, 0o600)
                finally:
                    if temporary_path and temporary_path.exists():
                        temporary_path.unlink()
                timestamp = now_iso()
                with self.database.transaction() as connection:
                    before = {
                        "availability_status": asset["availability_status"],
                        "sha256": asset.get("sha256") or "",
                    }
                    connection.execute(
                        """
                        UPDATE normative_original_assets
                        SET availability_status='available',local_relative_path=?,
                            sha256=?,byte_size=?,failure_reason_code='',retrieved_at=?,
                            updated_at=?
                        WHERE asset_id=?
                        """,
                        (
                            relative_path.as_posix(),
                            digest,
                            len(payload),
                            timestamp,
                            timestamp,
                            asset["asset_id"],
                        ),
                    )
                    self.database.audit(
                        stable_id("cwaudit", "normative_original_cached", asset["asset_id"], digest),
                        "normative_original_cached",
                        "system_normative_original_sync",
                        "normative_original_asset",
                        asset["asset_id"],
                        before,
                        {
                            "availability_status": "available",
                            "sha256": digest,
                            "byte_size": len(payload),
                        },
                        {
                            "official_host": final.hostname,
                            "upstream_write": False,
                            "external_delivery": False,
                        },
                        connection=connection,
                    )
                result["downloaded"] += 1
                result["items"].append(
                    {
                        "asset_id": asset["asset_id"],
                        "status": "available",
                        "sha256": digest,
                        "byte_size": len(payload),
                    }
                )
            except Exception as error:
                reason_code = (
                    str(error)
                    if isinstance(error, ValueError)
                    and str(error).startswith("normative_original_")
                    else type(error).__name__
                )
                timestamp = now_iso()
                with self.database.transaction() as connection:
                    connection.execute(
                        """
                        UPDATE normative_original_assets
                        SET availability_status='failed',failure_reason_code=?,updated_at=?
                        WHERE asset_id=?
                        """,
                        (safe_excerpt(reason_code, 80), timestamp, asset["asset_id"]),
                    )
                result["failed"] += 1
                result["items"].append(
                    {
                        "asset_id": asset["asset_id"],
                        "status": "failed",
                        "reason_code": safe_excerpt(reason_code, 80),
                    }
                )
        if result["failed"]:
            result["status"] = (
                "partial"
                if result["downloaded"] or result["unchanged"]
                else "failed"
            )
        return result

    def normative_original_asset_file(self, asset_id: str) -> dict[str, Any]:
        asset = self.database.one(
            "SELECT * FROM normative_original_assets WHERE asset_id=?",
            (asset_id,),
        )
        if not asset:
            raise KeyError("normative_original_asset_not_found")
        if asset["availability_status"] != "available":
            raise ValueError("normative_original_asset_not_available")
        relative_path = Path(asset.get("local_relative_path") or "")
        originals_root = (self.paths.private_root / "normative-originals").resolve()
        unresolved_candidate = self.paths.private_root / relative_path
        candidate = unresolved_candidate.resolve()
        if (
            relative_path.is_absolute()
            or ".." in relative_path.parts
            or not candidate.is_relative_to(originals_root)
            or unresolved_candidate.is_symlink()
        ):
            raise ValueError("normative_original_asset_path_invalid")
        if not candidate.is_file():
            raise ValueError("normative_original_asset_file_missing")
        payload = candidate.read_bytes()
        if len(payload) != int(asset.get("byte_size") or 0):
            raise ValueError("normative_original_asset_size_mismatch")
        if hashlib.sha256(payload).hexdigest() != asset.get("sha256"):
            raise ValueError("normative_original_asset_hash_mismatch")
        return {
            "asset_id": asset["asset_id"],
            "path": candidate,
            "media_type": asset["media_type"],
            "title": asset["title"],
        }

    def _normative_catalog_reuse_sources(self) -> list[dict[str, Any]]:
        """Return verified catalog URLs not already covered by the maintained table."""

        maintained = load_normative_monitoring_coverage(self.paths.root)
        maintained_urls = {
            canonical_https_url(source["url"])
            for item in maintained["items"]
            for source in item["sources"]
        }
        rows = self.database.query(
            """
            SELECT d.document_id,d.identifier,d.title,d.jurisdiction,
                   d.issuing_body,d.document_type,d.official_url AS source_url
            FROM normative_documents d
            WHERE d.evidence_status IN ('corroborated','confirmed')
              AND d.lifecycle_status IN ('active','superseded')
            UNION ALL
            SELECT d.document_id,d.identifier,d.title,d.jurisdiction,
                   d.issuing_body,d.document_type,v.source_url
            FROM normative_document_versions v
            JOIN normative_documents d ON d.document_id=v.document_id
            WHERE v.evidence_status IN ('corroborated','confirmed')
              AND d.evidence_status IN ('corroborated','confirmed')
              AND d.lifecycle_status IN ('active','superseded')
            UNION ALL
            SELECT d.document_id,d.identifier,d.title,d.jurisdiction,
                   d.issuing_body,d.document_type,e.source_url
            FROM normative_evidence_refs e
            JOIN normative_documents d ON d.document_id=e.document_id
            WHERE e.evidence_status IN ('corroborated','confirmed')
              AND d.evidence_status IN ('corroborated','confirmed')
              AND d.lifecycle_status IN ('active','superseded')
            """
        )
        grouped: dict[str, dict[str, Any]] = {}
        for row in rows:
            try:
                source_url = canonical_https_url(row.get("source_url") or "")
            except ValueError:
                continue
            if source_url in maintained_urls:
                continue
            group = grouped.setdefault(
                source_url,
                {
                    "url": source_url,
                    "document_ids": set(),
                    "document_labels": set(),
                    "identifiers": set(),
                    "jurisdictions": set(),
                    "issuing_bodies": set(),
                    "document_types": set(),
                },
            )
            group["document_ids"].add(str(row["document_id"]))
            group["document_labels"].add(
                f"{row['identifier']} · {row['title']}"
            )
            group["identifiers"].add(str(row["identifier"]))
            group["jurisdictions"].add(str(row["jurisdiction"]))
            group["issuing_bodies"].add(str(row["issuing_body"]))
            group["document_types"].add(str(row["document_type"]))

        result: list[dict[str, Any]] = []
        for source_url in sorted(grouped):
            group = grouped[source_url]
            identifiers = sorted(group["identifiers"])
            identifier_label = "；".join(identifiers)
            source = {
                "source_id": stable_id("cwnormsource", source_url),
                "label": safe_excerpt(f"{identifier_label} 官方来源", 160),
                "url": source_url,
                **monitoring_strategy(source_url),
            }
            result.append(
                {
                    "gap_id": stable_id("cwnormgap", source_url),
                    "item": {
                        "jurisdiction": safe_excerpt(
                            " / ".join(sorted(group["jurisdictions"])), 160
                        ),
                        "name": safe_excerpt(identifier_label, 300),
                        "nature": safe_excerpt(
                            " / ".join(sorted(group["document_types"])), 160
                        ),
                        "official_body": safe_excerpt(
                            " / ".join(sorted(group["issuing_bodies"])), 300
                        ),
                    },
                    "source": source,
                    "document_ids": sorted(group["document_ids"]),
                    "document_labels": sorted(group["document_labels"]),
                }
            )
        return result

    def _normative_manual_query_source(
        self, catalog_source_id: str
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        catalog = load_normative_monitoring_coverage(self.paths.root)
        for item in catalog["items"]:
            for source in item["sources"]:
                if source["source_id"] == catalog_source_id:
                    if source["capture_mode"] != "manual_query":
                        raise ValueError("该官方入口不是人工条件查询入口")
                    return item, source
        for candidate in self._normative_catalog_reuse_sources():
            source = candidate["source"]
            if source["source_id"] == catalog_source_id:
                if source["capture_mode"] != "manual_query":
                    raise ValueError("该官方入口不是人工条件查询入口")
                return candidate["item"], source
        raise KeyError("normative_manual_query_source_not_found")

    def record_normative_manual_query_review(
        self,
        catalog_source_id: str,
        *,
        reviewed_on: date,
        outcome: str,
        review_scope: str,
        finding_summary: str,
        next_action: str,
        reviewer: str,
        reason: str,
        confirm_portal_query_performed: bool,
        acknowledge_no_result_set_saved: bool,
        acknowledge_no_applicability_conclusion: bool,
    ) -> dict[str, Any]:
        """Append one minimal receipt for a source that cannot be auto-fetched."""

        if not re.fullmatch(r"cwnormsource_[0-9a-f]{20}", catalog_source_id):
            raise ValueError("法规监控来源 ID 格式无效")
        if not (
            confirm_portal_query_performed
            and acknowledge_no_result_set_saved
            and acknowledge_no_applicability_conclusion
        ):
            raise ValueError(
                "保存前必须确认已实际查询、未保存结果集且未形成产品适用性结论"
            )
        if reviewed_on > datetime.now().astimezone().date():
            raise ValueError("人工查询复核日期不能晚于今天")
        if outcome not in {
            "no_relevant_change",
            "followup_required",
            "access_blocked",
        }:
            raise ValueError("人工查询复核结论无效")
        reviewer, reason = clean_control_actor(reviewer, reason)
        scope = safe_excerpt(review_scope, 1000)
        finding = safe_excerpt(finding_summary, 1000)
        action = safe_excerpt(next_action, 1000)
        if len(scope) < 8 or len(finding) < 8:
            raise ValueError("查询范围和复核摘要均至少需要 8 个字符")
        if outcome != "no_relevant_change" and len(action) < 4:
            raise ValueError("需要跟进或查询受阻时必须记录下一步")

        _, source = self._normative_manual_query_source(catalog_source_id)
        source_url = canonical_https_url(source["url"])
        payload = {
            "source_id": catalog_source_id,
            "source_url": source_url,
            "reviewed_on": reviewed_on.isoformat(),
            "outcome": outcome,
            "review_scope": scope,
            "finding_summary": finding,
            "next_action": action,
            "reviewer": reviewer,
            "reason": reason,
        }
        content_hash = hashlib.sha256(
            json_dump(payload).encode("utf-8")
        ).hexdigest()
        receipt_id = stable_id(
            "cwnormmanual", catalog_source_id, content_hash
        )
        timestamp = now_iso()
        with self.database.transaction() as connection:
            existing = connection.execute(
                """
                SELECT receipt_id FROM normative_manual_query_review_receipts
                WHERE source_id=? AND content_hash=?
                """,
                (catalog_source_id, content_hash),
            ).fetchone()
            if not existing:
                receipt_count = int(
                    connection.execute(
                        """
                        SELECT COUNT(*) FROM normative_manual_query_review_receipts
                        WHERE source_id=?
                        """,
                        (catalog_source_id,),
                    ).fetchone()[0]
                )
                connection.execute(
                    """
                    INSERT INTO normative_manual_query_review_receipts(
                        receipt_id,source_id,source_url,reviewed_on,outcome,
                        review_scope,finding_summary,next_action,reviewer,
                        reason,content_hash,created_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        receipt_id,
                        catalog_source_id,
                        source_url,
                        reviewed_on.isoformat(),
                        outcome,
                        scope,
                        finding,
                        action,
                        reviewer,
                        reason,
                        content_hash,
                        timestamp,
                    ),
                )
                self.database.audit(
                    stable_id(
                        "cwaudit", "normative_manual_query_review", receipt_id
                    ),
                    "normative_manual_query_review_saved",
                    reviewer,
                    "normative_manual_query_source",
                    catalog_source_id,
                    {"receipt_count": receipt_count},
                    {
                        "receipt_count": receipt_count + 1,
                        "receipt_id": receipt_id,
                        "reviewed_on": reviewed_on.isoformat(),
                        "outcome": outcome,
                        "content_hash": content_hash,
                    },
                    {
                        "reason_hash": hashlib.sha256(
                            reason.encode("utf-8")
                        ).hexdigest(),
                        "result_set_saved": False,
                        "applicability_confirmed": False,
                        "upstream_write": False,
                        "external_write": False,
                    },
                    connection=connection,
                )
        return self.normative_monitoring_coverage()

    def enable_normative_monitoring_source(
        self,
        catalog_source_id: str,
        *,
        actor: str,
        reason: str,
        confirm_single_source_enablement: bool,
    ) -> dict[str, Any]:
        """Register one reviewed official catalog URL as an active-test target.

        Enrollment is deliberately separate from fetching.  The caller must
        select one immutable catalog source ID and then use the existing
        test-fetch/run commands to establish and refresh last-good snapshots.
        """

        if not re.fullmatch(r"cwnormsource_[0-9a-f]{20}", catalog_source_id):
            raise ValueError("法规监控来源 ID 格式无效")
        actor_label = safe_excerpt(actor, 120)
        clean_reason = safe_excerpt(reason, 500)
        if not 2 <= len(actor_label) <= 120 or not 8 <= len(clean_reason) <= 500:
            raise ValueError("操作人或启用原因长度不符合要求")
        if not confirm_single_source_enablement:
            raise ValueError("启用单个官方入口需要显式确认已核对站点与抓取边界")

        catalog = load_normative_monitoring_coverage(self.paths.root)
        selected_item: Optional[dict[str, Any]] = None
        selected_source: Optional[dict[str, Any]] = None
        for item in catalog["items"]:
            for source in item["sources"]:
                if source["source_id"] == catalog_source_id:
                    selected_item = item
                    selected_source = source
                    break
            if selected_source:
                break
        if not selected_source:
            for candidate in self._normative_catalog_reuse_sources():
                if candidate["source"]["source_id"] == catalog_source_id:
                    selected_item = candidate["item"]
                    selected_source = candidate["source"]
                    break
        if not selected_item or not selected_source:
            raise KeyError("normative_monitoring_source_not_found")
        if selected_source["capture_mode"] == "manual_query":
            raise ValueError("人工条件查询入口不能启用自动抓取，只能保留人工复核回执")

        canonical_url = canonical_https_url(selected_source["url"])
        existing_target = self.database.one(
            "SELECT target_id,source_id,status FROM monitor_targets WHERE canonical_url=?",
            (canonical_url,),
        )
        if existing_target:
            if existing_target["status"] not in {"active_test", "active"}:
                raise ValueError("该官方入口已有暂停目标，必须从现有目标维护流程显式恢复")
            return {
                "status": "success",
                "created": False,
                "catalog_source_id": catalog_source_id,
                "source": self.source_detail(existing_target["source_id"]),
                "target": self.target_detail(existing_target["target_id"]),
                "boundary": {
                    "fetch_performed": False,
                    "applicability_confirmed": False,
                    "upstream_write": False,
                    "external_write": False,
                },
            }

        host = (validate_https_shape(canonical_url).hostname or "").lower()
        matching_sources = self.database.query(
            "SELECT source_id,status,official_status FROM source_entities WHERE official_domain=?",
            (host,),
        )
        if len(matching_sources) > 1:
            raise ValueError("同一官方域名存在多个来源实体，请先人工归并")
        source_created = False
        if matching_sources:
            source_row = matching_sources[0]
            if source_row["official_status"] != "official":
                raise ValueError("现有来源实体尚未核验为官方来源")
            if source_row["status"] not in {"active_test", "active"}:
                raise ValueError("现有官方来源已暂停，必须从来源维护流程显式恢复")
            source_id = source_row["source_id"]
        else:
            source_id = stable_id("cwsource", host)
            timestamp = now_iso()
            source_payload = {
                "source_id": source_id,
                "candidate_id": None,
                "name": selected_item["official_body"],
                "short_name": selected_source["label"],
                "source_type": "regulator",
                "country": selected_item["jurisdiction"],
                "official_domain": host,
                "official_status": "official",
                "professional_domain": "safety_emc",
                "owner": "",
                "status": "active_test",
            }
            with self.database.transaction() as connection:
                connection.execute(
                    """
                    INSERT INTO source_entities(
                        source_id,candidate_id,name,short_name,source_type,country,
                        official_domain,official_status,professional_domain,owner,
                        status,created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        source_id,
                        None,
                        source_payload["name"],
                        source_payload["short_name"],
                        source_payload["source_type"],
                        source_payload["country"],
                        source_payload["official_domain"],
                        source_payload["official_status"],
                        source_payload["professional_domain"],
                        source_payload["owner"],
                        source_payload["status"],
                        timestamp,
                        timestamp,
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO source_entity_versions(
                        version_id,source_id,version_no,payload_json,changed_by,reason,created_at
                    ) VALUES(?,?,?,?,?,?,?)
                    """,
                    (
                        stable_id("cwsourcev", source_id, 1),
                        source_id,
                        1,
                        json_dump(source_payload),
                        actor_label,
                        clean_reason,
                        timestamp,
                    ),
                )
            source_created = True

        target = self.create_target(
            source_id,
            name=f"{selected_item['name']} · {selected_source['label']}",
            url=canonical_url,
            monitoring_intent=(
                "跟踪已核验官方入口的公开版本、发布时间、正文或元数据变化；"
                "变化只进入人工研判，不确认具体产品适用性。"
            ),
            topics=[selected_item["name"], selected_item["nature"]],
            standards=[],
            products=[],
            markets=[selected_item["jurisdiction"]],
            change_types=["content_change", "publication_update", "version_update"],
            exclusions=[selected_source["rights_boundary"], "具体产品适用性结论"],
            frequency=selected_source["frequency"],
            actor=actor_label,
            reason=clean_reason,
        )

        timestamp = now_iso()
        self.database.audit(
            stable_id("cwaudit", "normative_source_enable", catalog_source_id),
            "normative_source_enable",
            actor_label,
            "normative_monitoring_source",
            catalog_source_id,
            {"monitoring_status": "not_configured"},
            {"monitoring_status": "active_test", "target_id": target["target_id"]},
            {
                "reason": clean_reason,
                "source_created": source_created,
                "fetch_performed": False,
                "applicability_confirmed": False,
                "upstream_write": False,
                "external_write": False,
                "created_at": timestamp,
            },
        )
        return {
            "status": "success",
            "created": True,
            "catalog_source_id": catalog_source_id,
            "source": self.source_detail(source_id),
            "target": target,
            "boundary": {
                "fetch_performed": False,
                "applicability_confirmed": False,
                "upstream_write": False,
                "external_write": False,
            },
        }

    def normative_monitoring_coverage(self) -> dict[str, Any]:
        """Join all verified company paths with real local monitoring state."""

        catalog = load_normative_monitoring_coverage(self.paths.root)

        manual_receipts_by_source: dict[str, list[dict[str, Any]]] = {}
        for receipt in self.database.query(
            """
            SELECT receipt_id,source_id,reviewed_on,outcome,review_scope,
                   finding_summary,next_action,reviewer,reason,content_hash,
                   created_at
            FROM normative_manual_query_review_receipts
            ORDER BY source_id,reviewed_on DESC,created_at DESC,receipt_id DESC
            """
        ):
            manual_receipts_by_source.setdefault(
                str(receipt["source_id"]), []
            ).append(receipt)
        today = datetime.now().astimezone().date()

        def manual_review_state(source: dict[str, Any]) -> dict[str, Any]:
            if source["capture_mode"] != "manual_query":
                return {
                    "manual_review_status": "not_applicable",
                    "manual_review_cadence_days": None,
                    "manual_review_receipt_count": 0,
                    "manual_review_next_due_on": None,
                    "manual_review_receipts": [],
                }
            receipts = manual_receipts_by_source.get(source["source_id"], [])
            if not receipts:
                return {
                    "manual_review_status": "not_reviewed",
                    "manual_review_cadence_days": MANUAL_QUERY_REVIEW_CADENCE_DAYS,
                    "manual_review_receipt_count": 0,
                    "manual_review_next_due_on": None,
                    "manual_review_receipts": [],
                }
            latest_date = date.fromisoformat(str(receipts[0]["reviewed_on"]))
            next_due = latest_date + timedelta(
                days=MANUAL_QUERY_REVIEW_CADENCE_DAYS
            )
            return {
                "manual_review_status": (
                    "due" if today >= next_due else "current"
                ),
                "manual_review_cadence_days": MANUAL_QUERY_REVIEW_CADENCE_DAYS,
                "manual_review_receipt_count": len(receipts),
                "manual_review_next_due_on": next_due.isoformat(),
                "manual_review_receipts": receipts[:50],
            }

        def canonical(value: Any) -> str:
            try:
                return canonical_https_url(str(value or ""))
            except ValueError:
                return ""

        targets_by_url: dict[str, dict[str, Any]] = {}
        for target in self.database.query(
            """
            SELECT target_id,name,canonical_url,status,
                   (SELECT MAX(completed_at) FROM fetch_runs run
                    WHERE run.target_id=monitor_targets.target_id) AS last_fetch_at,
                   (SELECT MAX(completed_at) FROM fetch_runs run
                    WHERE run.target_id=monitor_targets.target_id
                      AND run.status='success') AS last_success_at,
                   (SELECT run.status FROM fetch_runs run
                    WHERE run.target_id=monitor_targets.target_id
                    ORDER BY run.started_at DESC LIMIT 1) AS last_fetch_status,
                   (SELECT run.error_code FROM fetch_runs run
                    WHERE run.target_id=monitor_targets.target_id
                    ORDER BY run.started_at DESC LIMIT 1) AS last_error_code,
                   (SELECT snapshot_id FROM snapshots snapshot
                    WHERE snapshot.target_id=monitor_targets.target_id
                      AND snapshot.is_last_good=1
                    ORDER BY snapshot.fetched_at DESC LIMIT 1) AS last_good_snapshot_id
            FROM monitor_targets
            ORDER BY updated_at DESC,target_id
            """
        ):
            target_url = canonical(target.get("canonical_url"))
            if target_url and target_url not in targets_by_url:
                targets_by_url[target_url] = target

        assets_by_url: dict[str, list[dict[str, Any]]] = {}
        for asset in self.database.query(
            """
            SELECT asset_id,source_url,availability_status
            FROM normative_original_assets
            ORDER BY asset_id
            """
        ):
            asset_url = canonical(asset.get("source_url"))
            if asset_url:
                assets_by_url.setdefault(asset_url, []).append(asset)

        documents_by_url: dict[str, dict[str, str]] = {}
        linked_rows = self.database.query(
            """
            SELECT d.document_id,d.identifier,d.title,d.official_url AS source_url
            FROM normative_documents d
            WHERE d.evidence_status IN ('corroborated','confirmed')
              AND d.lifecycle_status IN ('active','superseded')
            UNION ALL
            SELECT d.document_id,d.identifier,d.title,v.source_url
            FROM normative_document_versions v
            JOIN normative_documents d ON d.document_id=v.document_id
            WHERE v.evidence_status IN ('corroborated','confirmed')
              AND d.evidence_status IN ('corroborated','confirmed')
              AND d.lifecycle_status IN ('active','superseded')
            UNION ALL
            SELECT d.document_id,d.identifier,d.title,e.source_url
            FROM normative_evidence_refs e
            JOIN normative_documents d ON d.document_id=e.document_id
            WHERE e.evidence_status IN ('corroborated','confirmed')
              AND d.evidence_status IN ('corroborated','confirmed')
              AND d.lifecycle_status IN ('active','superseded')
            """
        )
        for linked in linked_rows:
            linked_url = canonical(linked.get("source_url"))
            if linked_url:
                documents_by_url.setdefault(linked_url, {})[
                    str(linked["document_id"])
                ] = f"{linked['identifier']} · {linked['title']}"

        active_sources = 0
        paused_sources = 0
        last_good_sources = 0
        original_asset_sources = 0
        blocked_sources = 0
        manual_sources = 0
        linked_paths = 0
        for item in catalog["items"]:
            item_linked = False
            item_active = False
            item_paused = False
            for source in item["sources"]:
                source_url = canonical(source["url"])
                target = targets_by_url.get(source_url)
                assets = assets_by_url.get(source_url, [])
                linked_document_ids = sorted(documents_by_url.get(source_url, {}))
                available_assets = [
                    asset
                    for asset in assets
                    if asset["availability_status"] == "available"
                ]
                if target and target["status"] in {"active", "active_test"}:
                    monitoring_status = "active"
                    active_sources += 1
                    item_active = True
                    if target.get("last_fetch_status") == "failed":
                        blocked_sources += 1
                elif target and target["status"] == "paused":
                    monitoring_status = "paused"
                    paused_sources += 1
                    item_paused = True
                else:
                    monitoring_status = "not_configured"
                has_last_good_snapshot = bool(
                    target and target.get("last_good_snapshot_id")
                )
                if has_last_good_snapshot:
                    last_good_sources += 1
                if available_assets:
                    original_asset_sources += 1
                if source["capture_mode"] == "manual_query":
                    manual_sources += 1
                if linked_document_ids:
                    item_linked = True
                review_state = manual_review_state(source)
                source.update(
                    {
                        "monitoring_status": monitoring_status,
                        "target_id": target["target_id"] if target else None,
                        "target_name": target["name"] if target else None,
                        "last_fetch_at": target.get("last_fetch_at") if target else None,
                        "last_success_at": target.get("last_success_at") if target else None,
                        "last_fetch_status": target.get("last_fetch_status") if target else None,
                        "last_error_code": (
                            safe_excerpt(target.get("last_error_code") or "", 160)
                            if target
                            else None
                        ),
                        "last_good_snapshot_status": (
                            "available"
                            if has_last_good_snapshot
                            else "not_available"
                        ),
                        "available_original_asset_count": len(available_assets),
                        "linked_document_ids": linked_document_ids,
                        **review_state,
                    }
                )
            if item_linked:
                linked_paths += 1
            item["coverage_status"] = (
                "active"
                if item_active
                else "paused"
                if item_paused
                else "catalog_linked"
                if item_linked
                else "strategy_only"
            )

        source_count = sum(len(item["sources"]) for item in catalog["items"])
        coverage_source_urls = {
            canonical(source["url"])
            for item in catalog["items"]
            for source in item["sources"]
        }
        catalog_source_urls = set(documents_by_url)
        reuse_sources: list[dict[str, Any]] = []
        reuse_active_sources = 0
        reuse_paused_sources = 0
        reuse_last_good_sources = 0
        reuse_original_asset_sources = 0
        reuse_blocked_sources = 0
        reuse_manual_sources = 0
        for candidate in self._normative_catalog_reuse_sources():
            source = dict(candidate["source"])
            source_url = canonical(source["url"])
            target = targets_by_url.get(source_url)
            assets = assets_by_url.get(source_url, [])
            available_assets = [
                asset
                for asset in assets
                if asset["availability_status"] == "available"
            ]
            if target and target["status"] in {"active", "active_test"}:
                monitoring_status = "active"
                reuse_active_sources += 1
                if target.get("last_fetch_status") == "failed":
                    reuse_blocked_sources += 1
            elif target and target["status"] == "paused":
                monitoring_status = "paused"
                reuse_paused_sources += 1
            else:
                monitoring_status = "not_configured"
            has_last_good_snapshot = bool(
                target and target.get("last_good_snapshot_id")
            )
            if has_last_good_snapshot:
                reuse_last_good_sources += 1
            if available_assets:
                reuse_original_asset_sources += 1
            if source["capture_mode"] == "manual_query":
                reuse_manual_sources += 1
            review_state = manual_review_state(source)
            source.update(
                {
                    "monitoring_status": monitoring_status,
                    "target_id": target["target_id"] if target else None,
                    "target_name": target["name"] if target else None,
                    "last_fetch_at": target.get("last_fetch_at") if target else None,
                    "last_success_at": target.get("last_success_at") if target else None,
                    "last_fetch_status": target.get("last_fetch_status") if target else None,
                    "last_error_code": (
                        safe_excerpt(target.get("last_error_code") or "", 160)
                        if target
                        else None
                    ),
                    "last_good_snapshot_status": (
                        "available"
                        if has_last_good_snapshot
                        else "not_available"
                    ),
                    "available_original_asset_count": len(available_assets),
                    "linked_document_ids": candidate["document_ids"],
                    **review_state,
                }
            )
            reuse_sources.append(
                {
                    "gap_id": candidate["gap_id"],
                    **source,
                    "document_ids": candidate["document_ids"],
                    "document_labels": candidate["document_labels"],
                    "evidence_scope": "verified_catalog_reference",
                    "monitoring_strategy_status": (
                        "active"
                        if monitoring_status == "active"
                        else "paused"
                        if monitoring_status == "paused"
                        else "strategy_ready"
                    ),
                    "applicability_status": "unassessed",
                }
            )
        reuse_source_count = len(reuse_sources)
        reuse_automatic_eligible = reuse_source_count - reuse_manual_sources
        reuse_automatic_unconfigured = (
            reuse_automatic_eligible
            - reuse_active_sources
            - reuse_paused_sources
        )
        operational_sources = [
            source
            for item in catalog["items"]
            for source in item["sources"]
        ] + reuse_sources
        manual_review_current_sources = sum(
            source["manual_review_status"] == "current"
            for source in operational_sources
        )
        manual_review_due_sources = sum(
            source["manual_review_status"] == "due"
            for source in operational_sources
        )
        manual_review_not_reviewed_sources = sum(
            source["manual_review_status"] == "not_reviewed"
            for source in operational_sources
        )
        return {
            **catalog,
            "generated_at": now_iso(),
            "summary": {
                "path_count": len(catalog["items"]),
                "official_source_count": source_count,
                "strategy_defined_source_count": source_count,
                "automatic_eligible_source_count": source_count - manual_sources,
                "automatic_monitoring_source_count": active_sources,
                "automatic_unconfigured_source_count": source_count
                - manual_sources
                - active_sources
                - paused_sources,
                "paused_monitoring_source_count": paused_sources,
                "last_good_source_count": last_good_sources,
                "available_original_source_count": original_asset_sources,
                "catalog_linked_path_count": linked_paths,
                "manual_query_source_count": manual_sources,
                "unconfigured_source_count": source_count
                - active_sources
                - paused_sources,
                "operational_source_count": source_count + reuse_source_count,
                "operational_automatic_eligible_source_count": (
                    source_count - manual_sources + reuse_automatic_eligible
                ),
                "operational_automatic_monitoring_source_count": (
                    active_sources + reuse_active_sources
                ),
                "operational_automatic_unconfigured_source_count": (
                    source_count
                    - manual_sources
                    - active_sources
                    - paused_sources
                    + reuse_automatic_unconfigured
                ),
                "operational_paused_monitoring_source_count": (
                    paused_sources + reuse_paused_sources
                ),
                "operational_last_good_source_count": (
                    last_good_sources + reuse_last_good_sources
                ),
                "operational_available_original_source_count": (
                    original_asset_sources + reuse_original_asset_sources
                ),
                "operational_fetch_blocked_source_count": (
                    blocked_sources + reuse_blocked_sources
                ),
                "operational_manual_query_source_count": (
                    manual_sources + reuse_manual_sources
                ),
                "operational_manual_review_current_source_count": (
                    manual_review_current_sources
                ),
                "operational_manual_review_due_source_count": (
                    manual_review_due_sources
                ),
                "operational_manual_review_not_reviewed_source_count": (
                    manual_review_not_reviewed_sources
                ),
            },
            "catalog_reuse": {
                "source_count": len(catalog_source_urls),
                "covered_source_count": len(
                    catalog_source_urls & coverage_source_urls
                ),
                "uncovered_source_count": reuse_source_count,
                "uncovered_document_count": len(
                    {
                        document_id
                        for item in reuse_sources
                        for document_id in item["document_ids"]
                    }
                ),
                "automatic_eligible_source_count": reuse_automatic_eligible,
                "automatic_monitoring_source_count": reuse_active_sources,
                "automatic_unconfigured_source_count": reuse_automatic_unconfigured,
                "paused_monitoring_source_count": reuse_paused_sources,
                "last_good_source_count": reuse_last_good_sources,
                "available_original_source_count": reuse_original_asset_sources,
                "fetch_blocked_source_count": reuse_blocked_sources,
                "manual_query_source_count": reuse_manual_sources,
                "items": reuse_sources,
                "boundary": {
                    "source_reference_reusable": True,
                    "product_applicability_confirmed": False,
                    "automatic_target_creation": False,
                },
            },
            "boundary": {
                "applicability_confirmed": False,
                "automatic_target_creation": False,
                "upstream_write": False,
                "external_write": False,
            },
        }

    def list_normative_documents(
        self,
        *,
        query: Optional[str] = None,
        document_type: Optional[str] = None,
        jurisdiction: Optional[str] = None,
        has_upcoming: Optional[bool] = None,
        limit: int = 100,
        offset: int = 0,
        document_id: Optional[str] = None,
        as_of_date: Optional[date] = None,
        include_aliases: bool = True,
    ) -> dict[str, Any]:
        conditions: list[str] = [
            "d.evidence_status IN ('corroborated','confirmed')",
            "d.lifecycle_status IN ('active','superseded')",
        ]
        parameters: list[Any] = []
        cleaned_query = safe_excerpt(query, 160).strip() if query else ""
        normalized_query = normalize_normative_search_term(cleaned_query)
        query_terms = normative_search_terms(cleaned_query)
        reference_date = as_of_date or datetime.now().astimezone().date()
        reference_day = reference_date.isoformat()

        def search_clause(raw_term: str, normalized_term: str) -> tuple[str, list[Any]]:
            clauses = [
                "EXISTS(SELECT 1 FROM normative_document_aliases alias "
                "WHERE alias.document_id=d.document_id "
                "AND alias.evidence_status IN ('corroborated','confirmed') "
                "AND alias.normalized_alias=?)"
            ]
            values: list[Any] = [normalized_term]
            if len(normalized_term) >= 4:
                clauses.extend(
                    (
                        "d.identifier LIKE ? ESCAPE '\\'",
                        "d.title LIKE ? ESCAPE '\\'",
                        "d.short_title LIKE ? ESCAPE '\\'",
                        "d.issuing_body LIKE ? ESCAPE '\\'",
                        "d.jurisdiction LIKE ? ESCAPE '\\'",
                    )
                )
                literal_value = _literal_like_pattern(raw_term)
                values.extend((literal_value,) * 5)
            return "(" + " OR ".join(clauses) + ")", values

        if document_id:
            conditions.append("d.document_id=?")
            parameters.append(document_id)
        if cleaned_query:
            if not normalized_query:
                conditions.append("0=1")
            else:
                full_clause, full_values = search_clause(
                    cleaned_query, normalized_query
                )
                alternatives = [full_clause]
                search_values = list(full_values)
                if len(query_terms) > 1:
                    term_clauses: list[str] = []
                    term_values: list[Any] = []
                    for raw_term, normalized_term in query_terms:
                        term_clause, values = search_clause(raw_term, normalized_term)
                        term_clauses.append(term_clause)
                        term_values.extend(values)
                    alternatives.append("(" + " AND ".join(term_clauses) + ")")
                    search_values.extend(term_values)
                conditions.append("(" + " OR ".join(alternatives) + ")")
                parameters.extend(search_values)
        if document_type:
            conditions.append("d.document_type=?")
            parameters.append(document_type)
        if jurisdiction:
            conditions.append("d.jurisdiction=?")
            parameters.append(jurisdiction)
        if has_upcoming is not None:
            upcoming_clause = """
                EXISTS(
                    SELECT 1 FROM normative_document_versions upcoming_filter
                    WHERE upcoming_filter.document_id=d.document_id
                      AND upcoming_filter.status IN ('current','original')
                      AND upcoming_filter.evidence_status IN ('corroborated','confirmed')
                      AND COALESCE(
                          upcoming_filter.effective_from,
                          upcoming_filter.publication_date
                      )>?
                )
            """
            conditions.append(upcoming_clause if has_upcoming else f"NOT {upcoming_clause}")
            parameters.append(reference_day)
        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        total = self.database.scalar(
            f"SELECT COUNT(*) FROM normative_documents d{where}", parameters
        )
        search_rank_sql = (
            "CASE WHEN EXISTS(SELECT 1 FROM normative_document_aliases ranked_alias "
            "WHERE ranked_alias.document_id=d.document_id "
            "AND ranked_alias.evidence_status IN ('corroborated','confirmed') "
            "AND ranked_alias.normalized_alias=?) THEN 0 ELSE 1 END AS search_rank,"
            if cleaned_query
            else "0 AS search_rank,"
        )
        rows = self.database.query(
            f"""
            SELECT d.*,
                   {search_rank_sql}
                   v.version_id AS resolved_current_version_id,
                   v.version_label AS current_version_version_label,
                   v.edition AS current_version_edition,
                   v.publication_date AS current_version_publication_date,
                   v.effective_from AS current_version_effective_from,
                   v.status AS current_version_status,
                   v.legal_effect AS current_version_legal_effect,
                   v.source_url AS current_version_source_url,
                   v.amendment_summary AS current_version_amendment_summary,
                   v.evidence_status AS current_version_evidence_status,
                   v.retrieved_at AS current_version_retrieved_at,
                   v.created_at AS current_version_created_at,
                   (SELECT COUNT(*) FROM normative_document_versions versions
                    WHERE versions.document_id=d.document_id
                      AND versions.evidence_status IN ('corroborated','confirmed'))
                       AS version_count,
                   (SELECT COUNT(*) FROM normative_document_versions upcoming
                    WHERE upcoming.document_id=d.document_id
                      AND upcoming.status IN ('current','original')
                      AND upcoming.evidence_status IN ('corroborated','confirmed')
                      AND COALESCE(
                          upcoming.effective_from,
                          upcoming.publication_date
                      )>?)
                       AS upcoming_version_count,
                   (SELECT COUNT(*) FROM normative_clauses clauses
                    WHERE clauses.version_id=v.version_id
                      AND clauses.evidence_status IN ('corroborated','confirmed'))
                       AS clause_count,
                   (SELECT COUNT(*) FROM clause_interpretations interpretations
                    JOIN normative_clauses clauses ON clauses.clause_id=interpretations.clause_id
                    WHERE clauses.version_id=v.version_id
                      AND clauses.evidence_status IN ('corroborated','confirmed')
                      AND interpretations.review_status IN ('draft','reviewed'))
                       AS interpretation_count,
                   (SELECT COUNT(*) FROM normative_clause_texts texts
                    JOIN normative_clauses text_clauses
                      ON text_clauses.clause_id=texts.clause_id
                    WHERE text_clauses.version_id=v.version_id
                      AND text_clauses.evidence_status IN ('corroborated','confirmed'))
                       AS bilingual_clause_count,
                   (SELECT COUNT(*) FROM normative_evidence_refs evidence
                    WHERE evidence.document_id=d.document_id
                      AND evidence.evidence_status IN ('corroborated','confirmed'))
                       AS evidence_count
            FROM normative_documents d
            LEFT JOIN normative_document_versions v ON v.version_id=COALESCE(
                (
                    SELECT effective.version_id
                    FROM normative_document_versions effective
                    WHERE effective.document_id=d.document_id
                      AND effective.status IN ('current','original')
                      AND effective.evidence_status IN ('corroborated','confirmed')
                      AND COALESCE(
                          effective.effective_from,
                          effective.publication_date
                      ) IS NOT NULL
                      AND COALESCE(
                          effective.effective_from,
                          effective.publication_date
                      )<=?
                    ORDER BY COALESCE(
                               effective.effective_from,
                               effective.publication_date,
                               ''
                             ) DESC,
                             effective.created_at DESC,
                             effective.version_id DESC
                    LIMIT 1
                ),
                (
                    SELECT upcoming.version_id
                    FROM normative_document_versions upcoming
                    WHERE upcoming.document_id=d.document_id
                      AND upcoming.status IN ('current','original')
                      AND upcoming.evidence_status IN ('corroborated','confirmed')
                      AND COALESCE(
                          upcoming.effective_from,
                          upcoming.publication_date
                      )>?
                    ORDER BY COALESCE(
                               upcoming.effective_from,
                               upcoming.publication_date
                             ) ASC,
                             upcoming.created_at ASC,
                             upcoming.version_id ASC
                    LIMIT 1
                ),
                (
                    SELECT fallback.version_id
                    FROM normative_document_versions fallback
                    WHERE fallback.version_id=d.current_version_id
                      AND fallback.document_id=d.document_id
                      AND fallback.status IN ('current','original')
                      AND fallback.evidence_status IN ('corroborated','confirmed')
                      AND fallback.effective_from IS NULL
                      AND fallback.publication_date IS NULL
                    LIMIT 1
                )
            )
            {where}
            ORDER BY search_rank,d.jurisdiction,d.identifier
            LIMIT ? OFFSET ?
            """,
            (
                *((normalized_query,) if cleaned_query else ()),
                reference_day,
                reference_day,
                reference_day,
                *parameters,
                limit,
                offset,
            ),
        )
        decoded = [decode_normative_document(row, today=reference_date) for row in rows]
        for item in decoded:
            item["aliases"] = []
            item["matched_aliases"] = []
        aliases_by_document: dict[str, list[dict[str, str]]] = {}
        if include_aliases and decoded:
            placeholders = ",".join("?" for _ in decoded)
            matched_terms = []
            if cleaned_query:
                matched_terms = list(
                    dict.fromkeys(
                        [normalized_query]
                        + [normalized for _, normalized in query_terms]
                    )
                )[:8]
            matched_alias_filter = (
                " OR normalized_alias IN ("
                + ",".join("?" for _ in matched_terms)
                + ")"
                if matched_terms
                else ""
            )
            alias_rows = self.database.query(
                f"""
                WITH ranked_aliases AS (
                    SELECT document_id,alias,normalized_alias,
                           ROW_NUMBER() OVER (
                               PARTITION BY document_id
                               ORDER BY CASE alias_type
                                          WHEN 'identifier' THEN 0
                                          WHEN 'standard_number' THEN 1
                                          WHEN 'abbreviation' THEN 2
                                          WHEN 'certification' THEN 3
                                          WHEN 'common_name' THEN 4
                                          WHEN 'language_variant' THEN 5
                                          WHEN 'market' THEN 6
                                          ELSE 7
                                        END,
                                        alias
                           ) AS alias_rank
                    FROM normative_document_aliases
                    WHERE document_id IN ({placeholders})
                      AND evidence_status IN ('corroborated','confirmed')
                )
                SELECT document_id,alias,normalized_alias,alias_rank
                FROM ranked_aliases
                WHERE alias_rank<=4{matched_alias_filter}
                ORDER BY document_id,alias_rank
                """,
                (
                    *(item["document_id"] for item in decoded),
                    *matched_terms,
                ),
            )
            for alias in alias_rows:
                aliases_by_document.setdefault(alias["document_id"], []).append(alias)
        for item in decoded:
            aliases = aliases_by_document.get(item["document_id"], [])
            item["aliases"] = [
                alias["alias"] for alias in aliases if int(alias["alias_rank"]) <= 4
            ]
            item["matched_aliases"] = [
                alias["alias"]
                for alias in aliases
                if alias["normalized_alias"] in matched_terms
            ][:8]
        catalog_summary = self.database.one(
            """
            SELECT
                (SELECT COUNT(*) FROM normative_documents document
                 WHERE document.evidence_status IN ('corroborated','confirmed')
                   AND document.lifecycle_status IN ('active','superseded')) AS document_count,
                (SELECT COUNT(*) FROM normative_document_versions version
                 JOIN normative_documents document
                   ON document.document_id=version.document_id
                 WHERE version.evidence_status IN ('corroborated','confirmed')
                   AND document.evidence_status IN ('corroborated','confirmed')
                   AND document.lifecycle_status IN ('active','superseded')) AS version_count,
                (SELECT COUNT(*) FROM normative_clauses clause
                 JOIN normative_document_versions version
                   ON version.version_id=clause.version_id
                 JOIN normative_documents document
                   ON document.document_id=version.document_id
                 WHERE clause.evidence_status IN ('corroborated','confirmed')
                   AND version.evidence_status IN ('corroborated','confirmed')
                   AND document.evidence_status IN ('corroborated','confirmed')
                   AND document.lifecycle_status IN ('active','superseded')) AS clause_count,
                (SELECT COUNT(*) FROM normative_evidence_refs evidence
                 JOIN normative_documents document
                   ON document.document_id=evidence.document_id
                 WHERE evidence.evidence_status IN ('corroborated','confirmed')
                   AND document.evidence_status IN ('corroborated','confirmed')
                   AND document.lifecycle_status IN ('active','superseded')) AS evidence_count,
                (SELECT COUNT(DISTINCT document.jurisdiction)
                 FROM normative_documents document
                 WHERE document.evidence_status IN ('corroborated','confirmed')
                   AND document.lifecycle_status IN ('active','superseded')) AS jurisdiction_count
            """
        ) or {}
        catalog_jurisdictions = [
            row["jurisdiction"]
            for row in self.database.query(
                """
                SELECT DISTINCT jurisdiction
                FROM normative_documents
                WHERE evidence_status IN ('corroborated','confirmed')
                  AND lifecycle_status IN ('active','superseded')
                ORDER BY jurisdiction
                """
            )
        ]
        catalog_document_types = [
            row["document_type"]
            for row in self.database.query(
                """
                SELECT DISTINCT document_type
                FROM normative_documents
                WHERE evidence_status IN ('corroborated','confirmed')
                  AND lifecycle_status IN ('active','superseded')
                ORDER BY document_type
                """
            )
        ]
        return {
            "items": decoded,
            "total": int(total or 0),
            "limit": limit,
            "offset": offset,
            "generated_at": now_iso(),
            "resolved_as_of_date": reference_day,
            "as_of_is_future": reference_date > datetime.now().astimezone().date(),
            "catalog_summary": {
                "document_count": int(catalog_summary.get("document_count") or 0),
                "version_count": int(catalog_summary.get("version_count") or 0),
                "clause_count": int(catalog_summary.get("clause_count") or 0),
                "evidence_count": int(catalog_summary.get("evidence_count") or 0),
                "jurisdiction_count": int(catalog_summary.get("jurisdiction_count") or 0),
                "jurisdictions": catalog_jurisdictions,
                "document_types": catalog_document_types,
                "company_sources": self.normative_company_source_summary(),
            },
        }

    def normative_document_detail(
        self,
        document_id: str,
        *,
        version_id: Optional[str] = None,
        as_of_date: Optional[date] = None,
    ) -> dict[str, Any]:
        documents = self.list_normative_documents(
            document_id=document_id,
            limit=1,
            as_of_date=as_of_date,
            include_aliases=False,
        )
        if not documents["items"]:
            raise KeyError("normative_document_not_found")
        document = documents["items"][0]
        reference_date = as_of_date or date.fromisoformat(
            documents["resolved_as_of_date"]
        )
        versions = self.database.query(
            """
            SELECT v.*,
                   (SELECT COUNT(*) FROM normative_clauses clauses
                    WHERE clauses.version_id=v.version_id
                      AND clauses.evidence_status IN ('corroborated','confirmed'))
                       AS clause_count,
                   (SELECT COUNT(*) FROM clause_interpretations interpretations
                    JOIN normative_clauses clauses ON clauses.clause_id=interpretations.clause_id
                    WHERE clauses.version_id=v.version_id
                      AND clauses.evidence_status IN ('corroborated','confirmed')
                      AND interpretations.review_status IN ('draft','reviewed'))
                       AS interpretation_count,
                   (SELECT COUNT(*) FROM normative_original_assets originals
                    WHERE originals.version_id=v.version_id)
                       AS original_asset_count,
                   (SELECT COUNT(*) FROM normative_original_assets originals
                    WHERE originals.version_id=v.version_id
                      AND originals.availability_status='available')
                       AS available_original_count
            FROM normative_document_versions v
            WHERE v.document_id=?
              AND v.evidence_status IN ('corroborated','confirmed')
            ORDER BY CASE v.status WHEN 'current' THEN 0 WHEN 'original' THEN 1 ELSE 2 END,
                     COALESCE(v.effective_from,v.publication_date) DESC,v.created_at DESC
            """,
            (document_id,),
        )
        normalized_versions = []
        for row in versions:
            normalized = {
                **row,
                "clause_count": int(row.get("clause_count") or 0),
                "interpretation_count": int(row.get("interpretation_count") or 0),
                "original_asset_count": int(row.get("original_asset_count") or 0),
                "available_original_count": int(
                    row.get("available_original_count") or 0
                ),
            }
            normalized["temporal_status"] = normative_version_temporal_status(
                normalized,
                current_version_id=document.get("current_version_id"),
                today=reference_date,
            )
            normalized_versions.append(normalized)
        temporal_rank = {
            "current": 0,
            "upcoming": 1,
            "historical": 2,
            "withdrawn": 3,
        }

        def temporal_sort_key(item: dict[str, Any]) -> tuple[int, int, str]:
            raw_date = str(item.get("effective_from") or item.get("publication_date") or "")
            try:
                ordinal = date.fromisoformat(raw_date).toordinal()
            except ValueError:
                ordinal = 0
            chronological_order = (
                ordinal if item["temporal_status"] == "upcoming" else -ordinal
            )
            return (
                temporal_rank.get(item["temporal_status"], 4),
                chronological_order,
                str(item.get("version_id") or ""),
            )

        normalized_versions.sort(
            key=temporal_sort_key
        )
        selected_version_id = version_id or document.get("current_version_id")
        selected_version = next(
            (item for item in normalized_versions if item["version_id"] == selected_version_id),
            None,
        )
        if not selected_version:
            raise KeyError("normative_version_not_found")

        clauses = self.database.query(
            """
            SELECT * FROM normative_clauses
            WHERE version_id=?
              AND evidence_status IN ('corroborated','confirmed')
            ORDER BY sort_order,clause_ref
            """,
            (selected_version_id,),
        )
        interpretations_by_clause: dict[str, list[dict[str, Any]]] = {}
        if clauses:
            placeholders = ",".join("?" for _ in clauses)
            interpretations = self.database.query(
                f"""
                SELECT * FROM clause_interpretations
                WHERE clause_id IN ({placeholders})
                  AND review_status IN ('draft','reviewed')
                ORDER BY clause_id,version_no DESC
                """,
                tuple(clause["clause_id"] for clause in clauses),
            )
            for raw in interpretations:
                interpretation = decode_interpretation(raw)
                interpretations_by_clause.setdefault(interpretation["clause_id"], []).append(
                    interpretation
                )
        normalized_clauses = [
            {
                **clause,
                "interpretation": (
                    interpretations_by_clause.get(clause["clause_id"], [None])[0]
                ),
            }
            for clause in clauses
        ]
        evidence = self.database.query(
            """
            SELECT evidence.* FROM normative_evidence_refs evidence
            WHERE evidence.document_id=?
              AND evidence.evidence_status IN ('corroborated','confirmed')
              AND (
                    (evidence.version_id=? AND (
                        evidence.clause_id IS NULL
                        OR EXISTS(
                            SELECT 1 FROM normative_clauses clause
                            WHERE clause.clause_id=evidence.clause_id
                              AND clause.version_id=?
                              AND clause.evidence_status IN ('corroborated','confirmed')
                        )
                    ))
                    OR (evidence.version_id IS NULL AND evidence.clause_id IS NULL)
                    OR EXISTS(
                        SELECT 1 FROM normative_clauses clause
                        WHERE clause.clause_id=evidence.clause_id
                          AND clause.version_id=?
                          AND clause.evidence_status IN ('corroborated','confirmed')
                    )
                  )
            ORDER BY CASE source_type
                       WHEN 'official_legal_text' THEN 0
                       WHEN 'official_consolidated_text' THEN 1
                       ELSE 2 END,
                     observed_at DESC
            """,
            (
                document_id,
                selected_version_id,
                selected_version_id,
                selected_version_id,
            ),
        )
        document_evidence = [
            item
            for item in evidence
            if item.get("version_id") is None and item.get("clause_id") is None
        ]
        version_evidence = [
            item
            for item in evidence
            if item.get("version_id") == selected_version_id
            and item.get("clause_id") is None
        ]
        clause_evidence = [
            item for item in evidence if item.get("clause_id") is not None
        ]
        related_documents = self.database.query(
            """
            SELECT relation.relation_id,relation.relation_type,
                   'outgoing' AS direction,
                   related.document_id,related.document_type,related.identifier,
                   related.short_title,related.summary,related.official_url,
                   relation.evidence_status,relation.source_url,relation.note
            FROM normative_document_relations relation
            JOIN normative_documents related
              ON related.document_id=relation.to_document_id
            WHERE relation.from_document_id=?
              AND relation.evidence_status IN ('corroborated','confirmed')
              AND related.evidence_status IN ('corroborated','confirmed')
              AND related.lifecycle_status IN ('active','superseded')
            UNION ALL
            SELECT relation.relation_id,relation.relation_type,
                   'incoming' AS direction,
                   related.document_id,related.document_type,related.identifier,
                   related.short_title,related.summary,related.official_url,
                   relation.evidence_status,relation.source_url,relation.note
            FROM normative_document_relations relation
            JOIN normative_documents related
              ON related.document_id=relation.from_document_id
            WHERE relation.to_document_id=?
              AND relation.evidence_status IN ('corroborated','confirmed')
              AND related.evidence_status IN ('corroborated','confirmed')
              AND related.lifecycle_status IN ('active','superseded')
            ORDER BY identifier,relation_id
            """,
            (document_id, document_id),
        )
        gap_codes: list[str] = []
        if not version_evidence:
            gap_codes.append("selected_version_official_evidence_missing")
        if not normalized_clauses:
            gap_codes.append("selected_version_clause_index_missing")
        if document.get("applicability_status") == "unassessed":
            gap_codes.append("product_applicability_unassessed")
        if selected_version.get("temporal_status") == "upcoming":
            gap_codes.append("selected_version_not_effective_as_of_date")
        if selected_version.get("legal_effect") == "documentation_only":
            gap_codes.append("selected_version_is_documentation_only")
        if "selected_version_official_evidence_missing" in gap_codes:
            inspection_status = "evidence_gap"
        elif document.get("applicability_status") == "unassessed":
            inspection_status = "needs_product_scope"
        else:
            inspection_status = "ready_for_professional_review"
        original_assets = self.normative_original_assets_for_version(
            selected_version_id
        )
        return {
            "document": document,
            "selected_version": selected_version,
            "versions": normalized_versions,
            "clauses": normalized_clauses,
            "evidence": evidence,
            "original_assets": original_assets,
            "evidence_groups": {
                "document": document_evidence,
                "selected_version": version_evidence,
                "selected_version_clauses": clause_evidence,
            },
            "related_documents": related_documents,
            "resolved_as_of_date": documents["resolved_as_of_date"],
            "as_of_is_future": documents["as_of_is_future"],
            "inspection_summary": {
                "status": inspection_status,
                "gap_codes": gap_codes,
                "document_evidence_count": len(document_evidence),
                "selected_version_evidence_count": len(version_evidence),
                "selected_version_clause_evidence_count": len(clause_evidence),
                "required_inputs": [
                    {"code": code, "label": input_label}
                    for code, input_label in NORMATIVE_INSPECTION_REQUIRED_INPUTS
                ],
            },
        }

    def normative_clause_detail(
        self, clause_id: str, *, as_of_date: Optional[date] = None
    ) -> dict[str, Any]:
        reference = self.database.one(
            """
            SELECT clauses.clause_id,clauses.version_id,versions.document_id
            FROM normative_clauses clauses
            JOIN normative_document_versions versions ON versions.version_id=clauses.version_id
            JOIN normative_documents documents ON documents.document_id=versions.document_id
            WHERE clauses.clause_id=?
              AND clauses.evidence_status IN ('corroborated','confirmed')
              AND versions.evidence_status IN ('corroborated','confirmed')
              AND documents.evidence_status IN ('corroborated','confirmed')
            """,
            (clause_id,),
        )
        if not reference:
            raise KeyError("normative_clause_not_found")
        detail = self.normative_document_detail(
            reference["document_id"],
            version_id=reference["version_id"],
            as_of_date=as_of_date,
        )
        clause = next(item for item in detail["clauses"] if item["clause_id"] == clause_id)
        interpretations = self.database.query(
            """
            SELECT * FROM clause_interpretations
            WHERE clause_id=?
              AND review_status IN ('draft','reviewed')
            ORDER BY version_no DESC
            """,
            (clause_id,),
        )
        evidence = self.database.query(
            """
            SELECT evidence.*
            FROM normative_evidence_refs evidence
            WHERE evidence.document_id=?
              AND evidence.evidence_status IN ('corroborated','confirmed')
              AND (
                    evidence.clause_id=?
                    OR (evidence.clause_id IS NULL AND evidence.version_id=?)
                    OR (evidence.clause_id IS NULL AND evidence.version_id IS NULL)
                  )
            ORDER BY CASE
                       WHEN evidence.clause_id=? THEN 0
                       WHEN evidence.version_id=? THEN 1
                       ELSE 2
                     END,
                     CASE source_type
                       WHEN 'official_legal_text' THEN 0
                       WHEN 'official_consolidated_text' THEN 1
                       ELSE 2
                     END,
                     observed_at DESC
            """,
            (
                reference["document_id"],
                clause_id,
                reference["version_id"],
                clause_id,
                reference["version_id"],
            ),
        )
        clause_evidence = [
            item for item in evidence if item.get("clause_id") == clause_id
        ]
        version_evidence = [
            item
            for item in evidence
            if item.get("clause_id") is None
            and item.get("version_id") == reference["version_id"]
        ]
        document_evidence = [
            item
            for item in evidence
            if item.get("clause_id") is None and item.get("version_id") is None
        ]
        gap_codes: list[str] = []
        if not clause_evidence:
            gap_codes.append("clause_specific_official_evidence_missing")
        if detail["selected_version"].get("temporal_status") == "upcoming":
            gap_codes.append("selected_version_not_effective_as_of_date")
        return {
            "document": detail["document"],
            "version": detail["selected_version"],
            "clause": clause,
            "interpretations": [decode_interpretation(row) for row in interpretations],
            "evidence": evidence,
            "evidence_groups": {
                "clause": clause_evidence,
                "version": version_evidence,
                "document": document_evidence,
            },
            "gap_codes": gap_codes,
            "resolved_as_of_date": detail["resolved_as_of_date"],
            "as_of_is_future": detail["as_of_is_future"],
        }

    def normative_clause_bilingual_texts(
        self,
        document_id: str,
        *,
        version_id: Optional[str] = None,
        as_of_date: Optional[date] = None,
    ) -> dict[str, Any]:
        """Return the clause-aligned original/Chinese comparison for one document."""

        detail = self.normative_document_detail(
            document_id,
            version_id=version_id,
            as_of_date=as_of_date,
        )
        clauses = detail["clauses"]
        texts_by_clause: dict[str, dict[str, Any]] = {}
        if clauses:
            placeholders = ",".join("?" for _ in clauses)
            rows = self.database.query(
                f"""
                SELECT * FROM normative_clause_texts
                WHERE clause_id IN ({placeholders})
                """,
                tuple(clause["clause_id"] for clause in clauses),
            )
            texts_by_clause = {row["clause_id"]: row for row in rows}
        items: list[dict[str, Any]] = []
        status_counts = {
            "official_chinese": 0,
            "human_verified": 0,
            "machine_reference": 0,
        }
        for clause in clauses:
            text = texts_by_clause.get(clause["clause_id"])
            if not text:
                continue
            status_counts[text["translation_status"]] += 1
            items.append(
                {
                    "clause_id": clause["clause_id"],
                    "clause_ref": clause["clause_ref"],
                    "title": clause["title"],
                    "clause_type": clause["clause_type"],
                    "sort_order": int(clause["sort_order"]),
                    "original_language": text["original_language"],
                    "original_text": text["original_text"],
                    "chinese_text": text["chinese_text"],
                    "translation_status": text["translation_status"],
                    "source_url": text["source_url"],
                    "provenance_note": text["provenance_note"],
                    "updated_at": text["updated_at"],
                }
            )
        display_mode = (
            "chinese_only"
            if items
            and all(
                item["translation_status"] == "official_chinese" for item in items
            )
            else "bilingual"
        )
        return {
            "document": detail["document"],
            "selected_version": detail["selected_version"],
            "items": items,
            "clause_count": len(clauses),
            "bilingual_clause_count": len(items),
            "translation_status_counts": status_counts,
            "display_mode": display_mode,
            "resolved_as_of_date": detail["resolved_as_of_date"],
            "as_of_is_future": detail["as_of_is_future"],
            "boundary": {
                "machine_reference_is_unconfirmed": True,
                "official_source_remains_authoritative": True,
                "applicability_confirmed": False,
                "upstream_write": False,
            },
        }

    def record_normative_clause_text(
        self,
        clause_id: str,
        *,
        original_language: str,
        original_text: str,
        chinese_text: str,
        translation_status: str,
        source_url: str,
        provenance_note: str = "",
        actor: str,
        reason: str,
    ) -> dict[str, Any]:
        """Insert or update one clause-level bilingual text with full audit."""

        actor, reason = clean_control_actor(actor, reason)
        clause = self.database.one(
            """
            SELECT clauses.clause_id,clauses.clause_ref,clauses.version_id
            FROM normative_clauses clauses
            JOIN normative_document_versions versions
              ON versions.version_id=clauses.version_id
            JOIN normative_documents documents
              ON documents.document_id=versions.document_id
            WHERE clauses.clause_id=?
              AND clauses.evidence_status IN ('corroborated','confirmed')
              AND versions.evidence_status IN ('corroborated','confirmed')
              AND documents.evidence_status IN ('corroborated','confirmed')
            """,
            (clause_id,),
        )
        if not clause:
            raise KeyError("normative_clause_not_found")
        if translation_status not in {
            "official_chinese",
            "human_verified",
            "machine_reference",
        }:
            raise ValueError("译文状态必须是官方中文、人工确认或机器参考之一")
        language = str(original_language or "").strip()
        if not 2 <= len(language) <= 20:
            raise ValueError("原文语言标识长度必须在 2-20 字符之间")
        original = str(original_text or "").strip()
        chinese = str(chinese_text or "").strip()
        if not original or len(original) > 20000:
            raise ValueError("原文文本必须为 1-20000 字符")
        if not chinese or len(chinese) > 20000:
            raise ValueError("中文文本必须为 1-20000 字符")
        if translation_status == "official_chinese" and (
            not language.startswith("zh") or chinese != original
        ):
            raise ValueError(
                "官方中文状态要求原文语言为中文且中文列与原文完全一致"
            )
        canonical_url = canonical_https_url(source_url)
        note = safe_excerpt(provenance_note, 2000)
        text_id = stable_id("cwclausetext", clause_id)
        timestamp = now_iso()
        payload = {
            "original_language": language,
            "original_text": original,
            "chinese_text": chinese,
            "translation_status": translation_status,
            "source_url": canonical_url,
            "provenance_note": note,
        }
        with self.database.transaction() as connection:
            existing = connection.execute(
                "SELECT * FROM normative_clause_texts WHERE clause_id=?",
                (clause_id,),
            ).fetchone()
            if existing:
                before = {
                    field: existing[field] for field in payload
                }
                if before == payload:
                    return {
                        "text_id": existing["text_id"],
                        "clause_id": clause_id,
                        "status": "unchanged",
                        **payload,
                    }
                connection.execute(
                    """
                    UPDATE normative_clause_texts
                    SET original_language=?,original_text=?,chinese_text=?,
                        translation_status=?,source_url=?,provenance_note=?,
                        updated_at=?
                    WHERE clause_id=?
                    """,
                    (
                        language,
                        original,
                        chinese,
                        translation_status,
                        canonical_url,
                        note,
                        timestamp,
                        clause_id,
                    ),
                )
                result_status = "updated"
                result_text_id = existing["text_id"]
                audit_before = {
                    "translation_status": before["translation_status"],
                    "content_hash": hashlib.sha256(
                        json_dump(before).encode("utf-8")
                    ).hexdigest(),
                }
            else:
                connection.execute(
                    """
                    INSERT INTO normative_clause_texts(
                        text_id,clause_id,original_language,original_text,
                        chinese_text,translation_status,source_url,
                        provenance_note,created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        text_id,
                        clause_id,
                        language,
                        original,
                        chinese,
                        translation_status,
                        canonical_url,
                        note,
                        timestamp,
                        timestamp,
                    ),
                )
                result_status = "created"
                result_text_id = text_id
                audit_before = {}
            self.database.audit(
                stable_id("cwaudit", "normative_clause_text", clause_id, timestamp),
                "normative_clause_text_recorded",
                actor,
                "normative_clause",
                clause_id,
                audit_before,
                {
                    "text_id": result_text_id,
                    "translation_status": translation_status,
                    "content_hash": hashlib.sha256(
                        json_dump(payload).encode("utf-8")
                    ).hexdigest(),
                },
                {"reason": reason},
                connection=connection,
            )
        return {
            "text_id": result_text_id,
            "clause_id": clause_id,
            "status": result_status,
            **payload,
        }

    def test_fetch(self, target_id: str, run_id: str) -> dict[str, Any]:
        return fetch_target(self.database, self.paths, target_id, run_id)

    def list_changes(self, limit: int = 100, offset: int = 0) -> dict[str, Any]:
        rows = self.database.query(
            """
            SELECT e.*,t.name AS target_name,t.canonical_url,s.name AS source_name
            FROM change_events e
            JOIN monitor_targets t ON t.target_id=e.target_id
            JOIN source_entities s ON s.source_id=t.source_id
            ORDER BY e.created_at DESC LIMIT ? OFFSET ?
            """,
            (limit, offset),
        )
        total = self.database.scalar("SELECT COUNT(*) FROM change_events")
        return {"items": rows, "total": int(total or 0), "limit": limit, "offset": offset}

    def weekly_digest(self, week_start: Optional[str] = None) -> dict[str, Any]:
        start_date, start, end = weekly_window(week_start)
        start_iso = start.isoformat(timespec="seconds")
        end_iso = end.isoformat(timespec="seconds")
        rows = self.database.query(
            """
            WITH ranked_notifications AS (
                SELECT n.*,
                       ROW_NUMBER() OVER (
                           PARTITION BY n.event_id
                           ORDER BY n.created_at DESC,n.notification_id DESC
                       ) AS row_number
                FROM notifications n
            )
            SELECT e.event_id,e.severity,e.summary,e.status,e.simulation,e.created_at,
                   t.name AS target_name,t.canonical_url,s.name AS source_name,
                   n.notification_id,n.status AS notification_status,
                   COALESCE((
                       SELECT COUNT(*) FROM notification_reviews r
                       WHERE r.notification_id=n.notification_id
                   ),0) AS notification_review_count
            FROM change_events e
            JOIN monitor_targets t ON t.target_id=e.target_id
            JOIN source_entities s ON s.source_id=t.source_id
            LEFT JOIN ranked_notifications n
              ON n.event_id=e.event_id AND n.row_number=1
            WHERE e.created_at >= ? AND e.created_at < ?
            ORDER BY e.created_at DESC,e.event_id
            LIMIT 201
            """,
            (start_iso, end_iso),
        )
        candidates: list[dict[str, Any]] = []
        for row in rows[:200]:
            blockers: list[dict[str, str]] = []
            if bool(row["simulation"]):
                blockers.append(
                    {
                        "code": "controlled_simulation",
                        "label": "受控演练事件不能进入周摘要候选",
                    }
                )
            if row["status"] == "pending_review":
                blockers.append(
                    {
                        "code": "event_review_required",
                        "label": "变化事件尚未完成人工有效性研判",
                    }
                )
            elif row["status"] not in WEEKLY_CHANGE_ELIGIBLE_STATUSES:
                blockers.append(
                    {
                        "code": "event_excluded_by_review",
                        "label": f"人工研判状态 {safe_excerpt(row['status'], 40)} 不进入摘要候选",
                    }
                )
            candidates.append(
                {
                    "event_id": row["event_id"],
                    "severity": safe_excerpt(row["severity"], 40),
                    "summary": safe_excerpt(row["summary"], 1000),
                    "status": safe_excerpt(row["status"], 40),
                    "simulation": bool(row["simulation"]),
                    "created_at": row["created_at"],
                    "source_name": safe_excerpt(row["source_name"], 240),
                    "target_name": safe_excerpt(row["target_name"], 240),
                    "source_url": row["canonical_url"],
                    "notification_id": row["notification_id"],
                    "notification_status": row["notification_status"],
                    "notification_review_count": int(
                        row["notification_review_count"] or 0
                    ),
                    "eligible_for_digest": not blockers,
                    "eligibility_blockers": blockers,
                }
            )

        with self.database.connect() as connection:
            total_changes, eligible_changes = _weekly_change_summary(
                connection, start_iso, end_iso
            )
        notification_summary = self.database.one(
            """
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN n.status='reviewed' THEN 1 ELSE 0 END) AS reviewed,
                   SUM(CASE WHEN n.status='approved' THEN 1 ELSE 0 END) AS approved,
                   SUM(CASE WHEN n.status='rejected' THEN 1 ELSE 0 END) AS rejected
            FROM notifications n
            JOIN change_events e ON e.event_id=n.event_id
            WHERE e.created_at >= ? AND e.created_at < ?
            """,
            (start_iso, end_iso),
        ) or {}
        run_summary = self.database.one(
            """
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN status='success' THEN 1 ELSE 0 END) AS success,
                   SUM(CASE WHEN status='partial' THEN 1 ELSE 0 END) AS partial,
                   SUM(CASE WHEN status='failed' THEN 1 ELSE 0 END) AS failed,
                   SUM(CASE WHEN status='blocked' THEN 1 ELSE 0 END) AS blocked,
                   SUM(CASE WHEN json_valid(receipt_json)
                                  AND COALESCE(json_extract(receipt_json,'$.external_writes'),0) > 0
                            THEN 1 ELSE 0 END) AS external_write_detected
            FROM ingest_runs
            WHERE started_at >= ? AND started_at < ?
            """,
            (start_iso, end_iso),
        ) or {}
        active_sources = int(
            self.database.scalar(
                "SELECT COUNT(*) FROM source_entities WHERE status IN ('active_test','active')"
            )
            or 0
        )
        active_targets = int(
            self.database.scalar(
                """
                SELECT COUNT(*) FROM monitor_targets t
                JOIN source_entities s ON s.source_id=t.source_id
                WHERE t.status IN ('active_test','active')
                  AND s.status IN ('active_test','active')
                """
            )
            or 0
        )
        connectors = self.database.query(
            """
            SELECT status,coverage_status,checked_at
            FROM connector_registry ORDER BY connector_id
            """
        )
        connector_coverage = (
            "available"
            if connectors
            and all(item["coverage_status"] == "available" for item in connectors)
            else "partial"
        )
        latest_connector_check = max(
            (str(item.get("checked_at") or "") for item in connectors), default=""
        )
        if total_changes == 0:
            status = "empty"
        elif eligible_changes == 0:
            status = "no_eligible_changes"
        elif eligible_changes < total_changes:
            status = "ready_with_exclusions"
        else:
            status = "ready"
        return {
            "schema": "compliance-watch-weekly-digest/v1",
            "status": status,
            "generated_at": now_iso(),
            "window": {
                "week_start": start_date.isoformat(),
                "week_end": (end.date() - timedelta(days=1)).isoformat(),
                "start_at": start_iso,
                "end_at_exclusive": end_iso,
            },
            "summary": {
                "change_events": total_changes,
                "eligible_change_events": eligible_changes,
                "excluded_change_events": total_changes - eligible_changes,
                "notifications": int(notification_summary.get("total") or 0),
                "notifications_reviewed": int(
                    notification_summary.get("reviewed") or 0
                ),
                "notifications_approved": int(
                    notification_summary.get("approved") or 0
                ),
                "notifications_rejected": int(
                    notification_summary.get("rejected") or 0
                ),
            },
            "monitoring": {
                "active_sources": active_sources,
                "active_targets": active_targets,
                "connector_count": len(connectors),
                "connector_coverage": connector_coverage,
                "latest_connector_check_at": latest_connector_check or None,
            },
            "runs": {
                "total": int(run_summary.get("total") or 0),
                "success": int(run_summary.get("success") or 0),
                "partial": int(run_summary.get("partial") or 0),
                "failed": int(run_summary.get("failed") or 0),
                "blocked": int(run_summary.get("blocked") or 0),
                "external_write_detected": int(
                    run_summary.get("external_write_detected") or 0
                ),
            },
            "items": candidates,
            "candidate_pool_truncated": total_changes > 200,
            "boundary": {
                "upstream_write": False,
                "external_write": False,
                "dispatch_available": False,
                "automatic_ranking": False,
                "persisted": False,
            },
            "boundary_notice": (
                "周摘要只聚合本机变化、通知审核和运行事实；候选顺序由人工选择，"
                "预览不持久化、不发送，也不构成法规适用性或产品影响结论。"
            ),
        }

    def weekly_digest_preview(
        self, week_start: Optional[str], selected_event_ids: list[str]
    ) -> dict[str, Any]:
        if not 1 <= len(selected_event_ids) <= 5:
            raise ValueError("周摘要预览必须选择 1 至 5 个变化事件")
        if len(set(selected_event_ids)) != len(selected_event_ids):
            raise ValueError("周摘要预览不能重复选择同一变化事件")
        digest = self.weekly_digest(week_start)
        candidate_by_id = {item["event_id"]: item for item in digest["items"]}
        if any(event_id not in candidate_by_id for event_id in selected_event_ids):
            raise ValueError("所选变化事件不属于当前周或不在有界候选池中")
        selected = [candidate_by_id[event_id] for event_id in selected_event_ids]
        if any(not item["eligible_for_digest"] for item in selected):
            raise ValueError("所选变化事件尚未通过本地周摘要候选门")
        preview_payload = {
            "schema": "compliance-watch-weekly-digest-preview/v1",
            "title": (
                f"法规监控周摘要 · {digest['window']['week_start']} 至 "
                f"{digest['window']['week_end']}"
            ),
            "window": digest["window"],
            "items": selected,
            "operational_summary": {
                "monitoring": digest["monitoring"],
                "runs": digest["runs"],
            },
            "boundary_notice": digest["boundary_notice"],
        }
        return {
            **preview_payload,
            "content_hash": hashlib.sha256(
                json_dump(preview_payload).encode("utf-8")
            ).hexdigest(),
            "generated_at": now_iso(),
            "selected_count": len(selected),
            "boundary": digest["boundary"],
        }

    @staticmethod
    def _weekly_monitoring_review_snapshot(
        connection: Any, week_start: Optional[str]
    ) -> tuple[dict[str, Any], str]:
        start_date, start, end = weekly_window(week_start)
        start_iso = start.isoformat(timespec="seconds")
        end_iso = end.isoformat(timespec="seconds")
        target_rows = [
            dict(row)
            for row in connection.execute(
                """
                SELECT t.target_id,t.source_id,t.current_version,t.updated_at,
                       s.updated_at AS source_updated_at
                FROM monitor_targets t
                JOIN source_entities s ON s.source_id=t.source_id
                WHERE t.status IN ('active_test','active')
                  AND s.status IN ('active_test','active')
                ORDER BY t.target_id
                """
            ).fetchall()
        ]
        source_ids = sorted({str(row["source_id"]) for row in target_rows})
        target_ids = [str(row["target_id"]) for row in target_rows]

        latest_run_row = connection.execute(
            """
            SELECT run_id,started_at,completed_at,status,receipt_json
            FROM ingest_runs
            WHERE mode='monitor'
              AND completed_at<>''
              AND started_at >= ? AND started_at < ?
              AND json_valid(receipt_json)
              AND json_extract(receipt_json,'$.execution_mode')='monitor'
              AND COALESCE(json_extract(receipt_json,'$.simulate_change_requested'),0)=0
            ORDER BY started_at DESC,run_id DESC
            LIMIT 1
            """,
            (start_iso, end_iso),
        ).fetchone()
        latest_run: Optional[dict[str, Any]] = None
        full_scope_coverage = False
        if latest_run_row:
            run_row = dict(latest_run_row)
            receipt = json_load(run_row.pop("receipt_json"), {})
            if not isinstance(receipt, dict):
                receipt = {}
            fetch_rows = [
                dict(row)
                for row in connection.execute(
                    """
                    SELECT target_id,status
                    FROM fetch_runs
                    WHERE run_id=?
                    ORDER BY target_id
                    """,
                    (run_row["run_id"],),
                ).fetchall()
            ]
            fetched_target_ids = sorted(
                {str(row["target_id"]) for row in fetch_rows}
            )
            successful_target_ids = sorted(
                {
                    str(row["target_id"])
                    for row in fetch_rows
                    if row["status"] == "success"
                }
            )
            failed_target_ids = sorted(
                {
                    str(row["target_id"])
                    for row in fetch_rows
                    if row["status"] != "success"
                }
            )
            targets_planned = _bounded_run_integer(receipt.get("targets_planned"))
            targets_checked = _bounded_run_integer(receipt.get("targets_checked"))
            fetch_success = _bounded_run_integer(receipt.get("fetch_success"))
            fetch_failed = _bounded_run_integer(receipt.get("fetch_failed"))
            external_writes = _bounded_run_integer(receipt.get("external_writes"))
            try:
                run_completed_at = datetime.fromisoformat(
                    str(run_row["completed_at"])
                )
                scope_unchanged_since_run = all(
                    datetime.fromisoformat(str(row["updated_at"]))
                    <= run_completed_at
                    and datetime.fromisoformat(str(row["source_updated_at"]))
                    <= run_completed_at
                    for row in target_rows
                )
            except (TypeError, ValueError):
                scope_unchanged_since_run = False
            full_scope_coverage = bool(target_ids) and (
                run_row["status"] == "success"
                and targets_planned == len(target_ids)
                and targets_checked == len(target_ids)
                and fetch_success == len(target_ids)
                and fetch_failed == 0
                and fetched_target_ids == target_ids
                and successful_target_ids == target_ids
                and not failed_target_ids
                and scope_unchanged_since_run
            )
            latest_run = {
                **run_row,
                "targets_planned": targets_planned,
                "targets_checked": targets_checked,
                "fetch_success": fetch_success,
                "fetch_failed": fetch_failed,
                "external_writes": external_writes,
                "fetched_target_ids": fetched_target_ids,
                "successful_target_ids": successful_target_ids,
                "failed_target_ids": failed_target_ids,
                "scope_unchanged_since_run": scope_unchanged_since_run,
                "full_scope_coverage": full_scope_coverage,
            }

        change_events, eligible_change_events = _weekly_change_summary(
            connection, start_iso, end_iso
        )
        change_facts_hash = _weekly_change_facts_hash(
            connection, start_iso, end_iso
        )
        window_external_writes = int(
            connection.execute(
                """
                SELECT COALESCE(SUM(
                    CASE WHEN json_valid(receipt_json)
                              AND COALESCE(json_extract(receipt_json,'$.external_writes'),0)>0
                         THEN 1 ELSE 0 END
                ),0)
                FROM ingest_runs
                WHERE started_at >= ? AND started_at < ?
                """,
                (start_iso, end_iso),
            ).fetchone()[0]
            or 0
        )

        blockers: list[dict[str, str]] = []
        if not target_ids:
            blockers.append(
                {
                    "code": "monitoring_scope_empty",
                    "label": "当前没有已激活的法规监控目标",
                }
            )
        if latest_run is None:
            blockers.append(
                {
                    "code": "real_monitor_run_missing",
                    "label": "本周尚无非演练的真实监控运行",
                }
            )
        elif not full_scope_coverage:
            blockers.append(
                {
                    "code": "latest_run_incomplete",
                    "label": "本周最新真实运行未成功覆盖当前全部监控目标",
                }
            )
        if change_events:
            blockers.append(
                {
                    "code": "change_events_present",
                    "label": f"本周已记录 {change_events} 个变化事件，需要逐项处理",
                }
            )
        if eligible_change_events:
            blockers.append(
                {
                    "code": "eligible_changes_present",
                    "label": f"其中 {eligible_change_events} 个变化仍可进入人工回顾",
                }
            )
        latest_external_writes = int(
            (latest_run or {}).get("external_writes") or 0
        )
        if latest_external_writes or window_external_writes:
            blockers.append(
                {
                    "code": "external_write_detected",
                    "label": "本周运行记录中检测到外部写入，不能记录无变化结论",
                }
            )

        snapshot = {
            "schema": "compliance-watch-weekly-monitoring-coverage-snapshot/v1",
            "window": {
                "week_start": start_date.isoformat(),
                "week_end": (end.date() - timedelta(days=1)).isoformat(),
                "start_at": start_iso,
                "end_at_exclusive": end_iso,
            },
            "scope": {
                "active_source_count": len(source_ids),
                "active_target_count": len(target_ids),
                "source_ids": source_ids,
                "targets": [
                    {
                        "target_id": str(row["target_id"]),
                        "source_id": str(row["source_id"]),
                        "target_version": int(row["current_version"]),
                        "target_updated_at": str(row["updated_at"]),
                        "source_updated_at": str(row["source_updated_at"]),
                    }
                    for row in target_rows
                ],
            },
            "latest_real_run": latest_run,
            "changes": {
                "change_events": change_events,
                "eligible_change_events": eligible_change_events,
                "change_facts_hash": change_facts_hash,
            },
            "external_write_runs": window_external_writes,
            "eligibility": {
                "no_change_allowed": not blockers,
                "blockers": blockers,
            },
        }
        snapshot_hash = hashlib.sha256(
            json_dump(snapshot).encode("utf-8")
        ).hexdigest()
        return snapshot, snapshot_hash

    @staticmethod
    def _weekly_monitoring_review_response(
        connection: Any,
        snapshot: dict[str, Any],
        snapshot_hash: str,
    ) -> dict[str, Any]:
        review_row = connection.execute(
            """
            SELECT * FROM weekly_monitoring_reviews
            WHERE week_start=?
            """,
            (snapshot["window"]["week_start"],),
        ).fetchone()
        review = dict(review_row) if review_row else None
        version_rows = []
        if review:
            review["snapshot_status"] = (
                "current"
                if review["coverage_snapshot_hash"] == snapshot_hash
                else "stale"
            )
            version_rows = connection.execute(
                """
                SELECT version_id,review_id,version_no,week_start,outcome,
                       review_summary,coverage_gap,next_action,
                       coverage_snapshot_hash,changed_by,reason,created_at
                FROM weekly_monitoring_review_versions
                WHERE review_id=?
                ORDER BY version_no DESC
                LIMIT 50
                """,
                (review["review_id"],),
            ).fetchall()
        versions: list[dict[str, Any]] = []
        for raw in version_rows:
            version = dict(raw)
            version["snapshot_status"] = (
                "current"
                if version["coverage_snapshot_hash"] == snapshot_hash
                else "stale"
            )
            versions.append(version)
        return {
            "schema": "compliance-watch-weekly-monitoring-review/v1",
            "generated_at": now_iso(),
            "coverage_snapshot_hash": snapshot_hash,
            "coverage_snapshot": snapshot,
            "review": review,
            "versions": versions,
            "boundary": {
                "automatic_no_change": False,
                "regulatory_applicability_confirmed": False,
                "dispatch_available": False,
                "actor_label_is_authentication": False,
                "persisted": True,
                "upstream_write": False,
                "external_write": False,
            },
        }

    def weekly_monitoring_review(
        self, week_start: Optional[str] = None
    ) -> dict[str, Any]:
        with self.database.connect() as connection:
            snapshot, snapshot_hash = self._weekly_monitoring_review_snapshot(
                connection, week_start
            )
            return self._weekly_monitoring_review_response(
                connection, snapshot, snapshot_hash
            )

    def save_weekly_monitoring_review(
        self,
        *,
        week_start: Optional[str],
        outcome: str,
        review_summary: str,
        coverage_gap: str,
        next_action: str,
        expected_version: Optional[int],
        expected_coverage_snapshot_hash: str,
        reviewer: str,
        reason: str,
        confirm_current_coverage_reviewed: bool,
        acknowledge_review_only_no_send_or_applicability: bool,
    ) -> dict[str, Any]:
        reviewer, reason = clean_control_actor(reviewer, reason)
        if outcome not in {"no_change_reviewed", "followup_required"}:
            raise ValueError("周度监控覆盖复核结论无效")
        summary = safe_excerpt(review_summary, 1000)
        gap = safe_excerpt(coverage_gap, 1000)
        action = safe_excerpt(next_action, 1000)
        if len(summary) < 8:
            raise ValueError("复核摘要至少需要 8 个字符")
        if not (
            confirm_current_coverage_reviewed
            and acknowledge_review_only_no_send_or_applicability
        ):
            raise ValueError("保存前必须核对当前覆盖范围并确认本动作不发送或确认法规适用性")
        if outcome == "followup_required" and (len(gap) < 4 or len(action) < 4):
            raise ValueError("需要后续跟进时必须说明覆盖缺口和下一步")
        if outcome == "no_change_reviewed" and gap:
            raise ValueError("记录未发现需处理变化时不能同时声明覆盖缺口")
        if not re.fullmatch(r"[0-9a-f]{64}", expected_coverage_snapshot_hash):
            raise ValueError("覆盖快照已失效，请刷新后重新核对")

        timestamp = now_iso()
        week_value = weekly_window(week_start)[0].isoformat()
        with self.database.transaction() as connection:
            snapshot, snapshot_hash = self._weekly_monitoring_review_snapshot(
                connection, week_value
            )
            if snapshot_hash != expected_coverage_snapshot_hash:
                raise ValueError("监控范围或运行证据已变化，请刷新后重新核对")
            if (
                outcome == "no_change_reviewed"
                and not snapshot["eligibility"]["no_change_allowed"]
            ):
                labels = "；".join(
                    blocker["label"]
                    for blocker in snapshot["eligibility"]["blockers"]
                )
                raise ValueError(f"当前不能记录未发现需处理变化：{labels}")

            existing_row = connection.execute(
                """
                SELECT * FROM weekly_monitoring_reviews
                WHERE week_start=?
                """,
                (week_value,),
            ).fetchone()
            existing = dict(existing_row) if existing_row else None
            payload = {
                "outcome": outcome,
                "review_summary": summary,
                "coverage_gap": gap,
                "next_action": action,
                "coverage_snapshot_hash": snapshot_hash,
            }
            if existing:
                current_payload = {key: existing[key] for key in payload}
                exact_retry = (
                    current_payload == payload
                    and existing["reviewer"] == reviewer
                    and existing["reason"] == reason
                )
                if exact_retry:
                    return self._weekly_monitoring_review_response(
                        connection, snapshot, snapshot_hash
                    )
                if expected_version != int(existing["current_version"]):
                    raise ValueError("周度监控复核版本已变化，请刷新后再保存")
                review_id = str(existing["review_id"])
                version_no = int(existing["current_version"]) + 1
                created_at = str(existing["created_at"])
                before = current_payload
            else:
                if expected_version is not None:
                    raise ValueError("当前周尚无覆盖复核，不能提交历史版本")
                review_id = stable_id("cwweekreview", week_value)
                version_no = 1
                created_at = timestamp
                before = {}

            version_id = stable_id(
                "cwweekreviewv",
                review_id,
                version_no,
                snapshot_hash,
                json_dump(payload),
                reviewer,
                reason,
            )
            connection.execute(
                """
                INSERT INTO weekly_monitoring_review_versions(
                    version_id,review_id,version_no,week_start,outcome,
                    review_summary,coverage_gap,next_action,
                    coverage_snapshot_hash,coverage_snapshot_json,
                    changed_by,reason,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    version_id,
                    review_id,
                    version_no,
                    week_value,
                    outcome,
                    summary,
                    gap,
                    action,
                    snapshot_hash,
                    json_dump(snapshot),
                    reviewer,
                    reason,
                    timestamp,
                ),
            )
            if existing:
                connection.execute(
                    """
                    UPDATE weekly_monitoring_reviews SET
                        outcome=?,review_summary=?,coverage_gap=?,next_action=?,
                        reviewer=?,reason=?,coverage_snapshot_hash=?,
                        current_version_id=?,current_version=?,updated_at=?
                    WHERE review_id=? AND week_start=?
                    """,
                    (
                        outcome,
                        summary,
                        gap,
                        action,
                        reviewer,
                        reason,
                        snapshot_hash,
                        version_id,
                        version_no,
                        timestamp,
                        review_id,
                        week_value,
                    ),
                )
            else:
                connection.execute(
                    """
                    INSERT INTO weekly_monitoring_reviews(
                        review_id,week_start,outcome,review_summary,coverage_gap,
                        next_action,reviewer,reason,coverage_snapshot_hash,
                        current_version_id,current_version,created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        review_id,
                        week_value,
                        outcome,
                        summary,
                        gap,
                        action,
                        reviewer,
                        reason,
                        snapshot_hash,
                        version_id,
                        version_no,
                        created_at,
                        timestamp,
                    ),
                )
            audit_before = (
                {
                    "outcome": before["outcome"],
                    "coverage_snapshot_hash": before["coverage_snapshot_hash"],
                    "content_hash": hashlib.sha256(
                        json_dump(
                            {
                                key: before[key]
                                for key in (
                                    "review_summary",
                                    "coverage_gap",
                                    "next_action",
                                )
                            }
                        ).encode("utf-8")
                    ).hexdigest(),
                }
                if before
                else {}
            )
            audit_after = {
                "outcome": outcome,
                "coverage_snapshot_hash": snapshot_hash,
                "content_hash": hashlib.sha256(
                    json_dump(
                        {
                            "review_summary": summary,
                            "coverage_gap": gap,
                            "next_action": action,
                        }
                    ).encode("utf-8")
                ).hexdigest(),
            }
            self.database.audit(
                stable_id(
                    "cwaudit", "weekly_monitoring_review_saved", version_id
                ),
                "weekly_monitoring_review_saved",
                reviewer,
                "weekly_monitoring_review",
                review_id,
                audit_before,
                audit_after,
                {
                    "reason_hash": hashlib.sha256(
                        reason.encode("utf-8")
                    ).hexdigest(),
                    "week_start": week_value,
                    "review_version": version_no,
                    "coverage_snapshot_hash": snapshot_hash,
                    "automatic_no_change": False,
                    "regulatory_applicability_confirmed": False,
                    "dispatch_available": False,
                    "upstream_write": False,
                    "external_write": False,
                },
                connection=connection,
            )
            response = self._weekly_monitoring_review_response(
                connection, snapshot, snapshot_hash
            )
        return response

    def change_detail(self, event_id: str) -> dict[str, Any]:
        event = self.database.one(
            """
            SELECT e.*,t.name AS target_name,t.canonical_url,s.name AS source_name
            FROM change_events e
            JOIN monitor_targets t ON t.target_id=e.target_id
            JOIN source_entities s ON s.source_id=t.source_id
            WHERE e.event_id=?
            """,
            (event_id,),
        )
        if not event:
            raise KeyError("change_event_not_found")
        event["fragments"] = self.database.query(
            "SELECT * FROM change_fragments WHERE event_id=? ORDER BY fragment_order",
            (event_id,),
        )
        interpretation = self.database.one(
            "SELECT * FROM ai_interpretation_versions WHERE event_id=? ORDER BY version_no DESC LIMIT 1",
            (event_id,),
        )
        if interpretation:
            for source, target in (
                ("facts_json", "facts"),
                ("potential_impact_json", "potential_impact"),
                ("uncertainties_json", "uncertainties"),
                ("human_review_json", "human_review"),
            ):
                interpretation[target] = json_load(interpretation.pop(source), [])
        event["interpretation"] = interpretation
        event["reviews"] = self.database.query(
            "SELECT review_id,status,reviewer,note,created_at FROM event_reviews WHERE event_id=? ORDER BY created_at DESC",
            (event_id,),
        )
        return event

    def review_change(self, event_id: str, status: str, reviewer: str, note: str) -> dict[str, Any]:
        allowed = {"valid_update", "false_positive", "not_applicable", "watch", "needs_followup", "closed"}
        if status not in allowed:
            raise ValueError("不支持的人工研判状态")
        before = self.change_detail(event_id)
        timestamp = now_iso()
        review_id = stable_id("cwreview", event_id, reviewer, status, timestamp)
        with self.database.transaction() as connection:
            connection.execute(
                "INSERT INTO event_reviews(review_id,event_id,status,reviewer,note,created_at) VALUES(?,?,?,?,?,?)",
                (review_id, event_id, status, safe_excerpt(reviewer, 120), safe_excerpt(note, 1000), timestamp),
            )
            connection.execute("UPDATE change_events SET status=? WHERE event_id=?", (status, event_id))
        self.database.audit(
            stable_id("cwaudit", "event_review", review_id),
            "event_review",
            safe_excerpt(reviewer, 120),
            "change_event",
            event_id,
            {"status": before["status"]},
            {"status": status, "review_id": review_id},
            {"note_hash": hashlib.sha256(note.encode("utf-8")).hexdigest()},
        )
        return self.change_detail(event_id)

    def preview_notification(self, event_id: str) -> dict[str, Any]:
        preview = notification_preview(self.database, self.paths, event_id)
        detail = self.notification_detail(preview["notification_id"])
        detail["markdown"] = preview["markdown"]
        return detail

    def notification_detail(self, notification_id: str) -> dict[str, Any]:
        notification = self.database.one(
            """
            SELECT n.*,e.status AS event_review_status,e.simulation,e.severity,
                   e.summary,t.name AS target_name,s.name AS source_name
            FROM notifications n
            JOIN change_events e ON e.event_id=n.event_id
            JOIN monitor_targets t ON t.target_id=e.target_id
            JOIN source_entities s ON s.source_id=t.source_id
            WHERE n.notification_id=?
            """,
            (notification_id,),
        )
        if not notification:
            raise KeyError("notification_not_found")
        notification["receipt"] = json_load(notification.pop("receipt_json"), {})
        notification["reviews"] = self.database.query(
            """
            SELECT review_id,status,reviewer,note,payload_hash,created_at
            FROM notification_reviews
            WHERE notification_id=? ORDER BY created_at ASC,review_id ASC
            """,
            (notification_id,),
        )
        target_registry = notification_target_registry(self.paths)
        notification["outbox_targets"] = (
            target_registry["targets"] if target_registry["config_valid"] else []
        )
        notification["outboxes"] = self.database.query(
            """
            SELECT outbox_id,target_id,target_label,channel,payload_hash,
                   target_config_fingerprint,target_config_version,status,
                   current_version,prepared_by,created_at,updated_at
            FROM notification_outbox
            WHERE notification_id=?
            ORDER BY created_at DESC,outbox_id DESC
            LIMIT 50
            """,
            (notification_id,),
        )
        notification["outbox_config"] = {
            "schema_version": target_registry["schema_version"],
            "config_version": target_registry["config_version"],
            "delivery_enabled": target_registry["delivery_enabled"],
            "config_valid": target_registry["config_valid"],
            "reason_codes": target_registry["reason_codes"],
        }
        notification["external_write"] = False
        notification["dispatch_available"] = False
        return notification

    def review_notification(
        self,
        notification_id: str,
        *,
        status: str,
        reviewer: str,
        note: str,
        payload_hash: str,
    ) -> dict[str, Any]:
        notification = self.notification_detail(notification_id)
        if payload_hash != notification["content_hash"]:
            raise ValueError("通知内容哈希已变化，请重新打开预览后再审核")
        if status not in {"reviewed", "approved", "rejected"}:
            raise ValueError("不支持的通知审核状态")
        reviewer_label = safe_excerpt(reviewer, 120)
        review_note = safe_excerpt(note, 1000)
        if len(reviewer_label) < 2 or len(review_note) < 4:
            raise ValueError("审核人标识或审核说明过短")
        if notification["status"] == status:
            return notification

        allowed_transitions = {
            "previewed": {"reviewed", "rejected"},
            "reviewed": {"approved", "rejected"},
            "approved": set(),
            "rejected": set(),
        }
        if status not in allowed_transitions.get(notification["status"], set()):
            raise ValueError(
                f"通知状态不能从 {notification['status']} 直接迁移到 {status}"
            )
        if status == "reviewed" and notification["event_review_status"] not in {
            "valid_update",
            "needs_followup",
            "watch",
        }:
            raise ValueError("变化事件尚未完成有效性研判，不能复核通知")
        if status == "approved":
            if notification["simulation"]:
                raise ValueError("受控演练通知不能批准")
            if notification["event_review_status"] not in {
                "valid_update",
                "needs_followup",
            }:
                raise ValueError("变化事件当前状态不允许批准通知")

        timestamp = now_iso()
        review_id = stable_id(
            "cwnreview", notification_id, status, reviewer_label, payload_hash
        )
        with self.database.transaction() as connection:
            connection.execute(
                """
                INSERT OR IGNORE INTO notification_reviews(
                    review_id,notification_id,status,reviewer,note,payload_hash,created_at
                ) VALUES(?,?,?,?,?,?,?)
                """,
                (
                    review_id,
                    notification_id,
                    status,
                    reviewer_label,
                    review_note,
                    payload_hash,
                    timestamp,
                ),
            )
            connection.execute(
                "UPDATE notifications SET status=? WHERE notification_id=?",
                (status, notification_id),
            )
        self.database.audit(
            stable_id("cwaudit", "notification_review", review_id),
            "notification_review",
            reviewer_label,
            "notification",
            notification_id,
            {"status": notification["status"]},
            {"status": status, "review_id": review_id},
            {
                "payload_hash": payload_hash,
                "note_hash": hashlib.sha256(review_note.encode("utf-8")).hexdigest(),
                "external_write": False,
                "dispatch_available": False,
            },
        )
        return self.notification_detail(notification_id)

    def _notification_outbox_readiness(
        self,
        outbox: dict[str, Any],
        *,
        registry: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        registry = registry or notification_target_registry(self.paths)
        target = next(
            (
                item
                for item in registry["targets"]
                if item["target_id"] == outbox["target_id"]
            ),
            None,
        )
        current_target_fingerprint = (
            target["target_config_fingerprint"] if target else "0" * 64
        )
        checks = {
            "notification_approved": outbox["notification_status"] == "approved",
            "event_not_simulation": not bool(outbox["simulation"]),
            "outbox_approved": outbox["status"] == "approved",
            "target_config_valid": bool(registry["config_valid"]),
            "target_config_current": bool(
                target
                and current_target_fingerprint
                == outbox["target_config_fingerprint"]
            ),
            "target_enabled": bool(target and target["enabled"]),
            "external_channel": outbox["channel"] in {"feishu", "email"},
            "delivery_authorized": bool(registry["delivery_enabled"]),
            "dispatch_adapter_available": False,
        }
        if not checks["notification_approved"]:
            reason_code = "notification_not_approved"
        elif not checks["event_not_simulation"]:
            reason_code = "simulation_not_dispatchable"
        elif not checks["outbox_approved"]:
            reason_code = "outbox_not_approved"
        elif not checks["target_config_valid"]:
            reason_code = "target_config_invalid"
        elif target is None:
            reason_code = "target_not_configured"
        elif not checks["target_config_current"]:
            reason_code = "target_config_changed"
        elif not checks["target_enabled"]:
            reason_code = "target_disabled"
        elif not checks["external_channel"]:
            reason_code = "local_preview_not_dispatchable"
        elif not checks["delivery_authorized"]:
            reason_code = "delivery_not_authorized"
        else:
            reason_code = "dispatch_adapter_unavailable"
        return {
            "ready": False,
            "reason_code": reason_code,
            "checks": checks,
            "current_target_fingerprint": current_target_fingerprint,
            "config_version": registry["config_version"],
            "external_write": False,
            "dispatch_available": False,
        }

    def notification_outbox_detail(self, outbox_id: str) -> dict[str, Any]:
        outbox = self.database.one(
            """
            SELECT o.*,n.status AS notification_status,n.event_id,
                   e.status AS event_review_status,e.simulation
            FROM notification_outbox o
            JOIN notifications n ON n.notification_id=o.notification_id
            JOIN change_events e ON e.event_id=n.event_id
            WHERE o.outbox_id=?
            """,
            (outbox_id,),
        )
        if not outbox:
            raise KeyError("notification_outbox_not_found")
        outbox["simulation"] = bool(outbox["simulation"])
        outbox["approvals"] = self.database.query(
            """
            SELECT approval_id,outbox_version,status,reviewer,note,payload_hash,
                   target_config_fingerprint,created_at
            FROM notification_outbox_approvals
            WHERE outbox_id=?
            ORDER BY outbox_version ASC,approval_id ASC
            LIMIT 10
            """,
            (outbox_id,),
        )
        receipts = self.database.query(
            """
            SELECT dispatch_id,outbox_version,attempt_no,outcome,reason_code,
                   payload_hash,target_config_fingerprint,
                   current_target_fingerprint,preflight_fingerprint,actor,
                   external_write,readback_status,duration_ms,created_at
            FROM notification_dispatch_receipts
            WHERE outbox_id=?
            ORDER BY attempt_no ASC,dispatch_id ASC
            LIMIT 100
            """,
            (outbox_id,),
        )
        for receipt in receipts:
            receipt["external_write"] = bool(receipt["external_write"])
        outbox["dispatch_receipts"] = receipts
        outbox["dispatch_readiness"] = self._notification_outbox_readiness(outbox)
        outbox["boundary"] = {
            "local_control_plane_only": True,
            "identity_verified": False,
            "preflight_only": True,
            "dispatch_available": False,
            "external_write": False,
            "readback_available": False,
        }
        return outbox

    def prepare_notification_outbox(
        self,
        notification_id: str,
        *,
        target_id: str,
        actor: str,
        reason: str,
        payload_hash: str,
        confirm_target_scope: bool,
        confirm_no_dispatch: bool,
    ) -> dict[str, Any]:
        notification = self.notification_detail(notification_id)
        if notification["status"] != "approved":
            raise ValueError("通知正文尚未批准，不能准备 outbox")
        if notification["simulation"]:
            raise ValueError("受控演练通知不能准备 outbox")
        if payload_hash != notification["content_hash"]:
            raise ValueError("通知内容哈希已变化，请重新打开预览")
        if not confirm_target_scope or not confirm_no_dispatch:
            raise ValueError("必须确认目标范围以及本动作不会发送")
        actor_label = safe_excerpt(actor, 120)
        preparation_reason = safe_excerpt(reason, 1000)
        if len(actor_label) < 2 or len(preparation_reason) < 4:
            raise ValueError("操作人标识或准备说明过短")

        registry = notification_target_registry(self.paths)
        if not registry["config_valid"]:
            raise ValueError("通知目标配置无效，不能准备 outbox")
        target = next(
            (item for item in registry["targets"] if item["target_id"] == target_id),
            None,
        )
        if not target:
            raise ValueError("通知目标不在固定 allowlist 中")
        if not target["enabled"]:
            raise ValueError("通知目标当前未启用")

        outbox_id = stable_id(
            "cwoutbox",
            notification_id,
            target_id,
            payload_hash,
            target["target_config_fingerprint"],
        )
        timestamp = now_iso()
        with self.database.transaction() as connection:
            existing = connection.execute(
                "SELECT outbox_id FROM notification_outbox WHERE outbox_id=?",
                (outbox_id,),
            ).fetchone()
            if not existing:
                connection.execute(
                    """
                    INSERT INTO notification_outbox(
                        outbox_id,notification_id,target_id,target_label,channel,
                        payload_hash,target_config_fingerprint,target_config_version,
                        status,current_version,prepared_by,preparation_reason,
                        created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        outbox_id,
                        notification_id,
                        target_id,
                        target["label"],
                        target["channel"],
                        payload_hash,
                        target["target_config_fingerprint"],
                        registry["config_version"],
                        "draft",
                        1,
                        actor_label,
                        preparation_reason,
                        timestamp,
                        timestamp,
                    ),
                )
                self.database.audit(
                    stable_id("cwaudit", "notification_outbox_prepare", outbox_id),
                    "notification_outbox_prepare",
                    actor_label,
                    "notification_outbox",
                    outbox_id,
                    {},
                    {
                        "status": "draft",
                        "notification_id": notification_id,
                        "target_id": target_id,
                    },
                    {
                        "payload_hash": payload_hash,
                        "target_config_fingerprint": target[
                            "target_config_fingerprint"
                        ],
                        "target_config_version": registry["config_version"],
                        "reason_hash": hashlib.sha256(
                            preparation_reason.encode("utf-8")
                        ).hexdigest(),
                        "external_write": False,
                        "dispatch_available": False,
                    },
                    connection=connection,
                )
        return self.notification_outbox_detail(outbox_id)

    def review_notification_outbox(
        self,
        outbox_id: str,
        *,
        status: str,
        reviewer: str,
        note: str,
        payload_hash: str,
        target_config_fingerprint: str,
        expected_version: int,
        confirm_target_scope: bool,
        confirm_no_dispatch: bool,
    ) -> dict[str, Any]:
        outbox = self.notification_outbox_detail(outbox_id)
        reviewer_label = safe_excerpt(reviewer, 120)
        review_note = safe_excerpt(note, 1000)
        if status not in {"reviewed", "approved", "rejected"}:
            raise ValueError("不支持的 outbox 审核状态")
        if len(reviewer_label) < 2 or len(review_note) < 4:
            raise ValueError("审核人标识或审核说明过短")
        if payload_hash != outbox["payload_hash"]:
            raise ValueError("outbox payload hash 不匹配")
        if target_config_fingerprint != outbox["target_config_fingerprint"]:
            raise ValueError("outbox 目标配置指纹不匹配")
        if not confirm_target_scope or not confirm_no_dispatch:
            raise ValueError("必须确认目标范围以及审核本身不会发送")

        if outbox["status"] == status:
            repeated = next(
                (
                    item
                    for item in outbox["approvals"]
                    if item["status"] == status
                    and item["reviewer"] == reviewer_label
                    and item["note"] == review_note
                    and item["payload_hash"] == payload_hash
                    and item["target_config_fingerprint"]
                    == target_config_fingerprint
                ),
                None,
            )
            if repeated:
                return outbox
            raise ValueError("outbox 已处于该状态，不能追加另一份同状态审核")
        if expected_version != int(outbox["current_version"]):
            raise ValueError("outbox 已被其他操作更新，请刷新后重试")

        allowed_transitions = {
            "draft": {"reviewed", "rejected"},
            "reviewed": {"approved", "rejected"},
            "approved": set(),
            "rejected": set(),
        }
        if status not in allowed_transitions.get(outbox["status"], set()):
            raise ValueError(
                f"outbox 状态不能从 {outbox['status']} 直接迁移到 {status}"
            )
        if outbox["notification_status"] != "approved" or outbox["simulation"]:
            raise ValueError("原通知已失效或属于演练，不能继续审核 outbox")
        readiness = self._notification_outbox_readiness(outbox)
        if not readiness["checks"]["target_config_valid"]:
            raise ValueError("通知目标配置无效，不能审核 outbox")
        if not readiness["checks"]["target_config_current"]:
            raise ValueError("通知目标配置已变化，必须重新准备 outbox")
        if not readiness["checks"]["target_enabled"]:
            raise ValueError("通知目标当前未启用")

        timestamp = now_iso()
        next_version = int(outbox["current_version"]) + 1
        approval_id = stable_id(
            "cwoutapproval",
            outbox_id,
            str(next_version),
            status,
            reviewer_label,
            payload_hash,
            target_config_fingerprint,
            hashlib.sha256(review_note.encode("utf-8")).hexdigest(),
        )
        with self.database.transaction() as connection:
            connection.execute(
                """
                INSERT INTO notification_outbox_approvals(
                    approval_id,outbox_id,outbox_version,status,reviewer,note,
                    payload_hash,target_config_fingerprint,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?)
                """,
                (
                    approval_id,
                    outbox_id,
                    next_version,
                    status,
                    reviewer_label,
                    review_note,
                    payload_hash,
                    target_config_fingerprint,
                    timestamp,
                ),
            )
            updated = connection.execute(
                """
                UPDATE notification_outbox
                SET status=?,current_version=?,updated_at=?
                WHERE outbox_id=? AND current_version=?
                """,
                (
                    status,
                    next_version,
                    timestamp,
                    outbox_id,
                    outbox["current_version"],
                ),
            )
            if updated.rowcount != 1:
                raise ValueError("outbox 已被其他操作更新，请刷新后重试")
            self.database.audit(
                stable_id("cwaudit", "notification_outbox_review", approval_id),
                "notification_outbox_review",
                reviewer_label,
                "notification_outbox",
                outbox_id,
                {"status": outbox["status"], "version": outbox["current_version"]},
                {"status": status, "version": next_version},
                {
                    "payload_hash": payload_hash,
                    "target_config_fingerprint": target_config_fingerprint,
                    "note_hash": hashlib.sha256(
                        review_note.encode("utf-8")
                    ).hexdigest(),
                    "external_write": False,
                    "dispatch_available": False,
                },
                connection=connection,
            )
        return self.notification_outbox_detail(outbox_id)

    def preflight_notification_dispatch(
        self,
        outbox_id: str,
        *,
        actor: str,
        reason: str,
        payload_hash: str,
        target_config_fingerprint: str,
        expected_version: int,
        confirm_preflight_only: bool,
    ) -> dict[str, Any]:
        outbox = self.notification_outbox_detail(outbox_id)
        actor_label = safe_excerpt(actor, 120)
        preflight_reason = safe_excerpt(reason, 1000)
        if len(actor_label) < 2 or len(preflight_reason) < 4:
            raise ValueError("操作人标识或发送前复核说明过短")
        if not confirm_preflight_only:
            raise ValueError("必须确认本动作仅执行发送前复核且不会发送")
        if payload_hash != outbox["payload_hash"]:
            raise ValueError("outbox payload hash 不匹配")
        if target_config_fingerprint != outbox["target_config_fingerprint"]:
            raise ValueError("outbox 目标配置指纹不匹配")
        if expected_version != int(outbox["current_version"]):
            raise ValueError("outbox 已被其他操作更新，请刷新后重试")

        readiness = outbox["dispatch_readiness"]
        if readiness["ready"]:
            raise RuntimeError("真实 dispatch 未实现，不能把 preflight 变成发送")
        preflight_fingerprint = hashlib.sha256(
            json_dump(
                {
                    "outbox_id": outbox_id,
                    "outbox_version": outbox["current_version"],
                    "payload_hash": payload_hash,
                    "target_config_fingerprint": target_config_fingerprint,
                    "current_target_fingerprint": readiness[
                        "current_target_fingerprint"
                    ],
                    "checks": readiness["checks"],
                    "reason_code": readiness["reason_code"],
                }
            ).encode("utf-8")
        ).hexdigest()
        dispatch_id = stable_id(
            "cwdispatch",
            outbox_id,
            str(outbox["current_version"]),
            preflight_fingerprint,
        )
        existing = self.database.one(
            "SELECT dispatch_id FROM notification_dispatch_receipts WHERE dispatch_id=?",
            (dispatch_id,),
        )
        if existing:
            return self.notification_outbox_detail(outbox_id)

        timestamp = now_iso()
        reason_hash = hashlib.sha256(preflight_reason.encode("utf-8")).hexdigest()
        with self.database.transaction() as connection:
            current = connection.execute(
                """
                SELECT current_version,payload_hash,target_config_fingerprint
                FROM notification_outbox WHERE outbox_id=?
                """,
                (outbox_id,),
            ).fetchone()
            if (
                not current
                or int(current["current_version"]) != expected_version
                or current["payload_hash"] != payload_hash
                or current["target_config_fingerprint"]
                != target_config_fingerprint
            ):
                raise ValueError("outbox 已变化，请刷新后重新执行发送前复核")
            repeated = connection.execute(
                "SELECT dispatch_id FROM notification_dispatch_receipts WHERE dispatch_id=?",
                (dispatch_id,),
            ).fetchone()
            if not repeated:
                attempt_no = int(
                    connection.execute(
                        """
                        SELECT COALESCE(MAX(attempt_no),0)+1
                        FROM notification_dispatch_receipts WHERE outbox_id=?
                        """,
                        (outbox_id,),
                    ).fetchone()[0]
                )
                connection.execute(
                    """
                    INSERT INTO notification_dispatch_receipts(
                        dispatch_id,outbox_id,outbox_version,attempt_no,outcome,
                        reason_code,payload_hash,target_config_fingerprint,
                        current_target_fingerprint,preflight_fingerprint,actor,
                        reason_hash,external_write,readback_status,duration_ms,created_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        dispatch_id,
                        outbox_id,
                        expected_version,
                        attempt_no,
                        "blocked",
                        readiness["reason_code"],
                        payload_hash,
                        target_config_fingerprint,
                        readiness["current_target_fingerprint"],
                        preflight_fingerprint,
                        actor_label,
                        reason_hash,
                        0,
                        "not_attempted",
                        0,
                        timestamp,
                    ),
                )
                self.database.audit(
                    stable_id("cwaudit", "notification_dispatch_preflight", dispatch_id),
                    "notification_dispatch_preflight",
                    actor_label,
                    "notification_outbox",
                    outbox_id,
                    {},
                    {
                        "dispatch_id": dispatch_id,
                        "outcome": "blocked",
                        "reason_code": readiness["reason_code"],
                    },
                    {
                        "outbox_version": expected_version,
                        "payload_hash": payload_hash,
                        "target_config_fingerprint": target_config_fingerprint,
                        "current_target_fingerprint": readiness[
                            "current_target_fingerprint"
                        ],
                        "preflight_fingerprint": preflight_fingerprint,
                        "reason_hash": reason_hash,
                        "checks": readiness["checks"],
                        "external_write": False,
                        "readback_status": "not_attempted",
                    },
                    connection=connection,
                )
        return self.notification_outbox_detail(outbox_id)

    def _certification_readiness(self, generated_at: str) -> dict[str, Any]:
        counts = self.database.one(
            """
            SELECT
                (SELECT COUNT(*) FROM certification_intake_reviews) AS review_records,
                (SELECT COUNT(*) FROM certification_intake_reviews
                 WHERE status='ready_for_confirmation') AS ready_review_records,
                (SELECT COUNT(*) FROM certification_projects) AS projects,
                (SELECT COUNT(*) FROM certification_projects
                 WHERE status='active') AS active_projects,
                (SELECT COUNT(*) FROM certification_project_evidence_links
                 WHERE object_type='project' AND object_key='scope')
                    AS project_scope_evidence_links,
                (SELECT COUNT(*) FROM certification_project_gates) AS total_gates,
                (SELECT COUNT(*) FROM certification_project_gates
                 WHERE decision_status='approved') AS approved_gates,
                (SELECT COUNT(*) FROM certification_project_signoffs) AS total_signoffs,
                (SELECT COUNT(*) FROM certification_project_signoffs
                 WHERE status='signed') AS signed_signoffs,
                (SELECT COUNT(*) FROM certification_project_risks
                 WHERE status!='closed') AS open_risks,
                (SELECT COUNT(*) FROM certification_project_work_items) AS work_items,
                (SELECT COUNT(*) FROM certification_project_work_items
                 WHERE status='blocked') AS blocked_work_items,
                (SELECT COUNT(*) FROM certification_project_work_items
                 WHERE status='completed') AS completed_work_items,
                (SELECT COUNT(*) FROM certification_project_nonconformities)
                    AS nonconformities,
                (SELECT COUNT(*) FROM certification_project_nonconformities
                 WHERE status!='closed') AS open_nonconformities,
                (SELECT COUNT(*) FROM certification_project_nonconformities
                 WHERE status='closed') AS closed_nonconformities,
                (SELECT COUNT(*) FROM certification_project_test_plans) AS test_plans,
                (SELECT COUNT(*) FROM certification_project_test_plans
                 WHERE status NOT IN ('closed','cancelled')) AS open_test_plans,
                (SELECT COUNT(*) FROM certification_project_test_runs
                 WHERE status='in_progress') AS active_test_runs,
                (SELECT COUNT(*) FROM certification_project_test_runs
                 WHERE status='completed' AND result IN ('fail','partial'))
                    AS failed_or_partial_test_runs,
                (SELECT COUNT(*) FROM certification_project_configuration_baselines)
                    AS configuration_baselines,
                (SELECT COUNT(*)
                 FROM certification_project_configuration_baselines b
                 JOIN certification_project_configuration_baseline_versions v
                   ON v.baseline_id=b.baseline_id AND v.version_no=b.current_version
                 WHERE v.review_status='ready_for_review')
                    AS ready_configuration_baselines,
                (SELECT COUNT(*) FROM certification_project_configuration_baseline_reviews)
                    AS configuration_reviews,
                (SELECT COUNT(*) FROM certification_project_configuration_baseline_reviews
                 WHERE decision='accepted') AS accepted_configuration_reviews,
                (SELECT COUNT(*) FROM certification_project_signoff_capability_coverage)
                    AS capability_coverage_assessments,
                (SELECT COUNT(*) FROM certification_project_signoff_capability_coverage
                 WHERE coverage_disposition='capability_gap') AS capability_gap_assessments,
                (SELECT COUNT(*) FROM structured_source_registry) AS structured_sources,
                (SELECT COUNT(*) FROM structured_source_registry
                 WHERE field_snapshot_status='api_verified') AS api_verified_structured_sources,
                (SELECT COUNT(*)
                 FROM monitor_targets t
                 JOIN source_entities s ON s.source_id=t.source_id
                 WHERE t.status IN ('active_test','active')
                   AND s.status IN ('active_test','active')) AS active_monitor_targets,
                (SELECT COUNT(*) FROM change_events WHERE simulation=0)
                    AS real_change_events,
                (SELECT COUNT(*) FROM change_events
                 WHERE simulation=0
                   AND status IN ('valid_update','needs_followup','watch'))
                    AS reviewed_real_changes,
                (SELECT COUNT(*) FROM notification_outbox) AS notification_outboxes,
                (SELECT COUNT(*) FROM notification_outbox WHERE status='approved')
                    AS approved_notification_outboxes,
                (SELECT COUNT(*) FROM notification_dispatch_receipts) AS dispatch_receipts,
                (SELECT COUNT(*) FROM notification_dispatch_receipts WHERE external_write=1)
                    AS external_dispatch_writes
            """
        ) or {}
        normalized_counts = {
            key: int(counts.get(key) or 0)
            for key in (
                "review_records",
                "ready_review_records",
                "projects",
                "active_projects",
                "project_scope_evidence_links",
                "total_gates",
                "approved_gates",
                "total_signoffs",
                "signed_signoffs",
                "open_risks",
                "work_items",
                "blocked_work_items",
                "completed_work_items",
                "nonconformities",
                "open_nonconformities",
                "closed_nonconformities",
                "test_plans",
                "open_test_plans",
                "active_test_runs",
                "failed_or_partial_test_runs",
                "configuration_baselines",
                "ready_configuration_baselines",
                "configuration_reviews",
                "accepted_configuration_reviews",
                "capability_coverage_assessments",
                "capability_gap_assessments",
                "structured_sources",
                "api_verified_structured_sources",
                "active_monitor_targets",
                "real_change_events",
                "reviewed_real_changes",
                "notification_outboxes",
                "approved_notification_outboxes",
                "dispatch_receipts",
                "external_dispatch_writes",
            )
        }

        intake_available = True
        try:
            intake = self.certification_intake(limit=1)
            intake_summary = intake["summary"]
            coverage = intake["coverage"]
            candidate_groups = int(intake_summary.get("candidate_groups") or 0)
            high_signal_groups = int(intake_summary.get("high_signal_groups") or 0)
            high_signal_specific_document_groups = int(
                self.certification_intake(
                    signal_strength="high",
                    document_coverage="specific_documents",
                    limit=1,
                )["total"]
            )
            high_signal_message_only_groups = int(
                self.certification_intake(
                    signal_strength="high",
                    document_coverage="message_only",
                    limit=1,
                )["total"]
            )
            intake_status = safe_excerpt(coverage.get("status"), 40) or "candidate_only"
            upstream_health = (
                safe_excerpt(coverage.get("upstream_health"), 40) or "unavailable"
            )
        except (OSError, ValueError):
            intake_available = False
            candidate_groups = 0
            high_signal_groups = 0
            high_signal_specific_document_groups = 0
            high_signal_message_only_groups = 0
            intake_status = "unavailable"
            upstream_health = "unavailable"

        normalized_counts.update(
            candidate_groups=candidate_groups,
            high_signal_groups=high_signal_groups,
            high_signal_specific_document_groups=(
                high_signal_specific_document_groups
            ),
            high_signal_message_only_groups=high_signal_message_only_groups,
        )
        latest_review = self.database.one(
            """
            SELECT candidate_id,status FROM certification_intake_reviews
            ORDER BY CASE status WHEN 'ready_for_confirmation' THEN 0 ELSE 1 END,
                     updated_at DESC,candidate_id
            LIMIT 1
            """
        )
        active_project = self.database.one(
            """
            SELECT project_id FROM certification_projects
            WHERE status='active' ORDER BY updated_at DESC,project_id LIMIT 1
            """
        )
        project_route = (
            "/compliance-watch/projects/" + str(active_project["project_id"])
            if active_project
            else "/compliance-watch/projects"
        )

        if normalized_counts["active_projects"]:
            status = "project_control_active"
        elif not intake_available:
            status = "unavailable"
        elif normalized_counts["ready_review_records"]:
            status = "review_ready_recorded"
        elif normalized_counts["review_records"]:
            status = "review_in_progress"
        else:
            status = "candidate_only"

        blockers: list[dict[str, str]] = []
        if not intake_available:
            blockers.append(
                {
                    "code": "intake_projection_unavailable",
                    "label": "认证候选投影当前不可用，不能选择或重新确认试点",
                }
            )
        if upstream_health != "healthy":
            blockers.append(
                {
                    "code": "upstream_health_gate",
                    "label": f"上游健康为 {upstream_health}，自动晋升保持关闭",
                }
            )
        if not normalized_counts["active_projects"]:
            blockers.append(
                {
                    "code": "real_project_missing",
                    "label": "尚无经过人工双确认建立的真实认证项目",
                }
            )
        else:
            if not normalized_counts["project_scope_evidence_links"]:
                blockers.append(
                    {
                        "code": "project_evidence_missing",
                        "label": "正式项目尚未关联项目范围证据线索",
                    }
                )
            if normalized_counts["signed_signoffs"] < normalized_counts["total_signoffs"]:
                blockers.append(
                    {
                        "code": "technical_signoff_incomplete",
                        "label": "技术签字尚未全部完成，Gate 继续 fail-closed",
                    }
                )
            if normalized_counts["approved_gates"] < normalized_counts["total_gates"]:
                blockers.append(
                    {
                        "code": "gate_approval_incomplete",
                        "label": "仍有 Gate 未经人工批准",
                    }
                )
            if normalized_counts["open_risks"]:
                blockers.append(
                    {
                        "code": "open_risks_present",
                        "label": "仍有人工登记风险未关闭",
                    }
                )
            if normalized_counts["open_nonconformities"]:
                blockers.append(
                    {
                        "code": "open_nonconformities_present",
                        "label": "仍有人工登记不符合项未完成验证关闭",
                    }
                )

        if active_project:
            if not normalized_counts["project_scope_evidence_links"]:
                next_action = {
                    "code": "link_project_evidence",
                    "label": "关联首批项目范围证据",
                    "description": "从知识检索、结构化来源版本或 HTTPS 原文建立稳定线索；不会自动改变 Gate、签字或风险。",
                    "route": project_route,
                }
            elif normalized_counts["open_nonconformities"]:
                next_action = {
                    "code": "progress_nonconformity_control",
                    "label": "推进不符合项根因、整改与验证",
                    "description": "核对根因状态、关联的人工计划项和对象级验证证据；关闭不会自动批准 Gate。",
                    "route": project_route,
                }
            elif normalized_counts["failed_or_partial_test_runs"]:
                next_action = {
                    "code": "review_failed_test_run_followup",
                    "label": "核对失败或部分通过运行并决定是否登记 NCR",
                    "description": "回放样机、工况、观察事实和对象级证据；系统只提示后续动作，不自动生成不符合项或根因。",
                    "route": project_route,
                }
            elif normalized_counts["signed_signoffs"] < normalized_counts["total_signoffs"]:
                next_action = {
                    "code": "assign_technical_signoffs",
                    "label": "分配并推进技术签字",
                    "description": "逐项确认专业角色、签字人与证据，缺失项继续阻断 Gate。",
                    "route": project_route,
                }
            elif normalized_counts["approved_gates"] < normalized_counts["total_gates"]:
                next_action = {
                    "code": "progress_gate_review",
                    "label": "准备下一项 Gate 人工决定",
                    "description": "核对流程、技术、证据与所需签字四个维度后再作决定。",
                    "route": project_route,
                }
            else:
                next_action = {
                    "code": "review_project_control",
                    "label": "复核项目范围与剩余风险",
                    "description": "回放项目控制记录，确认没有把候选线索或本机签字标签解释为正式技术放行。",
                    "route": project_route,
                }
        elif not intake_available:
            next_action = {
                "code": "refresh_candidate_intake",
                "label": "恢复认证候选投影",
                "description": "通过唯一运行入口刷新候选资料；失败时保留运行凭据，不创建正式对象。",
                "route": "/compliance-watch/system/runs",
            }
        elif latest_review and latest_review["status"] == "ready_for_confirmation":
            next_action = {
                "code": "recheck_project_establishment",
                "label": "重新核对待确认草稿并执行双确认建档",
                "description": "页面会重新检查候选快照、项目负责人、范围来源和技术状态未评估确认。",
                "route": (
                    "/compliance-watch/certification-intake/"
                    + str(latest_review["candidate_id"])
                    + "/review"
                ),
            }
        elif latest_review:
            next_action = {
                "code": "complete_pilot_review",
                "label": "补齐首个试点确认草稿",
                "description": "只填写已经核对的产品、型号、市场、Gate、证据范围和项目负责人。",
                "route": (
                    "/compliance-watch/certification-intake/"
                    + str(latest_review["candidate_id"])
                    + "/review"
                ),
            }
        else:
            next_action = {
                "code": "select_pilot_candidate",
                "label": "选择首个真实试点",
                "description": (
                    "先从有候选特异文档的高信号工作簇开始人工核对；"
                    "筛选不生成评分或推荐，群聊和文档命中不会自动成为项目。"
                ),
                "route": (
                    "/compliance-watch/certification-intake?"
                    "signal_strength=high&document_coverage=specific_documents"
                ),
            }

        stage_intake_status = (
            "blocked"
            if not intake_available
            else "evidence_present"
            if normalized_counts["active_projects"]
            else "in_progress"
            if normalized_counts["review_records"]
            else "waiting"
        )
        stage_project_status = (
            "blocked"
            if not normalized_counts["active_projects"]
            else "evidence_present"
            if normalized_counts["work_items"]
            or normalized_counts["nonconformities"]
            or normalized_counts["test_plans"]
            else "waiting"
        )
        configuration_exit_evidence = (
            normalized_counts["accepted_configuration_reviews"] > 0
            and normalized_counts["signed_signoffs"] >= 3
            and normalized_counts["approved_gates"] > 0
        )
        stage_configuration_status = (
            "blocked"
            if not normalized_counts["active_projects"]
            else "waiting"
            if not normalized_counts["configuration_baselines"]
            else "evidence_present"
            if configuration_exit_evidence
            else "in_progress"
        )
        stage_monitoring_status = (
            "blocked"
            if not normalized_counts["active_monitor_targets"]
            else "evidence_present"
            if normalized_counts["reviewed_real_changes"]
            else "operational"
        )
        stage_notification_status = (
            "evidence_present"
            if normalized_counts["external_dispatch_writes"]
            else "in_progress"
            if normalized_counts["notification_outboxes"]
            or normalized_counts["dispatch_receipts"]
            else "waiting"
        )
        stages = [
            {
                "key": "candidate_intake",
                "label": "候选接管",
                "status": stage_intake_status,
                "summary": (
                    f"{candidate_groups} 个候选工作簇、{high_signal_groups} 个高信号；"
                    f"其中 {high_signal_specific_document_groups} 个有候选特异文档、"
                    f"{high_signal_message_only_groups} 个仅有消息线索；"
                    f"{normalized_counts['review_records']} 份人工草稿、"
                    f"{normalized_counts['active_projects']} 个 active 项目。"
                ),
                "route": (
                    "/compliance-watch/certification-intake?"
                    "signal_strength=high&document_coverage=specific_documents"
                ),
                "metrics": [
                    {"key": "candidate_groups", "label": "候选", "value": candidate_groups},
                    {
                        "key": "specific_document_groups",
                        "label": "有特异文档",
                        "value": high_signal_specific_document_groups,
                    },
                    {
                        "key": "message_only_groups",
                        "label": "仅消息",
                        "value": high_signal_message_only_groups,
                    },
                    {"key": "review_records", "label": "草稿", "value": normalized_counts["review_records"]},
                    {"key": "active_projects", "label": "项目", "value": normalized_counts["active_projects"]},
                ],
                "blockers": (
                    [{"code": "intake_projection_unavailable", "label": "候选投影不可用"}]
                    if not intake_available
                    else ([{"code": "upstream_health_gate", "label": f"上游健康为 {upstream_health}"}]
                          if upstream_health != "healthy" else [])
                ),
            },
            {
                "key": "project_execution",
                "label": "项目与行动",
                "status": stage_project_status,
                "summary": (
                    f"{normalized_counts['active_projects']} 个 active 项目、"
                    f"{normalized_counts['work_items']} 项人工计划；"
                    f"{normalized_counts['blocked_work_items']} 项阻断、"
                    f"{normalized_counts['completed_work_items']} 项完成；"
                    f"{normalized_counts['open_nonconformities']} 条开放不符合项、"
                    f"{normalized_counts['closed_nonconformities']} 条已关闭；"
                    f"{normalized_counts['test_plans']} 份送测计划、"
                    f"{normalized_counts['active_test_runs']} 次运行中、"
                    f"{normalized_counts['failed_or_partial_test_runs']} 次失败/部分通过。"
                    "计划、运行或不符合项完成均不联动 Gate。"
                ),
                "route": project_route,
                "metrics": [
                    {"key": "active_projects", "label": "项目", "value": normalized_counts["active_projects"]},
                    {"key": "work_items", "label": "计划项", "value": normalized_counts["work_items"]},
                    {"key": "blocked_work_items", "label": "阻断", "value": normalized_counts["blocked_work_items"]},
                    {"key": "completed_work_items", "label": "完成", "value": normalized_counts["completed_work_items"]},
                    {"key": "open_nonconformities", "label": "开放 NCR", "value": normalized_counts["open_nonconformities"]},
                    {"key": "closed_nonconformities", "label": "关闭 NCR", "value": normalized_counts["closed_nonconformities"]},
                    {"key": "test_plans", "label": "送测计划", "value": normalized_counts["test_plans"]},
                    {"key": "active_test_runs", "label": "运行中", "value": normalized_counts["active_test_runs"]},
                    {"key": "failed_or_partial_test_runs", "label": "失败/部分通过", "value": normalized_counts["failed_or_partial_test_runs"]},
                ],
                "blockers": (
                    [{"code": "real_project_missing", "label": "尚无人工双确认建立的真实项目"}]
                    if not normalized_counts["active_projects"]
                    else (
                        ([{"code": "project_work_plan_missing", "label": "项目尚无人工计划项"}]
                         if not normalized_counts["work_items"] else [])
                        + ([{"code": "open_nonconformities_present", "label": "仍有不符合项待整改或验证"}]
                           if normalized_counts["open_nonconformities"] else [])
                        + ([{"code": "test_result_followup_required", "label": "存在失败或部分通过的测试运行，需人工判断是否登记 NCR"}]
                           if normalized_counts["failed_or_partial_test_runs"] else [])
                    )
                ),
            },
            {
                "key": "configuration_and_signoff",
                "label": "配置、签字与 Gate",
                "status": stage_configuration_status,
                "summary": (
                    f"{normalized_counts['configuration_baselines']} 份配置基线、"
                    f"{normalized_counts['accepted_configuration_reviews']} 份专业接受；"
                    f"{normalized_counts['signed_signoffs']}/{normalized_counts['total_signoffs']} 个签字、"
                    f"{normalized_counts['approved_gates']}/{normalized_counts['total_gates']} 个 Gate 已批准。"
                ),
                "route": project_route,
                "metrics": [
                    {"key": "configuration_baselines", "label": "基线", "value": normalized_counts["configuration_baselines"]},
                    {"key": "accepted_reviews", "label": "专业接受", "value": normalized_counts["accepted_configuration_reviews"]},
                    {"key": "signed_signoffs", "label": "已签字", "value": normalized_counts["signed_signoffs"]},
                    {"key": "approved_gates", "label": "已批准 Gate", "value": normalized_counts["approved_gates"]},
                ],
                "blockers": (
                    [{"code": "real_project_missing", "label": "真实项目建立后才能形成配置与签字证据"}]
                    if not normalized_counts["active_projects"]
                    else ([{"code": "configuration_baseline_missing", "label": "尚无人工配置基线"}]
                          if not normalized_counts["configuration_baselines"] else [])
                ),
            },
            {
                "key": "regulatory_monitoring",
                "label": "法规监控",
                "status": stage_monitoring_status,
                "summary": (
                    f"{normalized_counts['active_monitor_targets']} 个可运行目标、"
                    f"{normalized_counts['real_change_events']} 个非演练变化；"
                    f"{normalized_counts['reviewed_real_changes']} 个已研判有效/跟进变化。"
                ),
                "route": "/compliance-watch/changes",
                "metrics": [
                    {"key": "active_monitor_targets", "label": "活跃目标", "value": normalized_counts["active_monitor_targets"]},
                    {"key": "real_change_events", "label": "真实变化", "value": normalized_counts["real_change_events"]},
                    {"key": "reviewed_real_changes", "label": "有效研判", "value": normalized_counts["reviewed_real_changes"]},
                ],
                "blockers": (
                    [{"code": "active_monitor_target_missing", "label": "尚无可运行法规监控目标"}]
                    if not normalized_counts["active_monitor_targets"]
                    else ([{"code": "real_change_evidence_pending", "label": "等待首个非演练有效变化"}]
                          if not normalized_counts["reviewed_real_changes"] else [])
                ),
            },
            {
                "key": "notification_control",
                "label": "受控通知",
                "status": stage_notification_status,
                "summary": (
                    f"{normalized_counts['notification_outboxes']} 个 Outbox、"
                    f"{normalized_counts['approved_notification_outboxes']} 个范围获批、"
                    f"{normalized_counts['dispatch_receipts']} 条 preflight/dispatch receipt；"
                    f"外部写入 {normalized_counts['external_dispatch_writes']}。"
                ),
                "route": "/compliance-watch/changes",
                "metrics": [
                    {"key": "notification_outboxes", "label": "Outbox", "value": normalized_counts["notification_outboxes"]},
                    {"key": "approved_outboxes", "label": "范围获批", "value": normalized_counts["approved_notification_outboxes"]},
                    {"key": "dispatch_receipts", "label": "复核凭据", "value": normalized_counts["dispatch_receipts"]},
                    {"key": "external_writes", "label": "外部写入", "value": normalized_counts["external_dispatch_writes"]},
                ],
                "blockers": (
                    [{"code": "notification_test_target_missing", "label": "测试目标与外发授权尚未指定"}]
                    if not normalized_counts["external_dispatch_writes"] else []
                ),
            },
        ]

        return {
            "status": status,
            "intake_status": intake_status,
            "upstream_health": upstream_health,
            "counts": normalized_counts,
            "stages": stages,
            "blockers": blockers,
            "next_action": next_action,
            "generated_at": generated_at,
            "boundary": {
                "upstream_write": False,
                "external_write": False,
                "automatic_business_state_change": False,
            },
        }

    def _run_payload(self, row: dict[str, Any]) -> dict[str, Any]:
        raw_receipt = json_load(row.get("receipt_json"), {})
        receipt = _safe_run_receipt(raw_receipt if isinstance(raw_receipt, dict) else {})
        if not isinstance(receipt, dict):
            receipt = {}
        receipt.update(
            {
                "run_id": row["run_id"],
                "mode": row["mode"],
                "started_at": row["started_at"],
                "completed_at": row.get("completed_at") or "",
                "status": row["status"],
            }
        )
        errors = receipt.get("errors")
        if not isinstance(errors, list):
            errors = []
            receipt["errors"] = errors
        return {
            "run_id": row["run_id"],
            "mode": safe_excerpt(row["mode"], 80),
            "started_at": row["started_at"],
            "completed_at": row.get("completed_at"),
            "status": safe_excerpt(row["status"], 40),
            "duration_ms": _run_duration_ms(
                row["started_at"], row.get("completed_at")
            ),
            "error_count": len(errors),
            "external_writes": _bounded_run_integer(receipt.get("external_writes")),
            "upstream_write": bool(receipt.get("upstream_write", False)),
            "receipt": receipt,
        }

    def system_runs(self, limit: int = 50) -> dict[str, Any]:
        bounded_limit = max(1, min(int(limit), 200))
        rows = self.database.query(
            """
            SELECT run_id,mode,started_at,completed_at,status,receipt_json
            FROM ingest_runs ORDER BY started_at DESC LIMIT ?
            """,
            (bounded_limit,),
        )
        return {
            "items": [self._run_payload(row) for row in rows],
            "total": int(self.database.scalar("SELECT COUNT(*) FROM ingest_runs") or 0),
            "limit": bounded_limit,
        }

    def backup_retention(self) -> dict[str, Any]:
        row = self.database.one(
            "SELECT * FROM backup_retention_policies WHERE policy_id='backup_retention'"
        )
        policy = dict(row) if row else None
        versions = self.database.query(
            """
            SELECT * FROM backup_retention_policy_versions
            WHERE policy_id='backup_retention'
            ORDER BY version_no DESC
            """
        )
        return {
            "policy_configured": policy is not None,
            "policy": policy,
            "versions": versions,
            "plan": retention_plan(self.paths, policy),
            "boundary": {
                "automatic_prune": False,
                "web_delete_enabled": False,
                "actor_label_is_authentication": False,
                "cli_confirmation_required": True,
                "upstream_write": False,
                "external_write": False,
            },
        }

    def save_backup_retention_policy(
        self,
        *,
        status: str,
        retain_all_days: int,
        weekly_retention_weeks: int,
        monthly_retention_months: int,
        minimum_complete_backups: int,
        expected_version: Optional[int],
        actor: str,
        reason: str,
        confirm_recovery_floor_reviewed: bool,
        acknowledge_manual_execution_only: bool,
    ) -> dict[str, Any]:
        actor, reason = clean_control_actor(actor, reason)
        if status not in {"draft", "manual_ready"}:
            raise ValueError("备份保留策略状态无效")
        bounds = (
            (retain_all_days, 1, 365, "近期全部保留天数"),
            (weekly_retention_weeks, 0, 260, "每周保留周数"),
            (monthly_retention_months, 0, 120, "每月保留月数"),
            (minimum_complete_backups, 2, 100, "最低完整备份数"),
        )
        for value, minimum, maximum, label in bounds:
            if isinstance(value, bool) or not minimum <= int(value) <= maximum:
                raise ValueError(f"{label}必须位于 {minimum}-{maximum}")
        if status == "manual_ready" and not (
            confirm_recovery_floor_reviewed and acknowledge_manual_execution_only
        ):
            raise ValueError("标记人工可执行前必须核对恢复基线和手工执行边界")

        payload = {
            "status": status,
            "retain_all_days": int(retain_all_days),
            "weekly_retention_weeks": int(weekly_retention_weeks),
            "monthly_retention_months": int(monthly_retention_months),
            "minimum_complete_backups": int(minimum_complete_backups),
        }
        timestamp = now_iso()
        with self.database.transaction() as connection:
            existing_row = connection.execute(
                "SELECT * FROM backup_retention_policies WHERE policy_id='backup_retention'"
            ).fetchone()
            existing = dict(existing_row) if existing_row else None
            if existing:
                current_payload = {key: existing[key] for key in payload}
                exact_retry = (
                    current_payload == payload
                    and existing["reviewer"] == actor
                    and existing["reason"] == reason
                )
                if exact_retry:
                    return self.backup_retention()
                if expected_version != int(existing["current_version"]):
                    raise ValueError("备份保留策略版本已变化，请刷新后再保存")
                version_no = int(existing["current_version"]) + 1
                created_at = existing["created_at"]
            else:
                if expected_version is not None:
                    raise ValueError("尚无备份保留策略，不能提交历史版本")
                current_payload = {}
                version_no = 1
                created_at = timestamp

            connection.execute(
                """
                INSERT INTO backup_retention_policies(
                    policy_id,status,retain_all_days,weekly_retention_weeks,
                    monthly_retention_months,minimum_complete_backups,reviewer,
                    reason,current_version,created_at,updated_at
                ) VALUES('backup_retention',?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(policy_id) DO UPDATE SET
                    status=excluded.status,
                    retain_all_days=excluded.retain_all_days,
                    weekly_retention_weeks=excluded.weekly_retention_weeks,
                    monthly_retention_months=excluded.monthly_retention_months,
                    minimum_complete_backups=excluded.minimum_complete_backups,
                    reviewer=excluded.reviewer,
                    reason=excluded.reason,
                    current_version=excluded.current_version,
                    updated_at=excluded.updated_at
                """,
                (
                    payload["status"],
                    payload["retain_all_days"],
                    payload["weekly_retention_weeks"],
                    payload["monthly_retention_months"],
                    payload["minimum_complete_backups"],
                    actor,
                    reason,
                    version_no,
                    created_at,
                    timestamp,
                ),
            )
            connection.execute(
                """
                INSERT INTO backup_retention_policy_versions(
                    version_id,policy_id,version_no,status,retain_all_days,
                    weekly_retention_weeks,monthly_retention_months,
                    minimum_complete_backups,changed_by,reason,created_at
                ) VALUES(?,'backup_retention',?,?,?,?,?,?,?,?,?)
                """,
                (
                    stable_id(
                        "cwretentionv",
                        version_no,
                        json_dump(payload),
                        actor,
                        reason,
                    ),
                    version_no,
                    payload["status"],
                    payload["retain_all_days"],
                    payload["weekly_retention_weeks"],
                    payload["monthly_retention_months"],
                    payload["minimum_complete_backups"],
                    actor,
                    reason,
                    timestamp,
                ),
            )
            self.database.audit(
                stable_id("cwaudit", "backup_retention_policy_saved", version_no),
                "backup_retention_policy_saved",
                actor,
                "backup_retention_policy",
                "backup_retention",
                current_payload,
                payload,
                {
                    "reason": reason,
                    "policy_version": version_no,
                    "automatic_prune": False,
                    "web_delete_enabled": False,
                    "upstream_write": False,
                    "external_write": False,
                },
                connection=connection,
            )
        return self.backup_retention()

    def system_run_detail(self, run_id: str) -> dict[str, Any]:
        row = self.database.one(
            """
            SELECT run_id,mode,started_at,completed_at,status,receipt_json
            FROM ingest_runs WHERE run_id=?
            """,
            (run_id,),
        )
        if not row:
            raise KeyError("run_not_found")
        detail = self._run_payload(row)
        receipt = detail["receipt"]
        raw_errors = receipt.get("errors", [])
        errors: list[dict[str, Any]] = []
        for item in raw_errors if isinstance(raw_errors, list) else []:
            if not isinstance(item, dict):
                continue
            error = {
                "stage": safe_excerpt(item.get("stage"), 80) or "unknown",
                "error_code": safe_excerpt(item.get("error_code"), 240)
                or "unknown_error",
            }
            for field in ("connector_id", "target_id"):
                value = safe_excerpt(item.get(field), 160)
                if value:
                    error[field] = value
            errors.append(error)

        metrics = {
            field: _bounded_run_integer(receipt.get(field))
            for field in RUN_METRIC_FIELDS
        }
        artifacts = {
            field: safe_excerpt(receipt.get(field), 160)
            for field in RUN_ARTIFACT_FIELDS
            if safe_excerpt(receipt.get(field), 160)
        }
        result = receipt.get("result")
        if isinstance(result, dict):
            for field in RUN_RESULT_ARTIFACT_FIELDS:
                value = safe_excerpt(result.get(field), 160)
                if value:
                    artifacts[field] = value

        external_writes = detail["external_writes"]
        detail.update(
            {
                "metrics": metrics,
                "errors": errors,
                "artifacts": artifacts,
                "boundary": {
                    "upstream_write": detail["upstream_write"],
                    "external_writes": external_writes,
                    "external_write_detected": external_writes > 0,
                },
                "boundary_notice": (
                    "运行详情只回放本机数据库中的脱敏 receipt；不读取原始网页正文、"
                    "本机路径或凭据，也不触发重跑和任何外部动作。"
                ),
            }
        )
        return detail

    def overview(self) -> dict[str, Any]:
        candidates = self.database.scalar(
            "SELECT COUNT(*) FROM source_candidates WHERE approval_state='candidate'"
        )
        active_sources = self.database.scalar(
            "SELECT COUNT(*) FROM source_entities WHERE status IN ('active_test','active')"
        )
        active_targets = self.database.scalar(
            """
            SELECT COUNT(*) FROM monitor_targets t
            JOIN source_entities s ON s.source_id=t.source_id
            WHERE t.status IN ('active_test','active')
              AND s.status IN ('active_test','active')
            """
        )
        pending_changes = self.database.scalar(
            "SELECT COUNT(*) FROM change_events WHERE status='pending_review'"
        )
        structured_sources = self.database.scalar(
            "SELECT COUNT(*) FROM structured_source_registry"
        )
        failed_fetches = self.database.scalar(
            "SELECT COUNT(*) FROM fetch_runs WHERE status='failed'"
        )
        connectors = self.database.query(
            "SELECT connector_id,label,status,coverage_status,item_count,latest_item_at,checked_at FROM connector_registry ORDER BY connector_id"
        )
        generated = now_iso()
        kpis = [
            ("candidate_sources", int(candidates or 0), "待审核候选来源数", "/compliance-watch/sources/candidates"),
            ("active_sources", int(active_sources or 0), "active_test / active 来源实体数", "/compliance-watch/sources"),
            ("active_targets", int(active_targets or 0), "来源与目标均激活的可运行监控目标数", "/compliance-watch/sources"),
            ("pending_changes", int(pending_changes or 0), "待人工研判变化事件数", "/compliance-watch/changes?status=pending_review"),
            ("structured_sources", int(structured_sources or 0), "已登记结构化业务来源数", "/compliance-watch/system/structured-sources"),
        ]
        coverage_status = (
            "available"
            if connectors
            and all(item["coverage_status"] == "available" for item in connectors)
            else "partial"
        )
        return {
            "generated_at": generated,
            "coverage_status": coverage_status,
            "upstream_unhealthy": any(item["status"] not in {"healthy"} for item in connectors),
            "kpis": [
                {
                    "key": key,
                    "value": value,
                    "trend": None,
                    "period": "current",
                    "definition": definition,
                    "filters": {"route": route},
                    "generated_at": generated,
                    "coverage_status": coverage_status,
                }
                for key, value, definition, route in kpis
            ],
            "failed_fetches": int(failed_fetches or 0),
            "connectors": connectors,
            "recent_changes": self.list_changes(limit=8)["items"],
            "certification_readiness": self._certification_readiness(generated),
        }
