import {
  Boxes,
  CheckCircle2,
  ExternalLink,
  FileText,
  History,
  Link2,
  PencilLine,
  Plus,
  ShieldCheck,
  Trash2,
  TriangleAlert,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  api,
  formatDate,
  type CertificationProjectConfigurationBaselineCreateBody,
  type CertificationProjectConfigurationBaselineTechnicalReviewBody,
  type CertificationProjectDetailResponse,
} from "../../api/client";
import { EmptyState, ErrorState } from "../../components/ui";
import { BaselineChangeAssessment } from "./configuration-change-assessment";
import { ConfigurationSignoffSupport } from "./configuration-signoff-support";

type Baseline = CertificationProjectDetailResponse["configuration_baselines"][number];
type RecordEvidence = CertificationProjectDetailResponse["structured_record_evidence"][number];
type BaselineItemInput = CertificationProjectConfigurationBaselineCreateBody["items"][number];
type ControlledArtifactInput = NonNullable<
  CertificationProjectConfigurationBaselineCreateBody["controlled_artifacts"]
>[number];
type Category = BaselineItemInput["category"];
type ArtifactKind = ControlledArtifactInput["artifact_kind"];
type ReviewStatus = CertificationProjectConfigurationBaselineCreateBody["review_status"];
type TechnicalReviewDecision = CertificationProjectConfigurationBaselineTechnicalReviewBody["decision"];
type EvidenceStatus = CertificationProjectConfigurationBaselineTechnicalReviewBody["evidence_refs"][number]["evidence_status"];

type EditableItem = Omit<BaselineItemInput, "snapshot_ids"> & {
  localKey: string;
  snapshot_ids: string[];
};

type EditableArtifact = ControlledArtifactInput & {
  localKey: string;
};

const categoryOptions: Array<{ value: Category; label: string }> = [
  { value: "hardware", label: "硬件" },
  { value: "structure", label: "结构" },
  { value: "software", label: "软件" },
  { value: "bom", label: "BOM" },
  { value: "cable", label: "线束" },
  { value: "accessory", label: "附件" },
  { value: "label", label: "标签" },
  { value: "other", label: "其他" },
];

const categoryLabels = Object.fromEntries(
  categoryOptions.map((item) => [item.value, item.label]),
) as Record<Category, string>;

const artifactKindOptions: Array<{ value: ArtifactKind; label: string }> = [
  { value: "bom", label: "受控 BOM" },
  { value: "drawing", label: "受控图纸" },
  { value: "software", label: "受控软件版本" },
];

const artifactKindLabels = Object.fromEntries(
  artifactKindOptions.map((item) => [item.value, item.label]),
) as Record<ArtifactKind, string>;

const controlledArtifactStateLabels: Record<Baseline["controlled_artifact_state"], string> = {
  unlinked: "未关联受控资料",
  ready: "受控资料已确认",
  partial: "受控资料待确认",
};

const evidenceStateLabels: Record<Baseline["evidence_state"], string> = {
  unlinked: "未关联来源快照",
  ready: "当前证据可回放",
  partial: "部分来源已失效",
  stale: "来源已失效",
};

function evidenceTone(state: Baseline["evidence_state"]) {
  if (state === "ready") return "success";
  if (state === "unlinked") return "neutral";
  return "critical";
}

function newItem(sequence: number): EditableItem {
  return {
    localKey: `baseline-item-${sequence}`,
    category: "hardware",
    item_name: "",
    declared_value: "",
    note: "",
    snapshot_ids: [],
  };
}

function newControlledArtifact(sequence: number): EditableArtifact {
  return {
    localKey: `controlled-artifact-${sequence}`,
    artifact_kind: "bom",
    document_title: "",
    document_identifier: "",
    revision: "",
    source_url: "",
    evidence_status: "candidate",
    applicability_note: "",
  };
}

