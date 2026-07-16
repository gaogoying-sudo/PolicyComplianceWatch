import {
  AlertOctagon,
  ArrowUpRight,
  CheckCircle2,
  ClipboardCheck,
  FileWarning,
  FlaskConical,
  History,
  Link2,
  Plus,
  Save,
  ShieldCheck,
  Wrench,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  api,
  formatDate,
  type CertificationControlEvidenceRefInput,
  type CertificationProjectDetailResponse,
  type CertificationProjectNonconformityCreateBody,
  type CertificationProjectNonconformityUpdateBody,
} from "../../api/client";
import { EmptyState, ErrorState, statusLabel } from "../../components/ui";

type Nonconformity = CertificationProjectDetailResponse["nonconformities"][number];
type WorkItem = CertificationProjectDetailResponse["work_items"][number];
type EvidenceStatus = CertificationControlEvidenceRefInput["evidence_status"];

type EvidenceDraft = {
  source_url: string;
  label: string;
  evidence_status: EvidenceStatus;
  note: string;
};

const emptyEvidence = (evidence_status: EvidenceStatus = "candidate"): EvidenceDraft => ({
  source_url: "",
  label: "",
  evidence_status,
  note: "",
});

const statusLabels: Record<Nonconformity["status"], string> = {
  open: "已登记",
  analysis_in_progress: "根因分析中",
  corrective_action_in_progress: "整改执行中",
  verification_pending: "待有效性验证",
  closed: "已验证关闭",
};

const originLabels: Record<Nonconformity["origin_type"], string> = {
  internal_test: "内部测试",
  lab_test: "实验室测试",
  audit: "审核/审厂",
  report_review: "报告审核",
  production: "量产一致性",
  other: "其他人工来源",
};

const severityLabels: Record<Nonconformity["severity"], string> = {
  unknown: "待确认",
  low: "低",
  medium: "中",
  high: "高",
  critical: "严重",
};

const allowedStatuses: Record<Nonconformity["status"], Nonconformity["status"][]> = {
  open: ["open", "analysis_in_progress"],
  analysis_in_progress: ["analysis_in_progress", "corrective_action_in_progress"],
  corrective_action_in_progress: [
    "analysis_in_progress",
    "corrective_action_in_progress",
    "verification_pending",
  ],
  verification_pending: [
    "corrective_action_in_progress",
    "verification_pending",
    "closed",
  ],
  closed: ["closed", "open"],
};

function toEvidence(draft: EvidenceDraft, required = false): CertificationControlEvidenceRefInput[] {
  const sourceUrl = draft.source_url.trim();
  const label = draft.label.trim();
  if (!sourceUrl && !label && !required) return [];
  if (!sourceUrl || label.length < 2) {
    throw new Error("证据需要 HTTPS URL 和至少 2 个字符的标签。");
  }
  let parsed: URL;
  try {
    parsed = new URL(sourceUrl);
  } catch {
    throw new Error("证据来源必须是有效的 HTTPS URL。");
  }
  if (parsed.protocol !== "https:") throw new Error("证据来源只允许 HTTPS URL。");
  return [{
    source_kind: "https",
    source_ref: "",
    source_url: sourceUrl,
    source_version: "",
    label,
    evidence_status: draft.evidence_status,
    note: draft.note.trim(),
  }];
}

function retainedControlEvidence(
  values: Nonconformity["finding_evidence_refs"],
): CertificationControlEvidenceRefInput[] {
  return values.flatMap((evidence) =>
    evidence.source_kind === "https" && evidence.source_url
      ? [{
          source_kind: "https" as const,
          source_ref: "" as const,
          source_url: evidence.source_url,
          source_version: "" as const,
          label: evidence.label,
          evidence_status: evidence.evidence_status,
          note: evidence.note,
        }]
      : [],
  );
}

