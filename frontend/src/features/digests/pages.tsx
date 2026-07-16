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
  Hash,
  LockKeyhole,
  Plus,
  RefreshCw,
  ShieldCheck,
  X,
} from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  api,
  formatDate,
  type WeeklyDigestPreviewResponse,
} from "../../api/client";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  SeverityBadge,
  StatusBadge,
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

export function WeeklyDigestPage() {
  const [params, setParams] = useSearchParams();
  const week = mondayFor(params.get("week"));
  const selectedInUrl = useMemo(() => selectedFrom(params.get("selected")), [params]);
  const resource = useResource(
    () => api.weeklyDigest(`?week_start=${encodeURIComponent(week)}`),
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
        eyebrow="WEEKLY REGULATORY DIGEST"
        title="法规监控周摘要"
        description="从本周真实变化、通知审核和运行凭据中人工选择最多五项，生成绑定内容哈希的本地预览。"
        action={<Link className="button button--ghost" to="/compliance-watch/changes"><BellRing size={16} />查看全部变化</Link>}
      />

      <div className="weekly-digest-boundary" role="note">
        <LockKeyhole size={18} />
        <div>
          <strong>人工选取 · 不自动排名 · 不外发</strong>
          <span>误报、未研判与受控演练固定不可选；摘要预览不会改变事件、通知或项目状态。</span>
        </div>
        <span>上游写入 0 · 外部发送 0</span>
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
          <button className="button button--secondary" onClick={resource.refresh}><RefreshCw size={15} />刷新</button>
        </div>
      </section>

      {resource.loading ? <LoadingState label="正在聚合本周真实监控事实…" /> : null}
      {resource.error ? <ErrorState error={resource.error} onRetry={resource.refresh} /> : null}
      {!resource.loading && !resource.error && resource.data ? (
        <>
          <section className="weekly-digest-metrics" aria-label="周摘要聚合计数">
            <article><BellRing /><span><small>本周变化</small><strong>{summary?.change_events ?? 0}</strong><em>可选 {summary?.eligible_change_events ?? 0}</em></span></article>
            <article><CircleSlash2 /><span><small>证据排除</small><strong>{summary?.excluded_change_events ?? 0}</strong><em>演练 / 误报 / 未研判</em></span></article>
            <article><CheckCircle2 /><span><small>通知审核</small><strong>{summary?.notifications_approved ?? 0}/{summary?.notifications ?? 0}</strong><em>已批准 / 全部预览</em></span></article>
            <article><Activity /><span><small>本周运行</small><strong>{runs?.success ?? 0}/{runs?.total ?? 0}</strong><em>部分 {runs?.partial ?? 0} · 失败 {runs?.failed ?? 0}</em></span></article>
            <article><ShieldCheck /><span><small>运行边界</small><strong>{runs?.external_write_detected ?? 0}</strong><em>检测到外部写入</em></span></article>
            <article><FileText /><span><small>监控覆盖</small><strong>{monitoring?.active_targets ?? 0}</strong><em>{monitoring?.active_sources ?? 0} 个激活来源</em></span></article>
          </section>

          <div className="weekly-digest-layout">
            <section className="panel weekly-digest-pool">
              <header className="panel__header">
                <div>
                  <h2>本周变化证据池</h2>
                  <p>{statusLabels[resource.data.status]}。页面按检测时间回放，不生成影响分或推荐顺序。</p>
                </div>
                <StatusBadge value={resource.data.status} />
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
                          <span>通知 {item.notification_status ?? "尚未生成"}</span>
                          <small>审核记录 {item.notification_review_count}</small>
                        </div>
                        {item.eligibility_blockers.length ? (
                          <ul>{item.eligibility_blockers.map((blocker) => <li key={blocker.code}>{blocker.label}</li>)}</ul>
                        ) : null}
                        <footer>
                          <Link className="route-link" to={`/compliance-watch/changes/${encodeURIComponent(item.event_id)}`}>回放变化证据</Link>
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
                    <FileText size={15} />{previewPending ? "正在生成…" : "生成绑定哈希预览"}
                  </button>
                  <small>该动作只计算本次响应，不写数据库。</small>
                </footer>
              </section>

              {previewError ? <ErrorState error={previewError} /> : null}
              {preview ? (
                <section className="panel weekly-digest-preview" data-testid="weekly-digest-preview">
                  <header className="panel__header">
                    <div><h2>本地摘要预览</h2><p>共 {preview.selected_count} 项；当前没有发送或审批端点。</p></div>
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
                    <div className="weekly-digest-preview__hash">
                      <Hash size={15} />
                      <span><small>内容哈希</small><code>{preview.content_hash}</code></span>
                    </div>
                    <p>{preview.boundary_notice}</p>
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
