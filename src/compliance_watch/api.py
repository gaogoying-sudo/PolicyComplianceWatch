"""Versioned local REST API and same-origin SPA host."""

from __future__ import annotations

import ipaddress
import re
import uuid
from datetime import date
from typing import Annotated, Any, Literal, Optional

from fastapi import FastAPI, HTTPException, Path as ApiPath, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    UrlConstraints,
    field_validator,
    model_validator,
)

from .config import RuntimePaths
from .orchestration import Orchestrator
from .security import safe_excerpt
from .service import ComplianceWatchService
from .structured_source_verification import LarkReadError


HttpsUrl = Annotated[HttpUrl, UrlConstraints(allowed_schemes=["https"])]
WORK_ITEM_ID = re.compile(r"^cwworkitem_[0-9a-f]{20}$")
StructuredSourceArchetype = Literal[
    "project_plan_risk",
    "product_sample_baseline",
    "regulation_market",
    "test_checklist_evidence",
    "report_certificate_delivery",
    "institution_resource",
    "navigation_process_experience",
]
CertificationCategory = Literal[
    "certification",
    "emc",
    "safety",
    "factory_audit",
    "change",
    "chemical",
]
CertificationSignalStrength = Literal["high", "medium", "low"]
CertificationDocumentCoverage = Literal["specific_documents", "message_only"]
CertificationReviewStatus = Literal[
    "not_started",
    "draft",
    "ready_for_confirmation",
    "stale",
    "established",
]


class ReviewAction(BaseModel):
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)


class AcceptCandidateAction(ReviewAction):
    status: Literal["active_test", "active"] = "active_test"


class SourceUpdate(ReviewAction):
    name: Optional[str] = Field(default=None, min_length=2, max_length=300)
    short_name: Optional[str] = Field(default=None, max_length=160)
    country: Optional[str] = Field(default=None, max_length=120)
    official_domain: Optional[str] = Field(default=None, min_length=3, max_length=253)
    official_status: Optional[Literal["official", "institutional"]] = None
    professional_domain: Optional[str] = Field(default=None, max_length=160)
    owner: Optional[str] = Field(default=None, max_length=160)


class TargetCreate(BaseModel):
    name: str = Field(min_length=3, max_length=160)
    url: HttpUrl
    monitoring_intent: str = Field(min_length=8, max_length=1000)
    topics: list[str] = Field(default_factory=list, max_length=30)
    standards: list[str] = Field(default_factory=list, max_length=30)
    products: list[str] = Field(default_factory=list, max_length=30)
    markets: list[str] = Field(default_factory=list, max_length=30)
    change_types: list[str] = Field(default_factory=list, max_length=30)
    exclusions: list[str] = Field(default_factory=list, max_length=30)
    frequency: Literal["daily", "weekly", "monthly", "manual"] = "weekly"
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)

    @field_validator("topics", "standards", "products", "markets", "change_types", "exclusions")
    @classmethod
    def bounded_items(cls, values: list[str]) -> list[str]:
        return [safe_excerpt(item, 160) for item in values if item.strip()]


class TargetUpdate(ReviewAction):
    name: Optional[str] = Field(default=None, min_length=3, max_length=160)
    url: Optional[HttpUrl] = None
    monitoring_intent: Optional[str] = Field(default=None, min_length=8, max_length=1000)
    topics: Optional[list[str]] = Field(default=None, max_length=30)
    standards: Optional[list[str]] = Field(default=None, max_length=30)
    products: Optional[list[str]] = Field(default=None, max_length=30)
    markets: Optional[list[str]] = Field(default=None, max_length=30)
    change_types: Optional[list[str]] = Field(default=None, max_length=30)
    exclusions: Optional[list[str]] = Field(default=None, max_length=30)
    frequency: Optional[Literal["daily", "weekly", "monthly", "manual"]] = None

    @field_validator("topics", "standards", "products", "markets", "change_types", "exclusions")
    @classmethod
    def bounded_optional_items(cls, values: Optional[list[str]]) -> Optional[list[str]]:
        if values is None:
            return None
        return [safe_excerpt(item, 160) for item in values if item.strip()]


class EventReview(BaseModel):
    status: Literal[
        "valid_update",
        "false_positive",
        "not_applicable",
        "watch",
        "needs_followup",
        "closed",
    ]
    reviewer: str = Field(min_length=2, max_length=120)
    note: str = Field(default="", max_length=1000)


class NotificationReview(BaseModel):
    status: Literal["reviewed", "approved", "rejected"]
    reviewer: str = Field(min_length=2, max_length=120)
    note: str = Field(min_length=4, max_length=1000)
    payload_hash: str = Field(
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-f]{64}$",
    )


class NotificationOutboxPrepareAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_id: str = Field(
        min_length=2,
        max_length=64,
        pattern=r"^[a-z][a-z0-9_-]{1,63}$",
    )
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    payload_hash: str = Field(
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-f]{64}$",
    )
    confirm_target_scope: Literal[True]
    confirm_no_dispatch: Literal[True]


class NotificationOutboxReviewAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["reviewed", "approved", "rejected"]
    reviewer: str = Field(min_length=2, max_length=120)
    note: str = Field(min_length=4, max_length=1000)
    payload_hash: str = Field(
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-f]{64}$",
    )
    target_config_fingerprint: str = Field(
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-f]{64}$",
    )
    expected_version: int = Field(ge=1)
    confirm_target_scope: Literal[True]
    confirm_no_dispatch: Literal[True]


class NotificationDispatchPreflightAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    payload_hash: str = Field(
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-f]{64}$",
    )
    target_config_fingerprint: str = Field(
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-f]{64}$",
    )
    expected_version: int = Field(ge=1)
    confirm_preflight_only: Literal[True]


class NotificationOutboxApprovalResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approval_id: str
    outbox_version: int = Field(ge=2)
    status: Literal["reviewed", "approved", "rejected"]
    reviewer: str
    note: str
    payload_hash: str
    target_config_fingerprint: str
    created_at: str


class NotificationDispatchReceiptResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dispatch_id: str
    outbox_version: int = Field(ge=1)
    attempt_no: int = Field(ge=1)
    outcome: Literal["blocked", "failed", "sent", "verified"]
    reason_code: str
    payload_hash: str
    target_config_fingerprint: str
    current_target_fingerprint: str
    preflight_fingerprint: str
    actor: str
    external_write: bool
    readback_status: Literal["not_attempted", "pending", "verified", "failed"]
    duration_ms: int = Field(ge=0)
    created_at: str


class NotificationDispatchReadinessResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ready: Literal[False]
    reason_code: str
    checks: dict[str, bool]
    current_target_fingerprint: str
    config_version: int = Field(ge=0)
    external_write: Literal[False]
    dispatch_available: Literal[False]


class NotificationOutboxBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    local_control_plane_only: Literal[True]
    identity_verified: Literal[False]
    preflight_only: Literal[True]
    dispatch_available: Literal[False]
    external_write: Literal[False]
    readback_available: Literal[False]


class NotificationOutboxResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outbox_id: str = Field(pattern=r"^cwoutbox_[0-9a-f]{20}$")
    notification_id: str
    event_id: str
    target_id: str
    target_label: str
    channel: Literal["local_markdown", "feishu", "email"]
    payload_hash: str
    target_config_fingerprint: str
    target_config_version: int = Field(ge=1)
    status: Literal["draft", "reviewed", "approved", "rejected"]
    current_version: int = Field(ge=1)
    prepared_by: str
    preparation_reason: str
    created_at: str
    updated_at: str
    notification_status: str
    event_review_status: str
    simulation: bool
    approvals: list[NotificationOutboxApprovalResponse]
    dispatch_receipts: list[NotificationDispatchReceiptResponse]
    dispatch_readiness: NotificationDispatchReadinessResponse
    boundary: NotificationOutboxBoundaryResponse


class WeeklyDigestPreviewAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    week_start: Optional[date] = None
    selected_event_ids: list[str] = Field(min_length=1, max_length=5)

    @field_validator("selected_event_ids")
    @classmethod
    def validate_selected_event_ids(cls, values: list[str]) -> list[str]:
        if len(set(values)) != len(values):
            raise ValueError("不能重复选择同一变化事件")
        if any(not re.fullmatch(r"cwevent_[0-9a-f]{20}", value) for value in values):
            raise ValueError("变化事件 ID 格式无效")
        return values


class WeeklyMonitoringReviewAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    week_start: Optional[date] = None
    outcome: Literal["no_change_reviewed", "followup_required"]
    review_summary: str = Field(min_length=8, max_length=1000)
    coverage_gap: str = Field(default="", max_length=1000)
    next_action: str = Field(default="", max_length=1000)
    expected_version: Optional[int] = Field(default=None, ge=1)
    expected_coverage_snapshot_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    reviewer: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_current_coverage_reviewed: bool
    acknowledge_review_only_no_send_or_applicability: bool


class KnowledgeSearchProviderResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_id: Literal["knowledge_hub", "work_management"]
    label: str
    status: Literal["healthy", "degraded", "unavailable"]
    coverage_status: Literal["available", "partial", "missing"]
    result_count: int
    system_work_record_count: int
    reason_code: Optional[str] = None


class KnowledgeSearchResultResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    result_id: str
    source_ref: str = Field(pattern=r"^cwsearch_[0-9a-f]{20}$")
    source_system: Literal["knowledge_hub", "work_management"]
    source_type: str
    title: str
    heading: str
    excerpt: str
    source_url: Optional[HttpsUrl] = None
    modified_at: str
    evidence_status: Literal["candidate"]
    read_only: Literal[True]


class KnowledgeSearchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    match_mode: Literal["phrase", "any"]
    items: list[KnowledgeSearchResultResponse]
    system_work_records: list[KnowledgeSearchResultResponse]
    total: int
    system_work_record_total: int
    limit: int
    providers: list[KnowledgeSearchProviderResponse]
    coverage_status: Literal["available", "partial", "unavailable"]
    generated_at: str
    boundary_notice: str


class CertificationIntakeLiveConnectorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connector_id: Literal["work_management"]
    status: Literal["healthy", "degraded", "unavailable"]
    coverage_status: Literal["available", "partial", "missing"]
    observed_upstream_status: str
    checked_at: str


class CertificationIntakeCoverageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    generated_at: str
    status: str
    meaning: str
    upstream_health: str
    upstream_health_observed_at: Optional[str] = None
    live_connector: Optional[CertificationIntakeLiveConnectorResponse] = None
    database_mtime: Optional[str] = None
    message_earliest: Optional[str] = None
    message_latest: Optional[str] = None
    document_latest: Optional[str] = None
    wiki_available: bool
    known_gaps: list[str]
    upstream_write: Literal[False]
    external_write: Literal[False]


class CertificationIntakeSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_groups: int
    candidate_messages: int
    high_signal_groups: int
    recent_groups: int
    document_candidates: int
    ready_documents: int
    category_counts: dict[str, int]
    formal_projects: int


class SourceRegistryReadinessResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int
    api_verified: int
    mapping_versions: int
    archetypes: int


class CertificationIntakeCandidateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str = Field(pattern=r"^cwintake_[0-9a-f]{20}$")
    title: str
    dominant_category: CertificationCategory
    signal_strength: CertificationSignalStrength
    evidence_status: str
    hit_count: int
    hit_count_30d: int
    latest_hit: Optional[str] = None
    category_counts: dict[str, int]
    matched_terms: list[str]
    promotion_status: Literal["blocked"]


class CertificationIntakeListItemResponse(CertificationIntakeCandidateResponse):
    review_status: CertificationReviewStatus
    review_version: Optional[int] = Field(ge=1)
    review_updated_at: Optional[str]
    project_id: Optional[str] = Field(
        pattern=r"^cwproject_[0-9a-f]{20}$",
    )
    sample_count: int
    specific_document_count: int
    ready_specific_document_count: int


class CertificationIntakeSampleResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    occurred_at: Optional[str] = None
    excerpt: str
    categories: list[CertificationCategory]
    source_url: Optional[HttpsUrl] = None
    evidence_status: str


class CertificationIntakeDocumentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    updated_at: Optional[str] = None
    source_url: Optional[HttpsUrl] = None
    body_status: str
    evidence_status: str
    categories: list[CertificationCategory]
    relation_basis: Literal["candidate_title_overlap", "candidate_term_overlap"]


class PromotionGateReasonResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    label: str


class CertificationPromotionGateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["blocked"]
    eligible_for_promotion: Literal[False]
    reasons: list[PromotionGateReasonResponse]
    required_fields: list[str]


class CertificationIntakeListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["certification-intake-v1"]
    coverage: CertificationIntakeCoverageResponse
    summary: CertificationIntakeSummaryResponse
    source_registry: SourceRegistryReadinessResponse
    items: list[CertificationIntakeListItemResponse]
    total: int
    limit: int
    offset: int


class CertificationIntakeDetailResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["certification-intake-v1"]
    candidate_snapshot_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    coverage: CertificationIntakeCoverageResponse
    candidate: CertificationIntakeCandidateResponse
    samples: list[CertificationIntakeSampleResponse]
    related_documents: list[CertificationIntakeDocumentResponse]
    promotion_gate: CertificationPromotionGateResponse
    source_registry: SourceRegistryReadinessResponse