function EvidenceFields({
  value,
  onChange,
  title,
  required = false,
}: {
  value: EvidenceDraft;
  onChange: (next: EvidenceDraft) => void;
  title: string;
  required?: boolean;
}) {
  function update<K extends keyof EvidenceDraft>(key: K, next: EvidenceDraft[K]) {
    onChange({ ...value, [key]: next });
  }
  return (
    <fieldset className="ncr-evidence-fields">
      <legend><Link2 size={15} />{title}</legend>
      <div className="form-grid form-grid--two">
        <label className="form-field"><span>HTTPS 原始来源{required ? " *" : ""}</span><input type="url" required={required} value={value.source_url} onChange={(event) => update("source_url", event.target.value)} placeholder="https://…/original-evidence" /></label>
        <label className="form-field"><span>证据标签{required ? " *" : ""}</span><input required={required} minLength={2} maxLength={300} value={value.label} onChange={(event) => update("label", event.target.value)} placeholder="说明该链接证明什么" /></label>
      </div>
      <div className="form-grid form-grid--two">
        <label className="form-field"><span>证据状态</span><select value={value.evidence_status} onChange={(event) => update("evidence_status", event.target.value as EvidenceStatus)}><option value="candidate">候选</option><option value="partial">部分佐证</option><option value="confirmed">已确认</option></select></label>
        <label className="form-field"><span>最小定位备注</span><input maxLength={500} value={value.note} onChange={(event) => update("note", event.target.value)} placeholder="只写足以复核的定位说明" /></label>
      </div>
    </fieldset>
  );
}

