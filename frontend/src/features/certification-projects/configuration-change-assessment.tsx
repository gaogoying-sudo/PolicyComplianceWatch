import {
  CheckCircle2,
  ExternalLink,
  GitCompareArrows,
  History,
  ShieldAlert,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  api,
  formatDate,
  type CertificationProjectConfigurationBaselineChangeAssessmentBody,
  type CertificationProjectDetailResponse,
} from "../../api/client";
import { ErrorState } from "../../components/ui";

type Baseline = CertificationProjectDetailResponse["configuration_baselines"][number];
type ChangeAssessment = NonNullable<Baseline["current_change_assessment"]>;
type ImpactDisposition = CertificationProjectConfigurationBaselineChangeAssessmentBody["impact_disposition"];
type ImpactArea = CertificationProjectConfigurationBaselineChangeAssessmentBody["impact_areas"][number];
type EvidenceStatus = CertificationProjectConfigurationBaselineChangeAssessmentBody["evidence_refs"][number]["evidence_status"];

const dispositionOptions: Array<{ value: ImpactDisposition; label: string }> = [
  { value: "no_identified_impact", label: "未识别新增影响" },
  { value: "review_required", label: "需要进一步专业评审" },
  { value: "verification_required", label: "需要验证或补测" },
  { value: "blocked", label: "阻断，不能继续推进" },
];

const dispositionLabels = Object.fromEntries(
  dispositionOptions.map((item) => [item.value, item.label]),
) as Record<ImpactDisposition, string>;

const impactAreaOptions: Array<{ value: ImpactArea; label: string }> = [
  { value: "market_standard", label: "市场 / 标准" },
  { value: "hardware", label: "硬件" },
  { value: "structure", label: "结构" },
  { value: "software", label: "软件" },
  { value: "bom_component", label: "BOM / 关键件" },
  { value: "cable_accessory", label: "线束 / 附件" },
  { value: "label_manual", label: "标签 / 说明书" },
  { value: "sample_test", label: "样机 / 测试" },
  { value: "report_certificate", label: "报告 / 证书" },
  { value: "production_consistency", label: "量产一致性" },
];

const impactAreaLabels = Object.fromEntries(
  impactAreaOptions.map((item) => [item.value, item.label]),
) as Record<ImpactArea, string>;

function dispositionTone(disposition: ImpactDisposition) {
  if (disposition === "no_identified_impact") return "success";
  if (disposition === "blocked") return "critical";
  return "warning";
}

function ChangeAssessmentSummary({ assessment }: { assessment: ChangeAssessment }) {
  return (
    <section className={`project-configuration-change-summary is-${assessment.impact_disposition}`}>
      <header>
        <span>
          <GitCompareArrows />
          <strong>v{assessment.from_version_no} → v{assessment.to_version_no} 人工影响说明</strong>
        </span>
        <span className={`badge badge--${dispositionTone(assessment.impact_disposition)}`}>
          {dispositionLabels[assessment.impact_disposition]}
        </span>
      </header>
      <p>{assessment.change_summary}</p>
      <div className="project-configuration-change-tags">
        {assessment.impact_areas.map((area) => (
          <span key={area}>{impactAreaLabels[area as ImpactArea] ?? area}</span>
        ))}
        {assessment.affected_models.map((model) => <em key={model}>{model}</em>)}
      </div>
      <div className="project-configuration-change-plan">
        <strong>验证 / 跟进计划</strong>
        <p>{assessment.verification_plan}</p>
      </div>
      <div className="project-configuration-change-evidence">
        {assessment.evidence_refs.map((evidence) => (
          <a
            key={evidence.source_url ?? evidence.label}
            href={evidence.source_url ?? undefined}
            target="_blank"
            rel="noreferrer"
          >
            <ExternalLink />{evidence.label} · {evidence.evidence_status}
          </a>
        ))}
      </div>
      <small>
        {assessment.assessed_by} · {assessment.professional_role} · 评估修订 v{assessment.current_version} · {formatDate(assessment.updated_at)}
      </small>
      <details>
        <summary><History />本过渡不可变履历 · {assessment.versions.length}</summary>
        <ol>
          {assessment.versions.map((version) => (
            <li key={version.change_version_id}>
              <strong>评估 v{version.version_no} · {dispositionLabels[version.impact_disposition]}</strong>
              <span>{version.change_summary}</span>
              <small>{version.assessed_by} · {version.professional_role} · {formatDate(version.created_at)} · {version.reason}</small>
            </li>
          ))}
        </ol>
      </details>
    </section>
  );
}

