import {
  Activity,
  AlertTriangle,
  ArchiveRestore,
  ArrowRight,
  CheckCircle2,
  Database,
  HardDrive,
  RefreshCw,
  ServerCog,
  ShieldCheck,
} from "lucide-react";
import { Link } from "react-router-dom";
import {
  api,
  asBoolean,
  asNumber,
  asRecord,
  asRows,
  asText,
  formatDate,
} from "../../api/client";
import { ErrorState, LoadingState, PageHeader, StatusBadge } from "../../components/ui";
import { useResource } from "../../hooks/useResource";

const connectorKinds: Record<string, string> = {
  work_management: "SQLite 事实层",
  obsidian: "知识物化层",
  knowledge_hub: "只读检索层",
  local_files: "本地白名单",
};

function connectorAttention(connector: Record<string, unknown>) {
  const reason = asText(connector.attention_reason, "");
  if (reason === "upstream_health_critical") {
    const count = asNumber(connector.critical_check_count);
    return count > 0
      ? `上游健康检查仍有 ${count} 项需处理；请在上游处置并重新生成健康报告。`
      : "上游健康检查仍有需处理项；请在上游处置并重新生成健康报告。";
  }
  if (reason === "upstream_health_report_invalid") return "上游健康报告无法读取；请先修复报告再刷新。";
  if (reason === "database_missing") return "只读事实库当前不可用；请核对本机数据入口。";
  if (reason === "connector_unavailable") return "该只读入口当前不可用；请核对本机路径或服务。";
  if (reason === "connector_coverage_partial") return "仅有部分配置范围可读；未覆盖部分不会计为健康。";
  if (reason === "connector_health_check_failed") return "本次实时检查失败；请查看运行回放后重试。";
  if (reason === "connector_health_degraded") return "该入口当前降级；请核对上游健康状态。";
  return "";
}

function percent(value: number, total: number) {
  return total ? Math.round((value / total) * 100) : 0;
}

function formatDuration(value: number) {
  if (value < 1_000) return `${value}ms`;
  return `${(value / 1_000).toFixed(value % 1_000 ? 1 : 0)}s`;
}