function ProjectNonconformityCreate({
  projectId,
  projectUpdatedAt,
  onChanged,
  onClose,
}: {
  projectId: string;
  projectUpdatedAt: string;
  onChanged: (detail: CertificationProjectDetailResponse) => void;
  onClose: () => void;
}) {
  const [draft, setDraft] = useState({
    gate_code: "G3",
    origin_type: "lab_test",
    title: "",
    observed_fact: "",
    requirement_ref: "",
    affected_scope: "",
    severity: "medium",
    owner: "",
    target_date: "",
    actor: "",
    reason: "",
  });
  const [evidence, setEvidence] = useState<EvidenceDraft>(emptyEvidence("candidate"));
  const [scopeConfirmed, setScopeConfirmed] = useState(false);
  const [boundaryConfirmed, setBoundaryConfirmed] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);

  function update(key: string, value: string) {
    setDraft((current) => ({ ...current, [key]: value }));
    setScopeConfirmed(false);
    setBoundaryConfirmed(false);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      if (!scopeConfirmed || !boundaryConfirmed) {
        throw new Error("登记前必须完成两项人工确认。");
      }
      const body: CertificationProjectNonconformityCreateBody = {
        gate_code: draft.gate_code as CertificationProjectNonconformityCreateBody["gate_code"],
        origin_type: draft.origin_type as CertificationProjectNonconformityCreateBody["origin_type"],
        title: draft.title.trim(),
        observed_fact: draft.observed_fact.trim(),
        requirement_ref: draft.requirement_ref.trim(),
        affected_scope: draft.affected_scope.trim(),
        severity: draft.severity as CertificationProjectNonconformityCreateBody["severity"],
        owner: draft.owner.trim(),
        target_date: draft.target_date,
        finding_evidence_refs: toEvidence(evidence, true),
        expected_project_updated_at: projectUpdatedAt,
        actor: draft.actor.trim(),
        reason: draft.reason.trim(),
        confirm_finding_scope_and_evidence: true,
        acknowledge_manual_ncr_not_gate_or_risk: true,
      };
      const detail = await api.createCertificationProjectNonconformity(projectId, body);
      onChanged(detail);
      onClose();
    } catch (nextError) {
      setError(nextError);
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="inline-control-form ncr-create-form" onSubmit={submit}>
      <header><div><span className="eyebrow">MANUAL FINDING</span><h3>登记人工确认的不符合项</h3><p>只记录已核对来源事实；系统不会推断根因、自动制造风险或改变 Gate。</p></div><button type="button" className="icon-button" aria-label="关闭不符合项表单" onClick={onClose}><X /></button></header>
      <div className="form-grid form-grid--three">
        <label className="form-field"><span>来源类型</span><select value={draft.origin_type} onChange={(event) => update("origin_type", event.target.value)}><option value="lab_test">实验室测试</option><option value="internal_test">内部测试</option><option value="audit">审核/审厂</option><option value="report_review">报告审核</option><option value="production">量产一致性</option><option value="other">其他人工来源</option></select></label>
        <label className="form-field"><span>关联 Gate</span><select value={draft.gate_code} onChange={(event) => update("gate_code", event.target.value)}><option value="">项目级</option>{["G0", "G1", "G2", "G3", "G4", "G5", "G6"].map((gate) => <option key={gate} value={gate}>{gate}</option>)}</select></label>
        <label className="form-field"><span>严重度</span><select value={draft.severity} onChange={(event) => update("severity", event.target.value)}><option value="unknown">待人工判断</option><option value="low">低</option><option value="medium">中</option><option value="high">高</option><option value="critical">严重</option></select></label>
      </div>
      <label className="form-field"><span>标题 *</span><input required minLength={4} maxLength={240} value={draft.title} onChange={(event) => update("title", event.target.value)} placeholder="描述具体偏差，不写推断根因" /></label>
      <label className="form-field"><span>已观察来源事实 *</span><textarea required minLength={8} maxLength={3000} value={draft.observed_fact} onChange={(event) => update("observed_fact", event.target.value)} placeholder="记录发生了什么、何时、在哪个配置或报告中被观察到" /></label>
      <div className="form-grid form-grid--two">
        <label className="form-field"><span>要求/条款引用</span><input maxLength={500} value={draft.requirement_ref} onChange={(event) => update("requirement_ref", event.target.value)} placeholder="仅填写已核对的标准、报告或内部要求定位" /></label>
        <label className="form-field"><span>影响范围 *</span><input required minLength={4} maxLength={2000} value={draft.affected_scope} onChange={(event) => update("affected_scope", event.target.value)} placeholder="产品、型号、样机、报告或量产范围" /></label>
      </div>
      <div className="form-grid form-grid--two">
        <label className="form-field"><span>责任人 *</span><input required minLength={2} maxLength={160} value={draft.owner} onChange={(event) => update("owner", event.target.value)} /></label>
        <label className="form-field"><span>目标日期</span><input type="date" value={draft.target_date} onChange={(event) => update("target_date", event.target.value)} /></label>
      </div>
      <EvidenceFields value={evidence} onChange={(next) => { setEvidence(next); setScopeConfirmed(false); setBoundaryConfirmed(false); }} title="来源事实证据" required />
      <div className="form-grid form-grid--two">
        <label className="form-field"><span>本机操作人 *</span><input required minLength={2} maxLength={120} value={draft.actor} onChange={(event) => update("actor", event.target.value)} /></label>
        <label className="form-field"><span>登记原因 *</span><input required minLength={4} maxLength={1000} value={draft.reason} onChange={(event) => update("reason", event.target.value)} /></label>
      </div>
      <label className="confirm-row"><input type="checkbox" checked={scopeConfirmed} onChange={(event) => setScopeConfirmed(event.target.checked)} /><span>我已核对来源事实、影响范围与证据定位。</span></label>
      <label className="confirm-row"><input type="checkbox" checked={boundaryConfirmed} onChange={(event) => setBoundaryConfirmed(event.target.checked)} /><span>我确认本次登记不会自动确定根因、创建风险、批准 Gate 或完成签字。</span></label>
      {error ? <ErrorState error={error} /> : null}
      <footer><button className="button button--primary" disabled={pending || !scopeConfirmed || !boundaryConfirmed}><Save size={16} />{pending ? "正在登记…" : "登记不符合项"}</button></footer>
    </form>
  );
}

