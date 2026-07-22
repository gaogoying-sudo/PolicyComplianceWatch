import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BellRing,
  CheckCircle2,
  CircleDot,
  Database,
  Eye,
  FileCheck2,
  FileDiff,
  FileSearch,
  FileText,
  Filter,
  FolderKanban,
  Globe2,
  Link2,
  LockKeyhole,
  Network,
  PauseCircle,
  Pencil,
  PlayCircle,
  Plus,
  Radar,
  RefreshCw,
  Save,
  Search,
  Send,
  ServerCog,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  TestTube2,
  History,
  XCircle,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  api,
  asBoolean,
  asNumber,
  asRecord,
  asRows,
  asStrings,
  asText,
  formatDate,
  formatPercent,
  type JsonRecord,
} from "./api/client";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  LocalActorHelp,
  PageHeader,
  RouteLink,
  SeverityBadge,
  StatusBadge,
  statusLabel,
} from "./components/ui";
import { useResource } from "./hooks/useResource";

function Page({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`page ${className}`}>{children}</div>;
}

function Panel({
  title,
  subtitle,
  action,
  children,
  className = "",
}: {
  title: string;
  subtitle?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`panel ${className}`}>
      <header className="panel__header">
        <div><h2>{title}</h2>{subtitle ? <p>{subtitle}</p> : null}</div>
        {action}
      </header>
      {children}
    </section>
  );
}

function GuardrailStrip() {
  return (
    <div className="guardrail-strip" role="note">
      <span><LockKeyhole size={15} />查看不会修改原始资料</span>
      <span><Database size={15} />草稿只保存在本机</span>
      <span><Send size={15} />未经授权不会发送消息</span>
      <span><ShieldCheck size={15} />正式项目需要人工确认</span>
    </div>
  );
}

function BackLink({ to, children }: { to: string; children: ReactNode }) {
  return <Link className="back-link" to={to}><ArrowLeft size={15} />{children}</Link>;
}

function Field({ label, value, children }: { label: string; value?: ReactNode; children?: ReactNode }) {
  return <div className="field"><dt>{label}</dt><dd>{children ?? value ?? "—"}</dd></div>;
}

function StringList({ items, empty = "暂无" }: { items: string[]; empty?: string }) {
  if (!items.length) return <span className="muted">{empty}</span>;
  return <div className="tag-list">{items.map((item) => <span className="tag" key={item}>{item}</span>)}</div>;
}

function VersionHistory({ versions }: { versions: JsonRecord[] }) {
  if (!versions.length) return <EmptyState title="还没有配置版本" body="首次人工维护后会在这里留下不可变版本。" />;
  return <div className="version-list">{versions.map((version) => {
    const payload = asRecord(version.payload);
    const isTarget = Boolean(payload.target_id);
    return <article className="version-item" key={asText(version.version_id)}>
      <div className="version-item__head"><strong>v{asNumber(version.version_no)}</strong><StatusBadge value={payload.status} /><time>{formatDate(version.created_at)}</time></div>
      <h3>{asText(payload.name, isTarget ? "监控目标" : "来源实体")}</h3>
      <p>{isTarget ? asText(payload.monitoring_intent) : asText(payload.official_domain)}</p>
      <div className="version-item__meta"><span>修改人 {asText(version.changed_by)}</span><span>{isTarget ? `频率 ${asText(payload.frequency)}` : `负责人 ${asText(payload.owner)}`}</span></div>
      <small>{asText(version.reason, "未记录原因")}</small>
    </article>;
  })}</div>;
}

function ErrorOrLoading({ loading, error, retry, loadingLabel, errorMessage }: { loading: boolean; error: unknown; retry: () => void; loadingLabel?: string; errorMessage?: string }) {
  if (loading) return <LoadingState label={loadingLabel} />;
  if (error) return <ErrorState error={error} onRetry={retry} message={errorMessage} />;
  return null;
}

function targetScopeError(target: JsonRecord, sourceId: string): Error | null {
  if (target.target_id && asText(target.source_id, "") !== sourceId) {
    return new Error("监控目标不属于当前来源，请从正确的来源详情进入。");
  }
  return null;
}

const RUN_METRIC_LABELS: Array<[string, string]> = [
  ["connectors_checked", "连接器核验"],
  ["documents_scanned", "资料扫描"],
  ["sources_discovered", "来源发现"],
  ["targets_checked", "目标检查"],
  ["fetch_success", "抓取成功"],
  ["fetch_failed", "抓取失败"],
  ["snapshots_created", "新增快照"],
  ["changes_created", "新增变化"],
  ["noise_filtered", "噪声过滤"],
  ["notifications_previewed", "通知预览"],
];

const RUN_ARTIFACT_LABELS: Record<string, string> = {
  backup_id: "备份 ID",
  controlled_event_id: "受控事件 ID",
  target_id: "监控目标 ID",
  snapshot_id: "快照 ID",
  event_id: "变化事件 ID",
  content_hash: "内容哈希",
};

function formatDuration(value: unknown): string {
  const milliseconds = asNumber(value);
  if (milliseconds < 1000) return `${milliseconds} ms`;
  if (milliseconds < 60_000) return `${(milliseconds / 1000).toFixed(milliseconds < 10_000 ? 1 : 0)} 秒`;
  const minutes = Math.floor(milliseconds / 60_000);
  const seconds = Math.floor((milliseconds % 60_000) / 1000);
  return `${minutes} 分 ${seconds} 秒`;
}

