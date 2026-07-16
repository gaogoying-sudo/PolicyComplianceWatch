import {
  ArchiveRestore,
  CalendarClock,
  CheckCircle2,
  CircleGauge,
  Database,
  FileClock,
  HardDrive,
  History,
  RefreshCw,
  ShieldCheck,
  ShieldX,
  Trash2,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  api,
  formatDate,
  type BackupRetentionPolicyBody,
  type BackupRetentionResponse,
} from "../../api/client";
import { EmptyState, ErrorState, LoadingState, PageHeader } from "../../components/ui";
import { useResource } from "../../hooks/useResource";

type RetentionItem = BackupRetentionResponse["plan"]["items"][number];

const actionLabels: Record<RetentionItem["action"], string> = {
  protect: "强制保护",
  retain: "按策略保留",
  delete: "待人工删除",
};

const reasonLabels: Record<string, string> = {
  policy_not_configured: "策略尚未配置",
  invalid_or_unreadable: "异常或不可读，禁止自动处理",
  pre_restore_safety_backup: "恢复前安全基线",
  legacy_or_incomplete: "旧格式或不完整备份",
  minimum_recovery_floor: "最低恢复基线",
  recent_full_window: "近期全部保留窗口",
  weekly_restore_point: "每周恢复点",
  monthly_restore_point: "每月恢复点",
  weekly_duplicate: "同周重复恢复点",
  monthly_duplicate: "同月重复恢复点",
  outside_retention_windows: "超出全部保留窗口",
};

function formatBytes(value: number): string {
  if (value < 1024) return `${value} B`;
  if (value < 1024 ** 2) return `${(value / 1024).toFixed(1)} KB`;
  if (value < 1024 ** 3) return `${(value / 1024 ** 2).toFixed(1)} MB`;
  return `${(value / 1024 ** 3).toFixed(1)} GB`;
}

function ratio(value: number, total: number): string {
  if (!total) return "0%";
  return `${Math.max(2, Math.min(100, (value / total) * 100))}%`;
}

function shortId(value: string): string {
  return value.length > 20 ? `${value.slice(0, 18)}…` : value;
}

