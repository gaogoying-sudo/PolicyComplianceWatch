import {
  ArrowLeft,
  ArrowUpRight,
  BookOpenCheck,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  CircleSlash2,
  ClipboardCheck,
  FileCheck2,
  FileSearch,
  FolderCheck,
  FolderKanban,
  History,
  Layers3,
  ListFilter,
  MessagesSquare,
  Search,
  Save,
  ShieldAlert,
  ShieldCheck,
  Workflow,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  api,
  type CertificationIntakeDetailResponse,
  type CertificationIntakeListResponse,
  type CertificationIntakeReviewBody,
  type CertificationIntakeReviewResponse,
} from "../../api/client";
import { EmptyState, ErrorState, LoadingState, PageHeader, statusLabel } from "../../components/ui";
import { useResource } from "../../hooks/useResource";

const PAGE_SIZE = 40;
const MAX_COMPARED_CANDIDATES = 3;
const CANDIDATE_ID_PATTERN = /^cwintake_[0-9a-f]{20}$/;

const categoryLabels: Record<string, string> = {
  certification: "认证综合",
  emc: "EMC",
  safety: "安规",
  factory_audit: "审厂 / 一致性",
  change: "变更 / 关键件",
  chemical: "化学合规",
};

const signalLabels: Record<string, string> = {
  high: "高信号",
  medium: "中信号",
  low: "低信号",
};

const documentCoverageLabels: Record<string, string> = {
  specific_documents: "有候选特异文档",
  message_only: "仅消息线索",
};

type Candidate = CertificationIntakeListResponse["items"][number];
type Coverage = CertificationIntakeListResponse["coverage"];
type ReviewStatus = Candidate["review_status"];

const selectionStatusLabels = {
  not_started: "未开始",
  draft: "草稿",
  ready_for_confirmation: "待人工确认",
  stale: "证据已变化",
  established: "已建立项目",
} satisfies Record<ReviewStatus, string>;

const availabilityLabels: Record<string, string> = {
  healthy: "资料可用",
  available: "资料可用",
  partial: "资料可能不完整",
  degraded: "部分资料受限",
  missing: "尚缺资料",
  unavailable: "暂时无法读取",
  critical: "资料需要先复核",
  warn: "资料有告警",
  ok: "资料健康",
  unknown: "资料状态待核对",
};

const fieldLabels: Record<string, string> = {
  product: "产品",
  product_model: "产品型号",
  product_models: "产品型号",
  target_market: "目标市场",
  target_markets: "目标市场",
  current_gate: "当前 Gate",
  project_owner: "项目责任人",
  technical_signoffs: "九个技术签字点",
  confirmed_evidence_scope: "已确认的证据范围",
  evidence_scope: "已核对的证据范围",
};

function normalizedComparisonIds(value: string | null) {
  const result: string[] = [];
  for (const candidateId of (value ?? "").split(",")) {
    if (
      CANDIDATE_ID_PATTERN.test(candidateId)
      && !result.includes(candidateId)
      && result.length < MAX_COMPARED_CANDIDATES
    ) {
      result.push(candidateId);
    }
  }
  return result;
}

function Page({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`page ${className}`.trim()}>{children}</div>;
}

function isReviewStatus(value: string): value is ReviewStatus {
  return Object.hasOwn(selectionStatusLabels, value);
}

function candidateDestination(candidate: Candidate) {
  if (candidate.project_id) {
    return `/compliance-watch/projects/${encodeURIComponent(candidate.project_id)}`;
  }
  const candidatePath = `/compliance-watch/certification-intake/${encodeURIComponent(candidate.candidate_id)}`;
  return candidate.candidate_available ? candidatePath : `${candidatePath}/review`;
}

function dateOnly(value?: string | null) {
  if (!value) return "未观察到";
  return /^\d{4}-\d{2}-\d{2}/.test(value) ? value.slice(0, 10) : value;
}

function observedAt(value?: string | null) {
  if (!value) return "时间未记录";
  return value.replace("T", " ").slice(0, 16);
}

function SignalBadge({ value }: { value: string }) {
  const tone = value === "high" ? "critical" : value === "medium" ? "warning" : "neutral";
  return <span className={`badge badge--${tone}`}>{signalLabels[value] ?? value}</span>;
}

function CategoryBadge({ value }: { value: string }) {
  return <span className="badge badge--neutral">{categoryLabels[value] ?? value}</span>;
}

function ReviewProgress({ candidate }: { candidate: Candidate }) {
  const tone = candidate.review_status === "established"
    ? "success"
    : candidate.review_status === "stale"
      ? "critical"
      : candidate.review_status === "not_started"
        ? "neutral"
        : "warning";
  const detail = candidate.review_status === "not_started"
    ? "尚无本地核对记录"
    : candidate.review_status === "established"
      ? "本地项目已建档"
      : `版本 ${candidate.review_version ?? "待核对"} · ${dateOnly(candidate.review_updated_at)}`;
  return (
    <span className="intake-review-progress">
      <span className={`badge badge--${tone}`}>
        {selectionStatusLabels[candidate.review_status] ?? candidate.review_status}
      </span>
      <span className="cell-subtitle">{detail}</span>
    </span>
  );
}

function commaList(value: string) {
  return value.split(/[，,\n]/).map((item) => item.trim()).filter(Boolean);
}

function IntakeBoundary({ coverage }: { coverage: Coverage }) {
  return (
    <div className="intake-boundary">
      <ShieldAlert size={19} />
      <div>
        <strong>候选工作簇不等于认证项目</strong>
        <span>{coverage.meaning || "群消息和文档只用于发现线索；产品、市场、Gate、责任与技术签字必须人工确认。"}</span>
      </div>
      <span className="badge badge--warning">自动晋升关闭</span>
    </div>
  );
}

function CandidateTitle({ candidate }: { candidate: Candidate }) {
  const detailPath = candidateDestination(candidate);
  const actionLabel = candidate.project_id
    ? "进入认证项目"
    : candidate.candidate_available
      ? "核对证据"
      : "回放核对记录";
  return (
    <div className="intake-candidate-title">
      <span><MessagesSquare size={17} /></span>
      <div>
        <Link className="intake-candidate-title__link" to={detailPath}>{candidate.title}</Link>
        <small>
          {candidate.candidate_available
            ? `候选证据 · ${candidate.sample_count} 条样本 · 特异文档 ${candidate.ready_specific_document_count}/${candidate.specific_document_count} 份可读`
            : "当前候选已从接管清单消失 · 仅回放已保存的核对记录"}
        </small>
        <span className="intake-candidate-title__mobile-meta">
          <CategoryBadge value={candidate.dominant_category} />
          <SignalBadge value={candidate.signal_strength} />
          <time dateTime={candidate.latest_hit ?? undefined}>{dateOnly(candidate.latest_hit)}</time>
          <ReviewProgress candidate={candidate} />
        </span>
        <Link
          className="intake-candidate-title__mobile-action"
          aria-label={`${actionLabel} ${candidate.title}`}
          to={detailPath}
        >
          {actionLabel} <ArrowUpRight size={14} />
        </Link>
      </div>
    </div>
  );
}