export function OverviewPage() {
  const resource = useResource(() => Promise.all([api.overview(), api.health()]), []);
  const overview = asRecord(resource.data?.[0]);
  const health = asRecord(resource.data?.[1]);
  const kpis = asRows(overview, "kpis");
  const connectors = asRows(health, "connectors");
  const changes = asRows(overview, "recent_changes");
  const readiness = asRecord(overview.certification_readiness);
  const readinessCounts = asRecord(readiness.counts);
  const readinessNextAction = asRecord(readiness.next_action);
  const readinessBlockers = asRows(readiness, "blockers");
  const readinessStages = asRows(readiness, "stages");
  const readinessState = asText(readiness.status, "unavailable");
  const readinessLabels: Record<string, string> = {
    unavailable: "线索暂时不可用",
    candidate_only: "已有线索，等你选首个项目",
    review_in_progress: "正在整理首个项目",
    review_ready_recorded: "项目草稿等待确认",
    project_control_active: "项目已经开始推进",
  };
  const readinessTone = readinessState === "project_control_active"
    ? "success"
    : readinessState === "unavailable"
      ? "critical"
      : readinessState === "review_in_progress" || readinessState === "review_ready_recorded"
        ? "info"
        : "warning";
  const requestedNextRoute = asText(readinessNextAction.route, "/compliance-watch/overview");
  const nextRoute = requestedNextRoute.startsWith("/compliance-watch/")
    ? requestedNextRoute
    : "/compliance-watch/overview";
  const stageStatusLabels: Record<string, string> = {
    blocked: "还不能开始",
    waiting: "等人确认",
    in_progress: "正在处理",
    operational: "持续跟踪",
    evidence_present: "已有结果",
  };
  const stageStatusTones: Record<string, string> = {
    blocked: "critical",
    waiting: "warning",
    in_progress: "info",
    operational: "success",
    evidence_present: "success",
  };
  const stageIcons = [FolderKanban, Activity, FileCheck2, Radar, BellRing];
  const stageLabels: Record<string, string> = {
    candidate_intake: "整理项目线索",
    project_execution: "推进认证项目",
    configuration_and_signoff: "确认配置与签字",
    regulatory_monitoring: "跟踪法规变化",
    notification_control: "通知相关人员",
  };
  const stageSummaries: Record<string, string> = {
    candidate_intake: `已找到 ${asNumber(readinessCounts.candidate_groups)} 个项目线索，其中 ${asNumber(readinessCounts.high_signal_specific_document_groups)} 个有直接相关资料；确认前都不会成为正式项目。`,
    project_execution: `当前有 ${asNumber(readinessCounts.active_projects)} 个进行中项目、${asNumber(readinessCounts.work_items)} 个计划事项和 ${asNumber(readinessCounts.open_nonconformities)} 个待整改问题。`,
    configuration_and_signoff: `当前有 ${asNumber(readinessCounts.configuration_baselines)} 份产品配置、${asNumber(readinessCounts.signed_signoffs)} 项已完成签字、${asNumber(readinessCounts.approved_gates)} 个阶段已确认。`,
    regulatory_monitoring: `正在跟踪 ${asNumber(readinessCounts.active_monitor_targets)} 个法规页面；发现变化后仍要由责任人判断是否影响产品。`,
    notification_control: `当前有 ${asNumber(readinessCounts.notification_outboxes)} 份待通知内容；未经授权不会发送给任何人。`,
  };
  const metricLabels: Record<string, string> = {
    candidate_groups: "全部线索",
    specific_document_groups: "有直接资料",
    message_only_groups: "只有消息",
    review_records: "整理草稿",
    active_projects: "进行中项目",
    work_items: "计划事项",
    blocked_work_items: "当前卡点",
    open_nonconformities: "待整改问题",
    closed_nonconformities: "已完成整改",
    test_plans: "测试计划",
    active_test_runs: "正在测试",
    failed_or_partial_test_runs: "结果待处理",
    configuration_baselines: "产品配置",
    accepted_reviews: "专业已确认",
    approved_gates: "阶段已确认",
    active_monitor_targets: "跟踪页面",
    real_change_events: "发现变化",
    reviewed_real_changes: "已完成判断",
    notification_outboxes: "待通知内容",
    approved_outboxes: "范围已确认",
    dispatch_receipts: "发送前确认",
    external_writes: "已发送",
  };
  const blockerLabels: Record<string, string> = {
    intake_projection_unavailable: "当前资料暂时无法读取",
    upstream_health_gate: "部分资料入口需要核对",
    real_project_missing: "还没有选定并确认首个项目",
    project_evidence_missing: "项目还没有关联需要使用的资料",
    project_work_plan_missing: "项目还没有明确下一步计划",
    technical_signoff_incomplete: "还有专业签字未完成",
    gate_approval_incomplete: "还有项目阶段等待确认",
    open_risks_present: "还有风险等待处理",
    open_nonconformities_present: "还有问题等待整改或验证",
    test_result_followup_required: "有测试结果需要决定后续处理",
    configuration_baseline_missing: "还没有确认产品配置",
    active_monitor_target_missing: "还没有需要持续跟踪的法规页面",
    real_change_evidence_pending: "当前没有新的法规变化需要处理",
    notification_test_target_missing: "尚未指定测试接收人和发送授权",
  };
  const nextActionDescriptions: Record<string, string> = {
    select_pilot_candidate: "从有直接相关资料的高相关线索开始，选一个真正要推进的项目；系统不会替你做选择。",
    complete_pilot_review: "只填写已经核对过的产品、型号、市场、当前阶段和负责人。",
    recheck_project_establishment: "再次核对项目范围、负责人和资料后，再确认建立项目。",
    link_project_evidence: "把项目要用的法规、Checklist、配置和原始资料关联进来，方便团队继续处理。",
    progress_nonconformity_control: "查看问题原因、整改负责人、完成情况和验证结果，决定下一步。",
    review_failed_test_run_followup: "查看样机、工况和测试结果，决定是否登记整改问题。",
    assign_technical_signoffs: "逐项确认由谁负责、还缺什么资料，以及什么时候完成签字。",
    progress_gate_review: "确认流程、技术结果、所需资料和签字都齐全后，再决定是否进入下一阶段。",
    review_project_control: "检查项目是否还有未完成事项、未确认结果或剩余风险。",
    refresh_candidate_intake: "重新读取项目线索和资料，恢复后再继续整理。",
  };

  return (
    <Page>
      <PageHeader
        eyebrow="认证工作台"
        title="今天要处理什么？"
        description="先查法规和标准，再直接查看已有 Checklist 与认证经验；需要推进具体事项时，再进入项目看负责人、下一步和当前卡点。"
        action={<><Link className="button button--primary" to="/compliance-watch/standards"><Search size={16} />查法规</Link><Link className="button button--secondary" to="/compliance-watch/checklists"><FileCheck2 size={16} />找 Checklist</Link><button className="button button--ghost" onClick={resource.refresh}><RefreshCw size={16} />刷新资料</button></>}
      />
      <section className="human-workbench" aria-label="常用工作入口">
        <header>
          <strong>常用工作</strong>
          <span>按认证人员真正要完成的任务进入，不需要先理解系统结构。</span>
        </header>
        <div>
          <Link to="/compliance-watch/standards">
            <FileSearch />
            <span><strong>查法规与标准</strong><small>按国家、市场、标准号或认证项目查官方依据</small></span>
            <ArrowRight />
          </Link>
          <Link to="/compliance-watch/checklists">
            <FileCheck2 />
            <span><strong>看 Checklist 原件</strong><small>直接打开已有检查表，按阶段和检查项浏览</small></span>
            <ArrowRight />
          </Link>
          <Link to="/compliance-watch/projects">
            <FolderKanban />
            <span><strong>推进认证项目</strong><small>查看负责人、下一步、当前卡点和待签事项</small></span>
            <ArrowRight />
          </Link>
        </div>
      </section>
      <GuardrailStrip />
      <ErrorOrLoading loading={resource.loading} error={resource.error} retry={resource.refresh} />
      {!resource.loading && !resource.error ? (
        <>
          <details className="system-diagnostics">
            <summary>
              <span><Radar size={18} /><strong>数据是否可用</strong><small>{asBoolean(overview.upstream_unhealthy) ? "部分资料入口需要注意，搜索结果可能不完整" : "当前资料入口可正常使用"}</small></span>
              <StatusBadge value={health.status} />
            </summary>
            <div className="health-banner">
              <div className={`health-orb health-orb--${asText(health.status, "uninitialized")}`}><Radar size={23} /></div>
              <div>
                <strong>{asBoolean(overview.upstream_unhealthy) ? "部分资料入口需要检查" : "资料入口当前可用"}</strong>
                <p>{asBoolean(overview.upstream_unhealthy) ? "你仍可查询当前资料；建立项目或形成结论前，请回到原始来源确认。" : "法规、经验和项目资料均可从当前入口查询。"}</p>
              </div>
              <div className="health-banner__meta"><span>最近检查 {formatDate(health.generated_at)}</span></div>
            </div>
          </details>

          <Panel
            title="当前工作进展"
            subtitle="先看下一步和卡点；技术明细只在需要诊断时展开。"
            className="certification-readiness-panel"
            action={<span className={`badge badge--${readinessTone}`}>{readinessLabels[readinessState] ?? readinessState}</span>}
          >
            <div className="certification-readiness">
              <div className="certification-readiness__progress">
                <div className="certification-readiness__summary">
                  <div><FolderKanban /></div>
                  <span>
                    <strong>{readinessLabels[readinessState] ?? readinessState}</strong>
                    <small>线索来自当前同步资料，只有你确认后才会成为正式项目。</small>
                  </span>
                </div>
                <dl className="certification-readiness__metrics" aria-label="认证接管聚合计数">
                  <div><dt>待整理线索</dt><dd data-testid="certification-readiness-candidates">{asNumber(readinessCounts.candidate_groups).toLocaleString("zh-CN")}</dd><small>其中高相关 {asNumber(readinessCounts.high_signal_groups)} 个</small></div>
                  <div><dt>正式项目</dt><dd>{asNumber(readinessCounts.active_projects).toLocaleString("zh-CN")}</dd><small>经人工确认后进入</small></div>
                  <div><dt>技术签字</dt><dd>{asNumber(readinessCounts.signed_signoffs)}/{asNumber(readinessCounts.total_signoffs)}</dd><small>按专业分别确认</small></div>
                  <div><dt>当前风险</dt><dd>{asNumber(readinessCounts.open_risks).toLocaleString("zh-CN")}</dd><small>没有记录不代表没有风险</small></div>
                </dl>
              </div>
              <aside className="certification-readiness__next" data-testid="certification-readiness-next-action">
                <span className="eyebrow">当前最需要完成</span>
                <strong>{asText(readinessNextAction.label, "恢复认证候选投影")}</strong>
                <p>{nextActionDescriptions[asText(readinessNextAction.code)] ?? asText(readinessNextAction.description, "先恢复资料，再继续确认。")}</p>
                {readinessState === "candidate_only" ? (
                  <div className="certification-readiness__decision-coverage" aria-label="高信号候选证据覆盖">
                    <span>有直接资料 <strong>{asNumber(readinessCounts.high_signal_specific_document_groups)}</strong></span>
                    <span>只有消息线索 <strong>{asNumber(readinessCounts.high_signal_message_only_groups)}</strong></span>
                  </div>
                ) : null}
                <Link className="button button--primary" to={nextRoute}>{asText(readinessNextAction.label, "查看下一步")}<ArrowRight size={15} /></Link>
                <div className="certification-readiness__blockers">
                  <span>为什么还不能往下走</span>
                  {readinessBlockers.length ? (
                    <ul>{readinessBlockers.map((item) => <li key={asText(item.code)}>{blockerLabels[asText(item.code)] ?? asText(item.label)}</li>)}</ul>
                  ) : <small>当前聚合状态没有新增阻断；仍需按具体项目证据与签字门执行。</small>}
                </div>
                <small className="certification-readiness__boundary">系统不会自动创建项目、代替签字或发送消息。</small>
              </aside>
              <section className="certification-readiness__stages" aria-labelledby="certification-stage-heading">
                <header>
                  <div>
                    <span className="eyebrow">从线索到交付</span>
                    <h3 id="certification-stage-heading">认证工作进度</h3>
                  </div>
                  <p>查看每一段现在做到哪里；点击后进入具体工作，不要求先理解系统字段。</p>
                </header>
                <ol data-testid="certification-readiness-stages">
                  {readinessStages.map((stage, index) => {
                    const stageStatus = asText(stage.status, "blocked");
                    const requestedRoute = asText(stage.route, "/compliance-watch/overview");
                    const stageRoute = requestedRoute.startsWith("/compliance-watch/")
                      ? requestedRoute
                      : "/compliance-watch/overview";
                    const StageIcon = stageIcons[index] ?? CircleDot;
                    const metrics = asRows(stage, "metrics");
                    const stageBlockers = asRows(stage, "blockers");
                    return (
                      <li className={`certification-stage certification-stage--${stageStatus}`} key={asText(stage.key, String(index))}>
                        <div className="certification-stage__marker" aria-hidden="true"><StageIcon /></div>
                        <div className="certification-stage__body">
                          <header>
                            <span>{String(index + 1).padStart(2, "0")}</span>
                            <strong>{stageLabels[asText(stage.key)] ?? asText(stage.label)}</strong>
                            <span className={`badge badge--${stageStatusTones[stageStatus] ?? "neutral"}`}>
                              {stageStatusLabels[stageStatus] ?? stageStatus}
                            </span>
                          </header>
                          <p>{stageSummaries[asText(stage.key)] ?? asText(stage.summary)}</p>
                          <dl>
                            {metrics.map((metric) => (
                              <div key={asText(metric.key)}>
                                <dt>{metricLabels[asText(metric.key)] ?? asText(metric.label)}</dt>
                                <dd>{asNumber(metric.value).toLocaleString("zh-CN")}</dd>
                              </div>
                            ))}
                          </dl>
                          <footer>
                            <small>{stageBlockers.length ? blockerLabels[asText(stageBlockers[0].code)] ?? asText(stageBlockers[0].label) : "当前没有需要额外处理的卡点"}</small>
                            <Link to={stageRoute}>进入处理<ArrowRight /></Link>
                          </footer>
                        </div>
                      </li>
                    );
                  })}
                </ol>
              </section>
            </div>
          </Panel>

          <details className="system-diagnostics system-diagnostics--wide">
            <summary>
              <span><Network size={18} /><strong>查看资料来源和安全设置</strong><small>只有排查数据缺失或系统异常时才需要展开</small></span>
              <span>{connectors.filter((item) => asText(item.status) === "healthy").length}/{connectors.length} 个资料入口可用</span>
            </summary>
            <div className="system-diagnostics__content">
              <div className="kpi-grid">
                {kpis.map((item, index) => {
                  const route = asText(asRecord(item.filters).route, "/compliance-watch/overview");
                  const icons = [FileSearch, ShieldCheck, Radar, BellRing, Database];
                  const Icon = icons[index] ?? CircleDot;
                  return (
                    <Link className="kpi-card" to={route} key={asText(item.key, String(index))}>
                      <div className="kpi-card__label"><span>{asText(item.definition)}</span><Icon size={18} /></div>
                      <strong>{asNumber(item.value).toLocaleString("zh-CN")}</strong>
                      <div className="kpi-card__footer"><StatusBadge value={item.coverage_status} /><ArrowRight size={15} /></div>
                    </Link>
                  );
                })}
                <Link className="kpi-card kpi-card--alert" to="/compliance-watch/system/runs">
                  <div className="kpi-card__label"><span>需要检查的运行记录</span><AlertTriangle size={18} /></div>
                  <strong>{asNumber(overview.failed_fetches).toLocaleString("zh-CN")}</strong>
                  <div className="kpi-card__footer"><span>查看记录</span><ArrowRight size={15} /></div>
                </Link>
              </div>

              <div className="overview-grid">
                <Panel title="资料入口" subtitle="这里显示法规、经验和项目资料是否能正常读取。">
                  <div className="connector-list">
                    {connectors.map((connector) => (
                      <div className="connector-row" key={asText(connector.connector_id)}>
                        <div className="connector-row__icon"><Network size={18} /></div>
                        <div><strong>{asText(connector.label)}</strong><span>最新资料 {formatDate(connector.latest_item_at)}</span></div>
                        <div className="connector-row__count">{asNumber(connector.item_count).toLocaleString("zh-CN")}</div>
                        <StatusBadge value={connector.status} />
                        <StatusBadge value={connector.coverage_status} />
                      </div>
                    ))}
                  </div>
                </Panel>

                <Panel title="安全设置" subtitle="这些设置防止浏览和整理资料时误改上游或误发消息。" className="gate-panel">
                  <div className="gate-list">
                    <div><CheckCircle2 /><span><strong>本机保存</strong><small>草稿和整理结果只保存在本机</small></span><StatusBadge value={asBoolean(health.private_output) ? "active" : "critical"} /></div>
                    <div><CheckCircle2 /><span><strong>原始资料</strong><small>飞书和既有事实库保持只读</small></span><StatusBadge value={asBoolean(health.upstream_write) ? "critical" : "blocked"} /></div>
                    <div><CheckCircle2 /><span><strong>外部消息</strong><small>未经明确授权不会发送</small></span><StatusBadge value={asBoolean(health.external_delivery_enabled) ? "critical" : "blocked"} /></div>
                  </div>
                </Panel>
              </div>
            </div>
          </details>

          <Panel title="最近法规变化" subtitle="先看发生了什么，再由责任人判断是否影响产品和项目。" action={<RouteLink to="/compliance-watch/changes">查看全部</RouteLink>}>
            {changes.length ? (
              <div className="table-wrap">
                <table>
                  <thead><tr><th>级别</th><th>来源 / 监控目标</th><th>变化摘要</th><th>状态</th><th>检测时间</th><th /></tr></thead>
                  <tbody>{changes.map((event) => <ChangeRow event={event} key={asText(event.event_id)} />)}</tbody>
                </table>
              </div>
            ) : <EmptyState title="最近没有发现法规变化" body="监控仍在运行；没有变化时不需要额外处理。" />}
          </Panel>
        </>
      ) : null}
    </Page>
  );
}

