import { CheckCircle2, Save, ShieldCheck, UserCheck, X } from "lucide-react";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import {
  api,
  type CertificationControlEvidenceRefInput,
  type CertificationProjectDetailResponse,
  type CertificationProjectGateDecisionBody,
  type CertificationProjectGateUpdateBody,
  type CertificationProjectRiskCreateBody,
  type CertificationProjectRiskTransitionBody,
  type CertificationProjectSignoffDecisionBody,
} from "../../api/client";
import { ErrorState } from "../../components/ui";

type Gate = CertificationProjectDetailResponse["gates"][number];
type Signoff = CertificationProjectDetailResponse["technical_signoffs"][number];
type Risk = CertificationProjectDetailResponse["open_risks"][number];
type EvidenceStatus = CertificationControlEvidenceRefInput["evidence_status"];

type EvidenceDraft = {
  source_url: string;
  label: string;
  evidence_status: EvidenceStatus;
  note: string;
};

const emptyEvidence = (status: EvidenceStatus = "candidate"): EvidenceDraft => ({
  source_url: "",
  label: "",
  evidence_status: status,
  note: "",
});

function evidenceRefs(draft: EvidenceDraft): CertificationControlEvidenceRefInput[] {
  const url = draft.source_url.trim();
  const label = draft.label.trim();
  if (!url && !label) return [];
  if (!url || label.length < 2) throw new Error("证据引用需要 HTTPS URL 和至少 2 个字符的标签。");
  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    throw new Error("证据来源必须是有效的 HTTPS URL。");
  }
  if (parsed.protocol !== "https:") throw new Error("证据来源只允许 HTTPS URL。");
  return [{
    source_kind: "https",
    source_ref: "",
    source_url: url,
    source_version: "",
    label,
    evidence_status: draft.evidence_status,
    note: draft.note,
  }];
}

function EvidenceFields({
  value,
  onChange,
  required = false,
}: {
  value: EvidenceDraft;
  onChange: (value: EvidenceDraft) => void;
  required?: boolean;
}) {
  function update<K extends keyof EvidenceDraft>(key: K, next: EvidenceDraft[K]) {
    onChange({ ...value, [key]: next });
  }
  return (
    <div className="project-evidence-fields">
      <div className="form-grid form-grid--two">
        <label className="form-field"><span>证据 HTTPS URL{required ? " *" : ""}</span><input type="url" required={required} value={value.source_url} onChange={(event) => update("source_url", event.target.value)} placeholder="https://…/original-source" /></label>
        <label className="form-field"><span>证据标签{required ? " *" : ""}</span><input required={required} minLength={2} maxLength={300} value={value.label} onChange={(event) => update("label", event.target.value)} placeholder="说明该链接证明什么" /></label>
      </div>
      <div className="form-grid form-grid--two">
        <label className="form-field"><span>证据引用状态</span><select value={value.evidence_status} onChange={(event) => update("evidence_status", event.target.value as EvidenceStatus)}><option value="candidate">候选</option><option value="partial">部分佐证</option><option value="confirmed">已确认</option></select></label>
        <label className="form-field"><span>最小备注</span><input maxLength={500} value={value.note} onChange={(event) => update("note", event.target.value)} placeholder="只写足以复核的定位说明" /></label>
      </div>
    </div>
  );
}

function MutationReceipt({ children }: { children: ReactNode }) {
  return <div className="inline-receipt"><CheckCircle2 size={18} /><div><strong>{children}</strong><span>已写入本机私有库和审计；上游写入 0，外部发送 0。</span></div></div>;
}

