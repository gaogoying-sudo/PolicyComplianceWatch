import {
  CalendarClock,
  CheckCircle2,
  CircleSlash2,
  Flag,
  GitBranch,
  Milestone,
  PencilLine,
  Plus,
  ShieldCheck,
  X,
} from "lucide-react";
import { useMemo, useState } from "react";
import {
  api,
  formatDate,
  type CertificationProjectDetailResponse,
  type CertificationProjectWorkItemCreateBody,
  type CertificationProjectWorkItemUpdateBody,
} from "../../api/client";
import { EmptyState } from "../../components/ui";

type WorkItem = CertificationProjectDetailResponse["work_items"][number];
type WorkPlanSummary = CertificationProjectDetailResponse["work_plan_summary"];
type WorkItemStatus = CertificationProjectWorkItemUpdateBody["status"];
type WorkItemType = CertificationProjectWorkItemCreateBody["item_type"];

type Draft = {
  item_type: WorkItemType;
  gate_code: CertificationProjectWorkItemCreateBody["gate_code"];
  title: string;
  description: string;
  owner: string;
  status: WorkItemStatus;
  due_date: string;
  blocked_reason: string;
  completion_note: string;
  dependency_ids: string[];
  sequence_no: number;
  actor: string;
  reason: string;
  confirmScope: boolean;
  confirmBoundary: boolean;
};

const statusLabels: Record<WorkItemStatus, string> = {
  planned: "已计划",
  in_progress: "进行中",
  blocked: "已阻断",
  ready_for_review: "待复核",
  completed: "已完成",
  cancelled: "已取消",
};

const typeLabels: Record<WorkItemType, string> = {
  action: "行动",
  milestone: "里程碑",
  deliverable: "交付物",
};

const statusTone: Record<WorkItemStatus, string> = {
  planned: "neutral",
  in_progress: "info",
  blocked: "critical",
  ready_for_review: "warning",
  completed: "success",
  cancelled: "neutral",
};

const statusTransitions: Record<WorkItemStatus, WorkItemStatus[]> = {
  planned: ["planned", "in_progress", "blocked", "cancelled"],
  in_progress: ["in_progress", "blocked", "ready_for_review", "cancelled"],
  blocked: ["blocked", "in_progress", "cancelled"],
  ready_for_review: [
    "ready_for_review",
    "in_progress",
    "blocked",
    "completed",
    "cancelled",
  ],
  completed: ["completed"],
  cancelled: ["cancelled"],
};

function newDraft(items: WorkItem[]): Draft {
  return {
    item_type: "action",
    gate_code: "",
    title: "",
    description: "",
    owner: "",
    status: "planned",
    due_date: "",
    blocked_reason: "",
    completion_note: "",
    dependency_ids: [],
    sequence_no: Math.min(
      1000,
      Math.max(0, ...items.map((item) => item.sequence_no)) + 1,
    ),
    actor: "",
    reason: "",
    confirmScope: false,
    confirmBoundary: false,
  };
}

function editDraft(item: WorkItem): Draft {
  return {
    item_type: item.item_type,
    gate_code: item.gate_code,
    title: item.title,
    description: item.description,
    owner: item.owner,
    status: item.status,
    due_date: item.due_date,
    blocked_reason: item.blocked_reason,
    completion_note: item.completion_note,
    dependency_ids: [...item.dependency_ids],
    sequence_no: item.sequence_no,
    actor: "",
    reason: "",
    confirmScope: false,
    confirmBoundary: false,
  };
}

