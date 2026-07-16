import {
  Beaker,
  CalendarDays,
  CheckCircle2,
  CircleSlash2,
  ClipboardCheck,
  FileWarning,
  FlaskConical,
  History,
  Link2,
  PencilLine,
  PlayCircle,
  Plus,
  ShieldCheck,
  TriangleAlert,
  X,
} from "lucide-react";
import { useMemo, useState } from "react";
import {
  api,
  formatDate,
  type CertificationControlEvidenceRefInput,
  type CertificationProjectDetailResponse,
  type CertificationProjectTestPlanCreateBody,
  type CertificationProjectTestPlanUpdateBody,
  type CertificationProjectTestRunCreateBody,
  type CertificationProjectTestRunUpdateBody,
} from "../../api/client";
import { EmptyState } from "../../components/ui";

type TestPlan = CertificationProjectDetailResponse["test_plans"][number];
type TestRun = TestPlan["runs"][number];
type Baseline = CertificationProjectDetailResponse["configuration_baselines"][number];
type Summary = CertificationProjectDetailResponse["test_execution_summary"];
type PlanStatus = CertificationProjectTestPlanUpdateBody["status"];
type RunStatus = CertificationProjectTestRunUpdateBody["status"];
type RunResult = CertificationProjectTestRunUpdateBody["result"];
type EvidenceStatus = CertificationControlEvidenceRefInput["evidence_status"];

type EvidenceDraft = {
  source_url: string;
  label: string;
  evidence_status: EvidenceStatus;
  note: string;
};

type PlanDraft = {
  baseline_id: string;
  gate_code: CertificationProjectTestPlanCreateBody["gate_code"];
  title: string;
  test_type: CertificationProjectTestPlanCreateBody["test_type"];
  laboratory: string;
  test_basis: string;
  model_scope: string[];
  sample_configuration: string;
  software_version: string;
  operating_modes: string;
  worst_case_rationale: string;
  planned_start_date: string;
  planned_end_date: string;
  owner: string;
  status: PlanStatus;
  evidence: EvidenceDraft;
  actor: string;
  reason: string;
  confirmScope: boolean;
  confirmBoundary: boolean;
};

type RunDraft = {
  run_label: string;
  sample_identifier: string;
  operator_label: string;
  started_on: string;
  ended_on: string;
  status: RunStatus;
  result: RunResult;
  factual_observation: string;
  deviation_summary: string;
  evidence: EvidenceDraft;
  actor: string;
  reason: string;
  confirmFacts: boolean;
  confirmBoundary: boolean;
};

const emptyEvidence = (): EvidenceDraft => ({
  source_url: "",
  label: "",
  evidence_status: "candidate",
  note: "",
});

const planStatusLabels: Record<PlanStatus, string> = {
  draft: "草稿",
  ready_for_review: "待复核",
  scheduled: "已排期",
  in_execution: "执行中",
  closed: "已关闭",
  cancelled: "已取消",
};

const planStatusTone: Record<PlanStatus, string> = {
  draft: "neutral",
  ready_for_review: "warning",
  scheduled: "info",
  in_execution: "warning",
  closed: "success",
  cancelled: "neutral",
};

const planTransitions: Record<PlanStatus, PlanStatus[]> = {
  draft: ["draft", "ready_for_review", "cancelled"],
  ready_for_review: ["draft", "ready_for_review", "scheduled", "cancelled"],
  scheduled: ["ready_for_review", "scheduled", "in_execution", "cancelled"],
  in_execution: ["in_execution", "closed"],
  closed: ["closed"],
  cancelled: ["cancelled"],
};

const runStatusLabels: Record<RunStatus, string> = {
  planned: "待执行",
  in_progress: "执行中",
  completed: "已完成",
  aborted: "已中止",
};

const runResultLabels: Record<RunResult, string> = {
  unassessed: "未评估",
  pass: "通过",
  fail: "失败",
  partial: "部分完成",
  invalidated: "已作废",
};

const runTransitions: Record<RunStatus, RunStatus[]> = {
  planned: ["planned", "in_progress", "aborted"],
  in_progress: ["in_progress", "completed", "aborted"],
  completed: ["completed"],
  aborted: ["aborted"],
};

const testTypeLabels: Record<CertificationProjectTestPlanCreateBody["test_type"], string> = {
  internal_precheck: "内部摸底",
  third_party_formal: "第三方正式测试",
  witnessed: "目击测试",
  verification: "验证/补测",
  other: "其他人工计划",
};

function uniqueLines(value: string): string[] {
  return [...new Set(value.split(/\r?\n/).map((item) => item.trim()).filter(Boolean))];
}

function retainedEvidence(
  evidence: TestPlan["evidence_refs"] | TestRun["evidence_refs"],
): CertificationControlEvidenceRefInput[] {
  return evidence.flatMap((item) =>
    item.source_kind === "https" && item.source_url
      ? [{
          source_kind: "https" as const,
          source_ref: "" as const,
          source_url: item.source_url,
          source_version: "" as const,
          label: item.label,
          evidence_status: item.evidence_status,
          note: item.note,
        }]
      : [],
  );
}