class CertificationIntakeReviewUpsert(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_snapshot_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: Literal["draft", "ready_for_confirmation"] = "draft"
    product: str = Field(default="", max_length=240)
    product_models: list[str] = Field(default_factory=list, max_length=30)
    target_markets: list[str] = Field(default_factory=list, max_length=30)
    current_gate: Literal["unassessed", "G0", "G1", "G2", "G3", "G4", "G5", "G6"] = (
        "unassessed"
    )
    evidence_scope: str = Field(default="", max_length=2000)
    project_owner: str = Field(default="", max_length=160)
    reviewer: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    expected_version: Optional[int] = Field(default=None, ge=1)
    reviewed_previous_snapshot_hash: Optional[str] = Field(
        default=None,
        pattern=r"^[0-9a-f]{64}$",
    )

    @field_validator("product_models", "target_markets")
    @classmethod
    def bounded_review_items(cls, values: list[str]) -> list[str]:
        return [safe_excerpt(item, 160) for item in values if item.strip()]


class CertificationIntakeReviewSnapshotResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_snapshot_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: Literal["draft", "ready_for_confirmation"]
    product: str
    product_models: list[str]
    target_markets: list[str]
    current_gate: Literal["unassessed", "G0", "G1", "G2", "G3", "G4", "G5", "G6"]
    evidence_scope: str
    project_owner: str


class CertificationIntakeReviewRecordResponse(CertificationIntakeReviewSnapshotResponse):
    candidate_id: str = Field(pattern=r"^cwintake_[0-9a-f]{20}$")
    reviewer: str
    reason: str
    current_version: int
    created_at: str
    updated_at: str


class CertificationIntakeReviewVersionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: str
    version_no: int
    payload: CertificationIntakeReviewSnapshotResponse
    changed_by: str
    reason: str
    created_at: str


class CertificationSelectionGateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["not_started", "draft", "ready_for_confirmation", "stale", "established"]
    ready_for_confirmation: bool
    missing_fields: list[str]
    formal_promotion_eligible: Literal[False]
    local_project_establishment_eligible: bool
    promotion_blockers: list[PromotionGateReasonResponse]


class CertificationReviewBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upstream_write: Literal[False]
    external_write: Literal[False]
    formal_project_created: bool
    project_id: Optional[str] = Field(default=None, pattern=r"^cwproject_[0-9a-f]{20}$")


class CertificationIntakeReviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate: CertificationIntakeCandidateResponse
    candidate_snapshot_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    coverage: CertificationIntakeCoverageResponse
    review: Optional[CertificationIntakeReviewRecordResponse] = None
    versions: list[CertificationIntakeReviewVersionResponse]
    selection_gate: CertificationSelectionGateResponse
    boundary: CertificationReviewBoundaryResponse


class CertificationProjectEstablishAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_snapshot_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    expected_review_version: int = Field(ge=1)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_scope_and_sources: Literal[True]
    acknowledge_unassessed_technical_state: Literal[True]


class CertificationProjectChecklistCreateAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template_version_id: str = Field(pattern=r"^cwchecktplv_[0-9a-f]{20}$")
    expected_project_updated_at: str = Field(min_length=1, max_length=64)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_template_version_and_scope_reviewed: Literal[True]
    acknowledge_copy_has_no_execution_or_approval: Literal[True]


class CertificationProjectEvidenceRefInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_kind: Literal["https", "knowledge", "structured_source"] = "https"
    source_ref: str = Field(default="", max_length=64)
    source_url: Optional[HttpsUrl] = None
    source_version: str = Field(default="", max_length=120)
    label: str = Field(default="", max_length=300)
    evidence_status: Literal["candidate", "partial", "confirmed"]
    note: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def validate_locator(self):
        if self.source_kind == "https":
            if self.source_url is None or len(self.label.strip()) < 2:
                raise ValueError("HTTPS 证据需要来源 URL 和至少 2 个字符的标签")
            if self.source_ref:
                raise ValueError("HTTPS 证据不能同时提交 source_ref")
            return self
        if self.source_url is not None:
            raise ValueError("内部来源引用的 URL 与标签由服务端解析")
        pattern = (
            r"^cwsearch_[0-9a-f]{20}$"
            if self.source_kind == "knowledge"
            else r"^cwstructv_[0-9a-f]{20}$"
        )
        if not re.fullmatch(pattern, self.source_ref):
            raise ValueError("内部来源引用格式无效")
        return self


class CertificationProjectEvidenceRefResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_link_id: str
    project_id: str
    object_type: Literal["project", "gate", "signoff", "risk"]
    object_key: str
    source_kind: Literal["https", "knowledge", "structured_source"]
    source_ref: str
    source_url: Optional[HttpsUrl] = None
    source_version: str
    label: str
    evidence_status: Literal["candidate", "partial", "confirmed"]
    note: str
    added_by: str
    reason: str
    created_at: str
    updated_at: str


class CertificationControlEvidenceRefInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_kind: Literal["https"] = "https"
    source_ref: Literal[""] = ""
    source_url: HttpsUrl
    source_version: Literal[""] = ""
    label: str = Field(min_length=2, max_length=300)
    evidence_status: Literal["candidate", "partial", "confirmed"]
    note: str = Field(default="", max_length=500)


class CertificationProjectChecklistExecutionUpsertAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    owner: str = Field(min_length=2, max_length=160)
    planned_date: str = Field(default="", pattern=r"^(?:|\d{4}-\d{2}-\d{2})$")
    status: Literal[
        "not_started", "in_progress", "blocked", "completed", "not_applicable"
    ]
    execution_note: str = Field(default="", max_length=3000)
    deviation_status: Literal["none", "open", "addressed"] = "none"
    deviation_summary: str = Field(default="", max_length=3000)
    evidence_refs: list[CertificationControlEvidenceRefInput] = Field(
        default_factory=list,
        max_length=20,
    )
    expected_project_updated_at: str = Field(min_length=1, max_length=64)
    expected_execution_version: int = Field(ge=0)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_item_scope_and_evidence_reviewed: Literal[True]
    acknowledge_execution_not_ncr_signoff_or_gate: Literal[True]

    @model_validator(mode="after")
    def validate_execution_state(self):
        if self.planned_date:
            try:
                date.fromisoformat(self.planned_date)
            except ValueError as error:
                raise ValueError("Checklist 计划日期必须为有效的 YYYY-MM-DD") from error
        note = self.execution_note.strip()
        deviation = self.deviation_summary.strip()
        if self.status in {"blocked", "not_applicable"} and len(note) < 4:
            raise ValueError("阻断或不适用状态必须说明至少 4 个字符的原因")
        if self.status == "completed" and (
            len(note) < 4
            or not any(
                item.evidence_status == "confirmed" for item in self.evidence_refs
            )
        ):
            raise ValueError("完成检查项需要人工说明和至少一条 confirmed 证据")
        if self.deviation_status == "none" and deviation:
            raise ValueError("无偏差状态不能填写偏差说明")
        if self.deviation_status != "none" and len(deviation) < 4:
            raise ValueError("偏差状态需要至少 4 个字符的偏差说明")
        if self.deviation_status == "addressed" and not any(
            item.evidence_status == "confirmed" for item in self.evidence_refs
        ):
            raise ValueError("已处理偏差至少需要一条 confirmed 证据")
        return self


class ChecklistRetrospectiveSuggestionCreateAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_version_id: str = Field(pattern=r"^cwcheckexecv_[0-9a-f]{20}$")
    expected_execution_version: int = Field(ge=1)
    suggestion_type: Literal["update_item", "remove_item", "add_item"]
    proposed_domain: str = Field(default="", max_length=500)
    proposed_module: str = Field(default="", max_length=500)
    proposed_check_item: str = Field(default="", max_length=500)
    proposal_note: str = Field(min_length=8, max_length=3000)
    evidence_refs: list[CertificationControlEvidenceRefInput] = Field(
        min_length=1,
        max_length=20,
    )
    expected_project_updated_at: str = Field(min_length=1, max_length=64)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_execution_and_evidence_reviewed: Literal[True]
    acknowledge_suggestion_does_not_change_template: Literal[True]

    @model_validator(mode="after")
    def validate_proposal(self):
        if len(self.proposal_note.strip()) < 8:
            raise ValueError("复盘建议需要至少 8 个字符的事实与改进说明")
        if self.suggestion_type == "remove_item":
            if any(
                value.strip()
                for value in (
                    self.proposed_domain,
                    self.proposed_module,
                    self.proposed_check_item,
                )
            ):
                raise ValueError("删除建议不能同时填写替代内容")
        elif len(self.proposed_check_item.strip()) < 4:
            raise ValueError("新增或修改建议需要至少 4 个字符的检查项内容")
        if not any(
            item.evidence_status == "confirmed" for item in self.evidence_refs
        ):
            raise ValueError("复盘建议至少需要一条 confirmed 证据")
        return self


class ChecklistRetrospectiveReviewAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    suggestion_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    decision: Literal["approved", "changes_requested"]
    reviewer: str = Field(min_length=2, max_length=120)
    reviewer_role: str = Field(min_length=2, max_length=160)
    reason: str = Field(min_length=8, max_length=1000)
    confirm_suggestion_and_evidence_reviewed: Literal[True]
    acknowledge_review_does_not_publish_template: Literal[True]


class CertificationEvidenceSnapshotResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_kind: Literal["https", "knowledge", "structured_source"]
    source_ref: str
    source_url: Optional[HttpsUrl] = None
    source_version: str
    label: str
    evidence_status: Literal["candidate", "partial", "confirmed"]
    note: str


class CertificationProjectEvidenceLinkAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_ref: CertificationProjectEvidenceRefInput
    expected_project_updated_at: str = Field(min_length=1, max_length=64)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_source_reviewed: Literal[True]


class CertificationProjectRecordEvidenceReviewAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    disposition: Literal["adopted", "rejected"]
    scope_note: str = Field(min_length=4, max_length=500)
    expected_project_updated_at: str = Field(min_length=1, max_length=64)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_snapshot_reviewed: Literal[True]
    acknowledge_project_scope_only: Literal[True]


class CertificationProjectRecordDuplicateResolutionAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pair_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    decision: Literal["same_object", "different_objects", "needs_followup"]
    preferred_snapshot_id: Optional[str] = Field(
        default=None,
        pattern=r"^cwrowsnap_[0-9a-f]{20}$",
    )
    decision_note: str = Field(min_length=4, max_length=1000)
    expected_project_updated_at: str = Field(min_length=1, max_length=64)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_pair_reviewed: Literal[True]
    acknowledge_no_merge_or_control_use: Literal[True]

    @model_validator(mode="after")
    def validate_preferred_snapshot(self):
        if self.decision == "same_object" and not self.preferred_snapshot_id:
            raise ValueError("判定为同一对象时必须选择回放锚点")
        if self.decision != "same_object" and self.preferred_snapshot_id is not None:
            raise ValueError("非同一对象处置不能指定回放锚点")
        return self


class CertificationProjectConfigurationBaselineItemInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: Literal[
        "hardware",
        "structure",
        "software",
        "bom",
        "cable",
        "accessory",
        "label",
        "other",
    ]
    item_name: str = Field(min_length=2, max_length=120)
    declared_value: str = Field(min_length=1, max_length=500)
    note: str = Field(default="", max_length=500)
    snapshot_ids: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("snapshot_ids")
    @classmethod
    def validate_snapshot_ids(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("同一配置项不能重复关联记录快照")
        for value in values:
            if not re.fullmatch(r"cwrowsnap_[0-9a-f]{20}", value):
                raise ValueError("配置基线记录快照引用格式无效")
        return values


class CertificationProjectConfigurationBaselineControlledArtifactInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    artifact_kind: Literal["bom", "drawing", "software"]
    document_title: str = Field(min_length=2, max_length=200)
    document_identifier: str = Field(min_length=2, max_length=160)
    revision: str = Field(min_length=1, max_length=120)
    source_url: str = Field(min_length=8, max_length=2048)
    evidence_status: Literal["candidate", "partial", "confirmed"]
    applicability_note: str = Field(default="", max_length=500)


class CertificationProjectConfigurationBaselineFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    baseline_name: str = Field(min_length=4, max_length=200)
    model_scope: list[str] = Field(min_length=1, max_length=20)
    review_status: Literal["draft", "ready_for_review"] = "draft"
    items: list[CertificationProjectConfigurationBaselineItemInput] = Field(
        min_length=1,
        max_length=30,
    )
    controlled_artifacts: list[
        CertificationProjectConfigurationBaselineControlledArtifactInput
    ] = Field(default_factory=list, max_length=20)
    expected_project_updated_at: str = Field(min_length=1, max_length=64)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_values_manually_entered: Literal[True]
    confirm_controlled_artifacts_reviewed: Literal[True]
    acknowledge_not_technical_release: Literal[True]

    @field_validator("model_scope")
    @classmethod
    def validate_model_scope(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values]
        if any(not value or len(value) > 160 for value in cleaned):
            raise ValueError("配置基线型号范围无效")
        if len(cleaned) != len(set(cleaned)):
            raise ValueError("配置基线型号范围不能重复")
        return cleaned

    @model_validator(mode="after")
    def validate_unique_items(self):
        identities = [
            (item.category, item.item_name.strip().casefold()) for item in self.items
        ]
        if len(identities) != len(set(identities)):
            raise ValueError("同一分类下的配置项名称不能重复")
        if self.review_status == "ready_for_review" and not any(
            item.snapshot_ids for item in self.items
        ):
            raise ValueError("待复核基线至少需要一份已采用记录快照")
        artifact_identities = [
            (
                artifact.artifact_kind,
                artifact.document_identifier.strip().casefold(),
                artifact.revision.strip().casefold(),
            )
            for artifact in self.controlled_artifacts
        ]
        if len(artifact_identities) != len(set(artifact_identities)):
            raise ValueError("同一类型、文档号和版本的受控工程资料不能重复")
        if self.review_status == "ready_for_review" and (
            not self.controlled_artifacts
            or any(
                artifact.evidence_status != "confirmed"
                for artifact in self.controlled_artifacts
            )
        ):
            raise ValueError("待复核基线的受控工程资料必须至少一份且全部 confirmed")
        return self


class CertificationProjectConfigurationBaselineCreateAction(
    CertificationProjectConfigurationBaselineFields
):
    pass


class CertificationProjectConfigurationBaselineUpdateAction(
    CertificationProjectConfigurationBaselineFields
):
    expected_baseline_version: int = Field(ge=1)


class CertificationProjectConfigurationBaselineTechnicalReviewAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["accepted", "rejected"]
    conclusion: str = Field(min_length=8, max_length=2000)
    evidence_refs: list[CertificationControlEvidenceRefInput] = Field(
        min_length=1,
        max_length=20,
    )
    expected_project_updated_at: str = Field(min_length=1, max_length=64)
    expected_baseline_version: int = Field(ge=1)
    expected_review_version: int = Field(ge=0)
    actor: str = Field(min_length=2, max_length=120)
    professional_role: str = Field(min_length=2, max_length=160)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_professional_responsibility: Literal[True]
    acknowledge_local_audit_label_only: Literal[True]


class CertificationProjectConfigurationBaselineSignoffSupportAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    support_disposition: Literal["supports", "does_not_support", "needs_followup"]
    support_scope: str = Field(min_length=8, max_length=2000)
    limitations: str = Field(min_length=4, max_length=2000)
    expected_project_updated_at: str = Field(min_length=1, max_length=64)
    expected_baseline_version: int = Field(ge=1)
    expected_review_version: int = Field(ge=1)
    expected_support_version: int = Field(ge=0)
    actor: str = Field(min_length=2, max_length=120)
    professional_role: str = Field(min_length=2, max_length=160)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_review_and_signoff_scope: Literal[True]
    acknowledge_support_not_signoff_decision: Literal[True]


class CertificationProjectConfigurationBaselineChangeAssessmentAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    impact_disposition: Literal[
        "no_identified_impact",
        "review_required",
        "verification_required",
        "blocked",
    ]
    change_summary: str = Field(min_length=8, max_length=2000)
    impact_areas: list[
        Literal[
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
        ]
    ] = Field(min_length=1, max_length=10)
    affected_models: list[str] = Field(min_length=1, max_length=20)
    verification_plan: str = Field(min_length=8, max_length=2000)
    evidence_refs: list[CertificationControlEvidenceRefInput] = Field(
        min_length=1,
        max_length=20,
    )
    expected_project_updated_at: str = Field(min_length=1, max_length=64)
    expected_baseline_version: int = Field(ge=2)
    expected_from_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    expected_to_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    expected_assessment_version: int = Field(ge=0)
    actor: str = Field(min_length=2, max_length=120)
    professional_role: str = Field(min_length=2, max_length=160)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_adjacent_versions_compared: Literal[True]
    acknowledge_not_signoff_or_gate: Literal[True]

    @field_validator("impact_areas", "affected_models")
    @classmethod
    def validate_unique_change_lists(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values]
        if any(not value for value in cleaned) or len(cleaned) != len(set(cleaned)):
            raise ValueError("配置变更影响范围不能包含空值或重复项")
        return cleaned


class CertificationProjectRecordEvidenceCellResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_field: str
    normalized_fields: list[str]
    display_value: str
    value_state: Literal["empty", "present", "truncated", "hidden"]


class CertificationProjectRecordEvidenceReviewVersionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: str
    review_id: str
    project_id: str = Field(pattern=r"^cwproject_[0-9a-f]{20}$")
    snapshot_id: str = Field(pattern=r"^cwrowsnap_[0-9a-f]{20}$")
    version_no: int = Field(ge=1)
    disposition: Literal["adopted", "rejected"]
    scope_note: str
    reviewed_by: str
    reason: str
    created_at: str


class CertificationProjectRecordEvidenceReviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_id: str
    project_id: str = Field(pattern=r"^cwproject_[0-9a-f]{20}$")
    snapshot_id: str = Field(pattern=r"^cwrowsnap_[0-9a-f]{20}$")
    disposition: Literal["adopted", "rejected"]
    scope_note: str
    reviewed_by: str
    reason: str
    current_version: int = Field(ge=1)
    created_at: str
    updated_at: str


class CertificationProjectRecordEvidenceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: str = Field(pattern=r"^cwrowsnap_[0-9a-f]{20}$")
    source_id: str
    source_display_name: str
    source_kind: Literal["bitable", "sheet", "wiki"]
    source_version_no: int = Field(ge=1)
    semantic_mapping_version: int = Field(ge=1)
    record_ref: str = Field(pattern=r"^cwrecord_[0-9a-f]{20}$")
    evidence_status: Literal["candidate", "confirmed"]
    cells: list[CertificationProjectRecordEvidenceCellResponse]
    created_at: str
    superseded_by_snapshot_id: Optional[str] = Field(
        default=None,
        pattern=r"^cwrowsnap_[0-9a-f]{20}$",
    )
    is_current: bool
    eligible_for_review: bool
    decision_state: Literal["pending", "adopted", "rejected", "superseded"]
    review: Optional[CertificationProjectRecordEvidenceReviewResponse] = None
    review_versions: list[CertificationProjectRecordEvidenceReviewVersionResponse]


class CertificationProjectRecordEvidenceSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int = Field(ge=0)
    pending: int = Field(ge=0)
    adopted: int = Field(ge=0)
    rejected: int = Field(ge=0)
    superseded: int = Field(ge=0)
    truncated: bool


class CertificationProjectRiskCreateAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=4, max_length=240)
    fact_pattern: str = Field(min_length=8, max_length=2000)
    impact: str = Field(default="", max_length=1000)
    severity: Literal["unknown", "low", "medium", "high", "critical"] = "unknown"
    owner: str = Field(default="", max_length=160)
    next_action: str = Field(default="", max_length=1000)
    due_date: str = Field(default="", pattern=r"^(?:|\d{4}-\d{2}-\d{2})$")
    escalation_trigger: str = Field(default="", max_length=1000)
    evidence_status: Literal["candidate", "partial", "confirmed"] = "candidate"
    evidence_refs: list[CertificationControlEvidenceRefInput] = Field(
        default_factory=list, max_length=20
    )
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_risk_scope_and_evidence: Literal[True]


class CertificationProjectRiskTransitionAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["escalate", "close", "reopen"]
    summary: str = Field(min_length=8, max_length=2000)
    evidence_refs: list[CertificationControlEvidenceRefInput] = Field(
        default_factory=list, max_length=20
    )
    expected_updated_at: str = Field(min_length=1, max_length=64)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_transition_scope_and_evidence: Literal[True]


class CertificationProjectSignoffAssignmentAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    signer: str = Field(min_length=2, max_length=160)
    professional_role: str = Field(min_length=2, max_length=160)
    backup_signer: str = Field(default="", max_length=160)
    expected_updated_at: str = Field(min_length=1, max_length=64)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_signer_scope: Literal[True]


class CertificationProjectSignoffCapabilityCoverageAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    coverage_disposition: Literal[
        "internal_covered", "external_support_required", "capability_gap"
    ]
    external_support_party: str = Field(default="", max_length=200)
    coverage_scope: str = Field(min_length=8, max_length=2000)
    gap_summary: str = Field(min_length=4, max_length=2000)
    action_owner: str = Field(min_length=2, max_length=160)
    next_action: str = Field(min_length=4, max_length=1000)
    escalation_trigger: str = Field(min_length=4, max_length=1000)
    target_date: str = Field(default="", pattern=r"^(?:|\d{4}-\d{2}-\d{2})$")
    expected_project_updated_at: str = Field(min_length=1, max_length=64)
    expected_signoff_updated_at: str = Field(min_length=1, max_length=64)
    expected_coverage_version: int = Field(ge=0)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_coverage_scope_and_assignment: Literal[True]
    acknowledge_plan_not_signoff_or_outreach: Literal[True]

    @field_validator("target_date")
    @classmethod
    def validate_target_date(cls, value: str) -> str:
        if value:
            try:
                date.fromisoformat(value)
            except ValueError as error:
                raise ValueError("能力覆盖目标日期必须为有效的 YYYY-MM-DD") from error
        return value

    @model_validator(mode="after")
    def validate_disposition_fields(self):
        party = self.external_support_party.strip()
        if self.coverage_disposition == "external_support_required":
            if len(party) < 2:
                raise ValueError("需要外部支持时必须明确外部支持方候选")
        elif party:
            raise ValueError("只有需要外部支持时才能记录外部支持方候选")
        return self


class CertificationProjectNonconformityCreateAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gate_code: Literal["", "G0", "G1", "G2", "G3", "G4", "G5", "G6"] = ""
    origin_type: Literal[
        "internal_test", "lab_test", "audit", "report_review", "production", "other"
    ]
    title: str = Field(min_length=4, max_length=240)
    observed_fact: str = Field(min_length=8, max_length=3000)
    requirement_ref: str = Field(default="", max_length=500)
    affected_scope: str = Field(min_length=4, max_length=2000)
    severity: Literal["unknown", "low", "medium", "high", "critical"]
    owner: str = Field(min_length=2, max_length=160)
    target_date: str = Field(default="", pattern=r"^(?:|\d{4}-\d{2}-\d{2})$")
    finding_evidence_refs: list[CertificationControlEvidenceRefInput] = Field(
        min_length=1, max_length=20
    )
    expected_project_updated_at: str = Field(min_length=1, max_length=64)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_finding_scope_and_evidence: Literal[True]
    acknowledge_manual_ncr_not_gate_or_risk: Literal[True]

    @field_validator("target_date")
    @classmethod
    def validate_target_date(cls, value: str) -> str:
        if value:
            try:
                date.fromisoformat(value)
            except ValueError as error:
                raise ValueError("不符合项目标日期必须为有效的 YYYY-MM-DD") from error
        return value


class CertificationProjectNonconformityUpdateAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gate_code: Literal["", "G0", "G1", "G2", "G3", "G4", "G5", "G6"] = ""
    origin_type: Literal[
        "internal_test", "lab_test", "audit", "report_review", "production", "other"
    ]
    title: str = Field(min_length=4, max_length=240)
    observed_fact: str = Field(min_length=8, max_length=3000)
    requirement_ref: str = Field(default="", max_length=500)
    affected_scope: str = Field(min_length=4, max_length=2000)
    severity: Literal["unknown", "low", "medium", "high", "critical"]
    owner: str = Field(min_length=2, max_length=160)
    target_date: str = Field(default="", pattern=r"^(?:|\d{4}-\d{2}-\d{2})$")
    status: Literal[
        "open",
        "analysis_in_progress",
        "corrective_action_in_progress",
        "verification_pending",
        "closed",
    ]
    root_cause_state: Literal["unassessed", "hypothesis", "confirmed"]
    root_cause_method: str = Field(default="", max_length=160)
    root_cause_summary: str = Field(default="", max_length=3000)
    corrective_work_item_ids: list[str] = Field(default_factory=list, max_length=20)
    verification_summary: str = Field(default="", max_length=3000)
    finding_evidence_refs: list[CertificationControlEvidenceRefInput] = Field(
        min_length=1, max_length=20
    )
    verification_evidence_refs: list[CertificationControlEvidenceRefInput] = Field(
        default_factory=list, max_length=20
    )
    expected_project_updated_at: str = Field(min_length=1, max_length=64)
    expected_nonconformity_version: int = Field(ge=1)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_analysis_actions_and_evidence: Literal[True]
    acknowledge_closure_not_gate_signoff_or_risk: Literal[True]

    @field_validator("target_date")
    @classmethod
    def validate_target_date(cls, value: str) -> str:
        if value:
            try:
                date.fromisoformat(value)
            except ValueError as error:
                raise ValueError("不符合项目标日期必须为有效的 YYYY-MM-DD") from error
        return value

    @field_validator("corrective_work_item_ids")
    @classmethod
    def validate_work_item_ids(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("整改行动计划项不得重复")
        if any(not re.fullmatch(r"^cwworkitem_[0-9a-f]{20}$", value) for value in values):
            raise ValueError("整改行动计划项 ID 无效")
        return values

    @model_validator(mode="after")
    def validate_stage_content(self):
        method = self.root_cause_method.strip()
        summary = self.root_cause_summary.strip()
        verification = self.verification_summary.strip()
        if self.root_cause_state == "unassessed":
            if method or summary:
                raise ValueError("根因未评估时不能填写根因方法或结论")
        elif len(method) < 2 or len(summary) < 8:
            raise ValueError("根因假设或确认需要方法和至少 8 个字符的说明")
        if self.status == "open":
            if self.root_cause_state != "unassessed" or self.corrective_work_item_ids:
                raise ValueError("开放状态必须保持根因未评估且不关联整改行动")
        elif self.status == "analysis_in_progress":
            if self.root_cause_state == "unassessed":
                raise ValueError("进入根因分析必须记录根因假设或人工确认")
        elif self.root_cause_state != "confirmed" or not self.corrective_work_item_ids:
            raise ValueError("进入整改、验证或关闭前必须确认根因并关联整改行动")
        if self.status not in {"verification_pending", "closed"} and verification:
            raise ValueError("只有待验证或已关闭状态可以记录验证说明")
        if self.status == "closed":
            if len(verification) < 8:
                raise ValueError("关闭不符合项需要验证结论")
            if not any(
                evidence.evidence_status == "confirmed"
                for evidence in self.verification_evidence_refs
            ):
                raise ValueError("关闭不符合项至少需要一条 confirmed 验证证据")
        return self


class CertificationProjectTestPlanCreateAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    baseline_id: str = Field(pattern=r"^cwbase_[0-9a-f]{20}$")
    expected_baseline_version: int = Field(ge=1)
    gate_code: Literal["G2", "G3"]
    title: str = Field(min_length=4, max_length=240)
    test_type: Literal[
        "internal_precheck", "third_party_formal", "witnessed", "verification", "other"
    ]
    laboratory: str = Field(min_length=2, max_length=200)
    test_basis: list[str] = Field(min_length=1, max_length=20)
    model_scope: list[str] = Field(min_length=1, max_length=20)
    sample_configuration: str = Field(min_length=8, max_length=3000)
    software_version: str = Field(default="", max_length=160)
    operating_modes: list[str] = Field(min_length=1, max_length=20)
    worst_case_rationale: str = Field(min_length=8, max_length=3000)
    planned_start_date: str = Field(default="", pattern=r"^(?:|\d{4}-\d{2}-\d{2})$")
    planned_end_date: str = Field(default="", pattern=r"^(?:|\d{4}-\d{2}-\d{2})$")
    owner: str = Field(min_length=2, max_length=160)
    evidence_refs: list[CertificationControlEvidenceRefInput] = Field(
        default_factory=list, max_length=20
    )
    expected_project_updated_at: str = Field(min_length=1, max_length=64)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_sample_basis_and_worst_case: Literal[True]
    acknowledge_plan_not_gate_signoff_or_dispatch: Literal[True]

    @field_validator("test_basis", "model_scope", "operating_modes")
    @classmethod
    def validate_unique_lists(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("送测计划列表项不得重复")
        return values

    @model_validator(mode="after")
    def validate_dates(self):
        for value in (self.planned_start_date, self.planned_end_date):
            if value:
                try:
                    date.fromisoformat(value)
                except ValueError as error:
                    raise ValueError("送测计划日期必须为有效的 YYYY-MM-DD") from error
        if (
            self.planned_start_date
            and self.planned_end_date
            and self.planned_end_date < self.planned_start_date
        ):
            raise ValueError("送测计划结束日期不能早于开始日期")
        return self


class CertificationProjectTestPlanUpdateAction(CertificationProjectTestPlanCreateAction):
    status: Literal[
        "draft", "ready_for_review", "scheduled", "in_execution", "closed", "cancelled"
    ]
    expected_test_plan_version: int = Field(ge=1)


class CertificationProjectTestRunCreateAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_label: str = Field(min_length=4, max_length=200)
    sample_identifier: str = Field(min_length=2, max_length=160)
    operator_label: str = Field(min_length=2, max_length=160)
    expected_project_updated_at: str = Field(min_length=1, max_length=64)
    expected_test_plan_version: int = Field(ge=1)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_plan_sample_and_operator: Literal[True]
    acknowledge_result_not_ncr_gate_or_signoff: Literal[True]


class CertificationProjectTestRunUpdateAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_label: str = Field(min_length=4, max_length=200)
    sample_identifier: str = Field(min_length=2, max_length=160)
    started_on: str = Field(default="", pattern=r"^(?:|\d{4}-\d{2}-\d{2})$")
    ended_on: str = Field(default="", pattern=r"^(?:|\d{4}-\d{2}-\d{2})$")
    status: Literal["planned", "in_progress", "completed", "aborted"]
    result: Literal["unassessed", "pass", "fail", "partial", "invalidated"]
    factual_observation: str = Field(default="", max_length=3000)
    deviation_summary: str = Field(default="", max_length=3000)
    evidence_refs: list[CertificationControlEvidenceRefInput] = Field(
        default_factory=list, max_length=20
    )
    operator_label: str = Field(min_length=2, max_length=160)
    expected_project_updated_at: str = Field(min_length=1, max_length=64)
    expected_test_plan_version: int = Field(ge=1)
    expected_test_run_version: int = Field(ge=1)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_observation_result_and_evidence: Literal[True]
    acknowledge_result_not_ncr_gate_or_signoff: Literal[True]

    @model_validator(mode="after")
    def validate_run_state(self):
        for value in (self.started_on, self.ended_on):
            if value:
                try:
                    date.fromisoformat(value)
                except ValueError as error:
                    raise ValueError("测试运行日期必须为有效的 YYYY-MM-DD") from error
        if self.started_on and self.ended_on and self.ended_on < self.started_on:
            raise ValueError("测试运行结束日期不能早于开始日期")
        if self.status == "planned":
            if (
                self.started_on
                or self.ended_on
                or self.result != "unassessed"
                or self.factual_observation.strip()
                or self.deviation_summary.strip()
                or self.evidence_refs
            ):
                raise ValueError("计划中运行不能提前填写结果、日期、观察或证据")
        elif self.status == "in_progress":
            if not self.started_on or self.ended_on or self.result != "unassessed":
                raise ValueError("执行中运行需要开始日期且不能提前填写结束日期或结果")
        elif self.status == "completed":
            if (
                not self.started_on
                or not self.ended_on
                or self.result not in {"pass", "fail", "partial"}
                or len(self.factual_observation.strip()) < 8
                or not any(item.evidence_status == "confirmed" for item in self.evidence_refs)
            ):
                raise ValueError("完成运行需要日期、事实观察、明确结果和 confirmed 证据")
        elif (
            self.result != "invalidated"
            or len(self.factual_observation.strip()) < 8
            or not self.evidence_refs
        ):
            raise ValueError("中止运行需要 invalidated 结果、事实说明和来源证据")
        return self


class CertificationProjectWorkItemCreateAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_type: Literal["action", "milestone", "deliverable"]
    gate_code: Literal["", "G0", "G1", "G2", "G3", "G4", "G5", "G6"] = ""
    title: str = Field(min_length=4, max_length=240)
    description: str = Field(default="", max_length=2000)
    owner: str = Field(min_length=2, max_length=160)
    due_date: str = Field(default="", pattern=r"^(?:|\d{4}-\d{2}-\d{2})$")
    dependency_ids: list[str] = Field(default_factory=list, max_length=10)
    sequence_no: int = Field(ge=1, le=1000)
    expected_project_updated_at: str = Field(min_length=1, max_length=64)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_plan_scope_and_dependencies: Literal[True]
    acknowledge_local_plan_only_no_external_task: Literal[True]

    @field_validator("due_date")
    @classmethod
    def validate_due_date(cls, value: str) -> str:
        if value:
            try:
                date.fromisoformat(value)
            except ValueError as error:
                raise ValueError("项目行动计划截止日期必须为有效的 YYYY-MM-DD") from error
        return value

    @field_validator("dependency_ids")
    @classmethod
    def validate_dependency_ids(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("项目行动计划依赖项不得重复")
        if any(not WORK_ITEM_ID.fullmatch(value) for value in values):
            raise ValueError("项目行动计划依赖项 ID 无效")
        return values


class CertificationProjectWorkItemUpdateAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_type: Literal["action", "milestone", "deliverable"]
    gate_code: Literal["", "G0", "G1", "G2", "G3", "G4", "G5", "G6"] = ""
    title: str = Field(min_length=4, max_length=240)
    description: str = Field(default="", max_length=2000)
    owner: str = Field(min_length=2, max_length=160)
    status: Literal[
        "planned", "in_progress", "blocked", "ready_for_review", "completed", "cancelled"
    ]
    due_date: str = Field(default="", pattern=r"^(?:|\d{4}-\d{2}-\d{2})$")
    blocked_reason: str = Field(default="", max_length=1000)
    completion_note: str = Field(default="", max_length=2000)
    dependency_ids: list[str] = Field(default_factory=list, max_length=10)
    sequence_no: int = Field(ge=1, le=1000)
    expected_project_updated_at: str = Field(min_length=1, max_length=64)
    expected_item_version: int = Field(ge=1)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_plan_scope_and_dependencies: Literal[True]
    acknowledge_completion_not_gate_or_signoff: Literal[True]

    @field_validator("due_date")
    @classmethod
    def validate_due_date(cls, value: str) -> str:
        if value:
            try:
                date.fromisoformat(value)
            except ValueError as error:
                raise ValueError("项目行动计划截止日期必须为有效的 YYYY-MM-DD") from error
        return value

    @field_validator("dependency_ids")
    @classmethod
    def validate_dependency_ids(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("项目行动计划依赖项不得重复")
        if any(not WORK_ITEM_ID.fullmatch(value) for value in values):
            raise ValueError("项目行动计划依赖项 ID 无效")
        return values

    @model_validator(mode="after")
    def validate_status_details(self):
        blocked_reason = self.blocked_reason.strip()
        completion_note = self.completion_note.strip()
        if self.status == "blocked":
            if len(blocked_reason) < 4:
                raise ValueError("阻断状态必须说明至少 4 个字符的阻断原因")
        elif blocked_reason:
            raise ValueError("只有阻断状态才能记录阻断原因")
        if self.status == "completed":
            if len(completion_note) < 4:
                raise ValueError("完成状态必须说明至少 4 个字符的完成人工确认")
        elif completion_note:
            raise ValueError("只有完成状态才能记录完成人工确认")
        return self


class CertificationProjectSignoffDecisionAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["signed", "rejected"]
    conclusion: str = Field(min_length=8, max_length=2000)
    evidence_refs: list[CertificationControlEvidenceRefInput] = Field(
        min_length=1, max_length=20
    )
    expected_updated_at: str = Field(min_length=1, max_length=64)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_professional_responsibility: Literal[True]


class CertificationProjectGateUpdateAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    process_status: Literal[
        "not_started", "in_progress", "blocked", "ready_for_review", "completed"
    ]
    technical_status: Literal[
        "unassessed", "needs_review", "blocked", "accepted", "rejected"
    ]
    evidence_status: Literal["missing", "candidate", "partial", "confirmed"]
    evidence_refs: list[CertificationControlEvidenceRefInput] = Field(
        default_factory=list, max_length=20
    )
    expected_updated_at: str = Field(min_length=1, max_length=64)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_status_and_evidence_reviewed: Literal[True]


class CertificationProjectGateDecisionAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected"]
    required_signoff_codes: list[str] = Field(default_factory=list, max_length=9)
    expected_updated_at: str = Field(min_length=1, max_length=64)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_gate_scope_and_evidence: Literal[True]


class CertificationProjectResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str = Field(pattern=r"^cwproject_[0-9a-f]{20}$")
    source_candidate_id: str = Field(pattern=r"^cwintake_[0-9a-f]{20}$")
    source_review_version: int
    candidate_snapshot_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: Literal["active", "paused", "archived"]
    product: str
    product_models: list[str]
    target_markets: list[str]
    reported_gate: Literal["G0", "G1", "G2", "G3", "G4", "G5", "G6"]
    project_owner: str
    evidence_scope: str
    evidence_status: Literal["scope_confirmed", "partial", "superseded"]
    confirmed_by: str
    confirmation_reason: str
    current_version: int
    created_at: str
    updated_at: str
    approved_gate_count: Optional[int] = None
    completed_signoff_count: Optional[int] = None
    open_risk_count: Optional[int] = None
    open_work_item_count: Optional[int] = None
    open_nonconformity_count: Optional[int] = None
    next_action_title: Optional[str] = None


class CertificationProjectChecklistItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_item_id: str = Field(pattern=r"^cwcheckitem_[0-9a-f]{20}$")
    source_position: int = Field(ge=1, le=100)
    domain: str = Field(max_length=500)
    module: str = Field(max_length=500)
    check_item: str = Field(max_length=500)
    origin_kind: Optional[
        Literal["retrospective_update", "retrospective_add"]
    ] = None
    origin_suggestion_id: Optional[str] = Field(
        default=None,
        pattern=r"^cwcheckretro_[0-9a-f]{20}$",
    )


class CertificationProjectChecklistResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_checklist_id: str = Field(pattern=r"^cwprojcheck_[0-9a-f]{20}$")
    project_id: str = Field(pattern=r"^cwproject_[0-9a-f]{20}$")
    template_id: str = Field(pattern=r"^cwchecktpl_[0-9a-f]{20}$")
    template_version_id: str = Field(pattern=r"^cwchecktplv_[0-9a-f]{20}$")
    template_version_no: int = Field(ge=1)
    template_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_asset_id: str = Field(pattern=r"^cwcheckasset_[0-9a-f]{20}$")
    source_asset_title: str = Field(min_length=1, max_length=160)
    title: str = Field(min_length=4, max_length=160)
    purpose: str = Field(min_length=8, max_length=1200)
    intended_stage: str = Field(min_length=2, max_length=80)
    scope_note: str = Field(min_length=8, max_length=1200)
    maintainer_role: str = Field(min_length=2, max_length=160)
    item_count: int = Field(ge=1, le=100)
    items: list[CertificationProjectChecklistItemResponse] = Field(
        min_length=1,
        max_length=100,
    )
    created_by: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    created_at: str
    version_locked: Literal[True]


class CertificationProjectChecklistSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int = Field(ge=0, le=50)
    total_items: int = Field(ge=0, le=5000)


class CertificationProjectChecklistExecutionVersionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_version_id: str = Field(pattern=r"^cwcheckexecv_[0-9a-f]{20}$")
    execution_id: str = Field(pattern=r"^cwcheckexec_[0-9a-f]{20}$")
    project_checklist_id: str = Field(pattern=r"^cwprojcheck_[0-9a-f]{20}$")
    project_id: str = Field(pattern=r"^cwproject_[0-9a-f]{20}$")
    source_item_id: str = Field(pattern=r"^cwcheckitem_[0-9a-f]{20}$")
    source_position: int = Field(ge=1, le=100)
    version_no: int = Field(ge=1)
    owner: str = Field(min_length=2, max_length=160)
    planned_date: str
    status: Literal[
        "not_started", "in_progress", "blocked", "completed", "not_applicable"
    ]
    execution_note: str
    deviation_status: Literal["none", "open", "addressed"]
    deviation_summary: str
    evidence_refs: list[CertificationEvidenceSnapshotResponse] = Field(max_length=20)
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    changed_by: str
    reason: str
    created_at: str


class CertificationProjectChecklistExecutionResponse(
    CertificationProjectChecklistExecutionVersionResponse
):
    current_version: int = Field(ge=1)
    updated_at: str
    versions: list[CertificationProjectChecklistExecutionVersionResponse] = Field(
        min_length=1,
        max_length=20,
    )
    version_history_truncated: bool


class ChecklistRetrospectiveReviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_id: str = Field(pattern=r"^cwcheckretrorev_[0-9a-f]{20}$")
    decision: Literal["approved", "changes_requested"]
    reviewer: str = Field(min_length=2, max_length=120)
    reviewer_role: str = Field(min_length=2, max_length=160)
    reason: str = Field(min_length=8, max_length=1000)
    created_at: str


class ChecklistRetrospectiveBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_snapshot_immutable: Literal[True]
    confirmed_https_evidence_required: Literal[True]
    automatic_template_change: Literal[False]
    automatic_project_copy_update: Literal[False]
    technical_signoff_completed: Literal[False]
    gate_approved: Literal[False]
    upstream_write: Literal[False]
    external_write: Literal[False]


class ChecklistRetrospectiveSuggestionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    suggestion_id: str = Field(pattern=r"^cwcheckretro_[0-9a-f]{20}$")
    project_id: str = Field(pattern=r"^cwproject_[0-9a-f]{20}$")
    project_checklist_id: str = Field(pattern=r"^cwprojcheck_[0-9a-f]{20}$")
    execution_id: str = Field(pattern=r"^cwcheckexec_[0-9a-f]{20}$")
    execution_version_id: str = Field(pattern=r"^cwcheckexecv_[0-9a-f]{20}$")
    execution_version_no: int = Field(ge=1)
    template_id: str = Field(pattern=r"^cwchecktpl_[0-9a-f]{20}$")
    template_version_id: str = Field(pattern=r"^cwchecktplv_[0-9a-f]{20}$")
    template_version_no: int = Field(ge=1)
    original_source_item_id: str = Field(pattern=r"^cwcheckitem_[0-9a-f]{20}$")
    original_source_position: int = Field(ge=1, le=100)
    original_domain: str = Field(max_length=500)
    original_module: str = Field(max_length=500)
    original_check_item: str = Field(min_length=1, max_length=500)
    suggestion_type: Literal["update_item", "remove_item", "add_item"]
    proposed_domain: str = Field(max_length=500)
    proposed_module: str = Field(max_length=500)
    proposed_check_item: str = Field(max_length=500)
    proposal_note: str = Field(min_length=8, max_length=3000)
    evidence_refs: list[CertificationEvidenceSnapshotResponse] = Field(
        min_length=1,
        max_length=20,
    )
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    created_by: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    created_at: str
    review_status: Literal["unreviewed", "approved", "changes_requested"]
    review: Optional[ChecklistRetrospectiveReviewResponse] = None
    consumed_draft_id: Optional[str] = Field(
        default=None,
        pattern=r"^cwcheckdraft_[0-9a-f]{20}$",
    )
    boundary: ChecklistRetrospectiveBoundaryResponse


class ChecklistRetrospectiveListSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    unreviewed: int = Field(ge=0, le=100)
    approved: int = Field(ge=0, le=100)
    changes_requested: int = Field(ge=0, le=100)
    available_for_revision: int = Field(ge=0, le=100)


class ChecklistRetrospectiveListBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manual_review_required: Literal[True]
    approved_suggestion_is_not_template_change: Literal[True]
    revision_draft_required: Literal[True]
    published_version_required: Literal[True]
    existing_project_copies_immutable: Literal[True]
    upstream_write: Literal[False]
    external_write: Literal[False]


class ChecklistRetrospectiveListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ChecklistRetrospectiveSuggestionResponse] = Field(max_length=100)
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
    current_template_version_id: str = Field(pattern=r"^cwchecktplv_[0-9a-f]{20}$")
    current_template_version_no: int = Field(ge=1)
    summary: ChecklistRetrospectiveListSummaryResponse
    boundary: ChecklistRetrospectiveListBoundaryResponse


class CertificationProjectChecklistExecutionSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_items: int = Field(ge=1, le=100)
    recorded: int = Field(ge=0, le=100)
    not_started: int = Field(ge=0, le=100)
    in_progress: int = Field(ge=0, le=100)
    blocked: int = Field(ge=0, le=100)
    completed: int = Field(ge=0, le=100)
    not_applicable: int = Field(ge=0, le=100)
    unrecorded: int = Field(ge=0, le=100)
    open_deviations: int = Field(ge=0, le=100)
    retrospective_suggestions: int = Field(ge=0, le=100)
    approved_retrospective_suggestions: int = Field(ge=0, le=100)


class CertificationProjectChecklistExecutionBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    copy_snapshot_immutable: Literal[True]
    execution_manual_only: Literal[True]
    object_evidence_https_only: Literal[True]
    automatic_risk_creation: Literal[False]
    automatic_nonconformity_creation: Literal[False]
    automatic_signoff_completion: Literal[False]
    automatic_gate_approval: Literal[False]
    retrospective_suggestion_requires_review: Literal[True]
    automatic_template_change: Literal[False]
    upstream_write: Literal[False]
    external_write: Literal[False]


class CertificationProjectChecklistDetailResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_checklist: CertificationProjectChecklistResponse
    project_status: Literal["active", "paused", "archived"]
    project_updated_at: str
    executions: list[CertificationProjectChecklistExecutionResponse] = Field(
        max_length=100
    )
    retrospective_suggestions: list[ChecklistRetrospectiveSuggestionResponse] = Field(
        max_length=100
    )
    execution_summary: CertificationProjectChecklistExecutionSummaryResponse
    boundary: CertificationProjectChecklistExecutionBoundaryResponse


class CertificationProjectWorkItemVersionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    work_item_version_id: str = Field(pattern=r"^cwworkitemv_[0-9a-f]{20}$")
    work_item_id: str = Field(pattern=r"^cwworkitem_[0-9a-f]{20}$")
    project_id: str = Field(pattern=r"^cwproject_[0-9a-f]{20}$")
    version_no: int = Field(ge=1)
    item_type: Literal["action", "milestone", "deliverable"]
    gate_code: Literal["", "G0", "G1", "G2", "G3", "G4", "G5", "G6"]
    title: str
    description: str
    owner: str
    status: Literal[
        "planned", "in_progress", "blocked", "ready_for_review", "completed", "cancelled"
    ]
    due_date: str
    blocked_reason: str
    completion_note: str
    dependency_ids: list[str]
    sequence_no: int = Field(ge=1, le=1000)
    changed_by: str
    reason: str
    created_at: str


class CertificationProjectWorkItemResponse(CertificationProjectWorkItemVersionResponse):
    current_version: int = Field(ge=1)
    updated_at: str
    dependencies_ready: bool
    blocking_dependency_ids: list[str]
    versions: list[CertificationProjectWorkItemVersionResponse]


class CertificationProjectWorkPlanSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int = Field(ge=0)
    open: int = Field(ge=0)
    planned: int = Field(ge=0)
    in_progress: int = Field(ge=0)
    blocked: int = Field(ge=0)
    ready_for_review: int = Field(ge=0)
    completed: int = Field(ge=0)
    cancelled: int = Field(ge=0)
    overdue: int = Field(ge=0)
    next_action_item_id: Optional[str] = Field(
        default=None, pattern=r"^cwworkitem_[0-9a-f]{20}$"
    )


class CertificationProjectNonconformityWorkItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    work_item_id: str = Field(pattern=r"^cwworkitem_[0-9a-f]{20}$")
    title: str
    owner: str
    status: Literal[
        "planned", "in_progress", "blocked", "ready_for_review", "completed", "cancelled"
    ]
    due_date: str
    updated_at: str


class CertificationProjectNonconformityClosureGateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    root_cause_confirmed: bool
    corrective_actions_linked: bool
    corrective_actions_completed: bool
    verification_summary_present: bool
    confirmed_verification_evidence: bool
    ready_for_closure: bool


class CertificationProjectNonconformityVersionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nonconformity_version_id: str = Field(pattern=r"^cwncrv_[0-9a-f]{20}$")
    nonconformity_id: str = Field(pattern=r"^cwncr_[0-9a-f]{20}$")
    project_id: str = Field(pattern=r"^cwproject_[0-9a-f]{20}$")
    version_no: int = Field(ge=1)
    gate_code: Literal["", "G0", "G1", "G2", "G3", "G4", "G5", "G6"]
    origin_type: Literal[
        "internal_test", "lab_test", "audit", "report_review", "production", "other"
    ]
    title: str
    observed_fact: str
    requirement_ref: str
    affected_scope: str
    severity: Literal["unknown", "low", "medium", "high", "critical"]
    owner: str
    target_date: str
    status: Literal[
        "open",
        "analysis_in_progress",
        "corrective_action_in_progress",
        "verification_pending",
        "closed",
    ]
    root_cause_state: Literal["unassessed", "hypothesis", "confirmed"]
    root_cause_method: str
    root_cause_summary: str
    corrective_work_item_ids: list[str]
    verification_summary: str
    finding_evidence_refs: list[CertificationEvidenceSnapshotResponse]
    verification_evidence_refs: list[CertificationEvidenceSnapshotResponse]
    changed_by: str
    reason: str
    created_at: str


class CertificationProjectNonconformityResponse(
    CertificationProjectNonconformityVersionResponse
):
    current_version: int = Field(ge=1)
    updated_at: str
    corrective_work_items: list[CertificationProjectNonconformityWorkItemResponse]
    closure_gate: CertificationProjectNonconformityClosureGateResponse
    versions: list[CertificationProjectNonconformityVersionResponse]


class CertificationProjectNonconformitySummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int = Field(ge=0)
    open: int = Field(ge=0)
    analysis_in_progress: int = Field(ge=0)
    corrective_action_in_progress: int = Field(ge=0)
    verification_pending: int = Field(ge=0)
    closed: int = Field(ge=0)
    overdue: int = Field(ge=0)


class CertificationProjectTestRunVersionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_run_version_id: str = Field(pattern=r"^cwtestrunv_[0-9a-f]{20}$")
    test_run_id: str = Field(pattern=r"^cwtestrun_[0-9a-f]{20}$")
    test_plan_id: str = Field(pattern=r"^cwtestplan_[0-9a-f]{20}$")
    project_id: str = Field(pattern=r"^cwproject_[0-9a-f]{20}$")
    version_no: int = Field(ge=1)
    plan_version_no: int = Field(ge=1)
    plan_execution_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    run_label: str
    sample_identifier: str
    started_on: str
    ended_on: str
    status: Literal["planned", "in_progress", "completed", "aborted"]
    result: Literal["unassessed", "pass", "fail", "partial", "invalidated"]
    factual_observation: str
    deviation_summary: str
    evidence_refs: list[CertificationEvidenceSnapshotResponse]
    operator_label: str
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    changed_by: str
    reason: str
    created_at: str


class CertificationProjectTestRunResponse(CertificationProjectTestRunVersionResponse):
    current_version: int = Field(ge=1)
    updated_at: str
    binding_state: Literal["current", "stale"]
    ncr_followup_required: bool
    versions: list[CertificationProjectTestRunVersionResponse]


class CertificationProjectTestExecutionGateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    baseline_current: bool
    baseline_ready_for_review: bool
    baseline_technical_review_accepted: bool
    confirmed_plan_evidence: bool
    status_allows_run: bool
    ready_for_run: bool


class CertificationProjectTestPlanCloseGateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    has_runs: bool
    has_completed_run: bool
    all_runs_terminal: bool
    all_run_bindings_current: bool
    ready_for_closure: bool


class CertificationProjectTestPlanVersionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_plan_version_id: str = Field(pattern=r"^cwtestplanv_[0-9a-f]{20}$")
    test_plan_id: str = Field(pattern=r"^cwtestplan_[0-9a-f]{20}$")
    project_id: str = Field(pattern=r"^cwproject_[0-9a-f]{20}$")
    version_no: int = Field(ge=1)
    baseline_id: str = Field(pattern=r"^cwbase_[0-9a-f]{20}$")
    baseline_version_no: int = Field(ge=1)
    baseline_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    gate_code: Literal["G2", "G3"]
    title: str
    test_type: Literal[
        "internal_precheck", "third_party_formal", "witnessed", "verification", "other"
    ]
    laboratory: str
    test_basis: list[str]
    model_scope: list[str]
    sample_configuration: str
    software_version: str
    operating_modes: list[str]
    worst_case_rationale: str
    planned_start_date: str
    planned_end_date: str
    owner: str
    status: Literal[
        "draft", "ready_for_review", "scheduled", "in_execution", "closed", "cancelled"
    ]
    evidence_refs: list[CertificationEvidenceSnapshotResponse]
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    execution_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    changed_by: str
    reason: str
    created_at: str


class CertificationProjectTestPlanResponse(CertificationProjectTestPlanVersionResponse):
    current_version: int = Field(ge=1)
    updated_at: str
    baseline_binding_state: Literal["current", "stale"]
    baseline_review_state: Literal[
        "missing", "stale", "accepted_current", "rejected_current"
    ]
    execution_gate: CertificationProjectTestExecutionGateResponse
    close_gate: CertificationProjectTestPlanCloseGateResponse
    runs: list[CertificationProjectTestRunResponse]
    versions: list[CertificationProjectTestPlanVersionResponse]


class CertificationProjectTestExecutionSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_plans: int = Field(ge=0)
    open_plans: int = Field(ge=0)
    scheduled_or_running_plans: int = Field(ge=0)
    closed_plans: int = Field(ge=0)
    stale_plan_bindings: int = Field(ge=0)
    total_runs: int = Field(ge=0)
    active_runs: int = Field(ge=0)
    completed_runs: int = Field(ge=0)
    failed_or_partial_runs: int = Field(ge=0)


class CertificationProjectRecordDuplicateSnapshotResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: str = Field(pattern=r"^cwrowsnap_[0-9a-f]{20}$")
    source_id: str
    source_display_name: str
    source_kind: Literal["bitable", "sheet", "wiki"]
    source_version_no: int = Field(ge=1)
    semantic_mapping_version: int = Field(ge=1)
    evidence_status: Literal["candidate", "confirmed"]
    cells: list[CertificationProjectRecordEvidenceCellResponse]
    created_at: str
    project_review_version: int = Field(ge=1)


class CertificationProjectRecordDuplicateResolutionVersionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: str
    resolution_id: str
    project_id: str = Field(pattern=r"^cwproject_[0-9a-f]{20}$")
    pair_id: str = Field(pattern=r"^cwduppair_[0-9a-f]{20}$")
    left_snapshot_id: str = Field(pattern=r"^cwrowsnap_[0-9a-f]{20}$")
    right_snapshot_id: str = Field(pattern=r"^cwrowsnap_[0-9a-f]{20}$")
    pair_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    version_no: int = Field(ge=1)
    decision: Literal["same_object", "different_objects", "needs_followup"]
    preferred_snapshot_id: Optional[str] = Field(
        default=None,
        pattern=r"^cwrowsnap_[0-9a-f]{20}$",
    )
    decision_note: str
    reviewed_by: str
    reason: str
    created_at: str


class CertificationProjectRecordDuplicateResolutionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resolution_id: str
    project_id: str = Field(pattern=r"^cwproject_[0-9a-f]{20}$")
    pair_id: str = Field(pattern=r"^cwduppair_[0-9a-f]{20}$")
    left_snapshot_id: str = Field(pattern=r"^cwrowsnap_[0-9a-f]{20}$")
    right_snapshot_id: str = Field(pattern=r"^cwrowsnap_[0-9a-f]{20}$")
    pair_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    decision: Literal["same_object", "different_objects", "needs_followup"]
    preferred_snapshot_id: Optional[str] = Field(
        default=None,
        pattern=r"^cwrowsnap_[0-9a-f]{20}$",
    )
    decision_note: str
    reviewed_by: str
    reason: str
    current_version: int = Field(ge=1)
    created_at: str
    updated_at: str


class CertificationProjectRecordDuplicatePairResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pair_id: str = Field(pattern=r"^cwduppair_[0-9a-f]{20}$")
    pair_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    shared_fields: list[str]
    left: CertificationProjectRecordDuplicateSnapshotResponse
    right: CertificationProjectRecordDuplicateSnapshotResponse
    decision_state: Literal[
        "pending", "same_object", "different_objects", "needs_followup"
    ]
    resolution: Optional[CertificationProjectRecordDuplicateResolutionResponse] = None
    resolution_versions: list[
        CertificationProjectRecordDuplicateResolutionVersionResponse
    ]


class CertificationProjectRecordDuplicateHistoricalResolutionResponse(
    CertificationProjectRecordDuplicateResolutionResponse
):
    inactive_reason: Literal[
        "candidate_fingerprint_changed", "pair_no_longer_eligible"
    ]
    versions: list[CertificationProjectRecordDuplicateResolutionVersionResponse]


class CertificationProjectRecordDuplicateSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_pairs: int = Field(ge=0)
    visible_pairs: int = Field(ge=0)
    pending: int = Field(ge=0)
    same_object: int = Field(ge=0)
    different_objects: int = Field(ge=0)
    needs_followup: int = Field(ge=0)
    historical: int = Field(ge=0)
    truncated: bool


class CertificationProjectRecordDuplicateBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_matching_only: Literal[True]
    automatic_merge: Literal[False]
    snapshot_mutation: Literal[False]
    control_evidence_enabled: Literal[False]
    upstream_write: Literal[False]
    external_write: Literal[False]


class CertificationProjectRecordDuplicateListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: CertificationProjectResponse
    items: list[CertificationProjectRecordDuplicatePairResponse]
    historical_resolutions: list[
        CertificationProjectRecordDuplicateHistoricalResolutionResponse
    ]
    summary: CertificationProjectRecordDuplicateSummaryResponse
    boundary: CertificationProjectRecordDuplicateBoundaryResponse


class CertificationProjectConfigurationBaselineSnapshotRefResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: str = Field(pattern=r"^cwrowsnap_[0-9a-f]{20}$")
    source_id: str
    source_display_name: str
    created_at: str
    is_current: bool
    project_disposition: Literal["adopted", "rejected", "superseded", "missing"]
    eligible: bool


class CertificationProjectConfigurationBaselineItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str = Field(pattern=r"^cwbaseitem_[0-9a-f]{20}$")
    category: Literal[
        "hardware",
        "structure",
        "software",
        "bom",
        "cable",
        "accessory",
        "label",
        "other",
    ]
    item_name: str
    declared_value: str
    note: str
    snapshot_refs: list[CertificationProjectConfigurationBaselineSnapshotRefResponse]


class CertificationProjectConfigurationBaselineControlledArtifactResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    artifact_ref_id: str = Field(pattern=r"^cwbaseartifact_[0-9a-f]{20}$")
    version_id: str = Field(pattern=r"^cwbasev_[0-9a-f]{20}$")
    artifact_kind: Literal["bom", "drawing", "software"]
    document_title: str
    document_identifier: str
    revision: str
    source_url: str
    evidence_status: Literal["candidate", "partial", "confirmed"]
    applicability_note: str
    created_at: str


class CertificationProjectConfigurationBaselineVersionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: str = Field(pattern=r"^cwbasev_[0-9a-f]{20}$")
    baseline_id: str = Field(pattern=r"^cwbase_[0-9a-f]{20}$")
    project_id: str = Field(pattern=r"^cwproject_[0-9a-f]{20}$")
    version_no: int = Field(ge=1)
    baseline_name: str
    model_scope: list[str]
    review_status: Literal["draft", "ready_for_review"]
    items: list[CertificationProjectConfigurationBaselineItemResponse]
    controlled_artifacts: list[
        CertificationProjectConfigurationBaselineControlledArtifactResponse
    ]
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    changed_by: str
    reason: str
    created_at: str
    evidence_state: Literal["unlinked", "ready", "partial", "stale"]
    controlled_artifact_state: Literal["unlinked", "ready", "partial"]


class CertificationProjectConfigurationBaselineTechnicalReviewVersionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_version_id: str = Field(pattern=r"^cwbasereviewv_[0-9a-f]{20}$")
    review_id: str = Field(pattern=r"^cwbasereview_[0-9a-f]{20}$")
    baseline_id: str = Field(pattern=r"^cwbase_[0-9a-f]{20}$")
    project_id: str = Field(pattern=r"^cwproject_[0-9a-f]{20}$")
    version_no: int = Field(ge=1)
    baseline_version_no: int = Field(ge=1)
    baseline_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    decision: Literal["accepted", "rejected"]
    conclusion: str
    evidence_refs: list[CertificationEvidenceSnapshotResponse]
    reviewed_by: str
    professional_role: str
    reason: str
    created_at: str


class CertificationProjectConfigurationBaselineTechnicalReviewResponse(
    CertificationProjectConfigurationBaselineTechnicalReviewVersionResponse
):
    current_version: int = Field(ge=1)
    updated_at: str
    binding_state: Literal["current", "stale"]
    versions: list[
        CertificationProjectConfigurationBaselineTechnicalReviewVersionResponse
    ]


class CertificationProjectConfigurationBaselineChangeAssessmentVersionResponse(
    BaseModel
):
    model_config = ConfigDict(extra="forbid")

    change_version_id: str = Field(pattern=r"^cwbasechangev_[0-9a-f]{20}$")
    change_id: str = Field(pattern=r"^cwbasechange_[0-9a-f]{20}$")
    baseline_id: str = Field(pattern=r"^cwbase_[0-9a-f]{20}$")
    project_id: str = Field(pattern=r"^cwproject_[0-9a-f]{20}$")
    version_no: int = Field(ge=1)
    from_version_no: int = Field(ge=1)
    to_version_no: int = Field(ge=2)
    from_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    to_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    impact_disposition: Literal[
        "no_identified_impact",
        "review_required",
        "verification_required",
        "blocked",
    ]
    change_summary: str
    impact_areas: list[str]
    affected_models: list[str]
    verification_plan: str
    evidence_refs: list[CertificationEvidenceSnapshotResponse]
    assessed_by: str
    professional_role: str
    reason: str
    created_at: str


class CertificationProjectConfigurationBaselineChangeAssessmentResponse(
    CertificationProjectConfigurationBaselineChangeAssessmentVersionResponse
):
    current_version: int = Field(ge=1)
    updated_at: str
    versions: list[
        CertificationProjectConfigurationBaselineChangeAssessmentVersionResponse
    ]


class CertificationProjectConfigurationBaselineSignoffSupportVersionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    support_version_id: str = Field(pattern=r"^cwbasesupportv_[0-9a-f]{20}$")
    support_id: str = Field(pattern=r"^cwbasesupport_[0-9a-f]{20}$")
    baseline_id: str = Field(pattern=r"^cwbase_[0-9a-f]{20}$")
    project_id: str = Field(pattern=r"^cwproject_[0-9a-f]{20}$")
    signoff_code: str
    version_no: int = Field(ge=1)
    review_id: str = Field(pattern=r"^cwbasereview_[0-9a-f]{20}$")
    review_version_id: str = Field(pattern=r"^cwbasereviewv_[0-9a-f]{20}$")
    review_version_no: int = Field(ge=1)
    baseline_version_no: int = Field(ge=1)
    baseline_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    support_disposition: Literal["supports", "does_not_support", "needs_followup"]
    support_scope: str
    limitations: str
    mapped_by: str
    professional_role: str
    reason: str
    created_at: str


class CertificationProjectConfigurationBaselineSignoffSupportResponse(
    CertificationProjectConfigurationBaselineSignoffSupportVersionResponse
):
    signoff_label: str
    signoff_status: Literal[
        "unassigned", "assigned", "pending_review", "signed", "rejected"
    ]
    current_version: int = Field(ge=1)
    updated_at: str
    binding_state: Literal["current", "stale"]
    versions: list[
        CertificationProjectConfigurationBaselineSignoffSupportVersionResponse
    ]


class CertificationProjectConfigurationBaselineResponse(
    CertificationProjectConfigurationBaselineVersionResponse
):
    current_version: int = Field(ge=1)
    updated_at: str
    versions: list[CertificationProjectConfigurationBaselineVersionResponse]
    technical_review: Optional[
        CertificationProjectConfigurationBaselineTechnicalReviewResponse
    ] = None
    change_assessments: list[
        CertificationProjectConfigurationBaselineChangeAssessmentResponse
    ]
    current_change_assessment: Optional[
        CertificationProjectConfigurationBaselineChangeAssessmentResponse
    ] = None
    signoff_supports: list[
        CertificationProjectConfigurationBaselineSignoffSupportResponse
    ]


class CertificationProjectConfigurationBaselineSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int = Field(ge=0)
    draft: int = Field(ge=0)
    ready_for_review: int = Field(ge=0)
    stale_or_partial: int = Field(ge=0)
    pending_technical_review: int = Field(ge=0)
    accepted_current: int = Field(ge=0)
    rejected_current: int = Field(ge=0)
    review_stale: int = Field(ge=0)
    controlled_artifact_refs: int = Field(ge=0)
    baselines_with_controlled_artifacts: int = Field(ge=0)
    version_transitions: int = Field(ge=0)
    assessed_transitions: int = Field(ge=0)
    pending_current_transition: int = Field(ge=0)
    current_followup_required: int = Field(ge=0)
    signoff_support_mappings: int = Field(ge=0)
    current_signoff_supports: int = Field(ge=0)
    current_signoff_non_supports: int = Field(ge=0)
    current_signoff_followups: int = Field(ge=0)
    signoff_support_stale: int = Field(ge=0)


class CertificationProjectGateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    gate_code: Literal["G0", "G1", "G2", "G3", "G4", "G5", "G6"]
    gate_label: str
    process_status: Literal["not_started", "in_progress", "blocked", "ready_for_review", "completed"]
    technical_status: Literal["unassessed", "needs_review", "blocked", "accepted", "rejected"]
    evidence_status: Literal["missing", "candidate", "partial", "confirmed"]
    decision_status: Literal["pending", "approved", "rejected"]
    decided_by: str
    decision_reason: str
    decided_at: str
    updated_at: str
    evidence_refs: list[CertificationProjectEvidenceRefResponse] = Field(
        default_factory=list
    )
    required_signoff_codes: list[str] = Field(default_factory=list)


class CertificationProjectSignoffResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    signoff_code: str
    signoff_label: str
    status: Literal["unassigned", "assigned", "pending_review", "signed", "rejected"]
    signer: str
    professional_role: str
    backup_signer: str
    conclusion: str
    evidence_count: int
    signed_at: str
    updated_at: str
    evidence_refs: list[CertificationProjectEvidenceRefResponse] = Field(
        default_factory=list
    )
    capability_coverage: Optional[
        "CertificationProjectSignoffCapabilityCoverageResponse"
    ] = None


class CertificationProjectSignoffCapabilityCoverageVersionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    coverage_version_id: str = Field(pattern=r"^cwcoveragev_[0-9a-f]{20}$")
    coverage_id: str = Field(pattern=r"^cwcoverage_[0-9a-f]{20}$")
    project_id: str = Field(pattern=r"^cwproject_[0-9a-f]{20}$")
    signoff_code: str
    version_no: int = Field(ge=1)
    assignment_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    coverage_disposition: Literal[
        "internal_covered", "external_support_required", "capability_gap"
    ]
    external_support_party: str
    coverage_scope: str
    gap_summary: str
    action_owner: str
    next_action: str
    escalation_trigger: str
    target_date: str
    assessed_by: str
    reason: str
    created_at: str


class CertificationProjectSignoffCapabilityCoverageResponse(
    CertificationProjectSignoffCapabilityCoverageVersionResponse
):
    current_version: int = Field(ge=1)
    updated_at: str
    binding_state: Literal["current", "stale"]
    versions: list[CertificationProjectSignoffCapabilityCoverageVersionResponse]


class CertificationProjectSignoffCapabilityCoverageSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_signoffs: int = Field(ge=0)
    assessed: int = Field(ge=0)
    unassessed: int = Field(ge=0)
    internal_covered: int = Field(ge=0)
    external_support_required: int = Field(ge=0)
    capability_gap: int = Field(ge=0)
    stale: int = Field(ge=0)


class CertificationProjectRiskTransitionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transition_id: str
    project_id: str
    risk_id: str
    action: Literal["escalate", "close", "reopen"]
    from_status: Literal["open", "escalated", "closed"]
    to_status: Literal["open", "escalated", "closed"]
    summary: str
    evidence_refs: list[CertificationEvidenceSnapshotResponse] = Field(
        default_factory=list
    )
    actor: str
    reason: str
    created_at: str


class CertificationProjectRiskResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    risk_id: str
    project_id: str
    title: str
    fact_pattern: str
    impact: str
    severity: Literal["unknown", "low", "medium", "high", "critical"]
    status: Literal["open", "escalated", "closed"]
    owner: str
    next_action: str
    due_date: str
    escalation_trigger: str
    evidence_status: Literal["candidate", "partial", "confirmed"]
    reported_by: str
    reason: str
    created_at: str
    updated_at: str
    evidence_refs: list[CertificationProjectEvidenceRefResponse] = Field(
        default_factory=list
    )
    transition_history: list[CertificationProjectRiskTransitionResponse] = Field(
        default_factory=list
    )


class CertificationProjectListSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approved_gates: int
    pending_gates: int
    completed_signoffs: int
    pending_signoffs: int
    open_risks: int
    open_work_items: int
    blocked_work_items: int
    open_nonconformities: int


class CertificationProjectBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upstream_write: Literal[False]
    external_write: Literal[False]
    automatic_gate_approval: Optional[Literal[False]] = None
    automatic_technical_signoff: Optional[Literal[False]] = None
    reported_gate_is_approval: Optional[Literal[False]] = None
    any_gate_approved: Optional[bool] = None
    any_technical_signoff_completed: Optional[bool] = None
    project_evidence_does_not_approve_gate: Optional[Literal[True]] = None
    record_evidence_project_scope_only: Optional[Literal[True]] = None
    record_evidence_control_use_enabled: Optional[Literal[False]] = None
    configuration_baseline_draft_only: Optional[Literal[True]] = None
    configuration_baseline_automatic_extraction: Optional[Literal[False]] = None
    configuration_baseline_technical_release: Optional[Literal[False]] = None
    configuration_baseline_control_use_enabled: Optional[Literal[False]] = None
    configuration_baseline_technical_review_available: Optional[Literal[True]] = None
    configuration_baseline_review_is_control_signoff: Optional[Literal[False]] = None
    configuration_baseline_review_identity_verified: Optional[Literal[False]] = None
    configuration_baseline_controlled_artifacts_version_bound: Optional[Literal[True]] = None
    configuration_baseline_artifacts_complete_signoff: Optional[Literal[False]] = None
    configuration_baseline_change_assessment_manual: Optional[Literal[True]] = None
    configuration_baseline_change_assessment_is_signoff: Optional[Literal[False]] = None
    configuration_baseline_change_assessment_auto_diff: Optional[Literal[False]] = None
    configuration_baseline_signoff_support_manual: Optional[Literal[True]] = None
    configuration_baseline_signoff_support_completes_signoff: Optional[Literal[False]] = None
    configuration_baseline_signoff_support_approves_gate: Optional[Literal[False]] = None
    configuration_baseline_signoff_support_identity_verified: Optional[Literal[False]] = None
    signoff_capability_coverage_manual: Optional[Literal[True]] = None
    signoff_capability_coverage_completes_signoff: Optional[Literal[False]] = None
    signoff_capability_coverage_approves_gate: Optional[Literal[False]] = None
    signoff_capability_coverage_external_outreach: Optional[Literal[False]] = None
    work_plan_manual_only: Optional[Literal[True]] = None
    work_plan_creates_external_tasks: Optional[Literal[False]] = None
    work_item_completion_approves_gate: Optional[Literal[False]] = None
    work_item_completion_completes_signoff: Optional[Literal[False]] = None
    nonconformity_manual_only: Optional[Literal[True]] = None
    nonconformity_closure_approves_gate: Optional[Literal[False]] = None
    nonconformity_closure_completes_signoff: Optional[Literal[False]] = None
    nonconformity_closure_closes_risk: Optional[Literal[False]] = None
    test_execution_manual_only: Optional[Literal[True]] = None
    test_result_creates_nonconformity: Optional[Literal[False]] = None
    test_result_approves_gate: Optional[Literal[False]] = None
    test_result_completes_signoff: Optional[Literal[False]] = None
    test_execution_external_write: Optional[Literal[False]] = None
    project_checklist_version_locked: Optional[Literal[True]] = None
    project_checklist_execution_enabled: Optional[Literal[True]] = None
    project_checklist_execution_manual_only: Optional[Literal[True]] = None
    project_checklist_execution_completion_approves_gate: Optional[Literal[False]] = None
    project_checklist_creates_risk: Optional[Literal[False]] = None
    project_checklist_creates_nonconformity: Optional[Literal[False]] = None
    project_checklist_completes_signoff: Optional[Literal[False]] = None
    project_checklist_approves_gate: Optional[Literal[False]] = None


class CertificationProjectListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[CertificationProjectResponse]
    total: int
    limit: int
    offset: int
    summary: CertificationProjectListSummaryResponse
    generated_at: str
    boundary: CertificationProjectBoundaryResponse


class CertificationProjectSourceReviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str
    review_version: int
    candidate_snapshot_hash: str
    evidence_scope: str


class CertificationProjectDetailResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: CertificationProjectResponse
    gates: list[CertificationProjectGateResponse]
    technical_signoffs: list[CertificationProjectSignoffResponse]
    signoff_capability_coverage_summary: CertificationProjectSignoffCapabilityCoverageSummaryResponse
    open_risks: list[CertificationProjectRiskResponse]
    closed_risks: list[CertificationProjectRiskResponse]
    work_items: list[CertificationProjectWorkItemResponse]
    work_plan_summary: CertificationProjectWorkPlanSummaryResponse
    nonconformities: list[CertificationProjectNonconformityResponse]
    nonconformity_summary: CertificationProjectNonconformitySummaryResponse
    test_plans: list[CertificationProjectTestPlanResponse]
    test_execution_summary: CertificationProjectTestExecutionSummaryResponse
    project_evidence: list[CertificationProjectEvidenceRefResponse]
    structured_record_evidence: list[CertificationProjectRecordEvidenceResponse]
    structured_record_evidence_summary: CertificationProjectRecordEvidenceSummaryResponse
    configuration_baselines: list[CertificationProjectConfigurationBaselineResponse]
    configuration_baseline_summary: CertificationProjectConfigurationBaselineSummaryResponse
    project_checklists: list[CertificationProjectChecklistResponse] = Field(max_length=50)
    project_checklist_summary: CertificationProjectChecklistSummaryResponse
    source_review: CertificationProjectSourceReviewResponse
    boundary: CertificationProjectBoundaryResponse


class OverviewKpiResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    value: int
    trend: Optional[float] = None
    period: Literal["current"]
    definition: str
    filters: dict[str, str]
    generated_at: str
    coverage_status: Literal["available", "partial"]


class OverviewConnectorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connector_id: str
    label: str
    status: Literal["healthy", "degraded", "unavailable"]
    coverage_status: Literal["available", "partial", "missing"]
    item_count: int
    latest_item_at: Optional[str] = None
    checked_at: str


class OverviewChangeSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    event_key: str
    target_id: str
    old_snapshot_id: str
    new_snapshot_id: str
    change_type: str
    severity: str
    summary: str
    status: str
    simulation: bool
    notified: bool
    created_at: str
    target_name: str
    canonical_url: HttpsUrl
    source_name: str


class CertificationReadinessCountsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_groups: int
    high_signal_groups: int
    high_signal_specific_document_groups: int
    high_signal_message_only_groups: int
    review_records: int
    ready_review_records: int
    projects: int
    active_projects: int
    project_scope_evidence_links: int
    total_gates: int
    approved_gates: int
    total_signoffs: int
    signed_signoffs: int
    open_risks: int
    work_items: int
    blocked_work_items: int
    completed_work_items: int
    nonconformities: int
    open_nonconformities: int
    closed_nonconformities: int
    test_plans: int
    open_test_plans: int
    active_test_runs: int
    failed_or_partial_test_runs: int
    configuration_baselines: int
    ready_configuration_baselines: int
    configuration_reviews: int
    accepted_configuration_reviews: int
    capability_coverage_assessments: int
    capability_gap_assessments: int
    structured_sources: int
    api_verified_structured_sources: int
    active_monitor_targets: int
    real_change_events: int
    reviewed_real_changes: int
    notification_outboxes: int
    approved_notification_outboxes: int
    dispatch_receipts: int
    external_dispatch_writes: int


class CertificationReadinessStageMetricResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(pattern=r"^[a-z][a-z0-9_]{1,63}$")
    label: str = Field(min_length=2, max_length=40)
    value: int = Field(ge=0)


class CertificationReadinessStageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: Literal[
        "candidate_intake",
        "project_execution",
        "configuration_and_signoff",
        "regulatory_monitoring",
        "notification_control",
    ]
    label: str = Field(min_length=2, max_length=60)
    status: Literal[
        "blocked",
        "waiting",
        "in_progress",
        "operational",
        "evidence_present",
    ]
    summary: str = Field(min_length=4, max_length=300)
    route: str = Field(pattern=r"^/compliance-watch(?:/|$)")
    metrics: list[CertificationReadinessStageMetricResponse] = Field(max_length=9)
    blockers: list[PromotionGateReasonResponse] = Field(max_length=6)


class CertificationReadinessNextActionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: Literal[
        "refresh_candidate_intake",
        "select_pilot_candidate",
        "complete_pilot_review",
        "recheck_project_establishment",
        "link_project_evidence",
        "progress_nonconformity_control",
        "review_failed_test_run_followup",
        "assign_technical_signoffs",
        "progress_gate_review",
        "review_project_control",
    ]
    label: str
    description: str
    route: str = Field(pattern=r"^/compliance-watch(?:/|$)")


class CertificationReadinessBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upstream_write: Literal[False]
    external_write: Literal[False]
    automatic_business_state_change: Literal[False]


class CertificationReadinessResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal[
        "unavailable",
        "candidate_only",
        "review_in_progress",
        "review_ready_recorded",
        "project_control_active",
    ]
    intake_status: str
    upstream_health: str
    counts: CertificationReadinessCountsResponse
    stages: list[CertificationReadinessStageResponse] = Field(min_length=5, max_length=5)
    blockers: list[PromotionGateReasonResponse]
    next_action: CertificationReadinessNextActionResponse
    generated_at: str
    boundary: CertificationReadinessBoundaryResponse


class OverviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    generated_at: str
    coverage_status: Literal["available", "partial"]
    upstream_unhealthy: bool
    kpis: list[OverviewKpiResponse]
    failed_fetches: int
    connectors: list[OverviewConnectorResponse]
    recent_changes: list[OverviewChangeSummaryResponse]
    certification_readiness: CertificationReadinessResponse


class WeeklyDigestWindowResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    week_start: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    week_end: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    start_at: str
    end_at_exclusive: str


class WeeklyDigestBlockerResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: Literal[
        "controlled_simulation",
        "event_review_required",
        "event_excluded_by_review",
    ]
    label: str


class WeeklyDigestCandidateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(pattern=r"^cwevent_[0-9a-f]{20}$")
    severity: str
    summary: str
    status: str
    simulation: bool
    created_at: str
    source_name: str
    target_name: str
    source_url: HttpsUrl
    notification_id: Optional[str] = Field(
        default=None, pattern=r"^cwnotify_[0-9a-f]{20}$"
    )
    notification_status: Optional[str] = None
    notification_review_count: int = Field(ge=0)
    eligible_for_digest: bool
    eligibility_blockers: list[WeeklyDigestBlockerResponse]


class WeeklyDigestSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    change_events: int = Field(ge=0)
    eligible_change_events: int = Field(ge=0)
    excluded_change_events: int = Field(ge=0)
    notifications: int = Field(ge=0)
    notifications_reviewed: int = Field(ge=0)
    notifications_approved: int = Field(ge=0)
    notifications_rejected: int = Field(ge=0)


class WeeklyDigestMonitoringResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active_sources: int = Field(ge=0)
    active_targets: int = Field(ge=0)
    connector_count: int = Field(ge=0)
    connector_coverage: Literal["available", "partial"]
    latest_connector_check_at: Optional[str] = None


class WeeklyDigestRunSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int = Field(ge=0)
    success: int = Field(ge=0)
    partial: int = Field(ge=0)
    failed: int = Field(ge=0)
    blocked: int = Field(ge=0)
    external_write_detected: int = Field(ge=0)


class WeeklyDigestBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upstream_write: Literal[False]
    external_write: Literal[False]
    dispatch_available: Literal[False]
    automatic_ranking: Literal[False]
    persisted: Literal[False]


class WeeklyDigestResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schema_version: Literal["compliance-watch-weekly-digest/v1"] = Field(
        alias="schema"
    )
    status: Literal[
        "empty",
        "no_eligible_changes",
        "ready_with_exclusions",
        "ready",
    ]
    generated_at: str
    window: WeeklyDigestWindowResponse
    summary: WeeklyDigestSummaryResponse
    monitoring: WeeklyDigestMonitoringResponse
    runs: WeeklyDigestRunSummaryResponse
    items: list[WeeklyDigestCandidateResponse]
    candidate_pool_truncated: bool
    boundary: WeeklyDigestBoundaryResponse
    boundary_notice: str


class WeeklyDigestOperationalSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    monitoring: WeeklyDigestMonitoringResponse
    runs: WeeklyDigestRunSummaryResponse


class WeeklyDigestPreviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schema_version: Literal["compliance-watch-weekly-digest-preview/v1"] = Field(
        alias="schema"
    )
    title: str
    window: WeeklyDigestWindowResponse
    items: list[WeeklyDigestCandidateResponse] = Field(min_length=1, max_length=5)
    operational_summary: WeeklyDigestOperationalSummaryResponse
    boundary_notice: str
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    generated_at: str
    selected_count: int = Field(ge=1, le=5)
    boundary: WeeklyDigestBoundaryResponse


class WeeklyMonitoringTargetScopeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_id: str = Field(max_length=160)
    source_id: str = Field(max_length=160)
    target_version: int = Field(ge=1)
    target_updated_at: str
    source_updated_at: str


class WeeklyMonitoringScopeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active_source_count: int = Field(ge=0)
    active_target_count: int = Field(ge=0)
    source_ids: list[str]
    targets: list[WeeklyMonitoringTargetScopeResponse]


class WeeklyMonitoringLatestRunResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(pattern=r"^cwrun_[0-9a-f]{20}$")
    started_at: str
    completed_at: str
    status: str = Field(max_length=40)
    targets_planned: int = Field(ge=0)
    targets_checked: int = Field(ge=0)
    fetch_success: int = Field(ge=0)
    fetch_failed: int = Field(ge=0)
    external_writes: int = Field(ge=0)
    fetched_target_ids: list[str]
    successful_target_ids: list[str]
    failed_target_ids: list[str]
    scope_unchanged_since_run: bool
    full_scope_coverage: bool


class WeeklyMonitoringChangeSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    change_events: int = Field(ge=0)
    eligible_change_events: int = Field(ge=0)
    change_facts_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class WeeklyMonitoringEligibilityBlockerResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: Literal[
        "monitoring_scope_empty",
        "real_monitor_run_missing",
        "latest_run_incomplete",
        "change_events_present",
        "eligible_changes_present",
        "external_write_detected",
    ]
    label: str


class WeeklyMonitoringEligibilityResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    no_change_allowed: bool
    blockers: list[WeeklyMonitoringEligibilityBlockerResponse]


class WeeklyMonitoringCoverageSnapshotResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schema_version: Literal[
        "compliance-watch-weekly-monitoring-coverage-snapshot/v1"
    ] = Field(alias="schema")
    window: WeeklyDigestWindowResponse
    scope: WeeklyMonitoringScopeResponse
    latest_real_run: Optional[WeeklyMonitoringLatestRunResponse] = None
    changes: WeeklyMonitoringChangeSummaryResponse
    external_write_runs: int = Field(ge=0)
    eligibility: WeeklyMonitoringEligibilityResponse


class WeeklyMonitoringReviewSnapshotResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_id: str = Field(pattern=r"^cwweekreview_[0-9a-f]{20}$")
    week_start: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    outcome: Literal["no_change_reviewed", "followup_required"]
    review_summary: str
    coverage_gap: str
    next_action: str
    coverage_snapshot_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    created_at: str
    snapshot_status: Literal["current", "stale"]


class WeeklyMonitoringReviewCurrentResponse(WeeklyMonitoringReviewSnapshotResponse):
    model_config = ConfigDict(extra="forbid")

    reviewer: str
    reason: str
    current_version_id: str = Field(pattern=r"^cwweekreviewv_[0-9a-f]{20}$")
    current_version: int = Field(ge=1)
    updated_at: str


class WeeklyMonitoringReviewVersionResponse(WeeklyMonitoringReviewSnapshotResponse):
    model_config = ConfigDict(extra="forbid")

    version_id: str = Field(pattern=r"^cwweekreviewv_[0-9a-f]{20}$")
    version_no: int = Field(ge=1)
    changed_by: str
    reason: str


class WeeklyMonitoringReviewBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    automatic_no_change: Literal[False]
    regulatory_applicability_confirmed: Literal[False]
    dispatch_available: Literal[False]
    actor_label_is_authentication: Literal[False]
    persisted: Literal[True]
    upstream_write: Literal[False]
    external_write: Literal[False]


class WeeklyMonitoringReviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schema_version: Literal["compliance-watch-weekly-monitoring-review/v1"] = Field(
        alias="schema"
    )
    generated_at: str
    coverage_snapshot_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    coverage_snapshot: WeeklyMonitoringCoverageSnapshotResponse
    review: Optional[WeeklyMonitoringReviewCurrentResponse] = None
    versions: list[WeeklyMonitoringReviewVersionResponse] = Field(max_length=50)
    boundary: WeeklyMonitoringReviewBoundaryResponse


class SystemRunListItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(pattern=r"^cwrun_[0-9a-f]{20}$")
    mode: str = Field(max_length=80)
    started_at: str
    completed_at: Optional[str] = None
    status: str = Field(max_length=40)
    duration_ms: Optional[int] = Field(default=None, ge=0)
    error_count: int = Field(ge=0)
    external_writes: int = Field(ge=0)
    upstream_write: bool
    receipt: dict[str, Any]


class SystemRunListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[SystemRunListItemResponse]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=200)


class SystemRunErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage: str = Field(max_length=80)
    error_code: str = Field(max_length=240)
    connector_id: Optional[str] = Field(default=None, max_length=160)
    target_id: Optional[str] = Field(default=None, max_length=160)


class SystemRunBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upstream_write: bool
    external_writes: int = Field(ge=0)
    external_write_detected: bool


class SystemRunDetailResponse(SystemRunListItemResponse):
    metrics: dict[str, int]
    errors: list[SystemRunErrorResponse]
    artifacts: dict[str, str]
    boundary: SystemRunBoundaryResponse
    boundary_notice: str


class BackupRetentionPolicyUpsert(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["draft", "manual_ready"]
    retain_all_days: int = Field(ge=1, le=365)
    weekly_retention_weeks: int = Field(ge=0, le=260)
    monthly_retention_months: int = Field(ge=0, le=120)
    minimum_complete_backups: int = Field(ge=2, le=100)
    expected_version: Optional[int] = Field(default=None, ge=1)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_recovery_floor_reviewed: bool = False
    acknowledge_manual_execution_only: bool = False

    @model_validator(mode="after")
    def validate_manual_ready_gate(self):
        if self.status == "manual_ready" and not (
            self.confirm_recovery_floor_reviewed
            and self.acknowledge_manual_execution_only
        ):
            raise ValueError("人工可执行策略需要同时确认恢复基线和手工执行边界")
        return self


class BackupRetentionPolicyResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: Literal["backup_retention"]
    status: Literal["draft", "manual_ready"]
    retain_all_days: int = Field(ge=1, le=365)
    weekly_retention_weeks: int = Field(ge=0, le=260)
    monthly_retention_months: int = Field(ge=0, le=120)
    minimum_complete_backups: int = Field(ge=2, le=100)
    reviewer: str
    reason: str
    current_version: int = Field(ge=1)
    created_at: str
    updated_at: str


class BackupRetentionPolicyVersionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: str = Field(pattern=r"^cwretentionv_[0-9a-f]{20}$")
    policy_id: Literal["backup_retention"]
    version_no: int = Field(ge=1)
    status: Literal["draft", "manual_ready"]
    retain_all_days: int = Field(ge=1, le=365)
    weekly_retention_weeks: int = Field(ge=0, le=260)
    monthly_retention_months: int = Field(ge=0, le=120)
    minimum_complete_backups: int = Field(ge=2, le=100)
    changed_by: str
    reason: str
    created_at: str


class BackupRetentionPlanPolicyResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["draft", "manual_ready"]
    retain_all_days: int = Field(ge=1, le=365)
    weekly_retention_weeks: int = Field(ge=0, le=260)
    monthly_retention_months: int = Field(ge=0, le=120)
    minimum_complete_backups: int = Field(ge=2, le=100)
    current_version: int = Field(ge=1)


class BackupRetentionPlanItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    backup_id: str = Field(pattern=r"^cwbackup_[0-9a-f]{20}$")
    created_at: str
    backup_kind: Literal["manual", "pre_restore", "other", "unknown"]
    completeness: str
    total_bytes: int = Field(ge=0)
    database_schema_version: int = Field(ge=0)
    inventory_state: Literal["valid", "invalid"]
    error_code: str
    action: Literal["protect", "retain", "delete"]
    action_reason: str


class BackupRetentionPlanSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    backup_count: int = Field(ge=0)
    total_bytes: int = Field(ge=0)
    protected_count: int = Field(ge=0)
    retained_count: int = Field(ge=0)
    delete_candidate_count: int = Field(ge=0)
    delete_candidate_bytes: int = Field(ge=0)
    invalid_count: int = Field(ge=0)
    unmanaged_entry_count: int = Field(ge=0)


class BackupRetentionBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    automatic_prune: Literal[False]
    web_delete_enabled: Literal[False]
    pre_restore_backups_protected: Optional[Literal[True]] = None
    incomplete_backups_protected: Optional[Literal[True]] = None
    actor_label_is_authentication: Optional[Literal[False]] = None
    cli_confirmation_required: Optional[Literal[True]] = None
    upstream_write: Literal[False]
    external_write: Literal[False]


class BackupRetentionPlanResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["blocked", "draft", "ready"]
    generated_at: str
    plan_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    policy: Optional[BackupRetentionPlanPolicyResponse] = None
    summary: BackupRetentionPlanSummaryResponse
    items: list[BackupRetentionPlanItemResponse]
    boundary: BackupRetentionBoundaryResponse


class BackupRetentionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_configured: bool
    policy: Optional[BackupRetentionPolicyResponse] = None
    versions: list[BackupRetentionPolicyVersionResponse]
    plan: BackupRetentionPlanResponse
    boundary: BackupRetentionBoundaryResponse


class MonitorTargetResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_id: str
    source_id: str
    name: str
    url: str
    canonical_url: str
    monitoring_intent: str
    topics: list[str] = Field(default_factory=list)
    standards: list[str] = Field(default_factory=list)
    products: list[str] = Field(default_factory=list)
    markets: list[str] = Field(default_factory=list)
    change_types: list[str] = Field(default_factory=list)
    exclusions: list[str] = Field(default_factory=list)
    frequency: str
    fetch_strategy: str
    timeout_seconds: int
    retry_count: int
    status: str
    current_version: int
    created_at: str
    updated_at: str
    source_name: Optional[str] = None
    official_domain: Optional[str] = None
    official_status: Optional[str] = None
    source_status: Optional[str] = None
    last_good: Optional[dict[str, Any]] = None
    recent_runs: list[dict[str, Any]] = Field(default_factory=list)


class SourceEntityResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    candidate_id: Optional[str] = None
    name: str
    short_name: str
    source_type: str
    country: str
    official_domain: str
    official_status: str
    professional_domain: str
    owner: str
    status: str
    created_at: str
    updated_at: str
    current_version: int = 0
    target_count: int = 0
    active_targets: int = 0
    last_fetch_at: Optional[str] = None
    targets: list[MonitorTargetResponse] = Field(default_factory=list)


class SourceEntityListResponse(BaseModel):
    items: list[SourceEntityResponse]
    total: int
    generated_at: str


class MonitorTargetListResponse(BaseModel):
    items: list[MonitorTargetResponse]
    total: int


class ConfigurationVersionResponse(BaseModel):
    version_id: str
    version_no: int
    payload: dict[str, Any]
    changed_by: str
    reason: str
    created_at: str


class ConfigurationVersionListResponse(BaseModel):
    items: list[ConfigurationVersionResponse]
    total: int


class ChecklistAssetResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: str = Field(pattern=r"^cwcheckasset_[0-9a-f]{20}$")
    title: str = Field(min_length=1, max_length=160)
    stage: str = Field(min_length=1, max_length=80)
    asset_type: Literal["historical_original"]
    availability: Literal["ready", "metadata_only", "needs_review", "unavailable"]
    availability_reason: str = Field(min_length=1, max_length=300)
    row_browsing_available: bool
    expected_item_count: Optional[int] = Field(default=None, ge=1, le=100)
    field_names: list[str] = Field(max_length=7)
    source_url: Optional[HttpsUrl] = None
    source_checked_at: Optional[str] = None
    source_modified_at: Optional[str] = None
    relationship_note: str = Field(min_length=1, max_length=300)
    template_status: Literal["not_promoted"]


class ChecklistAssetCatalogSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    row_browsable: int = Field(ge=0, le=4)
    metadata_only: int = Field(ge=0, le=4)
    needs_review: int = Field(ge=0, le=4)
    unavailable: int = Field(ge=0, le=4)


class ChecklistAssetCatalogBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fixed_allowlist_only: Literal[True]
    live_rows_included: Literal[False]
    historical_originals_only: Literal[True]
    automatic_template_promotion: Literal[False]
    project_execution_enabled: Literal[False]
    upstream_write: Literal[False]
    external_write: Literal[False]
    business_values_persisted: Literal[False]


class ChecklistAssetCatalogResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ChecklistAssetResponse] = Field(min_length=4, max_length=4)
    total: Literal[4]
    summary: ChecklistAssetCatalogSummaryResponse
    generated_at: str
    boundary: ChecklistAssetCatalogBoundaryResponse


class ChecklistAssetRowResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str = Field(pattern=r"^cwcheckitem_[0-9a-f]{20}$")
    position: int = Field(ge=1, le=100)
    domain: str = Field(max_length=500)
    module: str = Field(max_length=500)
    owner: str = Field(max_length=500)
    preparation_item: str = Field(max_length=500)
    completion_detail: str = Field(max_length=500)
    completion_status: str = Field(max_length=500)
    attachment_or_link: str = Field(max_length=500)


ChecklistWarning = Literal[
    "row_browsing_unavailable",
    "item_count_changed",
    "status_values_unfilled",
]


class ChecklistAssetDetailSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_items: int = Field(ge=0, le=100)
    expected_item_count: Optional[int] = Field(default=None, ge=1, le=100)
    item_count_matches_expected: bool
    filled_status_count: int = Field(ge=0, le=100)
    blank_status_count: int = Field(ge=0, le=100)
    domains: list[str] = Field(max_length=50)
    modules: list[str] = Field(max_length=50)
    status_values: list[str] = Field(max_length=50)
    warnings: list[ChecklistWarning] = Field(max_length=3)


class ChecklistAssetReadReceiptResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success", "not_read"]
    row_count: int = Field(ge=0, le=100)
    field_count: int = Field(ge=0, le=7)
    hidden_value_count: int = Field(ge=0)
    truncated_value_count: int = Field(ge=0)
    read_at: str
    has_more: Literal[False]
    content_fingerprint: Optional[str] = Field(
        default=None,
        pattern=r"^[0-9a-f]{64}$",
    )


class ChecklistAssetDetailBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fixed_allowlist_only: Literal[True]
    live_read_only: Literal[True]
    max_rows: Literal[100]
    historical_original: Literal[True]
    automatic_template_promotion: Literal[False]
    project_execution_enabled: Literal[False]
    source_tokens_exposed: Literal[False]
    raw_cells_exposed: Literal[False]
    upstream_write: Literal[False]
    external_write: Literal[False]
    business_values_persisted: Literal[False]


class ChecklistAssetDetailResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset: ChecklistAssetResponse
    rows: list[ChecklistAssetRowResponse] = Field(max_length=100)
    summary: ChecklistAssetDetailSummaryResponse
    receipt: ChecklistAssetReadReceiptResponse
    boundary: ChecklistAssetDetailBoundaryResponse


class ChecklistTemplateDraftCreateAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_content_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    selected_item_ids: list[
        Annotated[str, Field(pattern=r"^cwcheckitem_[0-9a-f]{20}$")]
    ] = Field(min_length=1, max_length=100)
    title: str = Field(min_length=4, max_length=160)
    purpose: str = Field(min_length=8, max_length=1200)
    intended_stage: str = Field(min_length=2, max_length=80)
    scope_note: str = Field(min_length=8, max_length=1200)
    maintainer_role: str = Field(min_length=2, max_length=160)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_selected_items_reviewed: Literal[True]
    acknowledge_draft_only: Literal[True]

    @field_validator("selected_item_ids")
    @classmethod
    def validate_selected_item_ids(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("选择的检查项不能重复")
        return values


class ChecklistTemplateReviewAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft_version_id: str = Field(pattern=r"^cwcheckdraftv_[0-9a-f]{20}$")
    draft_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    decision: Literal["approved", "changes_requested"]
    reviewer: str = Field(min_length=2, max_length=120)
    reviewer_role: str = Field(min_length=2, max_length=160)
    reason: str = Field(min_length=8, max_length=1000)
    confirm_content_and_scope_reviewed: Literal[True]
    acknowledge_publication_boundary: Literal[True]


class ChecklistTemplateRevisionDraftCreateAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_template_version_id: str = Field(pattern=r"^cwchecktplv_[0-9a-f]{20}$")
    approved_suggestion_ids: list[
        Annotated[str, Field(pattern=r"^cwcheckretro_[0-9a-f]{20}$")]
    ] = Field(min_length=1, max_length=20)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_approved_suggestions_and_result_reviewed: Literal[True]
    acknowledge_existing_project_copies_unchanged: Literal[True]

    @field_validator("approved_suggestion_ids")
    @classmethod
    def validate_suggestion_ids(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("复盘建议不能重复选择")
        return values


class ChecklistTemplateDraftSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft_id: str = Field(pattern=r"^cwcheckdraft_[0-9a-f]{20}$")
    source_asset_id: str = Field(pattern=r"^cwcheckasset_[0-9a-f]{20}$")
    source_asset_title: str = Field(min_length=1, max_length=160)
    draft_kind: Literal["source_selection", "retrospective_revision"]
    revision_of_template_id: Optional[str] = Field(
        default=None,
        pattern=r"^cwchecktpl_[0-9a-f]{20}$",
    )
    base_template_version_id: Optional[str] = Field(
        default=None,
        pattern=r"^cwchecktplv_[0-9a-f]{20}$",
    )
    base_template_version_no: Optional[int] = Field(default=None, ge=1)
    base_template_content_hash: Optional[str] = Field(
        default=None,
        pattern=r"^[0-9a-f]{64}$",
    )
    applied_suggestion_count: int = Field(ge=0, le=20)
    title: str = Field(min_length=4, max_length=160)
    purpose: str = Field(min_length=8, max_length=1200)
    intended_stage: str = Field(min_length=2, max_length=80)
    scope_note: str = Field(min_length=8, max_length=1200)
    maintainer_role: str = Field(min_length=2, max_length=160)
    item_count: int = Field(ge=1, le=100)
    status: Literal["draft"]
    created_by: str = Field(min_length=2, max_length=120)
    current_version: Literal[1]
    review_status: Literal["unreviewed", "approved", "changes_requested"]
    published_template_id: Optional[str] = Field(
        default=None,
        pattern=r"^cwchecktpl_[0-9a-f]{20}$",
    )
    created_at: str
    updated_at: str


class ChecklistTemplateDraftItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_item_id: str = Field(pattern=r"^cwcheckitem_[0-9a-f]{20}$")
    source_position: int = Field(ge=1, le=100)
    domain: str = Field(max_length=500)
    module: str = Field(max_length=500)
    check_item: str = Field(max_length=500)
    origin_kind: Optional[
        Literal["retrospective_update", "retrospective_add"]
    ] = None
    origin_suggestion_id: Optional[str] = Field(
        default=None,
        pattern=r"^cwcheckretro_[0-9a-f]{20}$",
    )


class ChecklistTemplateDraftBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    local_private_draft: Literal[True]
    source_original_modified: Literal[False]
    historical_owner_copied: Literal[False]
    historical_execution_state_copied: Literal[False]
    attachment_copied: Literal[False]
    review_recorded: bool
    published: bool
    approved: bool
    template_version_fixed: bool
    retrospective_revision: bool
    automatic_template_change: Literal[False]
    existing_project_copies_unchanged: Literal[True]
    project_copy_created: Literal[False]
    execution_enabled: Literal[False]
    upstream_write: Literal[False]
    external_write: Literal[False]


class ChecklistTemplateDraftCollectionBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    local_private_drafts: Literal[True]
    source_original_modified: Literal[False]
    historical_owner_copied: Literal[False]
    historical_execution_state_copied: Literal[False]
    attachment_copied: Literal[False]
    project_copy_created: Literal[False]
    execution_enabled: Literal[False]
    upstream_write: Literal[False]
    external_write: Literal[False]


class ChecklistTemplateDraftReviewStateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft_version_id: str = Field(pattern=r"^cwcheckdraftv_[0-9a-f]{20}$")
    draft_version_no: Literal[1]
    draft_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class ChecklistTemplateReviewDecisionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_id: str = Field(pattern=r"^cwcheckreview_[0-9a-f]{20}$")
    draft_id: str = Field(pattern=r"^cwcheckdraft_[0-9a-f]{20}$")
    draft_version_id: str = Field(pattern=r"^cwcheckdraftv_[0-9a-f]{20}$")
    draft_version_no: Literal[1]
    decision: Literal["approved", "changes_requested"]
    reviewer: str = Field(min_length=2, max_length=120)
    reviewer_role: str = Field(min_length=2, max_length=160)
    reason: str = Field(min_length=8, max_length=1000)
    published_template_id: Optional[str] = Field(
        default=None,
        pattern=r"^cwchecktpl_[0-9a-f]{20}$",
    )
    created_at: str


class ChecklistTemplateSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template_id: str = Field(pattern=r"^cwchecktpl_[0-9a-f]{20}$")
    template_version_id: str = Field(pattern=r"^cwchecktplv_[0-9a-f]{20}$")
    version_no: int = Field(ge=1)
    origin_draft_id: str = Field(pattern=r"^cwcheckdraft_[0-9a-f]{20}$")
    review_id: str = Field(pattern=r"^cwcheckreview_[0-9a-f]{20}$")
    source_asset_id: str = Field(pattern=r"^cwcheckasset_[0-9a-f]{20}$")
    source_asset_title: str = Field(min_length=1, max_length=160)
    title: str = Field(min_length=4, max_length=160)
    purpose: str = Field(min_length=8, max_length=1200)
    intended_stage: str = Field(min_length=2, max_length=80)
    scope_note: str = Field(min_length=8, max_length=1200)
    maintainer_role: str = Field(min_length=2, max_length=160)
    item_count: int = Field(ge=1, le=100)
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: Literal["published"]
    published_by: str = Field(min_length=2, max_length=120)
    publisher_role: str = Field(min_length=2, max_length=160)
    publication_reason: str = Field(min_length=8, max_length=1000)
    published_at: str


class ChecklistTemplateBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    local_private_template: Literal[True]
    published_version_fixed: Literal[True]
    source_original_modified: Literal[False]
    project_copy_created: Literal[False]
    execution_enabled: Literal[False]
    technical_signoff_completed: Literal[False]
    gate_approved: Literal[False]
    upstream_write: Literal[False]
    external_write: Literal[False]


class ChecklistTemplateDraftDetailResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft: ChecklistTemplateDraftSummaryResponse
    items: list[ChecklistTemplateDraftItemResponse] = Field(
        min_length=1,
        max_length=100,
    )
    applied_suggestion_ids: list[
        Annotated[str, Field(pattern=r"^cwcheckretro_[0-9a-f]{20}$")]
    ] = Field(max_length=20)
    review_state: ChecklistTemplateDraftReviewStateResponse
    review: Optional[ChecklistTemplateReviewDecisionResponse] = None
    publication: Optional[ChecklistTemplateSummaryResponse] = None
    boundary: ChecklistTemplateDraftBoundaryResponse


class ChecklistTemplateDraftListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ChecklistTemplateDraftSummaryResponse] = Field(max_length=100)
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
    boundary: ChecklistTemplateDraftCollectionBoundaryResponse


class ChecklistTemplateListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ChecklistTemplateSummaryResponse] = Field(max_length=100)
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
    boundary: ChecklistTemplateBoundaryResponse


class ChecklistTemplateDetailResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template: ChecklistTemplateSummaryResponse
    items: list[ChecklistTemplateDraftItemResponse] = Field(
        min_length=1,
        max_length=100,
    )
    review: ChecklistTemplateReviewDecisionResponse
    boundary: ChecklistTemplateBoundaryResponse


class StructuredSourceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    source_key: str
    display_name: str
    source_archetype: StructuredSourceArchetype
    source_kind: Literal["bitable", "sheet", "wiki"]
    source_url: HttpsUrl
    access_mode: Literal["read_only"]
    privacy_level: Literal["private", "restricted"]
    health_status: Literal["healthy", "partial", "degraded", "unavailable"]
    coverage_status: Literal["metadata_only", "schema_verified", "records_sampled"]
    field_snapshot_status: Literal["screen_observed", "api_verified", "unavailable"]
    current_version: int
    current_version_ref: str = Field(pattern=r"^cwstructv_[0-9a-f]{20}$")
    latest_observed_at: str
    latest_source_modified_at: str
    created_at: str
    updated_at: str
    source_revision: str
    schema_version: str
    mapping_version: str
    coverage_summary: str
    normalized_fields: list[str]
    target_object_types: list[str]
    blocked_confirmations: list[str]
    observed_field_count: int
    confirmed_mapping_count: int
    semantic_mapping_status: Literal["not_started", "draft", "confirmed", "stale"]
    semantic_mapping_count: int


class StructuredSourceSummaryResponse(BaseModel):
    healthy: int
    attention: int
    api_verified: int
    metadata_only: int
    mapping_versions: int
    archetypes: dict[str, int]


class StructuredSourceListResponse(BaseModel):
    items: list[StructuredSourceResponse]
    total: int
    limit: int
    offset: int
    summary: StructuredSourceSummaryResponse
    generated_at: str


class StructuredSourceVersionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: str
    source_id: str
    version_no: int
    source_revision: str
    schema_version: str
    mapping_version: str
    source_locator: dict[str, str]
    coverage_summary: str
    normalized_fields: list[str]
    original_field_map: dict[str, list[str]]
    target_object_types: list[str]
    blocked_confirmations: list[str]
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    observed_at: str
    source_modified_at: str
    health_status: Literal["healthy", "partial", "degraded", "unavailable"]
    coverage_status: Literal["metadata_only", "schema_verified", "records_sampled"]
    field_snapshot_status: Literal["screen_observed", "api_verified", "unavailable"]
    created_at: str
    observed_field_count: int
    confirmed_mapping_count: int


class StructuredSourceObservedFieldResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    position: int
    field_type: str
    multiple: bool


class StructuredSourceSampleShapeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sampled: bool
    sample_rows: int
    non_empty_field_count: int
    truncated: bool
    header_row: int


class StructuredSourceFieldSnapshotResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: str
    source_id: str
    source_version_no: int
    resolved_object_type: Literal["sheet", "bitable"]
    upstream_revision: str
    schema_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    field_schema: list[StructuredSourceObservedFieldResponse]
    sample_shape: StructuredSourceSampleShapeResponse
    cli_version: str
    verified_at: str
    created_at: str
    field_count: int


class StructuredSourceSheetLocatorCandidateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_ref: str = Field(pattern=r"^cwsheetloc_[0-9a-f]{20}$")
    label: str = Field(min_length=1, max_length=160)
    position: int = Field(ge=1, le=100)


class StructuredSourceSheetLocatorBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    live_metadata_read_only: Literal[True]
    business_cells_read: Literal[False]
    sheet_titles_persisted: Literal[False]
    upstream_write: Literal[False]
    external_write: Literal[False]


class StructuredSourceSheetLocatorCandidatesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    source_version_no: int = Field(ge=1)
    selection_context_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    items: list[StructuredSourceSheetLocatorCandidateResponse] = Field(
        min_length=2,
        max_length=100,
    )
    total: int = Field(ge=2, le=100)
    generated_at: str
    boundary: StructuredSourceSheetLocatorBoundaryResponse


class StructuredSourceSheetLocatorSelectionAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_version_no: int = Field(ge=1)
    selection_context_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    candidate_ref: str = Field(pattern=r"^cwsheetloc_[0-9a-f]{20}$")
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_original_workbook_reviewed: Literal[True]
    acknowledge_locator_only: Literal[True]


class StructuredSourceSemanticMappingUpsert(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_version_no: int = Field(ge=1)
    schema_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: Literal["draft", "confirmed"] = "draft"
    field_map: dict[str, list[str]] = Field(default_factory=dict)
    actor: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    expected_version: Optional[int] = Field(default=None, ge=1)
    confirm_semantic_mapping: bool = False
    acknowledge_business_values_unconfirmed: bool = False
    reviewed_previous_source_version_no: Optional[int] = Field(default=None, ge=1)
    reviewed_previous_schema_fingerprint: Optional[str] = Field(
        default=None,
        pattern=r"^[0-9a-f]{64}$",
    )

    @field_validator("field_map")
    @classmethod
    def bounded_field_map(cls, value: dict[str, list[str]]) -> dict[str, list[str]]:
        if len(value) > 100:
            raise ValueError("field_map_must_have_at_most_100_entries")
        for source_field, targets in value.items():
            if (
                source_field != source_field.strip()
                or not 1 <= len(source_field) <= 160
                or len(targets) > 20
            ):
                raise ValueError("field_map_entry_invalid")
            for target in targets:
                if target != target.strip() or not 1 <= len(target) <= 160:
                    raise ValueError("field_map_target_invalid")
        return value


class StructuredSourceSemanticMappingReviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    source_version_no: int
    schema_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: Literal["draft", "confirmed"]
    field_map: dict[str, list[str]]
    reviewer: str
    reason: str
    current_version: int
    created_at: str
    updated_at: str


class StructuredSourceSemanticMappingVersionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: str
    source_id: str
    version_no: int
    source_version_no: int
    schema_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: Literal["draft", "confirmed"]
    field_map: dict[str, list[str]]
    changed_by: str
    reason: str
    created_at: str


class StructuredSourceSemanticMappingGateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["not_started", "draft", "confirmed", "stale"]
    editable: bool
    source_version_no: int
    schema_fingerprint: str
    observed_fields: list[str]
    normalized_fields: list[str]
    blockers: list[str]


class StructuredSourceSemanticMappingBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upstream_write: Literal[False]
    external_write: Literal[False]
    business_values_persisted: Literal[False]
    project_control_evidence_enabled: Literal[False]


class StructuredSourceRecordPreviewAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_version_no: int = Field(ge=1)
    schema_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    semantic_mapping_version: int = Field(ge=1)
    fields: list[str] = Field(min_length=1, max_length=8)
    limit: int = Field(default=10, ge=1, le=20)
    actor: str = Field(
        min_length=2,
        max_length=64,
        pattern=r"^[A-Za-z0-9_.:@-]+$",
    )
    reason: Literal["verify_selected_field_values"]
    confirm_live_read: Literal[True]
    acknowledge_values_ephemeral: Literal[True]

    @field_validator("fields")
    @classmethod
    def bounded_unique_fields(cls, values: list[str]) -> list[str]:
        if len(set(values)) != len(values):
            raise ValueError("preview_fields_must_be_unique")
        for value in values:
            if value != value.strip() or not 1 <= len(value) <= 160:
                raise ValueError("preview_field_invalid")
        return values


class StructuredSourceRecordEvidenceCaptureAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_version_no: int = Field(ge=1)
    schema_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    semantic_mapping_version: int = Field(ge=1)
    fields: list[str] = Field(min_length=1, max_length=8)
    preview_limit: int = Field(default=10, ge=1, le=20)
    record_ref: str = Field(pattern=r"^cwrecord_[0-9a-f]{20}$")
    preview_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence_status: Literal["candidate", "confirmed"] = "candidate"
    actor: str = Field(
        min_length=2,
        max_length=64,
        pattern=r"^[A-Za-z0-9_.:@-]+$",
    )
    reason: Literal[
        "capture_minimum_record_evidence",
        "correct_minimum_record_evidence",
    ]
    confirm_live_read: Literal[True]
    acknowledge_unselected_values_ephemeral: Literal[True]
    confirm_minimal_snapshot_retention: Literal[True]
    acknowledge_not_control_evidence: Literal[True]
    confirm_object_scope: bool = False
    supersedes_snapshot_id: Optional[str] = Field(
        default=None,
        pattern=r"^cwrowsnap_[0-9a-f]{20}$",
    )
    confirm_supersession: bool = False

    @field_validator("fields")
    @classmethod
    def bounded_unique_fields(cls, values: list[str]) -> list[str]:
        if len(set(values)) != len(values):
            raise ValueError("evidence_snapshot_fields_must_be_unique")
        for value in values:
            if value != value.strip() or not 1 <= len(value) <= 160:
                raise ValueError("evidence_snapshot_field_invalid")
        return values

    @model_validator(mode="after")
    def confirmation_contract(self):
        if (self.evidence_status == "confirmed") != self.confirm_object_scope:
            raise ValueError("confirmed_snapshot_requires_object_scope_confirmation")
        if bool(self.supersedes_snapshot_id) != self.confirm_supersession:
            raise ValueError("supersession_requires_snapshot_and_confirmation")
        expected_reason = (
            "correct_minimum_record_evidence"
            if self.supersedes_snapshot_id
            else "capture_minimum_record_evidence"
        )
        if self.reason != expected_reason:
            raise ValueError("record_evidence_reason_must_match_capture_mode")
        return self


class StructuredSourceRecordPreviewGateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ready", "blocked"]
    available: bool
    source_version_no: int
    schema_fingerprint: str
    semantic_mapping_version: int
    available_fields: list[str]
    max_fields: Literal[8]
    max_records: Literal[20]
    blockers: list[str]


class StructuredSourceRecordPreviewBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    live_read_only: Literal[True]
    upstream_write: Literal[False]
    external_write: Literal[False]
    business_values_persisted: Literal[False]
    upstream_record_ids_exposed: Literal[False]
    project_control_evidence_enabled: Literal[False]


class StructuredSourceRecordPreviewCellResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_field: str
    normalized_fields: list[str]
    display_value: str
    value_state: Literal["empty", "present", "truncated", "hidden"]


class StructuredSourceRecordPreviewItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record_ref: str = Field(pattern=r"^cwrecord_[0-9a-f]{20}$")
    preview_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    cells: list[StructuredSourceRecordPreviewCellResponse]


class StructuredSourceRecordEvidenceSnapshotResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: str = Field(pattern=r"^cwrowsnap_[0-9a-f]{20}$")
    source_id: str
    source_version_no: int
    schema_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    semantic_mapping_version: int
    record_ref: str = Field(pattern=r"^cwrecord_[0-9a-f]{20}$")
    evidence_status: Literal["candidate", "confirmed"]
    cells: list[StructuredSourceRecordPreviewCellResponse]
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    supersedes_snapshot_id: Optional[str] = None
    superseded_by_snapshot_id: Optional[str] = None
    is_current: bool
    captured_by: str
    reason: str
    created_at: str


class StructuredSourceRecordPreviewReceiptResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"]
    record_count: int
    field_count: int
    hidden_value_count: int
    truncated_value_count: int
    observed_at: str


class StructuredSourceRecordPreviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    source_version_no: int
    schema_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    semantic_mapping_version: int
    fields: list[str]
    records: list[StructuredSourceRecordPreviewItemResponse]
    has_more: bool
    receipt: StructuredSourceRecordPreviewReceiptResponse
    boundary: StructuredSourceRecordPreviewBoundaryResponse


class StructuredSourceRecordEvidenceChainResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    record_ref: str = Field(pattern=r"^cwrecord_[0-9a-f]{20}$")
    items: list[StructuredSourceRecordEvidenceSnapshotResponse]
    current_snapshot_id: Optional[str] = Field(
        default=None,
        pattern=r"^cwrowsnap_[0-9a-f]{20}$",
    )
    total: int = Field(ge=0)
    truncated: bool


class StructuredSourceRecordEvidenceBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    live_read_only: Literal[True]
    upstream_write: Literal[False]
    external_write: Literal[False]
    minimal_value_persistence_enabled: Literal[True]
    persisted_values_are_bounded_and_redacted: Literal[True]
    upstream_record_ids_exposed: Literal[False]
    complete_rows_persisted: Literal[False]
    audit_contains_business_values: Literal[False]
    project_control_evidence_enabled: Literal[False]
    deletion_available: Literal[False]
    correction_via_supersession: Literal[True]


class StructuredSourceDetailResponse(BaseModel):
    source: StructuredSourceResponse
    versions: list[StructuredSourceVersionResponse]
    field_snapshots: list[StructuredSourceFieldSnapshotResponse]
    semantic_mapping_review: Optional[StructuredSourceSemanticMappingReviewResponse] = None
    semantic_mapping_versions: list[StructuredSourceSemanticMappingVersionResponse]
    semantic_mapping_gate: StructuredSourceSemanticMappingGateResponse
    semantic_mapping_boundary: StructuredSourceSemanticMappingBoundaryResponse
    record_preview_gate: StructuredSourceRecordPreviewGateResponse
    record_preview_boundary: StructuredSourceRecordPreviewBoundaryResponse
    record_evidence_snapshots: list[StructuredSourceRecordEvidenceSnapshotResponse]
    record_evidence_gate: StructuredSourceRecordPreviewGateResponse
    record_evidence_boundary: StructuredSourceRecordEvidenceBoundaryResponse


class NormativeVersionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: str
    document_id: str
    version_label: str
    edition: str
    publication_date: Optional[str] = None
    effective_from: Optional[str] = None
    status: str
    temporal_status: Literal["current", "upcoming", "historical", "withdrawn"]
    legal_effect: str
    source_url: HttpsUrl
    amendment_summary: str
    evidence_status: str
    retrieved_at: str
    created_at: str
    clause_count: int = 0
    interpretation_count: int = 0
    original_asset_count: int = Field(default=0, ge=0)
    available_original_count: int = Field(default=0, ge=0)


class ClauseInterpretationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    interpretation_id: str
    clause_id: str
    version_no: int
    summary: str
    facts: list[str] = Field(default_factory=list)
    judgments: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    evidence_requirements: list[str] = Field(default_factory=list)
    authored_by: str
    review_status: str
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[str] = None
    created_at: str


class NormativeClauseResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    clause_id: str
    version_id: str
    parent_clause_id: Optional[str] = None
    clause_ref: str
    title: str
    source_summary: str
    clause_type: str
    evidence_status: str
    interpretation_status: str
    sort_order: int
    source_url: HttpsUrl
    created_at: str
    interpretation: Optional[ClauseInterpretationResponse] = None


class NormativeEvidenceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    document_id: str
    version_id: Optional[str] = None
    clause_id: Optional[str] = None
    source_type: str
    publisher: str
    title: str
    source_url: HttpsUrl
    observed_at: str
    evidence_status: str
    note: str


class NormativeOriginalAssetResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: str = Field(pattern=r"^cworig_[A-Za-z0-9_]+$")
    document_id: str
    version_id: str
    asset_kind: Literal[
        "official_public_pdf",
        "official_public_page_snapshot",
        "official_platform_copy",
        "licensed_company_copy",
    ]
    title: str
    language: str
    source_url: HttpsUrl
    media_type: Literal["application/pdf", "text/plain; charset=utf-8"]
    availability_status: Literal[
        "not_cached",
        "available",
        "source_review_required",
        "license_required",
        "failed",
    ]
    sha256: str = Field(pattern=r"^(|[0-9a-f]{64})$")
    byte_size: int = Field(ge=0)
    rights_note: str
    failure_reason_code: str
    retrieved_at: Optional[str] = None
    verified_at: str
    content_url: Optional[str] = Field(
        default=None,
        pattern=r"^/api/v1/normative-original-assets/cworig_[A-Za-z0-9_]+/content$",
    )


class NormativeDocumentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    document_type: str
    identifier: str
    title: str
    short_title: str
    jurisdiction: str
    issuing_body: str
    lifecycle_status: str
    evidence_status: str
    applicability_status: str
    current_version_id: Optional[str] = None
    summary: str
    official_url: HttpsUrl
    verified_at: str
    requires_professional_review: bool
    created_at: str
    updated_at: str
    version_count: int = 0
    upcoming_version_count: int = 0
    clause_count: int = 0
    interpretation_count: int = 0
    evidence_count: int = 0
    bilingual_clause_count: int = Field(default=0, ge=0)
    aliases: list[str] = Field(default_factory=list, max_length=4)
    matched_aliases: list[str] = Field(default_factory=list, max_length=8)
    current_version: Optional[NormativeVersionResponse] = None


class NormativeCompanySourceSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["not_configured", "invalid", "available"]
    candidate_count: int = Field(ge=0)
    original_asset_count: int = Field(ge=0)
    available_original_count: int = Field(ge=0)
    linked_document_count: int = Field(ge=0)
    directly_reusable_original_count: int = Field(ge=0)
    company_material_review_count: int = Field(ge=0)
    official_reference_candidate_count: int = Field(ge=0)
    third_party_lead_count: int = Field(ge=0)
    filename_only_count: int = Field(ge=0)
    missing_or_purchase_count: int = Field(ge=0)
    observed_at: Optional[str] = None


class NormativeCompanySourceReviewItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str = Field(pattern=r"^cwcompany_normative_[0-9]{4}$")
    jurisdiction: str = Field(max_length=160)
    category: str = Field(max_length=80)
    domain: str = Field(max_length=80)
    identifier: str = Field(max_length=300)
    title: str = Field(max_length=800)
    screening_status: Literal[
        "directly_reusable_original",
        "company_material_review",
        "official_reference_candidate",
        "third_party_lead",
        "filename_only",
        "missing_or_purchase",
    ]
    catalog_document_id: Optional[str] = Field(
        default=None, pattern=r"^[A-Za-z0-9_.:-]+$"
    )
    original_content_url: Optional[str] = Field(
        default=None,
        pattern=(
            r"^/api/v1/normative-original-assets/"
            r"cworig_[A-Za-z0-9_]{4,112}/content$"
        ),
    )
    monitoring_readiness: Literal[
        "automatic_last_good",
        "automatic_pending",
        "manual_review",
        "paused",
        "strategy_ready",
        "official_source_verification_required",
        "source_discovery_required",
        "acquisition_required",
        "coverage_unavailable",
    ]
    monitoring_source_count: int = Field(ge=0)
    automatic_monitoring_source_count: int = Field(ge=0)
    manual_review_source_count: int = Field(ge=0)
    last_good_source_count: int = Field(ge=0)


class NormativeCompanyMonitoringSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    projection_status: Literal["available", "unavailable"]
    deterministically_linked_item_count: int = Field(ge=0)
    automatic_last_good_item_count: int = Field(ge=0)
    automatic_pending_item_count: int = Field(ge=0)
    manual_review_item_count: int = Field(ge=0)
    paused_item_count: int = Field(ge=0)
    strategy_ready_item_count: int = Field(ge=0)
    official_source_verification_required_item_count: int = Field(ge=0)
    source_discovery_required_item_count: int = Field(ge=0)
    acquisition_required_item_count: int = Field(ge=0)
    coverage_unavailable_item_count: int = Field(ge=0)


class NormativeCompanySourceInventoryBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_reference_exposed: Literal[False]
    private_locator_exposed: Literal[False]
    product_applicability_confirmed: Literal[False]
    candidate_auto_promoted: Literal[False]
    deterministic_crosswalk_only: Literal[True]
    upstream_write: Literal[False]


class NormativeCompanySourceInventoryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["not_configured", "invalid", "available"]
    observed_at: Optional[str] = None
    summary: NormativeCompanySourceSummaryResponse
    monitoring_summary: NormativeCompanyMonitoringSummaryResponse
    items: list[NormativeCompanySourceReviewItemResponse] = Field(max_length=500)
    generated_at: str
    boundary: NormativeCompanySourceInventoryBoundaryResponse


class NormativeManualQueryReviewAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reviewed_on: date
    outcome: Literal[
        "no_relevant_change", "followup_required", "access_blocked"
    ]
    review_scope: str = Field(min_length=8, max_length=1000)
    finding_summary: str = Field(min_length=8, max_length=1000)
    next_action: str = Field(default="", max_length=1000)
    reviewer: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=4, max_length=1000)
    confirm_portal_query_performed: bool
    acknowledge_no_result_set_saved: bool
    acknowledge_no_applicability_conclusion: bool


class NormativeManualQueryReviewReceiptResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    receipt_id: str = Field(pattern=r"^cwnormmanual_[0-9a-f]{20}$")
    source_id: str = Field(pattern=r"^cwnormsource_[0-9a-f]{20}$")
    reviewed_on: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    outcome: Literal[
        "no_relevant_change", "followup_required", "access_blocked"
    ]
    review_scope: str
    finding_summary: str
    next_action: str
    reviewer: str
    reason: str
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    created_at: str


class NormativeMonitoringSourceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str = Field(pattern=r"^cwnormsource_[0-9a-f]{20}$")
    label: str
    url: HttpsUrl
    capture_mode: Literal[
        "public_document", "public_page", "official_metadata", "official_api", "manual_query"
    ]
    acquisition_mode: Literal[
        "direct",
        "official_xml_api",
        "official_dynamic_xml_api",
        "official_document",
        "official_page",
    ]
    acquisition_url: HttpsUrl
    frequency: Literal["weekly", "monthly", "manual"]
    storage_policy: Literal[
        "owner_only_snapshot_and_diff",
        "owner_only_metadata_and_diff",
        "review_receipt_only",
    ]
    rights_boundary: str
    monitoring_status: Literal["active", "paused", "not_configured"]
    target_id: Optional[str] = None
    target_name: Optional[str] = None
    last_fetch_at: Optional[str] = None
    last_success_at: Optional[str] = None
    last_fetch_status: Optional[Literal["running", "success", "failed"]] = None
    last_error_code: Optional[str] = None
    last_good_snapshot_status: Literal["available", "not_available"]
    available_original_asset_count: int = Field(ge=0)
    linked_document_ids: list[str] = Field(default_factory=list, max_length=20)
    manual_review_status: Literal[
        "not_applicable", "not_reviewed", "current", "due"
    ]
    manual_review_cadence_days: Optional[int] = Field(ge=1, le=365)
    manual_review_receipt_count: int = Field(ge=0)
    manual_review_next_due_on: Optional[str] = Field(
        pattern=r"^\d{4}-\d{2}-\d{2}$"
    )
    manual_review_receipts: list[
        NormativeManualQueryReviewReceiptResponse
    ] = Field(max_length=50)


class NormativeMonitoringPathResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    coverage_id: str = Field(pattern=r"^cwnormcoverage_[0-9]{2}$")
    sequence: int = Field(ge=1, le=500)
    jurisdiction: str
    name: str
    nature: str
    company_evidence_status: str
    official_body: str
    next_step: str
    applicability_status: Literal["unassessed"]
    coverage_status: Literal[
        "active", "paused", "catalog_linked", "strategy_only"
    ]
    sources: list[NormativeMonitoringSourceResponse] = Field(
        min_length=1, max_length=4
    )


class NormativeMonitoringCoverageSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path_count: int = Field(ge=0)
    official_source_count: int = Field(ge=0)
    strategy_defined_source_count: int = Field(ge=0)
    automatic_eligible_source_count: int = Field(ge=0)
    automatic_monitoring_source_count: int = Field(ge=0)
    automatic_unconfigured_source_count: int = Field(ge=0)
    paused_monitoring_source_count: int = Field(ge=0)
    last_good_source_count: int = Field(ge=0)
    available_original_source_count: int = Field(ge=0)
    catalog_linked_path_count: int = Field(ge=0)
    manual_query_source_count: int = Field(ge=0)
    unconfigured_source_count: int = Field(ge=0)
    operational_source_count: int = Field(ge=0)
    operational_automatic_eligible_source_count: int = Field(ge=0)
    operational_automatic_monitoring_source_count: int = Field(ge=0)
    operational_automatic_unconfigured_source_count: int = Field(ge=0)
    operational_paused_monitoring_source_count: int = Field(ge=0)
    operational_last_good_source_count: int = Field(ge=0)
    operational_available_original_source_count: int = Field(ge=0)
    operational_fetch_blocked_source_count: int = Field(ge=0)
    operational_manual_query_source_count: int = Field(ge=0)
    operational_manual_review_current_source_count: int = Field(ge=0)
    operational_manual_review_due_source_count: int = Field(ge=0)
    operational_manual_review_not_reviewed_source_count: int = Field(ge=0)


class NormativeMonitoringCoverageBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    applicability_confirmed: Literal[False]
    automatic_target_creation: Literal[False]
    upstream_write: Literal[False]
    external_write: Literal[False]


class NormativeMonitoringCatalogReuseItemResponse(
    NormativeMonitoringSourceResponse
):

    gap_id: str = Field(pattern=r"^cwnormgap_[0-9a-f]{20}$")
    document_ids: list[str] = Field(min_length=1, max_length=20)
    document_labels: list[str] = Field(min_length=1, max_length=20)
    evidence_scope: Literal["verified_catalog_reference"]
    monitoring_strategy_status: Literal["strategy_ready", "active", "paused"]
    applicability_status: Literal["unassessed"]


class NormativeMonitoringCatalogReuseBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_reference_reusable: Literal[True]
    product_applicability_confirmed: Literal[False]
    automatic_target_creation: Literal[False]


class NormativeMonitoringCatalogReuseResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_count: int = Field(ge=0)
    covered_source_count: int = Field(ge=0)
    uncovered_source_count: int = Field(ge=0)
    uncovered_document_count: int = Field(ge=0)
    automatic_eligible_source_count: int = Field(ge=0)
    automatic_monitoring_source_count: int = Field(ge=0)
    automatic_unconfigured_source_count: int = Field(ge=0)
    paused_monitoring_source_count: int = Field(ge=0)
    last_good_source_count: int = Field(ge=0)
    available_original_source_count: int = Field(ge=0)
    fetch_blocked_source_count: int = Field(ge=0)
    manual_query_source_count: int = Field(ge=0)
    items: list[NormativeMonitoringCatalogReuseItemResponse] = Field(max_length=100)
    boundary: NormativeMonitoringCatalogReuseBoundaryResponse


class NormativeMonitoringCoverageResponse(BaseModel):
    # Keep the public JSON key while avoiding BaseModel.schema shadowing.
    # Source: https://pydantic.dev/docs/validation/latest/concepts/alias/
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schema_: Literal["compliance-watch-normative-monitoring-coverage/v1"] = Field(
        alias="schema"
    )
    verified_at: str
    reference_path: str
    generated_at: str
    summary: NormativeMonitoringCoverageSummaryResponse
    items: list[NormativeMonitoringPathResponse] = Field(
        min_length=1, max_length=500
    )
    catalog_reuse: NormativeMonitoringCatalogReuseResponse
    boundary: NormativeMonitoringCoverageBoundaryResponse


class NormativeCatalogSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_count: int
    version_count: int
    clause_count: int
    evidence_count: int
    jurisdiction_count: int
    jurisdictions: list[str]
    document_types: list[str]
    company_sources: NormativeCompanySourceSummaryResponse


class NormativeDocumentListResponse(BaseModel):
    items: list[NormativeDocumentResponse]
    total: int
    limit: int
    offset: int
    generated_at: str
    resolved_as_of_date: str
    as_of_is_future: bool
    catalog_summary: NormativeCatalogSummaryResponse


class NormativeRelatedDocumentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    relation_id: str
    relation_type: Literal["amends_basis_list_of"]
    direction: Literal["outgoing", "incoming"]
    document_id: str
    document_type: str
    identifier: str
    short_title: str
    summary: str
    official_url: HttpsUrl
    evidence_status: str
    source_url: HttpsUrl
    note: str


class NormativeDocumentEvidenceGroupsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document: list[NormativeEvidenceResponse]
    selected_version: list[NormativeEvidenceResponse]
    selected_version_clauses: list[NormativeEvidenceResponse]


class NormativeClauseEvidenceGroupsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    clause: list[NormativeEvidenceResponse]
    version: list[NormativeEvidenceResponse]
    document: list[NormativeEvidenceResponse]


class NormativeInspectionRequiredInputResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: Literal[
        "product_or_model",
        "intended_use",
        "electrical_rating",
        "target_market",
        "target_date",
        "professional_owner",
    ]
    label: str


class NormativeInspectionSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal[
        "evidence_gap",
        "needs_product_scope",
        "ready_for_professional_review",
    ]
    gap_codes: list[
        Literal[
            "selected_version_official_evidence_missing",
            "selected_version_clause_index_missing",
            "product_applicability_unassessed",
            "selected_version_not_effective_as_of_date",
            "selected_version_is_documentation_only",
        ]
    ]
    document_evidence_count: int
    selected_version_evidence_count: int
    selected_version_clause_evidence_count: int
    required_inputs: list[NormativeInspectionRequiredInputResponse]


class NormativeDocumentDetailResponse(BaseModel):
    document: NormativeDocumentResponse
    selected_version: NormativeVersionResponse
    versions: list[NormativeVersionResponse]
    clauses: list[NormativeClauseResponse]
    evidence: list[NormativeEvidenceResponse]
    original_assets: list[NormativeOriginalAssetResponse] = Field(default_factory=list)
    evidence_groups: NormativeDocumentEvidenceGroupsResponse
    related_documents: list[NormativeRelatedDocumentResponse]
    resolved_as_of_date: str
    as_of_is_future: bool
    inspection_summary: NormativeInspectionSummaryResponse


class NormativeClauseDetailResponse(BaseModel):
    document: NormativeDocumentResponse
    version: NormativeVersionResponse
    clause: NormativeClauseResponse
    interpretations: list[ClauseInterpretationResponse]
    evidence: list[NormativeEvidenceResponse]
    evidence_groups: NormativeClauseEvidenceGroupsResponse
    gap_codes: list[
        Literal[
            "clause_specific_official_evidence_missing",
            "selected_version_not_effective_as_of_date",
        ]
    ]
    resolved_as_of_date: str
    as_of_is_future: bool


class NormativeClauseBilingualItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    clause_id: str
    clause_ref: str
    title: str
    clause_type: str
    sort_order: int
    original_language: str
    original_text: str
    chinese_text: str
    translation_status: Literal[
        "official_chinese", "human_verified", "machine_reference"
    ]
    source_url: HttpsUrl
    provenance_note: str
    updated_at: str


class NormativeClauseBilingualStatusCountsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    official_chinese: int = Field(ge=0)
    human_verified: int = Field(ge=0)
    machine_reference: int = Field(ge=0)


class NormativeClauseBilingualBoundaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    machine_reference_is_unconfirmed: Literal[True]
    official_source_remains_authoritative: Literal[True]
    applicability_confirmed: Literal[False]
    upstream_write: Literal[False]


class NormativeClauseBilingualResponse(BaseModel):
    document: NormativeDocumentResponse
    selected_version: NormativeVersionResponse
    items: list[NormativeClauseBilingualItemResponse]
    clause_count: int = Field(ge=0)
    bilingual_clause_count: int = Field(ge=0)
    translation_status_counts: NormativeClauseBilingualStatusCountsResponse
    display_mode: Literal["bilingual", "chinese_only"]
    resolved_as_of_date: str
    as_of_is_future: bool
    boundary: NormativeClauseBilingualBoundaryResponse


def _raise(error: Exception) -> None:
    if isinstance(error, KeyError):
        raise HTTPException(status_code=404, detail=str(error.args[0])) from error
    if isinstance(error, FileNotFoundError):
        raise HTTPException(status_code=503, detail=safe_excerpt(str(error), 300)) from error
    if isinstance(error, PermissionError):
        raise HTTPException(
            status_code=503,
            detail="认证候选盘点未通过 owner-only 私有边界检查",
        ) from error
    if isinstance(error, LarkReadError):
        raise HTTPException(
            status_code=503,
            detail=f"结构化来源即时读取失败：{error.code}",
        ) from error
    if isinstance(error, ValueError):
        raise HTTPException(status_code=409, detail=safe_excerpt(str(error), 300)) from error
    raise error


def create_app(paths: Optional[RuntimePaths] = None, include_frontend: bool = True) -> FastAPI:
    runtime = paths or RuntimePaths.default()
    service = ComplianceWatchService(runtime)
    orchestrator = Orchestrator(runtime)
    app = FastAPI(
        title="Compliance Watch API",
        version="0.1.0",
        description="本地优先、证据可追溯的安规/EMC法规动态监控 API。",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )

    @app.middleware("http")
    async def local_security_boundary(request: Request, call_next):
        host = request.headers.get("host", "").split(":", 1)[0].strip("[]").lower()
        client = request.client.host if request.client else ""
        if host not in {"127.0.0.1", "localhost", "::1", "testserver"}:
            return JSONResponse(status_code=403, content={"detail": "local_host_only"})
        try:
            if client not in {"testclient", ""} and not ipaddress.ip_address(client).is_loopback:
                return JSONResponse(status_code=403, content={"detail": "loopback_only"})
        except ValueError:
            return JSONResponse(status_code=403, content={"detail": "loopback_only"})
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        response = await call_next(request)
        response.headers["x-request-id"] = request_id
        response.headers["x-content-type-options"] = "nosniff"
        response.headers["x-frame-options"] = "DENY"
        response.headers["referrer-policy"] = "no-referrer"
        response.headers["content-security-policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        )
        response.headers["cache-control"] = "no-store"
        return response

    @app.get(
        "/api/v1/overview",
        tags=["overview"],
        response_model=OverviewResponse,
    )
    def overview():
        return service.overview()

    @app.get(
        "/api/v1/digests/weekly",
        tags=["digests"],
        response_model=WeeklyDigestResponse,
    )
    def weekly_digest(week_start: Optional[date] = Query(default=None)):
        try:
            return service.weekly_digest(
                week_start.isoformat() if week_start is not None else None
            )
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/digests/weekly/preview",
        tags=["digests"],
        response_model=WeeklyDigestPreviewResponse,
    )
    def weekly_digest_preview(payload: WeeklyDigestPreviewAction):
        try:
            return service.weekly_digest_preview(
                payload.week_start.isoformat()
                if payload.week_start is not None
                else None,
                payload.selected_event_ids,
            )
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/digests/weekly/monitoring-review",
        tags=["digests"],
        response_model=WeeklyMonitoringReviewResponse,
    )
    def weekly_monitoring_review(week_start: Optional[date] = Query(default=None)):
        try:
            return service.weekly_monitoring_review(
                week_start.isoformat() if week_start is not None else None
            )
        except Exception as error:
            _raise(error)

    @app.put(
        "/api/v1/digests/weekly/monitoring-review",
        tags=["digests"],
        response_model=WeeklyMonitoringReviewResponse,
    )
    def save_weekly_monitoring_review(payload: WeeklyMonitoringReviewAction):
        try:
            return service.save_weekly_monitoring_review(
                week_start=(
                    payload.week_start.isoformat()
                    if payload.week_start is not None
                    else None
                ),
                outcome=payload.outcome,
                review_summary=payload.review_summary,
                coverage_gap=payload.coverage_gap,
                next_action=payload.next_action,
                expected_version=payload.expected_version,
                expected_coverage_snapshot_hash=(
                    payload.expected_coverage_snapshot_hash
                ),
                reviewer=payload.reviewer,
                reason=payload.reason,
                confirm_current_coverage_reviewed=(
                    payload.confirm_current_coverage_reviewed
                ),
                acknowledge_review_only_no_send_or_applicability=(
                    payload.acknowledge_review_only_no_send_or_applicability
                ),
            )
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/certification-intake",
        tags=["certification-intake"],
        response_model=CertificationIntakeListResponse,
    )
    def certification_intake(
        q: Optional[str] = Query(default=None, max_length=120),
        category: Optional[CertificationCategory] = None,
        signal_strength: Optional[CertificationSignalStrength] = None,
        document_coverage: Optional[CertificationDocumentCoverage] = None,
        review_status: Optional[CertificationReviewStatus] = None,
        limit: int = Query(default=50, ge=1, le=100),
        offset: int = Query(default=0, ge=0, le=100000),
    ):
        try:
            return service.certification_intake(
                query=q,
                category=category,
                signal_strength=signal_strength,
                document_coverage=document_coverage,
                review_status=review_status,
                limit=limit,
                offset=offset,
            )
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/certification-intake/{candidate_id}",
        tags=["certification-intake"],
        response_model=CertificationIntakeDetailResponse,
    )
    def certification_intake_candidate(
        candidate_id: str = ApiPath(
            min_length=29,
            max_length=29,
            pattern=r"^cwintake_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.certification_intake_candidate(candidate_id)
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/certification-intake/{candidate_id}/review",
        tags=["certification-intake"],
        response_model=CertificationIntakeReviewResponse,
    )
    def certification_intake_review(
        candidate_id: str = ApiPath(
            min_length=29,
            max_length=29,
            pattern=r"^cwintake_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.certification_intake_review(candidate_id)
        except Exception as error:
            _raise(error)

    @app.put(
        "/api/v1/certification-intake/{candidate_id}/review",
        tags=["certification-intake"],
        response_model=CertificationIntakeReviewResponse,
    )
    def save_certification_intake_review(
        payload: CertificationIntakeReviewUpsert,
        candidate_id: str = ApiPath(
            min_length=29,
            max_length=29,
            pattern=r"^cwintake_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.save_certification_intake_review(
                candidate_id,
                **payload.model_dump(),
            )
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/certification-intake/{candidate_id}/establish-project",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def establish_certification_project(
        payload: CertificationProjectEstablishAction,
        candidate_id: str = ApiPath(
            min_length=29,
            max_length=29,
            pattern=r"^cwintake_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.establish_certification_project(
                candidate_id,
                **payload.model_dump(),
            )
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/certification-projects",
        tags=["certification-projects"],
        response_model=CertificationProjectListResponse,
    )
    def certification_projects(
        limit: int = Query(default=100, ge=1, le=200),
        offset: int = Query(default=0, ge=0, le=100000),
    ):
        return service.list_certification_projects(limit=limit, offset=offset)

    @app.get(
        "/api/v1/certification-projects/{project_id}",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def certification_project_detail(
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.certification_project_detail(project_id)
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/certification-projects/{project_id}/checklists",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def create_certification_project_checklist(
        payload: CertificationProjectChecklistCreateAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.create_certification_project_checklist(
                project_id,
                **payload.model_dump(),
            )
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/certification-projects/{project_id}/checklists/{project_checklist_id}",
        tags=["certification-projects"],
        response_model=CertificationProjectChecklistDetailResponse,
    )
    def certification_project_checklist_detail(
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
        project_checklist_id: str = ApiPath(
            min_length=32,
            max_length=32,
            pattern=r"^cwprojcheck_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.certification_project_checklist_detail(
                project_id,
                project_checklist_id,
            )
        except Exception as error:
            _raise(error)

    @app.put(
        "/api/v1/certification-projects/{project_id}/checklists/"
        "{project_checklist_id}/items/{source_item_id}/execution",
        tags=["certification-projects"],
        response_model=CertificationProjectChecklistDetailResponse,
    )
    def upsert_certification_project_checklist_execution(
        payload: CertificationProjectChecklistExecutionUpsertAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
        project_checklist_id: str = ApiPath(
            min_length=32,
            max_length=32,
            pattern=r"^cwprojcheck_[0-9a-f]{20}$",
        ),
        source_item_id: str = ApiPath(
            min_length=32,
            max_length=32,
            pattern=r"^cwcheckitem_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.upsert_certification_project_checklist_execution(
                project_id,
                project_checklist_id,
                source_item_id,
                **payload.model_dump(),
            )
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/certification-projects/{project_id}/checklists/"
        "{project_checklist_id}/retrospective-suggestions",
        tags=["certification-projects"],
        response_model=ChecklistRetrospectiveSuggestionResponse,
    )
    def create_checklist_retrospective_suggestion(
        payload: ChecklistRetrospectiveSuggestionCreateAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
        project_checklist_id: str = ApiPath(
            min_length=32,
            max_length=32,
            pattern=r"^cwprojcheck_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.create_checklist_retrospective_suggestion(
                project_id,
                project_checklist_id,
                **payload.model_dump(),
            )
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/checklist-retrospective-suggestions/{suggestion_id}/review",
        tags=["checklist-assets"],
        response_model=ChecklistRetrospectiveSuggestionResponse,
    )
    def review_checklist_retrospective_suggestion(
        payload: ChecklistRetrospectiveReviewAction,
        suggestion_id: str = ApiPath(
            pattern=r"^cwcheckretro_[0-9a-f]{20}$"
        ),
    ):
        try:
            return service.review_checklist_retrospective_suggestion(
                suggestion_id,
                **payload.model_dump(),
            )
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/certification-projects/{project_id}/evidence-links",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def link_certification_project_evidence(
        payload: CertificationProjectEvidenceLinkAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.link_certification_project_evidence(
                project_id, **payload.model_dump()
            )
        except Exception as error:
            _raise(error)

    @app.put(
        "/api/v1/certification-projects/{project_id}/record-evidence/{snapshot_id}/review",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def review_certification_project_record_evidence(
        payload: CertificationProjectRecordEvidenceReviewAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
        snapshot_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwrowsnap_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.review_certification_project_record_evidence(
                project_id,
                snapshot_id=snapshot_id,
                **payload.model_dump(),
            )
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/certification-projects/{project_id}/record-evidence/duplicate-candidates",
        tags=["certification-projects"],
        response_model=CertificationProjectRecordDuplicateListResponse,
    )
    def certification_project_record_duplicate_candidates(
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.certification_project_record_duplicate_candidates(project_id)
        except Exception as error:
            _raise(error)

    @app.put(
        "/api/v1/certification-projects/{project_id}/record-evidence/duplicate-resolutions/{pair_id}",
        tags=["certification-projects"],
        response_model=CertificationProjectRecordDuplicateListResponse,
    )
    def review_certification_project_record_duplicate(
        payload: CertificationProjectRecordDuplicateResolutionAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
        pair_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwduppair_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.review_certification_project_record_duplicate(
                project_id,
                pair_id=pair_id,
                **payload.model_dump(),
            )
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/certification-projects/{project_id}/configuration-baselines",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def create_certification_project_configuration_baseline(
        payload: CertificationProjectConfigurationBaselineCreateAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.create_certification_project_configuration_baseline(
                project_id,
                **payload.model_dump(),
            )
        except Exception as error:
            _raise(error)

    @app.put(
        "/api/v1/certification-projects/{project_id}/configuration-baselines/{baseline_id}",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def update_certification_project_configuration_baseline(
        payload: CertificationProjectConfigurationBaselineUpdateAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
        baseline_id: str = ApiPath(
            min_length=27,
            max_length=27,
            pattern=r"^cwbase_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.update_certification_project_configuration_baseline(
                project_id,
                baseline_id=baseline_id,
                **payload.model_dump(),
            )
        except Exception as error:
            _raise(error)

    @app.put(
        "/api/v1/certification-projects/{project_id}/configuration-baselines/{baseline_id}/technical-review",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def review_certification_project_configuration_baseline(
        payload: CertificationProjectConfigurationBaselineTechnicalReviewAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
        baseline_id: str = ApiPath(
            min_length=27,
            max_length=27,
            pattern=r"^cwbase_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.review_certification_project_configuration_baseline(
                project_id,
                baseline_id=baseline_id,
                **payload.model_dump(),
            )
        except Exception as error:
            _raise(error)

    @app.put(
        "/api/v1/certification-projects/{project_id}/configuration-baselines/{baseline_id}/signoff-supports/{signoff_code}",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def map_certification_project_configuration_baseline_signoff_support(
        payload: CertificationProjectConfigurationBaselineSignoffSupportAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
        baseline_id: str = ApiPath(
            min_length=27,
            max_length=27,
            pattern=r"^cwbase_[0-9a-f]{20}$",
        ),
        signoff_code: str = ApiPath(min_length=2, max_length=80),
    ):
        try:
            return service.map_certification_project_configuration_baseline_signoff_support(
                project_id,
                baseline_id=baseline_id,
                signoff_code=signoff_code,
                **payload.model_dump(),
            )
        except Exception as error:
            _raise(error)

    @app.put(
        "/api/v1/certification-projects/{project_id}/configuration-baselines/{baseline_id}/change-assessment",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def assess_certification_project_configuration_baseline_change(
        payload: CertificationProjectConfigurationBaselineChangeAssessmentAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
        baseline_id: str = ApiPath(
            min_length=27,
            max_length=27,
            pattern=r"^cwbase_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.assess_certification_project_configuration_baseline_change(
                project_id,
                baseline_id=baseline_id,
                **payload.model_dump(),
            )
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/certification-projects/{project_id}/work-items",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def create_certification_project_work_item(
        payload: CertificationProjectWorkItemCreateAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.create_certification_project_work_item(
                project_id, **payload.model_dump()
            )
        except Exception as error:
            _raise(error)

    @app.put(
        "/api/v1/certification-projects/{project_id}/work-items/{work_item_id}",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def update_certification_project_work_item(
        payload: CertificationProjectWorkItemUpdateAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
        work_item_id: str = ApiPath(
            min_length=31,
            max_length=31,
            pattern=r"^cwworkitem_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.update_certification_project_work_item(
                project_id, work_item_id, **payload.model_dump()
            )
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/certification-projects/{project_id}/nonconformities",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def create_certification_project_nonconformity(
        payload: CertificationProjectNonconformityCreateAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.create_certification_project_nonconformity(
                project_id, **payload.model_dump()
            )
        except Exception as error:
            _raise(error)

    @app.put(
        "/api/v1/certification-projects/{project_id}/nonconformities/{nonconformity_id}",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def update_certification_project_nonconformity(
        payload: CertificationProjectNonconformityUpdateAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
        nonconformity_id: str = ApiPath(
            min_length=26,
            max_length=26,
            pattern=r"^cwncr_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.update_certification_project_nonconformity(
                project_id, nonconformity_id, **payload.model_dump()
            )
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/certification-projects/{project_id}/test-plans",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def create_certification_project_test_plan(
        payload: CertificationProjectTestPlanCreateAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.create_certification_project_test_plan(
                project_id, **payload.model_dump()
            )
        except Exception as error:
            _raise(error)

    @app.put(
        "/api/v1/certification-projects/{project_id}/test-plans/{test_plan_id}",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def update_certification_project_test_plan(
        payload: CertificationProjectTestPlanUpdateAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
        test_plan_id: str = ApiPath(
            min_length=31,
            max_length=31,
            pattern=r"^cwtestplan_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.update_certification_project_test_plan(
                project_id, test_plan_id, **payload.model_dump()
            )
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/certification-projects/{project_id}/test-plans/{test_plan_id}/runs",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def create_certification_project_test_run(
        payload: CertificationProjectTestRunCreateAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
        test_plan_id: str = ApiPath(
            min_length=31,
            max_length=31,
            pattern=r"^cwtestplan_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.create_certification_project_test_run(
                project_id, test_plan_id, **payload.model_dump()
            )
        except Exception as error:
            _raise(error)

    @app.put(
        "/api/v1/certification-projects/{project_id}/test-plans/{test_plan_id}/runs/{test_run_id}",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def update_certification_project_test_run(
        payload: CertificationProjectTestRunUpdateAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
        test_plan_id: str = ApiPath(
            min_length=31,
            max_length=31,
            pattern=r"^cwtestplan_[0-9a-f]{20}$",
        ),
        test_run_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwtestrun_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.update_certification_project_test_run(
                project_id, test_plan_id, test_run_id, **payload.model_dump()
            )
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/certification-projects/{project_id}/risks",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def create_certification_project_risk(
        payload: CertificationProjectRiskCreateAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.create_certification_project_risk(
                project_id, **payload.model_dump()
            )
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/certification-projects/{project_id}/risks/{risk_id}/transition",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def transition_certification_project_risk(
        payload: CertificationProjectRiskTransitionAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
        risk_id: str = ApiPath(
            min_length=27,
            max_length=27,
            pattern=r"^cwrisk_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.transition_certification_project_risk(
                project_id, risk_id, **payload.model_dump()
            )
        except Exception as error:
            _raise(error)

    @app.put(
        "/api/v1/certification-projects/{project_id}/signoffs/{signoff_code}/assignment",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def assign_certification_project_signoff(
        payload: CertificationProjectSignoffAssignmentAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
        signoff_code: str = ApiPath(min_length=2, max_length=80),
    ):
        try:
            return service.assign_certification_project_signoff(
                project_id, signoff_code, **payload.model_dump()
            )
        except Exception as error:
            _raise(error)

    @app.put(
        "/api/v1/certification-projects/{project_id}/signoffs/{signoff_code}/capability-coverage",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def assess_certification_project_signoff_capability_coverage(
        payload: CertificationProjectSignoffCapabilityCoverageAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
        signoff_code: str = ApiPath(min_length=2, max_length=80),
    ):
        try:
            return service.assess_certification_project_signoff_capability_coverage(
                project_id, signoff_code, **payload.model_dump()
            )
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/certification-projects/{project_id}/signoffs/{signoff_code}/decision",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def decide_certification_project_signoff(
        payload: CertificationProjectSignoffDecisionAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
        signoff_code: str = ApiPath(min_length=2, max_length=80),
    ):
        try:
            return service.decide_certification_project_signoff(
                project_id, signoff_code, **payload.model_dump()
            )
        except Exception as error:
            _raise(error)

    @app.put(
        "/api/v1/certification-projects/{project_id}/gates/{gate_code}",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def update_certification_project_gate(
        payload: CertificationProjectGateUpdateAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
        gate_code: str = ApiPath(pattern=r"^G[0-6]$"),
    ):
        try:
            return service.update_certification_project_gate(
                project_id, gate_code, **payload.model_dump()
            )
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/certification-projects/{project_id}/gates/{gate_code}/decision",
        tags=["certification-projects"],
        response_model=CertificationProjectDetailResponse,
    )
    def decide_certification_project_gate(
        payload: CertificationProjectGateDecisionAction,
        project_id: str = ApiPath(
            min_length=30,
            max_length=30,
            pattern=r"^cwproject_[0-9a-f]{20}$",
        ),
        gate_code: str = ApiPath(pattern=r"^G[0-6]$"),
    ):
        try:
            return service.decide_certification_project_gate(
                project_id, gate_code, **payload.model_dump()
            )
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/knowledge/search",
        tags=["knowledge"],
        response_model=KnowledgeSearchResponse,
    )
    def knowledge_search(
        q: str = Query(min_length=2, max_length=120),
        limit: int = Query(default=20, ge=1, le=50),
        match_mode: Literal["phrase", "any"] = Query(default="phrase", alias="match"),
    ):
        cleaned = safe_excerpt(q, 120).strip()
        if len(cleaned) < 2:
            raise HTTPException(status_code=422, detail="检索词至少需要 2 个字符")
        return service.search_knowledge(cleaned, limit, match_mode)

    @app.get("/api/v1/source-candidates", tags=["sources"])
    def source_candidates(
        approval_state: Optional[str] = Query(default=None, max_length=32),
        official_status: Optional[str] = Query(default=None, max_length=32),
        q: Optional[str] = Query(default=None, max_length=160),
        limit: int = Query(default=100, ge=1, le=200),
        offset: int = Query(default=0, ge=0, le=100000),
    ):
        return service.list_candidates(
            approval_state=approval_state,
            official_status=official_status,
            query=q,
            limit=limit,
            offset=offset,
        )

    @app.get("/api/v1/source-candidates/{candidate_id}", tags=["sources"])
    def source_candidate(candidate_id: str):
        try:
            return service.candidate_detail(candidate_id)
        except Exception as error:
            _raise(error)

    @app.post("/api/v1/source-candidates/{candidate_id}/accept", tags=["sources"])
    def accept_candidate(candidate_id: str, action: AcceptCandidateAction):
        try:
            return service.accept_candidate(
                candidate_id,
                actor=action.actor,
                reason=action.reason,
                status=action.status,
            )
        except Exception as error:
            _raise(error)

    @app.post("/api/v1/source-candidates/{candidate_id}/ignore", tags=["sources"])
    def ignore_candidate(candidate_id: str, action: ReviewAction):
        try:
            return service.ignore_candidate(candidate_id, action.actor, action.reason)
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/checklist-assets",
        tags=["checklist-assets"],
        response_model=ChecklistAssetCatalogResponse,
    )
    def checklist_assets():
        try:
            return service.checklist_assets()
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/checklist-assets/{asset_id}",
        tags=["checklist-assets"],
        response_model=ChecklistAssetDetailResponse,
    )
    def checklist_asset_detail(
        asset_id: str = ApiPath(pattern=r"^cwcheckasset_[0-9a-f]{20}$"),
    ):
        try:
            return service.checklist_asset_detail(asset_id)
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/checklist-assets/{asset_id}/template-drafts",
        tags=["checklist-assets"],
        response_model=ChecklistTemplateDraftDetailResponse,
    )
    def create_checklist_template_draft(
        payload: ChecklistTemplateDraftCreateAction,
        asset_id: str = ApiPath(pattern=r"^cwcheckasset_[0-9a-f]{20}$"),
    ):
        try:
            return service.create_checklist_template_draft(
                asset_id,
                **payload.model_dump(),
            )
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/checklist-template-drafts",
        tags=["checklist-assets"],
        response_model=ChecklistTemplateDraftListResponse,
    )
    def checklist_template_drafts(
        limit: int = Query(default=100, ge=1, le=100),
        offset: int = Query(default=0, ge=0, le=100000),
    ):
        try:
            return service.checklist_template_drafts(limit=limit, offset=offset)
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/checklist-template-drafts/{draft_id}",
        tags=["checklist-assets"],
        response_model=ChecklistTemplateDraftDetailResponse,
    )
    def checklist_template_draft(
        draft_id: str = ApiPath(pattern=r"^cwcheckdraft_[0-9a-f]{20}$"),
    ):
        try:
            return service.checklist_template_draft(draft_id)
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/checklist-template-drafts/{draft_id}/review",
        tags=["checklist-assets"],
        response_model=ChecklistTemplateDraftDetailResponse,
    )
    def review_checklist_template_draft(
        payload: ChecklistTemplateReviewAction,
        draft_id: str = ApiPath(pattern=r"^cwcheckdraft_[0-9a-f]{20}$"),
    ):
        try:
            return service.review_checklist_template_draft(
                draft_id,
                **payload.model_dump(),
            )
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/checklist-templates",
        tags=["checklist-assets"],
        response_model=ChecklistTemplateListResponse,
    )
    def checklist_templates(
        limit: int = Query(default=100, ge=1, le=100),
        offset: int = Query(default=0, ge=0, le=100000),
    ):
        try:
            return service.checklist_templates(limit=limit, offset=offset)
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/checklist-templates/{template_id}/retrospective-suggestions",
        tags=["checklist-assets"],
        response_model=ChecklistRetrospectiveListResponse,
    )
    def checklist_template_retrospective_suggestions(
        template_id: str = ApiPath(pattern=r"^cwchecktpl_[0-9a-f]{20}$"),
        limit: int = Query(default=100, ge=1, le=100),
        offset: int = Query(default=0, ge=0, le=100000),
    ):
        try:
            return service.checklist_template_retrospective_suggestions(
                template_id,
                limit=limit,
                offset=offset,
            )
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/checklist-templates/{template_id}/revision-drafts",
        tags=["checklist-assets"],
        response_model=ChecklistTemplateDraftDetailResponse,
    )
    def create_checklist_template_revision_draft(
        payload: ChecklistTemplateRevisionDraftCreateAction,
        template_id: str = ApiPath(pattern=r"^cwchecktpl_[0-9a-f]{20}$"),
    ):
        try:
            return service.create_checklist_template_revision_draft(
                template_id,
                **payload.model_dump(),
            )
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/checklist-template-versions/{template_version_id}",
        tags=["checklist-assets"],
        response_model=ChecklistTemplateDetailResponse,
    )
    def checklist_template_version(
        template_version_id: str = ApiPath(
            pattern=r"^cwchecktplv_[0-9a-f]{20}$"
        ),
    ):
        try:
            return service.checklist_template_version(template_version_id)
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/structured-sources",
        tags=["structured-sources"],
        response_model=StructuredSourceListResponse,
    )
    def structured_sources(
        q: Optional[str] = Query(default=None, max_length=160),
        source_archetype: Optional[StructuredSourceArchetype] = None,
        health_status: Optional[
            Literal["healthy", "partial", "degraded", "unavailable"]
        ] = None,
        limit: int = Query(default=100, ge=1, le=200),
        offset: int = Query(default=0, ge=0, le=100000),
    ):
        return service.list_structured_sources(
            query=q,
            source_archetype=source_archetype,
            health_status=health_status,
            limit=limit,
            offset=offset,
        )

    @app.get(
        "/api/v1/structured-sources/{source_id}",
        tags=["structured-sources"],
        response_model=StructuredSourceDetailResponse,
    )
    def structured_source_detail(
        source_id: str = ApiPath(
            min_length=1,
            max_length=160,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
    ):
        try:
            return service.structured_source_detail(source_id)
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/structured-sources/{source_id}/sheet-locator-candidates",
        tags=["structured-sources"],
        response_model=StructuredSourceSheetLocatorCandidatesResponse,
    )
    def structured_source_sheet_locator_candidates(
        source_id: str = ApiPath(
            min_length=1,
            max_length=160,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
    ):
        try:
            return service.structured_source_sheet_locator_candidates(source_id)
        except Exception as error:
            _raise(error)

    @app.put(
        "/api/v1/structured-sources/{source_id}/sheet-locator",
        tags=["structured-sources"],
        response_model=StructuredSourceDetailResponse,
    )
    def select_structured_source_sheet_locator(
        payload: StructuredSourceSheetLocatorSelectionAction,
        source_id: str = ApiPath(
            min_length=1,
            max_length=160,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
    ):
        try:
            return service.select_structured_source_sheet_locator(
                source_id,
                **payload.model_dump(),
            )
        except Exception as error:
            _raise(error)

    @app.put(
        "/api/v1/structured-sources/{source_id}/semantic-mapping",
        tags=["structured-sources"],
        response_model=StructuredSourceDetailResponse,
    )
    def save_structured_source_semantic_mapping(
        payload: StructuredSourceSemanticMappingUpsert,
        source_id: str = ApiPath(
            min_length=1,
            max_length=160,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
    ):
        try:
            return service.save_structured_source_semantic_mapping(
                source_id,
                **payload.model_dump(),
            )
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/structured-sources/{source_id}/records/preview",
        tags=["structured-sources"],
        response_model=StructuredSourceRecordPreviewResponse,
    )
    def preview_structured_source_records(
        payload: StructuredSourceRecordPreviewAction,
        source_id: str = ApiPath(
            min_length=1,
            max_length=160,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
    ):
        try:
            return service.preview_structured_source_records(
                source_id,
                **payload.model_dump(),
            )
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/structured-sources/{source_id}/records/evidence-snapshots",
        tags=["structured-sources"],
        response_model=StructuredSourceDetailResponse,
    )
    def capture_structured_source_record_evidence(
        payload: StructuredSourceRecordEvidenceCaptureAction,
        source_id: str = ApiPath(
            min_length=1,
            max_length=160,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
    ):
        try:
            return service.capture_structured_source_record_evidence(
                source_id,
                **payload.model_dump(),
            )
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/structured-sources/{source_id}/records/{record_ref}/evidence-snapshots",
        tags=["structured-sources"],
        response_model=StructuredSourceRecordEvidenceChainResponse,
    )
    def structured_source_record_evidence_chain(
        source_id: str = ApiPath(
            min_length=1,
            max_length=160,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
        record_ref: str = ApiPath(pattern=r"^cwrecord_[0-9a-f]{20}$"),
    ):
        try:
            return service.structured_source_record_evidence_chain(
                source_id,
                record_ref,
            )
        except Exception as error:
            _raise(error)

    @app.get("/api/v1/sources", tags=["sources"], response_model=SourceEntityListResponse)
    def sources():
        return service.list_sources()

    @app.get("/api/v1/sources/{source_id}", tags=["sources"], response_model=SourceEntityResponse)
    def source_detail(source_id: str):
        try:
            return service.source_detail(source_id)
        except Exception as error:
            _raise(error)

    @app.patch("/api/v1/sources/{source_id}", tags=["sources"], response_model=SourceEntityResponse)
    def update_source(source_id: str, payload: SourceUpdate):
        changes = payload.model_dump(
            exclude={"actor", "reason"}, exclude_unset=True, exclude_none=True
        )
        try:
            return service.update_source(
                source_id,
                changes=changes,
                actor=payload.actor,
                reason=payload.reason,
            )
        except Exception as error:
            _raise(error)

    @app.post("/api/v1/sources/{source_id}/pause", tags=["sources"], response_model=SourceEntityResponse)
    def pause_source(source_id: str, action: ReviewAction):
        try:
            return service.pause_source(source_id, actor=action.actor, reason=action.reason)
        except Exception as error:
            _raise(error)

    @app.post("/api/v1/sources/{source_id}/activate", tags=["sources"], response_model=SourceEntityResponse)
    def activate_source(source_id: str, action: ReviewAction):
        try:
            return service.activate_source(source_id, actor=action.actor, reason=action.reason)
        except Exception as error:
            _raise(error)

    @app.get("/api/v1/sources/{source_id}/versions", tags=["sources"], response_model=ConfigurationVersionListResponse)
    def source_versions(source_id: str):
        try:
            return service.source_versions(source_id)
        except Exception as error:
            _raise(error)

    @app.get("/api/v1/sources/{source_id}/targets", tags=["sources"], response_model=MonitorTargetListResponse)
    def source_targets(source_id: str):
        try:
            source = service.source_detail(source_id)
            return {"items": source["targets"], "total": len(source["targets"])}
        except Exception as error:
            _raise(error)

    @app.post("/api/v1/sources/{source_id}/targets", tags=["sources"], response_model=MonitorTargetResponse)
    def create_target(source_id: str, payload: TargetCreate):
        try:
            return service.create_target(
                source_id,
                name=payload.name,
                url=str(payload.url),
                monitoring_intent=payload.monitoring_intent,
                topics=payload.topics,
                standards=payload.standards,
                products=payload.products,
                markets=payload.markets,
                change_types=payload.change_types,
                exclusions=payload.exclusions,
                frequency=payload.frequency,
                actor=payload.actor,
                reason=payload.reason,
            )
        except Exception as error:
            _raise(error)

    @app.get("/api/v1/targets/{target_id}", tags=["sources"], response_model=MonitorTargetResponse)
    def target_detail(target_id: str):
        try:
            return service.target_detail(target_id)
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/targets/{target_id}/last-good/content",
        tags=["sources", "standards"],
        response_class=Response,
        responses={
            200: {
                "description": "Verified owner-only normalized last-good content",
                "content": {"text/plain": {}},
            },
            404: {"description": "Target or last-good snapshot not found"},
            409: {"description": "Snapshot integrity check failed"},
        },
    )
    def target_last_good_content(
        target_id: str = ApiPath(
            min_length=8,
            max_length=120,
            pattern=r"^cwtarget_[0-9a-f]{20}$",
        ),
    ):
        try:
            content = service.target_last_good_content(target_id)
            return Response(
                content=content["payload"],
                media_type="text/plain; charset=utf-8",
                headers={
                    "Cache-Control": "private, no-store",
                    "Content-Security-Policy": "sandbox; default-src 'none'",
                    "X-Content-Type-Options": "nosniff",
                },
            )
        except Exception as error:
            _raise(error)

    @app.patch("/api/v1/targets/{target_id}", tags=["sources"], response_model=MonitorTargetResponse)
    def update_target(target_id: str, payload: TargetUpdate):
        changes = payload.model_dump(
            exclude={"actor", "reason"}, exclude_unset=True, exclude_none=True
        )
        if "url" in changes:
            changes["url"] = str(changes["url"])
        try:
            return service.update_target(
                target_id,
                changes=changes,
                actor=payload.actor,
                reason=payload.reason,
            )
        except Exception as error:
            _raise(error)

    @app.post("/api/v1/targets/{target_id}/pause", tags=["sources"], response_model=MonitorTargetResponse)
    def pause_target(target_id: str, action: ReviewAction):
        try:
            return service.pause_target(target_id, actor=action.actor, reason=action.reason)
        except Exception as error:
            _raise(error)

    @app.post("/api/v1/targets/{target_id}/activate", tags=["sources"], response_model=MonitorTargetResponse)
    def activate_target(target_id: str, action: ReviewAction):
        try:
            return service.activate_target(target_id, actor=action.actor, reason=action.reason)
        except Exception as error:
            _raise(error)

    @app.get("/api/v1/targets/{target_id}/versions", tags=["sources"], response_model=ConfigurationVersionListResponse)
    def target_versions(target_id: str):
        try:
            return service.target_versions(target_id)
        except Exception as error:
            _raise(error)

    @app.post("/api/v1/targets/{target_id}/test-fetch", tags=["sources"])
    def test_fetch(target_id: str):
        try:
            return orchestrator.test_fetch(target_id)
        except Exception as error:
            _raise(error)

    @app.get("/api/v1/changes", tags=["changes"])
    def changes(
        limit: int = Query(default=100, ge=1, le=200),
        offset: int = Query(default=0, ge=0, le=100000),
    ):
        return service.list_changes(limit=limit, offset=offset)

    @app.get("/api/v1/changes/{event_id}", tags=["changes"])
    def change_detail(event_id: str):
        try:
            return service.change_detail(event_id)
        except Exception as error:
            _raise(error)

    @app.get("/api/v1/changes/{event_id}/diff", tags=["changes"])
    def change_diff(event_id: str):
        try:
            detail = service.change_detail(event_id)
            return {"event_id": event_id, "fragments": detail["fragments"]}
        except Exception as error:
            _raise(error)

    @app.get("/api/v1/changes/{event_id}/reviews", tags=["changes"])
    def change_reviews(event_id: str):
        try:
            detail = service.change_detail(event_id)
            return {"event_id": event_id, "items": detail["reviews"]}
        except Exception as error:
            _raise(error)

    @app.post("/api/v1/changes/{event_id}/reviews", tags=["changes"])
    def review_change(event_id: str, payload: EventReview):
        try:
            return service.review_change(event_id, payload.status, payload.reviewer, payload.note)
        except Exception as error:
            _raise(error)

    @app.get("/api/v1/changes/{event_id}/notification-preview", tags=["changes"])
    def preview_notification(event_id: str):
        try:
            return service.preview_notification(event_id)
        except Exception as error:
            _raise(error)

    @app.post("/api/v1/notifications/{notification_id}/reviews", tags=["notifications"])
    def review_notification(notification_id: str, payload: NotificationReview):
        try:
            return service.review_notification(
                notification_id,
                status=payload.status,
                reviewer=payload.reviewer,
                note=payload.note,
                payload_hash=payload.payload_hash,
            )
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/notifications/{notification_id}/outbox",
        tags=["notifications"],
        response_model=NotificationOutboxResponse,
    )
    def prepare_notification_outbox(
        notification_id: str,
        payload: NotificationOutboxPrepareAction,
    ):
        try:
            return service.prepare_notification_outbox(
                notification_id,
                target_id=payload.target_id,
                actor=payload.actor,
                reason=payload.reason,
                payload_hash=payload.payload_hash,
                confirm_target_scope=payload.confirm_target_scope,
                confirm_no_dispatch=payload.confirm_no_dispatch,
            )
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/notification-outbox/{outbox_id}",
        tags=["notifications"],
        response_model=NotificationOutboxResponse,
    )
    def notification_outbox_detail(
        outbox_id: Annotated[
            str,
            ApiPath(pattern=r"^cwoutbox_[0-9a-f]{20}$"),
        ],
    ):
        try:
            return service.notification_outbox_detail(outbox_id)
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/notification-outbox/{outbox_id}/reviews",
        tags=["notifications"],
        response_model=NotificationOutboxResponse,
    )
    def review_notification_outbox(
        outbox_id: Annotated[
            str,
            ApiPath(pattern=r"^cwoutbox_[0-9a-f]{20}$"),
        ],
        payload: NotificationOutboxReviewAction,
    ):
        try:
            return service.review_notification_outbox(
                outbox_id,
                status=payload.status,
                reviewer=payload.reviewer,
                note=payload.note,
                payload_hash=payload.payload_hash,
                target_config_fingerprint=payload.target_config_fingerprint,
                expected_version=payload.expected_version,
                confirm_target_scope=payload.confirm_target_scope,
                confirm_no_dispatch=payload.confirm_no_dispatch,
            )
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/notification-outbox/{outbox_id}/dispatch-preflight",
        tags=["notifications"],
        response_model=NotificationOutboxResponse,
    )
    def preflight_notification_dispatch(
        outbox_id: Annotated[
            str,
            ApiPath(pattern=r"^cwoutbox_[0-9a-f]{20}$"),
        ],
        payload: NotificationDispatchPreflightAction,
    ):
        try:
            return service.preflight_notification_dispatch(
                outbox_id,
                actor=payload.actor,
                reason=payload.reason,
                payload_hash=payload.payload_hash,
                target_config_fingerprint=payload.target_config_fingerprint,
                expected_version=payload.expected_version,
                confirm_preflight_only=payload.confirm_preflight_only,
            )
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/normative-monitoring-coverage",
        tags=["standards"],
        # The response model validates, documents, and filters the public shape.
        # Source: https://fastapi.tiangolo.com/tutorial/response-model/
        response_model=NormativeMonitoringCoverageResponse,
    )
    def normative_monitoring_coverage():
        try:
            return service.normative_monitoring_coverage()
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/normative-company-sources",
        tags=["standards"],
        # Keep private source references outside the response model. FastAPI
        # filters returned data to this declared public shape.
        # Source: https://fastapi.tiangolo.com/tutorial/response-model/
        response_model=NormativeCompanySourceInventoryResponse,
    )
    def normative_company_sources():
        try:
            return service.normative_company_source_inventory()
        except Exception as error:
            _raise(error)

    @app.post(
        "/api/v1/normative-monitoring-coverage/manual-queries/{source_id}/receipts",
        tags=["standards"],
        response_model=NormativeMonitoringCoverageResponse,
    )
    def record_normative_manual_query_review(
        source_id: str, payload: NormativeManualQueryReviewAction
    ):
        try:
            return service.record_normative_manual_query_review(
                source_id,
                reviewed_on=payload.reviewed_on,
                outcome=payload.outcome,
                review_scope=payload.review_scope,
                finding_summary=payload.finding_summary,
                next_action=payload.next_action,
                reviewer=payload.reviewer,
                reason=payload.reason,
                confirm_portal_query_performed=(
                    payload.confirm_portal_query_performed
                ),
                acknowledge_no_result_set_saved=(
                    payload.acknowledge_no_result_set_saved
                ),
                acknowledge_no_applicability_conclusion=(
                    payload.acknowledge_no_applicability_conclusion
                ),
            )
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/normative-documents",
        tags=["standards"],
        response_model=NormativeDocumentListResponse,
    )
    def normative_documents(
        q: Optional[str] = Query(default=None, max_length=160),
        document_type: Optional[Literal["regulation", "standard", "guidance"]] = None,
        jurisdiction: Optional[str] = Query(default=None, max_length=120),
        has_upcoming: Optional[bool] = Query(default=None),
        as_of: Optional[date] = Query(default=None),
        limit: int = Query(default=100, ge=1, le=200),
        offset: int = Query(default=0, ge=0, le=100000),
    ):
        return service.list_normative_documents(
            query=q,
            document_type=document_type,
            jurisdiction=jurisdiction,
            has_upcoming=has_upcoming,
            as_of_date=as_of,
            limit=limit,
            offset=offset,
        )

    @app.get(
        "/api/v1/normative-documents/{document_id}",
        tags=["standards"],
        response_model=NormativeDocumentDetailResponse,
    )
    def normative_document_detail(
        document_id: str = ApiPath(
            min_length=1,
            max_length=160,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
        version_id: Optional[str] = Query(default=None, max_length=160),
        as_of: Optional[date] = Query(default=None),
    ):
        try:
            return service.normative_document_detail(
                document_id,
                version_id=version_id,
                as_of_date=as_of,
            )
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/normative-documents/{document_id}/clause-texts",
        tags=["standards"],
        response_model=NormativeClauseBilingualResponse,
    )
    def normative_clause_bilingual_texts(
        document_id: str = ApiPath(
            min_length=1,
            max_length=160,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
        version_id: Optional[str] = Query(default=None, max_length=160),
        as_of: Optional[date] = Query(default=None),
    ):
        try:
            return service.normative_clause_bilingual_texts(
                document_id,
                version_id=version_id,
                as_of_date=as_of,
            )
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/normative-original-assets/{asset_id}/content",
        tags=["standards"],
        response_class=FileResponse,
        responses={
            200: {
                "description": "Owner-only cached official original",
                "content": {
                    "application/pdf": {},
                    "text/plain": {},
                },
            },
            404: {"description": "Asset not found"},
            409: {"description": "Asset unavailable or integrity check failed"},
        },
    )
    def normative_original_asset_content(
        asset_id: str = ApiPath(
            min_length=8,
            max_length=120,
            pattern=r"^cworig_[A-Za-z0-9_]+$",
        ),
    ):
        try:
            asset = service.normative_original_asset_file(asset_id)
            return FileResponse(
                asset["path"],
                media_type=asset["media_type"],
                headers={
                    "Cache-Control": "private, no-store",
                    "Content-Security-Policy": "sandbox; default-src 'none'",
                    "X-Content-Type-Options": "nosniff",
                },
            )
        except Exception as error:
            _raise(error)

    @app.get(
        "/api/v1/normative-clauses/{clause_id}",
        tags=["standards"],
        response_model=NormativeClauseDetailResponse,
    )
    def normative_clause_detail(
        clause_id: str = ApiPath(
            min_length=1,
            max_length=160,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
        as_of: Optional[date] = Query(default=None),
    ):
        try:
            return service.normative_clause_detail(clause_id, as_of_date=as_of)
        except Exception as error:
            _raise(error)

    @app.get("/api/v1/system/health", tags=["system"])
    def system_health():
        return orchestrator.health()

    @app.get("/api/v1/system/connectors", tags=["system"])
    def system_connectors():
        health = orchestrator.health()
        return {"items": health["connectors"], "total": len(health["connectors"])}

    @app.get(
        "/api/v1/system/backup-retention",
        tags=["system"],
        response_model=BackupRetentionResponse,
    )
    def backup_retention():
        return service.backup_retention()

    @app.put(
        "/api/v1/system/backup-retention",
        tags=["system"],
        response_model=BackupRetentionResponse,
    )
    def save_backup_retention_policy(payload: BackupRetentionPolicyUpsert):
        try:
            return service.save_backup_retention_policy(**payload.model_dump())
        except ValueError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error

    @app.get(
        "/api/v1/system/runs",
        tags=["system"],
        response_model=SystemRunListResponse,
    )
    def system_runs(limit: int = Query(default=50, ge=1, le=200)):
        return service.system_runs(limit=limit)

    @app.get(
        "/api/v1/system/runs/{run_id}",
        tags=["system"],
        response_model=SystemRunDetailResponse,
    )
    def system_run_detail(
        run_id: str = ApiPath(
            min_length=26,
            max_length=26,
            pattern=r"^cwrun_[0-9a-f]{20}$",
        ),
    ):
        try:
            return service.system_run_detail(run_id)
        except Exception as error:
            _raise(error)

    if include_frontend:
        dist = runtime.root / "frontend/dist"
        assets = dist / "assets"
        app.mount(
            "/assets",
            StaticFiles(directory=assets, check_dir=False),
            name="frontend-assets",
        )

        @app.get("/", include_in_schema=False)
        @app.get("/compliance-watch/{full_path:path}", include_in_schema=False)
        def spa(full_path: str = ""):
            index = dist / "index.html"
            if not index.is_file():
                raise HTTPException(status_code=503, detail="frontend_not_built")
            return FileResponse(index)

    return app