function WorkItemForm({
  item,
  items,
  projectId,
  projectUpdatedAt,
  onChanged,
  onClose,
}: {
  item: WorkItem | null;
  items: WorkItem[];
  projectId: string;
  projectUpdatedAt: string;
  onChanged: (value: CertificationProjectDetailResponse) => void;
  onClose: () => void;
}) {
  const [draft, setDraft] = useState<Draft>(() =>
    item ? editDraft(item) : newDraft(items),
  );
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");

  const dependencyOptions = items.filter(
    (candidate) =>
      candidate.work_item_id !== item?.work_item_id && candidate.status !== "cancelled",
  );
  const update = <K extends keyof Draft>(key: K, value: Draft[K]) => {
    setDraft((current) => {
      const isConfirmation = key === "confirmScope" || key === "confirmBoundary";
      return {
        ...current,
        [key]: value,
        confirmScope: key === "confirmScope"
          ? (value as boolean)
          : isConfirmation
            ? current.confirmScope
            : false,
        confirmBoundary: key === "confirmBoundary"
          ? (value as boolean)
          : isConfirmation
            ? current.confirmBoundary
            : false,
      };
    });
    setError("");
  };
  const toggleDependency = (dependencyId: string) => {
    if (
      !draft.dependency_ids.includes(dependencyId) &&
      draft.dependency_ids.length >= 10
    ) {
      setError("项目行动计划最多选择 10 个前置依赖");
      return;
    }
    const next = draft.dependency_ids.includes(dependencyId)
      ? draft.dependency_ids.filter((value) => value !== dependencyId)
      : [...draft.dependency_ids, dependencyId];
    update("dependency_ids", next);
  };

  const canSubmit =
    draft.title.trim().length >= 4 &&
    draft.owner.trim().length >= 2 &&
    draft.actor.trim().length >= 2 &&
    draft.reason.trim().length >= 4 &&
    draft.sequence_no >= 1 &&
    draft.sequence_no <= 1000 &&
    draft.confirmScope &&
    draft.confirmBoundary &&
    (draft.status !== "blocked" || draft.blocked_reason.trim().length >= 4) &&
    (draft.status !== "completed" || draft.completion_note.trim().length >= 4);

  async function submit() {
    if (!canSubmit || pending) return;
    setPending(true);
    setError("");
    try {
      const common = {
        item_type: draft.item_type,
        gate_code: draft.gate_code,
        title: draft.title.trim(),
        description: draft.description.trim(),
        owner: draft.owner.trim(),
        due_date: draft.due_date,
        dependency_ids: draft.dependency_ids,
        sequence_no: draft.sequence_no,
        expected_project_updated_at: projectUpdatedAt,
        actor: draft.actor.trim(),
        reason: draft.reason.trim(),
        confirm_plan_scope_and_dependencies: true as const,
      };
      const response = item
        ? await api.updateCertificationProjectWorkItem(projectId, item.work_item_id, {
            ...common,
            status: draft.status,
            blocked_reason: draft.status === "blocked" ? draft.blocked_reason.trim() : "",
            completion_note:
              draft.status === "completed" ? draft.completion_note.trim() : "",
            expected_item_version: item.current_version,
            acknowledge_completion_not_gate_or_signoff: true,
          })
        : await api.createCertificationProjectWorkItem(projectId, {
            ...common,
            acknowledge_local_plan_only_no_external_task: true,
          });
      onChanged(response);
      onClose();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "项目行动计划保存失败");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="project-work-plan-form">
      <header>
        <div>
          <strong>{item ? `修订 v${item.current_version}` : "建立行动计划项"}</strong>
          <span>人工计划只写本机私有库，不创建飞书任务或自动提醒。</span>
        </div>
        <button type="button" className="icon-button" aria-label="关闭行动计划表单" onClick={onClose}>
          <X size={16} />
        </button>
      </header>

      <div className="form-grid form-grid--three">
        <label className="form-field">
          <span>对象类型</span>
          <select value={draft.item_type} onChange={(event) => update("item_type", event.target.value as WorkItemType)}>
            <option value="action">行动</option>
            <option value="milestone">里程碑</option>
            <option value="deliverable">交付物</option>
          </select>
        </label>
        <label className="form-field">
          <span>关联 Gate</span>
          <select value={draft.gate_code} onChange={(event) => update("gate_code", event.target.value as Draft["gate_code"])}>
            <option value="">项目级</option>
            {Array.from({ length: 7 }, (_, index) => `G${index}`).map((gate) => <option value={gate} key={gate}>{gate}</option>)}
          </select>
        </label>
        <label className="form-field">
          <span>顺序</span>
          <input type="number" min={1} max={1000} value={draft.sequence_no} onChange={(event) => update("sequence_no", Number(event.target.value))} />
        </label>
      </div>
      <label className="form-field">
        <span>标题 *</span>
        <input required minLength={4} maxLength={240} value={draft.title} onChange={(event) => update("title", event.target.value)} placeholder="例如：确认 G0 产品、型号与市场范围" />
      </label>
      <label className="form-field">
        <span>完成定义 / 输出说明</span>
        <textarea maxLength={2000} value={draft.description} onChange={(event) => update("description", event.target.value)} placeholder="说明该项需要形成什么可复核输出，不填写推断性业务结论。" />
      </label>
      <div className="form-grid form-grid--three">
        <label className="form-field">
          <span>责任人 *</span>
          <input required minLength={2} maxLength={160} value={draft.owner} onChange={(event) => update("owner", event.target.value)} />
        </label>
        <label className="form-field">
          <span>截止日期</span>
          <input type="date" value={draft.due_date} onChange={(event) => update("due_date", event.target.value)} />
        </label>
        {item ? (
          <label className="form-field">
            <span>当前状态</span>
            <select value={draft.status} onChange={(event) => update("status", event.target.value as WorkItemStatus)} disabled={item.status === "completed" || item.status === "cancelled"}>
              {statusTransitions[item.status].map((value) => <option value={value} key={value}>{statusLabels[value]}</option>)}
            </select>
          </label>
        ) : <div className="project-work-plan-form__initial"><span>初始状态</span><strong>已计划</strong></div>}
      </div>

      {draft.status === "blocked" ? (
        <label className="form-field">
          <span>阻断原因 *</span>
          <textarea required minLength={4} maxLength={1000} value={draft.blocked_reason} onChange={(event) => update("blocked_reason", event.target.value)} />
        </label>
      ) : null}
      {draft.status === "completed" ? (
        <label className="form-field">
          <span>完成人工确认 *</span>
          <textarea required minLength={4} maxLength={2000} value={draft.completion_note} onChange={(event) => update("completion_note", event.target.value)} placeholder="记录已核对的输出；这不会批准 Gate 或完成技术签字。" />
        </label>
      ) : null}

      <fieldset className="project-work-plan-dependencies">
        <legend>前置依赖 · 最多 10 项</legend>
        {dependencyOptions.length ? dependencyOptions.map((dependency) => (
          <label key={dependency.work_item_id}>
            <input
              type="checkbox"
              checked={draft.dependency_ids.includes(dependency.work_item_id)}
              disabled={
                !draft.dependency_ids.includes(dependency.work_item_id) &&
                draft.dependency_ids.length >= 10
              }
              onChange={() => toggleDependency(dependency.work_item_id)}
            />
            <span><strong>{dependency.title}</strong><small>{statusLabels[dependency.status]} · {dependency.owner}</small></span>
          </label>
        )) : <span className="project-work-plan-dependencies__empty">暂无可选择的既有行动项。</span>}
      </fieldset>

      <div className="form-grid form-grid--two">
        <label className="form-field">
          <span>本机操作人 *</span>
          <input required minLength={2} maxLength={120} value={draft.actor} onChange={(event) => update("actor", event.target.value)} />
        </label>
        <label className="form-field">
          <span>本次原因 *</span>
          <input required minLength={4} maxLength={1000} value={draft.reason} onChange={(event) => update("reason", event.target.value)} />
        </label>
      </div>
      <div className="project-control-confirmations">
        <label><input type="checkbox" checked={draft.confirmScope} onChange={(event) => update("confirmScope", event.target.checked)} /><span>我已核对本项范围、责任、Gate 与前置依赖；系统不会从候选消息自动填写。</span></label>
        <label><input type="checkbox" checked={draft.confirmBoundary} onChange={(event) => update("confirmBoundary", event.target.checked)} /><span>{item ? "我确认状态完成只代表本行动项的人工记录，不批准 Gate、不完成技术签字。" : "我确认该计划只写本机，不创建飞书任务、不发送提醒或消息。"}</span></label>
      </div>
      {error ? <div className="inline-feedback inline-feedback--error" role="alert">{error}</div> : null}
      <div className="project-control-actions">
        <span>{item ? `提交绑定项目令牌与行动项 v${item.current_version}` : "提交后建立不可变 v1 履历"}</span>
        <button type="button" className="button button--primary" disabled={!canSubmit || pending} onClick={submit}>
          {pending ? "保存中…" : item ? "保存修订" : "建立计划项"}
        </button>
      </div>
    </div>
  );
}