function evidencePayload(
  retained: CertificationControlEvidenceRefInput[],
  draft: EvidenceDraft,
): CertificationControlEvidenceRefInput[] {
  const sourceUrl = draft.source_url.trim();
  const label = draft.label.trim();
  if (!sourceUrl && !label && !draft.note.trim()) return retained;
  if (!sourceUrl || label.length < 2) {
    throw new Error("新增证据需要 HTTPS URL 和至少 2 个字符的标签。");
  }
  let parsed: URL;
  try {
    parsed = new URL(sourceUrl);
  } catch {
    throw new Error("证据来源必须是有效的 HTTPS URL。");
  }
  if (parsed.protocol !== "https:") throw new Error("证据来源只允许 HTTPS URL。");
  if (retained.length >= 20) throw new Error("单个测试对象最多保留 20 条证据引用。");
  return [...retained, {
    source_kind: "https",
    source_ref: "",
    source_url: sourceUrl,
    source_version: "",
    label,
    evidence_status: draft.evidence_status,
    note: draft.note.trim(),
  }];
}

function EvidenceFields({
  value,
  onChange,
  retainedCount,
  disabled = false,
}: {
  value: EvidenceDraft;
  onChange: (value: EvidenceDraft) => void;
  retainedCount: number;
  disabled?: boolean;
}) {
  const update = <K extends keyof EvidenceDraft>(key: K, next: EvidenceDraft[K]) =>
    onChange({ ...value, [key]: next });
  return (
    <fieldset className="test-execution-evidence" disabled={disabled}>
      <legend><Link2 size={14} />{disabled ? "对象级证据已锁定" : "新增对象级证据"}{retainedCount ? ` · 已保留 ${retainedCount} 条` : ""}</legend>
      <div className="form-grid form-grid--two">
        <label className="form-field"><span>HTTPS 原始来源</span><input type="url" value={value.source_url} onChange={(event) => update("source_url", event.target.value)} placeholder="https://…/test-evidence" /></label>
        <label className="form-field"><span>证据标签</span><input minLength={2} maxLength={300} value={value.label} onChange={(event) => update("label", event.target.value)} placeholder="说明该链接证明的对象与范围" /></label>
      </div>
      <div className="form-grid form-grid--two">
        <label className="form-field"><span>证据状态</span><select value={value.evidence_status} onChange={(event) => update("evidence_status", event.target.value as EvidenceStatus)}><option value="candidate">候选</option><option value="partial">部分佐证</option><option value="confirmed">已确认</option></select></label>
        <label className="form-field"><span>最小定位备注</span><input maxLength={500} value={value.note} onChange={(event) => update("note", event.target.value)} placeholder="只写足以复核的定位说明" /></label>
      </div>
    </fieldset>
  );
}

function newPlanDraft(baselines: Baseline[]): PlanDraft {
  return {
    baseline_id: baselines[0]?.baseline_id ?? "",
    gate_code: "G2",
    title: "",
    test_type: "internal_precheck",
    laboratory: "",
    test_basis: "",
    model_scope: [],
    sample_configuration: "",
    software_version: "",
    operating_modes: "",
    worst_case_rationale: "",
    planned_start_date: "",
    planned_end_date: "",
    owner: "",
    status: "draft",
    evidence: emptyEvidence(),
    actor: "",
    reason: "",
    confirmScope: false,
    confirmBoundary: false,
  };
}

function editPlanDraft(plan: TestPlan): PlanDraft {
  return {
    baseline_id: plan.baseline_id,
    gate_code: plan.gate_code,
    title: plan.title,
    test_type: plan.test_type,
    laboratory: plan.laboratory,
    test_basis: plan.test_basis.join("\n"),
    model_scope: [...plan.model_scope],
    sample_configuration: plan.sample_configuration,
    software_version: plan.software_version,
    operating_modes: plan.operating_modes.join("\n"),
    worst_case_rationale: plan.worst_case_rationale,
    planned_start_date: plan.planned_start_date,
    planned_end_date: plan.planned_end_date,
    owner: plan.owner,
    status: plan.status,
    evidence: emptyEvidence(),
    actor: "",
    reason: "",
    confirmScope: false,
    confirmBoundary: false,
  };
}

