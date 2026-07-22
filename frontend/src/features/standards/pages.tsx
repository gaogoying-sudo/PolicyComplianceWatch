import {
  ArrowLeft,
  ArrowUpRight,
  BookOpenCheck,
  CalendarDays,
  CheckCircle2,
  CircleAlert,
  FileCheck2,
  FileText,
  Gavel,
  History,
  Languages,
  Link2,
  ListChecks,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { type ReactNode } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api, type NormativeDocumentDetailResponse } from "../../api/client";
import { EmptyState, ErrorState, LoadingState, PageHeader, StatusBadge, statusLabel } from "../../components/ui";
import { useResource } from "../../hooks/useResource";
import { RegulationSearchPage } from "./regulation-search";

const statusLabels: Record<string, string> = {
  unassessed: "未评估",
  authentic: "正式法律文本",
  draft: "解释草稿",
  regulation: "法规",
  standard: "标准",
  guidance: "认证规则 / 官方公告",
  official_legal_text: "正式法律文本",
  official_consolidated_text: "官方合并查阅版",
  official_guidance: "官方机构来源",
};

const gapLabels: Record<string, string> = {
  selected_version_official_evidence_missing: "本版本尚缺独立官方来源",
  selected_version_clause_index_missing: "本版本尚无可查条款索引",
  product_applicability_unassessed: "尚未结合具体产品判断适用性",
  selected_version_not_effective_as_of_date: "所选版本在检查日期尚未实施",
  selected_version_is_documentation_only: "所选版本仅供查阅，不是正式法律文本",
  clause_specific_official_evidence_missing: "该条款尚无独立来源定位",
};

function label(value: string) {
  return statusLabels[value] ?? statusLabel(value);
}

function dateOnly(value?: string | null) {
  if (!value) return "—";
  return /^\d{4}-\d{2}-\d{2}/.test(value) ? value.slice(0, 10) : value;
}

function officialPageLabel(documentType: string) {
  if (documentType === "regulation") return "官方法规原文";
  if (documentType === "standard") return "官方标准信息";
  return "官方规则或公告";
}

function friendlyStandardsError() {
  return new Error("法规资料暂时无法读取。请确认本地服务正在运行后重试；页面不会展示内部错误明细。");
}