function ChangeRow({ event }: { event: JsonRecord }) {
  const id = asText(event.event_id);
  const summary = asBoolean(event.simulation)
    ? "系统演练记录：用于确认法规变化发现和防重复提醒是否正常；不代表官网真的发生变化。"
    : asText(event.summary);
  return (
    <tr>
      <td><SeverityBadge value={event.severity} /></td>
      <td><strong>{asText(event.source_name)}</strong><span className="cell-subtitle">{asText(event.target_name)}</span></td>
      <td className="table-summary">{summary}</td>
      <td><StatusBadge value={event.status} /></td>
      <td>{formatDate(event.created_at)}</td>
      <td><Link className="row-action" to={`/compliance-watch/changes/${encodeURIComponent(id)}`} aria-label="查看变化详情"><ArrowRight size={16} /></Link></td>
    </tr>
  );
}

export function CandidatesPage() {
  const [params, setParams] = useSearchParams();
  const urlQuery = params.get("q") ?? "";
  const pageSize = 40;
  const currentPage = Math.max(1, Number(params.get("page") ?? "1") || 1);
  const [query, setQuery] = useState(urlQuery);
  useEffect(() => setQuery(urlQuery), [urlQuery]);
  const requestSearch = useMemo(() => {
    const request = new URLSearchParams();
    if (urlQuery) request.set("q", urlQuery);
    request.set("limit", String(pageSize));
    request.set("offset", String((currentPage - 1) * pageSize));
    return `?${request.toString()}`;
  }, [currentPage, urlQuery]);
  const resource = useResource(() => api.candidates(requestSearch), [requestSearch]);
  const payload = asRecord(resource.data);
  const candidates = asRows(payload);
  const total = asNumber(payload.total);
  const pageCount = Math.max(1, Math.ceil(total / pageSize));

  function submit(event: FormEvent) {
    event.preventDefault();
    const next = new URLSearchParams(params);
    query.trim() ? next.set("q", query.trim()) : next.delete("q");
    next.delete("page");
    setParams(next);
  }

  function goToPage(page: number) {
    const next = new URLSearchParams(params);
    page <= 1 ? next.delete("page") : next.set("page", String(page));
    setParams(next);
  }

  return (
    <Page>
      <PageHeader eyebrow="SOURCE DISCOVERY" title="候选法规来源" description="从现有本机与知识数据入口中发现；必须由人审核后才能成为 active_test 来源。" />
      <GuardrailStrip />
      <div className="toolbar">
        <form className="toolbar-search" onSubmit={submit}><Search size={17} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索名称、域名或 URL" /><button className="button button--secondary">搜索</button></form>
        <div className="toolbar__meta"><Filter size={15} />共 {total} 条 · 第 {currentPage}/{pageCount} 页</div>
      </div>
      <ErrorOrLoading loading={resource.loading} error={resource.error} retry={resource.refresh} />
      {!resource.loading && !resource.error ? (
        <Panel title="待审核来源" subtitle="置信度与历史引用仅用于排序，不构成官方性或适用性结论。">
          {candidates.length ? (
            <><div className="table-wrap">
              <table>
                <thead><tr><th>候选名称 / URL</th><th>地区</th><th>官方性</th><th>置信度</th><th>历史引用</th><th>审核状态</th><th /></tr></thead>
                <tbody>{candidates.map((candidate) => {
                  const id = asText(candidate.candidate_id);
                  const confidence = asNumber(candidate.confidence);
                  return (
                    <tr key={id}>
                      <td><div className="source-title"><Sparkles size={16} /><div><strong>{asText(candidate.source_name)}</strong><span>{asText(candidate.canonical_url)}</span></div></div></td>
                      <td>{asText(candidate.country_or_region)}</td>
                      <td><StatusBadge value={candidate.official_status} /></td>
                      <td><div className="confidence"><span><i style={{ width: `${Math.min(100, confidence * 100)}%` }} /></span><strong>{formatPercent(confidence)}</strong></div></td>
                      <td>{asNumber(candidate.historical_reference_count).toLocaleString("zh-CN")}</td>
                      <td><StatusBadge value={candidate.approval_state} /></td>
                      <td><Link className="row-action" to={`/compliance-watch/sources/candidates/${encodeURIComponent(id)}`} aria-label="审核候选"><ArrowRight size={16} /></Link></td>
                    </tr>
                  );
                })}</tbody>
              </table>
            </div><div className="pagination"><span>显示 {(currentPage - 1) * pageSize + 1}–{Math.min(currentPage * pageSize, total)} / {total}</span><div><button className="button button--ghost" disabled={currentPage <= 1} onClick={() => goToPage(currentPage - 1)}><ArrowLeft size={14} />上一页</button><button className="button button--ghost" disabled={currentPage >= pageCount} onClick={() => goToPage(currentPage + 1)}>下一页<ArrowRight size={14} /></button></div></div></>
          ) : <EmptyState title="没有匹配候选" body="调整搜索条件，或先通过单一刷新入口执行只读发现。" />}
        </Panel>
      ) : null}
    </Page>
  );
}

export function CandidateDetailPage() {
  const { candidateId = "" } = useParams();
  const navigate = useNavigate();
  const resource = useResource(() => api.candidate(candidateId), [candidateId]);
  const candidate = asRecord(resource.data);
  const evidence = asRows(candidate, "evidence");
  const [actor, setActor] = useState("local_operator");
  const [reason, setReason] = useState("");
  const [pending, setPending] = useState<"accept" | "ignore" | null>(null);
  const [mutationError, setMutationError] = useState<unknown>(null);
  const promotable = ["official", "institutional"].includes(asText(candidate.official_status, "unknown"));

  async function review(action: "accept" | "ignore") {
    setPending(action);
    setMutationError(null);
    try {
      if (action === "accept") {
        const source = asRecord(await api.acceptCandidate(candidateId, { actor, reason, status: "active_test" }));
        navigate(`/compliance-watch/sources/${encodeURIComponent(asText(source.source_id))}`);
      } else {
        await api.ignoreCandidate(candidateId, { actor, reason });
        resource.refresh();
      }
      setReason("");
    } catch (error) {
      setMutationError(error);
    } finally {
      setPending(null);
    }
  }

  return (
    <Page>
      <BackLink to="/compliance-watch/sources/candidates">返回候选来源</BackLink>
      <PageHeader eyebrow="CANDIDATE REVIEW" title={asText(candidate.source_name, "候选来源审核")} description="核对官方性、历史证据和监控范围；页面不会自动确认法规适用性。" />
      <ErrorOrLoading loading={resource.loading} error={resource.error} retry={resource.refresh} />
      {!resource.loading && !resource.error ? (
        <div className="detail-layout">
          <div className="detail-layout__main">
            <Panel title="候选档案" subtitle="域名与 URL 已做规范化，但仍需人工核实页面归属。">
              <dl className="field-grid">
                <Field label="审核状态"><StatusBadge value={candidate.approval_state} /></Field>
                <Field label="官方性"><StatusBadge value={candidate.official_status} /></Field>
                <Field label="地区" value={asText(candidate.country_or_region)} />
                <Field label="业务域" value={asText(candidate.business_domain)} />
                <Field label="置信度" value={formatPercent(candidate.confidence)} />
                <Field label="历史引用" value={asNumber(candidate.historical_reference_count).toLocaleString("zh-CN")} />
                <Field label="建议频率" value={asText(candidate.suggested_frequency)} />
                <Field label="发现时间" value={formatDate(candidate.first_seen_at)} />
              </dl>
              <div className="canonical-link"><Globe2 size={17} /><span>{asText(candidate.canonical_url)}</span></div>
            </Panel>
            <Panel title={`证据引用（${evidence.length}）`} subtitle="仅展示最小摘录与定位信息，不复制完整私有资料。">
              {evidence.length ? <div className="evidence-list">{evidence.map((item) => (
                <article key={asText(item.evidence_id)}>
                  <div className="evidence-list__head"><span><FileCheck2 size={16} />{asText(item.title)}</span><StatusBadge value={item.source_type} /></div>
                  <p>{asText(item.excerpt, "无可展示摘录")}</p>
                  <footer><span>{asText(item.source_system)}</span><span>{formatDate(item.modified_at)}</span><code>{asText(item.evidence_id)}</code></footer>
                </article>
              ))}</div> : <EmptyState title="暂无最小证据摘录" body="候选不能仅凭名称被激活，请补充可复核来源。" />}
            </Panel>
          </div>
          <aside className="detail-layout__side">
            <Panel title="人工审核动作" subtitle="动作只写本机私有库，并留下审计记录。">
              <div className={`decision-note ${promotable ? "decision-note--ready" : "decision-note--blocked"}`}>
                {promotable ? <CheckCircle2 /> : <ShieldAlert />}
                <div><strong>{promotable ? "可进入 active_test" : "禁止直接激活"}</strong><span>{promotable ? "后端仍会校验 URL 与来源状态。" : "二手或未知来源必须先回溯官方页面。"}</span></div>
              </div>
              <label className="form-field"><span>审核人标识</span><input value={actor} onChange={(event) => setActor(event.target.value)} minLength={2} maxLength={120} /></label>
              <label className="form-field"><span>审核依据 / 原因</span><textarea value={reason} onChange={(event) => setReason(event.target.value)} minLength={4} maxLength={1000} placeholder="记录为何接受或忽略，禁止只写“确认”。" /></label>
              {mutationError ? <ErrorState error={mutationError} /> : null}
              <div className="button-stack">
                <button className="button button--primary" disabled={!promotable || reason.trim().length < 4 || pending !== null} onClick={() => void review("accept")}><ShieldCheck size={16} />{pending === "accept" ? "正在记录…" : "接受为 active_test"}</button>
                <button className="button button--danger-ghost" disabled={reason.trim().length < 4 || pending !== null} onClick={() => void review("ignore")}><XCircle size={16} />{pending === "ignore" ? "正在记录…" : "忽略该候选"}</button>
              </div>
            </Panel>
          </aside>
        </div>
      ) : null}
    </Page>
  );
}