function BaselineTechnicalReviewForm({
  projectId,
  projectUpdatedAt,
  baseline,
  onChanged,
  onClose,
}: {
  projectId: string;
  projectUpdatedAt: string;
  baseline: Baseline;
  onChanged: (data: CertificationProjectDetailResponse) => void;
  onClose: (message?: string) => void;
}) {
  const currentReview = baseline.technical_review;
  const firstEvidence = currentReview?.evidence_refs[0];
  const [decision, setDecision] = useState<TechnicalReviewDecision>(
    currentReview?.decision ?? "accepted",
  );
  const [conclusion, setConclusion] = useState(currentReview?.conclusion ?? "");
  const [sourceUrl, setSourceUrl] = useState(firstEvidence?.source_url ?? "");
  const [evidenceLabel, setEvidenceLabel] = useState(firstEvidence?.label ?? "");
  const [evidenceStatus, setEvidenceStatus] = useState<EvidenceStatus>(
    firstEvidence?.evidence_status ?? "confirmed",
  );
  const [evidenceNote, setEvidenceNote] = useState(firstEvidence?.note ?? "");
  const [actor, setActor] = useState(currentReview?.reviewed_by ?? "");
  const [professionalRole, setProfessionalRole] = useState(
    currentReview?.professional_role ?? "",
  );
  const [reason, setReason] = useState("");
  const [responsibilityConfirmed, setResponsibilityConfirmed] = useState(false);
  const [identityBoundaryConfirmed, setIdentityBoundaryConfirmed] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);

  function invalidateConfirmation() {
    setResponsibilityConfirmed(false);
    setIdentityBoundaryConfirmed(false);
    setError(null);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    if (
      baseline.review_status !== "ready_for_review" ||
      baseline.evidence_state !== "ready" ||
      baseline.controlled_artifact_state !== "ready"
    ) {
      setError(new Error("只有记录快照和受控工程资料均可回放的待复核基线可以记录专业复核。"));
      return;
    }
    if (conclusion.trim().length < 8) {
      setError(new Error("专业复核结论至少需要 8 个字符。"));
      return;
    }
    if (actor.trim().length < 2 || professionalRole.trim().length < 2 || reason.trim().length < 4) {
      setError(new Error("请填写复核人、本次专业角色和至少 4 个字符的原因。"));
      return;
    }
    let parsed: URL;
    try {
      parsed = new URL(sourceUrl.trim());
    } catch {
      setError(new Error("请输入有效的 HTTPS 对象级证据链接。"));
      return;
    }
    if (parsed.protocol !== "https:" || evidenceLabel.trim().length < 2) {
      setError(new Error("专业复核证据需要 HTTPS URL 和至少 2 个字符的标签。"));
      return;
    }
    if (decision === "accepted" && evidenceStatus !== "confirmed") {
      setError(new Error("接受配置基线至少需要一条 confirmed 证据引用。"));
      return;
    }
    if (!responsibilityConfirmed || !identityBoundaryConfirmed) {
      setError(new Error("请完成专业责任和本机身份边界两项显式确认。"));
      return;
    }

    setPending(true);
    try {
      const updated = await api.reviewCertificationProjectConfigurationBaseline(
        projectId,
        baseline.baseline_id,
        {
          decision,
          conclusion: conclusion.trim(),
          evidence_refs: [
            {
              source_kind: "https",
              source_ref: "",
              source_url: sourceUrl.trim(),
              source_version: "",
              label: evidenceLabel.trim(),
              evidence_status: evidenceStatus,
              note: evidenceNote.trim(),
            },
          ],
          expected_project_updated_at: projectUpdatedAt,
          expected_baseline_version: baseline.current_version,
          expected_review_version: currentReview?.current_version ?? 0,
          actor: actor.trim(),
          professional_role: professionalRole.trim(),
          reason: reason.trim(),
          confirm_professional_responsibility: true,
          acknowledge_local_audit_label_only: true,
        },
      );
      onChanged(updated);
      onClose(
        `已记录 ${baseline.baseline_name} 的专业${decision === "accepted" ? "接受" : "驳回"}复核；九签字与 Gate 未改变`,
      );
    } catch (mutationError) {
      setError(mutationError);
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="project-configuration-review-form" onSubmit={submit}>
      <header>
        <div>
          <strong>专业复核 · 绑定基线 v{baseline.current_version}</strong>
          <small>结论只对当前不可变版本和当前来源证据有效；修订或证据失效后自动变为 stale。</small>
        </div>
        <button type="button" className="button button--ghost" onClick={() => onClose()}>取消</button>
      </header>
      <div className="form-grid form-grid--two">
        <label className="form-field">
          <span>复核决定 *</span>
          <select value={decision} onChange={(event) => { setDecision(event.target.value as TechnicalReviewDecision); invalidateConfirmation(); }}>
            <option value="accepted">专业接受</option>
            <option value="rejected">驳回并要求修订</option>
          </select>
        </label>
        <label className="form-field">
          <span>本次专业角色 *</span>
          <input required minLength={2} maxLength={160} value={professionalRole} onChange={(event) => { setProfessionalRole(event.target.value); invalidateConfirmation(); }} placeholder="例如：硬件安规责任人" />
        </label>
      </div>
      <label className="form-field">
        <span>复核结论 *</span>
        <textarea required minLength={8} maxLength={2000} value={conclusion} onChange={(event) => { setConclusion(event.target.value); invalidateConfirmation(); }} placeholder="说明核对范围、结论、适用边界和仍需跟进的事项" />
      </label>
      <div className="project-configuration-review-evidence">
        <strong>对象级 HTTPS 证据 *</strong>
        <div className="form-grid form-grid--two">
          <label className="form-field"><span>证据 URL</span><input type="url" required value={sourceUrl} onChange={(event) => { setSourceUrl(event.target.value); invalidateConfirmation(); }} placeholder="https://…/controlled-document" /></label>
          <label className="form-field"><span>证据标签</span><input required minLength={2} maxLength={300} value={evidenceLabel} onChange={(event) => { setEvidenceLabel(event.target.value); invalidateConfirmation(); }} placeholder="说明该链接证明什么" /></label>
        </div>
        <div className="form-grid form-grid--two">
          <label className="form-field"><span>证据状态</span><select value={evidenceStatus} onChange={(event) => { setEvidenceStatus(event.target.value as EvidenceStatus); invalidateConfirmation(); }}><option value="confirmed">已确认</option><option value="partial">部分佐证</option><option value="candidate">候选</option></select></label>
          <label className="form-field"><span>最小定位备注</span><input maxLength={500} value={evidenceNote} onChange={(event) => { setEvidenceNote(event.target.value); invalidateConfirmation(); }} placeholder="页码、章节或受控版本定位" /></label>
        </div>
      </div>
      <div className="form-grid form-grid--two">
        <label className="form-field"><span>复核人 / 操作人 *</span><input required minLength={2} maxLength={120} value={actor} onChange={(event) => { setActor(event.target.value); invalidateConfirmation(); }} /><small>本机审计标签，必须由实际责任人本人操作。</small></label>
        <label className="form-field"><span>复核原因 *</span><input required minLength={4} maxLength={1000} value={reason} onChange={(event) => { setReason(event.target.value); invalidateConfirmation(); }} placeholder="说明本次复核或改判原因" /></label>
      </div>
      <label className="project-control-confirm">
        <input type="checkbox" checked={responsibilityConfirmed} onChange={(event) => setResponsibilityConfirmed(event.target.checked)} />
        <span><strong>我确认由相应专业责任人核对当前基线版本、证据与适用范围</strong><small>专业接受不自动完成九个技术签字点，也不批准任何 Gate。</small></span>
      </label>
      <label className="project-control-confirm">
        <input type="checkbox" checked={identityBoundaryConfirmed} onChange={(event) => setIdentityBoundaryConfirmed(event.target.checked)} />
        <span><strong>我确认本机操作人标签不是 SSO、密码学或法定电子签名</strong><small>在身份授权能力建立前，该记录只作为 owner-only 本机复核履历。</small></span>
      </label>
      {error ? <ErrorState error={error} /> : null}
      <footer>
        <button className="button button--primary" disabled={pending || !responsibilityConfirmed || !identityBoundaryConfirmed}>
          <ShieldCheck size={16} />{pending ? "正在记录…" : "记录专业复核"}
        </button>
        <span>项目令牌 {formatDate(projectUpdatedAt)} · 复核版本 {currentReview?.current_version ?? 0}</span>
      </footer>
    </form>
  );
}