export function OperationsHealthPage() {
  const resource = useResource(
    () => Promise.all([api.health(), api.runs(), api.backupRetention()]),
    [],
  );
  const health = asRecord(resource.data?.[0]);
  const runsPayload = asRecord(resource.data?.[1]);
  const connectors = asRows(health, "connectors");
  const runs = asRows(runsPayload).slice(0, 10);
  const latestRun = asRecord(health.latest_run);
  const latestRunDetails = runs.find((run) => asText(run.run_id, "") === asText(latestRun.run_id, ""));
  const structuredSources = asRecord(health.structured_source_registry);
  const retention = resource.data?.[2] ?? null;
  const backupSummary = retention?.plan.summary;
  const healthyConnectors = connectors.filter(
    (connector) => connector.status === "healthy" && connector.coverage_status === "available",
  ).length;
  const successfulRuns = runs.filter((run) => run.status === "success").length;
  const connectorCoverage = percent(healthyConnectors, connectors.length);
  const runSuccessRate = percent(successfulRuns, runs.length);
  const protectedCoverage = percent(
    backupSummary?.protected_count ?? 0,
    backupSummary?.backup_count ?? 0,
  );
  const visibleItems = connectors.reduce((sum, connector) => sum + asNumber(connector.item_count), 0);
  const status = asText(health.status, "unknown");
  const healthy = status === "healthy";
  const critical = status === "critical";
  const headline = healthy
    ? "系统运营正常"
    : critical
      ? "系统运营需要处置"
      : "运营覆盖部分可用";

  return (
    <div className="page operations-health-page">
      <PageHeader
        eyebrow="SYSTEM OPERATIONS · REAL DATA"
        title="系统运营健康"
        description="实时回放本机数据入口、最近运行、备份保护和副作用边界；部分覆盖不会被伪装为全部健康。"
        action={(
          <>
            <Link className="button button--secondary" to="/compliance-watch/system/runs">
              <Activity size={15} />运行回放
            </Link>
            <button className="button button--primary" type="button" onClick={resource.refresh}>
              <RefreshCw size={15} />刷新数据
            </button>
          </>
        )}
      />

      {resource.loading ? <LoadingState label="正在读取系统运营证据…" /> : null}
      {resource.error ? <ErrorState error={resource.error} onRetry={resource.refresh} /> : null}

      {!resource.loading && !resource.error ? (
        <>
          <div className="operations-health-layout">
            <section className={`operations-status-panel operations-status-panel--${critical ? "critical" : healthy ? "healthy" : "warning"}`}>
              <header>
                {healthy ? <CheckCircle2 /> : <AlertTriangle />}
                <div>
                  <h2>{headline}</h2>
                  <p>{healthyConnectors}/{connectors.length} 个连接器完整可用；当前总状态为 <strong>{status}</strong>。</p>
                </div>
                <StatusBadge value={status} />
              </header>
              <div className="operations-primary-metrics">
                <article>
                  <span>连接器完整覆盖</span>
                  <strong>{healthyConnectors}/{connectors.length}</strong>
                  <small>{visibleItems.toLocaleString("zh-CN")} 条可见线索</small>
                </article>
                <article>
                  <span>结构化来源 API 核验</span>
                  <strong>{asNumber(structuredSources.api_verified)}/{asNumber(structuredSources.total)}</strong>
                  <small>{asNumber(structuredSources.attention)} 个入口待人工定位或保持元数据态</small>
                </article>
                <article>
                  <span>最近运行</span>
                  <strong>{asText(latestRun.status)}</strong>
                  <small>{asText(latestRun.mode)} · {formatDuration(asNumber(latestRunDetails?.duration_ms))}</small>
                </article>
              </div>
            </section>

            <aside className="operations-assurance-panel">
              <header><ShieldCheck /><h2>运行与恢复保障</h2></header>
              <div className="operations-progress">
                <div>
                  <span>最近 {runs.length} 次运行成功</span><strong>{runSuccessRate}%</strong>
                  <i><b style={{ width: `${runSuccessRate}%` }} /></i>
                </div>
                <div>
                  <span>备份强制保护覆盖</span><strong>{protectedCoverage}%</strong>
                  <i><b style={{ width: `${protectedCoverage}%` }} /></i>
                </div>
              </div>
              <Link className="operations-current-run" to={`/compliance-watch/system/runs/${encodeURIComponent(asText(latestRun.run_id, ""))}`}>
                <span>最近 receipt<strong>{formatDate(latestRun.started_at)}</strong></span>
                <ArrowRight size={16} />
              </Link>
              <div className="operations-boundary-grid">
                <span><ShieldCheck /><span>上游写入</span><strong>{asBoolean(health.upstream_write) ? "已启用" : "关闭"}</strong></span>
                <span><ShieldCheck /><span>外部发送</span><strong>{asBoolean(health.external_delivery_enabled) ? "已启用" : "关闭"}</strong></span>
              </div>
            </aside>
          </div>

          <section className="panel operations-connectors-panel">
            <div className="panel__header operations-table-header">
              <div><h2><ServerCog size={18} />数据入口连接状态</h2><p>每次打开都实时只读检查；历史盘点时间与当前检查时间分开显示。</p></div>
              <span>更新于 {formatDate(health.generated_at)}</span>
            </div>
            <table className="operations-connectors-table">
              <thead><tr><th>资源名称</th><th>入口类型</th><th>覆盖</th><th>状态</th><th>可见对象</th></tr></thead>
              <tbody>
                {connectors.map((connector) => {
                  const attention = connectorAttention(connector);
                  return (
                    <tr key={asText(connector.connector_id)}>
                      <td data-label="资源名称"><span className="operations-mobile-label">资源名称</span><span className="operations-resource"><Database size={16} /><span><strong>{asText(connector.label)}</strong><small>最新内容 {formatDate(connector.latest_item_at)}</small></span></span></td>
                      <td data-label="入口类型"><span className="operations-mobile-label">入口类型</span><span className="operations-cell-value">{connectorKinds[asText(connector.connector_id, "")] ?? "只读入口"}</span></td>
                      <td data-label="覆盖"><span className="operations-mobile-label">覆盖</span><span className="operations-cell-value"><StatusBadge value={connector.coverage_status} /></span></td>
                      <td data-label="状态"><span className="operations-mobile-label">状态</span><span className="operations-cell-value"><StatusBadge value={connector.status} />{attention ? <small className="operations-connector-attention">{attention}</small> : null}</span></td>
                      <td data-label="可见对象"><span className="operations-mobile-label">可见对象</span><span className="operations-cell-value"><strong>{asNumber(connector.item_count).toLocaleString("zh-CN")}</strong><small>检查 {formatDate(connector.checked_at)}</small></span></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </section>

          <div className="operations-evidence-grid">
            <Link to="/compliance-watch/system/runs"><Activity /><span><strong>{asNumber(runsPayload.total)} 条运行 receipt</strong><small>逐次回放成功、partial、blocked 与失败</small></span><ArrowRight /></Link>
            <Link to="/compliance-watch/system/retention"><ArchiveRestore /><span><strong>{backupSummary?.backup_count ?? 0} 份本机备份</strong><small>{backupSummary?.protected_count ?? 0} 份受保护 · Web 删除关闭</small></span><ArrowRight /></Link>
            <div><HardDrive /><span><strong>schema v{asNumber(health.database_schema_version)}</strong><small>私有输出 · loopback · owner-only</small></span><ShieldCheck /></div>
          </div>
        </>
      ) : null}
    </div>
  );
}