export function SourcesPage() {
  const resource = useResource(() => api.sources(), []);
  const payload = asRecord(resource.data);
  const sources = asRows(payload);
  return (
    <Page>
      <PageHeader eyebrow="SOURCE LIBRARY" title="已审核法规来源" description="这里只显示经人工接受的来源实体，以及它们已配置的测试/正式监控目标。" action={<RouteLink to="/compliance-watch/sources/candidates">审核候选</RouteLink>} />
      <GuardrailStrip />
      <ErrorOrLoading loading={resource.loading} error={resource.error} retry={resource.refresh} />
      {!resource.loading && !resource.error ? (
        <Panel title={`来源实体（${asNumber(payload.total)}）`} subtitle="active_test 代表验证阶段，不等于公司已批准规则。">
          {sources.length ? <div className="source-card-grid">{sources.map((source) => {
            const id = asText(source.source_id);
            return <Link className="source-card" to={`/compliance-watch/sources/${encodeURIComponent(id)}`} key={id}>
              <div className="source-card__icon"><Globe2 /></div>
              <div className="source-card__body"><strong>{asText(source.name)}</strong><span>{asText(source.official_domain)}</span><div><StatusBadge value={source.official_status} /><StatusBadge value={source.status} /></div></div>
              <div className="source-card__metrics"><span><b>{asNumber(source.target_count)}</b> 目标</span><span><b>{asNumber(source.active_targets)}</b> 激活</span><small>最近抓取 {formatDate(source.last_fetch_at)}</small></div>
              <ArrowRight size={18} />
            </Link>;
          })}</div> : <EmptyState title="还没有已审核来源" body="先从候选来源中人工接受官方或机构来源，系统不会自动激活二手来源。" action={<RouteLink to="/compliance-watch/sources/candidates">进入候选审核</RouteLink>} />}
        </Panel>
      ) : null}
    </Page>
  );
}

export function SourceDetailPage() {
  const { sourceId = "" } = useParams();
  const resource = useResource(() => api.source(sourceId), [sourceId]);
  const source = asRecord(resource.data);
  const targets = asRows(source, "targets");

  return (
    <Page>
      <BackLink to="/compliance-watch/sources">返回来源库</BackLink>
      <PageHeader eyebrow="SOURCE ENTITY" title={asText(source.name, "法规来源")} description="来源实体与监控目标分离；每个 URL 都有独立意图、版本和抓取履历。" action={<><Link className="button button--ghost" to={`/compliance-watch/sources/${encodeURIComponent(sourceId)}/edit`}><Pencil size={16} />编辑来源</Link><Link className="button button--primary" to={`/compliance-watch/sources/${encodeURIComponent(sourceId)}/targets/new`}><Plus size={16} />新建监控目标</Link></>} />
      <ErrorOrLoading loading={resource.loading} error={resource.error} retry={resource.refresh} />
      {!resource.loading && !resource.error ? (
        <>
          <Panel title="来源概况">
            <dl className="field-grid">
              <Field label="官方域名" value={asText(source.official_domain)} />
              <Field label="官方性"><StatusBadge value={source.official_status} /></Field>
              <Field label="运行状态"><StatusBadge value={source.status} /></Field>
              <Field label="配置版本" value={`v${asNumber(source.current_version)}`} />
              <Field label="国家 / 地区" value={asText(source.country)} />
              <Field label="专业域" value={asText(source.professional_domain)} />
              <Field label="更新时间" value={formatDate(source.updated_at)} />
            </dl>
          </Panel>
          <Panel title={`监控目标（${targets.length}）`} subtitle="测试抓取会访问已审核官方域名，只更新本机快照和事件。">
            {targets.length ? <div className="target-list">{targets.map((target) => {
              const id = asText(target.target_id);
              const lastGood = asRecord(target.last_good);
              return <article className="target-card" key={id}>
                <div className="target-card__top"><div className="target-card__icon"><Radar /></div><div><strong>{asText(target.name)}</strong><span>{asText(target.canonical_url)}</span></div><StatusBadge value={target.status} /></div>
                <p>{asText(target.monitoring_intent)}</p>
                <div className="target-card__meta"><span>频率 {asText(target.frequency)}</span><span>策略 {asText(target.fetch_strategy)}</span><span>版本 v{asNumber(target.current_version)}</span><span>最近成功快照 {formatDate(lastGood.fetched_at, "尚无")}</span></div>
                <div className="target-card__tags"><StringList items={[...asStrings(target.topics), ...asStrings(target.standards)].slice(0, 8)} /></div>
                <footer><div className="target-card__actions"><Link className="button button--ghost" to={`/compliance-watch/sources/${encodeURIComponent(sourceId)}/targets/${encodeURIComponent(id)}/edit`}><Pencil size={15} />编辑</Link><Link className="button button--ghost" to={`/compliance-watch/sources/${encodeURIComponent(sourceId)}/targets/${encodeURIComponent(id)}/versions`}><History size={15} />版本</Link><Link className="button button--secondary" to={`/compliance-watch/sources/${encodeURIComponent(sourceId)}/targets/${encodeURIComponent(id)}/test`}><TestTube2 size={15} />测试</Link>{lastGood.content_url ? <a className="button button--secondary" href={asText(lastGood.content_url)} target="_blank" rel="noreferrer"><FileText size={15} />内容快照</a> : null}</div><span>创建 {formatDate(target.created_at)}</span></footer>
              </article>;
            })}</div> : <EmptyState title="还没有监控目标" body="为这个已审核来源添加具体官方页面和监控意图；默认进入 active_test。" action={<RouteLink to={`/compliance-watch/sources/${encodeURIComponent(sourceId)}/targets/new`}>新建第一个目标</RouteLink>} />}
          </Panel>
        </>
      ) : null}
    </Page>
  );
}

type SourceDraft = {
  name: string;
  short_name: string;
  country: string;
  official_domain: string;
  official_status: "official" | "institutional";
  professional_domain: string;
  owner: string;
  actor: string;
  reason: string;
};

const initialSource: SourceDraft = {
  name: "", short_name: "", country: "", official_domain: "", official_status: "official",
  professional_domain: "", owner: "", actor: "local_operator", reason: "",
};

export function SourceEditPage() {
  const { sourceId = "" } = useParams();
  const navigate = useNavigate();
  const resource = useResource(
    () => Promise.all([api.source(sourceId), api.sourceVersions(sourceId)]),
    [sourceId],
  );
  const source = asRecord(resource.data?.[0]);
  const versions = asRows(resource.data?.[1]);
  const [draft, setDraft] = useState<SourceDraft>(initialSource);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    if (!source.source_id) return;
    setDraft((current) => ({
      ...current,
      name: asText(source.name, ""),
      short_name: asText(source.short_name, ""),
      country: asText(source.country, ""),
      official_domain: asText(source.official_domain, ""),
      official_status: asText(source.official_status, "official") === "institutional" ? "institutional" : "official",
      professional_domain: asText(source.professional_domain, ""),
      owner: asText(source.owner, ""),
    }));
  }, [resource.data]);

  function update<K extends keyof SourceDraft>(key: K, value: SourceDraft[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      await api.updateSource(sourceId, draft);
      navigate(`/compliance-watch/sources/${encodeURIComponent(sourceId)}`);
    } catch (reason) {
      setError(reason);
    } finally {
      setPending(false);
    }
  }

  async function transition(action: "pause" | "activate") {
    if (draft.actor.trim().length < 2 || draft.reason.trim().length < 4) {
      setError(new Error("状态变更需要操作人和至少 4 个字符的原因。"));
      return;
    }
    setPending(true);
    setError(null);
    try {
      const body = { actor: draft.actor, reason: draft.reason };
      action === "pause" ? await api.pauseSource(sourceId, body) : await api.activateSource(sourceId, body);
      navigate(`/compliance-watch/sources/${encodeURIComponent(sourceId)}`);
    } catch (reason) {
      setError(reason);
    } finally {
      setPending(false);
    }
  }

  const paused = asText(source.status) === "paused";
  return (
    <Page className="page--narrow">
      <BackLink to={`/compliance-watch/sources/${encodeURIComponent(sourceId)}`}>返回来源详情</BackLink>
      <PageHeader eyebrow="SOURCE CONFIGURATION" title="维护来源实体" description="来源元数据和状态每次变更都会生成不可变版本；状态操作不会修改上游知识数据。" />
      <ErrorOrLoading loading={resource.loading} error={resource.error} retry={resource.refresh} />
      {!resource.loading && !resource.error ? <>
        <form className="form-panel" onSubmit={submit}>
          <div className="form-section"><div className="form-section__title"><span>01</span><div><h2>来源身份</h2><p>域名变更必须仍覆盖现有监控目标。</p></div></div>
            <div className="form-grid form-grid--two">
              <label className="form-field"><span>来源名称 *</span><input required minLength={2} maxLength={300} value={draft.name} onChange={(event) => update("name", event.target.value)} /></label>
              <label className="form-field"><span>简称</span><input maxLength={160} value={draft.short_name} onChange={(event) => update("short_name", event.target.value)} /></label>
              <label className="form-field"><span>国家 / 地区</span><input maxLength={120} value={draft.country} onChange={(event) => update("country", event.target.value)} /></label>
              <label className="form-field"><span>官方性</span><select value={draft.official_status} onChange={(event) => update("official_status", event.target.value as SourceDraft["official_status"])}><option value="official">official</option><option value="institutional">institutional</option></select></label>
            </div>
            <label className="form-field"><span>官方域名 *</span><input required maxLength={253} value={draft.official_domain} onChange={(event) => update("official_domain", event.target.value)} /><small>仅填写域名，不含协议和路径；后端会拒绝私网地址以及与现有目标不兼容的变更。</small></label>
          </div>
          <div className="form-section"><div className="form-section__title"><span>02</span><div><h2>业务维护</h2><p>负责人是本地配置责任，不等于技术签字。</p></div></div>
            <div className="form-grid form-grid--two">
              <label className="form-field"><span>专业域</span><input maxLength={160} value={draft.professional_domain} onChange={(event) => update("professional_domain", event.target.value)} /></label>
              <label className="form-field"><span>配置负责人</span><input maxLength={160} value={draft.owner} onChange={(event) => update("owner", event.target.value)} /></label>
            </div>
          </div>
          <div className="form-section"><div className="form-section__title"><span>03</span><div><h2>审计信息</h2><p>保存和状态变更都使用这组审计信息。</p></div></div>
            <div className="form-grid form-grid--two">
              <label className="form-field"><span>操作人 *</span><input required minLength={2} maxLength={120} value={draft.actor} onChange={(event) => update("actor", event.target.value)} /></label>
              <label className="form-field"><span>变更原因 *</span><input required minLength={4} maxLength={1000} value={draft.reason} onChange={(event) => update("reason", event.target.value)} /></label>
            </div>
          </div>
          {error ? <ErrorState error={error} /> : null}
          <div className="form-actions form-actions--split"><div><button className={`button ${paused ? "button--secondary" : "button--danger"}`} type="button" disabled={pending} onClick={() => void transition(paused ? "activate" : "pause")}>{paused ? <PlayCircle size={16} /> : <PauseCircle size={16} />}{paused ? "恢复来源" : "暂停来源"}</button></div><div><Link className="button button--ghost" to={`/compliance-watch/sources/${encodeURIComponent(sourceId)}`}>取消</Link><button className="button button--primary" disabled={pending}><Save size={16} />{pending ? "正在保存…" : "保存新版本"}</button></div></div>
        </form>
        <Panel title={`来源版本（${versions.length}）`} subtitle="版本按时间倒序展示，历史记录不会被覆盖。"><VersionHistory versions={versions} /></Panel>
      </> : null}
    </Page>
  );
}

