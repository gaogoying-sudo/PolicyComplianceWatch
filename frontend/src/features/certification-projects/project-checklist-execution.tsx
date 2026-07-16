import {
  AlertTriangle,
  CheckCircle2,
  CircleDashed,
  ClipboardPenLine,
  PencilLine,
  ShieldCheck,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  api,
  type CertificationProjectChecklistDetailResponse,
  type CertificationProjectChecklistExecutionUpsertBody,
} from "../../api/client";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  LocalActorHelp,
} from "../../components/ui";
import { useResource } from "../../hooks/useResource";
import {
  buildControlEvidencePayload,
  ControlEvidenceFields,
  emptyControlEvidenceDraft,
  hasControlEvidenceDraft,
  MutationReceipt,
  retainedControlEvidence,
} from "./shared";

type ChecklistItem = CertificationProjectChecklistDetailResponse["project_checklist"]["items"][number];
type Execution = CertificationProjectChecklistDetailResponse["executions"][number];
type ExecutionStatus = CertificationProjectChecklistExecutionUpsertBody["status"];
type DeviationStatus = CertificationProjectChecklistExecutionUpsertBody["deviation_status"];

const statusLabels: Record<ExecutionStatus, string> = {
  not_started: "未开始",
  in_progress: "进行中",
  blocked: "受阻",
  completed: "已完成",
  not_applicable: "不适用",
};

const deviationLabels: Record<DeviationStatus, string> = {
  none: "未记录偏差",
  open: "偏差待处理",
  addressed: "偏差已处理",
};

function tone(status: ExecutionStatus) {
  if (status === "completed") return "success";
  if (status === "blocked") return "critical";
  if (status === "in_progress") return "warning";
  return "neutral";
}

