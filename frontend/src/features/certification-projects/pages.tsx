import {
  ArrowLeft,
  ArrowUpRight,
  CheckCircle2,
  CircleSlash2,
  ClipboardList,
  FileCheck2,
  FileWarning,
  Flag,
  FolderCheck,
  PencilLine,
  Plus,
  ShieldAlert,
  ShieldCheck,
  TriangleAlert,
  UsersRound,
  Workflow,
} from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import {
  api,
  formatDate,
  type CertificationProjectDetailResponse,
  type CertificationProjectListResponse,
} from "../../api/client";
import { EmptyState, ErrorState, LoadingState, PageHeader, statusLabel } from "../../components/ui";
import { useResource } from "../../hooks/useResource";
import {
  ProjectGateControl,
  ProjectRiskCreate,
  ProjectRiskTransition,
  ProjectSignoffControl,
} from "./control";
import { ProjectEvidenceLinker } from "./evidence";
import { ProjectConfigurationBaselines } from "./configuration-baselines";
import {
  CapabilityCoverageBadge,
  ProjectSignoffCapabilityCoverage,
} from "./capability-coverage";
import { ProjectRecordDuplicateResolution } from "./duplicate-evidence";
import { ProjectRecordEvidenceReview } from "./record-evidence";
import { ProjectWorkPlan } from "./work-plan";
import {
  ProjectNonconformities,
  ProjectNonconformityDetail,
} from "./nonconformities";
import { ProjectTestExecution } from "./test-execution";
import { ProjectChecklists } from "./project-checklists";

function Page({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`page ${className}`.trim()}>{children}</div>;
}

const processLabels: Record<string, string> = {
  not_started: "未开始",
  in_progress: "进行中",
  blocked: "阻断",
  ready_for_review: "待复核",
  completed: "流程完成",
};

const technicalLabels: Record<string, string> = {
  unassessed: "未评估",
  needs_review: "待技术复核",
  blocked: "技术阻断",
  accepted: "已接受",
  rejected: "已拒绝",
};

const evidenceLabels: Record<string, string> = {
  missing: "缺证据",
  candidate: "候选证据",
  partial: "部分证据",
  confirmed: "证据已确认",
};

const projectStatusLabels: Record<CertificationProjectDetailResponse["project"]["status"], string> = {
  active: "进行中",
  paused: "已暂停",
  archived: "已归档",
};

const gateDecisionLabels: Record<CertificationProjectDetailResponse["gates"][number]["decision_status"], string> = {
  pending: "待决定",
  approved: "已批准",
  rejected: "已驳回",
};