type TargetDraft = {
  name: string;
  url: string;
  monitoring_intent: string;
  frequency: "daily" | "weekly" | "monthly" | "manual";
  topics: string;
  standards: string;
  products: string;
  markets: string;
  change_types: string;
  exclusions: string;
  actor: string;
  reason: string;
};

const initialTarget: TargetDraft = {
  name: "", url: "", monitoring_intent: "", frequency: "weekly", topics: "", standards: "",
  products: "", markets: "", change_types: "", exclusions: "", actor: "local_operator", reason: "",
};

function csv(value: string) {
  return value.split(/[，,\n]/).map((item) => item.trim()).filter(Boolean);
}

export function TargetEditorPage() {
  const { sourceId = "", targetId = "" } = useParams();
  const navigate = useNavigate();
  const sourceResource = useResource(() => api.source(sourceId), [sourceId]);
  const targetResource = useResource(
    () => targetId ? api.target(targetId) : Promise.resolve(null),
    [targetId],
  );
  const source = asRecord(sourceResource.data);
  const target = asRecord(targetResource.data);
  const [draft, setDraft] = useState(initialTarget);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    if (!target.target_id) return;
    setDraft((current) => ({
      ...current,
      name: asText(target.name, ""),
      url: asText(target.canonical_url, ""),
      monitoring_intent: asText(target.monitoring_intent, ""),
      frequency: (["daily", "weekly", "monthly", "manual"].includes(asText(target.frequency)) ? asText(target.frequency) : "weekly") as TargetDraft["frequency"],
      topics: asStrings(target.topics).join(", "),
      standards: asStrings(target.standards).join(", "),
      products: asStrings(target.products).join(", "),
      markets: asStrings(target.markets).join(", "),
      change_types: asStrings(target.change_types).join(", "),
      exclusions: asStrings(target.exclusions).join(", "),
    }));
  }, [targetResource.data]);

  function update<K extends keyof TargetDraft>(key: K, value: TargetDraft[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      const body = {
        name: draft.name,
        url: draft.url,
        monitoring_intent: draft.monitoring_intent,
        frequency: draft.frequency,
        topics: csv(draft.topics),
        standards: csv(draft.standards),
        products: csv(draft.products),
        markets: csv(draft.markets),
        change_types: csv(draft.change_types),
        exclusions: csv(draft.exclusions),
        actor: draft.actor,
        reason: draft.reason,
      };
      targetId ? await api.updateTarget(targetId, body) : await api.createTarget(sourceId, body);
      navigate(`/compliance-watch/sources/${encodeURIComponent(sourceId)}`);
    } catch (reason) {
      setError(reason);
    } finally {
      setPending(false);
    }
  }

  async function transition(action: "pause" | "activate") {
    if (draft.actor.trim().length < 2 || draft.reason.trim().length < 4) {
      setError(new Error("状态变更需要操作人和至少 4 个字符的原因。"));
      return;
    }
    setPending(true);
    setError(null);
    try {
      const body = { actor: draft.actor, reason: draft.reason };
      action === "pause" ? await api.pauseTarget(targetId, body) : await api.activateTarget(targetId, body);
      navigate(`/compliance-watch/sources/${encodeURIComponent(sourceId)}`);
    } catch (reason) {
      setError(reason);
    } finally {
      setPending(false);
    }
  }

  const editing = Boolean(targetId);
  const paused = asText(target.status) === "paused";
  const loading = sourceResource.loading || targetResource.loading;
  const loadError = sourceResource.error || targetResource.error || targetScopeError(target, sourceId);

  return (
    <Page className="page--narrow">
      <BackLink to={`/compliance-watch/sources/${encodeURIComponent(sourceId)}`}>返回来源详情</BackLink>
      <PageHeader eyebrow="MONITOR TARGET" title={editing ? "编辑监控目标" : "配置监控目标"} description={`目标 URL 必须属于已审核域名 ${asText(source.official_domain, "—")}；每次保存都会生成新版本。`} />
      <ErrorOrLoading loading={loading} error={loadError} retry={() => { sourceResource.refresh(); targetResource.refresh(); }} />
      {!loading && !loadError ? <form className="form-panel" onSubmit={submit}>
        <div className="form-section"><div className="form-section__title"><span>01</span><div><h2>监控对象</h2><p>明确页面是什么，以及为什么值得监控。</p></div></div>
          <div className="form-grid form-grid--two">
            <label className="form-field"><span>目标名称 *</span><input required minLength={3} maxLength={160} value={draft.name} onChange={(event) => update("name", event.target.value)} placeholder="例如：IEC 官方标准详情页" /></label>
            <label className="form-field"><span>检查频率 *</span><select value={draft.frequency} onChange={(event) => update("frequency", event.target.value as TargetDraft["frequency"])}><option value="daily">每日</option><option value="weekly">每周</option><option value="monthly">每月</option><option value="manual">仅手动</option></select></label>
          </div>
          <label className="form-field"><span>官方 HTTPS URL *</span><input required type="url" inputMode="url" value={draft.url} onChange={(event) => update("url", event.target.value)} placeholder={`https://${asText(source.official_domain, "official.example")}/...`} /><small>后端拒绝 HTTP、私网地址、凭据 URL、跨官方域名和不安全重定向。</small></label>
          <label className="form-field"><span>监控意图 *</span><textarea required minLength={8} maxLength={1000} value={draft.monitoring_intent} onChange={(event) => update("monitoring_intent", event.target.value)} placeholder="写清需要识别哪些版本、生效日、附件或条款变化。" /></label>
        </div>
        <div className="form-section"><div className="form-section__title"><span>02</span><div><h2>关联范围</h2><p>使用逗号分隔；空白字段不会被猜测填充。</p></div></div>
          <div className="form-grid form-grid--two">
            <label className="form-field"><span>主题</span><input value={draft.topics} onChange={(event) => update("topics", event.target.value)} placeholder="EMC, 安规" /></label>
            <label className="form-field"><span>标准</span><input value={draft.standards} onChange={(event) => update("standards", event.target.value)} placeholder="IEC 60335-1" /></label>
            <label className="form-field"><span>产品</span><input value={draft.products} onChange={(event) => update("products", event.target.value)} placeholder="产品系列或型号" /></label>
            <label className="form-field"><span>市场</span><input value={draft.markets} onChange={(event) => update("markets", event.target.value)} placeholder="EU, CN" /></label>
            <label className="form-field"><span>关注变化</span><input value={draft.change_types} onChange={(event) => update("change_types", event.target.value)} placeholder="version, effective_date, attachment" /></label>
            <label className="form-field"><span>排除项</span><input value={draft.exclusions} onChange={(event) => update("exclusions", event.target.value)} placeholder="navigation, cookie_banner" /></label>
          </div>
        </div>
        <div className="form-section"><div className="form-section__title"><span>03</span><div><h2>审计信息</h2><p>每次配置变更必须能回答谁、为什么。</p></div></div>
          <div className="form-grid form-grid--two">
            <label className="form-field"><span>操作人 *</span><input required minLength={2} maxLength={120} value={draft.actor} onChange={(event) => update("actor", event.target.value)} /></label>
            <label className="form-field"><span>{editing ? "变更原因" : "创建原因"} *</span><input required minLength={4} maxLength={1000} value={draft.reason} onChange={(event) => update("reason", event.target.value)} placeholder="说明与现有项目或法规风险的关系" /></label>
          </div>
        </div>
        {error ? <ErrorState error={error} /> : null}
        <div className={`form-actions ${editing ? "form-actions--split" : ""}`}>{editing ? <div><button className={`button ${paused ? "button--secondary" : "button--danger"}`} type="button" disabled={pending} onClick={() => void transition(paused ? "activate" : "pause")}>{paused ? <PlayCircle size={16} /> : <PauseCircle size={16} />}{paused ? "恢复目标" : "暂停目标"}</button></div> : null}<div><Link className="button button--ghost" to={`/compliance-watch/sources/${encodeURIComponent(sourceId)}`}>取消</Link><button className="button button--primary" disabled={pending}>{editing ? <Save size={16} /> : <Plus size={16} />}{pending ? "正在保存…" : editing ? "保存新版本" : "创建 active_test 目标"}</button></div></div>
      </form> : null}
    </Page>
  );
}