export function ProjectChecklistExecution({
  projectId,
  projectChecklistId,
  projectUpdatedAt,
  enabled,
  onProjectUpdatedAt,
}: {
  projectId: string;
  projectChecklistId: string;
  projectUpdatedAt: string;
  enabled: boolean;
  onProjectUpdatedAt: (updatedAt: string) => void;
}) {
  const resource = useResource(
    () => api.certificationProjectChecklist(projectId, projectChecklistId),
    [projectId, projectChecklistId, projectUpdatedAt],
    enabled,
  );
  const [selectedItemId, setSelectedItemId] = useState("");
  const [owner, setOwner] = useState("");
  const [plannedDate, setPlannedDate] = useState("");
  const [status, setStatus] = useState<ExecutionStatus>("not_started");
  const [executionNote, setExecutionNote] = useState("");
  const [deviationStatus, setDeviationStatus] = useState<DeviationStatus>("none");
  const [deviationSummary, setDeviationSummary] = useState("");
  const [evidenceDraft, setEvidenceDraft] = useState(emptyControlEvidenceDraft);
  const [actor, setActor] = useState("");
  const [reason, setReason] = useState("");
  const [scopeConfirmed, setScopeConfirmed] = useState(false);
  const [boundaryAcknowledged, setBoundaryAcknowledged] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [saved, setSaved] = useState(false);
  const lastSavedProjectUpdatedAt = useRef("");

  const data = resource.data;
  const executionByItem = useMemo(
    () => new Map((data?.executions ?? []).map((item) => [item.source_item_id, item])),
    [data?.executions],
  );
  const selectedItem = data?.project_checklist.items.find(
    (item) => item.source_item_id === selectedItemId,
  ) ?? null;
  const selectedExecution = selectedItemId
    ? executionByItem.get(selectedItemId) ?? null
    : null;
  const retainedEvidence = useMemo(
    () => retainedControlEvidence(selectedExecution?.evidence_refs ?? []),
    [selectedExecution?.evidence_refs],
  );

  function clearConfirmations() {
    setScopeConfirmed(false);
    setBoundaryAcknowledged(false);
    setSaved(false);
    setError(null);
  }

  function editItem(item: ChecklistItem) {
    const execution = executionByItem.get(item.source_item_id);
    setSelectedItemId(item.source_item_id);
    setOwner(execution?.owner ?? "");
    setPlannedDate(execution?.planned_date ?? "");
    setStatus(execution?.status ?? "not_started");
    setExecutionNote(execution?.execution_note ?? "");
    setDeviationStatus(execution?.deviation_status ?? "none");
    setDeviationSummary(execution?.deviation_summary ?? "");
    setEvidenceDraft(emptyControlEvidenceDraft());
    setActor("");
    setReason("");
    clearConfirmations();
  }

  useEffect(() => {
    setSelectedItemId("");
    setSaved(false);
    setError(null);
  }, [projectChecklistId]);

  useEffect(() => {
    if (lastSavedProjectUpdatedAt.current === projectUpdatedAt) {
      lastSavedProjectUpdatedAt.current = "";
      return;
    }
    setSelectedItemId("");
    setScopeConfirmed(false);
    setBoundaryAcknowledged(false);
    setSaved(false);
    setError(null);
  }, [projectUpdatedAt]);

  const hasContentChange = Boolean(
    selectedItem && (
      !selectedExecution ||
      owner.trim() !== selectedExecution.owner ||
      plannedDate !== selectedExecution.planned_date ||
      status !== selectedExecution.status ||
      executionNote.trim() !== selectedExecution.execution_note ||
      deviationStatus !== selectedExecution.deviation_status ||
      deviationSummary.trim() !== selectedExecution.deviation_summary ||
      hasControlEvidenceDraft(evidenceDraft)
    ),
  );

  const ready = Boolean(
    data &&
      selectedItem &&
      data.project_status === "active" &&
      owner.trim().length >= 2 &&
      actor.trim().length >= 2 &&
      reason.trim().length >= 4 &&
      hasContentChange &&
      scopeConfirmed &&
      boundaryAcknowledged,
  );

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!ready || !data || !selectedItem || pending) return;
    setPending(true);
    setError(null);
    setSaved(false);
    try {
      const evidenceRefs = buildControlEvidencePayload(
        retainedEvidence,
        evidenceDraft,
      );
      const updated = await api.saveCertificationProjectChecklistExecution(
        projectId,
        projectChecklistId,
        selectedItem.source_item_id,
        {
          owner: owner.trim(),
          planned_date: plannedDate,
          status,
          execution_note: executionNote.trim(),
          deviation_status: deviationStatus,
          deviation_summary: deviationSummary.trim(),
          evidence_refs: evidenceRefs,
          expected_project_updated_at: projectUpdatedAt,
          expected_execution_version: selectedExecution?.current_version ?? 0,
          actor: actor.trim(),
          reason: reason.trim(),
          confirm_item_scope_and_evidence_reviewed: true,
          acknowledge_execution_not_ncr_signoff_or_gate: true,
        },
      );
      resource.replace(updated);
      setEvidenceDraft(emptyControlEvidenceDraft());
      setScopeConfirmed(false);
      setBoundaryAcknowledged(false);
      setSaved(true);
      lastSavedProjectUpdatedAt.current = updated.project_updated_at;
      onProjectUpdatedAt(updated.project_updated_at);
    } catch (caught) {
      setError(caught);
    } finally {
      setPending(false);
    }
  }

  if (!enabled) return null;
  if (resource.loading || (!resource.data && !resource.error)) {
    return <LoadingState label="正在读取这份 Checklist 的项目执行记录…" />;
  }
  if (resource.error || !data) {
    return (
      <ErrorState
        error={resource.error}
        onRetry={resource.refresh}
        message="未能读取项目执行记录。副本和项目状态没有发生变化，请重试。"
      />
    );
  }

  const summary = data.execution_summary;
  return (
    <section className="project-checklist-execution" aria-label="Checklist 人工执行记录">
      <header>
        <div>
          <small>独立执行版本链</small>
          <strong>人工分配、记录结果与偏差</strong>
        </div>
        <span>{summary.completed + summary.not_applicable}/{summary.total_items} 已收尾</span>
      </header>

      <div className="project-checklist-execution__summary">
        <span><small>未记录</small><strong>{summary.unrecorded}</strong></span>
        <span><small>进行中</small><strong>{summary.in_progress}</strong></span>
        <span><small>受阻</small><strong>{summary.blocked}</strong></span>
        <span><small>开放偏差</small><strong>{summary.open_deviations}</strong></span>
      </div>

      <div className="project-checklist-execution__boundary">
        <ShieldCheck size={17} />
        <span>执行记录不会修改固定副本，也不会自动创建风险、NCR、技术签字或 Gate 决定。</span>
      </div>

      <div className="project-checklist-execution__items">
        {data.project_checklist.items.map((item) => {
          const execution = executionByItem.get(item.source_item_id);
          const terminal = execution?.status === "completed" || execution?.status === "not_applicable";
          return (
            <article key={item.source_item_id}>
              <span>{item.source_position}</span>
              <div>
                <small>{item.domain || "未填写领域"} · {item.module || "未填写模块"}</small>
                <strong>{item.check_item || "未填写检查项"}</strong>
                {execution ? (
                  <p>{execution.owner} · {execution.planned_date || "未排日期"} · 第 {execution.current_version} 版{execution.deviation_status === "open" ? " · 有待处理偏差" : ""}</p>
                ) : <p>尚未分配责任或记录执行状态</p>}
              </div>
              <span className={`badge badge--${execution ? tone(execution.status) : "neutral"}`}>
                {execution ? statusLabels[execution.status] : "未记录"}
              </span>
              <button
                type="button"
                className="project-manage-button"
                disabled={data.project_status !== "active" || terminal}
                onClick={() => editItem(item)}
              >
                <PencilLine size={14} />{execution ? "更新" : "记录"}
              </button>
            </article>
          );
        })}
      </div>

      {!data.executions.length && !selectedItem ? (
        <EmptyState
          title="尚未记录执行"
          body="从具体检查项开始人工分配责任人、计划日期与状态；系统不会从历史原件代填。"
        />
      ) : null}

      {selectedItem ? (
        <form className="project-checklist-execution-form" onSubmit={submit}>
          <div className="project-checklist-execution-form__title">
            <ClipboardPenLine size={19} />
            <div><small>第 {selectedItem.source_position} 项</small><strong>{selectedItem.check_item}</strong></div>
            <button type="button" onClick={() => setSelectedItemId("")}>关闭</button>
          </div>
          {selectedExecution?.status === "blocked" ? (
            <div className="project-checklist-execution-form__warning">
              <AlertTriangle size={17} /><span>当前记录受阻；如偏差需要进入正式整改，请另行人工登记不符合项。</span>
            </div>
          ) : null}
          <div className="form-grid form-grid--three">
            <label className="form-field">
              <span>执行责任人 *</span>
              <input value={owner} minLength={2} maxLength={160} onChange={(event) => { setOwner(event.target.value); clearConfirmations(); }} />
            </label>
            <label className="form-field">
              <span>计划日期</span>
              <input type="date" value={plannedDate} onChange={(event) => { setPlannedDate(event.target.value); clearConfirmations(); }} />
            </label>
            <label className="form-field">
              <span>执行状态 *</span>
              <select value={status} onChange={(event) => { setStatus(event.target.value as ExecutionStatus); clearConfirmations(); }}>
                {Object.entries(statusLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
          </div>
          <label className="form-field">
            <span>执行事实或状态说明{status === "completed" || status === "blocked" || status === "not_applicable" ? " *" : ""}</span>
            <textarea value={executionNote} maxLength={3000} onChange={(event) => { setExecutionNote(event.target.value); clearConfirmations(); }} placeholder="只记录人工核对后的事实；不要把计划或推测写成已完成。" />
          </label>
          <div className="form-grid form-grid--two">
            <label className="form-field">
              <span>偏差状态</span>
              <select value={deviationStatus} onChange={(event) => { const value = event.target.value as DeviationStatus; setDeviationStatus(value); if (value === "none") setDeviationSummary(""); clearConfirmations(); }}>
                {Object.entries(deviationLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
            <label className="form-field">
              <span>偏差说明{deviationStatus === "none" ? "" : " *"}</span>
              <input value={deviationSummary} disabled={deviationStatus === "none"} maxLength={3000} onChange={(event) => { setDeviationSummary(event.target.value); clearConfirmations(); }} />
            </label>
          </div>

          <ControlEvidenceFields
            value={evidenceDraft}
            retained={retainedEvidence}
            onChange={(next) => {
              setEvidenceDraft(next);
              clearConfirmations();
            }}
          />

          <div className="form-grid form-grid--two">
            <label className="form-field"><span>本机操作人 *</span><input value={actor} minLength={2} maxLength={120} onChange={(event) => { setActor(event.target.value); clearConfirmations(); }} /><LocalActorHelp /></label>
            <label className="form-field"><span>本次更新原因 *</span><input value={reason} minLength={4} maxLength={1000} onChange={(event) => { setReason(event.target.value); clearConfirmations(); }} /></label>
          </div>
          <div className="project-control-confirm">
            <label><input type="checkbox" checked={scopeConfirmed} onChange={(event) => setScopeConfirmed(event.target.checked)} /><span>我已核对本项目固定副本中的具体检查项、当前执行事实和提交的对象级证据。</span></label>
            <label><input type="checkbox" checked={boundaryAcknowledged} onChange={(event) => setBoundaryAcknowledged(event.target.checked)} /><span>我理解本记录不会自动创建风险或 NCR，不会完成技术签字、批准 Gate 或向外部发送内容。</span></label>
          </div>
          {saved ? <MutationReceipt detail="固定副本未改变；风险、NCR、签字、Gate 和外部状态均未改变。">执行记录已保存为新版本</MutationReceipt> : null}
          {error ? <ErrorState error={error} message="执行记录未保存。请刷新后重新核对项目版本、检查项、证据和确认内容。" /> : null}
          <footer>
            <span>{selectedExecution ? (hasContentChange ? `当前第 ${selectedExecution.current_version} 版；保存后追加新版本。` : "当前内容未变化；修改执行事实、状态、责任或证据后才能保存。") : "首次保存将建立第 1 版执行记录。"}</span>
            <button className="button button--primary" type="submit" disabled={!ready || pending}>{pending ? "正在保存…" : "确认保存执行记录"}</button>
          </footer>
        </form>
      ) : null}

      <div className="project-checklist-execution__legend">
        {summary.completed ? <CheckCircle2 size={15} /> : <CircleDashed size={15} />}
        <span>“已完成”只表示该检查项有人工说明和 confirmed 证据，不等于专业签字或 Gate 放行。</span>
      </div>
    </section>
  );
}
