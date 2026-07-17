import {
  Activity,
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  BellRing,
  CalendarDays,
  CheckCircle2,
  CircleSlash2,
  FileText,
  LockKeyhole,
  Plus,
  RefreshCw,
  ShieldCheck,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  api,
  formatDate,
  type WeeklyDigestPreviewResponse,
  type WeeklyMonitoringReviewResponse,
} from "../../api/client";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  SeverityBadge,
  StatusBadge,
  statusLabel,
} from "../../components/ui";
import { useResource } from "../../hooks/useResource";

const EVENT_ID = /^cwevent_[0-9a-f]{20}$/;

function localDateValue(date: Date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function mondayFor(value: string | null) {
  const candidate = value && /^\d{4}-\d{2}-\d{2}$/.test(value)
    ? new Date(`${value}T12:00:00`)
    : new Date();
  const date = Number.isNaN(candidate.getTime()) ? new Date() : candidate;
  date.setDate(date.getDate() - ((date.getDay() + 6) % 7));
  return localDateValue(date);
}

function shiftedWeek(week: string, days: number) {
  const date = new Date(`${week}T12:00:00`);
  date.setDate(date.getDate() + days);
  return localDateValue(date);
}

function selectedFrom(value: string | null) {
  const unique = new Set(
    (value ?? "")
      .split(",")
      .map((item) => item.trim())
      .filter((item) => EVENT_ID.test(item)),
  );
  return [...unique].slice(0, 5);
}

const statusLabels: Record<string, string> = {
  empty: "本周没有变化事件",
  no_eligible_changes: "变化已记录，但没有可选摘要项",
  ready_with_exclusions: "可人工选取，部分事件已排除",
  ready: "可人工选取摘要项",
};

type MonitoringReviewOutcome = "" | "no_change_reviewed" | "followup_required";

const monitoringReviewOutcomeLabels: Record<Exclude<MonitoringReviewOutcome, "">, string> = {
  no_change_reviewed: "本周范围内未发现需处理变化",
  followup_required: "需要后续跟进",
};

function WeeklyMonitoringReviewPanel({
  data,
  loading,
  error,
  onRetry,
  onSaved,
}: {
  data: WeeklyMonitoringReviewResponse | null;
  loading: boolean;
  error: unknown;
  onRetry: () => void;
  onSaved: (value: WeeklyMonitoringReviewResponse) => void;
}) {
  const [outcome, setOutcome] = useState<MonitoringReviewOutcome>("");
  const [summary, setSummary] = useState("");
  const [coverageGap, setCoverageGap] = useState("");
  const [nextAction, setNextAction] = useState("");
  const [reviewer, setReviewer] = useState("");
  const [reason, setReason] = useState("");
  const [coverageConfirmed, setCoverageConfirmed] = useState(false);
  const [boundaryConfirmed, setBoundaryConfirmed] = useState(false);
  const [pending, setPending] = useState(false);
  const [saveError, setSaveError] = useState<unknown>(null);
  const [savedVersion, setSavedVersion] = useState<number | null>(null);

  const snapshotHash = data?.coverage_snapshot_hash ?? "";
  const reviewVersion = data?.review?.current_version ?? null;
  useEffect(() => {
    const review = data?.review;
    setOutcome(review?.outcome ?? "");
    setSummary(review?.review_summary ?? "");
    setCoverageGap(review?.coverage_gap ?? "");
    setNextAction(review?.next_action ?? "");
    setReviewer(review?.reviewer ?? "");
    setReason("");
    setCoverageConfirmed(false);
    setBoundaryConfirmed(false);
    setSaveError(null);
  }, [snapshotHash, reviewVersion]);
  useEffect(() => setSavedVersion(null), [snapshotHash]);

  if (loading) return <LoadingState label="正在核对本周监控范围与真实运行…" />;
  if (error) return <ErrorState error={error} onRetry={onRetry} />;
  if (!data) return null;

  const snapshot = data.coverage_snapshot;
  const latestRun = snapshot.latest_real_run;
  const noChangeAllowed = snapshot.eligibility.no_change_allowed;
  const existing = data.review;
  const stale = existing?.snapshot_status === "stale";
  const needsFollowup = outcome === "followup_required";
  function invalidateConfirmations() {
    setCoverageConfirmed(false);
    setBoundaryConfirmed(false);
    setSavedVersion(null);
  }
  const canSubmit = Boolean(
    outcome
    && summary.trim().length >= 8
    && reviewer.trim().length >= 2
    && reason.trim().length >= 4
    && coverageConfirmed
    && boundaryConfirmed
    && (!needsFollowup || (coverageGap.trim().length >= 4 && nextAction.trim().length >= 4))
    && (outcome !== "no_change_reviewed" || noChangeAllowed),
  );

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!canSubmit || !outcome) return;
    setPending(true);
    setSaveError(null);
    setSavedVersion(null);
    try {
      const saved = await api.saveWeeklyMonitoringReview({
        week_start: snapshot.window.week_start,
        outcome,
        review_summary: summary.trim(),
        coverage_gap: outcome === "followup_required" ? coverageGap.trim() : "",
        next_action: nextAction.trim(),
        expected_version: existing?.current_version ?? null,
        expected_coverage_snapshot_hash: snapshotHash,
        reviewer: reviewer.trim(),
        reason: reason.trim(),
        confirm_current_coverage_reviewed: coverageConfirmed,
        acknowledge_review_only_no_send_or_applicability: boundaryConfirmed,
      });
      onSaved(saved);
      setSavedVersion(saved.review?.current_version ?? null);
      setReason("");
      setCoverageConfirmed(false);
      setBoundaryConfirmed(false);
    } catch (caught) {
      setSaveError(caught);
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="panel weekly-monitoring-review" data-testid="weekly-monitoring-review">
      <header className="panel__header">
        <div>
          <h2>监控覆盖复核</h2>
          <p>把本周监控范围、真实运行和变化情况核对后留痕；这不是法规适用性或放行结论。</p>
        </div>
        <span className={`badge badge--${noChangeAllowed ? "success" : "warning"}`}>
          {noChangeAllowed ? "覆盖完整，可人工记录" : "需要后续跟进"}
        </span>
      </header>

      <div className="weekly-monitoring-review__facts" aria-label="本周监控覆盖事实">
        <article><small>当前监控范围</small><strong>{snapshot.scope.active_target_count} 个目标</strong><span>{snapshot.scope.active_source_count} 个法规来源</span></article>
        <article><small>最新真实运行</small><strong>{latestRun ? formatDate(latestRun.completed_at) : "尚无"}</strong><span>{latestRun ? `${latestRun.fetch_success}/${latestRun.targets_planned} 个目标成功` : "需要先完成真实只读监控"}</span></article>
        <article><small>本周变化</small><strong>{snapshot.changes.change_events} 个</strong><span>仍可进入回顾 {snapshot.changes.eligible_change_events} 个</span></article>
        <article><small>对外发送</small><strong>{snapshot.external_write_runs ? "检测到记录" : "未发送"}</strong><span>复核动作本身也不会发送</span></article>
      </div>

      {existing ? (
        <div className={`weekly-monitoring-review__current ${stale ? "is-stale" : ""}`}>
          <div>
            <strong>{monitoringReviewOutcomeLabels[existing.outcome]}</strong>
            <span>{existing.review_summary}</span>
            {existing.coverage_gap ? <small>覆盖缺口：{existing.coverage_gap}</small> : null}
            {existing.next_action ? <small>下一步：{existing.next_action}</small> : null}
          </div>
          <div>
            <span className={`badge badge--${stale ? "warning" : "success"}`}>{stale ? "证据已变化" : "当前证据"}</span>
            <small>版本 {existing.current_version} · {existing.reviewer} · {formatDate(existing.updated_at)}</small>
          </div>
        </div>
      ) : (
        <div className="weekly-monitoring-review__empty">
          <strong>本周尚未留下覆盖复核</strong>
          <span>系统不会因为没有变化而自动形成“无变化”结论。</span>
        </div>
      )}

      {!noChangeAllowed ? (
        <div className="weekly-monitoring-review__blockers" role="note">
          <strong>为什么现在不能记录“未发现需处理变化”</strong>
          <ul>{snapshot.eligibility.blockers.map((blocker) => <li key={blocker.code}>{blocker.label}</li>)}</ul>
        </div>
      ) : null}

      <form className="weekly-monitoring-review__form" onSubmit={submit}>
        <div className="form-grid form-grid--two">
          <label className="form-field">
            <span>人工复核结论 *</span>
            <select value={outcome} onChange={(event) => { setOutcome(event.target.value as MonitoringReviewOutcome); invalidateConfirmations(); }} required>
              <option value="">请选择</option>
              <option value="no_change_reviewed" disabled={!noChangeAllowed}>本周范围内未发现需处理变化</option>
              <option value="followup_required">需要后续跟进</option>
            </select>
            <small>结论由复核人选择，系统只负责检查是否满足记录条件。</small>
          </label>
          <label className="form-field">
            <span>复核人 *</span>
            <input value={reviewer} onChange={(event) => { setReviewer(event.target.value); invalidateConfirmations(); }} minLength={2} maxLength={120} required placeholder="本机审计标签，不等于登录身份" />
          </label>
        </div>
        <label className="form-field">
          <span>复核摘要 *</span>
          <textarea value={summary} onChange={(event) => { setSummary(event.target.value); invalidateConfirmations(); }} minLength={8} maxLength={1000} required placeholder="说明你核对了哪些监控范围、运行和变化事实" />
        </label>
        {needsFollowup ? (
          <div className="form-grid form-grid--two">
            <label className="form-field"><span>覆盖缺口 *</span><textarea value={coverageGap} onChange={(event) => { setCoverageGap(event.target.value); invalidateConfirmations(); }} minLength={4} maxLength={1000} required /></label>
            <label className="form-field"><span>下一步 *</span><textarea value={nextAction} onChange={(event) => { setNextAction(event.target.value); invalidateConfirmations(); }} minLength={4} maxLength={1000} required /></label>
          </div>
        ) : (
          <label className="form-field"><span>下一次检查安排</span><textarea value={nextAction} onChange={(event) => { setNextAction(event.target.value); invalidateConfirmations(); }} maxLength={1000} placeholder="例如：继续按周运行并复核后续变化" /></label>
        )}
        <label className="form-field">
          <span>记录原因 *</span>
          <textarea value={reason} onChange={(event) => { setReason(event.target.value); invalidateConfirmations(); }} minLength={4} maxLength={1000} required placeholder="为什么需要留下或修订这次复核" />
        </label>
        <label className="project-control-confirm"><input type="checkbox" checked={coverageConfirmed} onChange={(event) => setCoverageConfirmed(event.target.checked)} /><span><strong>我已核对当前监控目标、最新真实运行和本周变化</strong><small>同周出现新运行或监控范围变化后，这条记录会显示为证据已变化。</small></span></label>
        <label className="project-control-confirm"><input type="checkbox" checked={boundaryConfirmed} onChange={(event) => setBoundaryConfirmed(event.target.checked)} /><span><strong>我确认本次只保存人工复核，不发送消息，也不确认法规适用性</strong><small>本机复核人文字不是组织身份认证、技术签字或 Gate 决定。</small></span></label>
        {saveError ? <ErrorState error={saveError} /> : null}
        {savedVersion === existing?.current_version ? <div className="inline-receipt"><CheckCircle2 /><div><strong>覆盖复核已保存</strong><span>当前为版本 {savedVersion}，后续证据变化时需要重新核对。</span></div></div> : null}
        <footer><button className="button button--primary" disabled={!canSubmit || pending} type="submit"><ShieldCheck size={15} />{pending ? "正在保存…" : existing ? "保存新版本" : "保存人工复核"}</button></footer>
      </form>

      {data.versions.length ? (
        <details className="weekly-monitoring-review__history">
          <summary>查看复核历史（{data.versions.length} 个版本）</summary>
          <div>{data.versions.map((version) => (
            <article key={version.version_id}>
              <div><strong>版本 {version.version_no} · {monitoringReviewOutcomeLabels[version.outcome]}</strong><span className={`badge badge--${version.snapshot_status === "current" ? "success" : "warning"}`}>{version.snapshot_status === "current" ? "对应当前证据" : "历史证据"}</span></div>
              <p>{version.review_summary}</p>
              <small>{version.changed_by} · {formatDate(version.created_at)} · {version.reason}</small>
            </article>
          ))}</div>
        </details>
      ) : null}
    </section>
  );
}

