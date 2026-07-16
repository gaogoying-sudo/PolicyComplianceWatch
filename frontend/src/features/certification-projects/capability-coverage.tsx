import { CheckCircle2, Save, ShieldAlert, X } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import {
  api,
  formatDate,
  type CertificationProjectDetailResponse,
  type CertificationProjectSignoffCapabilityCoverageBody,
} from "../../api/client";
import { ErrorState } from "../../components/ui";

type Signoff = CertificationProjectDetailResponse["technical_signoffs"][number];
type Coverage = NonNullable<Signoff["capability_coverage"]>;
type Disposition = CertificationProjectSignoffCapabilityCoverageBody["coverage_disposition"];

const dispositionLabels: Record<Disposition, string> = {
  internal_covered: "内部已覆盖",
  external_support_required: "需要外部支持",
  capability_gap: "当前能力缺口",
};

type Draft = {
  coverage_disposition: Disposition;
  external_support_party: string;
  coverage_scope: string;
  gap_summary: string;
  action_owner: string;
  next_action: string;
  escalation_trigger: string;
  target_date: string;
  actor: string;
  reason: string;
};

function draftFromCoverage(coverage: Signoff["capability_coverage"]): Draft {
  return {
    coverage_disposition: coverage?.coverage_disposition ?? "capability_gap",
    external_support_party: coverage?.external_support_party ?? "",
    coverage_scope: coverage?.coverage_scope ?? "",
    gap_summary: coverage?.gap_summary ?? "",
    action_owner: coverage?.action_owner ?? "",
    next_action: coverage?.next_action ?? "",
    escalation_trigger: coverage?.escalation_trigger ?? "",
    target_date: coverage?.target_date ?? "",
    actor: coverage?.assessed_by ?? "",
    reason: "",
  };
}

function coverageBadge(coverage: Signoff["capability_coverage"]) {
  if (!coverage) return <span className="badge badge--neutral">能力未评估</span>;
  if (coverage.binding_state === "stale") return <span className="badge badge--critical">覆盖评估已失效</span>;
  const tone = coverage.coverage_disposition === "internal_covered"
    ? "success"
    : coverage.coverage_disposition === "external_support_required"
      ? "warning"
      : "critical";
  return <span className={`badge badge--${tone}`}>{dispositionLabels[coverage.coverage_disposition]}</span>;
}

export function CapabilityCoverageBadge({ coverage }: { coverage: Signoff["capability_coverage"] }) {
  return coverageBadge(coverage);
}