export function ProjectGateControl({
  projectId,
  gate,
  signoffs,
  onChanged,
  onClose,
}: {
  projectId: string;
  gate: Gate;
  signoffs: Signoff[];
  onChanged: (data: CertificationProjectDetailResponse) => void;
  onClose: () => void;
}) {
  const [mode, setMode] = useState<"status" | "decision">("status");
  const [processStatus, setProcessStatus] = useState(gate.process_status);
  const [technicalStatus, setTechnicalStatus] = useState(gate.technical_status);
  const [gateEvidenceStatus, setGateEvidenceStatus] = useState(gate.evidence_status);
  const [evidence, setEvidence] = useState<EvidenceDraft>(emptyEvidence("confirmed"));
  const [decision, setDecision] = useState<CertificationProjectGateDecisionBody["decision"]>("approved");
  const [requiredSignoffs, setRequiredSignoffs] = useState<string[]>(gate.required_signoff_codes ?? []);
  const [actor, setActor] = useState(gate.decided_by);
  const [reason, setReason] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [receipt, setReceipt] = useState("");

  useEffect(() => {
    setProcessStatus(gate.process_status);
    setTechnicalStatus(gate.technical_status);
    setGateEvidenceStatus(gate.evidence_status);
    setRequiredSignoffs(gate.required_signoff_codes ?? []);
    setActor(gate.decided_by);
    setReason("");
    setConfirmed(false);
    setError(null);
    setReceipt("");
    setEvidence(emptyEvidence("confirmed"));
  }, [gate]);

  function toggleSignoff(code: string) {
    setRequiredSignoffs((current) => current.includes(code)
      ? current.filter((item) => item !== code)
      : [...current, code]);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!confirmed) {
      setError(new Error("请完成本次 Gate 动作的显式确认。"));
      return;
    }
    if (actor.trim().length < 2 || reason.trim().length < 4) {
      setError(new Error("需要明确操作人和至少 4 个字符的原因。"));
      return;
    }
    setPending(true);
    setError(null);
    setReceipt("");
    try {
      if (mode === "status") {
        const body: CertificationProjectGateUpdateBody = {
          process_status: processStatus,
          technical_status: technicalStatus,
          evidence_status: gateEvidenceStatus,
          evidence_refs: evidenceRefs(evidence),
          expected_updated_at: gate.updated_at,
          actor,
          reason,
          confirm_status_and_evidence_reviewed: true,
        };
        const updated = await api.updateCertificationProjectGate(projectId, gate.gate_code, body);
        setReceipt(`${gate.gate_code} 四维准备状态已更新`);
        onChanged(updated);
      } else {
        if (decision === "approved" && requiredSignoffs.length === 0) {
          throw new Error("批准 Gate 必须显式选择至少一个所需技术签字点。");
        }
        const body: CertificationProjectGateDecisionBody = {
          decision,
          required_signoff_codes: requiredSignoffs,
          expected_updated_at: gate.updated_at,
          actor,
          reason,
          confirm_gate_scope_and_evidence: true,
        };
        const updated = await api.decideCertificationProjectGate(projectId, gate.gate_code, body);
        setReceipt(`${gate.gate_code} 已记录人工${decision === "approved" ? "批准" : "驳回"}决定`);
        onChanged(updated);
      }
    } catch (mutationError) {
      setError(mutationError);
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="project-control-form" onSubmit={submit}>
      <header><div><strong>{gate.gate_code} · {gate.gate_label}</strong><span>流程、技术、证据与决定分开维护；已批准 Gate 不可直接覆盖。</span></div><button type="button" className="icon-button" aria-label="关闭 Gate 管理" onClick={onClose}><X size={16} /></button></header>
      <div className="project-control-tabs" role="tablist" aria-label="Gate 管理模式"><button type="button" className={mode === "status" ? "is-active" : ""} onClick={() => setMode("status")}>准备四维状态</button><button type="button" className={mode === "decision" ? "is-active" : ""} onClick={() => setMode("decision")}>记录 Gate 决定</button></div>
      {mode === "status" ? <>
        <div className="form-grid form-grid--three">
          <label className="form-field"><span>流程状态</span><select value={processStatus} onChange={(event) => setProcessStatus(event.target.value as typeof processStatus)}><option value="not_started">未开始</option><option value="in_progress">进行中</option><option value="blocked">阻断</option><option value="ready_for_review">待复核</option><option value="completed">流程完成</option></select></label>
          <label className="form-field"><span>技术状态</span><select value={technicalStatus} onChange={(event) => setTechnicalStatus(event.target.value as typeof technicalStatus)}><option value="unassessed">未评估</option><option value="needs_review">待技术复核</option><option value="blocked">技术阻断</option><option value="accepted">已接受</option><option value="rejected">已拒绝</option></select></label>
          <label className="form-field"><span>Gate 证据状态</span><select value={gateEvidenceStatus} onChange={(event) => setGateEvidenceStatus(event.target.value as typeof gateEvidenceStatus)}><option value="missing">缺证据</option><option value="candidate">候选证据</option><option value="partial">部分证据</option><option value="confirmed">证据已确认</option></select></label>
        </div>
        <EvidenceFields value={evidence} onChange={setEvidence} />
      </> : <>
        <label className="form-field"><span>人工决定</span><select value={decision} onChange={(event) => setDecision(event.target.value as typeof decision)}><option value="approved">批准</option><option value="rejected">驳回</option></select></label>
        {decision === "approved" ? <fieldset className="project-signoff-picker"><legend>本 Gate 所需技术签字 *</legend>{signoffs.map((signoff) => <label key={signoff.signoff_code}><input type="checkbox" checked={requiredSignoffs.includes(signoff.signoff_code)} onChange={() => toggleSignoff(signoff.signoff_code)} /><span><strong>{signoff.signoff_label}</strong><small>{signoff.status === "signed" ? `已签 · ${signoff.signer}` : "尚未完成"}</small></span></label>)}</fieldset> : <p className="project-control-note">驳回会保留当前四维状态与不可变决定记录；后续重新准备时回到 pending。</p>}
      </>}
      <div className="form-grid form-grid--two"><label className="form-field"><span>操作人 *</span><input required minLength={2} maxLength={120} value={actor} onChange={(event) => setActor(event.target.value)} /><small>本机审计标签，不是 SSO 或电子签名身份。</small></label><label className="form-field"><span>原因 *</span><input required minLength={4} maxLength={1000} value={reason} onChange={(event) => setReason(event.target.value)} placeholder="记录状态或决定依据" /></label></div>
      <label className="project-control-confirm"><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} /><span><strong>我已核对本次 Gate 范围、状态、证据与所需签字</strong><small>此确认仅记录人工动作，不授权 AI 自动放行。</small></span></label>
      {error ? <ErrorState error={error} /> : null}{receipt ? <MutationReceipt>{receipt}</MutationReceipt> : null}
      <footer><button className="button button--primary" disabled={pending || !confirmed}><ShieldCheck size={16} />{pending ? "正在提交…" : mode === "status" ? "保存四维状态" : "记录人工决定"}</button></footer>
    </form>
  );
}