export function ProjectNonconformities({
  projectId,
  projectUpdatedAt,
  projectStatus,
  items,
  summary,
  onChanged,
}: {
  projectId: string;
  projectUpdatedAt: string;
  projectStatus: string;
  items: Nonconformity[];
  summary: CertificationProjectDetailResponse["nonconformity_summary"];
  onChanged: (detail: CertificationProjectDetailResponse) => void;
}) {
  const [creating, setCreating] = useState(false);
  const openItems = items.filter((item) => item.status !== "closed");
  const closedItems = items.filter((item) => item.status === "closed");
  return (
    <section className="panel ncr-panel" id="project-nonconformities">
      <div className="panel__header"><div><h2>不符合项与整改验证</h2><p>来源事实、根因假设、人工计划、有效性验证和关闭证据分层记录。</p></div><button className="button button--ghost" type="button" disabled={projectStatus !== "active"} onClick={() => setCreating((value) => !value)}><Plus size={15} />登记不符合项</button></div>
      <div className="ncr-summary" aria-label="不符合项统计"><span><small>全部</small><strong>{summary.total}</strong></span><span><small>开放</small><strong>{summary.open}</strong></span><span><small>根因分析</small><strong>{summary.analysis_in_progress}</strong></span><span><small>整改中</small><strong>{summary.corrective_action_in_progress}</strong></span><span><small>待验证</small><strong>{summary.verification_pending}</strong></span><span><small>逾期</small><strong>{summary.overdue}</strong></span></div>
      {creating ? <ProjectNonconformityCreate projectId={projectId} projectUpdatedAt={projectUpdatedAt} onChanged={onChanged} onClose={() => setCreating(false)} /> : null}
      {openItems.length ? (
        <div className="ncr-list">{openItems.map((item) => (
          <article key={item.nonconformity_id}>
            <span className={`ncr-severity ncr-severity--${item.severity}`}><AlertOctagon /></span>
            <div><div className="ncr-list-title"><strong>{item.title}</strong><span className={`badge badge--${item.status === "verification_pending" ? "warning" : item.severity === "critical" || item.severity === "high" ? "critical" : "neutral"}`}>{statusLabels[item.status]}</span></div><p>{item.observed_fact}</p><small>{item.gate_code || "项目级"} · {originLabels[item.origin_type]} · {item.owner} · {item.corrective_work_items.length} 项整改行动</small></div>
            <Link className="row-action" aria-label={`管理不符合项 ${item.title}`} to={`/compliance-watch/projects/${encodeURIComponent(projectId)}/nonconformities/${encodeURIComponent(item.nonconformity_id)}`}><ArrowUpRight /></Link>
          </article>
        ))}</div>
      ) : <EmptyState title="尚无开放不符合项" body="这只表示本机尚无人工登记的开放记录，不代表项目没有技术问题；发现偏差后应以原始证据登记。" />}
      {closedItems.length ? <details className="ncr-closed"><summary>已验证关闭 · {closedItems.length}</summary><div className="ncr-list">{closedItems.map((item) => <article key={item.nonconformity_id}><span className="ncr-severity ncr-severity--closed"><CheckCircle2 /></span><div><strong>{item.title}</strong><p>{item.verification_summary}</p><small>v{item.current_version} · {formatDate(item.updated_at)}</small></div><Link className="row-action" aria-label={`回放不符合项 ${item.title}`} to={`/compliance-watch/projects/${encodeURIComponent(projectId)}/nonconformities/${encodeURIComponent(item.nonconformity_id)}`}><ArrowUpRight /></Link></article>)}</div></details> : null}
    </section>
  );
}