function appendAsOf(path: string, asOf: string) {
  if (!asOf) return path;
  const separator = path.includes("?") ? "&" : "?";
  return `${path}${separator}as_of=${encodeURIComponent(asOf)}`;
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

function OriginalAssetsPanel({
  assets,
  availableInOtherVersion = false,
}: {
  assets: NonNullable<NormativeDocumentDetailResponse["original_assets"]>;
  availableInOtherVersion?: boolean;
}) {
  return (
    <section className="panel normative-originals-panel" aria-label="系统内法规原文">
      <div className="panel__header">
        <div>
          <h2>系统内原文</h2>
          <p>优先阅读本机受控副本，同时保留官方来源用于复核版本与更新。</p>
        </div>
        <span className={`badge ${assets.some((asset) => asset.availability_status === "available") ? "badge--success" : "badge--warning"}`}>
          {assets.some((asset) => asset.availability_status === "available") ? "本机可读" : "尚缺可读副本"}
        </span>
      </div>
      <div className="normative-originals-list">
        {assets.length ? assets.map((asset) => {
          const available = asset.availability_status === "available" && asset.content_url;
          const statusText = available
            ? `已缓存 · ${asset.byte_size ? `${Math.max(1, Math.round(asset.byte_size / 1024))} KB` : "已通过完整性核验"}`
            : asset.availability_status === "license_required"
              ? "需要关联公司已授权副本；系统不会绕过标准版权"
              : asset.availability_status === "source_review_required"
                ? "官方平台可预览或下载，稳定下载方式与使用条件尚待核验"
                : asset.availability_status === "failed"
                  ? "最近一次本机同步失败，可通过固定刷新入口重试"
                  : "公开原文已登记，等待本机同步";
          return (
            <article className="normative-original-card" key={asset.asset_id}>
              <div className="normative-original-card__icon"><FileText size={19} /></div>
              <div>
                <strong>{asset.title}</strong>
                <span>{statusText}</span>
                <small>{asset.rights_note}</small>
              </div>
              <div className="normative-original-card__actions">
                {available ? (
                  <a className="button button--primary" href={asset.content_url ?? undefined} target="_blank" rel="noreferrer">
                    系统内阅读原文 <BookOpenCheck size={15} />
                  </a>
                ) : null}
                <a className="button button--ghost" href={asset.source_url} target="_blank" rel="noreferrer">
                  核对官方来源 <ArrowUpRight size={14} />
                </a>
              </div>
            </article>
          );
        }) : (
          <div className="normative-originals-empty">
            <CircleAlert size={18} />
            <span>{availableInOtherVersion
              ? "当前所选版本暂无可读原文；版本轨迹中标有“系统内原文”的版本可直接阅读。"
              : "此版本还没有登记可读原文资产，不能把条款摘要当作完整原文。"}</span>
          </div>
        )}
      </div>
    </section>
  );
}

export function StandardsPage() {
  return <RegulationSearchPage />;
}

type NormativeClause = NormativeDocumentDetailResponse["clauses"][number];
type NormativeVersion = NormativeDocumentDetailResponse["versions"][number];

type ClauseComparisonRow = {
  key: string;
  left?: NormativeClause;
  right?: NormativeClause;
  status: "indexed_same" | "summary_changed" | "left_only" | "right_only";
};

function comparisonHref(documentId: string, fromId: string, toId: string, asOf = "") {
  const params = new URLSearchParams({ from: fromId, to: toId });
  if (asOf) params.set("as_of", asOf);
  return `/compliance-watch/standards/${encodeURIComponent(documentId)}/compare?${params.toString()}`;
}

function versionRoleLabel(status: string) {
  if (status === "original") return "原始发布版";
  if (status === "current") return "当前收录版";
  return label(status);
}

function defaultVersionComparison(
  versions: NormativeVersion[],
  currentVersionId?: string | null,
) {
  const resolvedCurrent = versions.find((version) => version.temporal_status === "current")
    ?? versions.find((version) => version.version_id === currentVersionId)
    ?? versions[0];
  if (!resolvedCurrent) throw new Error("至少需要一个法规版本才能生成比较链接");
  const upcoming = versions
    .filter(
      (version) => version.temporal_status === "upcoming" && version.version_id !== resolvedCurrent.version_id,
    )
    .sort((left, right) => (left.effective_from ?? "").localeCompare(right.effective_from ?? ""))[0];
  if (resolvedCurrent.temporal_status === "current" && upcoming) {
    return { fromId: resolvedCurrent.version_id, toId: upcoming.version_id };
  }
  const historical = versions
    .filter(
      (version) => version.temporal_status === "historical" && version.version_id !== resolvedCurrent.version_id,
    )
    .sort((left, right) => (right.effective_from ?? "").localeCompare(left.effective_from ?? ""))[0];
  const other = historical ?? upcoming
    ?? versions.find((version) => version.version_id !== resolvedCurrent.version_id)
    ?? resolvedCurrent;
  return { fromId: other.version_id, toId: resolvedCurrent.version_id };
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
  asOf,
  emptyLabel,
}: {
  clause?: NormativeClause;
  documentId: string;
  asOf: string;
  emptyLabel: string;
}) {
  if (!clause) {
    return <div className="normative-comparison-cell normative-comparison-cell--empty">{emptyLabel}</div>;
  }
  return (
    <Link
      className="normative-comparison-cell"
      to={`/compliance-watch/standards/${encodeURIComponent(documentId)}/clauses/${encodeURIComponent(clause.clause_id)}?as_of=${encodeURIComponent(asOf)}`}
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
  asOf,
  versions,
  setParams,
}: {
  documentId: string;
  fromId: string;
  toId: string;
  asOf: string;
  versions: NormativeDocumentDetailResponse["versions"];
  setParams: ReturnType<typeof useSearchParams>[1];
}) {
  const resource = useResource(
    () => Promise.all([api.standard(documentId, fromId, asOf), api.standard(documentId, toId, asOf)]),
    [asOf, documentId, fromId, toId],
  );

  if (resource.loading) return <LoadingState label="正在读取两个法规版本…" />;
  if (resource.error || !resource.data) return <ErrorState error={friendlyStandardsError()} onRetry={resource.refresh} />;

  const [left, right] = resource.data;
  const rows = compareIndexedClauses(left.clauses, right.clauses);
  const matched = rows.filter((row) => row.left && row.right).length;
  const changed = rows.filter((row) => row.status === "summary_changed").length;
  const bothIndexed = left.clauses.length > 0 && right.clauses.length > 0;
  const statusLabel: Record<ClauseComparisonRow["status"], string> = {
    indexed_same: "两个版本都有该条款",
    summary_changed: "当前摘要不同",
    left_only: "仅基线版本可查",
    right_only: "仅对照版本可查",
  };

  function changeVersion(side: "from" | "to", value: string) {
    const next = new URLSearchParams({ from: fromId, to: toId });
    next.set(side, value);
    if (asOf) next.set("as_of", asOf);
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
          <strong>{bothIndexed ? "两个版本都有可对照条款" : "可对照的条款不足"}</strong>
          <span>{bothIndexed ? "可按条款编号对照当前摘要" : "资料不足，不能判断法规条款的新增或删除"}</span>
        </div>
      </section>

      <div className="normative-comparison-summary" aria-label="法规版本条款对照统计">
        <span>基线版本条款<strong>{left.clauses.length}</strong></span>
        <span>对照版本条款<strong>{right.clauses.length}</strong></span>
        <span>相同条款编号<strong>{matched}</strong></span>
        <span>当前摘要不同<strong>{changed}</strong></span>
      </div>

      <section className="normative-comparison-evidence">
        <div>
          <span>基线版本事实</span>
          <strong>{left.selected_version.version_label}</strong>
          <p>{left.selected_version.amendment_summary}</p>
          <a href={left.selected_version.source_url} target="_blank" rel="noreferrer">打开该版本官方来源 <ArrowUpRight size={14} /></a>
        </div>
        <div>
          <span>对照版本事实</span>
          <strong>{right.selected_version.version_label}</strong>
          <p>{right.selected_version.amendment_summary}</p>
          <a href={right.selected_version.source_url} target="_blank" rel="noreferrer">打开该版本官方来源 <ArrowUpRight size={14} /></a>
        </div>
      </section>

      <section className="normative-comparison-panel">
        <header>
          <div>
            <h2>已整理条款摘要并排对照</h2>
            <p>只按条款编号对照本机已整理的最小摘要；一侧缺少资料时，不会把资料缺口说成法律文本新增或删除。</p>
          </div>
          <span className="badge badge--neutral">仅供查阅 · 不会修改来源</span>
        </header>
        {rows.length ? (
          <div className="normative-comparison-table" role="table" aria-label="已整理条款摘要并排对照">
            {rows.map((row) => (
              <div className={`normative-comparison-row normative-comparison-row--${row.status}`} role="row" key={row.key}>
                <ComparisonClauseCell
                  clause={row.left}
                  documentId={documentId}
                  asOf={asOf}
                  emptyLabel="当前资料中尚未整理此条款"
                />
                <span className="normative-comparison-row__status">{statusLabel[row.status]}</span>
                <ComparisonClauseCell
                  clause={row.right}
                  documentId={documentId}
                  asOf={asOf}
                  emptyLabel="当前资料中尚未整理此条款"
                />
              </div>
            ))}
          </div>
        ) : (
          <EmptyState title="两个版本都没有可对照条款" body="仍可查看版本信息和官方来源；资料补齐前不会推断条款变化。" />
        )}
      </section>
    </>
  );
}