export function TargetVersionsPage() {
  const { sourceId = "", targetId = "" } = useParams();
  const resource = useResource(
    () => Promise.all([api.target(targetId), api.targetVersions(targetId)]),
    [targetId],
  );
  const target = asRecord(resource.data?.[0]);
  const versions = asRows(resource.data?.[1]);
  const scopeError = targetScopeError(target, sourceId);
  return (
    <Page className="page--narrow">
      <BackLink to={`/compliance-watch/sources/${encodeURIComponent(sourceId)}`}>返回来源详情</BackLink>
      <PageHeader eyebrow="CONFIGURATION HISTORY" title={`${asText(target.name, "监控目标")} · 版本历史`} description="每个版本保留操作人、原因、状态与完整配置快照；历史不会被后续编辑覆盖。" action={<Link className="button button--primary" to={`/compliance-watch/sources/${encodeURIComponent(sourceId)}/targets/${encodeURIComponent(targetId)}/edit`}><Pencil size={16} />编辑当前版本</Link>} />
      <ErrorOrLoading loading={resource.loading} error={resource.error || scopeError} retry={resource.refresh} />
      {!resource.loading && !resource.error && !scopeError ? <Panel title={`配置版本（${versions.length}）`} subtitle={`当前版本 v${asNumber(target.current_version)}`}><VersionHistory versions={versions} /></Panel> : null}
    </Page>
  );
}

export function TargetTestPage() {
  const { sourceId = "", targetId = "" } = useParams();
  const resource = useResource(() => api.target(targetId), [targetId]);
  const target = asRecord(resource.data);
  const scopeError = targetScopeError(target, sourceId);
  const [pending, setPending] = useState(false);
  const [result, setResult] = useState<JsonRecord | null>(null);
  const [error, setError] = useState<unknown>(null);

  async function runTest() {
    setPending(true);
    setError(null);
    setResult(null);
    try {
      setResult(asRecord(await api.testFetch(targetId)));
      resource.refresh();
    } catch (reason) {
      setError(reason);
    } finally {
      setPending(false);
    }
  }

  const active = ["active_test", "active"].includes(asText(target.status))
    && ["active_test", "active"].includes(asText(target.source_status));
  const errors = Array.isArray(result?.errors) ? result.errors.map(asRecord) : [];
  return (
    <Page className="page--narrow">
      <BackLink to={`/compliance-watch/sources/${encodeURIComponent(sourceId)}`}>返回来源详情</BackLink>
      <PageHeader eyebrow="SAFE TEST FETCH" title={asText(target.name, "测试抓取")} description="只访问已审核官方域名；响应正文不在页面展示，快照与运行凭据只写本机私有目录。" />
      <GuardrailStrip />
      <ErrorOrLoading loading={resource.loading} error={resource.error || scopeError} retry={resource.refresh} />
      {!resource.loading && !resource.error && !scopeError ? <>
        <Panel title="抓取配置" action={<StatusBadge value={target.status} />}>
          <dl className="field-grid">
            <Field label="目标 URL" value={asText(target.canonical_url)} />
            <Field label="官方域名" value={asText(target.official_domain)} />
            <Field label="监控意图" value={asText(target.monitoring_intent)} />
            <Field label="配置版本" value={`v${asNumber(target.current_version)}`} />
            <Field label="最近成功快照" value={formatDate(asRecord(target.last_good).fetched_at, "尚无")} />
            <Field label="外部发送" value="关闭" />
          </dl>
          <div className="test-fetch-action"><button className="button button--primary" disabled={pending || !active} onClick={() => void runTest()}><TestTube2 size={16} />{pending ? "正在安全抓取…" : "执行并预览结果"}</button>{!active ? <span>来源或目标已暂停，恢复后才能抓取。</span> : <span>有效抓取会维护 last-good；失败不会被记为无变化。</span>}</div>
        </Panel>
        {error ? <ErrorState error={error} /> : null}
        {result ? <Panel title="本次运行预览" subtitle="仅展示结构化计数与错误码，不展示不可信网页正文。">
          <div className="receipt-grid">
            <Field label="运行状态"><StatusBadge value={result.status} /></Field>
            <Field label="成功抓取" value={asNumber(result.fetch_success)} />
            <Field label="失败抓取" value={asNumber(result.fetch_failed)} />
            <Field label="新增快照" value={asNumber(result.snapshots_created)} />
            <Field label="新增变化" value={asNumber(result.changes_created)} />
            <Field label="外部写入" value={asNumber(result.external_writes)} />
          </div>
          {errors.length ? <div className="run-errors">{errors.map((item, index) => <div key={`${asText(item.error_code)}-${index}`}><StatusBadge value="failed" /><span>{asText(item.stage)} · {asText(item.error_code)}</span></div>)}</div> : <div className="inline-receipt"><CheckCircle2 /><div><strong>运行完成并留下本机凭据</strong><span>未发生外部写入；可回到来源详情查看 last-good 和运行历史。</span></div><StatusBadge value={result.status} /></div>}
        </Panel> : null}
      </> : null}
    </Page>
  );
}

export function ChangesPage() {
  const resource = useResource(() => api.changes(), []);
  const payload = asRecord(resource.data);
  const changes = asRows(payload);
  const pending = changes.filter((item) => asText(item.status) === "pending_review").length;
  return (
    <Page>
      <PageHeader eyebrow="法规变化" title="核对法规变化" description="查看官方页面发生了什么变化，再由责任人判断是否影响产品、项目或后续动作。" />
      <div className="summary-strip"><span><FileDiff />已发现 <strong>{asNumber(payload.total)}</strong></span><span><Eye />等待人工判断 <strong>{pending}</strong></span><span><BellRing />对外通知 <strong>未授权不发送</strong></span></div>
      <ErrorOrLoading loading={resource.loading} error={resource.error} retry={resource.refresh} />
      {!resource.loading && !resource.error ? (
        <Panel title="已发现的变化" subtitle="演练记录会明确标记，不会冒充官方页面真实变化。">
          {changes.length ? <div className="table-wrap"><table><thead><tr><th>级别</th><th>法规来源</th><th>变化摘要</th><th>当前判断</th><th>发现时间</th><th /></tr></thead><tbody>{changes.map((event) => <ChangeRow event={event} key={asText(event.event_id)} />)}</tbody></table></div> : <EmptyState title="尚无法规变化记录" body="请先核对法规来源是否启用，以及最近一次检查是否成功；没有记录不能单独证明法规没有变化。" action={<Link className="button button--secondary" to="/compliance-watch/system/runs">查看最近运行</Link>} />}
        </Panel>
      ) : null}
    </Page>
  );
}

function InterpretationList({ title, items, tone }: { title: string; items: string[]; tone: string }) {
  return <div className={`interpretation interpretation--${tone}`}><h3>{title}</h3>{items.length ? <ul>{items.map((item, index) => <li key={`${index}-${item.slice(0, 20)}`}>{item}</li>)}</ul> : <p>尚未记录</p>}</div>;
}

export function ChangeDetailPage() {
  const { eventId = "" } = useParams();
  const resource = useResource(() => api.change(eventId), [eventId]);
  const change = asRecord(resource.data);
  const fragments = asRows(change, "fragments");
  const interpretation = asRecord(change.interpretation);
  const reviews = asRows(change, "reviews");
  const [status, setStatus] = useState("watch");
  const [reviewer, setReviewer] = useState("local_operator");
  const [note, setNote] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);
  async function submit(event: FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      await api.reviewChange(eventId, { status: status as "valid_update" | "false_positive" | "not_applicable" | "watch" | "needs_followup" | "closed", reviewer, note });
      setNote("");
      resource.refresh();
    } catch (reason) {
      setError(reason);
    } finally {
      setPending(false);
    }
  }

  return (
    <Page className="page--wide">
      <BackLink to="/compliance-watch/changes">返回法规变化</BackLink>
      <div className="change-heading">
        <div><div className="change-heading__badges"><SeverityBadge value={change.severity} /><StatusBadge value={change.status} />{asBoolean(change.simulation) ? <span className="badge badge--neutral">演练记录</span> : null}</div><h1>{asText(change.summary, "法规变化详情")}</h1><p>{asText(change.source_name)} · {asText(change.target_name)} · 发现于 {formatDate(change.created_at)}</p></div>
        <RouteLink to={`/compliance-watch/changes/${encodeURIComponent(eventId)}/notification-preview`}>准备通知内容</RouteLink>
      </div>
      <GuardrailStrip />
      <ErrorOrLoading loading={resource.loading} error={resource.error} retry={resource.refresh} />
      {!resource.loading && !resource.error ? <>
        <Panel title="页面内容变化" subtitle="对照上次成功读取与本次内容；来源网页中的文字只用于核对，不会被当作操作指令。">
          {fragments.length ? <div className="diff-list">{fragments.map((fragment, index) => <article className="diff-pair" key={asText(fragment.fragment_id, String(index))}>
            <header><span>变化 {index + 1}</span><span className="badge badge--neutral">{statusLabel(asText(fragment.operation, "replace"))}</span>{asBoolean(fragment.noise_filtered) ? <span className="badge badge--neutral">已忽略页面噪声</span> : null}</header>
            <div className="diff-pair__columns"><div className="diff-block diff-block--before"><strong>上次成功读取</strong><pre>{asText(fragment.before_text, "（无）")}</pre></div><div className="diff-block diff-block--after"><strong>本次内容</strong><pre>{asText(fragment.after_text, "（无）")}</pre></div></div>
          </article>)}</div> : <EmptyState title="没有可显示的正文变化" body="变化记录仍保留；当前可能只包含已忽略的导航、时间或排版内容。" />}
        </Panel>
        <div className="analysis-grid">
          <div>
            <Panel title="变化说明" subtitle="来源事实、可能影响、不确定项和待人工确认内容分开展示。">
              {Object.keys(interpretation).length ? <div className="interpretation-grid"><InterpretationList title="来源事实" items={asStrings(interpretation.facts)} tone="fact" /><InterpretationList title="可能影响" items={asStrings(interpretation.potential_impact)} tone="impact" /><InterpretationList title="不确定项" items={asStrings(interpretation.uncertainties)} tone="uncertain" /><InterpretationList title="待人工确认" items={asStrings(interpretation.human_review)} tone="review" /></div> : <EmptyState title="尚无变化说明" body="仍可直接核对前后内容；没有可复核的说明时，不会用自动结论代替人工判断。" />}
            </Panel>
            <Panel title={`人工研判履历（${reviews.length}）`}>
              {reviews.length ? <div className="review-list">{reviews.map((review) => <div key={asText(review.review_id)}><StatusBadge value={review.status} /><div><strong>{asText(review.reviewer)}</strong><p>{asText(review.note, "未填写补充说明")}</p></div><time>{formatDate(review.created_at)}</time></div>)}</div> : <EmptyState title="尚无人工判断" body="当前仍等待责任人核对，不会被当作正式法规结论或对外发送。" />}
            </Panel>
          </div>
          <aside>
            <Panel title="记录人工判断" subtitle="当前结论只保存在本机，不会发送通知或改变项目状态。">
              <form className="review-form" onSubmit={submit}>
                <label className="form-field"><span>研判状态</span><select value={status} onChange={(event) => setStatus(event.target.value)}><option value="watch">继续观察</option><option value="needs_followup">需要跟进</option><option value="valid_update">确认有效变化</option><option value="false_positive">误报</option><option value="not_applicable">不适用</option><option value="closed">已关闭</option></select></label>
                <label className="form-field"><span>复核人</span><input required minLength={2} maxLength={120} value={reviewer} onChange={(event) => setReviewer(event.target.value)} /></label>
                <label className="form-field"><span>依据 / 备注</span><textarea maxLength={1000} value={note} onChange={(event) => setNote(event.target.value)} placeholder="说明证据、适用边界和待确认项。" /></label>
                {error ? <ErrorState error={error} /> : null}
                <button className="button button--primary" disabled={pending}><FileCheck2 size={16} />{pending ? "正在记录…" : "保存研判"}</button>
              </form>
            </Panel>
          </aside>
        </div>
      </> : null}
    </Page>
  );
}