export function ProjectSignoffControl({
  projectId,
  signoff,
  onChanged,
  onClose,
}: {
  projectId: string;
  signoff: Signoff;
  onChanged: (data: CertificationProjectDetailResponse) => void;
  onClose: () => void;
}) {
  const [mode, setMode] = useState<"assignment" | "decision">(signoff.status === "unassigned" ? "assignment" : "decision");
  const [signer, setSigner] = useState(signoff.signer);
  const [role, setRole] = useState(signoff.professional_role);
  const [backup, setBackup] = useState(signoff.backup_signer);
  const [decision, setDecision] = useState<CertificationProjectSignoffDecisionBody["decision"]>("signed");
  const [conclusion, setConclusion] = useState(signoff.conclusion);
  const [evidence, setEvidence] = useState<EvidenceDraft>(emptyEvidence("confirmed"));
  const [actor, setActor] = useState(signoff.signer);
  const [reason, setReason] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [receipt, setReceipt] = useState("");

  useEffect(() => {
    setMode(signoff.status === "unassigned" ? "assignment" : "decision");
    setSigner(signoff.signer);
    setRole(signoff.professional_role);
    setBackup(signoff.backup_signer);
    setConclusion(signoff.conclusion);
    setActor(signoff.signer);
    setReason("");
    setConfirmed(false);
    setError(null);
    setReceipt("");
    setEvidence(emptyEvidence("confirmed"));
  }, [signoff]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!confirmed) {
      setError(new Error("请完成本次签字动作的显式确认。"));
      return;
    }
    setPending(true);
    setError(null);
    setReceipt("");
    try {
      if (mode === "assignment") {
        const updated = await api.assignCertificationProjectSignoff(projectId, signoff.signoff_code, {
          signer,
          professional_role: role,
          backup_signer: backup,
          expected_updated_at: signoff.updated_at,
          actor,
          reason,
          confirm_signer_scope: true,
        });
        setReceipt("技术签字责任已分配，尚未形成技术结论");
        onChanged(updated);
      } else {
        const updated = await api.decideCertificationProjectSignoff(projectId, signoff.signoff_code, {
          decision,
          conclusion,
          evidence_refs: evidenceRefs(evidence),
          expected_updated_at: signoff.updated_at,
          actor,
          reason,
          confirm_professional_responsibility: true,
        });
        setReceipt(`技术签字已由分配人记录为${decision === "signed" ? "完成" : "拒绝"}`);
        onChanged(updated);
      }
    } catch (mutationError) {
      setError(mutationError);
    } finally {
      setPending(false);
    }
  }

  if (signoff.status === "signed") {
    return <div className="project-control-form project-control-form--complete"><header><div><strong>{signoff.signoff_label}</strong><span>该技术签字已完成，当前版本不可直接覆盖。</span></div><button type="button" className="icon-button" aria-label="关闭签字管理" onClick={onClose}><X size={16} /></button></header><MutationReceipt>签字人：{signoff.signer} · 证据 {signoff.evidence_count}</MutationReceipt></div>;
  }

  return (
    <form className="project-control-form" onSubmit={submit}>
      <header><div><strong>{signoff.signoff_label}</strong><span>先分配专业责任，再由同一签字人结合 HTTPS 证据记录结论。</span></div><button type="button" className="icon-button" aria-label="关闭签字管理" onClick={onClose}><X size={16} /></button></header>
      <div className="project-control-tabs" role="tablist" aria-label="签字管理模式"><button type="button" className={mode === "assignment" ? "is-active" : ""} onClick={() => setMode("assignment")}>责任分配</button><button type="button" disabled={!signoff.signer} className={mode === "decision" ? "is-active" : ""} onClick={() => setMode("decision")}>技术决定</button></div>
      {mode === "assignment" ? <div className="form-grid form-grid--three"><label className="form-field"><span>签字人 *</span><input required minLength={2} maxLength={160} value={signer} onChange={(event) => setSigner(event.target.value)} /></label><label className="form-field"><span>专业角色 *</span><input required minLength={2} maxLength={160} value={role} onChange={(event) => setRole(event.target.value)} /></label><label className="form-field"><span>备份人</span><input maxLength={160} value={backup} onChange={(event) => setBackup(event.target.value)} /></label></div> : <><label className="form-field"><span>技术决定</span><select value={decision} onChange={(event) => setDecision(event.target.value as typeof decision)}><option value="signed">签字完成</option><option value="rejected">拒绝签字</option></select></label><label className="form-field"><span>技术结论 *</span><textarea required minLength={8} maxLength={2000} value={conclusion} onChange={(event) => setConclusion(event.target.value)} placeholder="记录结论、适用边界和剩余不确定项" /></label><EvidenceFields value={evidence} onChange={setEvidence} required /></>}
      <div className="form-grid form-grid--two"><label className="form-field"><span>{mode === "assignment" ? "操作人" : "签字操作人"} *</span><input required minLength={2} maxLength={120} value={actor} onChange={(event) => setActor(event.target.value)} /><small>{mode === "decision" ? "必须与已分配签字人完全一致；仍只是本机审计标签，不是 SSO/电子签名。" : "这是责任分配操作人，不是技术签字人。"}</small></label><label className="form-field"><span>原因 *</span><input required minLength={4} maxLength={1000} value={reason} onChange={(event) => setReason(event.target.value)} /></label></div>
      <label className="project-control-confirm"><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} /><span><strong>{mode === "assignment" ? "我已核对签字范围与专业角色" : "我确认由已分配签字人承担本次专业责任"}</strong><small>项目负责人不能替代专业技术签字。</small></span></label>
      {error ? <ErrorState error={error} /> : null}{receipt ? <MutationReceipt>{receipt}</MutationReceipt> : null}
      <footer><button className="button button--primary" disabled={pending || !confirmed}><UserCheck size={16} />{pending ? "正在提交…" : mode === "assignment" ? "保存责任分配" : "记录技术决定"}</button></footer>
    </form>
  );
}