export function ProjectSignoffCapabilityCoverage({
  projectId,
  projectUpdatedAt,
  signoff,
  onChanged,
  onClose,
}: {
  projectId: string;
  projectUpdatedAt: string;
  signoff: Signoff;
  onChanged: (data: CertificationProjectDetailResponse) => void;
  onClose: () => void;
}) {
  const [draft, setDraft] = useState(() => draftFromCoverage(signoff.capability_coverage));
  const [scopeConfirmed, setScopeConfirmed] = useState(false);
  const [boundaryConfirmed, setBoundaryConfirmed] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [receipt, setReceipt] = useState("");
  const coverage = signoff.capability_coverage;
  const canMarkInternal = Boolean(signoff.signer && signoff.professional_role && signoff.backup_signer);

  useEffect(() => {
    setDraft(draftFromCoverage(signoff.capability_coverage));
    setScopeConfirmed(false);
    setBoundaryConfirmed(false);
    setError(null);
    setReceipt("");
  }, [signoff.signoff_code]);

  function update<K extends keyof Draft>(key: K, value: Draft[K]) {
    setDraft((current) => ({
      ...current,
      [key]: value,
      ...(key === "coverage_disposition" && value !== "external_support_required"
        ? { external_support_party: "" }
        : {}),
    }));
    setScopeConfirmed(false);
    setBoundaryConfirmed(false);
    setReceipt("");
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!scopeConfirmed || !boundaryConfirmed) {
      setError(new Error("请完成能力覆盖范围与非放行边界的两项确认。"));
      return;
    }
    if (draft.coverage_disposition === "internal_covered" && !canMarkInternal) {
      setError(new Error("内部已覆盖需要先分配签字人、专业角色和备份人。"));
      return;
    }
    setPending(true);
    setError(null);
    setReceipt("");
    try {
      const updated = await api.assessCertificationProjectSignoffCapabilityCoverage(
        projectId,
        signoff.signoff_code,
        {
          ...draft,
          expected_project_updated_at: projectUpdatedAt,
          expected_signoff_updated_at: signoff.updated_at,
          expected_coverage_version: coverage?.current_version ?? 0,
          confirm_coverage_scope_and_assignment: true,
          acknowledge_plan_not_signoff_or_outreach: true,
        },
      );
      onChanged(updated);
      setReceipt(`已记录“${signoff.signoff_label}”能力覆盖评估；签字、Gate 与外部联系均未改变`);
    } catch (mutationError) {
      setError(mutationError);
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="project-control-form project-capability-form" onSubmit={submit}>
      <header>
        <div>
          <strong>{signoff.signoff_label} · 能力覆盖</strong>
          <span>独立记录内部覆盖、外部支持候选或能力缺口；不改变责任分配与正式签字。</span>
        </div>
        <button type="button" className="icon-button" aria-label="关闭能力覆盖评估" onClick={onClose}><X size={16} /></button>
      </header>

      <div className="project-capability-current">
        <ShieldAlert size={17} />
        <div>
          <strong>{coverage ? `当前评估 v${coverage.current_version}` : "尚未评估能力覆盖"}</strong>
          <span>{coverage?.binding_state === "stale" ? "签字责任已变化，旧评估仅供回放；必须重新核对。" : "外部支持方只是一项候选计划，不表示已委托或已联系。"}</span>
        </div>
        {coverageBadge(coverage)}
      </div>

      <div className="form-grid form-grid--two">
        <label className="form-field">
          <span>覆盖处置 *</span>
          <select value={draft.coverage_disposition} onChange={(event) => update("coverage_disposition", event.target.value as Disposition)}>
            <option value="capability_gap">当前能力缺口</option>
            <option value="external_support_required">需要外部支持</option>
            <option value="internal_covered" disabled={!canMarkInternal}>内部已覆盖{canMarkInternal ? "" : "（需主责、角色和备份）"}</option>
          </select>
        </label>
        {draft.coverage_disposition === "external_support_required" ? (
          <label className="form-field">
            <span>外部支持方候选 *</span>
            <input required minLength={2} maxLength={200} value={draft.external_support_party} onChange={(event) => update("external_support_party", event.target.value)} placeholder="仅记录候选机构或顾问，不会自动联系" />
          </label>
        ) : (
          <div className="project-capability-assignment">
            <span>当前责任分配</span>
            <strong>{signoff.signer || "主责未分配"}</strong>
            <small>{signoff.professional_role || "专业角色未分配"} · {signoff.backup_signer || "备份人未分配"}</small>
          </div>
        )}
      </div>

      <div className="form-grid form-grid--two">
        <label className="form-field"><span>覆盖范围 *</span><textarea required minLength={8} maxLength={2000} value={draft.coverage_scope} onChange={(event) => update("coverage_scope", event.target.value)} placeholder="说明本评估覆盖的产品、阶段、专业范围和边界" /></label>
        <label className="form-field"><span>能力限制或缺口 *</span><textarea required minLength={4} maxLength={2000} value={draft.gap_summary} onChange={(event) => update("gap_summary", event.target.value)} placeholder="说明尚未覆盖的能力、限制或依赖条件" /></label>
      </div>

      <div className="form-grid form-grid--two">
        <label className="form-field"><span>行动责任人 *</span><input required minLength={2} maxLength={160} value={draft.action_owner} onChange={(event) => update("action_owner", event.target.value)} /></label>
        <label className="form-field"><span>目标日期</span><input type="date" value={draft.target_date} onChange={(event) => update("target_date", event.target.value)} /></label>
      </div>
      <div className="form-grid form-grid--two">
        <label className="form-field"><span>下一动作 *</span><textarea required minLength={4} maxLength={1000} value={draft.next_action} onChange={(event) => update("next_action", event.target.value)} placeholder="例如：确认内部备份人，或经批准后获取机构书面支持范围" /></label>
        <label className="form-field"><span>升级触发 *</span><textarea required minLength={4} maxLength={1000} value={draft.escalation_trigger} onChange={(event) => update("escalation_trigger", event.target.value)} placeholder="说明何时必须升级给管理层或外部专业支持" /></label>
      </div>
      <div className="form-grid form-grid--two">
        <label className="form-field"><span>评估人 *</span><input required minLength={2} maxLength={120} value={draft.actor} onChange={(event) => update("actor", event.target.value)} /><small>仅为本机审计标签，不是 SSO 或电子签名。</small></label>
        <label className="form-field"><span>本次评估原因 *</span><input required minLength={4} maxLength={1000} value={draft.reason} onChange={(event) => update("reason", event.target.value)} /></label>
      </div>

      <label className="project-control-confirm"><input type="checkbox" checked={scopeConfirmed} onChange={(event) => setScopeConfirmed(event.target.checked)} /><span><strong>我已核对当前责任分配、覆盖范围和能力限制</strong><small>系统不会从群聊、人员资料或历史项目自动推断能力覆盖。</small></span></label>
      <label className="project-control-confirm"><input type="checkbox" checked={boundaryConfirmed} onChange={(event) => setBoundaryConfirmed(event.target.checked)} /><span><strong>我确认本评估不完成技术签字、不批准 Gate，也不联系外部机构</strong><small>正式签字、Gate 决定和任何外联仍须走各自独立的受控动作。</small></span></label>

      {coverage?.versions.length ? (
        <details className="project-capability-history">
          <summary>不可变评估履历 · {coverage.versions.length} 个版本</summary>
          <div>{coverage.versions.map((version: Coverage["versions"][number]) => (
            <article key={version.coverage_version_id}>
              <strong>v{version.version_no} · {dispositionLabels[version.coverage_disposition]}</strong>
              <span>{version.coverage_scope}</span>
              <small>{version.assessed_by} · {formatDate(version.created_at)}</small>
            </article>
          ))}</div>
        </details>
      ) : null}

      {error ? <ErrorState error={error} /> : null}
      {receipt ? <div className="inline-receipt"><CheckCircle2 size={18} /><div><strong>{receipt}</strong><span>已写入 owner-only 私有库与最小哈希审计；上游写入 0，外部发送 0。</span></div></div> : null}
      <footer><button className="button button--primary" disabled={pending || !scopeConfirmed || !boundaryConfirmed}><Save size={16} />{pending ? "正在提交…" : coverage ? "追加能力覆盖版本" : "记录能力覆盖评估"}</button></footer>
    </form>
  );
}