export function CertificationProjectsPage() {
  const resource = useResource(() => api.certificationProjects(), []);

  if (resource.loading) return <Page><LoadingState label="正在读取认证项目…" /></Page>;
  if (resource.error || !resource.data) return <Page><ErrorState error={resource.error} onRetry={resource.refresh} /></Page>;

  const data: CertificationProjectListResponse = resource.data;
  return (
    <Page className="page--wide project-page">
      <PageHeader
        eyebrow="认证项目"
        title="认证项目"
        description="查看已经由人确认的项目、当前阶段、下一步、卡点、待签事项和原始资料。群聊线索不会自动变成正式项目。"
        action={<Link className="button button--primary" to="/compliance-watch/certification-intake">整理线索并建档 <ArrowUpRight size={15} /></Link>}
      />

      <div className="intake-boundary project-boundary">
        <ShieldCheck size={19} />
        <div><strong>建档不等于技术放行</strong><span>每个阶段、九个技术签字和风险都需要责任人分别确认；创建项目时一律从待评估开始。</span></div>
        <span className="badge badge--success">已确认项目</span>
      </div>

      <section className="project-summary" aria-label="认证项目统计">
        <article><FolderCheck /><span>正式项目<strong>{data.total}</strong><small>均来自显式人工建档</small></span></article>
        <article><Workflow /><span>待决 Gate<strong>{data.summary.pending_gates}</strong><small>{data.summary.approved_gates} 个已批准</small></span></article>
        <article><UsersRound /><span>待签字点<strong>{data.summary.pending_signoffs}</strong><small>{data.summary.completed_signoffs} 个已完成</small></span></article>
        <article className={data.summary.open_risks ? "project-summary--attention" : ""}><TriangleAlert /><span>开放风险<strong>{data.summary.open_risks}</strong><small>只统计人工登记事项</small></span></article>
        <article className={data.summary.open_nonconformities ? "project-summary--attention" : ""}><FileWarning /><span>开放不符合项<strong>{data.summary.open_nonconformities}</strong><small>关闭需整改与验证证据</small></span></article>
        <article className={data.summary.blocked_work_items ? "project-summary--attention" : ""}><Flag /><span>开放行动<strong>{data.summary.open_work_items}</strong><small>{data.summary.blocked_work_items} 项阻断</small></span></article>
      </section>

      <section className="panel project-list-panel">
        <div className="panel__header"><div><h2>项目台账</h2><p>产品、型号、市场和负责人都来自人工确认；阶段和签字状态不从群聊或文档自动推断。</p></div><span className="badge badge--neutral">{data.total} 个项目</span></div>
        {data.items.length ? (
          <div className="table-wrap">
            <table className="project-table">
              <thead><tr><th>产品 / 型号</th><th>目标市场</th><th>报告位置</th><th>项目负责人</th><th>当前下一动作</th><th>技术闭环</th><th aria-label="操作" /></tr></thead>
              <tbody>{data.items.map((project) => (
                <tr key={project.project_id}>
                  <td><strong>{project.product}</strong><span className="cell-subtitle">{project.product_models.join("、")}</span></td>
                  <td><strong>{project.target_markets.join("、")}</strong><span className="cell-subtitle">范围已人工确认</span></td>
                  <td><span className="badge badge--warning">{project.reported_gate}</span><span className="cell-subtitle">不等于批准</span></td>
                  <td><strong>{project.project_owner}</strong><span className="cell-subtitle">技术签字另行承担</span></td>
                  <td><strong>{project.next_action_title || "尚未建立"}</strong><span className="cell-subtitle">{project.open_work_item_count ?? 0} 项开放</span></td>
                  <td><strong>{project.completed_signoff_count ?? 0}/9 签字</strong><span className="cell-subtitle">{project.open_risk_count ?? 0} 风险 · {project.open_nonconformity_count ?? 0} 不符合项</span></td>
                  <td><Link className="row-action" aria-label={`查看项目 ${project.product}`} to={`/compliance-watch/projects/${encodeURIComponent(project.project_id)}`}><ArrowUpRight size={15} /></Link></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        ) : (
          <EmptyState
            title="尚无已确认的认证项目"
            body="可以先到“待整理线索”核对产品、型号、市场、当前阶段、资料范围和项目负责人；确认后再建档。"
            action={<Link className="button button--primary" to="/compliance-watch/certification-intake">前往待整理线索</Link>}
          />
        )}
      </section>
    </Page>
  );
}

export function CertificationProjectDetailPage() {
  const { projectId = "" } = useParams();
  const resource = useResource(() => api.certificationProject(projectId), [projectId]);
  const [selectedGateCode, setSelectedGateCode] = useState("");
  const [selectedSignoffCode, setSelectedSignoffCode] = useState("");
  const [selectedCoverageSignoffCode, setSelectedCoverageSignoffCode] = useState("");
  const [selectedRiskId, setSelectedRiskId] = useState("");
  const [riskCreateOpen, setRiskCreateOpen] = useState(false);

  useEffect(() => {
    setSelectedGateCode("");
    setSelectedSignoffCode("");
    setSelectedCoverageSignoffCode("");
    setSelectedRiskId("");
    setRiskCreateOpen(false);
  }, [projectId]);

  if (resource.loading) return <Page><LoadingState label="正在读取项目详情…" /></Page>;
  if (resource.error || !resource.data) return <Page><Link className="back-link" to="/compliance-watch/projects"><ArrowLeft size={15} />返回认证项目</Link><ErrorState error={resource.error} onRetry={resource.refresh} /></Page>;

  const data: CertificationProjectDetailResponse = resource.data;
  const project = data.project;
  const selectedGate = data.gates.find((item) => item.gate_code === selectedGateCode);
  const selectedSignoff = data.technical_signoffs.find(
    (item) => item.signoff_code === selectedSignoffCode,
  );
  const selectedCoverageSignoff = data.technical_signoffs.find(
    (item) => item.signoff_code === selectedCoverageSignoffCode,
  );
  const selectedRisk = [...data.open_risks, ...data.closed_risks].find(
    (item) => item.risk_id === selectedRiskId,
  );
  const nonconformities = data.nonconformities ?? [];
  const nonconformitySummary = data.nonconformity_summary ?? {
    total: 0,
    open: 0,
    analysis_in_progress: 0,
    corrective_action_in_progress: 0,
    verification_pending: 0,
    closed: 0,
    overdue: 0,
  };
  const testExecutionSummary = data.test_execution_summary ?? {
    total_plans: 0,
    open_plans: 0,
    scheduled_or_running_plans: 0,
    closed_plans: 0,
    stale_plan_bindings: 0,
    total_runs: 0,
    active_runs: 0,
    completed_runs: 0,
    failed_or_partial_runs: 0,
  };
  const projectChecklists = data.project_checklists ?? [];
  const projectChecklistSummary = data.project_checklist_summary ?? {
    total: 0,
    total_items: 0,
  };
  return (
    <Page className="page--wide project-page">
      <Link className="back-link" to="/compliance-watch/projects"><ArrowLeft size={15} />返回认证项目</Link>
      <PageHeader
        eyebrow={`${project.reported_gate} · 人工填写的当前阶段 · ${projectStatusLabels[project.status]}`}
        title={project.product}
        description={`${project.product_models.join("、")} · ${project.target_markets.join("、")}。当前阶段是人工填写的进展位置，不代表该阶段或前序阶段已放行。`}
      />

      {project.status !== "active" ? (
        <div className="intake-boundary project-boundary project-boundary--warning">
          <ShieldAlert size={19} />
          <div><strong>项目{projectStatusLabels[project.status]}</strong><span>当前项目不能新增或修改业务记录；如需继续推进，应先由责任人恢复项目状态。</span></div>
          <span className="badge badge--warning">编辑已停用</span>
        </div>
      ) : null}

      <div className="intake-boundary project-boundary project-boundary--warning">
        <ShieldAlert size={19} />
        <div><strong>{project.reported_gate} 是当前进展，不等于阶段已完成</strong><span>流程、技术结论、原始资料和放行决定分别确认；九个技术签字必须由具备相应能力的责任人逐项完成。</span></div>
        <span className="badge badge--warning">自动放行关闭</span>
      </div>

      <section className="project-facts" aria-label="项目范围">
        <article><ClipboardList /><span>项目负责人<strong>{project.project_owner}</strong><small>不替代技术签字人</small></span></article>
        <article><FileCheck2 /><span>资料范围<strong>{project.evidence_status === "scope_confirmed" ? "范围已确认" : statusLabel(project.evidence_status)}</strong><small>可在页面下方查看建档来源</small></span></article>
        <article><UsersRound /><span>技术签字<strong>{data.technical_signoffs.filter((item) => item.status === "signed").length}/9</strong><small>未完成项保持阻断</small></span></article>
        <article><TriangleAlert /><span>开放风险<strong>{data.open_risks.length}</strong><small>无记录不等于无风险</small></span></article>
      </section>

      <ProjectChecklists
        projectId={projectId}
        projectUpdatedAt={project.updated_at}
        projectStatus={project.status}
        items={projectChecklists}
        summary={projectChecklistSummary}
        onChanged={resource.replace}
        onProjectUpdatedAt={(updatedAt) => resource.replace({
          ...data,
          project: { ...data.project, updated_at: updatedAt },
        })}
      />

      <ProjectWorkPlan
        projectId={projectId}
        projectUpdatedAt={project.updated_at}
        projectStatus={project.status}
        items={data.work_items}
        summary={data.work_plan_summary}
        onChanged={resource.replace}
      />

      <ProjectEvidenceLinker
        projectId={projectId}
        projectUpdatedAt={project.updated_at}
        evidence={data.project_evidence}
        onChanged={resource.replace}
      />

      <ProjectRecordEvidenceReview
        projectId={projectId}
        projectUpdatedAt={project.updated_at}
        items={data.structured_record_evidence}
        summary={data.structured_record_evidence_summary}
        onChanged={resource.replace}
      />

      <ProjectRecordDuplicateResolution
        projectId={projectId}
        projectUpdatedAt={project.updated_at}
        onProjectTimestampChanged={(updatedAt) =>
          resource.replace({
            ...data,
            project: { ...data.project, updated_at: updatedAt },
          })
        }
      />

      <ProjectConfigurationBaselines
        projectId={projectId}
        projectUpdatedAt={project.updated_at}
        projectModels={project.product_models}
        projectStatus={project.status}
        baselines={data.configuration_baselines}
        summary={data.configuration_baseline_summary}
        recordEvidence={data.structured_record_evidence}
        signoffs={data.technical_signoffs}
        onChanged={resource.replace}
      />

      <ProjectTestExecution
        projectId={projectId}
        projectUpdatedAt={project.updated_at}
        projectStatus={project.status}
        projectModels={project.product_models}
        baselines={data.configuration_baselines}
        plans={data.test_plans ?? []}
        summary={testExecutionSummary}
        onChanged={resource.replace}
      />

      <ProjectNonconformities
        projectId={projectId}
        projectUpdatedAt={project.updated_at}
        projectStatus={project.status}
        items={nonconformities}
        summary={nonconformitySummary}
        onChanged={resource.replace}
      />

      <section className="panel project-gates-panel">
        <div className="panel__header"><div><h2>G0–G6 阶段状态</h2><p>流程完成、技术接受、资料确认和阶段决定互不替代；条件不足时始终保持待处理。</p></div><Workflow size={18} /></div>
        <div className="table-wrap">
          <table className="project-gate-table">
            <thead><tr><th>Gate</th><th>流程</th><th>技术</th><th>证据</th><th>决定</th><th aria-label="管理" /></tr></thead>
            <tbody>{data.gates.map((gate) => (
              <tr key={gate.gate_code}>
                <td><strong>{gate.gate_code} · {gate.gate_label}</strong></td>
                <td>{processLabels[gate.process_status] ?? gate.process_status}</td>
                <td>{technicalLabels[gate.technical_status] ?? gate.technical_status}</td>
                <td>{evidenceLabels[gate.evidence_status] ?? gate.evidence_status}</td>
                <td><span className={`badge badge--${gate.decision_status === "approved" ? "success" : gate.decision_status === "rejected" ? "critical" : "warning"}`}>{gateDecisionLabels[gate.decision_status]}</span></td>
                <td><button className="project-manage-button" type="button" disabled={project.status !== "active"} aria-label={`管理 ${gate.gate_code}`} onClick={() => setSelectedGateCode((current) => current === gate.gate_code ? "" : gate.gate_code)}><PencilLine size={14} />管理</button></td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        {selectedGate ? <ProjectGateControl projectId={projectId} gate={selectedGate} signoffs={data.technical_signoffs} onChanged={resource.replace} onClose={() => setSelectedGateCode("")} /> : null}
      </section>

      <div className="project-detail-grid">
        <section className="panel project-signoffs-panel">
          <div className="panel__header"><div><h2>九个技术签字</h2><p>责任人、能力覆盖和正式签字需要分别确认；当前记录只用于本机协作，不替代组织电子签名。</p></div><UsersRound size={18} /></div>
          <div className="project-capability-summary" aria-label="技术签字能力覆盖统计">
            <span><small>未评估</small><strong>{data.signoff_capability_coverage_summary.unassessed}</strong></span>
            <span><small>内部覆盖</small><strong>{data.signoff_capability_coverage_summary.internal_covered}</strong></span>
            <span><small>需外部支持</small><strong>{data.signoff_capability_coverage_summary.external_support_required}</strong></span>
            <span><small>能力缺口</small><strong>{data.signoff_capability_coverage_summary.capability_gap}</strong></span>
            <span><small>已失效</small><strong>{data.signoff_capability_coverage_summary.stale}</strong></span>
          </div>
          <div className="project-signoff-list">{data.technical_signoffs.map((signoff, index) => (
            <article key={signoff.signoff_code}>
              <span>{index + 1}</span>
              <div><strong>{signoff.signoff_label}</strong><small>{signoff.signer || "签字人未分配"} · 备份 {signoff.backup_signer || "未分配"} · 证据 {signoff.evidence_count}</small><CapabilityCoverageBadge coverage={signoff.capability_coverage} /></div>
              <div className="project-signoff-actions">
                {signoff.status === "signed" ? <CheckCircle2 size={17} /> : <CircleSlash2 size={17} />}
                <button type="button" disabled={project.status !== "active"} aria-label={`管理签字 ${signoff.signoff_label}`} onClick={() => { setSelectedCoverageSignoffCode(""); setSelectedSignoffCode((current) => current === signoff.signoff_code ? "" : signoff.signoff_code); }}>责任 / 签字</button>
                <button type="button" disabled={project.status !== "active"} aria-label={`评估能力覆盖 ${signoff.signoff_label}`} onClick={() => { setSelectedSignoffCode(""); setSelectedCoverageSignoffCode((current) => current === signoff.signoff_code ? "" : signoff.signoff_code); }}>能力覆盖</button>
              </div>
            </article>
          ))}</div>
          {selectedSignoff ? <ProjectSignoffControl projectId={projectId} signoff={selectedSignoff} onChanged={resource.replace} onClose={() => setSelectedSignoffCode("")} /> : null}
          {selectedCoverageSignoff ? <ProjectSignoffCapabilityCoverage projectId={projectId} projectUpdatedAt={project.updated_at} signoff={selectedCoverageSignoff} onChanged={resource.replace} onClose={() => setSelectedCoverageSignoffCode("")} /> : null}
        </section>

        <aside>
          <section className="panel project-risk-panel">
            <div className="panel__header"><div><h2>开放风险与升级</h2><p>这里只统计人工登记风险，不从候选文本自动生成。</p></div><button className="button button--ghost project-add-risk" type="button" disabled={project.status !== "active"} onClick={() => setRiskCreateOpen((current) => !current)}><Plus size={15} />登记风险</button></div>
            {riskCreateOpen ? <ProjectRiskCreate projectId={projectId} onChanged={resource.replace} onClose={() => setRiskCreateOpen(false)} /> : null}
            {data.open_risks.length ? (
              <div className="project-risk-list">
                {data.open_risks.map((risk) => (
                  <article key={risk.risk_id}>
                    <header>
                      <strong>{risk.title}</strong>
                      <span className={`badge badge--${risk.status === "escalated" || risk.severity === "critical" || risk.severity === "high" ? "critical" : "warning"}`}>
                        {risk.status === "escalated" ? "已升级" : risk.severity}
                      </span>
                    </header>
                    <p>{risk.fact_pattern}</p>
                    <small>{risk.owner || "责任人未确认"} · {risk.next_action || "下一动作未确认"}</small>
                    <button className="project-manage-button" type="button" aria-label={`管理风险 ${risk.title}`} onClick={() => setSelectedRiskId((current) => current === risk.risk_id ? "" : risk.risk_id)}><PencilLine size={14} />管理状态</button>
                  </article>
                ))}
              </div>
            ) : <EmptyState title="尚无人工登记风险" body="这不表示项目没有风险；请在核对来源事实、影响、责任与证据状态后使用“登记风险”。" />}
            {selectedRisk ? <ProjectRiskTransition projectId={projectId} risk={selectedRisk} onChanged={resource.replace} onClose={() => setSelectedRiskId("")} /> : null}
            {data.closed_risks.length ? (
              <details className="project-risk-history">
                <summary>已关闭风险履历 · {data.closed_risks.length}</summary>
                <div className="project-risk-list">
                  {data.closed_risks.map((risk) => (
                    <article key={risk.risk_id}>
                      <header><strong>{risk.title}</strong><span className="badge badge--neutral">已关闭</span></header>
                      <p>{(risk.transition_history ?? []).at(-1)?.summary ?? risk.fact_pattern}</p>
                      <small>{(risk.transition_history ?? []).length} 次状态动作 · 最近更新 {formatDate(risk.updated_at)}</small>
                      <button className="project-manage-button" type="button" aria-label={`重开风险 ${risk.title}`} onClick={() => setSelectedRiskId((current) => current === risk.risk_id ? "" : risk.risk_id)}><PencilLine size={14} />查看 / 重开</button>
                    </article>
                  ))}
                </div>
              </details>
            ) : null}
          </section>

          <details className="panel project-source-panel">
            <summary>查看建档来源与确认记录</summary>
            <div className="panel__header"><div><h2>建档来源</h2><p>查看建档时使用的资料范围和人工确认信息。</p></div><ShieldCheck size={18} /></div>
            <dl><div><dt>复核记录</dt><dd>第 {data.source_review.review_version} 次</dd></div><div><dt>确认人</dt><dd>{project.confirmed_by}</dd></div><div><dt>建档时间</dt><dd>{formatDate(project.created_at)}</dd></div></dl>
            <p>{data.source_review.evidence_scope}</p>
          </details>
        </aside>
      </div>
    </Page>
  );
}

export function CertificationProjectNonconformityPage() {
  const { projectId = "", nonconformityId = "" } = useParams();
  const resource = useResource(() => api.certificationProject(projectId), [projectId]);

  if (resource.loading) return <Page><LoadingState label="正在读取不符合项…" /></Page>;
  if (resource.error || !resource.data) return <Page><Link className="back-link" to={`/compliance-watch/projects/${encodeURIComponent(projectId)}`}><ArrowLeft size={15} />返回认证项目</Link><ErrorState error={resource.error} onRetry={resource.refresh} /></Page>;

  const item = (resource.data.nonconformities ?? []).find(
    (candidate) => candidate.nonconformity_id === nonconformityId,
  );
  if (!item) return <Page><Link className="back-link" to={`/compliance-watch/projects/${encodeURIComponent(projectId)}`}><ArrowLeft size={15} />返回认证项目</Link><ErrorState error={new Error("不符合项不存在或不属于当前项目。")} onRetry={resource.refresh} /></Page>;

  const project = resource.data.project;
  return (
    <Page className="page--wide ncr-page">
      <Link className="back-link" to={`/compliance-watch/projects/${encodeURIComponent(projectId)}`}><ArrowLeft size={15} />返回 {project.product}</Link>
      <PageHeader
        eyebrow={`${item.gate_code || "项目级"} · ${item.status === "closed" ? "已验证关闭" : item.status === "verification_pending" ? "等待验证" : "仍需处理"}`}
        title={item.title}
        description={`${project.product_models.join("、")} · ${project.target_markets.join("、")}。这是人工控制的不符合项记录；关闭只证明本对象的整改验证证据满足，不构成 Gate 或签字放行。`}
        action={<span className={`badge badge--${item.status === "closed" ? "success" : item.status === "verification_pending" ? "warning" : "critical"}`}>{item.status === "closed" ? "已验证关闭" : item.status === "verification_pending" ? "待验证" : "仍开放"}</span>}
      />
      <div className="intake-boundary project-boundary project-boundary--warning">
        <ShieldAlert size={19} />
        <div><strong>根因、整改行动、验证证据与 Gate 分离</strong><span>必须由技术责任人逐步确认；系统不自动推断根因、不生成整改任务，也不会用关闭状态替代技术签字。</span></div>
        <span className="badge badge--warning">人工双确认</span>
      </div>
      <ProjectNonconformityDetail
        projectId={projectId}
        projectUpdatedAt={project.updated_at}
        item={item}
        workItems={resource.data.work_items}
        onChanged={resource.replace}
      />
    </Page>
  );
}