export function BackupRetentionPage() {
  const resource = useResource(() => api.backupRetention(), []);
  const data = resource.data;
  const policy = data?.policy ?? null;
  const plan = data?.plan ?? null;
  const summary = plan?.summary;
  const [status, setStatus] = useState<BackupRetentionPolicyBody["status"]>("draft");
  const [retainAllDays, setRetainAllDays] = useState("");
  const [weeklyWeeks, setWeeklyWeeks] = useState("");
  const [monthlyMonths, setMonthlyMonths] = useState("");
  const [minimumBackups, setMinimumBackups] = useState("");
  const [actor, setActor] = useState("");
  const [reason, setReason] = useState("");
  const [recoveryReviewed, setRecoveryReviewed] = useState(false);
  const [manualOnly, setManualOnly] = useState(false);
  const [pending, setPending] = useState(false);
  const [mutationError, setMutationError] = useState<unknown>(null);
  const [receipt, setReceipt] = useState("");

  useEffect(() => {
    if (!policy) return;
    setStatus(policy.status);
    setRetainAllDays(String(policy.retain_all_days));
    setWeeklyWeeks(String(policy.weekly_retention_weeks));
    setMonthlyMonths(String(policy.monthly_retention_months));
    setMinimumBackups(String(policy.minimum_complete_backups));
  }, [policy]);

  const candidates = useMemo(
    () => plan?.items.filter((item) => item.action === "delete") ?? [],
    [plan],
  );
  const protectedBytes = useMemo(
    () => plan?.items.filter((item) => item.action !== "delete").reduce((sum, item) => sum + item.total_bytes, 0) ?? 0,
    [plan],
  );
  const numericFieldsValid = [retainAllDays, weeklyWeeks, monthlyMonths, minimumBackups]
    .every((value) => /^\d+$/.test(value));
  const manualReadyConfirmed = status === "draft" || (recoveryReviewed && manualOnly);
  const saveDisabled = pending
    || !numericFieldsValid
    || actor.trim().length < 2
    || reason.trim().length < 4
    || !manualReadyConfirmed;

  async function save(event: FormEvent) {
    event.preventDefault();
    setMutationError(null);
    setReceipt("");
    setPending(true);
    try {
      const updated = await api.saveBackupRetentionPolicy({
        status,
        retain_all_days: Number(retainAllDays),
        weekly_retention_weeks: Number(weeklyWeeks),
        monthly_retention_months: Number(monthlyMonths),
        minimum_complete_backups: Number(minimumBackups),
        expected_version: policy?.current_version ?? null,
        actor: actor.trim(),
        reason: reason.trim(),
        confirm_recovery_floor_reviewed: status === "manual_ready" && recoveryReviewed,
        acknowledge_manual_execution_only: status === "manual_ready" && manualOnly,
      });
      resource.replace(updated);
      setReceipt(status === "manual_ready"
        ? "策略已标记为人工可执行；仍未删除任何备份"
        : "策略草稿已保存；删除执行门继续关闭");
      setRecoveryReviewed(false);
      setManualOnly(false);
    } catch (error) {
      setMutationError(error);
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="page retention-page">
      <PageHeader
        eyebrow="SYSTEM ADMIN · OWNER-ONLY"
        title="数据保留与归档"
        description="用真实本机备份盘点制定日、周、月恢复点；先审阅计划，再通过唯一 CLI 入口显式执行。"
        action={(
          <>
            <Link className="button button--secondary" to="/compliance-watch/system/runs"><History size={15} />查看审计</Link>
            <button className="button button--ghost" type="button" onClick={resource.refresh}><RefreshCw size={15} />刷新盘点</button>
          </>
        )}
      />

      <div className="retention-boundary" role="note">
        <ShieldCheck size={19} />
        <div><strong>Web 删除关闭</strong><span>页面只能保存策略与预览候选；操作人是本机审计标签，不是身份认证。</span></div>
        <span>自动轮转 0 · 外部写入 0</span>
      </div>

      {resource.loading ? <LoadingState label="正在盘点 owner-only 本机备份…" /> : null}
      {resource.error ? <ErrorState error={resource.error} onRetry={resource.refresh} /> : null}

      {data && plan && summary ? (
        <>
          <section className="retention-summary" aria-label="备份保留摘要">
            <article><Database /><span>当前备份<strong>{summary.backup_count}</strong><small>只读取 manifest</small></span></article>
            <article><HardDrive /><span>本机占用<strong>{formatBytes(summary.total_bytes)}</strong><small>不包含上游数据</small></span></article>
            <article><ShieldCheck /><span>强制保护<strong>{summary.protected_count}</strong><small>异常与恢复基线不候选</small></span></article>
            <article className={summary.delete_candidate_count ? "is-attention" : ""}><Trash2 /><span>待人工候选<strong>{summary.delete_candidate_count}</strong><small>{formatBytes(summary.delete_candidate_bytes)}</small></span></article>
          </section>

          <div className="retention-layout">
            <div className="retention-main">
              <section className="panel retention-policy-panel">
                <div className="panel__header">
                  <div><h2><ShieldCheck size={18} />当前保留策略</h2><p>策略版本与计划哈希绑定；任何目录变化都会使旧计划失效。</p></div>
                  <span className={`badge badge--${policy?.status === "manual_ready" ? "success" : "warning"}`}>{policy ? (policy.status === "manual_ready" ? `人工可执行 · v${policy.current_version}` : `草稿 · v${policy.current_version}`) : "尚未配置"}</span>
                </div>
                {!policy ? <div className="retention-unconfigured"><CalendarClock /><div><strong>等待责任人定义保留周期</strong><span>系统没有代填推荐值，也不会从现有 备份数量推断政策。</span></div></div> : null}
                <form className="retention-policy-form" onSubmit={save}>
                  <fieldset disabled={pending}>
                    <div className="retention-policy-grid">
                      <label><span>近期全部保留</span><div><input aria-label="近期全部保留天数" type="number" min={1} max={365} required value={retainAllDays} onChange={(event) => setRetainAllDays(event.target.value)} /><em>天</em></div><small>窗口内每一份完整备份都保留</small></label>
                      <label><span>随后每周保留</span><div><input aria-label="每周保留周数" type="number" min={0} max={260} required value={weeklyWeeks} onChange={(event) => setWeeklyWeeks(event.target.value)} /><em>周</em></div><small>每个 ISO 周保留最新一份</small></label>
                      <label><span>随后每月保留</span><div><input aria-label="每月保留月数" type="number" min={0} max={120} required value={monthlyMonths} onChange={(event) => setMonthlyMonths(event.target.value)} /><em>月</em></div><small>每个自然月保留最新一份</small></label>
                      <label><span>最低完整基线</span><div><input aria-label="最低完整备份数" type="number" min={2} max={100} required value={minimumBackups} onChange={(event) => setMinimumBackups(event.target.value)} /><em>份</em></div><small>无论窗口如何都不能低于此数量</small></label>
                    </div>
                    <div className="retention-policy-meta">
                      <label className="form-field"><span>策略状态</span><select value={status} onChange={(event) => { setStatus(event.target.value as typeof status); setRecoveryReviewed(false); setManualOnly(false); }}><option value="draft">草稿，只预览</option><option value="manual_ready">人工可执行</option></select></label>
                      <label className="form-field"><span>审核人 *</span><input minLength={2} maxLength={120} required value={actor} onChange={(event) => setActor(event.target.value)} /><small>本机审计标签，不是 SSO。</small></label>
                      <label className="form-field"><span>保存原因 *</span><input minLength={4} maxLength={1000} required value={reason} onChange={(event) => setReason(event.target.value)} /></label>
                    </div>
                    {status === "manual_ready" ? (
                      <div className="retention-confirmations">
                        <label><input type="checkbox" checked={recoveryReviewed} onChange={(event) => setRecoveryReviewed(event.target.checked)} /><span><strong>我已核对最低恢复基线和所有强制保护项</strong><small>恢复前安全备份、旧格式、不完整和异常目录不会成为候选。</small></span></label>
                        <label><input type="checkbox" checked={manualOnly} onChange={(event) => setManualOnly(event.target.checked)} /><span><strong>我确认这只开放手工 CLI 执行资格</strong><small>没有自动调度；仍需提交当前计划哈希和显式删除确认。</small></span></label>
                      </div>
                    ) : null}
                  </fieldset>
                  {mutationError ? <ErrorState error={mutationError} /> : null}
                  {receipt ? <div className="inline-receipt" role="status" aria-live="polite"><CheckCircle2 /><div><strong>{receipt}</strong><span>已写入本机私有策略版本与审计；上游和外部写入均为 0。</span></div></div> : null}
                  <footer><button className="button button--primary" disabled={saveDisabled}><ShieldCheck size={15} />{pending ? "正在保存…" : status === "manual_ready" ? "保存并标记人工可执行" : "保存策略草稿"}</button><span>{policy ? `最近更新 ${formatDate(policy.updated_at)}` : "未创建策略版本"}</span></footer>
                </form>
              </section>

              <section className="panel retention-inventory-panel">
                <div className="panel__header"><div><h2><ArchiveRestore size={18} />备份清单与计划</h2><p>只显示最小元数据；不会在页面读取备份正文或数据库内容。</p></div><span className="badge badge--neutral">{plan.items.length} 份</span></div>
                <div className="table-wrap">
                  <table className="retention-table">
                    <thead><tr><th>备份</th><th>时间 / Schema</th><th>完整性</th><th>计划</th><th>占用</th></tr></thead>
                    <tbody>{plan.items.map((item) => (
                      <tr key={item.backup_id}>
                        <td><strong title={item.backup_id}>{shortId(item.backup_id)}</strong><small>{item.backup_kind === "pre_restore" ? "恢复前安全备份" : item.backup_kind === "manual" ? "人工备份" : "其他本机备份"}</small></td>
                        <td><span>{item.created_at ? formatDate(item.created_at) : "时间不可用"}</span><small>schema v{item.database_schema_version || "?"}</small></td>
                        <td><span className={`badge badge--${item.inventory_state === "invalid" ? "critical" : item.completeness === "complete" ? "success" : "warning"}`}>{item.inventory_state === "invalid" ? "异常" : item.completeness}</span></td>
                        <td><span className={`badge badge--${item.action === "delete" ? "critical" : item.action === "protect" ? "info" : "neutral"}`}>{actionLabels[item.action]}</span><small>{reasonLabels[item.action_reason] ?? item.action_reason}</small></td>
                        <td>{formatBytes(item.total_bytes)}</td>
                      </tr>
                    ))}</tbody>
                  </table>
                </div>
              </section>

              <section className="panel retention-guardrails-panel">
                <div className="panel__header"><div><h2><ShieldX size={18} />不可突破的保护边界</h2><p>这些约束不由策略表单覆盖。</p></div></div>
                <div className="retention-guardrails">
                  <article><ArchiveRestore /><span><strong>恢复前安全备份永久保护</strong><small>必须另行人工处置，避免事故上下文被轮转吞掉。</small></span></article>
                  <article><ShieldCheck /><span><strong>全部候选先校验再删除</strong><small>任一哈希、权限、路径或数据库检查失败，删除数量固定为 0。</small></span></article>
                  <article><CircleGauge /><span><strong>计划哈希防陈旧执行</strong><small>新增备份、目录变化或策略版本变化后必须重新预览。</small></span></article>
                  <article><FileClock /><span><strong>无冷存储与自动调度</strong><small>首版只管理本机目录；远端归档与周期任务仍需单独授权。</small></span></article>
                </div>
              </section>
            </div>

            <aside className="retention-side">
              <section className="panel retention-storage-panel">
                <div className="panel__header"><div><h2><HardDrive size={18} />存储分布</h2><p>来自当前真实 manifest 汇总</p></div></div>
                <div className="retention-storage-body">
                  <div><span>保留与强制保护<strong>{formatBytes(protectedBytes)}</strong></span><i><b style={{ width: ratio(protectedBytes, summary.total_bytes) }} /></i></div>
                  <div className="is-delete"><span>待人工候选<strong>{formatBytes(summary.delete_candidate_bytes)}</strong></span><i><b style={{ width: ratio(summary.delete_candidate_bytes, summary.total_bytes) }} /></i></div>
                  <footer><span>总本机备份占用</span><strong>{formatBytes(summary.total_bytes)}</strong></footer>
                </div>
              </section>

              <section className="panel retention-queue-panel">
                <div className="panel__header"><div><h2><Trash2 size={18} />人工删除队列</h2><p>页面不能批准或执行删除</p></div><span className={`badge badge--${candidates.length ? "critical" : "success"}`}>{candidates.length} 待处理</span></div>
                {candidates.length ? <div className="retention-queue">{candidates.map((item) => (
                  <article key={item.backup_id}><header><strong title={item.backup_id}>{shortId(item.backup_id)}</strong><span>{formatBytes(item.total_bytes)}</span></header><p>{reasonLabels[item.action_reason] ?? item.action_reason}</p><small>{formatDate(item.created_at)} · schema v{item.database_schema_version}</small></article>
                ))}</div> : <EmptyState title={policy ? "当前没有删除候选" : "策略尚未配置"} body={policy ? "当前备份都位于保留窗口或保护基线中。" : "保存策略后才会生成候选；系统不会默认推断保留周期。"} />}
              </section>

              <section className="panel retention-command-panel">
                <div className="panel__header"><div><h2><CalendarClock size={18} />手工执行门</h2><p>仅在策略人工就绪后显示当前计划</p></div></div>
                {policy?.status === "manual_ready" ? <div className="retention-command"><span>当前计划哈希</span><code>{plan.plan_hash}</code><p>执行仍需在终端提交此哈希、操作人、原因和显式确认；页面没有删除端点。</p></div> : <div className="retention-command retention-command--blocked"><ShieldX /><strong>执行资格未开放</strong><p>先保存草稿并由责任人完成双确认。自动调度始终关闭。</p></div>}
              </section>
            </aside>
          </div>
        </>
      ) : null}
    </div>
  );
}