function TestPlanForm({
  plan,
  baselines,
  projectId,
  projectUpdatedAt,
  projectModels,
  onChanged,
  onClose,
}: {
  plan: TestPlan | null;
  baselines: Baseline[];
  projectId: string;
  projectUpdatedAt: string;
  projectModels: string[];
  onChanged: (detail: CertificationProjectDetailResponse) => void;
  onClose: () => void;
}) {
  const [draft, setDraft] = useState<PlanDraft>(() =>
    plan ? editPlanDraft(plan) : newPlanDraft(baselines),
  );
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const selectedBaseline = baselines.find((item) => item.baseline_id === draft.baseline_id);
  const executionLocked = Boolean(plan?.runs.length);
  const retained = plan ? retainedEvidence(plan.evidence_refs) : [];

  function update<K extends keyof PlanDraft>(key: K, value: PlanDraft[K]) {
    const confirmation = key === "confirmScope" || key === "confirmBoundary";
    setDraft((current) => ({
      ...current,
      [key]: value,
      confirmScope: key === "confirmScope" ? value as boolean : confirmation ? current.confirmScope : false,
      confirmBoundary: key === "confirmBoundary" ? value as boolean : confirmation ? current.confirmBoundary : false,
    }));
    setError("");
  }

  function toggleModel(model: string) {
    update(
      "model_scope",
      draft.model_scope.includes(model)
        ? draft.model_scope.filter((item) => item !== model)
        : [...draft.model_scope, model],
    );
  }

  const basis = uniqueLines(draft.test_basis);
  const modes = uniqueLines(draft.operating_modes);
  const evidenceConfirmed = [...retained, ...(draft.evidence.evidence_status === "confirmed" && draft.evidence.source_url.trim() ? [{ evidence_status: "confirmed" }] : [])]
    .some((item) => item.evidence_status === "confirmed");
  const canSubmit = Boolean(
    selectedBaseline &&
    draft.title.trim().length >= 4 &&
    draft.laboratory.trim().length >= 2 &&
    basis.length &&
    draft.model_scope.length &&
    draft.sample_configuration.trim().length >= 8 &&
    modes.length &&
    draft.worst_case_rationale.trim().length >= 8 &&
    draft.owner.trim().length >= 2 &&
    draft.actor.trim().length >= 2 &&
    draft.reason.trim().length >= 4 &&
    draft.confirmScope &&
    draft.confirmBoundary &&
    (!draft.planned_start_date || !draft.planned_end_date || draft.planned_end_date >= draft.planned_start_date) &&
    (!["ready_for_review", "scheduled", "in_execution", "closed"].includes(draft.status) || evidenceConfirmed) &&
    (!["scheduled", "in_execution", "closed"].includes(draft.status) || (draft.planned_start_date && draft.planned_end_date)),
  );

  async function submit() {
    if (!canSubmit || !selectedBaseline || pending) return;
    setPending(true);
    setError("");
    try {
      const common = {
        baseline_id: selectedBaseline.baseline_id,
        expected_baseline_version: selectedBaseline.current_version,
        gate_code: draft.gate_code,
        title: draft.title.trim(),
        test_type: draft.test_type,
        laboratory: draft.laboratory.trim(),
        test_basis: basis,
        model_scope: draft.model_scope,
        sample_configuration: draft.sample_configuration.trim(),
        software_version: draft.software_version.trim(),
        operating_modes: modes,
        worst_case_rationale: draft.worst_case_rationale.trim(),
        planned_start_date: draft.planned_start_date,
        planned_end_date: draft.planned_end_date,
        owner: draft.owner.trim(),
        evidence_refs: evidencePayload(retained, draft.evidence),
        expected_project_updated_at: projectUpdatedAt,
        actor: draft.actor.trim(),
        reason: draft.reason.trim(),
        confirm_sample_basis_and_worst_case: true as const,
        acknowledge_plan_not_gate_signoff_or_dispatch: true as const,
      };
      const response = plan
        ? await api.updateCertificationProjectTestPlan(projectId, plan.test_plan_id, {
            ...common,
            status: draft.status,
            expected_test_plan_version: plan.current_version,
          })
        : await api.createCertificationProjectTestPlan(projectId, common);
      onChanged(response);
      onClose();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "测试计划保存失败");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="test-execution-form test-plan-form">
      <header>
        <div><strong>{plan ? `修订测试计划 v${plan.current_version}` : "建立版本化测试计划"}</strong><span>参考 Stitch Lab Testing Request 的信息结构；实验室与依据只接受人工计划，不生成 AI 推荐。</span></div>
        <button type="button" className="icon-button" aria-label="关闭测试计划表单" onClick={onClose}><X size={16} /></button>
      </header>

      <section className="test-execution-form__section">
        <h3>产品与配置上下文</h3>
        <div className="form-grid form-grid--three">
          <label className="form-field"><span>配置基线 *</span><select disabled={executionLocked} value={draft.baseline_id} onChange={(event) => update("baseline_id", event.target.value)}><option value="">选择当前配置基线</option>{baselines.map((baseline) => <option value={baseline.baseline_id} key={baseline.baseline_id}>{baseline.baseline_name} · v{baseline.current_version}</option>)}</select></label>
          <label className="form-field"><span>控制 Gate</span><select disabled={executionLocked} value={draft.gate_code} onChange={(event) => update("gate_code", event.target.value as PlanDraft["gate_code"])}><option value="G2">G2 送测准备</option><option value="G3">G3 测试结论</option></select></label>
          {plan ? <label className="form-field"><span>计划状态</span><select value={draft.status} onChange={(event) => update("status", event.target.value as PlanStatus)}>{planTransitions[plan.status].map((status) => <option value={status} key={status}>{planStatusLabels[status]}</option>)}</select></label> : <div className="test-execution-form__initial"><span>初始状态</span><strong>草稿</strong></div>}
        </div>
        <fieldset className="test-model-scope"><legend>适用型号 *</legend>{projectModels.map((model) => <label key={model}><input type="checkbox" disabled={executionLocked} checked={draft.model_scope.includes(model)} onChange={() => toggleModel(model)} /><span>{model}</span></label>)}</fieldset>
        {selectedBaseline ? <div className="test-baseline-readiness"><ShieldCheck size={15} /><span><strong>{selectedBaseline.baseline_name} · v{selectedBaseline.current_version}</strong><small>{selectedBaseline.review_status === "ready_for_review" ? "基线待复核输入完整" : "基线仍为草稿"} · 专业复核 {selectedBaseline.technical_review?.binding_state === "current" ? selectedBaseline.technical_review.decision : "缺失或已失效"}</small></span></div> : null}
      </section>

      <section className="test-execution-form__section">
        <h3>测试参数与最差工况</h3>
        <div className="form-grid form-grid--two">
          <label className="form-field"><span>测试计划标题 *</span><input disabled={executionLocked} minLength={4} maxLength={240} value={draft.title} onChange={(event) => update("title", event.target.value)} placeholder="例如：Model A EMC 抗扰度正式送测" /></label>
          <label className="form-field"><span>测试类型</span><select disabled={executionLocked} value={draft.test_type} onChange={(event) => update("test_type", event.target.value as PlanDraft["test_type"])}>{Object.entries(testTypeLabels).map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select></label>
        </div>
        <div className="form-grid form-grid--two">
          <label className="form-field"><span>测试依据 * · 每行一项</span><textarea disabled={executionLocked} value={draft.test_basis} onChange={(event) => update("test_basis", event.target.value)} placeholder="IEC 61000-4-2\n项目级测试要求编号" /></label>
          <label className="form-field"><span>运行工况 * · 每行一项</span><textarea disabled={executionLocked} value={draft.operating_modes} onChange={(event) => update("operating_modes", event.target.value)} placeholder="最大负载\n待机切换" /></label>
        </div>
        <label className="form-field"><span>样机配置 *</span><textarea disabled={executionLocked} minLength={8} maxLength={3000} value={draft.sample_configuration} onChange={(event) => update("sample_configuration", event.target.value)} placeholder="人工说明样机硬件、结构、线束、附件和标签配置。" /></label>
        <div className="form-grid form-grid--two">
          <label className="form-field"><span>软件版本</span><input disabled={executionLocked} maxLength={160} value={draft.software_version} onChange={(event) => update("software_version", event.target.value)} /></label>
          <label className="form-field"><span>最差工况依据 *</span><textarea disabled={executionLocked} minLength={8} maxLength={3000} value={draft.worst_case_rationale} onChange={(event) => update("worst_case_rationale", event.target.value)} placeholder="说明为何所选型号、模式和配置覆盖已核对的最差工况。" /></label>
        </div>
      </section>

      <section className="test-execution-form__section">
        <h3>实验室与排期</h3>
        <div className="form-grid form-grid--three">
          <label className="form-field"><span>实验室 / 内部场地 *</span><input disabled={executionLocked} minLength={2} maxLength={200} value={draft.laboratory} onChange={(event) => update("laboratory", event.target.value)} placeholder="由责任人核对，不自动推荐" /></label>
          <label className="form-field"><span>计划开始</span><input disabled={executionLocked} type="date" value={draft.planned_start_date} onChange={(event) => update("planned_start_date", event.target.value)} /></label>
          <label className="form-field"><span>计划结束</span><input disabled={executionLocked} type="date" value={draft.planned_end_date} onChange={(event) => update("planned_end_date", event.target.value)} /></label>
        </div>
        <label className="form-field"><span>测试协调责任人 *</span><input disabled={executionLocked} minLength={2} maxLength={160} value={draft.owner} onChange={(event) => update("owner", event.target.value)} /></label>
      </section>

      <EvidenceFields value={draft.evidence} retainedCount={retained.length} disabled={executionLocked} onChange={(value) => update("evidence", value)} />
      {executionLocked ? <div className="inline-feedback inline-feedback--warning"><TriangleAlert size={15} />已有测试运行后，样机、依据、工况、排期和证据绑定不可改写；这里只允许按状态机收尾。</div> : null}
      <div className="form-grid form-grid--two">
        <label className="form-field"><span>本机操作人 *</span><input minLength={2} maxLength={120} value={draft.actor} onChange={(event) => update("actor", event.target.value)} /></label>
        <label className="form-field"><span>本次原因 *</span><input minLength={4} maxLength={1000} value={draft.reason} onChange={(event) => update("reason", event.target.value)} /></label>
      </div>
      <div className="project-control-confirmations">
        <label><input type="checkbox" checked={draft.confirmScope} onChange={(event) => update("confirmScope", event.target.checked)} /><span>我已核对配置基线、适用型号、样机、测试依据与最差工况。</span></label>
        <label><input type="checkbox" checked={draft.confirmBoundary} onChange={(event) => update("confirmBoundary", event.target.checked)} /><span>我确认计划或关闭状态不会自动批准 Gate、完成技术签字、创建 NCR 或触发外发。</span></label>
      </div>
      {error ? <div className="inline-feedback inline-feedback--error" role="alert">{error}</div> : null}
      <footer><span>{plan ? `绑定项目令牌与计划 v${plan.current_version}` : "提交后建立不可变 v1 草稿"}</span><button type="button" className="button button--primary" disabled={!canSubmit || pending} onClick={submit}>{pending ? "保存中…" : plan ? "保存测试计划修订" : "建立测试计划草稿"}</button></footer>
    </div>
  );
}

function newRunDraft(): RunDraft {
  return {
    run_label: "",
    sample_identifier: "",
    operator_label: "",
    started_on: "",
    ended_on: "",
    status: "planned",
    result: "unassessed",
    factual_observation: "",
    deviation_summary: "",
    evidence: emptyEvidence(),
    actor: "",
    reason: "",
    confirmFacts: false,
    confirmBoundary: false,
  };
}

function editRunDraft(run: TestRun): RunDraft {
  return {
    run_label: run.run_label,
    sample_identifier: run.sample_identifier,
    operator_label: run.operator_label,
    started_on: run.started_on,
    ended_on: run.ended_on,
    status: run.status,
    result: run.result,
    factual_observation: run.factual_observation,
    deviation_summary: run.deviation_summary,
    evidence: emptyEvidence(),
    actor: "",
    reason: "",
    confirmFacts: false,
    confirmBoundary: false,
  };
}

function TestRunForm({
  run,
  plan,
  projectId,
  projectUpdatedAt,
  onChanged,
  onClose,
}: {
  run: TestRun | null;
  plan: TestPlan;
  projectId: string;
  projectUpdatedAt: string;
  onChanged: (detail: CertificationProjectDetailResponse) => void;
  onClose: () => void;
}) {
  const [draft, setDraft] = useState<RunDraft>(() => run ? editRunDraft(run) : newRunDraft());
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const retained = run ? retainedEvidence(run.evidence_refs) : [];

  function update<K extends keyof RunDraft>(key: K, value: RunDraft[K]) {
    const confirmation = key === "confirmFacts" || key === "confirmBoundary";
    setDraft((current) => ({
      ...current,
      [key]: value,
      confirmFacts: key === "confirmFacts" ? value as boolean : confirmation ? current.confirmFacts : false,
      confirmBoundary: key === "confirmBoundary" ? value as boolean : confirmation ? current.confirmBoundary : false,
    }));
    setError("");
  }

  function updateStatus(status: RunStatus) {
    const next: Partial<RunDraft> = { status };
    if (status === "planned") Object.assign(next, { started_on: "", ended_on: "", result: "unassessed", factual_observation: "", deviation_summary: "", evidence: emptyEvidence() });
    if (status === "in_progress") Object.assign(next, { ended_on: "", result: "unassessed" });
    if (status === "completed" && draft.result === "unassessed") next.result = "pass";
    if (status === "aborted") next.result = "invalidated";
    setDraft((current) => ({ ...current, ...next, confirmFacts: false, confirmBoundary: false }));
    setError("");
  }

  const hasConfirmedEvidence = [
    ...retained,
    ...(draft.evidence.source_url.trim() && draft.evidence.evidence_status === "confirmed" ? [{ evidence_status: "confirmed" }] : []),
  ].some((item) => item.evidence_status === "confirmed");
  const hasAnyEvidence = Boolean(retained.length || draft.evidence.source_url.trim());
  const validState = !run || (
    draft.status === "planned" ? !draft.started_on && !draft.ended_on && draft.result === "unassessed" :
    draft.status === "in_progress" ? Boolean(draft.started_on && !draft.ended_on && draft.result === "unassessed") :
    draft.status === "completed" ? Boolean(draft.started_on && draft.ended_on && ["pass", "fail", "partial"].includes(draft.result) && draft.factual_observation.trim().length >= 8 && hasConfirmedEvidence) :
    Boolean(draft.result === "invalidated" && draft.factual_observation.trim().length >= 8 && hasAnyEvidence)
  );
  const canSubmit = draft.run_label.trim().length >= 4 && draft.sample_identifier.trim().length >= 2 && draft.operator_label.trim().length >= 2 && draft.actor.trim().length >= 2 && draft.reason.trim().length >= 4 && draft.confirmFacts && draft.confirmBoundary && validState && (!draft.started_on || !draft.ended_on || draft.ended_on >= draft.started_on);

  async function submit() {
    if (!canSubmit || pending) return;
    setPending(true);
    setError("");
    try {
      const common = {
        run_label: draft.run_label.trim(),
        sample_identifier: draft.sample_identifier.trim(),
        operator_label: draft.operator_label.trim(),
        expected_project_updated_at: projectUpdatedAt,
        expected_test_plan_version: plan.current_version,
        actor: draft.actor.trim(),
        reason: draft.reason.trim(),
        acknowledge_result_not_ncr_gate_or_signoff: true as const,
      };
      const response = run
        ? await api.updateCertificationProjectTestRun(projectId, plan.test_plan_id, run.test_run_id, {
            ...common,
            started_on: draft.started_on,
            ended_on: draft.ended_on,
            status: draft.status,
            result: draft.result,
            factual_observation: draft.factual_observation.trim(),
            deviation_summary: draft.deviation_summary.trim(),
            evidence_refs: evidencePayload(retained, draft.evidence),
            expected_test_run_version: run.current_version,
            confirm_observation_result_and_evidence: true,
          })
        : await api.createCertificationProjectTestRun(projectId, plan.test_plan_id, {
            ...common,
            confirm_plan_sample_and_operator: true,
          });
      onChanged(response);
      onClose();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "测试运行保存失败");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="test-execution-form test-run-form">
      <header><div><strong>{run ? `更新测试运行 v${run.current_version}` : "建立测试运行"}</strong><span>结果只记录已观察事实；失败或部分完成只提示后续 NCR，不自动创建业务对象。</span></div><button type="button" className="icon-button" aria-label="关闭测试运行表单" onClick={onClose}><X size={16} /></button></header>
      <div className="form-grid form-grid--three">
        <label className="form-field"><span>运行标签 *</span><input minLength={4} maxLength={200} value={draft.run_label} onChange={(event) => update("run_label", event.target.value)} /></label>
        <label className="form-field"><span>样机标识 *</span><input minLength={2} maxLength={160} value={draft.sample_identifier} onChange={(event) => update("sample_identifier", event.target.value)} /></label>
        <label className="form-field"><span>操作人 / 实验室标签 *</span><input minLength={2} maxLength={160} value={draft.operator_label} onChange={(event) => update("operator_label", event.target.value)} /></label>
      </div>
      {run ? <div className="form-grid form-grid--three"><label className="form-field"><span>运行状态</span><select value={draft.status} onChange={(event) => updateStatus(event.target.value as RunStatus)}>{runTransitions[run.status].map((status) => <option value={status} key={status}>{runStatusLabels[status]}</option>)}</select></label><label className="form-field"><span>开始日期</span><input type="date" value={draft.started_on} onChange={(event) => update("started_on", event.target.value)} /></label><label className="form-field"><span>结束日期</span><input type="date" value={draft.ended_on} onChange={(event) => update("ended_on", event.target.value)} /></label></div> : <div className="test-execution-form__initial"><span>初始状态</span><strong>待执行 · 未评估</strong></div>}
      {run && ["completed", "aborted"].includes(draft.status) ? <label className="form-field"><span>人工结果 *</span><select value={draft.result} onChange={(event) => update("result", event.target.value as RunResult)} disabled={draft.status === "aborted"}>{draft.status === "aborted" ? <option value="invalidated">已作废</option> : <><option value="pass">通过</option><option value="fail">失败</option><option value="partial">部分完成</option></>}</select></label> : null}
      {run && draft.status !== "planned" ? <><label className="form-field"><span>事实观察{["completed", "aborted"].includes(draft.status) ? " *" : ""}</span><textarea minLength={["completed", "aborted"].includes(draft.status) ? 8 : undefined} maxLength={3000} value={draft.factual_observation} onChange={(event) => update("factual_observation", event.target.value)} placeholder="只记录本次运行观察到的事实，不生成根因或整改结论。" /></label><label className="form-field"><span>偏差摘要</span><textarea maxLength={3000} value={draft.deviation_summary} onChange={(event) => update("deviation_summary", event.target.value)} placeholder="失败或偏差可在此定位；NCR 仍需责任人另行登记。" /></label><EvidenceFields value={draft.evidence} retainedCount={retained.length} onChange={(value) => update("evidence", value)} /></> : null}
      <div className="form-grid form-grid--two"><label className="form-field"><span>本机操作人 *</span><input minLength={2} maxLength={120} value={draft.actor} onChange={(event) => update("actor", event.target.value)} /></label><label className="form-field"><span>本次原因 *</span><input minLength={4} maxLength={1000} value={draft.reason} onChange={(event) => update("reason", event.target.value)} /></label></div>
      <div className="project-control-confirmations"><label><input type="checkbox" checked={draft.confirmFacts} onChange={(event) => update("confirmFacts", event.target.checked)} /><span>{run ? "我已核对本次状态、日期、事实观察、结果与证据。" : "我已核对计划版本、样机标识和本次操作人标签。"}</span></label><label><input type="checkbox" checked={draft.confirmBoundary} onChange={(event) => update("confirmBoundary", event.target.checked)} /><span>我确认测试结果不会自动创建 NCR、批准 Gate、完成签字或触发外部写入。</span></label></div>
      {error ? <div className="inline-feedback inline-feedback--error" role="alert">{error}</div> : null}
      <footer><span>{run ? `绑定计划 v${plan.current_version} 与运行 v${run.current_version}` : `绑定计划 v${plan.current_version}`}</span><button type="button" className="button button--primary" disabled={!canSubmit || pending} onClick={submit}>{pending ? "保存中…" : run ? "保存运行更新" : "建立测试运行"}</button></footer>
    </div>
  );
}

function GateFlag({ passed, label }: { passed: boolean; label: string }) {
  return <span className={passed ? "is-passed" : "is-blocked"}>{passed ? <CheckCircle2 size={13} /> : <CircleSlash2 size={13} />}{label}</span>;
}

export function ProjectTestExecution({
  projectId,
  projectUpdatedAt,
  projectStatus,
  projectModels,
  baselines,
  plans,
  summary,
  onChanged,
}: {
  projectId: string;
  projectUpdatedAt: string;
  projectStatus: string;
  projectModels: string[];
  baselines: Baseline[];
  plans: TestPlan[];
  summary: Summary;
  onChanged: (detail: CertificationProjectDetailResponse) => void;
}) {
  const [editingPlanId, setEditingPlanId] = useState("");
  const [editingRunKey, setEditingRunKey] = useState("");
  const planById = useMemo(() => new Map(plans.map((plan) => [plan.test_plan_id, plan])), [plans]);
  const editingPlan = planById.get(editingPlanId) ?? null;

  return (
    <section className="panel project-test-execution" id="project-test-execution">
      <div className="panel__header"><div><h2>样机测试计划与执行</h2><p>把已接受配置基线、样机、依据、最差工况、运行事实和结果串成不可变履历；失败只提示人工计划 NCR。</p></div><button className="button button--ghost" type="button" disabled={projectStatus !== "active" || baselines.length === 0} onClick={() => setEditingPlanId((value) => value === "new" ? "" : "new")}><Plus size={15} />建立测试计划</button></div>
      <div className="test-execution-boundary"><FlaskConical size={18} /><span><strong>人工计划 · 版本绑定 · 零自动放行</strong><small>不推荐实验室，不自动生成测试结果、根因、NCR、技术签字或 Gate 决定。</small></span><div><em>本机私有</em><em>外部写入 0</em></div></div>
      <div className="test-execution-summary" aria-label="项目测试执行统计"><span><small>计划</small><strong>{summary.total_plans}</strong></span><span><small>开放</small><strong>{summary.open_plans}</strong></span><span><small>排期 / 执行</small><strong>{summary.scheduled_or_running_plans}</strong></span><span><small>运行</small><strong>{summary.total_runs}</strong></span><span><small>执行中</small><strong>{summary.active_runs}</strong></span><span><small>已完成</small><strong>{summary.completed_runs}</strong></span><span className={summary.failed_or_partial_runs ? "is-attention" : ""}><small>失败 / 部分</small><strong>{summary.failed_or_partial_runs}</strong></span><span className={summary.stale_plan_bindings ? "is-attention" : ""}><small>绑定失效</small><strong>{summary.stale_plan_bindings}</strong></span></div>

      {baselines.length === 0 ? <div className="test-execution-prerequisite"><TriangleAlert size={16} /><span>先建立项目配置基线；测试计划不能直接绑定候选消息或未确认的结构化行。</span></div> : null}
      {editingPlanId === "new" ? <TestPlanForm plan={null} baselines={baselines} projectId={projectId} projectUpdatedAt={projectUpdatedAt} projectModels={projectModels} onChanged={onChanged} onClose={() => setEditingPlanId("")} /> : null}

      {plans.length ? <div className="test-plan-list">{plans.map((plan) => {
        const runKeyPrefix = `${plan.test_plan_id}:`;
        const newRunOpen = editingRunKey === `${runKeyPrefix}new`;
        return <article className="test-plan-card" key={plan.test_plan_id}>
          <header><span className="test-plan-card__icon"><Beaker size={17} /></span><div><small>{plan.gate_code} · {testTypeLabels[plan.test_type]} · 基线 v{plan.baseline_version_no}</small><strong>{plan.title}</strong><span>{plan.laboratory} · {plan.owner}</span></div><span className={`badge badge--${planStatusTone[plan.status]}`}>{planStatusLabels[plan.status]}</span></header>
          <div className="test-plan-context"><span><strong>型号</strong>{plan.model_scope.join("、")}</span><span><strong>测试依据</strong>{plan.test_basis.join("、")}</span><span><strong>工况</strong>{plan.operating_modes.join("、")}</span><span><strong>排期</strong>{plan.planned_start_date && plan.planned_end_date ? `${plan.planned_start_date} → ${plan.planned_end_date}` : "未排期"}</span></div>
          <div className="test-execution-gates"><GateFlag passed={plan.execution_gate.baseline_current} label="当前基线" /><GateFlag passed={plan.execution_gate.baseline_technical_review_accepted} label="专业接受" /><GateFlag passed={plan.execution_gate.confirmed_plan_evidence} label="confirmed 计划证据" /><GateFlag passed={plan.execution_gate.status_allows_run} label="状态允许执行" /></div>
          {plan.baseline_binding_state === "stale" ? <div className="test-plan-warning"><TriangleAlert size={15} />配置基线版本已变化，旧计划与运行不能继续推进。</div> : null}
          <div className="test-plan-actions"><details><summary><History size={13} />计划履历 · {plan.versions.length}</summary><div>{plan.versions.map((version) => <span key={version.test_plan_version_id}><strong>v{version.version_no} · {planStatusLabels[version.status]}</strong><small>{version.changed_by} · {formatDate(version.created_at)}</small></span>)}</div></details><div><button type="button" className="project-manage-button" disabled={projectStatus !== "active" || ["closed", "cancelled"].includes(plan.status)} onClick={() => setEditingPlanId((value) => value === plan.test_plan_id ? "" : plan.test_plan_id)}><PencilLine size={14} />管理计划</button><button type="button" className="button button--ghost" disabled={projectStatus !== "active" || !plan.execution_gate.ready_for_run} onClick={() => setEditingRunKey((value) => value === `${runKeyPrefix}new` ? "" : `${runKeyPrefix}new`)}><PlayCircle size={14} />建立运行</button></div></div>
          {editingPlanId === plan.test_plan_id && editingPlan ? <TestPlanForm plan={editingPlan} baselines={baselines} projectId={projectId} projectUpdatedAt={projectUpdatedAt} projectModels={projectModels} onChanged={onChanged} onClose={() => setEditingPlanId("")} /> : null}
          {newRunOpen ? <TestRunForm run={null} plan={plan} projectId={projectId} projectUpdatedAt={projectUpdatedAt} onChanged={onChanged} onClose={() => setEditingRunKey("")} /> : null}
          {plan.runs.length ? <div className="test-run-list">{plan.runs.map((run) => {
            const runKey = `${runKeyPrefix}${run.test_run_id}`;
            const resultAttention = run.status === "completed" && ["fail", "partial"].includes(run.result);
            return <article className={`test-run-card ${resultAttention ? "is-attention" : ""}`} key={run.test_run_id}><header><span>{run.status === "completed" && run.result === "pass" ? <CheckCircle2 size={16} /> : resultAttention ? <FileWarning size={16} /> : <ClipboardCheck size={16} />}</span><div><strong>{run.run_label}</strong><small>{run.sample_identifier} · {run.operator_label} · v{run.current_version}</small></div><span className={`badge badge--${resultAttention ? "critical" : run.status === "completed" ? "success" : run.status === "in_progress" ? "warning" : "neutral"}`}>{runStatusLabels[run.status]} · {runResultLabels[run.result]}</span></header>{run.factual_observation ? <p>{run.factual_observation}</p> : null}<footer><span><CalendarDays size={13} />{run.started_on || "未开始"}{run.ended_on ? ` → ${run.ended_on}` : ""} · {run.evidence_refs.length} 条证据 · 计划绑定 {run.binding_state === "current" ? "当前" : "已失效"}</span><button type="button" className="project-manage-button" disabled={projectStatus !== "active" || ["completed", "aborted"].includes(run.status) || run.binding_state === "stale" || !plan.execution_gate.ready_for_run} onClick={() => setEditingRunKey((value) => value === runKey ? "" : runKey)}><PencilLine size={14} />更新运行</button></footer>{resultAttention ? <div className="test-run-followup"><FileWarning size={15} /><span><strong>需要人工决定是否登记 NCR</strong><small>失败或部分完成不会自动创建不符合项，也不会改变 Gate 或技术签字。</small></span><a href="#project-nonconformities">查看 NCR 工作台</a></div> : null}{editingRunKey === runKey ? <TestRunForm run={run} plan={plan} projectId={projectId} projectUpdatedAt={projectUpdatedAt} onChanged={onChanged} onClose={() => setEditingRunKey("")} /> : null}</article>;
          })}</div> : <div className="test-run-empty"><CircleSlash2 size={15} />尚无测试运行；计划排期且所有执行门通过后才可建立。</div>}
        </article>;
      })}</div> : <EmptyState title="尚无版本化测试计划" body="测试对象不会从候选消息自动生成。先建立并专业接受当前配置基线，再由责任人记录样机、依据、运行工况、实验室和最差工况。" />}
    </section>
  );
}