export function ProjectWorkPlan({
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
  items: WorkItem[];
  summary: WorkPlanSummary;
  onChanged: (value: CertificationProjectDetailResponse) => void;
}) {
  const [editingId, setEditingId] = useState("");
  const itemById = useMemo(
    () => new Map(items.map((item) => [item.work_item_id, item])),
    [items],
  );
  const editingItem = itemById.get(editingId) ?? null;
  const nextAction = summary.next_action_item_id
    ? itemById.get(summary.next_action_item_id)
    : undefined;

  return (
    <section className="panel project-work-plan">
      <div className="panel__header">
        <div>
          <h2>项目行动计划</h2>
          <p>独立记录 WBS、里程碑、交付物、责任、截止和依赖；完成项不会自动改变 Gate 或技术签字。</p>
        </div>
        <button className="button button--ghost" type="button" disabled={projectStatus !== "active"} onClick={() => setEditingId((value) => value === "new" ? "" : "new")}>
          <Plus size={15} />建立计划项
        </button>
      </div>

      <div className="project-work-plan-summary" aria-label="项目行动计划统计">
        <span><small>开放</small><strong>{summary.open}</strong></span>
        <span><small>进行中</small><strong>{summary.in_progress}</strong></span>
        <span className={summary.blocked ? "is-attention" : ""}><small>阻断</small><strong>{summary.blocked}</strong></span>
        <span><small>待复核</small><strong>{summary.ready_for_review}</strong></span>
        <span><small>已完成</small><strong>{summary.completed}</strong></span>
        <span className={summary.overdue ? "is-attention" : ""}><small>逾期</small><strong>{summary.overdue}</strong></span>
      </div>

      {nextAction ? (
        <div className={`project-next-action project-next-action--${statusTone[nextAction.status]}`}>
          <Flag size={18} />
          <div><small>当前下一动作 · {statusLabels[nextAction.status]}</small><strong>{nextAction.title}</strong><span>{nextAction.owner}{nextAction.due_date ? ` · 截止 ${nextAction.due_date}` : " · 未设截止"}</span></div>
          <button type="button" className="project-manage-button" onClick={() => setEditingId(nextAction.work_item_id)}><PencilLine size={14} />管理</button>
        </div>
      ) : (
        <div className="project-next-action project-next-action--empty"><ShieldCheck size={18} /><span>尚无开放行动项；这不代表项目或当前 Gate 已完成。</span></div>
      )}

      {editingId === "new" ? (
        <WorkItemForm item={null} items={items} projectId={projectId} projectUpdatedAt={projectUpdatedAt} onChanged={onChanged} onClose={() => setEditingId("")} />
      ) : null}

      {items.length ? (
        <div className="project-work-plan-list">
          {items.map((item) => (
            <article className={`project-work-item project-work-item--${item.status}`} key={item.work_item_id}>
              <div className="project-work-item__rail"><span>{item.sequence_no}</span>{item.item_type === "milestone" ? <Milestone size={16} /> : item.item_type === "deliverable" ? <CheckCircle2 size={16} /> : <Flag size={16} />}</div>
              <div className="project-work-item__content">
                <header>
                  <div><small>{typeLabels[item.item_type]} · {item.gate_code || "项目级"}</small><strong>{item.title}</strong></div>
                  <span className={`badge badge--${statusTone[item.status]}`}>{statusLabels[item.status]}</span>
                </header>
                {item.description ? <p>{item.description}</p> : null}
                <div className="project-work-item__meta">
                  <span>{item.owner}</span>
                  <span><CalendarClock size={13} />{item.due_date || "未设截止"}</span>
                  <span><GitBranch size={13} />{item.dependency_ids.length} 个依赖</span>
                  <span>v{item.current_version}</span>
                </div>
                {item.blocked_reason ? <div className="project-work-item__reason"><CircleSlash2 size={15} /><span>{item.blocked_reason}</span></div> : null}
                {item.completion_note ? <div className="project-work-item__reason project-work-item__reason--success"><CheckCircle2 size={15} /><span>{item.completion_note}</span></div> : null}
                {item.dependency_ids.length ? (
                  <div className="project-work-item__dependencies">
                    {item.dependency_ids.map((dependencyId) => {
                      const dependency = itemById.get(dependencyId);
                      const blocked = item.blocking_dependency_ids.includes(dependencyId);
                      return <span className={blocked ? "is-blocking" : ""} key={dependencyId}>{dependency?.title ?? dependencyId}{blocked ? " · 未完成" : " · 已完成"}</span>;
                    })}
                  </div>
                ) : null}
                <div className="project-work-item__actions">
                  <details>
                    <summary>不可变履历 · {item.versions.length}</summary>
                    <div>{item.versions.map((version) => <span key={version.work_item_version_id}><strong>v{version.version_no} · {statusLabels[version.status]}</strong><small>{version.changed_by} · {formatDate(version.created_at)}</small></span>)}</div>
                  </details>
                  <button type="button" className="project-manage-button" disabled={projectStatus !== "active" || item.status === "completed" || item.status === "cancelled"} onClick={() => setEditingId((value) => value === item.work_item_id ? "" : item.work_item_id)}><PencilLine size={14} />管理</button>
                </div>
                {editingId === item.work_item_id ? (
                  <WorkItemForm item={editingItem} items={items} projectId={projectId} projectUpdatedAt={projectUpdatedAt} onChanged={onChanged} onClose={() => setEditingId("")} />
                ) : null}
              </div>
            </article>
          ))}
        </div>
      ) : (
        <EmptyState title="尚无项目行动计划" body="项目建档不自动生成 WBS。由责任人先建立一个明确的下一动作，并核对责任、截止、Gate 与前置依赖。" />
      )}
    </section>
  );
}