export function WeeklyDigestPage() {
  const [params, setParams] = useSearchParams();
  const week = mondayFor(params.get("week"));
  const selectedInUrl = useMemo(() => selectedFrom(params.get("selected")), [params]);
  const resource = useResource(
    () => api.weeklyDigest(`?week_start=${encodeURIComponent(week)}`),
    [week],
  );
  const reviewResource = useResource(
    () => api.weeklyMonitoringReview(`?week_start=${encodeURIComponent(week)}`),
    [week],
  );
  const [preview, setPreview] = useState<WeeklyDigestPreviewResponse | null>(null);
  const [previewError, setPreviewError] = useState<unknown>(null);
  const [previewPending, setPreviewPending] = useState(false);
  const items = resource.data?.items ?? [];
  const itemById = useMemo(
    () => new Map(items.map((item) => [item.event_id, item])),
    [items],
  );
  const selected = selectedInUrl.filter(
    (eventId) => itemById.get(eventId)?.eligible_for_digest,
  );

  function replaceSelection(nextSelected: string[]) {
    const next = new URLSearchParams(params);
    next.set("week", week);
    if (nextSelected.length) next.set("selected", nextSelected.join(","));
    else next.delete("selected");
    setParams(next);
    setPreview(null);
    setPreviewError(null);
  }

  function changeWeek(nextWeek: string) {
    const next = new URLSearchParams();
    next.set("week", mondayFor(nextWeek));
    setParams(next);
    setPreview(null);
    setPreviewError(null);
  }

  function addEvent(eventId: string) {
    if (selected.length >= 5 || selected.includes(eventId)) return;
    replaceSelection([...selected, eventId]);
  }

  function moveEvent(index: number, direction: -1 | 1) {
    const target = index + direction;
    if (target < 0 || target >= selected.length) return;
    const next = [...selected];
    [next[index], next[target]] = [next[target], next[index]];
    replaceSelection(next);
  }

  async function generatePreview() {
    setPreviewPending(true);
    setPreviewError(null);
    try {
      setPreview(await api.previewWeeklyDigest({
        week_start: week,
        selected_event_ids: selected,
      }));
    } catch (error) {
      setPreviewError(error);
    } finally {
      setPreviewPending(false);
    }
  }

  const summary = resource.data?.summary;
  const runs = resource.data?.runs;
  const monitoring = resource.data?.monitoring;
  return (
    <div className="page page--wide weekly-digest-page">
      <PageHeader
        eyebrow="本周法规变化"
        title="周度法规回顾"
        description="从本周已发现的法规变化中人工选择最多五项，按你决定的顺序生成一份仅供内部核对的回顾。"
        action={<Link className="button button--ghost" to="/compliance-watch/changes"><BellRing size={16} />查看全部变化</Link>}
      />

      <div className="weekly-digest-boundary" role="note">
        <LockKeyhole size={18} />
        <div>
          <strong>由人选择顺序，不会自动发布</strong>
          <span>误报、尚未完成人工判断和演练内容不能加入；生成回顾不会改变任何法规、通知或项目状态。</span>
        </div>
        <span>当前只预览 · 不会发送</span>
      </div>

      <section className="weekly-digest-toolbar" aria-label="周摘要时间窗口">
        <div>
          <CalendarDays size={18} />
          <label>
            <span>周起始日（周一）</span>
            <input
              aria-label="周摘要起始日"
              type="date"
              value={week}
              onChange={(event) => changeWeek(event.target.value)}
            />
          </label>
        </div>
        <div className="weekly-digest-toolbar__actions">
          <button className="button button--ghost" onClick={() => changeWeek(shiftedWeek(week, -7))}><ArrowLeft size={15} />上一周</button>
          <button className="button button--ghost" onClick={() => changeWeek(mondayFor(null))}>本周</button>
          <button className="button button--ghost" onClick={() => changeWeek(shiftedWeek(week, 7))}>下一周<ArrowRight size={15} /></button>
          <button className="button button--secondary" onClick={() => { resource.refresh(); reviewResource.refresh(); }}><RefreshCw size={15} />刷新</button>
        </div>
      </section>

      {resource.loading ? <LoadingState label="正在聚合本周真实监控事实…" /> : null}
      {resource.error ? <ErrorState error={resource.error} onRetry={resource.refresh} /> : null}
      {!resource.loading && !resource.error && resource.data ? (
        <>
          <section className="weekly-digest-metrics" aria-label="周摘要聚合计数">
            <article><BellRing /><span><small>本周变化</small><strong>{summary?.change_events ?? 0}</strong><em>可选 {summary?.eligible_change_events ?? 0}</em></span></article>
            <article><CircleSlash2 /><span><small>不可加入</small><strong>{summary?.excluded_change_events ?? 0}</strong><em>演练 / 误报 / 待判断</em></span></article>
            <article><CheckCircle2 /><span><small>内容已确认</small><strong>{summary?.notifications_approved ?? 0}/{summary?.notifications ?? 0}</strong><em>已确认 / 全部草稿</em></span></article>
            <article><Activity /><span><small>本周检查</small><strong>{runs?.success ?? 0}/{runs?.total ?? 0}</strong><em>部分完成 {runs?.partial ?? 0} · 未成功 {runs?.failed ?? 0}</em></span></article>
            <article><ShieldCheck /><span><small>对外发送</small><strong>{(runs?.external_write_detected ?? 0) > 0 ? "已检测" : "未发送"}</strong><em>未授权时始终保持关闭</em></span></article>
            <article><FileText /><span><small>正在跟踪</small><strong>{monitoring?.active_targets ?? 0}</strong><em>来自 {monitoring?.active_sources ?? 0} 个法规来源</em></span></article>
          </section>

          <WeeklyMonitoringReviewPanel
            data={reviewResource.data}
            loading={reviewResource.loading}
            error={reviewResource.error}
            onRetry={reviewResource.refresh}
            onSaved={reviewResource.replace}
          />

          <div className="weekly-digest-layout">
            <section className="panel weekly-digest-pool">
              <header className="panel__header">
                <div>
                  <h2>本周变化</h2>
                  <p>{statusLabels[resource.data.status]}。按发现时间排列，是否纳入回顾由你判断。</p>
                </div>
                <span className={`badge badge--${resource.data.status === "ready" ? "success" : "warning"}`}>{statusLabels[resource.data.status]}</span>
              </header>
              {items.length ? (
                <div className="weekly-digest-candidates">
                  {items.map((item) => {
                    const isSelected = selected.includes(item.event_id);
                    return (
                      <article className={`weekly-digest-candidate ${item.eligible_for_digest ? "" : "is-blocked"}`} key={item.event_id}>
                        <header>
                          <div><SeverityBadge value={item.severity} /><StatusBadge value={item.status} />{item.simulation ? <span className="badge badge--warning">演练</span> : null}</div>
                          <time>{formatDate(item.created_at)}</time>
                        </header>
                        <h3>{item.summary}</h3>
                        <p>{item.source_name}<span>·</span>{item.target_name}</p>
                        <div className="weekly-digest-candidate__notification">
                          <BellRing size={14} />
                          <span>通知内容 {item.notification_status ? statusLabel(item.notification_status) : "尚未准备"}</span>
                          <small>复核 {item.notification_review_count} 次</small>
                        </div>
                        {item.eligibility_blockers.length ? (
                          <ul>{item.eligibility_blockers.map((blocker) => <li key={blocker.code}>{blocker.label}</li>)}</ul>
                        ) : null}
                        <footer>
                          <Link className="route-link" to={`/compliance-watch/changes/${encodeURIComponent(item.event_id)}`}>查看变化与来源</Link>
                          <button
                            className={`button ${isSelected ? "button--ghost" : "button--secondary"}`}
                            disabled={!item.eligible_for_digest || isSelected || selected.length >= 5}
                            onClick={() => addEvent(item.event_id)}
                          >
                            {isSelected ? <CheckCircle2 size={15} /> : <Plus size={15} />}
                            {isSelected ? "已加入" : "加入摘要"}
                          </button>
                        </footer>
                      </article>
                    );
                  })}
                </div>
              ) : <EmptyState title="本周没有变化事件" body="可切换其他周查看历史；没有变化不等于法规已完成复核。" />}
            </section>

            <aside className="weekly-digest-side">
              <section className="panel weekly-digest-selection">
                <header className="panel__header">
                  <div><h2>人工摘要顺序</h2><p>按加入顺序排列，可显式上下调整。</p></div>
                  <span className="weekly-digest-count">{selected.length}/5</span>
                </header>
                {selected.length ? (
                  <ol>
                    {selected.map((eventId, index) => {
                      const item = itemById.get(eventId);
                      if (!item) return null;
                      return (
                        <li key={eventId}>
                          <span>{index + 1}</span>
                          <div><strong>{item.summary}</strong><small>{item.source_name} · {item.severity}</small></div>
                          <div>
                            <button aria-label={`上移第 ${index + 1} 项`} disabled={index === 0} onClick={() => moveEvent(index, -1)}><ArrowUp /></button>
                            <button aria-label={`下移第 ${index + 1} 项`} disabled={index === selected.length - 1} onClick={() => moveEvent(index, 1)}><ArrowDown /></button>
                            <button aria-label={`移除第 ${index + 1} 项`} onClick={() => replaceSelection(selected.filter((id) => id !== eventId))}><X /></button>
                          </div>
                        </li>
                      );
                    })}
                  </ol>
                ) : <EmptyState title="尚未选择摘要项" body="只有完成人工有效性研判且不是演练的变化事件可以加入。" />}
                <footer>
                  <button className="button button--primary" disabled={!selected.length || previewPending} onClick={() => void generatePreview()}>
                    <FileText size={15} />{previewPending ? "正在生成…" : "生成回顾预览"}
                  </button>
                  <small>只生成当前预览，不会保存或发送。</small>
                </footer>
              </section>

              {previewError ? <ErrorState error={previewError} /> : null}
              {preview ? (
                <section className="panel weekly-digest-preview" data-testid="weekly-digest-preview">
                  <header className="panel__header">
                    <div><h2>回顾预览</h2><p>共 {preview.selected_count} 项；这份预览不会保存或发送。</p></div>
                    <span className="badge badge--success">已生成</span>
                  </header>
                  <div className="weekly-digest-preview__body">
                    <div className="weekly-digest-preview__title"><span>LOCAL PREVIEW</span><h3>{preview.title}</h3></div>
                    {preview.items.map((item, index) => (
                      <article key={item.event_id}>
                        <span>{String(index + 1).padStart(2, "0")}</span>
                        <div><header><SeverityBadge value={item.severity} /><StatusBadge value={item.status} /></header><strong>{item.summary}</strong><small>{item.source_name} · {item.target_name}</small></div>
                      </article>
                    ))}
                    <p>请在本页完成内容核对；离开后需要重新生成。</p>
                  </div>
                </section>
              ) : null}
            </aside>
          </div>
        </>
      ) : null}
    </div>
  );
}