export function StandardComparisonPage() {
  const { documentId = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const asOf = params.get("as_of") ?? "";
  const catalog = useResource(() => api.standard(documentId, "", asOf), [asOf, documentId]);

  if (catalog.loading) return <Page><LoadingState label="正在读取法规版本目录…" /></Page>;
  if (catalog.error || !catalog.data) return <Page><ErrorState error={friendlyStandardsError()} onRetry={catalog.refresh} /></Page>;

  const { document, versions } = catalog.data;
  if (versions.length < 2) {
    return (
      <Page className="page--wide">
        <Link className="back-link" to={appendAsOf(`/compliance-watch/standards/${encodeURIComponent(documentId)}`, asOf)}><ArrowLeft size={15} />返回法规详情</Link>
        <PageHeader
          eyebrow={`${document.jurisdiction} · ${document.identifier}`}
          title="法规版本对照"
          description="至少需要两个真实版本才能对照；当前只有一个版本，不会用演示内容补齐。"
        />
        <EmptyState title="当前只有一个版本" body="先保留官方版本来源；待第二个真实版本建档后再开放并排对照。" />
      </Page>
    );
  }

  const validIds = new Set(versions.map((version) => version.version_id));
  const fallback = defaultVersionComparison(versions, document.current_version_id);
  const requestedFrom = params.get("from") ?? "";
  const requestedTo = params.get("to") ?? "";
  const toId = validIds.has(requestedTo) ? requestedTo : fallback.toId;
  let fromId = validIds.has(requestedFrom) ? requestedFrom : fallback.fromId;
  if (fromId === toId) {
    fromId = versions.find((version) => version.version_id !== toId)?.version_id ?? fromId;
  }

  return (
    <Page className="page--wide">
      <Link className="back-link" to={appendAsOf(`/compliance-watch/standards/${encodeURIComponent(documentId)}`, asOf)}><ArrowLeft size={15} />返回 {document.identifier} 版本轨迹</Link>
      <PageHeader
        eyebrow={`${document.jurisdiction} · ${label(document.document_type)} · ${document.identifier}`}
        title="法规版本对照"
        description={`${document.short_title || document.title}：并排核对真实版本信息和当前可查条款；资料不足时不会推断法规变化或产品影响。`}
        action={<a className="button button--secondary" href={document.official_url} target="_blank" rel="noreferrer">{officialPageLabel(document.document_type)} <ArrowUpRight size={15} /></a>}
      />
      <BoundaryNotice compact />
      <div className="normative-date-context">
        <CalendarDays size={16} />
        <span><strong>检查时点：{catalog.data.resolved_as_of_date}</strong>{catalog.data.as_of_is_future ? "按当前已知版本元数据推演，未来仍需重新核验。" : "目录与两个版本使用同一检查日期。"}</span>
      </div>
      <StandardComparisonWorkspace
        documentId={documentId}
        fromId={fromId}
        toId={toId}
        asOf={asOf || catalog.data.resolved_as_of_date}
        versions={versions}
        setParams={setParams}
      />
    </Page>
  );
}

type NormativeEvidence = NormativeDocumentDetailResponse["evidence"][number];

function EvidenceGroup({
  title,
  description,
  items,
}: {
  title: string;
  description: string;
  items: NormativeEvidence[];
}) {
  return (
    <div className="normative-evidence-group">
      <div>
        <strong>{title}</strong>
        <small>{description}</small>
      </div>
      {items.length ? (
        <div className="normative-evidence-list">
          {items.map((item) => (
            <a href={item.source_url} target="_blank" rel="noreferrer" key={item.evidence_id}>
              <FileText size={17} />
              <span>
                <strong>{item.title}</strong>
                <small>{item.publisher} · {label(item.source_type)} · 核对 {dateOnly(item.observed_at)}</small>
              </span>
              <ArrowUpRight size={14} />
            </a>
          ))}
        </div>
      ) : <p>当前没有这一层级的独立来源；不会借用其他版本的来源补齐。</p>}
    </div>
  );
}

export function StandardDetailPage() {
  const { documentId = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const versionId = params.get("version") ?? "";
  const asOf = params.get("as_of") ?? "";
  const resource = useResource(() => api.standard(documentId, versionId, asOf), [asOf, documentId, versionId]);

  if (resource.loading) return <Page><LoadingState label="正在读取法规版本与条款…" /></Page>;
  if (resource.error || !resource.data) return <Page><ErrorState error={friendlyStandardsError()} onRetry={resource.refresh} /></Page>;

  const {
    document,
    selected_version: selectedVersion,
    versions,
    clauses,
    evidence_groups: evidenceGroups,
    related_documents: relatedDocuments,
    inspection_summary: inspectionSummary,
  } = resource.data;
  const resolvedAsOf = resource.data.resolved_as_of_date;
  const defaultComparison = versions.length >= 2
    ? defaultVersionComparison(versions, document.current_version_id)
    : null;
  const comparisonReady = defaultComparison
    ? [defaultComparison.fromId, defaultComparison.toId].every(
      (id) => (versions.find((version) => version.version_id === id)?.clause_count ?? 0) > 0,
    )
    : false;

  function changeAsOf(value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set("as_of", value);
    else next.delete("as_of");
    setParams(next);
  }

  function versionHref(id: string) {
    const next = new URLSearchParams();
    next.set("version", id);
    next.set("as_of", resolvedAsOf);
    return `?${next.toString()}`;
  }
  return (
    <Page className="page--wide">
      <Link className="back-link" to={appendAsOf("/compliance-watch/standards", resolvedAsOf)}><ArrowLeft size={15} />返回法规检索</Link>
      <PageHeader
        eyebrow={`${document.jurisdiction} · ${label(document.document_type)} · ${document.identifier}`}
        title={document.short_title || document.title}
        description={document.summary}
        action={
          <>
            {comparisonReady ? (
              <Link
                className="button button--primary"
                to={comparisonHref(
                  document.document_id,
                  defaultComparison!.fromId,
                  defaultComparison!.toId,
                  resolvedAsOf,
                )}
              >
                比较已整理条款 <History size={15} />
              </Link>
            ) : defaultComparison ? (
              <Link
                className="button button--secondary"
                to={comparisonHref(
                  document.document_id,
                  defaultComparison.fromId,
                  defaultComparison.toId,
                  resolvedAsOf,
                )}
              >
                查看版本事实与资料缺口 <History size={15} />
              </Link>
            ) : null}
            <a className="button button--secondary" href={document.official_url} target="_blank" rel="noreferrer">
              {officialPageLabel(document.document_type)} <ArrowUpRight size={15} />
            </a>
          </>
        }
      />
      <BoundaryNotice compact />
      <OriginalAssetsPanel
        assets={resource.data.original_assets ?? []}
        availableInOtherVersion={versions.some(
          (version) => version.version_id !== selectedVersion.version_id && version.available_original_count > 0,
        )}
      />

      <section className="normative-inspection-panel" aria-label="法规检查准备情况">
        <header>
          <div>
            <ListChecks size={19} />
            <span>
              <strong>法规检查准备情况</strong>
              <small>当前只核对法规对象、版本和来源；不会自动形成“适用 / 不适用”结论。</small>
            </span>
          </div>
          <span className="badge badge--warning">
            {inspectionSummary.status === "evidence_gap" ? "资料仍有缺口" : inspectionSummary.status === "needs_product_scope" ? "等待产品范围" : "等待专业复核"}
          </span>
        </header>
        <div className="normative-inspection-date">
          <label>
            <span>检查日期</span>
            <input aria-label="详情检查日期" type="date" value={resolvedAsOf} onChange={(event) => changeAsOf(event.target.value)} />
          </label>
          <p><CalendarDays size={15} />截至 <strong>{resolvedAsOf}</strong>{resource.data.as_of_is_future ? "，按当前已知版本元数据推演；到期前仍需重新核验。" : "，目录与条款使用同一时点。"}</p>
        </div>
        <div className="normative-inspection-metrics">
          <span>对象级补充来源<strong>{inspectionSummary.document_evidence_count}</strong></span>
          <span>本版本直接来源<strong>{inspectionSummary.selected_version_evidence_count}</strong></span>
          <span>本版本条款来源<strong>{inspectionSummary.selected_version_clause_evidence_count}</strong></span>
        </div>
        <div className="normative-inspection-body">
          <div>
            <strong>当前明确缺口</strong>
            <ul>
              {inspectionSummary.gap_codes.map((code) => <li key={code}><CircleAlert size={14} />{gapLabels[code] ?? code}</li>)}
            </ul>
          </div>
          <div>
            <strong>开始真实适用性核对前，需要确认</strong>
            <ul>
              {inspectionSummary.required_inputs.map((item) => <li key={item.code}><CheckCircle2 size={14} />{item.label}</li>)}
            </ul>
          </div>
        </div>
        <footer>
          <span>确认人必须具备对应法规/安规/EMC专业责任；系统不会代替签字。</span>
          <Link className="button button--primary" to="/compliance-watch/certification-intake">选择真实项目或产品线索 <ArrowUpRight size={14} /></Link>
        </footer>
      </section>

      <div className="normative-workspace">
        <aside className="normative-version-rail" id="version-timeline" aria-label="法规版本">
          <header><History size={17} /><span>版本轨迹</span></header>
          <div>
            {versions.map((version) => {
              const selected = version.version_id === selectedVersion.version_id;
              return (
                <Link
                  key={version.version_id}
                  className={`normative-version ${selected ? "normative-version--selected" : ""}`}
                  to={versionHref(version.version_id)}
                  aria-current={selected ? "page" : undefined}
                >
                  <span><strong>{version.version_label}</strong><StatusBadge value={version.temporal_status} /></span>
                  <small>{versionRoleLabel(version.status)} · {label(version.legal_effect)}</small>
                  <small>
                    {dateOnly(version.effective_from)} · {version.clause_count} 条款
                    {version.available_original_count > 0 ? ` · 系统内原文 ${version.available_original_count}` : ""}
                  </small>
                </Link>
              );
            })}
          </div>
        </aside>

        <section className="normative-clause-panel">
          <header className="normative-clause-panel__header">
            <div>
              <span>{versionRoleLabel(selectedVersion.status)} · {label(selectedVersion.temporal_status)} · {label(selectedVersion.legal_effect)}</span>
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
                  to={`/compliance-watch/standards/${encodeURIComponent(document.document_id)}/clauses/${encodeURIComponent(clause.clause_id)}?as_of=${encodeURIComponent(resolvedAsOf)}`}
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
              title="此版本尚无可查条款"
              body="版本信息和官方链接已经保留；资料补齐前不会从其他版本复制条款。"
              action={<a className="button button--secondary" href={selectedVersion.source_url} target="_blank" rel="noreferrer">查看版本来源</a>}
            />
          )}
        </section>

        <aside className="normative-evidence-panel">
          <section>
            <header><FileCheck2 size={17} /><span>官方来源（按证据范围分组）</span></header>
            <div className="normative-evidence-groups">
              <EvidenceGroup
                title="本版本直接来源"
                description="直接绑定当前所选版本"
                items={evidenceGroups.selected_version}
              />
              <EvidenceGroup
                title="法规对象补充来源"
                description="适用于整个法规对象，不冒充当前版本直接证据"
                items={evidenceGroups.document}
              />
              {evidenceGroups.selected_version_clauses.length ? (
                <EvidenceGroup
                  title="本版本条款来源"
                  description="直接绑定当前版本的已整理条款"
                  items={evidenceGroups.selected_version_clauses}
                />
              ) : null}
            </div>
          </section>
          {relatedDocuments.length ? (
            <section className="normative-related-documents">
              <header><Link2 size={17} /><span>相关官方更新</span></header>
              <div>
                {relatedDocuments.map((item) => (
                  <article key={item.relation_id}>
                    <span className="badge badge--neutral">{item.relation_type === "amends_basis_list_of" ? "调整认证依据清单" : item.relation_type}</span>
                    <strong>{item.identifier}</strong>
                    <p>{item.short_title || item.summary}</p>
                    <div>
                      <Link to={appendAsOf(`/compliance-watch/standards/${encodeURIComponent(item.document_id)}`, resolvedAsOf)}>查看对象</Link>
                      <a href={item.source_url} target="_blank" rel="noreferrer">打开公告来源 <ArrowUpRight size={13} /></a>
                    </div>
                  </article>
                ))}
              </div>
            </section>
          ) : null}
          <section className="normative-review-gate">
            <header><ShieldAlert size={17} /><span>还需专业确认</span></header>
            <dl>
              <div><dt>法规证据</dt><dd>{label(document.evidence_status)}</dd></div>
              <div><dt>产品适用性</dt><dd className="text-warning">{label(document.applicability_status)}</dd></div>
              <div><dt>技术责任人复核</dt><dd>{document.requires_professional_review ? "必需" : "非必需"}</dd></div>
              <div><dt>当前检查时点</dt><dd>{resolvedAsOf}</dd></div>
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

export function ClauseDetailPage() {
  const { documentId = "", clauseId = "" } = useParams();
  const [params] = useSearchParams();
  const asOf = params.get("as_of") ?? "";
  const resource = useResource(() => api.clause(clauseId, asOf), [asOf, clauseId]);

  if (resource.loading) return <Page><LoadingState label="正在读取条款与解释证据…" /></Page>;
  if (resource.error || !resource.data) return <Page><ErrorState error={friendlyStandardsError()} onRetry={resource.refresh} /></Page>;
  if (resource.data.document.document_id !== documentId) {
    return <Page><ErrorState error={new Error("条款不属于当前法规对象，请从正确的版本条款列表进入。")} /></Page>;
  }

  const { document, version, clause, interpretations, evidence_groups: evidenceGroups, gap_codes: gapCodes } = resource.data;
  const interpretation = interpretations[0];
  const resolvedAsOf = resource.data.resolved_as_of_date;
  return (
    <Page className="page--wide">
      <Link
        className="back-link"
        to={`/compliance-watch/standards/${encodeURIComponent(document.document_id)}?version=${encodeURIComponent(version.version_id)}&as_of=${encodeURIComponent(resolvedAsOf)}`}
      >
        <ArrowLeft size={15} />返回 {document.identifier} 条款列表
      </Link>
      <PageHeader
        eyebrow={`${document.identifier} · ${version.version_label}`}
        title={`${clause.clause_ref} ${clause.title}`}
        description="将已整理条款摘要、内部工程解释和待确认问题分开展示；摘要不是官方法规正文，解释草稿也不会改变法规事实或项目阶段决定。"
        action={<a className="button button--secondary" href={clause.source_url} target="_blank" rel="noreferrer">打开条款所在官方来源 <ArrowUpRight size={15} /></a>}
      />
      <BoundaryNotice compact />
      {version.temporal_status === "upcoming" ? (
        <div className="normative-boundary normative-boundary--compact" role="alert">
          <CircleAlert size={18} />
          <div>
            <strong>该版本在检查日期尚未实施</strong>
            <span>当前只可核对未来版本资料，不能把本条款当作检查时点的现行要求；到实施日前仍需重新核验。</span>
          </div>
        </div>
      ) : null}

      <div className="clause-detail-layout">
        <div>
          <section className="panel clause-source-summary">
            <div className="panel__header">
              <div><h2>已整理条款摘要</h2><p>这里只保留便于核对的最小摘要，不等于官方法规正文；完整内容请打开官方原文。</p></div>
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
            <div className="panel__header"><div><h2>条款信息</h2><p>版本、适用范围和确认状态</p></div></div>
            <dl className="field-grid field-grid--single">
              <div className="field"><dt>法规对象</dt><dd>{document.identifier}</dd></div>
              <div className="field"><dt>版本</dt><dd>{version.version_label}</dd></div>
              <div className="field"><dt>检查时点状态</dt><dd className={version.temporal_status === "upcoming" ? "text-warning" : undefined}>{label(version.temporal_status)}</dd></div>
              <div className="field"><dt>生效/公开日期</dt><dd>{dateOnly(version.effective_from ?? version.publication_date)}</dd></div>
              <div className="field"><dt>版本法律效力</dt><dd>{label(version.legal_effect)}</dd></div>
              <div className="field"><dt>产品适用性</dt><dd className="text-warning">{label(document.applicability_status)}</dd></div>
              <div className="field"><dt>专业复核</dt><dd>{document.requires_professional_review ? "必需" : "非必需"}</dd></div>
            </dl>
          </section>
          <section className="panel">
            <div className="panel__header"><div><h2>官方来源范围</h2><p>直接条款、所属版本与法规对象分开展示</p></div></div>
            <div className="normative-evidence-groups">
              <EvidenceGroup title="条款直接来源" description="直接绑定当前条款" items={evidenceGroups.clause} />
              <EvidenceGroup title="所属版本来源" description="绑定当前版本，不冒充条款级直接证据" items={evidenceGroups.version} />
              <EvidenceGroup title="法规对象来源" description="适用于法规对象整体" items={evidenceGroups.document} />
            </div>
            {gapCodes.map((code) => <p className="clause-evidence-gap" key={code}><CircleAlert size={14} />{gapLabels[code] ?? code}</p>)}
          </section>
          <div className="normative-readonly-receipt"><CalendarDays size={17} /><span><strong>检查时点：{resolvedAsOf}</strong>{resource.data.as_of_is_future ? "按当前已知资料推演；未来仍需重新核验。" : `法规对象最近核对：${dateOnly(document.verified_at)}。`} 当前页面仅供查阅。</span></div>
        </aside>
      </div>
    </Page>
  );
}

const translationStatusLabels: Record<string, string> = {
  official_chinese: "官方中文",
  human_verified: "人工确认译文",
  machine_reference: "机器参考译文 · 未经确认",
};

const translationStatusTone: Record<string, string> = {
  official_chinese: "badge--success",
  human_verified: "badge--neutral",
  machine_reference: "badge--warning",
};

function originalLanguageLabel(code: string) {
  const labels: Record<string, string> = {
    en: "英文原文",
    de: "德文原文",
    fr: "法文原文",
    ja: "日文原文",
    ko: "韩文原文",
  };
  if (code.startsWith("zh")) return "官方中文原文";
  return labels[code] ?? `原文（${code}）`;
}

export function StandardClauseTextsPage() {
  const { documentId = "" } = useParams();
  const [params] = useSearchParams();
  const versionId = params.get("version") ?? "";
  const asOf = params.get("as_of") ?? "";
  const resource = useResource(
    () => api.standardClauseTexts(documentId, versionId, asOf),
    [asOf, documentId, versionId],
  );

  if (resource.loading) return <Page><LoadingState label="正在读取条款级原文与中文对照…" /></Page>;
  if (resource.error || !resource.data) return <Page><ErrorState error={friendlyStandardsError()} onRetry={resource.refresh} /></Page>;

  const data = resource.data;
  const { document, selected_version: selectedVersion, items } = data;
  const chineseOnly = data.display_mode === "chinese_only";
  const machineCount = data.translation_status_counts.machine_reference;
  return (
    <Page className="page--wide clause-texts-page">
      <Link className="back-link" to={appendAsOf(`/compliance-watch/standards/${encodeURIComponent(documentId)}`, asOf)}>
        <ArrowLeft size={15} />返回 {document.identifier} 详情
      </Link>
      <PageHeader
        eyebrow={`${document.jurisdiction} · ${label(document.document_type)} · ${document.identifier}`}
        title="原文与中文逐条对照"
        description={`${document.short_title || document.title} · ${selectedVersion.version_label}。逐条对照仅供阅读理解；正式引用以官方来源文本为准。`}
        action={
          <a className="button button--secondary" href={selectedVersion.source_url} target="_blank" rel="noreferrer">
            打开本版本官方来源 <ArrowUpRight size={15} />
          </a>
        }
      />
      <BoundaryNotice compact />
      <div className="clause-texts-sources" role="region" aria-label="官方来源链接">
        <span><FileCheck2 size={15} />官方来源</span>
        <div>
          {document.official_url && document.official_url !== selectedVersion.source_url ? (
            <a href={document.official_url} target="_blank" rel="noreferrer">法规目录入口 <ArrowUpRight size={13} /></a>
          ) : null}
          <a href={selectedVersion.source_url} target="_blank" rel="noreferrer">
            {selectedVersion.version_label} · EUR-Lex / 官方文本 <ArrowUpRight size={13} />
          </a>
        </div>
      </div>
      <div className="clause-texts-summary" aria-label="对照文本摘要">
        <span><Languages size={16} />已登记对照条款<strong>{data.bilingual_clause_count}</strong>/{data.clause_count}</span>
        <span>官方中文<strong>{data.translation_status_counts.official_chinese}</strong></span>
        <span>人工确认译文<strong>{data.translation_status_counts.human_verified}</strong></span>
        <span className={machineCount ? "is-warning" : ""}>机器参考译文<strong>{machineCount}</strong></span>
        <span>检查时点<strong>{data.resolved_as_of_date}</strong></span>
      </div>
      {machineCount ? (
        <div className="clause-texts-caution">
          <CircleAlert size={16} />
          <span>标注“机器参考译文”的中文仅为阅读参考，未经人工确认，不得作为官方中文版本或正式认证依据；请以官方来源原文为准。</span>
        </div>
      ) : null}
      {chineseOnly ? (
        <div className="clause-texts-caution clause-texts-caution--info">
          <Languages size={16} />
          <span>该法规的官方原文即中文，以下按单栏展示官方中文条款，无需译文。</span>
        </div>
      ) : null}
      {items.length ? (
        <section className="clause-texts-list" aria-label="条款级原文与中文对照">
          {items.map((item) => (
            <article className="clause-texts-item" key={item.clause_id}>
              <header>
                <div>
                  <span className="clause-texts-item__ref">{item.clause_ref}</span>
                  <strong>{item.title}</strong>
                </div>
                <div>
                  <span className={`badge ${translationStatusTone[item.translation_status] ?? "badge--neutral"}`}>
                    {translationStatusLabels[item.translation_status] ?? item.translation_status}
                  </span>
                  <a href={item.source_url} target="_blank" rel="noreferrer">来源 <ArrowUpRight size={13} /></a>
                </div>
              </header>
              <div className={`clause-texts-item__columns ${chineseOnly ? "clause-texts-item__columns--single" : ""}`}>
                {chineseOnly ? null : (
                  <div className="clause-texts-item__column">
                    <span>{originalLanguageLabel(item.original_language)}</span>
                    <p lang={item.original_language}>{item.original_text}</p>
                  </div>
                )}
                <div className="clause-texts-item__column">
                  <span>{chineseOnly ? "官方中文" : "中文对照"}</span>
                  <p lang="zh-CN">{item.chinese_text}</p>
                </div>
              </div>
              {item.provenance_note ? <footer><CircleAlert size={13} />{item.provenance_note}</footer> : null}
            </article>
          ))}
        </section>
      ) : (
        <EmptyState
          title="此法规尚未登记条款级对照文本"
          body="条款索引与官方来源仍然可用；对照文本需经导入通道逐条登记，不会用生成内容补齐。"
          action={<a className="button button--secondary" href={selectedVersion.source_url} target="_blank" rel="noreferrer">查看官方来源</a>}
        />
      )}
    </Page>
  );
}