export function BaselineChangeAssessment({
  projectId,
  projectUpdatedAt,
  projectStatus,
  baseline,
  isOpen,
  disabled,
  onOpen,
  onClose,
  onChanged,
}: {
  projectId: string;
  projectUpdatedAt: string;
  projectStatus: string;
  baseline: Baseline;
  isOpen: boolean;
  disabled: boolean;
  onOpen: () => void;
  onClose: (message?: string) => void;
  onChanged: (data: CertificationProjectDetailResponse) => void;
}) {
  const currentAssessment = baseline.current_change_assessment;
  const currentVersion = baseline.versions.find(
    (version) => version.version_no === baseline.current_version,
  );
  const previousVersion = baseline.versions.find(
    (version) => version.version_no === baseline.current_version - 1,
  );
  const modelOptions = useMemo(
    () => Array.from(new Set([
      ...(previousVersion?.model_scope ?? []),
      ...(currentVersion?.model_scope ?? []),
    ])),
    [currentVersion, previousVersion],
  );
  const firstEvidence = currentAssessment?.evidence_refs[0];
  const [impactDisposition, setImpactDisposition] = useState<ImpactDisposition>(
    currentAssessment?.impact_disposition ?? "review_required",
  );
  const [changeSummary, setChangeSummary] = useState(currentAssessment?.change_summary ?? "");
  const [impactAreas, setImpactAreas] = useState<ImpactArea[]>(
    (currentAssessment?.impact_areas as ImpactArea[] | undefined) ?? [],
  );
  const [affectedModels, setAffectedModels] = useState<string[]>(
    currentAssessment?.affected_models ?? [],
  );
  const [verificationPlan, setVerificationPlan] = useState(
    currentAssessment?.verification_plan ?? "",
  );
  const [sourceUrl, setSourceUrl] = useState(firstEvidence?.source_url ?? "");
  const [evidenceLabel, setEvidenceLabel] = useState(firstEvidence?.label ?? "");
  const [evidenceStatus, setEvidenceStatus] = useState<EvidenceStatus>(
    firstEvidence?.evidence_status ?? "partial",
  );
  const [evidenceNote, setEvidenceNote] = useState(firstEvidence?.note ?? "");
  const [actor, setActor] = useState(currentAssessment?.assessed_by ?? "");
  const [professionalRole, setProfessionalRole] = useState(
    currentAssessment?.professional_role ?? "",
  );
  const [reason, setReason] = useState("");
  const [versionsCompared, setVersionsCompared] = useState(false);
  const [boundaryConfirmed, setBoundaryConfirmed] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    const evidence = currentAssessment?.evidence_refs[0];
    setImpactDisposition(currentAssessment?.impact_disposition ?? "review_required");
    setChangeSummary(currentAssessment?.change_summary ?? "");
    setImpactAreas((currentAssessment?.impact_areas as ImpactArea[] | undefined) ?? []);
    setAffectedModels(currentAssessment?.affected_models ?? []);
    setVerificationPlan(currentAssessment?.verification_plan ?? "");
    setSourceUrl(evidence?.source_url ?? "");
    setEvidenceLabel(evidence?.label ?? "");
    setEvidenceStatus(evidence?.evidence_status ?? "partial");
    setEvidenceNote(evidence?.note ?? "");
    setActor(currentAssessment?.assessed_by ?? "");
    setProfessionalRole(currentAssessment?.professional_role ?? "");
    setReason("");
    setVersionsCompared(false);
    setBoundaryConfirmed(false);
    setError(null);
  }, [baseline.baseline_id, baseline.current_version, currentAssessment, modelOptions]);

  function invalidateConfirmation() {
    setVersionsCompared(false);
    setBoundaryConfirmed(false);
    setError(null);
  }

  function toggleImpactArea(area: ImpactArea) {
    setImpactAreas((current) => current.includes(area)
      ? current.filter((item) => item !== area)
      : [...current, area]);
    invalidateConfirmation();
  }

  function toggleAffectedModel(model: string) {
    setAffectedModels((current) => current.includes(model)
      ? current.filter((item) => item !== model)
      : [...current, model]);
    invalidateConfirmation();
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    if (projectStatus !== "active" || !currentVersion || !previousVersion) {
      setError(new Error("只有 active 项目的当前相邻基线版本可以记录变更影响。"));
      return;
    }
    if (changeSummary.trim().length < 8 || verificationPlan.trim().length < 8) {
      setError(new Error("变更摘要与验证计划均至少需要 8 个字符。"));
      return;
    }
    if (!impactAreas.length || !affectedModels.length) {
      setError(new Error("请至少选择一个影响范围和一个受影响型号。"));
      return;
    }
    if (actor.trim().length < 2 || professionalRole.trim().length < 2 || reason.trim().length < 4) {
      setError(new Error("请填写评估人、专业角色和至少 4 个字符的评估原因。"));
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
      setError(new Error("变更影响证据需要 HTTPS URL 和至少 2 个字符的标签。"));
      return;
    }
    if (impactDisposition === "no_identified_impact" && evidenceStatus !== "confirmed") {
      setError(new Error("“未识别新增影响”至少需要一条 confirmed 证据。"));
      return;
    }
    if (!versionsCompared || !boundaryConfirmed) {
      setError(new Error("请完成相邻版本核对与非签字/Gate 边界两项确认。"));
      return;
    }

    setPending(true);
    try {
      const updated = await api.assessCertificationProjectConfigurationBaselineChange(
        projectId,
        baseline.baseline_id,
        {
          impact_disposition: impactDisposition,
          change_summary: changeSummary.trim(),
          impact_areas: impactAreas,
          affected_models: affectedModels,
          verification_plan: verificationPlan.trim(),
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
          expected_from_content_hash: previousVersion.content_hash,
          expected_to_content_hash: currentVersion.content_hash,
          expected_assessment_version: currentAssessment?.current_version ?? 0,
          actor: actor.trim(),
          professional_role: professionalRole.trim(),
          reason: reason.trim(),
          confirm_adjacent_versions_compared: true,
          acknowledge_not_signoff_or_gate: true,
        },
      );
      onChanged(updated);
      onClose(
        `已记录 ${baseline.baseline_name} v${baseline.current_version - 1} → v${baseline.current_version} 的人工影响说明；九签字与 Gate 未改变`,
      );
    } catch (mutationError) {
      setError(mutationError);
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="project-configuration-change">
      {currentAssessment ? (
        <ChangeAssessmentSummary assessment={currentAssessment} />
      ) : baseline.current_version > 1 ? (
        <div className="project-configuration-change-pending">
          <ShieldAlert />
          <span>
            <strong>v{baseline.current_version - 1} → v{baseline.current_version} 尚无人工影响说明</strong>
            <small>系统不会用文本 Diff 自动判断法规、测试、报告或量产影响。</small>
          </span>
        </div>
      ) : null}

      {baseline.change_assessments.length ? (
        <details className="project-configuration-change-history">
          <summary><History />版本变更关系 · {baseline.change_assessments.length}</summary>
          <ol>
            {baseline.change_assessments.map((assessment) => (
              <li key={assessment.change_id}>
                <strong>v{assessment.from_version_no} → v{assessment.to_version_no} · {dispositionLabels[assessment.impact_disposition]}</strong>
                <span>{assessment.affected_models.join("、")} · {assessment.impact_areas.map((area) => impactAreaLabels[area as ImpactArea] ?? area).join("、")}</span>
                <small>{assessment.assessed_by} · 评估修订 v{assessment.current_version} · {formatDate(assessment.updated_at)}</small>
              </li>
            ))}
          </ol>
        </details>
      ) : null}

      {baseline.current_version > 1 && !isOpen ? (
        <div className="project-configuration-change-action">
          <button
            type="button"
            className="project-manage-button"
            disabled={disabled || projectStatus !== "active"}
            onClick={onOpen}
          >
            <GitCompareArrows />{currentAssessment ? "更新变更影响说明" : "评估当前版本变更"}
          </button>
        </div>
      ) : null}

      {isOpen ? (
        <form className="project-configuration-change-form" onSubmit={submit}>
          <header>
            <div>
              <strong>人工评估 v{baseline.current_version - 1} → v{baseline.current_version}</strong>
              <small>只记录相邻不可变版本之间的专业说明；不自动 Diff，不完成九签字或 Gate。</small>
            </div>
            <button type="button" className="button button--ghost" onClick={() => onClose()}>取消</button>
          </header>
          <div className="form-grid form-grid--two">
            <label className="form-field">
              <span>影响处置 *</span>
              <select value={impactDisposition} onChange={(event) => { setImpactDisposition(event.target.value as ImpactDisposition); invalidateConfirmation(); }}>
                {dispositionOptions.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
              </select>
            </label>
            <label className="form-field">
              <span>本次专业角色 *</span>
              <input required minLength={2} maxLength={160} value={professionalRole} onChange={(event) => { setProfessionalRole(event.target.value); invalidateConfirmation(); }} placeholder="例如：硬件 EMC 变更评审人" />
            </label>
          </div>
          <label className="form-field">
            <span>人工变更摘要 *</span>
            <textarea required minLength={8} maxLength={2000} value={changeSummary} onChange={(event) => { setChangeSummary(event.target.value); invalidateConfirmation(); }} placeholder="说明两个版本之间实际改变了什么、未改变什么及适用边界" />
          </label>
          <fieldset className="project-configuration-change-options">
            <legend>影响范围 *</legend>
            <div>
              {impactAreaOptions.map((option) => (
                <label key={option.value}>
                  <input type="checkbox" checked={impactAreas.includes(option.value)} onChange={() => toggleImpactArea(option.value)} />
                  <span>{option.label}</span>
                </label>
              ))}
            </div>
          </fieldset>
          <fieldset className="project-configuration-change-options">
            <legend>受影响型号 *</legend>
            <div>
              {modelOptions.map((model) => (
                <label key={model}>
                  <input type="checkbox" checked={affectedModels.includes(model)} onChange={() => toggleAffectedModel(model)} />
                  <span>{model}</span>
                </label>
              ))}
            </div>
          </fieldset>
          <label className="form-field">
            <span>验证 / 跟进计划 *</span>
            <textarea required minLength={8} maxLength={2000} value={verificationPlan} onChange={(event) => { setVerificationPlan(event.target.value); invalidateConfirmation(); }} placeholder="说明需要的专业评审、验证、补测、报告更新或量产核对" />
          </label>
          <div className="project-configuration-review-evidence">
            <strong>对象级 HTTPS 证据 *</strong>
            <div className="form-grid form-grid--two">
              <label className="form-field"><span>证据 URL</span><input type="url" required value={sourceUrl} onChange={(event) => { setSourceUrl(event.target.value); invalidateConfirmation(); }} placeholder="https://…/controlled-change-evidence" /></label>
              <label className="form-field"><span>证据标签</span><input required minLength={2} maxLength={300} value={evidenceLabel} onChange={(event) => { setEvidenceLabel(event.target.value); invalidateConfirmation(); }} placeholder="说明该链接证明什么" /></label>
            </div>
            <div className="form-grid form-grid--two">
              <label className="form-field"><span>证据状态</span><select value={evidenceStatus} onChange={(event) => { setEvidenceStatus(event.target.value as EvidenceStatus); invalidateConfirmation(); }}><option value="confirmed">已确认</option><option value="partial">部分佐证</option><option value="candidate">候选</option></select></label>
              <label className="form-field"><span>最小定位备注</span><input maxLength={500} value={evidenceNote} onChange={(event) => { setEvidenceNote(event.target.value); invalidateConfirmation(); }} placeholder="页码、章节或受控版本定位" /></label>
            </div>
          </div>
          <div className="form-grid form-grid--two">
            <label className="form-field"><span>评估人 / 操作人 *</span><input required minLength={2} maxLength={120} value={actor} onChange={(event) => { setActor(event.target.value); invalidateConfirmation(); }} /><small>本机审计标签，不是 SSO 或法定电子签名。</small></label>
            <label className="form-field"><span>评估原因 *</span><input required minLength={4} maxLength={1000} value={reason} onChange={(event) => { setReason(event.target.value); invalidateConfirmation(); }} placeholder="说明本次新增或修订评估的原因" /></label>
          </div>
          <label className="project-control-confirm">
            <input type="checkbox" checked={versionsCompared} onChange={(event) => setVersionsCompared(event.target.checked)} />
            <span><strong>我确认已逐项核对相邻两个不可变基线版本</strong><small>包括人工配置项、型号范围、来源快照和受控 BOM / 图纸 / 软件版本。</small></span>
          </label>
          <label className="project-control-confirm">
            <input type="checkbox" checked={boundaryConfirmed} onChange={(event) => setBoundaryConfirmed(event.target.checked)} />
            <span><strong>我确认该影响说明不是九签字、Gate 批准或量产放行</strong><small>需要的技术签字和 Gate 决定仍须在独立受控动作中完成。</small></span>
          </label>
          {error ? <ErrorState error={error} /> : null}
          <footer>
            <button className="button button--primary" disabled={pending || !versionsCompared || !boundaryConfirmed}>
              <CheckCircle2 />{pending ? "正在记录…" : currentAssessment ? "追加评估修订" : "记录人工影响说明"}
            </button>
            <span>项目令牌 {formatDate(projectUpdatedAt)} · 评估版本 {currentAssessment?.current_version ?? 0}</span>
          </footer>
        </form>
      ) : null}
    </div>
  );
}