export function ProjectRiskCreate({
  projectId,
  onChanged,
  onClose,
}: {
  projectId: string;
  onChanged: (data: CertificationProjectDetailResponse) => void;
  onClose: () => void;
}) {
  const [draft, setDraft] = useState({ title: "", fact_pattern: "", impact: "", severity: "unknown" as CertificationProjectRiskCreateBody["severity"], owner: "", next_action: "", due_date: "", escalation_trigger: "", evidence_status: "candidate" as CertificationProjectRiskCreateBody["evidence_status"], actor: "", reason: "" });
  const [evidence, setEvidence] = useState<EvidenceDraft>(emptyEvidence());
  const [confirmed, setConfirmed] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);

  function update<K extends keyof typeof draft>(key: K, value: (typeof draft)[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!confirmed) {
      setError(new Error("登记风险前必须确认风险范围与证据状态。"));
      return;
    }
    setPending(true);
    setError(null);
    try {
      const updated = await api.createCertificationProjectRisk(projectId, {
        ...draft,
        evidence_refs: evidenceRefs(evidence),
        confirm_risk_scope_and_evidence: true,
      });
      onChanged(updated);
      onClose();
    } catch (mutationError) {
      setError(mutationError);
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="project-control-form project-risk-create" onSubmit={submit}>
      <header><div><strong>登记人工确认风险</strong><span>系统不从候选消息自动生成风险；事实、影响和下一动作必须由人填写。</span></div><button type="button" className="icon-button" aria-label="关闭风险登记" onClick={onClose}><X size={16} /></button></header>
      <label className="form-field"><span>风险标题 *</span><input required minLength={4} maxLength={240} value={draft.title} onChange={(event) => update("title", event.target.value)} /></label>
      <label className="form-field"><span>来源事实 *</span><textarea required minLength={8} maxLength={2000} value={draft.fact_pattern} onChange={(event) => update("fact_pattern", event.target.value)} placeholder="只写可复核事实，不把模型判断写成结论" /></label>
      <label className="form-field"><span>潜在影响</span><textarea maxLength={1000} value={draft.impact} onChange={(event) => update("impact", event.target.value)} /></label>
      <div className="form-grid form-grid--three"><label className="form-field"><span>严重度</span><select value={draft.severity} onChange={(event) => update("severity", event.target.value as typeof draft.severity)}><option value="unknown">待评估</option><option value="low">低</option><option value="medium">中</option><option value="high">高</option><option value="critical">严重</option></select></label><label className="form-field"><span>责任人</span><input maxLength={160} value={draft.owner} onChange={(event) => update("owner", event.target.value)} /></label><label className="form-field"><span>截止日期</span><input type="date" value={draft.due_date} onChange={(event) => update("due_date", event.target.value)} /></label></div>
      <label className="form-field"><span>下一动作</span><textarea maxLength={1000} value={draft.next_action} onChange={(event) => update("next_action", event.target.value)} /></label>
      <label className="form-field"><span>升级触发条件</span><textarea maxLength={1000} value={draft.escalation_trigger} onChange={(event) => update("escalation_trigger", event.target.value)} /></label>
      <label className="form-field"><span>风险证据状态</span><select value={draft.evidence_status} onChange={(event) => update("evidence_status", event.target.value as typeof draft.evidence_status)}><option value="candidate">候选</option><option value="partial">部分佐证</option><option value="confirmed">已确认</option></select></label>
      <EvidenceFields value={evidence} onChange={setEvidence} required={draft.evidence_status === "confirmed"} />
      <div className="form-grid form-grid--two"><label className="form-field"><span>登记人 *</span><input required minLength={2} maxLength={120} value={draft.actor} onChange={(event) => update("actor", event.target.value)} /></label><label className="form-field"><span>登记原因 *</span><input required minLength={4} maxLength={1000} value={draft.reason} onChange={(event) => update("reason", event.target.value)} /></label></div>
      <label className="project-control-confirm"><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} /><span><strong>我已核对风险范围、事实与证据状态</strong><small>登记风险不等于技术结论成立，也不会触发外部通知。</small></span></label>
      {error ? <ErrorState error={error} /> : null}
      <footer><button className="button button--primary" disabled={pending || !confirmed}><Save size={16} />{pending ? "正在登记…" : "登记风险"}</button></footer>
    </form>
  );
}