export function ProjectConfigurationBaselines({
  projectId,
  projectUpdatedAt,
  projectModels,
  projectStatus,
  baselines,
  summary,
  recordEvidence,
  signoffs,
  onChanged,
}: {
  projectId: string;
  projectUpdatedAt: string;
  projectModels: string[];
  projectStatus: string;
  baselines: CertificationProjectDetailResponse["configuration_baselines"];
  summary: CertificationProjectDetailResponse["configuration_baseline_summary"];
  recordEvidence: CertificationProjectDetailResponse["structured_record_evidence"];
  signoffs: CertificationProjectDetailResponse["technical_signoffs"];
  onChanged: (data: CertificationProjectDetailResponse) => void;
}) {
  const [formOpen, setFormOpen] = useState(false);
  const [editingBaselineId, setEditingBaselineId] = useState("");
  const [reviewingBaselineId, setReviewingBaselineId] = useState("");
  const [assessingBaselineId, setAssessingBaselineId] = useState("");
  const [supportingBaselineId, setSupportingBaselineId] = useState("");
  const [baselineName, setBaselineName] = useState("");
  const [modelScope, setModelScope] = useState<string[]>([]);
  const [reviewStatus, setReviewStatus] = useState<ReviewStatus>("draft");
  const [items, setItems] = useState<EditableItem[]>([newItem(1)]);
  const [nextItemSequence, setNextItemSequence] = useState(2);
  const [controlledArtifacts, setControlledArtifacts] = useState<EditableArtifact[]>([]);
  const [nextArtifactSequence, setNextArtifactSequence] = useState(1);
  const [actor, setActor] = useState("");
  const [reason, setReason] = useState("");
  const [valuesManuallyEntered, setValuesManuallyEntered] = useState(false);
  const [controlledArtifactsReviewed, setControlledArtifactsReviewed] = useState(false);
  const [notTechnicalRelease, setNotTechnicalRelease] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [receipt, setReceipt] = useState("");

  const adoptedSnapshots = useMemo(
    () => recordEvidence.filter(
      (item) => item.is_current && item.decision_state === "adopted",
    ),
    [recordEvidence],
  );
  const editingBaseline = baselines.find(
    (baseline) => baseline.baseline_id === editingBaselineId,
  );

  useEffect(() => {
    setFormOpen(false);
    setEditingBaselineId("");
    setReviewingBaselineId("");
    setAssessingBaselineId("");
    setSupportingBaselineId("");
    setReceipt("");
    setError(null);
  }, [projectId]);

  function invalidateConfirmation() {
    setValuesManuallyEntered(false);
    setControlledArtifactsReviewed(false);
    setNotTechnicalRelease(false);
    setError(null);
    setReceipt("");
  }

  function resetForm() {
    setEditingBaselineId("");
    setBaselineName("");
    setModelScope([]);
    setReviewStatus("draft");
    setItems([newItem(1)]);
    setNextItemSequence(2);
    setControlledArtifacts([]);
    setNextArtifactSequence(1);
    setActor("");
    setReason("");
    setValuesManuallyEntered(false);
    setControlledArtifactsReviewed(false);
    setNotTechnicalRelease(false);
    setError(null);
  }

  function openCreate() {
    resetForm();
    setFormOpen(true);
    setReceipt("");
  }

  function openTechnicalReview(baseline: Baseline) {
    setReviewingBaselineId(baseline.baseline_id);
    setError(null);
    setReceipt("");
  }

  function closeTechnicalReview(message?: string) {
    setReviewingBaselineId("");
    if (message) setReceipt(message);
  }

  function openChangeAssessment(baseline: Baseline) {
    setAssessingBaselineId(baseline.baseline_id);
    setError(null);
    setReceipt("");
  }

  function closeChangeAssessment(message?: string) {
    setAssessingBaselineId("");
    if (message) setReceipt(message);
  }

  function openSignoffSupport(baseline: Baseline) {
    setSupportingBaselineId(baseline.baseline_id);
    setError(null);
    setReceipt("");
  }

  function closeSignoffSupport(message?: string) {
    setSupportingBaselineId("");
    if (message) setReceipt(message);
  }

  function openEdit(baseline: Baseline) {
    setEditingBaselineId(baseline.baseline_id);
    setBaselineName(baseline.baseline_name);
    setModelScope([...baseline.model_scope]);
    setReviewStatus(baseline.review_status);
    setItems(
      baseline.items.map((item, index) => ({
        localKey: `baseline-item-edit-${index + 1}`,
        category: item.category,
        item_name: item.item_name,
        declared_value: item.declared_value,
        note: item.note,
        snapshot_ids: item.snapshot_refs
          .filter((ref) => ref.eligible)
          .map((ref) => ref.snapshot_id),
      })),
    );
    setNextItemSequence(baseline.items.length + 1);
    setControlledArtifacts(
      baseline.controlled_artifacts.map((artifact, index) => ({
        localKey: `controlled-artifact-edit-${index + 1}`,
        artifact_kind: artifact.artifact_kind,
        document_title: artifact.document_title,
        document_identifier: artifact.document_identifier,
        revision: artifact.revision,
        source_url: artifact.source_url,
        evidence_status: artifact.evidence_status,
        applicability_note: artifact.applicability_note,
      })),
    );
    setNextArtifactSequence(baseline.controlled_artifacts.length + 1);
    setActor("");
    setReason("");
    setValuesManuallyEntered(false);
    setControlledArtifactsReviewed(false);
    setNotTechnicalRelease(false);
    setError(null);
    setReceipt("");
    setFormOpen(true);
  }

  function closeForm() {
    setFormOpen(false);
    resetForm();
  }

  function toggleModel(model: string) {
    setModelScope((current) =>
      current.includes(model)
        ? current.filter((item) => item !== model)
        : [...current, model],
    );
    invalidateConfirmation();
  }

  function updateItem(localKey: string, patch: Partial<BaselineItemInput>) {
    setItems((current) => current.map((item) =>
      item.localKey === localKey ? { ...item, ...patch } : item,
    ));
    invalidateConfirmation();
  }

  function addItem() {
    if (items.length >= 30) return;
    setItems((current) => [...current, newItem(nextItemSequence)]);
    setNextItemSequence((current) => current + 1);
    invalidateConfirmation();
  }

  function removeItem(localKey: string) {
    if (items.length === 1) return;
    setItems((current) => current.filter((item) => item.localKey !== localKey));
    invalidateConfirmation();
  }

  function toggleSnapshot(localKey: string, snapshotId: string) {
    const target = items.find((item) => item.localKey === localKey);
    if (!target) return;
    updateItem(localKey, {
      snapshot_ids: target.snapshot_ids.includes(snapshotId)
        ? target.snapshot_ids.filter((item) => item !== snapshotId)
        : [...target.snapshot_ids, snapshotId],
    });
  }

  function updateControlledArtifact(
    localKey: string,
    patch: Partial<ControlledArtifactInput>,
  ) {
    setControlledArtifacts((current) => current.map((artifact) =>
      artifact.localKey === localKey ? { ...artifact, ...patch } : artifact,
    ));
    invalidateConfirmation();
  }

  function addControlledArtifact() {
    if (controlledArtifacts.length >= 20) return;
    setControlledArtifacts((current) => [
      ...current,
      newControlledArtifact(nextArtifactSequence),
    ]);
    setNextArtifactSequence((current) => current + 1);
    invalidateConfirmation();
  }

  function removeControlledArtifact(localKey: string) {
    setControlledArtifacts((current) => current.filter(
      (artifact) => artifact.localKey !== localKey,
    ));
    invalidateConfirmation();
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setReceipt("");
    const cleanedItems = items.map(({ localKey: _localKey, ...item }) => ({
      ...item,
      item_name: item.item_name.trim(),
      declared_value: item.declared_value.trim(),
      note: item.note.trim(),
    }));
    const cleanedArtifacts = controlledArtifacts.map(({
      localKey: _localKey,
      ...artifact
    }) => ({
      ...artifact,
      document_title: artifact.document_title.trim(),
      document_identifier: artifact.document_identifier.trim(),
      revision: artifact.revision.trim(),
      source_url: artifact.source_url.trim(),
      applicability_note: artifact.applicability_note.trim(),
    }));
    if (projectStatus !== "active") {
      setError(new Error("只有 active 项目可以新建或修订配置基线草稿。"));
      return;
    }
    if (baselineName.trim().length < 4 || modelScope.length === 0) {
      setError(new Error("请填写至少 4 个字符的基线名称，并选择至少一个项目型号。"));
      return;
    }
    if (cleanedItems.some((item) => item.item_name.length < 2 || !item.declared_value)) {
      setError(new Error("每个配置项都需要至少 2 个字符的名称和人工声明值。"));
      return;
    }
    if (cleanedArtifacts.some((artifact) =>
      artifact.document_title.length < 2 ||
      artifact.document_identifier.length < 2 ||
      !artifact.revision ||
      !artifact.source_url
    )) {
      setError(new Error("每份受控工程资料都需要标题、文档号、精确版本和 HTTPS 链接。"));
      return;
    }
    if (cleanedArtifacts.some((artifact) => {
      try {
        return new URL(artifact.source_url).protocol !== "https:";
      } catch {
        return true;
      }
    })) {
      setError(new Error("受控工程资料只接受有效的 HTTPS 对象级链接。"));
      return;
    }
    if (
      reviewStatus === "ready_for_review" &&
      !cleanedItems.some((item) => item.snapshot_ids.length > 0)
    ) {
      setError(new Error("标记待复核前，至少关联一份当前且已由项目采用的记录快照。"));
      return;
    }
    if (
      reviewStatus === "ready_for_review" &&
      (cleanedArtifacts.length === 0 || cleanedArtifacts.some(
        (artifact) => artifact.evidence_status !== "confirmed",
      ))
    ) {
      setError(new Error("标记待复核前，至少添加一份受控工程资料，且全部标记为 confirmed。"));
      return;
    }
    if (actor.trim().length < 2 || reason.trim().length < 4) {
      setError(new Error("需要明确操作人和至少 4 个字符的保存原因。"));
      return;
    }
    if (!valuesManuallyEntered || !controlledArtifactsReviewed || !notTechnicalRelease) {
      setError(new Error("请完成配置值、受控资料和非技术放行三项边界确认。"));
      return;
    }

    const common = {
      baseline_name: baselineName.trim(),
      model_scope: modelScope,
      review_status: reviewStatus,
      items: cleanedItems,
      controlled_artifacts: cleanedArtifacts,
      expected_project_updated_at: projectUpdatedAt,
      actor: actor.trim(),
      reason: reason.trim(),
      confirm_values_manually_entered: true as const,
      confirm_controlled_artifacts_reviewed: true as const,
      acknowledge_not_technical_release: true as const,
    };
    setPending(true);
    try {
      const updated = editingBaseline
        ? await api.updateCertificationProjectConfigurationBaseline(
          projectId,
          editingBaseline.baseline_id,
          { ...common, expected_baseline_version: editingBaseline.current_version },
        )
        : await api.createCertificationProjectConfigurationBaseline(projectId, common);
      onChanged(updated);
      setReceipt(
        editingBaseline
          ? `配置基线已追加 v${editingBaseline.current_version + 1}；历史版本未覆盖`
          : "配置基线草稿 v1 已建立；未产生技术放行或外部写入",
      );
      setFormOpen(false);
      resetForm();
    } catch (mutationError) {
      setError(mutationError);
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="panel project-configuration-panel">
      <div className="panel__header">
        <div>
          <h2>产品配置基线</h2>
          <p>人工记录项目型号对应的硬件、结构、软件、BOM、线束、附件与标签；来源快照只作回放引用，不自动填值。</p>
        </div>
        <button
          className="button button--ghost"
          type="button"
          disabled={projectStatus !== "active" || formOpen || Boolean(reviewingBaselineId) || Boolean(assessingBaselineId) || Boolean(supportingBaselineId)}
          onClick={openCreate}
        >
          <Plus size={15} />新建草稿
        </button>
      </div>

      <div className="project-configuration-boundary">
        <ShieldCheck />
        <span>
          <strong>人工草稿、受控工程资料与专业复核分层，仍不是技术放行</strong>
          <small>BOM、图纸和软件资料绑定精确版本与当前基线；不自动完成九签字或批准 Gate，每次修订后必须重新复核。</small>
        </span>
        <div>
          <em>{summary.total} 条基线</em>
          <em>{summary.controlled_artifact_refs} 份当前受控资料</em>
          <em>{summary.ready_for_review} 条待复核</em>
          {summary.pending_technical_review ? <em>{summary.pending_technical_review} 条待专业复核</em> : null}
          {summary.accepted_current ? <em>{summary.accepted_current} 条当前已接受</em> : null}
          {summary.rejected_current ? <em>{summary.rejected_current} 条当前已驳回</em> : null}
          {summary.review_stale ? <em>{summary.review_stale} 条复核已失效</em> : null}
          {summary.stale_or_partial ? <em>{summary.stale_or_partial} 条证据失效</em> : null}
          {summary.pending_current_transition ? <em>{summary.pending_current_transition} 条当前变更待评估</em> : null}
          {summary.current_followup_required ? <em>{summary.current_followup_required} 条变更需跟进</em> : null}
        </div>
      </div>

      {receipt ? (
        <div className="inline-receipt" role="status" aria-live="polite">
          <CheckCircle2 />
          <div><strong>{receipt}</strong><span>项目并发令牌已更新；上游写入与外部发送均为 0。</span></div>
        </div>
      ) : null}

      {baselines.length ? (
        <div className="project-configuration-list">
          {baselines.map((baseline) => (
            <article key={baseline.baseline_id}>
              <header>
                <div>
                  <span className="project-configuration-icon"><Boxes /></span>
                  <span>
                    <strong>{baseline.baseline_name}</strong>
                    <small>{baseline.model_scope.join("、")} · 当前 v{baseline.current_version}</small>
                  </span>
                </div>
                <div>
                  <span className={`badge badge--${baseline.review_status === "ready_for_review" ? "warning" : "neutral"}`}>
                    {baseline.review_status === "ready_for_review" ? "待责任人复核" : "草稿"}
                  </span>
                  <span className={`badge badge--${evidenceTone(baseline.evidence_state)}`}>
                    {evidenceStateLabels[baseline.evidence_state]}
                  </span>
                  <span className={`badge badge--${baseline.controlled_artifact_state === "ready" ? "success" : baseline.controlled_artifact_state === "partial" ? "warning" : "neutral"}`}>
                    {controlledArtifactStateLabels[baseline.controlled_artifact_state]}
                  </span>
                  {baseline.technical_review ? (
                    <span className={`badge badge--${baseline.technical_review.binding_state === "stale" ? "critical" : baseline.technical_review.decision === "accepted" ? "success" : "warning"}`}>
                      {baseline.technical_review.binding_state === "stale"
                        ? "专业复核已失效"
                        : baseline.technical_review.decision === "accepted"
                          ? "专业复核已接受"
                          : "专业复核已驳回"}
                    </span>
                  ) : null}
                </div>
              </header>
              {baseline.evidence_state === "partial" || baseline.evidence_state === "stale" ? (
                <div className="project-configuration-stale">
                  <TriangleAlert />
                  <span>关联快照已被驳回或更正；原版本保留，但必须修订并重新核对后才能恢复当前证据状态。</span>
                </div>
              ) : null}
              <div className="project-configuration-items">
                {baseline.items.map((item) => (
                  <div key={item.item_id}>
                    <span className="badge badge--neutral">{categoryLabels[item.category]}</span>
                    <strong>{item.item_name}</strong>
                    <p>{item.declared_value}</p>
                    {item.note ? <small>{item.note}</small> : null}
                    {item.snapshot_refs.length ? (
                      <span className="project-configuration-ref">
                        <Link2 />{item.snapshot_refs.length} 份来源快照 · {item.snapshot_refs.every((ref) => ref.eligible) ? "当前可回放" : "需要重核"}
                      </span>
                    ) : null}
                  </div>
                ))}
              </div>
              {baseline.controlled_artifacts.length ? (
                <section className="project-configuration-artifacts">
                  <header><FileText /><strong>受控工程资料 · 绑定基线 v{baseline.current_version}</strong></header>
                  <div>
                    {baseline.controlled_artifacts.map((artifact) => (
                      <a
                        key={artifact.artifact_ref_id}
                        href={artifact.source_url}
                        target="_blank"
                        rel="noreferrer"
                      >
                        <span className={`badge badge--${artifact.evidence_status === "confirmed" ? "success" : "warning"}`}>
                          {artifactKindLabels[artifact.artifact_kind]}
                        </span>
                        <strong>{artifact.document_title}</strong>
                        <small>{artifact.document_identifier} · {artifact.revision} · {artifact.evidence_status}</small>
                        {artifact.applicability_note ? <p>{artifact.applicability_note}</p> : null}
                        <em><ExternalLink />打开对象级来源</em>
                      </a>
                    ))}
                  </div>
                </section>
              ) : null}
              <BaselineChangeAssessment
                projectId={projectId}
                projectUpdatedAt={projectUpdatedAt}
                projectStatus={projectStatus}
                baseline={baseline}
                isOpen={assessingBaselineId === baseline.baseline_id}
                disabled={formOpen || Boolean(reviewingBaselineId) || Boolean(assessingBaselineId) || Boolean(supportingBaselineId)}
                onOpen={() => openChangeAssessment(baseline)}
                onClose={closeChangeAssessment}
                onChanged={onChanged}
              />
              {baseline.technical_review ? (
                <section className={`project-configuration-review-summary ${baseline.technical_review.binding_state === "stale" ? "is-stale" : baseline.technical_review.decision === "accepted" ? "is-accepted" : "is-rejected"}`}>
                  <header>
                    <span><ShieldCheck /><strong>专业复核 v{baseline.technical_review.current_version}</strong></span>
                    <span className={`badge badge--${baseline.technical_review.binding_state === "stale" ? "critical" : baseline.technical_review.decision === "accepted" ? "success" : "warning"}`}>
                      {baseline.technical_review.binding_state === "stale" ? "需重新复核" : baseline.technical_review.decision === "accepted" ? "专业接受" : "已驳回"}
                    </span>
                  </header>
                  <p>{baseline.technical_review.conclusion}</p>
                  <small>{baseline.technical_review.reviewed_by} · {baseline.technical_review.professional_role} · 绑定基线 v{baseline.technical_review.baseline_version_no} · {formatDate(baseline.technical_review.updated_at)}</small>
                  <div>
                    {baseline.technical_review.evidence_refs.map((evidence) => (
                      <a key={evidence.source_url} href={evidence.source_url ?? undefined} target="_blank" rel="noreferrer">
                        <ExternalLink />{evidence.label} · {evidence.evidence_status}
                      </a>
                    ))}
                  </div>
                  <details>
                    <summary><History />专业复核不可变履历 · {baseline.technical_review.versions.length}</summary>
                    <ol>
                      {baseline.technical_review.versions.map((version) => (
                        <li key={version.review_version_id}>
                          <strong>复核 v{version.version_no} · {version.decision === "accepted" ? "接受" : "驳回"} · 基线 v{version.baseline_version_no}</strong>
                          <span>{version.conclusion}</span>
                          <small>{version.reviewed_by} · {version.professional_role} · {formatDate(version.created_at)} · {version.reason}</small>
                        </li>
                      ))}
                    </ol>
                  </details>
                </section>
              ) : null}
              <ConfigurationSignoffSupport
                projectId={projectId}
                projectUpdatedAt={projectUpdatedAt}
                projectStatus={projectStatus}
                baseline={baseline}
                signoffs={signoffs}
                isOpen={supportingBaselineId === baseline.baseline_id}
                disabled={formOpen || Boolean(reviewingBaselineId) || Boolean(assessingBaselineId) || Boolean(supportingBaselineId)}
                onOpen={() => openSignoffSupport(baseline)}
                onClose={closeSignoffSupport}
                onChanged={onChanged}
              />
              <footer>
                <span>{baseline.changed_by} · {formatDate(baseline.updated_at)}</span>
                <div className="project-configuration-actions">
                  <button
                    className="project-manage-button"
                    type="button"
                    disabled={projectStatus !== "active" || formOpen || Boolean(reviewingBaselineId) || Boolean(assessingBaselineId) || Boolean(supportingBaselineId) || baseline.review_status !== "ready_for_review" || baseline.evidence_state !== "ready" || baseline.controlled_artifact_state !== "ready"}
                    onClick={() => openTechnicalReview(baseline)}
                  >
                    <ShieldCheck />{baseline.technical_review ? "重新复核" : "专业复核"}
                  </button>
                  <button
                    className="project-manage-button"
                    type="button"
                    disabled={projectStatus !== "active" || formOpen || Boolean(reviewingBaselineId) || Boolean(assessingBaselineId) || Boolean(supportingBaselineId)}
                    onClick={() => openEdit(baseline)}
                  >
                    <PencilLine />修订草稿
                  </button>
                </div>
              </footer>
              {reviewingBaselineId === baseline.baseline_id ? (
                <BaselineTechnicalReviewForm
                  projectId={projectId}
                  projectUpdatedAt={projectUpdatedAt}
                  baseline={baseline}
                  onChanged={onChanged}
                  onClose={closeTechnicalReview}
                />
              ) : null}
              <details className="project-configuration-history">
                <summary><History />不可变版本履历 · {baseline.versions.length}</summary>
                <ol>
                  {baseline.versions.map((version) => (
                    <li key={version.version_id}>
                      <strong>v{version.version_no} · {version.review_status === "ready_for_review" ? "待复核" : "草稿"}</strong>
                      <span>{version.model_scope.join("、")} · {version.items.length} 个配置项 · {version.controlled_artifacts.length} 份受控资料 · {evidenceStateLabels[version.evidence_state]}</span>
                      <small>{version.changed_by} · {formatDate(version.created_at)} · {version.reason}</small>
                    </li>
                  ))}
                </ol>
              </details>
            </article>
          ))}
        </div>
      ) : !formOpen ? (
        <EmptyState
          title="尚无产品配置基线"
          body="这是首个 Phase 2 业务对象入口。请由责任人依据受控设计资料人工填写；系统不会从飞书记录快照复制或推断配置值。"
        />
      ) : null}

      {formOpen ? (
        <form className="project-configuration-form" onSubmit={submit}>
          <header>
            <div>
              <strong>{editingBaseline ? `修订 ${editingBaseline.baseline_name}` : "建立产品配置基线草稿"}</strong>
              <small>{editingBaseline ? `当前 v${editingBaseline.current_version}，保存后追加新版本` : "保存后建立 v1，不自动进入技术验收"}</small>
            </div>
            <button type="button" className="button button--ghost" onClick={closeForm}>取消</button>
          </header>

          <div className="form-grid form-grid--two">
            <label className="form-field">
              <span>配置基线名称 *</span>
              <input
                required
                minLength={4}
                maxLength={200}
                value={baselineName}
                onChange={(event) => { setBaselineName(event.target.value); invalidateConfirmation(); }}
                placeholder="例如：Model E 送测前配置"
              />
            </label>
            <label className="form-field">
              <span>复核状态 *</span>
              <select
                aria-label="配置基线复核状态"
                value={reviewStatus}
                onChange={(event) => { setReviewStatus(event.target.value as ReviewStatus); invalidateConfirmation(); }}
              >
                <option value="draft">草稿</option>
                <option value="ready_for_review" disabled={adoptedSnapshots.length === 0}>待责任人复核（需当前已采用快照）</option>
              </select>
            </label>
          </div>

          <fieldset className="project-configuration-models">
            <legend>适用项目型号 *</legend>
            <div>
              {projectModels.map((model) => (
                <label key={model}>
                  <input
                    type="checkbox"
                    aria-label={`配置基线适用型号 ${model}`}
                    checked={modelScope.includes(model)}
                    onChange={() => toggleModel(model)}
                  />
                  <span>{model}</span>
                </label>
              ))}
            </div>
            <small>只能选择当前项目建档时已确认的型号；改变项目范围需走独立流程。</small>
          </fieldset>

          <div className="project-configuration-form-items">
            <div className="project-configuration-form-items__header">
              <div><strong>人工配置项</strong><small>1–30 项；同一分类下名称不能重复。</small></div>
              <button className="button button--ghost" type="button" disabled={items.length >= 30} onClick={addItem}><Plus />添加配置项</button>
            </div>
            {items.map((item, index) => (
              <fieldset key={item.localKey} className="project-configuration-form-item">
                <legend>配置项 {index + 1}</legend>
                <button
                  type="button"
                  className="project-configuration-remove"
                  aria-label={`删除配置项 ${index + 1}`}
                  disabled={items.length === 1}
                  onClick={() => removeItem(item.localKey)}
                ><Trash2 /></button>
                <div className="form-grid form-grid--two">
                  <label className="form-field">
                    <span>分类 *</span>
                    <select
                      aria-label={`配置项 ${index + 1} 分类`}
                      value={item.category}
                      onChange={(event) => updateItem(item.localKey, { category: event.target.value as Category })}
                    >
                      {categoryOptions.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
                    </select>
                  </label>
                  <label className="form-field">
                    <span>配置项名称 *</span>
                    <input
                      required
                      minLength={2}
                      maxLength={120}
                      aria-label={`配置项 ${index + 1} 名称`}
                      value={item.item_name}
                      onChange={(event) => updateItem(item.localKey, { item_name: event.target.value })}
                      placeholder="例如：主控板版本"
                    />
                  </label>
                </div>
                <label className="form-field">
                  <span>人工声明值 *</span>
                  <input
                    required
                    maxLength={500}
                    aria-label={`配置项 ${index + 1} 人工声明值`}
                    value={item.declared_value}
                    onChange={(event) => updateItem(item.localKey, { declared_value: event.target.value })}
                    placeholder="从受控资料核对后人工输入；不会从快照自动填充"
                  />
                </label>
                <label className="form-field">
                  <span>备注</span>
                  <textarea
                    maxLength={500}
                    aria-label={`配置项 ${index + 1} 备注`}
                    value={item.note}
                    onChange={(event) => updateItem(item.localKey, { note: event.target.value })}
                    placeholder="说明适用边界、受控资料位置或待确认项"
                  />
                </label>
                <div className="project-configuration-snapshots">
                  <strong>来源快照引用（可选）</strong>
                  {adoptedSnapshots.length ? (
                    <div>
                      {adoptedSnapshots.map((snapshot: RecordEvidence) => (
                        <label key={snapshot.snapshot_id}>
                          <input
                            type="checkbox"
                            aria-label={`配置项 ${index + 1} 引用快照 ${snapshot.snapshot_id}`}
                            checked={item.snapshot_ids.includes(snapshot.snapshot_id)}
                            onChange={() => toggleSnapshot(item.localKey, snapshot.snapshot_id)}
                          />
                          <span>
                            <strong>{snapshot.source_display_name}</strong>
                            <small>{snapshot.cells.length} 个最小字段 · {formatDate(snapshot.created_at)}</small>
                          </span>
                        </label>
                      ))}
                    </div>
                  ) : (
                    <small>当前没有已由项目采用的记录快照；可以保存草稿，但不能标记为待复核。</small>
                  )}
                </div>
              </fieldset>
            ))}
          </div>

          <div className="project-configuration-form-artifacts">
            <div className="project-configuration-form-items__header">
              <div>
                <strong>受控工程资料</strong>
                <small>最多 20 份；待复核基线至少一份，且每份都必须为 confirmed。</small>
              </div>
              <button
                className="button button--ghost"
                type="button"
                disabled={controlledArtifacts.length >= 20}
                onClick={addControlledArtifact}
              ><Plus />添加受控资料</button>
            </div>
            {controlledArtifacts.length ? controlledArtifacts.map((artifact, index) => (
              <fieldset key={artifact.localKey} className="project-configuration-form-item project-configuration-form-artifact">
                <legend>受控资料 {index + 1}</legend>
                <button
                  type="button"
                  className="project-configuration-remove"
                  aria-label={`删除受控资料 ${index + 1}`}
                  onClick={() => removeControlledArtifact(artifact.localKey)}
                ><Trash2 /></button>
                <div className="form-grid form-grid--two">
                  <label className="form-field">
                    <span>资料类型 *</span>
                    <select
                      aria-label={`受控资料 ${index + 1} 类型`}
                      value={artifact.artifact_kind}
                      onChange={(event) => updateControlledArtifact(
                        artifact.localKey,
                        { artifact_kind: event.target.value as ArtifactKind },
                      )}
                    >
                      {artifactKindOptions.map((option) => (
                        <option key={option.value} value={option.value}>{option.label}</option>
                      ))}
                    </select>
                  </label>
                  <label className="form-field">
                    <span>资料标题 *</span>
                    <input
                      required
                      minLength={2}
                      maxLength={200}
                      aria-label={`受控资料 ${index + 1} 标题`}
                      value={artifact.document_title}
                      onChange={(event) => updateControlledArtifact(
                        artifact.localKey,
                        { document_title: event.target.value },
                      )}
                      placeholder="例如：Model A 受控主 BOM"
                    />
                  </label>
                </div>
                <div className="form-grid form-grid--three">
                  <label className="form-field">
                    <span>文档号 *</span>
                    <input
                      required
                      minLength={2}
                      maxLength={160}
                      aria-label={`受控资料 ${index + 1} 文档号`}
                      value={artifact.document_identifier}
                      onChange={(event) => updateControlledArtifact(
                        artifact.localKey,
                        { document_identifier: event.target.value },
                      )}
                    />
                  </label>
                  <label className="form-field">
                    <span>精确版本 *</span>
                    <input
                      required
                      maxLength={120}
                      aria-label={`受控资料 ${index + 1} 精确版本`}
                      value={artifact.revision}
                      onChange={(event) => updateControlledArtifact(
                        artifact.localKey,
                        { revision: event.target.value },
                      )}
                      placeholder="例如：REV-C / 1.4.2"
                    />
                  </label>
                  <label className="form-field">
                    <span>证据状态 *</span>
                    <select
                      aria-label={`受控资料 ${index + 1} 证据状态`}
                      value={artifact.evidence_status}
                      onChange={(event) => updateControlledArtifact(
                        artifact.localKey,
                        { evidence_status: event.target.value as ControlledArtifactInput["evidence_status"] },
                      )}
                    >
                      <option value="candidate">候选</option>
                      <option value="partial">部分佐证</option>
                      <option value="confirmed">已确认</option>
                    </select>
                  </label>
                </div>
                <label className="form-field">
                  <span>对象级 HTTPS 来源 *</span>
                  <input
                    type="url"
                    required
                    maxLength={2048}
                    aria-label={`受控资料 ${index + 1} 来源 URL`}
                    value={artifact.source_url}
                    onChange={(event) => updateControlledArtifact(
                      artifact.localKey,
                      { source_url: event.target.value },
                    )}
                    placeholder="https://…/controlled-document"
                  />
                </label>
                <label className="form-field">
                  <span>适用范围备注</span>
                  <textarea
                    maxLength={500}
                    aria-label={`受控资料 ${index + 1} 适用范围备注`}
                    value={artifact.applicability_note}
                    onChange={(event) => updateControlledArtifact(
                      artifact.localKey,
                      { applicability_note: event.target.value },
                    )}
                    placeholder="说明适用型号、部件、构建或软件边界"
                  />
                </label>
              </fieldset>
            )) : (
              <div className="project-configuration-artifact-empty">
                <FileText />
                <span><strong>当前草稿尚未绑定受控资料</strong><small>可保存为 draft；标记待复核前必须添加并确认 BOM、图纸或软件版本资料。</small></span>
              </div>
            )}
          </div>

          <div className="form-grid form-grid--two">
            <label className="form-field">
              <span>操作人 *</span>
              <input required minLength={2} maxLength={120} value={actor} onChange={(event) => { setActor(event.target.value); invalidateConfirmation(); }} />
              <small>本机审计标签，不是 SSO 或法定电子签名。</small>
            </label>
            <label className="form-field">
              <span>保存原因 *</span>
              <input required minLength={4} maxLength={1000} value={reason} onChange={(event) => { setReason(event.target.value); invalidateConfirmation(); }} />
            </label>
          </div>
          <label className="project-control-confirm">
            <input type="checkbox" checked={valuesManuallyEntered} onChange={(event) => setValuesManuallyEntered(event.target.checked)} />
            <span><strong>我确认所有配置值均由人工核对后录入</strong><small>系统没有从来源快照 cells、检索摘录或 AI 判断自动生成声明值。</small></span>
          </label>
          <label className="project-control-confirm">
            <input type="checkbox" checked={controlledArtifactsReviewed} onChange={(event) => setControlledArtifactsReviewed(event.target.checked)} />
            <span><strong>我确认受控工程资料的文档号、精确版本和适用范围已人工核对</strong><small>来源链接只建立当前基线版本的回放引用，不自动完成任何技术签字。</small></span>
          </label>
          <label className="project-control-confirm">
            <input type="checkbox" checked={notTechnicalRelease} onChange={(event) => setNotTechnicalRelease(event.target.checked)} />
            <span><strong>我确认当前基线不是技术放行或量产基线</strong><small>待复核只表示资料已整理，不批准 Gate、完成签字或证明量产一致性。</small></span>
          </label>
          {error ? <ErrorState error={error} /> : null}
          <footer>
            <button className="button button--primary" disabled={pending || !valuesManuallyEntered || !controlledArtifactsReviewed || !notTechnicalRelease}>
              {pending ? "正在保存…" : editingBaseline ? "追加基线修订" : "建立配置基线草稿"}
            </button>
            <span>项目令牌 {formatDate(projectUpdatedAt)}</span>
          </footer>
        </form>
      ) : null}
    </section>
  );
}