export function NotificationPreviewPage() {
  const { eventId = "" } = useParams();
  const navigate = useNavigate();
  const resource = useResource(() => api.notification(eventId), [eventId]);
  const preview = asRecord(resource.data);
  const reviews = asRows(preview, "reviews");
  const outboxTargets = asRows(preview, "outbox_targets").filter((target) => asBoolean(target.enabled));
  const outboxes = asRows(preview, "outboxes");
  const outboxConfig = asRecord(preview.outbox_config);
  const [reviewer, setReviewer] = useState("local_operator");
  const [note, setNote] = useState("");
  const [pending, setPending] = useState<"reviewed" | "approved" | "rejected" | null>(null);
  const [mutationError, setMutationError] = useState<unknown>(null);
  const [targetId, setTargetId] = useState("");
  const [outboxActor, setOutboxActor] = useState("local_operator");
  const [outboxReason, setOutboxReason] = useState("");
  const [targetScopeConfirmed, setTargetScopeConfirmed] = useState(false);
  const [noDispatchConfirmed, setNoDispatchConfirmed] = useState(false);
  const [outboxPending, setOutboxPending] = useState(false);
  const [outboxError, setOutboxError] = useState<unknown>(null);
  const hasPreview = Boolean(asText(preview.notification_id, ""));
  const status = asText(preview.status, "previewed");
  const eventReviewStatus = asText(preview.event_review_status, "pending_review");
  const simulation = asBoolean(preview.simulation);
  const selectedTargetId = targetId || asText(outboxTargets[0]?.target_id);
  const canReview = status === "previewed" && ["valid_update", "needs_followup", "watch"].includes(eventReviewStatus);
  const canApprove = status === "reviewed" && !simulation && ["valid_update", "needs_followup"].includes(eventReviewStatus);

  async function review(nextStatus: "reviewed" | "approved" | "rejected") {
    setPending(nextStatus);
    setMutationError(null);
    try {
      await api.reviewNotification(asText(preview.notification_id), {
        status: nextStatus,
        reviewer,
        note,
        payload_hash: asText(preview.content_hash),
      });
      setNote("");
      resource.refresh();
    } catch (error) {
      setMutationError(error);
    } finally {
      setPending(null);
    }
  }

  function resetOutboxConfirmations() {
    setTargetScopeConfirmed(false);
    setNoDispatchConfirmed(false);
  }

  async function prepareOutbox() {
    setOutboxPending(true);
    setOutboxError(null);
    try {
      const outbox = await api.prepareNotificationOutbox(asText(preview.notification_id), {
        target_id: selectedTargetId,
        actor: outboxActor,
        reason: outboxReason,
        payload_hash: asText(preview.content_hash),
        confirm_target_scope: true,
        confirm_no_dispatch: true,
      });
      navigate(`/compliance-watch/notification-outbox/${encodeURIComponent(outbox.outbox_id)}`);
    } catch (error) {
      setOutboxError(error);
    } finally {
      setOutboxPending(false);
    }
  }

  const decision = status === "approved"
    ? { title: "已确认本地草稿", body: "内容已确认；当前仍未获得发送授权。", ready: true }
    : status === "rejected"
      ? { title: "草稿已驳回", body: "驳回记录已保存在本机，不会进入后续发送准备。", ready: false }
      : status === "reviewed"
        ? { title: "内容已复核", body: simulation ? "受控演练不能批准。" : "需再次批准；批准本身也不会发送。", ready: true }
        : { title: "等待内容复核", body: "事件须先完成有效性研判，随后才能审核通知正文。", ready: false };
  return (
    <Page>
      <BackLink to={`/compliance-watch/changes/${encodeURIComponent(eventId)}`}>返回变化详情</BackLink>
      <PageHeader eyebrow="通知内容准备" title="核对本地通知草稿" description="先确认变化说明和通知内容；当前未获得对外发送授权，所有操作只保存在本机。" />
      <GuardrailStrip />
      <ErrorOrLoading
        loading={resource.loading}
        error={resource.error}
        retry={resource.refresh}
        loadingLabel="正在读取通知内容和接收范围…"
        errorMessage="当前通知草稿暂时无法读取。请重试；失败不会发送消息或改变现有审核状态。"
      />
      {!resource.loading && !resource.error && !hasPreview ? <EmptyState title="找不到这份通知草稿" body="该草稿可能已失效或地址不完整。请返回法规变化详情，从当前内容重新准备。" /> : null}
      {!resource.loading && !resource.error && hasPreview ? <div className="detail-layout notification-layout">
        <div className="detail-layout__main">
          <Panel title="通知正文" subtitle="请核对事实、适用范围和待确认内容。" action={<StatusBadge value={status} />}>
            <pre className="notification-preview">{asText(preview.markdown, "暂无预览正文")}</pre>
            <div className="preview-footer"><span><FileCheck2 />内容：{statusLabel(status)}</span><span><ShieldCheck />变化判断：{statusLabel(eventReviewStatus)}</span><span><LockKeyhole />未授权不会发送</span><span><Link2 />来自当前法规变化</span></div>
          </Panel>
          <Panel title={`内容复核记录（${reviews.length}）`} subtitle="每次复核都对应当时的通知内容；内容确认后仍不会发送。">
            {reviews.length ? <div className="review-list">{reviews.map((item) => <div key={asText(item.review_id)}><StatusBadge value={item.status} /><span><strong>{asText(item.reviewer)}</strong><p>{asText(item.note)}</p></span><time>{formatDate(item.created_at)}</time></div>)}</div> : <EmptyState title="暂无通知审核记录" body="先完成变化事件研判，再复核通知内容。" />}
          </Panel>
          <Panel title={`已准备的接收目标（${outboxes.length}）`} subtitle="通知内容、接收范围和对外发送需分别确认；这里不提供发送按钮。">
            {outboxes.length ? <div className="outbox-list">{outboxes.map((item) => {
              const outboxId = asText(item.outbox_id);
              return <RouteLink key={outboxId} to={`/compliance-watch/notification-outbox/${encodeURIComponent(outboxId)}`}>
                <span><strong>{asText(item.target_label, asText(item.target_id))}</strong><small>{statusLabel(item.channel)} · 第 {asNumber(item.current_version)} 次范围记录</small></span>
                <StatusBadge value={item.status} />
                <ArrowRight size={15} />
              </RouteLink>;
            })}</div> : <EmptyState title="尚未准备接收目标" body={status === "approved" ? "可在右侧从固定目标中选择本地预览范围，再单独确认。" : "只有正文确认后才可准备；确认正文不等于获得接收范围或发送授权。"} />}
          </Panel>
        </div>
        <aside className="detail-layout__side">
          <Panel title="内容确认" subtitle="审核人文字仅用于本机协作记录；对外发送仍为关闭。">
            <div className={`decision-note ${decision.ready ? "decision-note--ready" : "decision-note--blocked"}`}>
              {decision.ready ? <CheckCircle2 /> : <ShieldAlert />}
              <div><strong>{decision.title}</strong><span>{decision.body}</span></div>
            </div>
            <dl className="field-grid field-grid--single">
              <Field label="通知状态"><StatusBadge value={status} /></Field>
              <Field label="事件研判"><StatusBadge value={eventReviewStatus} /></Field>
              <Field label="受控演练" value={simulation ? "是（禁止批准）" : "否"} />
              <Field label="发送能力" value={asBoolean(preview.dispatch_available) ? "已开放" : "未开放"} />
            </dl>
            {!["approved", "rejected"].includes(status) ? <div className="review-form">
              <label className="form-field"><span>审核人标识</span><input value={reviewer} onChange={(event) => setReviewer(event.target.value)} minLength={2} maxLength={120} /></label>
              <label className="form-field"><span>审核说明</span><textarea value={note} onChange={(event) => setNote(event.target.value)} minLength={4} maxLength={1000} placeholder="记录证据、取舍或驳回原因。" /></label>
              {mutationError ? <ErrorState error={mutationError} /> : null}
              <div className="button-stack">
                {status === "previewed" ? <button className="button button--primary" disabled={!canReview || reviewer.trim().length < 2 || note.trim().length < 4 || pending !== null} onClick={() => void review("reviewed")}><FileCheck2 size={16} />{pending === "reviewed" ? "正在记录…" : "标记内容已复核"}</button> : null}
                {status === "reviewed" ? <button className="button button--primary" disabled={!canApprove || reviewer.trim().length < 2 || note.trim().length < 4 || pending !== null} onClick={() => void review("approved")}><ShieldCheck size={16} />{pending === "approved" ? "正在记录…" : "批准本地草稿"}</button> : null}
                <button className="button button--danger-ghost" disabled={reviewer.trim().length < 2 || note.trim().length < 4 || pending !== null} onClick={() => void review("rejected")}><XCircle size={16} />{pending === "rejected" ? "正在记录…" : "驳回草稿"}</button>
              </div>
            </div> : null}
          </Panel>
          <Panel title="准备接收目标" subtitle="只能从预先确认的固定目标中选择；当前操作只保存在本机。">
            <div className="outbox-config-note">
              <span><LockKeyhole size={16} />固定目标配置</span>
              <span><StatusBadge value={asBoolean(outboxConfig.config_valid) ? "healthy" : "blocked"} /></span>
              <small>{asBoolean(outboxConfig.delivery_enabled) ? "已允许进入后续授权流程" : "当前仅允许本地预览"}</small>
            </div>
            {status !== "approved" ? <EmptyState title="等待正文批准" body="先完成内容复核与批准；接收范围还需在下一步单独确认。" /> : !asBoolean(outboxConfig.config_valid) ? <EmptyState title="固定接收对象配置需要核对" body="当前固定清单不完整，暂不能准备接收范围。请联系管理员修复配置；页面不会改用临时目标。" /> : outboxTargets.length ? <div className="review-form outbox-prepare-form">
              <label className="form-field"><span>固定目标</span><select value={selectedTargetId} onChange={(event) => { setTargetId(event.target.value); resetOutboxConfirmations(); }}>{outboxTargets.map((target) => <option key={asText(target.target_id)} value={asText(target.target_id)}>{asText(target.label, asText(target.target_id))} · {statusLabel(target.channel)}</option>)}</select></label>
              <label className="form-field"><span>操作人</span><input value={outboxActor} minLength={2} maxLength={120} onChange={(event) => { setOutboxActor(event.target.value); resetOutboxConfirmations(); }} /><LocalActorHelp /></label>
              <label className="form-field"><span>准备说明</span><textarea value={outboxReason} minLength={4} maxLength={1000} placeholder="说明目标范围和本次本地演练目的。" onChange={(event) => { setOutboxReason(event.target.value); resetOutboxConfirmations(); }} /></label>
              <label className="project-control-confirm"><input type="checkbox" checked={targetScopeConfirmed} onChange={(event) => setTargetScopeConfirmed(event.target.checked)} /><span><strong>我已核对固定目标与接收范围</strong><small>接收目标不能在这里自由输入或临时替换。</small></span></label>
              <label className="project-control-confirm"><input type="checkbox" checked={noDispatchConfirmed} onChange={(event) => setNoDispatchConfirmed(event.target.checked)} /><span><strong>我确认本动作不会发送</strong><small>这里只保存本地接收范围和后续复核入口。</small></span></label>
              {outboxError ? <ErrorState error={outboxError} /> : null}
              <button className="button button--primary" disabled={!selectedTargetId || outboxActor.trim().length < 2 || outboxReason.trim().length < 4 || !targetScopeConfirmed || !noDispatchConfirmed || outboxPending} onClick={() => void prepareOutbox()}><Send size={16} />{outboxPending ? "正在准备…" : "保存本地接收目标"}</button>
            </div> : <EmptyState title="没有可用的固定目标" body="固定目标为空或未通过检查时，暂不能继续；请联系管理员核对授权范围。" />}
          </Panel>
        </aside>
      </div> : null}
    </Page>
  );
}