export function ProjectRiskTransition({
  projectId,
  risk,
  onChanged,
  onClose,
}: {
  projectId: string;
  risk: Risk;
  onChanged: (data: CertificationProjectDetailResponse) => void;
  onClose: () => void;
}) {
  const defaultAction: CertificationProjectRiskTransitionBody["action"] =
    risk.status === "closed" ? "reopen" : risk.status === "escalated" ? "close" : "escalate";
  const [action, setAction] = useState<CertificationProjectRiskTransitionBody["action"]>(defaultAction);
  const [summary, setSummary] = useState("");
  const [evidence, setEvidence] = useState<EvidenceDraft>(emptyEvidence(action === "close" ? "confirmed" : "candidate"));
  const [actor, setActor] = useState("");
  const [reason, setReason] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    const nextAction = risk.status === "closed" ? "reopen" : risk.status === "escalated" ? "close" : "escalate";
    setAction(nextAction);
    setSummary("");
    setEvidence(emptyEvidence(nextAction === "close" ? "confirmed" : "candidate"));
    setActor("");
    setReason("");
    setConfirmed(false);
    setError(null);
  }, [risk]);

  function changeAction(next: CertificationProjectRiskTransitionBody["action"]) {
    setAction(next);
    setEvidence(emptyEvidence(next === "close" ? "confirmed" : "candidate"));
    setConfirmed(false);
    setError(null);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!confirmed) {
      setError(new Error("请确认本次风险状态、原因与证据范围。"));
      return;
    }
    setPending(true);
    setError(null);
    try {
      const updated = await api.transitionCertificationProjectRisk(projectId, risk.risk_id, {
        action,
        summary,
        evidence_refs: evidenceRefs(evidence),
        expected_updated_at: risk.updated_at,
        actor,
        reason,
        confirm_transition_scope_and_evidence: true,
      });
      onChanged(updated);
    } catch (mutationError) {
      setError(mutationError);
    } finally {
      setPending(false);
    }
  }

  const evidenceRequired = action === "close" || action === "reopen";
  const actionLabel = action === "escalate" ? "升级风险" : action === "close" ? "关闭风险" : "重开风险";
  return (
    <form className="project-control-form project-risk-transition" onSubmit={submit}>
      <header><div><strong>{risk.title}</strong><span>状态变化追加不可变履历；关闭必须提交 confirmed 证据，重开必须提交新事实证据。</span></div><button type="button" className="icon-button" aria-label="关闭风险状态管理" onClick={onClose}><X size={16} /></button></header>
      {risk.status === "open" ? <label className="form-field"><span>状态动作</span><select value={action} onChange={(event) => changeAction(event.target.value as typeof action)}><option value="escalate">升级</option><option value="close">关闭</option></select></label> : <p className="project-control-note">当前状态：{risk.status === "escalated" ? "已升级，只能在补齐证据后关闭" : "已关闭，只能基于新事实重开"}。</p>}
      <label className="form-field"><span>{actionLabel}说明 *</span><textarea required minLength={8} maxLength={2000} value={summary} onChange={(event) => setSummary(event.target.value)} placeholder="记录可复核的状态变化依据，不把 AI 判断写成事实" /></label>
      <EvidenceFields value={evidence} onChange={setEvidence} required={evidenceRequired} />
      <div className="form-grid form-grid--two"><label className="form-field"><span>操作人 *</span><input required minLength={2} maxLength={120} value={actor} onChange={(event) => setActor(event.target.value)} /></label><label className="form-field"><span>原因 *</span><input required minLength={4} maxLength={1000} value={reason} onChange={(event) => setReason(event.target.value)} /></label></div>
      <label className="project-control-confirm"><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} /><span><strong>我已核对本次风险状态、证据与后续影响</strong><small>该动作只写本机私有库，不发送通知、不关闭 Gate。</small></span></label>
      {error ? <ErrorState error={error} /> : null}
      <footer><button className="button button--primary" disabled={pending || !confirmed}><ShieldCheck size={16} />{pending ? "正在提交…" : actionLabel}</button></footer>
    </form>
  );
}