export function ProjectNonconformityDetail({
  projectId,
  projectUpdatedAt,
  item,
  workItems,
  onChanged,
}: {
  projectId: string;
  projectUpdatedAt: string;
  item: Nonconformity;
  workItems: WorkItem[];
  onChanged: (detail: CertificationProjectDetailResponse) => void;
}) {
  const [draft, setDraft] = useState({
    gate_code: item.gate_code,
    origin_type: item.origin_type,
    title: item.title,
    observed_fact: item.observed_fact,
    requirement_ref: item.requirement_ref,
    affected_scope: item.affected_scope,
    severity: item.severity,
    owner: item.owner,
    target_date: item.target_date,
    status: item.status,
    root_cause_state: item.root_cause_state,
    root_cause_method: item.root_cause_method,
    root_cause_summary: item.root_cause_summary,
    corrective_work_item_ids: item.corrective_work_item_ids,
    verification_summary: item.verification_summary,
    actor: "",
    reason: "",
  });
  const [newFindingEvidence, setNewFindingEvidence] = useState<EvidenceDraft>(emptyEvidence("confirmed"));
  const [verificationEvidence, setVerificationEvidence] = useState<EvidenceDraft>(emptyEvidence("confirmed"));
  const [scopeConfirmed, setScopeConfirmed] = useState(false);
  const [boundaryConfirmed, setBoundaryConfirmed] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    setDraft({
      gate_code: item.gate_code,
      origin_type: item.origin_type,
      title: item.title,
      observed_fact: item.observed_fact,
      requirement_ref: item.requirement_ref,
      affected_scope: item.affected_scope,
      severity: item.severity,
      owner: item.owner,
      target_date: item.target_date,
      status: item.status,
      root_cause_state: item.root_cause_state,
      root_cause_method: item.root_cause_method,
      root_cause_summary: item.root_cause_summary,
      corrective_work_item_ids: item.corrective_work_item_ids,
      verification_summary: item.verification_summary,
      actor: "",
      reason: "",
    });
    setNewFindingEvidence(emptyEvidence("confirmed"));
    setVerificationEvidence(emptyEvidence("confirmed"));
    setScopeConfirmed(false);
    setBoundaryConfirmed(false);
    setError(null);
  }, [item]);

  const availableWorkItems = useMemo(
    () => workItems.filter((workItem) => workItem.status !== "cancelled"),
    [workItems],
  );

  function update<K extends keyof typeof draft>(key: K, value: (typeof draft)[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
    setScopeConfirmed(false);
    setBoundaryConfirmed(false);
  }

  function changeStatus(status: Nonconformity["status"]) {
    if (status === "open") {
      setDraft((current) => ({
        ...current,
        status,
        root_cause_state: "unassessed",
        root_cause_method: "",
        root_cause_summary: "",
        corrective_work_item_ids: [],
        verification_summary: "",
      }));
      setVerificationEvidence(emptyEvidence("confirmed"));
    } else if (!(status === "verification_pending" || status === "closed")) {
      setDraft((current) => ({
        ...current,
        status,
        verification_summary: "",
      }));
      setVerificationEvidence(emptyEvidence("confirmed"));
    } else {
      update("status", status);
    }
    setScopeConfirmed(false);
    setBoundaryConfirmed(false);
  }

  function changeRootCauseState(rootCauseState: Nonconformity["root_cause_state"]) {
    setDraft((current) => ({
      ...current,
      root_cause_state: rootCauseState,
      root_cause_method: rootCauseState === "unassessed" ? "" : current.root_cause_method,
      root_cause_summary: rootCauseState === "unassessed" ? "" : current.root_cause_summary,
    }));
    setScopeConfirmed(false);
    setBoundaryConfirmed(false);
  }

  function toggleWorkItem(workItemId: string) {
    const selected = draft.corrective_work_item_ids.includes(workItemId);
    update(
      "corrective_work_item_ids",
      selected
        ? draft.corrective_work_item_ids.filter((id) => id !== workItemId)
        : [...draft.corrective_work_item_ids, workItemId],
    );
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      if (!scopeConfirmed || !boundaryConfirmed) {
        throw new Error("推进前必须完成两项人工确认。");
      }
      const additionalFinding = toEvidence(newFindingEvidence);
      if (item.status === "closed" && draft.status === "open" && !additionalFinding.length) {
        throw new Error("重开已关闭不符合项必须提交一条说明新事实的 HTTPS 证据。");
      }
      const additionalVerification = toEvidence(
        verificationEvidence,
        draft.status === "closed" && !item.verification_evidence_refs.some((evidence) => evidence.evidence_status === "confirmed"),
      );
      const body: CertificationProjectNonconformityUpdateBody = {
        gate_code: draft.gate_code,
        origin_type: draft.origin_type,
        title: draft.title.trim(),
        observed_fact: draft.observed_fact.trim(),
        requirement_ref: draft.requirement_ref.trim(),
        affected_scope: draft.affected_scope.trim(),
        severity: draft.severity,
        owner: draft.owner.trim(),
        target_date: draft.target_date,
        status: draft.status,
        root_cause_state: draft.root_cause_state,
        root_cause_method: draft.root_cause_method.trim(),
        root_cause_summary: draft.root_cause_summary.trim(),
        corrective_work_item_ids: draft.corrective_work_item_ids,
        verification_summary: draft.verification_summary.trim(),
        finding_evidence_refs: [
          ...retainedControlEvidence(item.finding_evidence_refs),
          ...additionalFinding,
        ],
        verification_evidence_refs: draft.status === "verification_pending" || draft.status === "closed"
          ? [
              ...retainedControlEvidence(item.verification_evidence_refs),
              ...additionalVerification,
            ]
          : [],
        expected_project_updated_at: projectUpdatedAt,
        expected_nonconformity_version: item.current_version,
        actor: draft.actor.trim(),
        reason: draft.reason.trim(),
        confirm_analysis_actions_and_evidence: true,
        acknowledge_closure_not_gate_signoff_or_risk: true,
      };
      const detail = await api.updateCertificationProjectNonconformity(
        projectId,
        item.nonconformity_id,
        body,
      );
      onChanged(detail);
    } catch (nextError) {
      setError(nextError);
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="ncr-detail-layout">
      <div className="ncr-detail-main">
        <section className="panel ncr-finding-card">
          <div className="panel__header"><div><h2><FileWarning />来源事实</h2><p>{originLabels[item.origin_type]} · {item.gate_code || "项目级"} · 登记于 {formatDate(item.created_at)}</p></div><span className={`badge badge--${item.severity === "critical" || item.severity === "high" ? "critical" : "warning"}`}>{severityLabels[item.severity]}</span></div>
          <dl><div><dt>责任人</dt><dd>{item.owner}</dd></div><div><dt>要求/条款</dt><dd>{item.requirement_ref || "尚未记录"}</dd></div><div><dt>目标日期</dt><dd>{item.target_date || "尚未确认"}</dd></div><div><dt>影响范围</dt><dd>{item.affected_scope}</dd></div></dl>
          <div className="ncr-fact"><span>已观察事实</span><p>{item.observed_fact}</p></div>
          <div className="ncr-evidence-list">{item.finding_evidence_refs.map((evidence) => <a key={`${evidence.source_url}-${evidence.label}`} href={evidence.source_url ?? undefined} target="_blank" rel="noreferrer"><Link2 />{evidence.label}<span>{statusLabel(evidence.evidence_status)}</span></a>)}</div>
        </section>

        <section className="panel ncr-root-cause-card">
          <div className="panel__header"><div><h2><FlaskConical />根因分析</h2><p>系统只回放人工填写的假设或确认，不自动宣布根因成立。</p></div><span className={`badge badge--${item.root_cause_state === "confirmed" ? "success" : item.root_cause_state === "hypothesis" ? "warning" : "neutral"}`}>{item.root_cause_state === "confirmed" ? "人工已确认" : item.root_cause_state === "hypothesis" ? "假设" : "未评估"}</span></div>
          {item.root_cause_state === "unassessed" ? <EmptyState title="根因尚未评估" body="进入根因分析时必须由技术责任人选择方法并记录有边界的假设；系统不会从来源事实推断。" /> : <><strong className="ncr-method">{item.root_cause_method}</strong><p>{item.root_cause_summary}</p></>}
        </section>

        <section className="panel ncr-action-card">
          <div className="panel__header"><div><h2><Wrench />整改行动</h2><p>复用项目人工计划，不复制任务状态；所有行动完成后才可进入验证。</p></div><span className="badge badge--neutral">{item.corrective_work_items.length} 项</span></div>
          {item.corrective_work_items.length ? <div className="table-wrap"><table><thead><tr><th>行动</th><th>责任人</th><th>截止</th><th>状态</th></tr></thead><tbody>{item.corrective_work_items.map((workItem) => <tr key={workItem.work_item_id}><td>{workItem.title}</td><td>{workItem.owner}</td><td>{workItem.due_date || "—"}</td><td><span className={`badge badge--${workItem.status === "completed" ? "success" : workItem.status === "blocked" ? "critical" : "warning"}`}>{statusLabel(workItem.status)}</span></td></tr>)}</tbody></table></div> : <EmptyState title="尚未关联整改行动" body="先在项目行动计划中建立并核对责任、截止和依赖，再在根因确认后关联；不会从不符合项自动生成行动。" />}
        </section>

        <form className="panel ncr-update-card" onSubmit={submit}>
          <div className="panel__header"><div><h2><ClipboardCheck />人工推进与验证</h2><p>每次实质变化都保留历史；所有确认只保存在本机，不会写回原始资料。</p></div><Save /></div>
          <div className="form-grid form-grid--three">
            <label className="form-field"><span>目标状态</span><select value={draft.status} onChange={(event) => changeStatus(event.target.value as Nonconformity["status"])}>{allowedStatuses[item.status].map((status) => <option key={status} value={status}>{statusLabels[status]}</option>)}</select></label>
            <label className="form-field"><span>根因状态</span><select value={draft.root_cause_state} onChange={(event) => changeRootCauseState(event.target.value as Nonconformity["root_cause_state"])} disabled={draft.status === "open"}><option value="unassessed" disabled={draft.status !== "open"}>未评估</option><option value="hypothesis" disabled={draft.status !== "analysis_in_progress"}>假设</option><option value="confirmed">人工确认</option></select></label>
            <label className="form-field"><span>目标日期</span><input type="date" value={draft.target_date} onChange={(event) => update("target_date", event.target.value)} /></label>
          </div>
          <div className="form-grid form-grid--two">
            <label className="form-field"><span>根因方法</span><input maxLength={160} disabled={draft.root_cause_state === "unassessed"} value={draft.root_cause_method} onChange={(event) => update("root_cause_method", event.target.value)} placeholder="如 5 Whys、故障树、复现实验" /></label>
            <label className="form-field"><span>责任人</span><input minLength={2} maxLength={160} value={draft.owner} onChange={(event) => update("owner", event.target.value)} /></label>
          </div>
          <label className="form-field"><span>根因假设/确认说明</span><textarea maxLength={3000} disabled={draft.root_cause_state === "unassessed"} value={draft.root_cause_summary} onChange={(event) => update("root_cause_summary", event.target.value)} /></label>
          <fieldset className="ncr-work-item-picker"><legend>关联整改行动</legend>{availableWorkItems.length ? availableWorkItems.map((workItem) => <label key={workItem.work_item_id}><input type="checkbox" checked={draft.corrective_work_item_ids.includes(workItem.work_item_id)} onChange={() => toggleWorkItem(workItem.work_item_id)} disabled={draft.status === "open"} /><span><strong>{workItem.title}</strong><small>{workItem.owner} · {statusLabel(workItem.status)}</small></span></label>) : <p>项目尚无可关联的人工计划项。</p>}</fieldset>
          <label className="form-field"><span>验证说明</span><textarea maxLength={3000} disabled={!(["verification_pending", "closed"] as string[]).includes(draft.status)} value={draft.verification_summary} onChange={(event) => update("verification_summary", event.target.value)} placeholder="待验证时写计划/状态；关闭时写有效性结论和适用范围" /></label>
          {draft.status === "verification_pending" || draft.status === "closed" ? <EvidenceFields value={verificationEvidence} onChange={(next) => { setVerificationEvidence(next); setScopeConfirmed(false); setBoundaryConfirmed(false); }} title="新增验证证据（关闭必须 confirmed）" /> : null}
          <EvidenceFields value={newFindingEvidence} onChange={(next) => { setNewFindingEvidence(next); setScopeConfirmed(false); setBoundaryConfirmed(false); }} title={item.status === "closed" && draft.status === "open" ? "重开所需的新事实证据" : "补充来源事实证据"} required={item.status === "closed" && draft.status === "open"} />
          <div className="form-grid form-grid--two">
            <label className="form-field"><span>本机操作人 *</span><input required minLength={2} maxLength={120} value={draft.actor} onChange={(event) => update("actor", event.target.value)} /></label>
            <label className="form-field"><span>本次原因 *</span><input required minLength={4} maxLength={1000} value={draft.reason} onChange={(event) => update("reason", event.target.value)} /></label>
          </div>
          <label className="confirm-row"><input type="checkbox" checked={scopeConfirmed} onChange={(event) => setScopeConfirmed(event.target.checked)} /><span>我已核对根因状态、整改行动、配置范围和本次证据。</span></label>
          <label className="confirm-row"><input type="checkbox" checked={boundaryConfirmed} onChange={(event) => setBoundaryConfirmed(event.target.checked)} /><span>我确认不符合项关闭不会自动批准 Gate、完成技术签字、关闭独立风险或触发外部通知。</span></label>
          {error ? <ErrorState error={error} /> : null}
          <footer><button className="button button--primary" disabled={pending || !scopeConfirmed || !boundaryConfirmed || item.status === "closed" && draft.status === "closed"}><ShieldCheck size={16} />{pending ? "正在记录…" : draft.status === "closed" ? "验证并关闭" : draft.status === "open" && item.status === "closed" ? "以新事实重开" : "追加不符合项版本"}</button></footer>
        </form>
      </div>

      <aside className="ncr-verification-rail">
        <section className="panel">
          <div className="panel__header"><div><h2><ShieldCheck />关闭条件</h2><p>缺少任一项时都暂不能关闭。</p></div></div>
          <ul>{[
            ["root_cause_confirmed", "根因由技术责任人确认"],
            ["corrective_actions_linked", "已关联整改行动"],
            ["corrective_actions_completed", "全部整改行动完成"],
            ["verification_summary_present", "已有有效性验证结论"],
            ["confirmed_verification_evidence", "已有 confirmed 验证证据"],
          ].map(([key, label]) => {
            const passed = item.closure_gate[key as keyof typeof item.closure_gate];
            return <li key={key} className={passed ? "is-passed" : ""}>{passed ? <CheckCircle2 /> : <AlertOctagon />}<span>{label}</span></li>;
          })}</ul>
          <div className={`ncr-closure-status ${item.closure_gate.ready_for_closure ? "is-ready" : ""}`}><strong>{item.closure_gate.ready_for_closure ? "关闭资料已满足" : "条件不足，暂不能关闭"}</strong><span>即使关闭，项目阶段、技术签字和风险仍需独立决定。</span></div>
        </section>
        <section className="panel ncr-history">
          <div className="panel__header"><div><h2><History />验证历史</h2><p>{item.versions.length} 次保存记录</p></div></div>
          <ol>{item.versions.map((version) => <li key={version.nonconformity_version_id}><span /><div><small>{formatDate(version.created_at)} · v{version.version_no}</small><strong>{statusLabels[version.status]}</strong><p>{version.status === "closed" ? version.verification_summary : version.root_cause_summary || version.reason}</p><em>{version.changed_by}</em></div></li>)}</ol>
        </section>
      </aside>
    </div>
  );
}