function CandidateComparison({
  candidateIds,
  onRemove,
  onClear,
}: {
  candidateIds: string[];
  onRemove: (candidateId: string) => void;
  onClear: () => void;
}) {
  const comparisonKey = candidateIds.join(",");
  const [details, setDetails] = useState<CertificationIntakeDetailResponse[]>([]);
  const [error, setError] = useState<Error | null>(null);
  const [loading, setLoading] = useState(true);
  const [unavailableIds, setUnavailableIds] = useState<string[]>([]);
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    let active = true;
    const ids = comparisonKey.split(",").filter(Boolean);
    setLoading(true);
    setError(null);
    setUnavailableIds([]);
    Promise.allSettled(ids.map((candidateId) => api.certificationIntakeCandidate(candidateId)))
      .then((results) => {
        if (!active) return;
        const items = results.flatMap((result) =>
          result.status === "fulfilled" ? [result.value] : []
        );
        const unavailable = results.flatMap((result, index) =>
          result.status === "rejected" ? [ids[index]] : []
        );
        setDetails(items);
        setUnavailableIds(unavailable);
        setError(
          items.length === 0 && unavailable.length > 0
            ? new Error("所选候选已无法从当前接管清单读取，请清空比较并从核对记录回放。")
            : null,
        );
        setLoading(false);
      })
      .catch((reason: unknown) => {
        if (!active) return;
        setDetails([]);
        setError(reason instanceof Error ? reason : new Error("候选比较读取失败"));
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [comparisonKey, reloadToken]);

  return (
    <section className="panel intake-compare-panel" aria-label="试点候选比较">
      <div className="panel__header intake-compare-panel__header">
        <div>
          <h2><Layers3 size={18} />试点候选比较</h2>
          <p>只比较候选证据覆盖与活跃度，不生成综合分、不自动推荐，也不改变任何业务状态。</p>
        </div>
        <div className="intake-compare-panel__actions">
          <span className="badge badge--neutral">已选 {candidateIds.length}/{MAX_COMPARED_CANDIDATES}</span>
          <button className="button button--ghost" type="button" onClick={onClear}>清空比较</button>
        </div>
      </div>
      {loading ? (
        <div className="intake-compare-status" role="status">正在读取所选候选的最小证据摘要…</div>
      ) : error ? (
        <div className="intake-compare-status intake-compare-status--error" role="alert">
          <span>{error.message}</span>
          <button className="button button--secondary" type="button" onClick={() => setReloadToken((value) => value + 1)}>重试</button>
        </div>
      ) : (
        <>
          {unavailableIds.length ? (
            <div className="intake-compare-status" role="status">
              {unavailableIds.length} 个所选候选已无法从当前清单读取；其余候选仍可比较，历史项请从核对记录回放。
            </div>
          ) : null}
          <div className={`intake-compare-grid intake-compare-grid--${details.length}`}>
          {details.map((detail, index) => {
            const candidate = detail.candidate;
            const activeCategories = Object.entries(candidate.category_counts)
              .filter(([, count]) => count > 0)
              .map(([category]) => category);
            return (
              <article className="intake-compare-card" key={candidate.candidate_id}>
                <header>
                  <span className="intake-compare-card__index">{index + 1}</span>
                  <div>
                    <strong>{candidate.title}</strong>
                    <span><CategoryBadge value={candidate.dominant_category} /><SignalBadge value={candidate.signal_strength} /></span>
                  </div>
                  <button
                    className="icon-button"
                    type="button"
                    aria-label={`移出比较 ${candidate.title}`}
                    onClick={() => onRemove(candidate.candidate_id)}
                  >
                    <X size={15} />
                  </button>
                </header>
                <dl>
                  <div><dt>累计命中</dt><dd>{candidate.hit_count}</dd></div>
                  <div><dt>近 30 天</dt><dd>{candidate.hit_count_30d}</dd></div>
                  <div><dt>最近线索</dt><dd>{dateOnly(candidate.latest_hit)}</dd></div>
                  <div><dt>可回放证据</dt><dd>{detail.samples.length} 条 / {detail.related_documents.length} 文档</dd></div>
                </dl>
                <div className="intake-compare-card__signals">
                  <span>方向覆盖</span>
                  <div>{activeCategories.map((category) => <CategoryBadge value={category} key={category} />)}</div>
                </div>
                <div className="intake-compare-card__terms">
                  <span>命中词</span>
                  <p>{candidate.matched_terms.slice(0, 6).join(" · ") || "未提供"}</p>
                </div>
                <div className={`intake-compare-card__documents${detail.related_documents.length ? "" : " intake-compare-card__documents--empty"}`}>
                  <span>候选特异文档</span>
                  {detail.related_documents.length ? (
                    <>
                      <ul>
                        {detail.related_documents.slice(0, 2).map((document, documentIndex) => (
                          <li key={`${document.title}-${documentIndex}`}>
                            <BookOpenCheck size={14} />
                            <div>
                              {document.source_url ? (
                                <a
                                  href={document.source_url}
                                  target="_blank"
                                  rel="noreferrer"
                                  aria-label={`打开候选文档 ${documentIndex + 1}/${detail.related_documents.length} ${document.title}`}
                                >
                                  {document.title}
                                </a>
                              ) : <strong>{document.title}</strong>}
                              <small>
                                {document.relation_basis === "candidate_title_overlap" ? "标题标识重叠" : "特异词重叠"}
                                {` · ${document.updated_at ? `更新于 ${dateOnly(document.updated_at)}` : "更新时间待核对"} · 资料 ${documentIndex + 1}/${detail.related_documents.length}`}
                              </small>
                            </div>
                          </li>
                        ))}
                      </ul>
                      {detail.related_documents.length > 2 ? <p>另有 {detail.related_documents.length - 2} 份，请进入详情逐份核对。</p> : null}
                    </>
                  ) : (
                    <p><FileSearch size={14} />未发现候选特异文档；这不表示原始资料不存在。</p>
                  )}
                </div>
                <div className="intake-compare-card__gate">
                  <CircleSlash2 size={15} />
                  <span>仍需人工核对产品、型号、市场、Gate、责任与九个技术签字点。</span>
                </div>
                <footer>
                  <Link className="button button--secondary" to={`/compliance-watch/certification-intake/${encodeURIComponent(candidate.candidate_id)}`}>查看证据</Link>
                  <Link className="button button--primary" to={`/compliance-watch/certification-intake/${encodeURIComponent(candidate.candidate_id)}/review`}><ClipboardCheck size={14} />准备试点草稿</Link>
                </footer>
              </article>
            );
          })}
          </div>
        </>
      )}
    </section>
  );
}

export function CertificationIntakePage() {
  const [params, setParams] = useSearchParams();
  const query = (params.get("q") ?? "").slice(0, 120);
  const category = params.get("category") ?? "";
  const signal = params.get("signal_strength") ?? "";
  const rawDocumentCoverage = params.get("document_coverage") ?? "";
  const documentCoverage = Object.hasOwn(documentCoverageLabels, rawDocumentCoverage) ? rawDocumentCoverage : "";
  const rawReviewStatus = params.get("review_status") ?? "";
  const reviewStatus = isReviewStatus(rawReviewStatus) ? rawReviewStatus : "";
  const pilotReviewScopeActive = signal === "high" && documentCoverage === "specific_documents";
  const rawOffset = Number.parseInt(params.get("offset") ?? "0", 10);
  const offset = Number.isFinite(rawOffset) && rawOffset > 0 ? rawOffset : 0;
  const comparedIds = normalizedComparisonIds(params.get("compare"));
  const comparedSet = new Set(comparedIds);
  const [draft, setDraft] = useState(query);
  useEffect(() => setDraft(query), [query]);

  const requestSearch = useMemo(() => {
    const next = new URLSearchParams();
    if (query) next.set("q", query);
    if (category) next.set("category", category);
    if (signal) next.set("signal_strength", signal);
    if (documentCoverage) next.set("document_coverage", documentCoverage);
    if (reviewStatus) next.set("review_status", reviewStatus);
    next.set("limit", String(PAGE_SIZE));
    next.set("offset", String(offset));
    return `?${next.toString()}`;
  }, [category, documentCoverage, offset, query, reviewStatus, signal]);
  const resource = useResource(() => api.certificationIntake(requestSearch), [requestSearch]);

  function updateParams(changes: Record<string, string>) {
    const next = new URLSearchParams(params);
    Object.entries(changes).forEach(([key, value]) => {
      if (value) next.set(key, value);
      else next.delete(key);
    });
    if (!("offset" in changes)) next.delete("offset");
    setParams(next);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    updateParams({ q: draft.trim().slice(0, 120) });
  }

  function setComparedIds(nextIds: string[]) {
    const next = new URLSearchParams(params);
    if (nextIds.length) next.set("compare", nextIds.join(","));
    else next.delete("compare");
    setParams(next);
  }

  function toggleComparison(candidateId: string, selected: boolean) {
    if (!CANDIDATE_ID_PATTERN.test(candidateId)) return;
    if (selected) {
      if (comparedSet.has(candidateId) || comparedIds.length >= MAX_COMPARED_CANDIDATES) return;
      setComparedIds([...comparedIds, candidateId]);
      return;
    }
    setComparedIds(comparedIds.filter((value) => value !== candidateId));
  }

  if (resource.loading) return <Page><LoadingState label="正在读取认证候选盘点…" /></Page>;
  if (resource.error || !resource.data) return <Page><ErrorState error={resource.error} onRetry={resource.refresh} /></Page>;

  const data = resource.data;
  const liveConnector = data.coverage.live_connector;
  const hasFormalProjects = data.summary.formal_projects > 0;
  const first = data.total ? offset + 1 : 0;
  const last = Math.min(offset + data.items.length, data.total);
  return (
    <Page className="page--wide intake-page">
      <PageHeader
        eyebrow="待整理线索"
        title="把群聊和文档整理成可确认的项目线索"
        description="先筛选可能相关的认证事项，对照原始消息和文档，再由人确认哪些应进入正式项目。"
      />
      <IntakeBoundary coverage={data.coverage} />

      <section className="intake-summary" aria-label="认证接管统计">
        <article><FolderKanban /><span>候选工作簇<strong>{data.summary.candidate_groups}</strong><small>尚未形成正式项目</small></span></article>
        <article className="intake-summary--attention"><ShieldAlert /><span>高信号工作簇<strong>{data.summary.high_signal_groups}</strong><small>优先人工归并</small></span></article>
        <article><MessagesSquare /><span>候选消息<strong>{data.summary.candidate_messages}</strong><small>{data.summary.recent_groups} 个簇近 30 天有线索</small></span></article>
        <article><FileCheck2 /><span>候选文档<strong>{data.summary.ready_documents}/{data.summary.document_candidates}</strong><small>正文可读 / 全部候选</small></span></article>
        <article className="intake-summary--gate">
          {hasFormalProjects ? <ShieldCheck /> : <CircleSlash2 />}
          <span>
            正式项目
            <strong>{data.summary.formal_projects}</strong>
            <small>{hasFormalProjects ? "已由人工确认建档" : "人工确认前保持 0"}</small>
          </span>
        </article>
      </section>

      <section className="intake-readiness" aria-label="试点准备状态">
        <span className={`intake-readiness__icon intake-readiness__icon--${data.coverage.upstream_health === "healthy" ? "healthy" : "blocked"}`}>
          {data.coverage.upstream_health === "healthy" ? <ShieldCheck /> : <ShieldAlert />}
        </span>
        <div>
          <strong>
            {hasFormalProjects
              ? `已建立 ${data.summary.formal_projects} 个正式项目，继续核对剩余候选`
              : "还需要选择并确认首个真实项目"}
          </strong>
          <p>
            线索资料：<b>{availabilityLabels[data.coverage.upstream_health] ?? statusLabel(data.coverage.upstream_health)}</b>（{observedAt(data.coverage.upstream_health_observed_at)}）；
            当前可读范围：<b>{availabilityLabels[liveConnector?.coverage_status ?? "missing"] ?? statusLabel(liveConnector?.coverage_status)}</b>
            （{observedAt(liveConnector?.checked_at)}）。资料不全时仍可人工核对已有线索，但不会自动建档。
          </p>
        </div>
        <dl>
          <div><dt>已登记资料入口</dt><dd>{data.source_registry.total}</dd></div>
          <div><dt>已核验资料入口</dt><dd>{data.source_registry.api_verified}</dd></div>
          <div><dt>历史整理记录</dt><dd>{data.source_registry.mapping_versions}</dd></div>
        </dl>
      </section>

      <section
        className={`intake-review-scope${pilotReviewScopeActive ? " intake-review-scope--active" : ""}`}
        aria-label="首批人工核对范围"
      >
        <span className="intake-review-scope__icon"><ListFilter /></span>
        <div>
          <strong>从 {data.summary.candidate_groups} 个候选中先缩小人工核对范围</strong>
          <p>固定条件：高信号 + 有候选特异文档。高信号只表示规则命中强度；这里不评分、不推荐，也不判断项目适用性。</p>
          <div className="intake-review-scope__criteria" aria-label="首批人工核对条件">
            <span className="badge badge--neutral">条件 1 · 高信号</span>
            <span className="badge badge--neutral">条件 2 · 有候选特异文档</span>
            {pilotReviewScopeActive ? <span className="badge badge--warning">当前范围 {data.total} 个</span> : null}
          </div>
        </div>
        <button
          className={`button ${pilotReviewScopeActive ? "button--secondary" : "button--primary"}`}
          type="button"
          aria-pressed={pilotReviewScopeActive}
          onClick={() => updateParams({
            signal_strength: pilotReviewScopeActive ? "" : "high",
            document_coverage: pilotReviewScopeActive ? "" : "specific_documents",
          })}
        >
          {pilotReviewScopeActive ? "撤销这组条件" : "查看首批人工核对范围"}
        </button>
      </section>

      {comparedIds.length > 0 ? (
        <CandidateComparison
          candidateIds={comparedIds}
          onRemove={(candidateId) => toggleComparison(candidateId, false)}
          onClear={() => setComparedIds([])}
        />
      ) : null}

      <form className="toolbar intake-toolbar" role="search" onSubmit={submit}>
        <label className="toolbar-search">
          <Search size={17} />
          <input
            aria-label="搜索认证候选工作簇"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            maxLength={120}
            placeholder="搜索群名或已命中关键词"
          />
          <button className="button button--secondary" type="submit">搜索</button>
        </label>
        <label className="intake-filter">
          <span>认证方向</span>
          <select aria-label="按认证方向筛选" value={category} onChange={(event) => updateParams({ category: event.target.value })}>
            <option value="">全部方向</option>
            {Object.entries(categoryLabels).map(([value, label]) => <option value={value} key={value}>{label}</option>)}
          </select>
        </label>
        <label className="intake-filter">
          <span>信号强度</span>
          <select aria-label="按信号强度筛选" value={signal} onChange={(event) => updateParams({ signal_strength: event.target.value })}>
            <option value="">全部强度</option>
            {Object.entries(signalLabels).map(([value, label]) => <option value={value} key={value}>{label}</option>)}
          </select>
        </label>
        <label className="intake-filter">
          <span>证据覆盖</span>
          <select aria-label="按证据覆盖筛选" value={documentCoverage} onChange={(event) => updateParams({ document_coverage: event.target.value })}>
            <option value="">全部候选</option>
            {Object.entries(documentCoverageLabels).map(([value, label]) => <option value={value} key={value}>{label}</option>)}
          </select>
        </label>
        <label className="intake-filter">
          <span>核对进度</span>
          <select aria-label="按核对进度筛选" value={reviewStatus} onChange={(event) => updateParams({ review_status: event.target.value })}>
            <option value="">全部进度</option>
            {Object.entries(selectionStatusLabels).map(([value, label]) => <option value={value} key={value}>{label}</option>)}
          </select>
        </label>
        <div className="toolbar__meta">{data.total ? `${first}-${last} / ${data.total}` : "0 个匹配工作簇"}</div>
      </form>

      <section className="panel intake-table-panel">
        <div className="panel__header">
          <div><h2>候选工作簇</h2><p>按信号强度和命中密度排序；勾选最多 3 个候选并排比较，再进入详情逐证据核对。</p></div>
          <span className="badge badge--neutral">比较 {comparedIds.length}/{MAX_COMPARED_CANDIDATES}</span>
        </div>
        {data.items.length ? (
          <div className="table-wrap">
            <table className="intake-table">
              <thead><tr><th>比较</th><th>候选工作簇</th><th>主方向 / 信号</th><th>证据覆盖</th><th>最近线索</th><th>核对进度</th><th aria-label="操作" /></tr></thead>
              <tbody>
                {data.items.map((candidate) => {
                  const selected = comparedSet.has(candidate.candidate_id);
                  const comparisonUnavailable = !candidate.candidate_available;
                  const selectionBlocked = comparisonUnavailable
                    || (!selected && comparedIds.length >= MAX_COMPARED_CANDIDATES);
                  const actionPath = candidateDestination(candidate);
                  const actionLabel = candidate.project_id
                    ? "进入认证项目"
                    : comparisonUnavailable
                      ? "回放核对记录"
                      : "审阅";
                  return (
                    <tr className={selected ? "intake-table__row--selected" : ""} key={candidate.candidate_id}>
                      <td>
                        <label className="intake-compare-checkbox">
                          <input
                            type="checkbox"
                            checked={selected}
                            disabled={selectionBlocked}
                            aria-label={comparisonUnavailable
                              ? `历史候选不可比较 ${candidate.title}`
                              : `加入比较 ${candidate.title}`}
                            onChange={(event) => toggleComparison(candidate.candidate_id, event.target.checked)}
                          />
                          <span aria-hidden="true" />
                        </label>
                      </td>
                      <td><CandidateTitle candidate={candidate} /></td>
                      <td><CategoryBadge value={candidate.dominant_category} /><span className="cell-subtitle"><SignalBadge value={candidate.signal_strength} /></span></td>
                      <td>
                        <strong>{candidate.hit_count} 条命中 · {candidate.sample_count} 条样本</strong>
                        <span className="cell-subtitle">候选特异文档 {candidate.ready_specific_document_count}/{candidate.specific_document_count} 份可读</span>
                      </td>
                      <td><strong>{dateOnly(candidate.latest_hit)}</strong><span className="cell-subtitle">{candidate.evidence_status === "candidate" ? "候选线索，待人工确认" : statusLabel(candidate.evidence_status)}</span></td>
                      <td><ReviewProgress candidate={candidate} /></td>
                      <td><Link className="row-action" aria-label={`${actionLabel} ${candidate.title}`} to={actionPath}><ArrowUpRight size={15} /></Link></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title="没有匹配的候选工作簇" body="调整关键词、方向、信号强度、证据覆盖或核对进度；空结果不表示当前没有认证事项。" />
        )}
        <footer className="intake-pagination">
          <button className="button button--secondary" type="button" disabled={offset === 0} onClick={() => updateParams({ offset: String(Math.max(0, offset - PAGE_SIZE)) })}><ChevronLeft size={15} />上一页</button>
          <span>资料更新于 {dateOnly(data.coverage.generated_at)} · 查看不会修改原始资料</span>
          <button className="button button--secondary" type="button" disabled={offset + data.items.length >= data.total} onClick={() => updateParams({ offset: String(offset + PAGE_SIZE) })}>下一页<ChevronRight size={15} /></button>
        </footer>
      </section>
    </Page>
  );
}

export function CertificationIntakeDetailPage() {
  const { candidateId = "" } = useParams();
  const resource = useResource(() => api.certificationIntakeCandidate(candidateId), [candidateId]);

  if (resource.loading) return <Page><LoadingState label="正在回放候选证据…" /></Page>;
  if (resource.error || !resource.data) return <Page><ErrorState error={resource.error} onRetry={resource.refresh} /></Page>;

  const data: CertificationIntakeDetailResponse = resource.data;
  const candidate = data.candidate;
  const knowledgeQuery = encodeURIComponent(candidate.title.slice(0, 120));
  return (
    <Page className="page--wide intake-page">
      <Link className="back-link" to="/compliance-watch/certification-intake"><ArrowLeft size={15} />返回认证接管台</Link>
      <PageHeader
        eyebrow={`${categoryLabels[candidate.dominant_category] ?? candidate.dominant_category} · ${signalLabels[candidate.signal_strength] ?? candidate.signal_strength}`}
        title={candidate.title}
        description="这是一个由本地消息命中形成的候选工作簇，不是正式认证项目。以下内容用于核对证据范围、选择试点和识别晋升缺口。"
        action={<><Link className="button button--secondary" to={`/compliance-watch/knowledge?q=${knowledgeQuery}`}>继续检索证据 <FileSearch size={15} /></Link><Link className="button button--primary" to={`/compliance-watch/certification-intake/${encodeURIComponent(candidate.candidate_id)}/review`}><ClipboardCheck size={15} />建立试点确认草稿</Link></>}
      />
      <IntakeBoundary coverage={data.coverage} />

      <section className="intake-detail-summary" aria-label="候选工作簇摘要">
        <article><MessagesSquare /><span>累计命中<strong>{candidate.hit_count}</strong><small>近 30 天 {candidate.hit_count_30d}</small></span></article>
        <article><History /><span>最近线索<strong>{dateOnly(candidate.latest_hit)}</strong><small>只表示消息命中时间</small></span></article>
        <article><Layers3 /><span>候选文档<strong>{data.related_documents.length}</strong><small>标题或特异词命中</small></span></article>
        <article className="intake-detail-summary--blocked"><CircleSlash2 /><span>晋升状态<strong>阻断</strong><small>缺正式字段与签字</small></span></article>
      </section>

      <div className="intake-detail-grid">
        <div>
          <section className="panel intake-evidence-panel">
            <div className="panel__header"><div><h2>最小消息证据</h2><p>摘录已限长并脱敏；技术结论、责任和完成状态必须回到原始来源确认。</p></div><span className="badge badge--warning">{data.samples.length} 条样本</span></div>
            {data.samples.length ? (
              <ol className="intake-evidence-list">
                {data.samples.map((sample, index) => (
                  <li key={`${sample.occurred_at ?? "unknown"}-${index}`}>
                    <span className="intake-evidence-list__rail">{index + 1}</span>
                    <article>
                      <header><time>{sample.occurred_at || "时间未同步"}</time><span className="badge badge--neutral">{statusLabel(sample.evidence_status)}</span></header>
                      <p>{sample.excerpt}</p>
                      <footer>
                        <div>{sample.categories.map((category) => <CategoryBadge value={category} key={category} />)}</div>
                        {sample.source_url ? <a className="route-link" href={sample.source_url} target="_blank" rel="noreferrer">打开原始消息<ArrowUpRight size={15} /></a> : <span>原始链接未同步</span>}
                      </footer>
                    </article>
                  </li>
                ))}
              </ol>
            ) : <EmptyState title="没有可展示的消息样本" body="该工作簇仍可按命中统计审阅，但不能据此形成项目结论。" />}
          </section>

          <section className="panel intake-documents-panel">
            <div className="panel__header"><div><h2>候选关联文档</h2><p>只保留分类相交且标题标识或非通用命中词重叠的资料；仍不证明文档属于该项目，需要回到原始资料核对产品、型号和市场。</p></div><BookOpenCheck size={18} /></div>
            {data.related_documents.length ? (
              <div className="intake-document-list">
                {data.related_documents.map((document, index) => (
                  <article key={`${document.title}-${index}`}>
                    <span><BookOpenCheck size={17} /></span>
                    <div>
                      <strong>{document.title}</strong>
                      <small>{dateOnly(document.updated_at)} · {statusLabel(document.body_status)} · {document.relation_basis === "candidate_title_overlap" ? "标题与当前线索相符" : "内容特征与当前线索相符"}</small>
                      <div>{document.categories.map((category) => <CategoryBadge value={category} key={category} />)}</div>
                    </div>
                    {document.source_url ? <a className="row-action" aria-label={`打开 ${document.title}`} href={document.source_url} target="_blank" rel="noreferrer"><ArrowUpRight size={15} /></a> : null}
                  </article>
                ))}
              </div>
            ) : <EmptyState title="没有候选特异关联文档" body="需要从原始资料或结构化入口补充证据；空结果不表示没有相关文档。" />}
          </section>
        </div>

        <aside className="intake-detail-side">
          <section className="panel intake-gate-panel">
            <div className="panel__header"><div><h2>晋升阻断条件</h2><p>全部解除后才能进入正式认证项目台账。</p></div><ShieldAlert size={18} /></div>
            <ul>
              {data.promotion_gate.reasons.map((reason) => (
                <li key={reason.code}><CircleSlash2 size={15} /><span><strong>{reason.label}</strong></span></li>
              ))}
            </ul>
          </section>

          <section className="panel intake-required-panel">
            <div className="panel__header"><div><h2>正式对象必填</h2><p>系统不会从聊天文本猜测这些字段。</p></div><Workflow size={18} /></div>
            <ul>{data.promotion_gate.required_fields.map((field) => <li key={field}><span />{fieldLabels[field] ?? field}</li>)}</ul>
          </section>

          <section className="panel intake-source-readiness">
            <div className="panel__header"><div><h2>资料入口情况</h2><p>以下是全部资料入口的当前情况，不代表已经属于本条项目线索。</p></div><Layers3 size={18} /></div>
            <dl>
              <div><dt>已登记资料入口</dt><dd>{data.source_registry.total}</dd></div>
              <div><dt>资料类型</dt><dd>{data.source_registry.archetypes}</dd></div>
              <div><dt>历史整理记录</dt><dd>{data.source_registry.mapping_versions}</dd></div>
              <div><dt>已核验资料入口</dt><dd>{data.source_registry.api_verified}</dd></div>
            </dl>
            <Link className="button button--secondary" to="/compliance-watch/system/structured-sources">查看资料入口 <ArrowUpRight size={15} /></Link>
          </section>

          <div className="intake-private-note">
            <ShieldCheck size={17} />
            <span><strong>敏感资料只在本机展示</strong>只显示核对所需的最小摘录和原始链接；不复制完整群聊，不会修改原始资料。</span>
          </div>
        </aside>
      </div>
    </Page>
  );
}

type ReviewDraft = {
  product: string;
  product_models: string;
  target_markets: string;
  current_gate: CertificationIntakeReviewBody["current_gate"];
  evidence_scope: string;
  project_owner: string;
  reviewer: string;
  reason: string;
};

const emptyReviewDraft: ReviewDraft = {
  product: "",
  product_models: "",
  target_markets: "",
  current_gate: "unassessed",
  evidence_scope: "",
  project_owner: "",
  reviewer: "",
  reason: "",
};

export function CertificationIntakeReviewPage() {
  const { candidateId = "" } = useParams();
  const navigate = useNavigate();
  const resource = useResource(() => api.certificationIntakeReview(candidateId), [candidateId]);
  const [draft, setDraft] = useState<ReviewDraft>(emptyReviewDraft);
  const [pending, setPending] = useState(false);
  const [mutationError, setMutationError] = useState<unknown>(null);
  const [savedVersion, setSavedVersion] = useState<number | null>(null);
  const [staleAcknowledged, setStaleAcknowledged] = useState(false);
  const [scopeConfirmed, setScopeConfirmed] = useState(false);
  const [technicalStateAcknowledged, setTechnicalStateAcknowledged] = useState(false);
  const [establishmentActor, setEstablishmentActor] = useState("");
  const [establishmentReason, setEstablishmentReason] = useState("");
  const [establishmentPending, setEstablishmentPending] = useState(false);
  const [establishmentError, setEstablishmentError] = useState<unknown>(null);
  const projectEstablished = resource.data?.boundary.formal_project_created === true;
  const candidateMissing = Boolean(resource.data?.selection_gate.promotion_blockers.some(
    (blocker) => blocker.code === "candidate_missing_from_current_intake",
  ));
  const staleReview = Boolean(
    resource.data?.selection_gate.status === "stale" && resource.data.review,
  );

  useEffect(() => {
    setDraft(emptyReviewDraft);
    setMutationError(null);
    setSavedVersion(null);
    setStaleAcknowledged(false);
    setScopeConfirmed(false);
    setTechnicalStateAcknowledged(false);
    setEstablishmentActor("");
    setEstablishmentReason("");
    setEstablishmentError(null);
  }, [candidateId]);

  useEffect(() => {
    if (!resource.data || resource.data.candidate.candidate_id !== candidateId) return;
    const review = resource.data?.review;
    setDraft(review ? {
      product: review.product,
      product_models: review.product_models.join(", "),
      target_markets: review.target_markets.join(", "),
      current_gate: review.current_gate,
      evidence_scope: review.evidence_scope,
      project_owner: review.project_owner,
      reviewer: review.reviewer,
      reason: "",
    } : emptyReviewDraft);
    setStaleAcknowledged(false);
    setScopeConfirmed(false);
    setTechnicalStateAcknowledged(false);
    setEstablishmentActor(review?.reviewer ?? "");
    setEstablishmentReason("");
    setEstablishmentError(null);
  }, [candidateId, resource.data]);

  function update<K extends keyof ReviewDraft>(key: K, value: ReviewDraft[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
  }

  async function save(status: CertificationIntakeReviewBody["status"]) {
    if (draft.reviewer.trim().length < 2 || draft.reason.trim().length < 4) {
      setMutationError(new Error("保存需要明确的审核人和至少 4 个字符的原因。"));
      return;
    }
    if (!resource.data) return;
    if (candidateMissing) {
      setMutationError(new Error("候选已从当前 intake 投影消失，历史仅可回放。"));
      return;
    }
    if (staleReview && !staleAcknowledged) {
      setMutationError(new Error("候选证据已变化，请先确认已重新核对原始证据。"));
      return;
    }
    setPending(true);
    setMutationError(null);
    setSavedVersion(null);
    try {
      const result = await api.saveCertificationIntakeReview(candidateId, {
        candidate_snapshot_hash: resource.data.candidate_snapshot_hash,
        status,
        product: draft.product,
        product_models: commaList(draft.product_models),
        target_markets: commaList(draft.target_markets),
        current_gate: draft.current_gate,
        evidence_scope: draft.evidence_scope,
        project_owner: draft.project_owner,
        reviewer: draft.reviewer,
        reason: draft.reason,
        expected_version: resource.data.review?.current_version ?? null,
        reviewed_previous_snapshot_hash: staleReview && staleAcknowledged
          ? resource.data.review?.candidate_snapshot_hash ?? null
          : null,
      });
      setSavedVersion(result.review?.current_version ?? null);
      resource.refresh();
    } catch (error) {
      setMutationError(error);
    } finally {
      setPending(false);
    }
  }

  async function establishProject() {
    const data = resource.data;
    if (!data?.review || !data.selection_gate.local_project_establishment_eligible) {
      setEstablishmentError(new Error("当前草稿尚未满足本机项目建档门。"));
      return;
    }
    if (!scopeConfirmed || !technicalStateAcknowledged) {
      setEstablishmentError(new Error("请完成项目范围和未评估技术状态两项显式确认。"));
      return;
    }
    if (establishmentActor.trim().length < 2 || establishmentReason.trim().length < 4) {
      setEstablishmentError(new Error("建档需要明确确认人和至少 4 个字符的原因。"));
      return;
    }
    setEstablishmentPending(true);
    setEstablishmentError(null);
    try {
      const result = await api.establishCertificationProject(candidateId, {
        candidate_snapshot_hash: data.candidate_snapshot_hash,
        expected_review_version: data.review.current_version,
        actor: establishmentActor,
        reason: establishmentReason,
        confirm_scope_and_sources: true,
        acknowledge_unassessed_technical_state: true,
      });
      navigate(`/compliance-watch/projects/${encodeURIComponent(result.project.project_id)}`);
    } catch (error) {
      setEstablishmentError(error);
    } finally {
      setEstablishmentPending(false);
    }
  }

  if (resource.loading) return <Page><LoadingState label="正在读取试点确认草稿…" /></Page>;
  if (resource.error || !resource.data) return <Page><Link className="back-link" to="/compliance-watch/certification-intake"><ArrowLeft size={15} />返回认证接管台</Link><ErrorState error={resource.error} onRetry={resource.refresh} /></Page>;

  const data: CertificationIntakeReviewResponse = resource.data;
  const backTarget = candidateMissing
    ? "/compliance-watch/certification-intake"
    : `/compliance-watch/certification-intake/${encodeURIComponent(candidateId)}`;
  const backLabel = candidateMissing ? "返回认证接管台" : "返回候选证据";
  const saveDisabled = pending || candidateMissing || projectEstablished || (staleReview && !staleAcknowledged);
  const readyDisabled = pending
    || candidateMissing
    || projectEstablished
    || (staleReview && !staleAcknowledged)
    || !draft.product.trim()
    || commaList(draft.product_models).length === 0
    || commaList(draft.target_markets).length === 0
    || draft.current_gate === "unassessed"
    || !draft.evidence_scope.trim()
    || draft.reviewer.trim().length < 2
    || draft.reason.trim().length < 4;

  return (
    <Page className="page--wide intake-page">
      <Link className="back-link" to={backTarget}><ArrowLeft size={15} />{backLabel}</Link>
      <PageHeader
        eyebrow="试点项目确认"
        title="试点确认草稿"
        description={candidateMissing
          ? `回看“${data.candidate.title}”上次保存的脱敏历史草稿。这条线索已不在当前资料范围中，本页不能编辑、保存或建档。`
          : projectEstablished
            ? `“${data.candidate.title}”已经建立认证项目。草稿和建档时资料保持只读，后续请从认证项目页继续。`
            : `为“${data.candidate.title}”填写已经人工核对的产品、型号、市场、当前阶段和资料范围。群聊不会自动推断这些信息；只有明确确认后才会建立项目。`}
      />

      <div className="intake-boundary intake-boundary--review">
        <ShieldCheck size={19} />
        <div><strong>{projectEstablished ? "项目已经建立" : "当前只是本地草稿，尚未建档"}</strong><span>{projectEstablished ? "已确认范围转为项目记录；各阶段与九个技术签字仍全部待评估。" : "每次保存都对应当时的候选资料并保留历史；不会改动原始资料或发送消息。"}</span></div>
        <span className={`badge badge--${projectEstablished ? "success" : "warning"}`}>{projectEstablished ? "已建档" : "需要人工确认"}</span>
      </div>

      <div className="intake-review-grid">
        <form className="form-panel" onSubmit={(event) => { event.preventDefault(); void save("draft"); }}>
          {candidateMissing ? <div className="intake-archived-notice"><History size={18} /><div><strong>这条线索已不在当前资料范围中</strong><span>以下内容是上次保存的脱敏历史记录，只能查看，不能编辑、保存或建档。</span></div></div> : null}
          <fieldset className="intake-review-fields" disabled={candidateMissing || projectEstablished}>
          <div className="form-section">
            <div className="form-section__title"><span>01</span><div><h2>试点范围</h2><p>只填写人工已经核对的范围；空白字段保持空白。</p></div></div>
            <label className="form-field"><span>产品 *</span><input maxLength={240} value={draft.product} onChange={(event) => update("product", event.target.value)} placeholder="已核对的产品或产品系列" /><small>候选群名不会自动成为产品名。</small></label>
            <div className="form-grid form-grid--two">
              <label className="form-field"><span>产品型号 *</span><input maxLength={1200} value={draft.product_models} onChange={(event) => update("product_models", event.target.value)} placeholder="多个型号用逗号分隔" /></label>
              <label className="form-field"><span>目标市场 *</span><input maxLength={1200} value={draft.target_markets} onChange={(event) => update("target_markets", event.target.value)} placeholder="例如：欧盟、中国" /></label>
            </div>
            {staleReview && !candidateMissing ? <label className="intake-stale-ack"><input type="checkbox" checked={staleAcknowledged} onChange={(event) => setStaleAcknowledged(event.target.checked)} /><span><strong>我已重新打开并核对候选资料</strong><small>确认后才能让草稿使用当前最新资料；旧版内容和本次原因仍会保留。</small></span></label> : null}
          </div>

          <div className="form-section">
            <div className="form-section__title"><span>02</span><div><h2>当前阶段与资料范围</h2><p>当前 Gate 只是人工报告的阶段，不代表该阶段或前序阶段已批准。</p></div></div>
            <div className="form-grid form-grid--two">
              <label className="form-field"><span>当前 Gate *</span><select value={draft.current_gate} onChange={(event) => update("current_gate", event.target.value as ReviewDraft["current_gate"])}><option value="unassessed">尚未评估</option>{["G0", "G1", "G2", "G3", "G4", "G5", "G6"].map((gate) => <option value={gate} key={gate}>{gate}</option>)}</select></label>
              <label className="form-field"><span>候选项目责任人</span><input maxLength={160} value={draft.project_owner} onChange={(event) => update("project_owner", event.target.value)} placeholder="仅填写已确认人员；可留空" /><small>填写后仍不等于技术签字。</small></label>
            </div>
            <label className="form-field"><span>已核对的证据范围 *</span><textarea maxLength={2000} value={draft.evidence_scope} onChange={(event) => update("evidence_scope", event.target.value)} placeholder="说明本轮核对了哪些原始消息、文档或结构化入口，以及哪些仍未覆盖。" /></label>
          </div>

          <div className="form-section">
            <div className="form-section__title"><span>03</span><div><h2>审核与变更原因</h2><p>审核人是本次草稿的操作者，不代表技术结论签字人。</p></div></div>
            <div className="form-grid form-grid--two">
              <label className="form-field"><span>审核人 *</span><input required minLength={2} maxLength={120} value={draft.reviewer} onChange={(event) => update("reviewer", event.target.value)} /></label>
              <label className="form-field"><span>保存原因 *</span><input required minLength={4} maxLength={1000} value={draft.reason} onChange={(event) => update("reason", event.target.value)} placeholder="说明本次核对或字段变更依据" /></label>
            </div>
          </div>
          </fieldset>

          {mutationError ? <ErrorState error={mutationError} /> : null}
          {savedVersion ? <div className="inline-receipt"><CheckCircle2 size={18} /><div><strong>草稿 v{savedVersion} 已保存</strong><span>本次使用的候选资料和修改历史已保存在本机；不会改动原始资料。</span></div></div> : null}
          <div className="form-actions form-actions--split">
            <span className="intake-review-action-note">“标记为待人工确认”只改变草稿准备状态，不代表已确认，也不创建正式项目。</span>
            <div>{projectEstablished && data.boundary.project_id ? <Link className="button button--primary" to={`/compliance-watch/projects/${encodeURIComponent(data.boundary.project_id)}`}><FolderCheck size={16} />进入认证项目</Link> : <><Link className="button button--ghost" to={backTarget}>{candidateMissing ? "返回认证接管台" : "取消"}</Link><button className="button button--secondary" type="submit" disabled={saveDisabled}><Save size={16} />{pending ? "正在保存…" : "保存草稿"}</button><button className="button button--primary" type="button" disabled={readyDisabled} onClick={() => void save("ready_for_confirmation")}><ClipboardCheck size={16} />标记为待人工确认</button></>}</div>
          </div>
        </form>

        <aside className="intake-review-side">
          <section className="panel intake-establish-panel">
            <div className="panel__header"><div><h2>建立认证项目</h2><p>只创建项目范围和后续工作入口；不会批准任何项目阶段或完成技术签字。</p></div><FolderCheck size={17} /></div>
            {projectEstablished && data.boundary.project_id ? (
              <div className="intake-establish-complete"><CheckCircle2 size={18} /><div><strong>项目已经建立</strong><span>草稿已冻结；后续从项目页面查看 G0–G6、九签字和开放风险。</span><Link className="button button--primary" to={`/compliance-watch/projects/${encodeURIComponent(data.boundary.project_id)}`}>进入认证项目</Link></div></div>
            ) : data.selection_gate.local_project_establishment_eligible ? (
              <div className="intake-establish-form">
                <label><input type="checkbox" checked={scopeConfirmed} onChange={(event) => setScopeConfirmed(event.target.checked)} /><span><strong>我已核对项目范围与来源证据</strong><small>产品、型号、市场、当前 Gate、证据范围和项目负责人均来自人工确认。</small></span></label>
                <label><input type="checkbox" checked={technicalStateAcknowledged} onChange={(event) => setTechnicalStateAcknowledged(event.target.checked)} /><span><strong>我确认技术状态仍未评估</strong><small>建档后 7 个 Gate 均待决定，9 个签字点均未分配，不构成放行。</small></span></label>
                <label className="form-field"><span>确认人 *</span><input minLength={2} maxLength={120} value={establishmentActor} onChange={(event) => setEstablishmentActor(event.target.value)} /></label>
                <label className="form-field"><span>建档原因 *</span><textarea maxLength={1000} value={establishmentReason} onChange={(event) => setEstablishmentReason(event.target.value)} placeholder="说明确认项目范围和建立本机控制记录的依据" /></label>
                {establishmentError ? <ErrorState error={establishmentError} /> : null}
                <button className="button button--primary" type="button" disabled={establishmentPending || !scopeConfirmed || !technicalStateAcknowledged || establishmentActor.trim().length < 2 || establishmentReason.trim().length < 4} onClick={() => void establishProject()}><FolderCheck size={16} />{establishmentPending ? "正在建档…" : "确认并建立本机项目"}</button>
              </div>
            ) : (
              <div className="intake-establish-blocked"><CircleSlash2 size={17} /><span><strong>当前尚不可建档</strong><small>先将草稿标记为待人工确认，并补齐项目负责人；候选快照变化时还需重新核对。</small></span></div>
            )}
          </section>

          <section className="panel intake-review-gate">
            <div className="panel__header"><div><h2>建档准备情况</h2><p>根据当前已填写的必要信息判断还缺什么。</p></div><span className={`badge badge--${data.selection_gate.ready_for_confirmation ? "success" : "warning"}`}>{candidateMissing ? "历史只读" : selectionStatusLabels[data.selection_gate.status] ?? statusLabel(data.selection_gate.status)}</span></div>
            {candidateMissing
              ? <p className="intake-review-ready intake-review-archived"><History size={16} />这条线索已不在当前资料范围中，不再评估是否可建档；当前内容只用于查看历史。</p>
              : data.selection_gate.missing_fields.length
                ? <ul>{data.selection_gate.missing_fields.map((field) => <li key={field}><CircleSlash2 size={14} />{fieldLabels[field] ?? field}</li>)}</ul>
                : <p className="intake-review-ready"><CheckCircle2 size={16} />最小试点范围字段已齐；项目责任和技术签字仍以下方阻断为准。</p>}
          </section>

          <section className="panel intake-review-gate">
            <div className="panel__header"><div><h2>正式晋升仍阻断</h2><p>草稿完成不会绕过这些门。</p></div><ShieldAlert size={17} /></div>
            <ul>{data.selection_gate.promotion_blockers.map((blocker) => <li key={blocker.code}><CircleSlash2 size={14} />{blocker.label}</li>)}</ul>
          </section>

          <section className="panel intake-review-history">
            <div className="panel__header"><div><h2>草稿保存历史</h2><p>{data.versions.length} 次本机保存记录</p></div><History size={17} /></div>
            {data.versions.length ? <div>{data.versions.map((version) => <article key={version.version_id}><header><strong>v{version.version_no} · {selectionStatusLabels[version.payload.status] ?? statusLabel(version.payload.status)}</strong><time>{dateOnly(version.created_at)}</time></header><p>{version.reason}</p><small>{version.changed_by} · {version.payload.current_gate} · {version.payload.product || "产品未填"}</small></article>)}</div> : <EmptyState title="尚无草稿历史" body="首次保存后，这里会显示修改时间、操作人和原因。" />}
          </section>
        </aside>
      </div>
    </Page>
  );
}
