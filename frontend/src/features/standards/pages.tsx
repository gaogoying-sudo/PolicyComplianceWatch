import {
  ArrowLeft,
  ArrowUpRight,
  BookOpenCheck,
  CalendarDays,
  CheckCircle2,
  FileCheck2,
  FileText,
  Gavel,
  History,
  Library,
  Search,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import {
  api,
  type NormativeClauseDetailResponse,
  type NormativeDocumentDetailResponse,
} from "../../api/client";
import { EmptyState, ErrorState, LoadingState, PageHeader, StatusBadge } from "../../components/ui";
import { useResource } from "../../hooks/useResource";

const statusLabels: Record<string, string> = {
  active: "现行",
  original: "正式公报",
  current: "当前查阅版",
  superseded: "已替代",
  corroborated: "已佐证",
  confirmed: "已确认",
  candidate: "候选",
  unassessed: "未评估",
  documentation_only: "仅供查阅",
  authentic: "正式法律文本",
  draft: "解释草稿",
  reviewed: "已复核",
  needs_review: "待复核",
  regulation: "法规",
  standard: "标准",
  guidance: "指南",
  official_legal_text: "正式法律文本",
  official_consolidated_text: "官方合并查阅版",
  official_guidance: "官方指南",
};

function label(value: string) {
  return statusLabels[value] ?? value;
}

function dateOnly(value?: string | null) {
  if (!value) return "—";
  return /^\d{4}-\d{2}-\d{2}/.test(value) ? value.slice(0, 10) : value;
}

function Page({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`page ${className}`.trim()}>{children}</div>;
}

function BoundaryNotice({ compact = false }: { compact?: boolean }) {
  return (
    <div className={`normative-boundary ${compact ? "normative-boundary--compact" : ""}`}>
      <ShieldAlert size={18} />
      <div>
        <strong>先查法规，再判断产品是否适用</strong>
        <span>这里帮你找到官方版本、条款和来源；具体产品、型号和市场是否适用，仍要结合当前项目确认。</span>
      </div>
    </div>
  );
}

export function StandardsPage() {
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const [draft, setDraft] = useState(query);
  useEffect(() => setDraft(query), [query]);
  const requestSearch = useMemo(() => {
    const next = new URLSearchParams();
    if (query) next.set("q", query);
    const value = next.toString();
    return value ? `?${value}` : "";
  }, [query]);
  const resource = useResource(() => api.standards(requestSearch), [requestSearch]);

  function submit(event: FormEvent) {
    event.preventDefault();
    const next = new URLSearchParams();
    const value = draft.trim();
    if (value) next.set("q", value);
    setParams(next);
  }

  if (resource.loading) return <Page><LoadingState label="正在查找法规与标准…" /></Page>;
  if (resource.error || !resource.data) return <Page><ErrorState error={resource.error} onRetry={resource.refresh} /></Page>;

  const data = resource.data;
  return (
    <Page className="page--wide">
      <PageHeader
        eyebrow="法规检索"
        title="查法规、标准与版本"
        description="输入国家、市场、认证项目或标准号，先找到当前官方依据，再进入条款和版本对照。"
      />
      <BoundaryNotice compact />
      <div className="normative-summary" aria-label="标准条款库统计">
        <span><Library size={17} />已收录法规<strong>{data.total}</strong></span>
        <span><History size={17} />历史版本<strong>{data.items.reduce((sum, item) => sum + item.version_count, 0)}</strong></span>
        <span><Gavel size={17} />条款目录<strong>{data.items.reduce((sum, item) => sum + item.clause_count, 0)}</strong></span>
        <span><FileCheck2 size={17} />官方来源<strong>{data.items.reduce((sum, item) => sum + item.evidence_count, 0)}</strong></span>
      </div>
      <form className="toolbar normative-toolbar" role="search" onSubmit={submit}>
        <label className="toolbar-search">
          <Search size={17} />
          <input
            aria-label="搜索法规与标准"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            placeholder="输入国家/地区、认证项目、标准号或法规名称"
          />
          <button className="button button--secondary" type="submit">查法规</button>
        </label>
        <div className="toolbar__meta">{query ? `找到 ${data.total} 项相关法规` : `当前收录 ${data.total} 项法规`}</div>
      </form>

      {data.items.length ? (
        <div className="normative-document-list">
          {data.items.map((document) => (
            <article className="normative-document-card" key={document.document_id}>
              <div className="normative-document-card__mark"><BookOpenCheck size={22} /></div>
              <div className="normative-document-card__body">
                <div className="normative-document-card__title">
                  <span>{document.identifier}</span>
                  <StatusBadge value={document.lifecycle_status} />
                  <span className="badge badge--warning">适用性：{label(document.applicability_status)}</span>
                </div>
                <h2>{document.short_title || document.title}</h2>
                <p>{document.title}</p>
                <div className="normative-document-card__meta">
                  <span>{document.jurisdiction}</span>
                  <span>{document.issuing_body}</span>
                  <span>核验 {dateOnly(document.verified_at)}</span>
                </div>
              </div>
              <div className="normative-document-card__version">
                <small>当前版本</small>
                <strong>{document.current_version?.version_label ?? "未指定"}</strong>
                <span>{document.clause_count} 条款 · {document.interpretation_count} 份解释草稿</span>
              </div>
              {document.current_version ? (
                <Link className="button button--primary" to={`/compliance-watch/standards/${encodeURIComponent(document.document_id)}`}>
                  查看法规详情 <ArrowUpRight size={15} />
                </Link>
              ) : (
                <button className="button button--secondary" type="button" disabled>等待版本证据</button>
              )}
            </article>
          ))}
        </div>
      ) : (
        <EmptyState title="没有找到匹配的法规或标准" body="可换用国家、市场、认证名称、标准号或签发机构继续查找。" />
      )}
    </Page>
  );
}

type NormativeClause = NormativeDocumentDetailResponse["clauses"][number];

type ClauseComparisonRow = {
  key: string;
  left?: NormativeClause;
  right?: NormativeClause;
  status: "indexed_same" | "summary_changed" | "left_only" | "right_only";
};

function comparisonHref(documentId: string, fromId: string, toId: string) {
  const params = new URLSearchParams({ from: fromId, to: toId });
  return `/compliance-watch/standards/${encodeURIComponent(documentId)}/compare?${params.toString()}`;
}

function compareIndexedClauses(left: NormativeClause[], right: NormativeClause[]) {
  const leftByRef = new Map(left.map((clause) => [clause.clause_ref, clause]));
  const rightByRef = new Map(right.map((clause) => [clause.clause_ref, clause]));
  const refs = new Set([...leftByRef.keys(), ...rightByRef.keys()]);
  return [...refs]
    .map<ClauseComparisonRow>((key) => {
      const leftClause = leftByRef.get(key);
      const rightClause = rightByRef.get(key);
      let status: ClauseComparisonRow["status"];
      if (!leftClause) status = "right_only";
      else if (!rightClause) status = "left_only";
      else if (
        leftClause.title !== rightClause.title ||
        leftClause.source_summary !== rightClause.source_summary
      ) status = "summary_changed";
      else status = "indexed_same";
      return { key, left: leftClause, right: rightClause, status };
    })
    .sort((a, b) => {
      const aOrder = a.left?.sort_order ?? a.right?.sort_order ?? 0;
      const bOrder = b.left?.sort_order ?? b.right?.sort_order ?? 0;
      return aOrder - bOrder || a.key.localeCompare(b.key);
    });
}

function ComparisonClauseCell({
  clause,
  documentId,
  emptyLabel,
}: {
  clause?: NormativeClause;
  documentId: string;
  emptyLabel: string;
}) {
  if (!clause) {
    return <div className="normative-comparison-cell normative-comparison-cell--empty">{emptyLabel}</div>;
  }
  return (
    <Link
      className="normative-comparison-cell"
      to={`/compliance-watch/standards/${encodeURIComponent(documentId)}/clauses/${encodeURIComponent(clause.clause_id)}`}
    >
      <span><strong>{clause.clause_ref}</strong><StatusBadge value={clause.evidence_status} /></span>
      <h3>{clause.title}</h3>
      <p>{clause.source_summary}</p>
    </Link>
  );
}

function StandardComparisonWorkspace({
  documentId,
  fromId,
  toId,
  versions,
  setParams,
}: {
  documentId: string;
  fromId: string;
  toId: string;
  versions: NormativeDocumentDetailResponse["versions"];
  setParams: ReturnType<typeof useSearchParams>[1];
}) {
  const resource = useResource(
    () => Promise.all([api.standard(documentId, fromId), api.standard(documentId, toId)]),
    [documentId, fromId, toId],
  );

  if (resource.loading) return <LoadingState label="正在读取两个法规版本的证据索引…" />;
  if (resource.error || !resource.data) return <ErrorState error={resource.error} onRetry={resource.refresh} />;

  const [left, right] = resource.data;
  const rows = compareIndexedClauses(left.clauses, right.clauses);
  const matched = rows.filter((row) => row.left && row.right).length;
  const changed = rows.filter((row) => row.status === "summary_changed").length;
  const bothIndexed = left.clauses.length > 0 && right.clauses.length > 0;
  const statusLabel: Record<ClauseComparisonRow["status"], string> = {
    indexed_same: "两侧均有索引",
    summary_changed: "索引摘要不同",
    left_only: "仅左侧索引",
    right_only: "仅右侧索引",
  };

  function changeVersion(side: "from" | "to", value: string) {
    const next = new URLSearchParams({ from: fromId, to: toId });
    next.set(side, value);
    setParams(next);
  }

  return (
    <>
      <section className="normative-comparison-controls" aria-label="选择比较版本">
        <label>
          <span>基线版本</span>
          <select aria-label="基线版本" value={fromId} onChange={(event) => changeVersion("from", event.target.value)}>
            {versions.map((version) => (
              <option key={version.version_id} value={version.version_id} disabled={version.version_id === toId}>
                {version.version_label}
              </option>
            ))}
          </select>
          <small>{label(left.selected_version.legal_effect)} · {dateOnly(left.selected_version.effective_from)}</small>
        </label>
        <span className="normative-comparison-controls__arrow" aria-hidden="true">→</span>
        <label>
          <span>对照版本</span>
          <select aria-label="对照版本" value={toId} onChange={(event) => changeVersion("to", event.target.value)}>
            {versions.map((version) => (
              <option key={version.version_id} value={version.version_id} disabled={version.version_id === fromId}>
                {version.version_label}
              </option>
            ))}
          </select>
          <small>{label(right.selected_version.legal_effect)} · {dateOnly(right.selected_version.effective_from)}</small>
        </label>
        <div className={`normative-comparison-readiness ${bothIndexed ? "is-ready" : "is-partial"}`}>
          <strong>{bothIndexed ? "两侧已有条款索引" : "条款索引覆盖不足"}</strong>
          <span>{bothIndexed ? "可按条款编号对照本机最小摘要" : "不可判断法规新增/删除；只能回放当前已建索引"}</span>
        </div>
      </section>

      <div className="normative-comparison-summary" aria-label="版本索引比较统计">
        <span>基线索引<strong>{left.clauses.length}</strong></span>
        <span>对照索引<strong>{right.clauses.length}</strong></span>
        <span>相同条款编号<strong>{matched}</strong></span>
        <span>最小摘要不同<strong>{changed}</strong></span>
      </div>

      <section className="normative-comparison-evidence">
        <div>
          <span>基线版本事实</span>
          <strong>{left.selected_version.version_label}</strong>
          <p>{left.selected_version.amendment_summary}</p>
          <a href={left.selected_version.source_url} target="_blank" rel="noreferrer">查看官方版本来源 <ArrowUpRight size={14} /></a>
        </div>
        <div>
          <span>对照版本事实</span>
          <strong>{right.selected_version.version_label}</strong>
          <p>{right.selected_version.amendment_summary}</p>
          <a href={right.selected_version.source_url} target="_blank" rel="noreferrer">查看官方版本来源 <ArrowUpRight size={14} /></a>
        </div>
      </section>

      <section className="normative-comparison-panel">
        <header>
          <div>
            <h2>条款索引并排对照</h2>
            <p>严格按 `clause_ref` 对齐本机最小摘要；“仅一侧索引”表示数据覆盖差异，不表示法律文本新增或删除。</p>
          </div>
          <span className="badge badge--neutral">只读 · 外部写入 0</span>
        </header>
        {rows.length ? (
          <div className="normative-comparison-table" role="table" aria-label="条款索引并排对照">
            {rows.map((row) => (
              <div className={`normative-comparison-row normative-comparison-row--${row.status}`} role="row" key={row.key}>
                <ComparisonClauseCell
                  clause={row.left}
                  documentId={documentId}
                  emptyLabel="该版本的本机索引未包含此条款定位"
                />
                <span className="normative-comparison-row__status">{statusLabel[row.status]}</span>
                <ComparisonClauseCell
                  clause={row.right}
                  documentId={documentId}
                  emptyLabel="该版本的本机索引未包含此条款定位"
                />
              </div>
            ))}
          </div>
        ) : (
          <EmptyState title="两个版本都没有条款索引" body="版本和官方来源仍可回放；系统不会从标题或摘要推断条款变化。" />
        )}
      </section>
    </>
  );
}

export function StandardComparisonPage() {
  const { documentId = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const catalog = useResource(() => api.standard(documentId), [documentId]);

  if (catalog.loading) return <Page><LoadingState label="正在读取法规版本目录…" /></Page>;
  if (catalog.error || !catalog.data) return <Page><ErrorState error={catalog.error} onRetry={catalog.refresh} /></Page>;

  const { document, versions } = catalog.data;
  if (versions.length < 2) {
    return (
      <Page className="page--wide">
        <Link className="back-link" to={`/compliance-watch/standards/${encodeURIComponent(documentId)}`}><ArrowLeft size={15} />返回法规详情</Link>
        <PageHeader
          eyebrow={`${document.jurisdiction} · ${document.identifier}`}
          title="版本证据覆盖比较"
          description="至少需要两个已建档版本才能比较；系统不会用演示数据补齐。"
        />
        <EmptyState title="当前只有一个版本" body="先保留官方版本来源；待第二个真实版本建档后再开放并排对照。" />
      </Page>
    );
  }

  const validIds = new Set(versions.map((version) => version.version_id));
  const fallbackTo = versions.find((version) => version.version_id === document.current_version_id) ?? versions[0];
  const fallbackFrom = [...versions].reverse().find((version) => version.version_id !== fallbackTo.version_id) ?? versions[0];
  const requestedFrom = params.get("from") ?? "";
  const requestedTo = params.get("to") ?? "";
  const toId = validIds.has(requestedTo) ? requestedTo : fallbackTo.version_id;
  let fromId = validIds.has(requestedFrom) ? requestedFrom : fallbackFrom.version_id;
  if (fromId === toId) {
    fromId = versions.find((version) => version.version_id !== toId)?.version_id ?? fromId;
  }

  return (
    <Page className="page--wide">
      <Link className="back-link" to={`/compliance-watch/standards/${encodeURIComponent(documentId)}`}><ArrowLeft size={15} />返回 {document.identifier} 版本轨迹</Link>
      <PageHeader
        eyebrow={`${document.jurisdiction} · ${document.document_type.toUpperCase()} · SLICE 6B`}
        title="版本证据覆盖比较"
        description={`${document.short_title || document.title}：对照真实版本元数据与本机条款索引覆盖，不生成法规变化或产品影响结论。`}
        action={<a className="button button--secondary" href={document.official_url} target="_blank" rel="noreferrer">官方法规页 <ArrowUpRight size={15} /></a>}
      />
      <BoundaryNotice compact />
      <StandardComparisonWorkspace
        documentId={documentId}
        fromId={fromId}
        toId={toId}
        versions={versions}
        setParams={setParams}
      />
    </Page>
  );
}

export function StandardDetailPage() {
  const { documentId = "" } = useParams();
  const [params] = useSearchParams();
  const versionId = params.get("version") ?? "";
  const resource = useResource(() => api.standard(documentId, versionId), [documentId, versionId]);

  if (resource.loading) return <Page><LoadingState label="正在读取法规版本与条款…" /></Page>;
  if (resource.error || !resource.data) return <Page><ErrorState error={resource.error} onRetry={resource.refresh} /></Page>;

  const { document, selected_version: selectedVersion, versions, clauses, evidence } = resource.data;
  return (
    <Page className="page--wide">
      <Link className="back-link" to="/compliance-watch/standards"><ArrowLeft size={15} />返回标准条款库</Link>
      <PageHeader
        eyebrow={`${document.jurisdiction} · ${document.document_type.toUpperCase()} · ${document.identifier}`}
        title={document.short_title || document.title}
        description={document.summary}
        action={
          <>
            {versions.length >= 2 ? (
              <Link
                className="button button--primary"
                to={comparisonHref(
                  document.document_id,
                  [...versions].reverse().find((version) => version.version_id !== document.current_version_id)?.version_id ?? versions[0].version_id,
                  document.current_version_id ?? selectedVersion.version_id,
                )}
              >
                比较版本 <History size={15} />
              </Link>
            ) : null}
            <a className="button button--secondary" href={document.official_url} target="_blank" rel="noreferrer">
              官方法规页 <ArrowUpRight size={15} />
            </a>
          </>
        }
      />
      <BoundaryNotice compact />

      <div className="normative-workspace">
        <aside className="normative-version-rail" aria-label="法规版本">
          <header><History size={17} /><span>版本轨迹</span></header>
          <div>
            {versions.map((version) => {
              const selected = version.version_id === selectedVersion.version_id;
              return (
                <Link
                  key={version.version_id}
                  className={`normative-version ${selected ? "normative-version--selected" : ""}`}
                  to={`?version=${encodeURIComponent(version.version_id)}`}
                  aria-current={selected ? "page" : undefined}
                >
                  <span><strong>{version.version_label}</strong><StatusBadge value={version.status} /></span>
                  <small>{label(version.legal_effect)}</small>
                  <small>{dateOnly(version.effective_from)} · {version.clause_count} 条款</small>
                </Link>
              );
            })}
          </div>
        </aside>

        <section className="normative-clause-panel">
          <header className="normative-clause-panel__header">
            <div>
              <span>{label(selectedVersion.status)} · {label(selectedVersion.legal_effect)}</span>
              <h2>{selectedVersion.version_label}</h2>
              <p>{selectedVersion.amendment_summary}</p>
            </div>
            <dl>
              <div><dt>生效/查阅日期</dt><dd>{dateOnly(selectedVersion.effective_from)}</dd></div>
              <div><dt>条款</dt><dd>{selectedVersion.clause_count}</dd></div>
              <div><dt>解释</dt><dd>{selectedVersion.interpretation_count}</dd></div>
            </dl>
          </header>
          {clauses.length ? (
            <div className="normative-clause-list">
              {clauses.map((clause) => (
                <Link
                  className="normative-clause-row"
                  key={clause.clause_id}
                  to={`/compliance-watch/standards/${encodeURIComponent(document.document_id)}/clauses/${encodeURIComponent(clause.clause_id)}`}
                >
                  <span className="normative-clause-row__ref">{clause.clause_ref}</span>
                  <span className="normative-clause-row__body">
                    <strong>{clause.title}</strong>
                    <small>{clause.source_summary}</small>
                  </span>
                  <span className="normative-clause-row__state">
                    <StatusBadge value={clause.evidence_status} />
                    <small>{clause.interpretation ? label(clause.interpretation.review_status) : "尚无解释"}</small>
                  </span>
                  <ArrowUpRight size={16} />
                </Link>
              ))}
            </div>
          ) : (
            <EmptyState
              title="此版本尚未建立条款索引"
              body="版本记录和官方链接已经保留；没有证据支撑的条款不会从其他版本复制过来。"
              action={<a className="button button--secondary" href={selectedVersion.source_url} target="_blank" rel="noreferrer">查看版本来源</a>}
            />
          )}
        </section>

        <aside className="normative-evidence-panel">
          <section>
            <header><FileCheck2 size={17} /><span>证据来源</span></header>
            <div className="normative-evidence-list">
              {evidence.map((item) => (
                <a href={item.source_url} target="_blank" rel="noreferrer" key={item.evidence_id}>
                  <FileText size={17} />
                  <span><strong>{item.title}</strong><small>{item.publisher} · {label(item.source_type)}</small></span>
                  <ArrowUpRight size={14} />
                </a>
              ))}
            </div>
          </section>
          <section className="normative-review-gate">
            <header><ShieldAlert size={17} /><span>专业复核门</span></header>
            <dl>
              <div><dt>法规证据</dt><dd>{label(document.evidence_status)}</dd></div>
              <div><dt>产品适用性</dt><dd className="text-warning">{label(document.applicability_status)}</dd></div>
              <div><dt>技术责任人复核</dt><dd>{document.requires_professional_review ? "必需" : "非必需"}</dd></div>
            </dl>
          </section>
        </aside>
      </div>
    </Page>
  );
}

function InterpretationBlock({
  title,
  items,
  kind,
  icon,
}: {
  title: string;
  items: string[];
  kind: string;
  icon: ReactNode;
}) {
  return (
    <section className={`clause-interpretation clause-interpretation--${kind}`}>
      <header>{icon}<h3>{title}</h3></header>
      {items.length ? <ul>{items.map((item) => <li key={item}>{item}</li>)}</ul> : <p>尚未记录。</p>}
    </section>
  );
}

function ClauseEvidence({ evidence }: { evidence: NormativeClauseDetailResponse["evidence"] }) {
  return (
    <div className="clause-source-list">
      {evidence.map((item) => (
        <a href={item.source_url} target="_blank" rel="noreferrer" key={item.evidence_id}>
          <FileText size={16} />
          <span><strong>{item.title}</strong><small>{item.publisher} · {label(item.source_type)}</small></span>
          <ArrowUpRight size={14} />
        </a>
      ))}
    </div>
  );
}

export function ClauseDetailPage() {
  const { documentId = "", clauseId = "" } = useParams();
  const resource = useResource(() => api.clause(clauseId), [clauseId]);

  if (resource.loading) return <Page><LoadingState label="正在读取条款与解释证据…" /></Page>;
  if (resource.error || !resource.data) return <Page><ErrorState error={resource.error} onRetry={resource.refresh} /></Page>;
  if (resource.data.document.document_id !== documentId) {
    return <Page><ErrorState error={new Error("条款不属于当前法规对象，请从正确的版本条款列表进入。")} /></Page>;
  }

  const { document, version, clause, interpretations, evidence } = resource.data;
  const interpretation = interpretations[0];
  return (
    <Page className="page--wide">
      <Link
        className="back-link"
        to={`/compliance-watch/standards/${encodeURIComponent(document.document_id)}?version=${encodeURIComponent(version.version_id)}`}
      >
        <ArrowLeft size={15} />返回 {document.identifier} 条款列表
      </Link>
      <PageHeader
        eyebrow={`${document.identifier} · ${version.version_label} · ${clause.clause_type.toUpperCase()}`}
        title={`${clause.clause_ref} ${clause.title}`}
        description="官方条款定位、最小释义与待复核工程解释分层展示；解释草稿不改变法规事实或项目 Gate。"
        action={<a className="button button--secondary" href={clause.source_url} target="_blank" rel="noreferrer">查看官方原文 <ArrowUpRight size={15} /></a>}
      />
      <BoundaryNotice compact />

      <div className="clause-detail-layout">
        <div>
          <section className="panel clause-source-summary">
            <div className="panel__header">
              <div><h2>来源条款摘要</h2><p>受版权与最小证据原则约束，这里保留可复核的释义，不复制完整法规正文。</p></div>
              <div className="change-heading__badges"><StatusBadge value={clause.evidence_status} /><StatusBadge value={clause.interpretation_status} /></div>
            </div>
            <p>{clause.source_summary}</p>
          </section>

          {interpretation ? (
            <section className="panel clause-interpretation-panel">
              <div className="panel__header">
                <div><h2>工程解释草稿</h2><p>v{interpretation.version_no} · {interpretation.authored_by} · {dateOnly(interpretation.created_at)}</p></div>
                <span className="badge badge--warning">{label(interpretation.review_status)}</span>
              </div>
              <div className="clause-executive-summary">
                <Sparkles size={19} />
                <div><strong>执行摘要</strong><p>{interpretation.summary}</p></div>
              </div>
              <div className="clause-interpretation-grid">
                <InterpretationBlock title="来源事实" items={interpretation.facts ?? []} kind="fact" icon={<CheckCircle2 size={17} />} />
                <InterpretationBlock title="工程判断" items={interpretation.judgments ?? []} kind="judgment" icon={<Gavel size={17} />} />
                <InterpretationBlock title="不确定项" items={interpretation.uncertainties ?? []} kind="uncertainty" icon={<ShieldAlert size={17} />} />
                <InterpretationBlock title="待补证据" items={interpretation.evidence_requirements ?? []} kind="evidence" icon={<FileCheck2 size={17} />} />
              </div>
            </section>
          ) : (
            <EmptyState title="尚无解释草稿" body="系统不会从其他条款或静态设计数据推断本条要求。" />
          )}
        </div>

        <aside className="clause-detail-side">
          <section className="panel">
            <div className="panel__header"><div><h2>条款元数据</h2><p>版本、状态和证据边界</p></div></div>
            <dl className="field-grid field-grid--single">
              <div className="field"><dt>法规对象</dt><dd>{document.identifier}</dd></div>
              <div className="field"><dt>版本</dt><dd>{version.version_label}</dd></div>
              <div className="field"><dt>版本法律效力</dt><dd>{label(version.legal_effect)}</dd></div>
              <div className="field"><dt>产品适用性</dt><dd className="text-warning">{label(document.applicability_status)}</dd></div>
              <div className="field"><dt>专业复核</dt><dd>{document.requires_professional_review ? "必需" : "非必需"}</dd></div>
            </dl>
          </section>
          <section className="panel">
            <div className="panel__header"><div><h2>官方证据引用</h2><p>{evidence.length} 个可回溯入口</p></div></div>
            <ClauseEvidence evidence={evidence} />
          </section>
          <div className="normative-readonly-receipt"><CalendarDays size={17} /><span><strong>只读产品切片</strong>核验日期 {dateOnly(document.verified_at)} · 外部写入 0</span></div>
        </aside>
      </div>
    </Page>
  );
}