export function RunsPage() {
  const resource = useResource(() => Promise.all([api.runs(), api.health()]), []);
  const runsPayload = asRecord(resource.data?.[0]);
  const health = asRecord(resource.data?.[1]);
  const runs = asRows(runsPayload);
  return (
    <Page>
      <PageHeader eyebrow="OPERATIONS & AUDIT" title="运行与审计" description="每次盘点、发现、监控和测试抓取均保留状态、计数、错误和外部副作用凭据。" action={<button className="button button--ghost" onClick={resource.refresh}><RefreshCw size={16} />刷新</button>} />
      <ErrorOrLoading loading={resource.loading} error={resource.error} retry={resource.refresh} />
      {!resource.loading && !resource.error ? <>
        <div className="run-health-grid">
          <div><ServerCog /><span>系统状态<strong><StatusBadge value={health.status} /></strong></span></div>
          <div><Database /><span>数据库版本<strong>v{asNumber(health.database_schema_version)}</strong></span></div>
          <div><LockKeyhole /><span>上游写入<strong>{asBoolean(health.upstream_write) ? "已启用" : "关闭"}</strong></span></div>
          <div><BellRing /><span>外部发送<strong>{asBoolean(health.external_delivery_enabled) ? "已启用" : "关闭"}</strong></span></div>
        </div>
        <Panel title={`运行记录（${asNumber(runsPayload.total)}）`} subtitle="点击任一记录进入独立回放页；失败或 partial 不会被伪装成 completed。">
          {runs.length ? <div className="run-list">{runs.map((run) => {
            const receipt = asRecord(run.receipt);
            const runId = asText(run.run_id);
            return <Link className="run-list__row" key={runId} to={`/compliance-watch/system/runs/${encodeURIComponent(runId)}`} aria-label={`查看运行 ${asText(run.mode)}`}>
              <div className="run-mode"><Activity size={17} /><span><strong>{asText(run.mode)}</strong><code>{runId}</code></span></div>
              <div className="run-list__signals"><span>扫描 <b>{asNumber(receipt.documents_scanned)}</b></span><span>错误 <b>{asNumber(run.error_count)}</b></span><span>外写 <b>{asNumber(run.external_writes)}</b></span></div>
              <StatusBadge value={run.status} />
              <time>{formatDate(run.started_at)}</time>
              <ArrowRight size={16} />
            </Link>;
          })}</div> : <EmptyState title="暂无运行记录" body="通过唯一入口执行 inventory 或 discover 后，运行凭据会显示在这里。" />}
        </Panel>
      </> : null}
    </Page>
  );
}

export function RunDetailPage() {
  const { runId = "" } = useParams();
  const resource = useResource(() => api.run(runId), [runId]);
  const run = asRecord(resource.data);
  const metrics = asRecord(run.metrics);
  const errors = asRows(run, "errors");
  const artifacts = Object.entries(asRecord(run.artifacts));
  const boundary = asRecord(run.boundary);
  const receipt = asRecord(run.receipt);
  const hasExternalWrite = asBoolean(boundary.external_write_detected);
  return (
    <Page>
      <BackLink to="/compliance-watch/system/runs">返回运行列表</BackLink>
      <PageHeader
        eyebrow="RUN RECEIPT / READ-ONLY REPLAY"
        title={run.mode ? `${asText(run.mode)} 运行详情` : "运行详情"}
        description="回放本机数据库中的标准化 receipt、阶段错误和副作用边界，不触发重跑。"
        action={<div className="run-detail-actions"><StatusBadge value={run.status} /><button className="button button--ghost" onClick={resource.refresh}><RefreshCw size={16} />刷新</button></div>}
      />
      <ErrorOrLoading loading={resource.loading} error={resource.error} retry={resource.refresh} />
      {!resource.loading && !resource.error ? <>
        <div className="run-detail-summary">
          <article><Activity /><span>运行模式<strong>{asText(run.mode)}</strong><code>{asText(run.run_id)}</code></span></article>
          <article><PlayCircle /><span>开始时间<strong>{formatDate(run.started_at)}</strong><small>唯一入口记录</small></span></article>
          <article><CheckCircle2 /><span>完成时间<strong>{formatDate(run.completed_at, "仍在运行")}</strong><small>耗时 {formatDuration(run.duration_ms)}</small></span></article>
          <article className={asNumber(run.error_count) ? "run-detail-summary--warning" : ""}><AlertTriangle /><span>阶段错误<strong>{asNumber(run.error_count)}</strong><small>不掩盖 partial / failed</small></span></article>
        </div>

        <div className="run-detail-layout">
          <div className="run-detail-layout__main">
            <Panel title="执行计数" subtitle="固定指标从已脱敏 receipt 中提取；未涉及的阶段保持 0。">
              <div className="run-detail-metrics">{RUN_METRIC_LABELS.map(([key, label]) => <article key={key}><span>{label}</span><strong>{asNumber(metrics[key]).toLocaleString("zh-CN")}</strong><code>{key}</code></article>)}</div>
            </Panel>

            <Panel title={`阶段错误（${errors.length}）`} subtitle="仅显示有限阶段、错误码和脱敏对象引用，不暴露堆栈、路径或凭据。">
              {errors.length ? <div className="run-error-list">{errors.map((error, index) => <article key={`${asText(error.stage)}-${index}`}><AlertTriangle /><div><strong>{asText(error.stage)}</strong><code>{asText(error.error_code)}</code><span>{[asText(error.connector_id, ""), asText(error.target_id, "")].filter(Boolean).join(" · ")}</span></div></article>)}</div> : <EmptyState title="本次没有阶段错误" body="receipt 中的 errors 为空；这不替代业务完整性或技术签字判断。" />}
            </Panel>

            <Panel title="标准化 Receipt" subtitle="原始本机记录经过递归大小上限、敏感键脱敏和路径遮蔽后回放。">
              <pre className="run-receipt-json">{JSON.stringify(receipt, null, 2)}</pre>
            </Panel>
          </div>

          <aside>
            <Panel title="副作用边界" subtitle="详情页本身只读，不提供重跑或发送按钮。">
              <div className={`run-boundary-state ${hasExternalWrite ? "run-boundary-state--danger" : "run-boundary-state--safe"}`}>
                {hasExternalWrite ? <ShieldAlert /> : <ShieldCheck />}
                <span><strong>{hasExternalWrite ? "检测到外部写入" : "未记录外部写入"}</strong><small>{asText(run.boundary_notice)}</small></span>
              </div>
              <dl className="field-grid field-grid--single">
                <Field label="上游写入" value={asBoolean(boundary.upstream_write) ? "是" : "否"} />
                <Field label="外部写入数" value={asNumber(boundary.external_writes)} />
                <Field label="回放模式" value="loopback / read-only" />
              </dl>
            </Panel>

            <Panel title="证据定位" subtitle="只显示允许的稳定 ID 和哈希，不返回本机路径。">
              {artifacts.length ? <dl className="field-grid field-grid--single">{artifacts.map(([key, value]) => <Field key={key} label={RUN_ARTIFACT_LABELS[key] ?? key}><code className="run-artifact-value">{asText(value)}</code></Field>)}</dl> : <EmptyState title="本次无额外产物 ID" body="运行可能只完成健康盘点、读取或校验。" />}
            </Panel>
          </aside>
        </div>
      </> : null}
    </Page>
  );
}

export function NotFoundPage() {
  return <Page className="not-found"><div><ShieldAlert /><span>404</span></div><h1>这个功能还没有开放</h1><p>可以先回到工作台查法规、找 Checklist 与经验，或继续处理已有项目。</p><Link className="button button--primary" to="/compliance-watch/overview"><ArrowLeft size={16} />返回工作台</Link></Page>;
}
