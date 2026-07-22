import {
  ArrowUpRight,
  Check,
  ChevronDown,
  CircleAlert,
  Clock3,
  Columns3,
  ExternalLink,
  FileCheck2,
  FileText,
  Filter,
  FolderKanban,
  History,
  Languages,
  ListChecks,
  MoreHorizontal,
  PanelRightOpen,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  Star,
  X,
} from "lucide-react";
import {
  useEffect,
  useMemo,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  api,
  type CertificationProjectListResponse,
  type NormativeCompanySourceInventoryResponse,
  type NormativeDocumentDetailResponse,
  type NormativeDocumentListResponse,
} from "../../api/client";
import { EmptyState, ErrorState, LoadingState, PageHeader } from "../../components/ui";
import { useResource } from "../../hooks/useResource";

type CatalogDocument = NormativeDocumentListResponse["items"][number];
type CompanySource = NormativeCompanySourceInventoryResponse["items"][number];
type RegulationRow =
  | { kind: "catalog"; id: string; document: CatalogDocument }
  | { kind: "company"; id: string; source: CompanySource };

type WorkflowAction = "checklist" | "project" | "applicability" | null;
type ResultDensity = "comfortable" | "compact";

const quickSearches = [
  { label: "中国 CCC 与 GB 标准", q: "", jurisdiction: "CN", certification: "CCC" },
  { label: "欧盟 CE、LVD 与 EMC", q: "欧盟", jurisdiction: "EU", field: "EMC" },
  { label: "北美 UL、ETL 与 FCC", q: "FCC" },
  { label: "日本 PSE 与高频设备", q: "PSE" },
  { label: "商用烹饪设备常用标准", q: "商用烹饪设备", product: "商用烹饪设备" },
] as const;

const productOptions = ["商用烹饪设备", "自动烹饪机器人", "商用电器", "IH 电磁加热设备", "食品机械"];
const fieldOptions = ["安规", "EMC", "无线", "能效", "食品接触", "机械安全", "环保与化学合规", "市场准入", "认证实施规则"];
const certificationOptions = ["CCC", "CE", "UL", "ETL", "FCC", "IC", "PSE", "KC", "RCM"];

const versionLabels: Record<string, string> = {
  current: "当前有效",
  switching: "即将切换",
  transition: "过渡期内",
  withdrawn: "已废止",
  pending: "待核验",
  conflict: "版本冲突",
};

const applicabilityLabels: Record<string, string> = {
  applicable: "已确认适用",
  confirmed_applicable: "已确认适用",
  pending: "待确认",
  needs_review: "待确认",
  not_applicable: "已确认不适用",
  confirmed_not_applicable: "已确认不适用",
  unassessed: "未判断",
  unknown: "未判断",
};

const companySourceLabels: Record<string, string> = {
  directly_reusable_original: "仅公司授权副本",
  company_material_review: "公司历史资料",
  official_reference_candidate: "来源待确认",
  third_party_lead: "来源待确认",
  filename_only: "来源待确认",
  missing_or_purchase: "资料待获取",
};

const companyNextActions: Record<string, string> = {
  directly_reusable_original: "公司副本已通过文件与权限校验；正式使用前仍需核对官方版本和产品适用性。",
  company_material_review: "核对资料版本、授权范围和官方对应对象后，再决定是否纳入可信目录。",
  official_reference_candidate: "回到主管机关或标准机构官网核对准确对象、版本和发布日期。",
  third_party_lead: "该条目仅用于发现线索，需补充官方原文或机构书面意见。",
  filename_only: "当前只有资料名称，需要先找到实际文件或官方来源。",
  missing_or_purchase: "先确认真实项目需要，再决定购买、授权或向机构索取。",
};

function dateOnly(value?: string | null) {
  if (!value) return "—";
  return /^\d{4}-\d{2}-\d{2}/.test(value) ? value.slice(0, 10) : value;
}

function documentTypeLabel(value: string) {
  if (value === "regulation") return "法规";
  if (value === "standard") return "标准";
  if (value === "guidance") return "认证规则 / 公告";
  return value || "文件类型待补";
}

function marketLabel(value: string) {
  const labels: Record<string, string> = {
    CN: "中国",
    EU: "欧盟",
    US: "美国",
    CA: "加拿大",
    JP: "日本",
    KR: "韩国",
    AU: "澳大利亚",
    INTERNATIONAL: "国际",
  };
  return labels[value] ?? value;
}

function versionState(document: CatalogDocument) {
  const current = document.current_version;
  if (!current) return "pending";
  if (current.temporal_status === "withdrawn" || document.lifecycle_status === "withdrawn") return "withdrawn";
  if (current.temporal_status === "upcoming") return "switching";
  if (document.upcoming_version_count > 0) return "switching";
  if (!document.evidence_count || !current.evidence_status) return "pending";
  return "current";
}

function versionTone(value: string) {
  if (value === "current") return "positive";
  if (value === "withdrawn" || value === "conflict") return "critical";
  if (value === "switching" || value === "transition" || value === "pending") return "warning";
  return "neutral";
}

function applicabilityState(value: string) {
  if (["applicable", "confirmed_applicable"].includes(value)) return "applicable";
  if (["pending", "needs_review"].includes(value)) return "pending";
  if (["not_applicable", "confirmed_not_applicable"].includes(value)) return "not_applicable";
  return "unassessed";
}

function applicabilityTone(state: string) {
  if (state === "applicable") return "positive";
  if (state === "not_applicable") return "neutral";
  return "warning";
}

function domainLabel(document: CatalogDocument) {
  const text = [document.identifier, document.title, document.short_title, document.summary, ...(document.aliases ?? [])]
    .join(" ")
    .toLocaleLowerCase("zh-CN");
  const domains: string[] = [];
  if (/emc|电磁兼容/.test(text)) domains.push("EMC");
  if (/60335|4706|低电压|lvd|电器安全/.test(text)) domains.push("安规");
  if (/fcc|无线|radio/.test(text)) domains.push("无线");
  if (/ccc|cnca|认证实施/.test(text)) domains.push("市场准入");
  return [...new Set(domains)].join(" / ") || "待补充";
}

function StatusPill({ tone, children, title }: { tone: string; children: ReactNode; title?: string }) {
  return <span className={`regulation-status regulation-status--${tone}`} title={title}>{children}</span>;
}

function buildRequestSearch(params: URLSearchParams) {
  const request = new URLSearchParams();
  const terms = [params.get("q"), params.get("product"), params.get("field"), params.get("certification")]
    .map((value) => value?.trim())
    .filter(Boolean);
  if (terms.length) request.set("q", [...new Set(terms)].join(" "));
  for (const name of ["jurisdiction", "document_type", "as_of"] as const) {
    const value = params.get(name);
    if (value) request.set(name, value);
  }
  if (params.get("version_status") === "switching") request.set("has_upcoming", "true");
  const value = request.toString();
  return value ? `?${value}` : "";
}

function rowSearchText(row: RegulationRow) {
  if (row.kind === "catalog") {
    const document = row.document;
    return [document.identifier, document.title, document.short_title, document.jurisdiction, document.issuing_body, document.summary, ...(document.aliases ?? [])]
      .join(" ")
      .toLocaleLowerCase("zh-CN");
  }
  const source = row.source;
  return [source.identifier, source.title, source.jurisdiction, source.category, source.domain]
    .join(" ")
    .toLocaleLowerCase("zh-CN");
}

function companyMatches(source: CompanySource, params: URLSearchParams) {
  const combined = [params.get("q"), params.get("product"), params.get("field"), params.get("certification")]
    .filter(Boolean)
    .join(" ")
    .toLocaleLowerCase("zh-CN");
  const haystack = [source.identifier, source.title, source.jurisdiction, source.category, source.domain]
    .join(" ")
    .toLocaleLowerCase("zh-CN");
  const terms = combined.split(/\s+/).filter(Boolean);
  if (terms.length && !terms.every((term) => haystack.includes(term))) return false;
  const jurisdiction = params.get("jurisdiction");
  if (jurisdiction && source.jurisdiction !== jurisdiction) return false;
  return true;
}

function activeFilterEntries(params: URLSearchParams) {
  const labels: Record<string, string> = {
    q: "关键词",
    jurisdiction: "市场",
    product: "产品",
    field: "领域",
    certification: "认证项目",
    document_type: "文件类型",
    version_status: "版本状态",
    applicability: "适用性",
    as_of: "检查日期",
    official_only: "仅有官方来源",
    include_company: "包含公司历史资料",
    view: "结果范围",
  };
  return [...params.entries()]
    .filter(([name]) => name in labels)
    .map(([name, value]) => ({
      name,
      value,
      label: `${labels[name]}：${name === "document_type" ? documentTypeLabel(value) : name === "jurisdiction" ? marketLabel(value) : name === "version_status" ? versionLabels[value] ?? value : name === "applicability" ? applicabilityLabels[value] ?? value : name === "view" ? (value === "recent" ? "最近浏览" : "我的常用法规") : value === "true" ? labels[name] : value}`,
    }));
}

function SearchField({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="regulation-search-field">
      <span>{label}</span>
      {children}
      {hint ? <small>{hint}</small> : null}
    </label>
  );
}

function RegulationSearchPanel({
  params,
  draft,
  jurisdictions,
  onDraftChange,
  onSubmit,
  onChange,
  onReset,
}: {
  params: URLSearchParams;
  draft: string;
  jurisdictions: string[];
  onDraftChange: (value: string) => void;
  onSubmit: (event: FormEvent) => void;
  onChange: (name: string, value: string) => void;
  onReset: () => void;
}) {
  return (
    <form className="regulation-search-panel" role="search" aria-label="法规、标准与版本检索" onSubmit={onSubmit}>
      <div className="regulation-search-panel__heading">
        <div>
          <span className="regulation-search-panel__icon"><Search size={20} /></span>
          <div>
            <h2>检索法规依据</h2>
            <p>标准号、法规名称、认证项目、主管机构、产品或市场均可检索。</p>
          </div>
        </div>
        <span className="regulation-search-panel__scope"><ShieldCheck size={15} />仅返回已有真实资料</span>
      </div>
      <div className="regulation-search-panel__primary">
        <Search size={20} aria-hidden="true" />
        <input
          aria-label="输入标准号、法规名称、认证项目或关键词"
          value={draft}
          onChange={(event) => onDraftChange(event.target.value)}
          placeholder="输入标准号、法规名称、认证项目或关键词，例如 GB 4706.1、IEC 60335-1、CCC"
        />
        <button className="button button--primary" type="submit">检索</button>
        <button className="button button--secondary" type="button" onClick={onReset}>重置</button>
      </div>
      <div className="regulation-filter-grid" aria-label="结构化筛选条件">
        <SearchField label="国家或市场">
          <select aria-label="国家或市场" value={params.get("jurisdiction") ?? ""} onChange={(event) => onChange("jurisdiction", event.target.value)}>
            <option value="">全部市场</option>
            {jurisdictions.map((item) => <option key={item} value={item}>{marketLabel(item)}</option>)}
          </select>
        </SearchField>
        <SearchField label="产品类别" hint="当前按关键词检索，尚无结构化产品分类字段">
          <select aria-label="产品类别" value={params.get("product") ?? ""} onChange={(event) => onChange("product", event.target.value)}>
            <option value="">全部产品</option>
            {productOptions.map((item) => <option key={item} value={item}>{item}</option>)}
          </select>
        </SearchField>
        <SearchField label="法规领域" hint="当前由名称与别名参与检索，不形成正式适用性结论">
          <select aria-label="法规领域" value={params.get("field") ?? ""} onChange={(event) => onChange("field", event.target.value)}>
            <option value="">全部领域</option>
            {fieldOptions.map((item) => <option key={item} value={item}>{item}</option>)}
          </select>
        </SearchField>
        <SearchField label="认证项目" hint="当前按认证简称检索，关联项目需人工确认">
          <select aria-label="认证项目" value={params.get("certification") ?? ""} onChange={(event) => onChange("certification", event.target.value)}>
            <option value="">全部认证项目</option>
            {certificationOptions.map((item) => <option key={item} value={item}>{item}</option>)}
          </select>
        </SearchField>
        <SearchField label="文件类型">
          <select aria-label="文件类型" value={params.get("document_type") ?? ""} onChange={(event) => onChange("document_type", event.target.value)}>
            <option value="">全部类型</option>
            <option value="regulation">法规</option>
            <option value="standard">标准</option>
            <option value="guidance">认证规则 / 公告</option>
          </select>
        </SearchField>
        <SearchField label="版本状态">
          <select aria-label="版本状态" value={params.get("version_status") ?? ""} onChange={(event) => onChange("version_status", event.target.value)}>
            <option value="">全部状态</option>
            <option value="current">当前有效</option>
            <option value="switching">即将切换</option>
            <option value="withdrawn">已废止</option>
            <option value="pending">待核验</option>
          </select>
        </SearchField>
        <SearchField label="适用性状态">
          <select aria-label="适用性状态" value={params.get("applicability") ?? ""} onChange={(event) => onChange("applicability", event.target.value)}>
            <option value="">全部状态</option>
            <option value="applicable">已确认适用</option>
            <option value="pending">待确认</option>
            <option value="not_applicable">已确认不适用</option>
            <option value="unassessed">未判断</option>
          </select>
        </SearchField>
        <SearchField label="检查日期">
          <input aria-label="法规检查日期" type="date" value={params.get("as_of") ?? ""} onChange={(event) => onChange("as_of", event.target.value)} />
        </SearchField>
      </div>
      <div className="regulation-evidence-filters">
        <span><Filter size={14} />证据条件</span>
        <label><input type="checkbox" checked={params.get("official_only") === "true"} onChange={(event) => onChange("official_only", event.target.checked ? "true" : "")} />仅显示已有官方来源</label>
        <label><input type="checkbox" checked={params.get("include_company") === "true"} onChange={(event) => onChange("include_company", event.target.checked ? "true" : "")} />包含公司历史资料</label>
      </div>
    </form>
  );
}

function QuickSearchPresets({
  onPreset,
  onView,
}: {
  onPreset: (preset: typeof quickSearches[number]) => void;
  onView: (view: "recent" | "favorites") => void;
}) {
  return (
    <section className="regulation-quick-search" aria-label="常用快捷检索">
      <div><strong>常用快捷检索</strong><span>一键填入条件并执行</span></div>
      <div className="regulation-quick-search__items">
        {quickSearches.map((preset) => <button key={preset.label} type="button" onClick={() => onPreset(preset)}>{preset.label}</button>)}
        <button type="button" onClick={() => onView("recent")}><Clock3 size={13} />最近浏览</button>
        <button type="button" onClick={() => onView("favorites")}><Star size={13} />我的常用法规</button>
      </div>
    </section>
  );
}

function ActiveFilterBar({ params, onRemove, onClear }: { params: URLSearchParams; onRemove: (name: string) => void; onClear: () => void }) {
  const filters = activeFilterEntries(params);
  if (!filters.length) return null;
  return (
    <div className="regulation-active-filters" aria-label="当前筛选条件">
      <span><SlidersHorizontal size={14} />当前条件</span>
      <div>{filters.map((filter) => <button key={filter.name} type="button" onClick={() => onRemove(filter.name)}>{filter.label}<X size={12} /></button>)}</div>
      <button className="regulation-active-filters__clear" type="button" onClick={onClear}>清除全部</button>
    </div>
  );
}

function SearchResultSummary({ rows }: { rows: RegulationRow[] }) {
  const verified = rows.filter((row) => row.kind === "catalog" && row.document.current_version && row.document.evidence_count > 0).length;
  const pendingApplicability = rows.filter((row) => row.kind === "company" || applicabilityTone(applicabilityState(row.document.applicability_status)) === "warning").length;
  const risks = rows.filter((row) => row.kind === "company" || versionState(row.document) !== "current").length;
  return (
    <div className="regulation-result-summary" aria-label="检索结果摘要">
      <span>找到<strong>{rows.length}</strong>项结果</span>
      <span>已完成版本核验<strong>{verified}</strong>项</span>
      <span>待确认适用性<strong>{pendingApplicability}</strong>项</span>
      <span className={risks ? "has-risk" : ""}>存在版本或资料风险<strong>{risks}</strong>项</span>
    </div>
  );
}

function SkeletonTable() {
  return (
    <div className="regulation-table-skeleton" role="status" aria-label="正在加载法规结果">
      <div />
      {[0, 1, 2, 3, 4].map((item) => <span key={item} />)}
    </div>
  );
}

function ResultsToolbar({
  sort,
  density,
  onSort,
  onDensity,
}: {
  sort: string;
  density: ResultDensity;
  onSort: (value: string) => void;
  onDensity: (value: ResultDensity) => void;
}) {
  return (
    <div className="regulation-results-toolbar">
      <div><Columns3 size={16} /><strong>法规结果</strong><span>官方目录与公司历史资料分层展示</span></div>
      <div>
        <label><span>排序</span><select aria-label="结果排序" value={sort} onChange={(event) => onSort(event.target.value)}><option value="relevance">相关度</option><option value="updated">最近核验</option><option value="effective">生效时间</option><option value="identifier">标准号</option><option value="applicability">适用性状态</option></select></label>
        <div className="regulation-density" aria-label="列表密度">
          <button type="button" aria-pressed={density === "comfortable"} onClick={() => onDensity("comfortable")}>标准</button>
          <button type="button" aria-pressed={density === "compact"} onClick={() => onDensity("compact")}>紧凑</button>
        </div>
      </div>
    </div>
  );
}

function RowActions({ row, asOf, onOpen, onWorkflow, onFavorite, favorite }: { row: RegulationRow; asOf: string; onOpen: () => void; onWorkflow: (action: Exclude<WorkflowAction, null>) => void; onFavorite: () => void; favorite: boolean }) {
  const detailHref = row.kind === "catalog" ? `/compliance-watch/standards/${encodeURIComponent(row.document.document_id)}${asOf ? `?as_of=${encodeURIComponent(asOf)}` : ""}` : null;
  const officialUrl = row.kind === "catalog" ? row.document.official_url : row.source.original_content_url;
  const clauseTextsHref = row.kind === "catalog" && row.document.bilingual_clause_count > 0
    ? `/compliance-watch/standards/${encodeURIComponent(row.document.document_id)}/clause-texts${asOf ? `?as_of=${encodeURIComponent(asOf)}` : ""}`
    : null;
  const hasBilingual = row.kind === "catalog" && row.document.bilingual_clause_count > 0;
  return (
    <div className="regulation-row-actions">
      {clauseTextsHref ? <Link className={`button ${hasBilingual ? "button--primary regulation-compare-entry" : "button--secondary"}`} to={clauseTextsHref}><Languages size={14} />查看原文对照</Link> : null}
      <button className="button button--secondary" type="button" onClick={onOpen}>查看详情</button>
      <details>
        <summary aria-label="更多操作"><MoreHorizontal size={17} /></summary>
        <div>
          {officialUrl ? <a href={officialUrl} target="_blank" rel="noreferrer"><ExternalLink size={14} />打开{row.kind === "catalog" ? "官方来源" : "公司副本"}</a> : null}
          {detailHref ? <Link to={detailHref}><History size={14} />查看版本记录</Link> : null}
          {row.kind === "catalog" ? <button type="button" onClick={() => onWorkflow("checklist")}><ListChecks size={14} />加入 Checklist</button> : null}
          {row.kind === "catalog" ? <button type="button" onClick={() => onWorkflow("project")}><FolderKanban size={14} />关联认证项目</button> : null}
          <button type="button" onClick={onFavorite}><Star size={14} fill={favorite ? "currentColor" : "none"} />{favorite ? "取消常用" : "加入常用"}</button>
          <button type="button" onClick={() => navigator.clipboard?.writeText(row.kind === "catalog" ? row.document.identifier : row.source.identifier)}><FileText size={14} />复制标准号</button>
        </div>
      </details>
    </div>
  );
}

function RegulationResultTable({
  rows,
  density,
  asOf,
  favorites,
  onOpen,
  onWorkflow,
  onFavorite,
}: {
  rows: RegulationRow[];
  density: ResultDensity;
  asOf: string;
  favorites: string[];
  onOpen: (row: RegulationRow) => void;
  onWorkflow: (row: RegulationRow, action: Exclude<WorkflowAction, null>) => void;
  onFavorite: (id: string) => void;
}) {
  return (
    <div className={`regulation-table-wrap regulation-table-wrap--${density}`}>
      <table className="regulation-table">
        <thead><tr><th>法规 / 标准</th><th>市场</th><th>认证领域</th><th>当前版本</th><th>版本状态</th><th>适用性</th><th>官方来源</th><th>生效时间</th><th>最近核验</th><th>操作</th></tr></thead>
        <tbody>
          {rows.map((row) => {
            if (row.kind === "company") {
              const source = row.source;
              return (
                <tr key={row.id} className="regulation-table__company-row">
                  <td><div className="regulation-name"><span>{source.identifier || "编号待补"}<em>公司历史资料</em></span><strong title={source.title}>{source.title || source.identifier || "名称待补"}</strong><small>尚未完成官方版本和适用性核验，不应直接作为正式认证依据。</small></div></td>
                  <td>{source.jurisdiction || "待补充"}</td>
                  <td>{source.domain || source.category || "待补充"}</td>
                  <td>待核验</td>
                  <td><StatusPill tone="warning">待核验</StatusPill></td>
                  <td><StatusPill tone="warning">未判断</StatusPill></td>
                  <td><StatusPill tone={source.original_content_url ? "neutral" : "warning"}>{companySourceLabels[source.screening_status] ?? "来源待确认"}</StatusPill></td>
                  <td>—</td><td>—</td>
                  <td><RowActions row={row} asOf={asOf} onOpen={() => onOpen(row)} onWorkflow={(action) => onWorkflow(row, action)} onFavorite={() => onFavorite(row.id)} favorite={favorites.includes(row.id)} /></td>
                </tr>
              );
            }
            const document = row.document;
            const state = versionState(document);
            const applicability = applicabilityState(document.applicability_status);
            const hasBilingualClauses = document.bilingual_clause_count > 0;
            return (
              <tr key={row.id} className={hasBilingualClauses ? "regulation-table__bilingual-row" : undefined}>
                <td><div className="regulation-name"><span>{document.identifier}<em>{documentTypeLabel(document.document_type)}</em>{hasBilingualClauses ? <StatusPill tone="positive" title={`已登记 ${document.bilingual_clause_count} 条条款级对照`}>原文对照</StatusPill> : null}</span><strong title={document.title}>{document.short_title || document.title}</strong><small title={document.title}>{document.title}</small></div></td>
                <td>{marketLabel(document.jurisdiction) || "待补充"}</td>
                <td title="由已核验名称与别名归类，仅用于检索展示">{domainLabel(document)}</td>
                <td><strong className="regulation-version">{document.current_version?.version_label ?? "待核验"}</strong></td>
                <td><StatusPill tone={versionTone(state)} title={state === "switching" ? "当前存在已知后续版本，请核对实施日期和过渡期" : undefined}>{versionLabels[state] ?? state}</StatusPill></td>
                <td><StatusPill tone={applicabilityTone(applicability)} title="适用性必须结合具体产品、型号、市场和专业责任人确认">{applicabilityLabels[applicability] ?? "未判断"}</StatusPill></td>
                <td><a className="regulation-source-link" href={document.official_url} target="_blank" rel="noreferrer"><FileCheck2 size={14} />官方来源可用</a></td>
                <td>{dateOnly(document.current_version?.effective_from)}</td>
                <td>{dateOnly(document.verified_at)}</td>
                <td><RowActions row={row} asOf={asOf} onOpen={() => onOpen(row)} onWorkflow={(action) => onWorkflow(row, action)} onFavorite={() => onFavorite(row.id)} favorite={favorites.includes(row.id)} /></td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function WorkflowEntryDialog({
  action,
  document,
  detail,
  onClose,
}: {
  action: Exclude<WorkflowAction, null>;
  document: CatalogDocument;
  detail: NormativeDocumentDetailResponse | null;
  onClose: () => void;
}) {
  return (
    <div className="regulation-modal-layer" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <section className="regulation-workflow-dialog" role="dialog" aria-modal="true" aria-labelledby="workflow-dialog-title">
        <header><div><span>{action === "checklist" ? <ListChecks /> : action === "project" ? <FolderKanban /> : <ShieldCheck />}</span><div><small>后续工作入口</small><h2 id="workflow-dialog-title">{action === "checklist" ? "加入 Checklist" : action === "project" ? "关联认证项目" : "提交适用性判断"}</h2></div></div><button type="button" aria-label="关闭" onClick={onClose}><X /></button></header>
        <div className="regulation-workflow-dialog__body">
          <div className="regulation-workflow-target"><span>{document.identifier}</span><strong>{document.short_title || document.title}</strong><small>当前版本：{document.current_version?.version_label ?? "待核验"}</small></div>
          {action === "checklist" ? (
            <>
              <div className="regulation-workflow-preview"><span><ListChecks size={16} />可用条款索引</span><strong>{detail?.clauses.length ?? document.clause_count} 条</strong><p>可先进入 Checklist 模板页，基于已核验条款人工建立草稿。</p></div>
              <div className="regulation-capability-gap"><CircleAlert size={18} /><div><strong>法规到 Checklist 的写入接口尚未提供</strong><span>为避免伪造成功、负责人或条款选择，本入口不会在本机外观层生成假记录。</span></div></div>
              <Link className="button button--primary" to="/compliance-watch/checklist-templates">打开 Checklist 模板</Link>
            </>
          ) : action === "project" ? (
            <ProjectLinkEntry />
          ) : (
            <>
              <div className="regulation-assessment-requirements">
                <strong>正式确认前必须补齐</strong>
                <ul>{(detail?.inspection_summary.required_inputs ?? []).map((item) => <li key={item.code}><Check size={14} />{item.label}</li>)}</ul>
                {!detail?.inspection_summary.required_inputs.length ? <p>产品或型号、用途、额定参数、目标市场、目标日期、专业确认人。</p> : null}
              </div>
              <div className="regulation-capability-gap"><CircleAlert size={18} /><div><strong>适用性结论保存与签字接口尚未提供</strong><span>当前状态保持“{applicabilityLabels[applicabilityState(document.applicability_status)] ?? "未判断"}”；AI 或前端操作不会升级为正式认证结论。</span></div></div>
              <Link className="button button--primary" to="/compliance-watch/projects">打开认证项目</Link>
            </>
          )}
        </div>
      </section>
    </div>
  );
}

function ProjectLinkEntry() {
  const projects = useResource<CertificationProjectListResponse>(() => api.certificationProjects(), []);
  return (
    <>
      <div className="regulation-project-options">
        <strong>现有认证项目</strong>
        {projects.loading ? <LoadingState label="正在读取认证项目…" /> : projects.error ? <ErrorState error={projects.error} onRetry={projects.refresh} /> : projects.data?.items.length ? projects.data.items.map((project) => (
          <Link key={project.project_id} to={`/compliance-watch/projects/${encodeURIComponent(project.project_id)}`}><span>{project.product}</span><small>{project.target_markets.join("、") || "目标市场待补"} · {project.reported_gate} · {project.project_owner}</small><ArrowUpRight size={14} /></Link>
        )) : <p>当前还没有已建立的认证项目。</p>}
      </div>
      <div className="regulation-capability-gap"><CircleAlert size={18} /><div><strong>法规与项目的关联写入接口尚未提供</strong><span>可以打开项目核对范围，但本页不会假装已经建立关联。</span></div></div>
      <Link className="button button--primary" to="/compliance-watch/projects">查看全部认证项目</Link>
    </>
  );
}

function DetailSection({ title, children }: { title: string; children: ReactNode }) {
  return <section className="regulation-drawer-section"><h3>{title}</h3>{children}</section>;
}

function CompanyDetailDrawer({ source, onClose }: { source: CompanySource; onClose: () => void }) {
  return (
    <div className="regulation-drawer-layer" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <aside className="regulation-detail-drawer" role="dialog" aria-modal="true" aria-label="公司历史资料详情">
        <header className="regulation-detail-drawer__header"><div><span className="regulation-detail-drawer__eyebrow">公司历史资料</span><h2>{source.identifier || source.title || "名称待补"}</h2><p>{source.title}</p></div><button type="button" aria-label="关闭详情" onClick={onClose}><X /></button></header>
        <div className="regulation-detail-drawer__body">
          <div className="regulation-capability-gap"><CircleAlert size={18} /><div><strong>尚未完成官方版本和适用性核验</strong><span>该资料不应直接作为正式认证依据。</span></div></div>
          <DetailSection title="资料范围"><dl className="regulation-detail-grid"><div><dt>市场</dt><dd>{source.jurisdiction || "待补充"}</dd></div><div><dt>领域</dt><dd>{source.domain || "待补充"}</dd></div><div><dt>类别</dt><dd>{source.category || "待补充"}</dd></div><div><dt>来源状态</dt><dd>{companySourceLabels[source.screening_status] ?? "来源待确认"}</dd></div></dl></DetailSection>
          <DetailSection title="下一步"><p>{companyNextActions[source.screening_status] ?? "需要人工核对当前证据和版本。"}</p>{source.catalog_document_id ? <Link className="button button--secondary" to={`/compliance-watch/standards/${encodeURIComponent(source.catalog_document_id)}`}>查看已核验法规对象</Link> : null}{source.original_content_url ? <a className="button button--primary" href={source.original_content_url} target="_blank" rel="noreferrer">本机阅读公司副本 <ExternalLink size={14} /></a> : null}</DetailSection>
        </div>
      </aside>
    </div>
  );
}

function RegulationDetailDrawer({ document, asOf, initialAction = null, onClose }: { document: CatalogDocument; asOf: string; initialAction?: WorkflowAction; onClose: () => void }) {
  const detailResource = useResource(() => api.standard(document.document_id, "", asOf), [document.document_id, asOf]);
  const [action, setAction] = useState<WorkflowAction>(initialAction);
  const detail = detailResource.data;
  return (
    <>
      <div className="regulation-drawer-layer" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
        <aside className="regulation-detail-drawer" role="dialog" aria-modal="true" aria-labelledby="regulation-detail-title">
          <header className="regulation-detail-drawer__header">
            <div><span className="regulation-detail-drawer__eyebrow">{marketLabel(document.jurisdiction)} · {documentTypeLabel(document.document_type)}</span><h2 id="regulation-detail-title">{document.identifier}</h2><p>{document.title}</p><div><StatusPill tone={versionTone(versionState(document))}>{versionLabels[versionState(document)]}</StatusPill><StatusPill tone={applicabilityTone(applicabilityState(document.applicability_status))}>{applicabilityLabels[applicabilityState(document.applicability_status)] ?? "未判断"}</StatusPill></div></div>
            <button type="button" aria-label="关闭详情" onClick={onClose}><X /></button>
          </header>
          <div className="regulation-detail-drawer__actions">
            <a className="button button--primary" href={document.official_url} target="_blank" rel="noreferrer"><ExternalLink size={14} />打开官方来源</a>
            {document.bilingual_clause_count > 0 ? <Link className="button button--secondary" to={`/compliance-watch/standards/${encodeURIComponent(document.document_id)}/clause-texts${asOf ? `?as_of=${encodeURIComponent(asOf)}` : ""}`}><Languages size={14} />查看原文对照</Link> : null}
            <button className="button button--secondary" type="button" onClick={() => setAction("checklist")}><ListChecks size={14} />加入 Checklist</button>
            <button className="button button--secondary" type="button" onClick={() => setAction("project")}><FolderKanban size={14} />关联项目</button>
          </div>
          <div className="regulation-detail-drawer__body">
            {detailResource.loading ? <LoadingState label="正在读取法规详情与版本证据…" /> : detailResource.error || !detail ? <ErrorState error={detailResource.error} onRetry={detailResource.refresh} message="法规详情暂时无法读取；列表中的已核验摘要仍然有效。" /> : (
              <>
                <DetailSection title="基本信息"><dl className="regulation-detail-grid"><div><dt>标准 / 法规号</dt><dd>{detail.document.identifier}</dd></div><div><dt>发布机构</dt><dd>{detail.document.issuing_body}</dd></div><div><dt>当前版本</dt><dd>{detail.selected_version.version_label}</dd></div><div><dt>发布日期</dt><dd>{dateOnly(detail.selected_version.publication_date)}</dd></div><div><dt>生效日期</dt><dd>{dateOnly(detail.selected_version.effective_from)}</dd></div><div><dt>检查日期</dt><dd>{detail.resolved_as_of_date}</dd></div></dl></DetailSection>
                <DetailSection title="适用范围"><p>{detail.document.summary || "官方适用范围摘要尚未结构化。"}</p><div className="regulation-data-gaps"><span>适用产品：待补充结构化字段</span><span>不适用产品：待补充结构化字段</span><span>关键边界条件：需结合具体产品参数确认</span></div></DetailSection>
                <DetailSection title="版本记录"><div className="regulation-version-list">{detail.versions.map((version) => <div key={version.version_id}><span><strong>{version.version_label}</strong><small>{dateOnly(version.publication_date)} 发布 · {dateOnly(version.effective_from)} 生效</small></span><StatusPill tone={versionTone(version.temporal_status === "withdrawn" ? "withdrawn" : version.temporal_status === "upcoming" ? "switching" : version.temporal_status === "current" ? "current" : "neutral")}>{version.temporal_status === "current" ? "当前版本" : version.temporal_status === "upcoming" ? "后续版本" : version.temporal_status === "withdrawn" ? "已撤回" : "历史版本"}</StatusPill></div>)}</div><Link className="regulation-inline-link" to={`/compliance-watch/standards/${encodeURIComponent(document.document_id)}/compare${asOf ? `?as_of=${encodeURIComponent(asOf)}` : ""}`}>进入版本对比 <ArrowUpRight size={13} /></Link></DetailSection>
                <DetailSection title="官方来源与证据"><div className="regulation-evidence-list">{detail.evidence.length ? detail.evidence.map((evidence) => <a key={evidence.evidence_id} href={evidence.source_url} target="_blank" rel="noreferrer"><FileCheck2 size={15} /><span><strong>{evidence.title}</strong><small>{evidence.publisher} · 获取于 {dateOnly(evidence.observed_at)}</small></span><ExternalLink size={13} /></a>) : <p>本版本尚无独立官方来源定位。</p>}</div></DetailSection>
                <DetailSection title="条款索引"><div className="regulation-clause-list">{detail.clauses.length ? detail.clauses.slice(0, 8).map((clause) => <Link key={clause.clause_id} to={`/compliance-watch/standards/${encodeURIComponent(document.document_id)}/clauses/${encodeURIComponent(clause.clause_id)}${asOf ? `?as_of=${encodeURIComponent(asOf)}` : ""}`}><span>{clause.clause_ref}</span><strong>{clause.title}</strong><ArrowUpRight size={13} /></Link>) : <p>当前版本尚未建立可查条款索引。</p>}</div></DetailSection>
                <DetailSection title="公司适用判断"><div className="regulation-assessment-layers"><div><strong>已确认事实</strong><span>对象、版本与官方来源按检查日期呈现。</span></div><div><strong>当前初步判断</strong><span>尚未形成产品适用性结论。</span></div><div><strong>仍不确定事项</strong><span>{detail.inspection_summary.required_inputs.map((item) => item.label).join("、") || "需要结合产品范围确认。"}</span></div><div><strong>需要进一步确认</strong><span>由具备相应能力的专业责任人基于真实产品与市场签字确认。</span></div></div><button className="button button--secondary" type="button" onClick={() => setAction("applicability")}>开始适用性判断</button></DetailSection>
                <DetailSection title="关联关系">{detail.related_documents.length ? <div className="regulation-related-list">{detail.related_documents.map((related) => <Link key={related.document_id} to={`/compliance-watch/standards/${encodeURIComponent(related.document_id)}`}><span>{related.identifier}</span><strong>{related.short_title}</strong></Link>)}</div> : <p>当前没有已登记的关联法规对象；项目、产品与 Checklist 关联字段尚未提供。</p>}</DetailSection>
              </>
            )}
          </div>
        </aside>
      </div>
      {action ? <WorkflowEntryDialog action={action} document={document} detail={detail} onClose={() => setAction(null)} /> : null}
    </>
  );
}

function DataCoveragePanel({ data, company, companyError }: { data: NormativeDocumentListResponse; company: NormativeCompanySourceInventoryResponse | null; companyError: boolean }) {
  const summary = data.catalog_summary;
  return (
    <details className="regulation-coverage-panel">
      <summary><span><ShieldCheck size={17} /><strong>数据覆盖与可信度</strong><small>查看当前资料是否足够支撑检索</small></span><ChevronDown size={17} /></summary>
      <div>
        <div className="regulation-coverage-grid">
          <span>已核验法规对象<strong>{summary.document_count}</strong></span>
          <span>已登记版本<strong>{summary.version_count}</strong></span>
          <span>有官方来源证据<strong>{summary.evidence_count}</strong></span>
          <span>待确认公司资料<strong>{company?.summary.candidate_count ?? summary.company_sources.candidate_count}</strong></span>
          <span>最近数据更新时间<strong>{dateOnly(data.generated_at)}</strong></span>
          <span>资料读取状态<strong className={companyError ? "is-warning" : "is-ok"}>{companyError ? "部分资料异常" : "当前可用"}</strong></span>
        </div>
        <nav><Link to="/compliance-watch/sources">查看法规来源管理</Link><Link to="/compliance-watch/system/operations">查看系统状态</Link><Link to="/compliance-watch/sources/candidates">查看待确认来源</Link></nav>
      </div>
    </details>
  );
}

function readStoredIds(key: string) {
  try {
    const value = JSON.parse(localStorage.getItem(key) ?? "[]");
    return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
  } catch {
    return [];
  }
}

export function RegulationSearchPage() {
  const [params, setParams] = useSearchParams();
  const [draft, setDraft] = useState(params.get("q") ?? "");
  const [density, setDensity] = useState<ResultDensity>("comfortable");
  const [selectedRow, setSelectedRow] = useState<RegulationRow | null>(null);
  const [selectedWorkflow, setSelectedWorkflow] = useState<WorkflowAction>(null);
  const [favorites, setFavorites] = useState<string[]>(() => readStoredIds("compliance-watch:favorite-regulations"));
  const [recent, setRecent] = useState<string[]>(() => readStoredIds("compliance-watch:recent-regulations"));
  const requestSearch = useMemo(() => buildRequestSearch(params), [params]);
  const catalogResource = useResource(() => api.standards(requestSearch), [requestSearch]);
  const companyResource = useResource(() => api.normativeCompanySources(), []);

  useEffect(() => setDraft(params.get("q") ?? ""), [params]);
  useEffect(() => {
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === "Escape") setSelectedRow(null);
    }
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, []);

  function changeParam(name: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(name, value);
    else next.delete(name);
    next.delete("view");
    setParams(next);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const next = new URLSearchParams(params);
    const value = draft.trim();
    if (value) next.set("q", value);
    else next.delete("q");
    next.delete("view");
    setParams(next);
  }

  function clearAll() {
    setDraft("");
    setParams(new URLSearchParams());
  }

  function applyPreset(preset: typeof quickSearches[number]) {
    const next = new URLSearchParams();
    if (preset.q) next.set("q", preset.q);
    if ("jurisdiction" in preset && preset.jurisdiction) next.set("jurisdiction", preset.jurisdiction);
    if ("certification" in preset && preset.certification) next.set("certification", preset.certification);
    if ("field" in preset && preset.field) next.set("field", preset.field);
    if ("product" in preset && preset.product) next.set("product", preset.product);
    setDraft(preset.q);
    setParams(next);
  }

  function openView(view: "recent" | "favorites") {
    const next = new URLSearchParams();
    next.set("view", view);
    setDraft("");
    setParams(next);
  }

  function openRow(row: RegulationRow, action: WorkflowAction = null) {
    setSelectedRow(row);
    setSelectedWorkflow(action);
    const nextRecent = [row.id, ...recent.filter((id) => id !== row.id)].slice(0, 20);
    setRecent(nextRecent);
    localStorage.setItem("compliance-watch:recent-regulations", JSON.stringify(nextRecent));
  }

  function toggleFavorite(id: string) {
    const next = favorites.includes(id) ? favorites.filter((item) => item !== id) : [id, ...favorites];
    setFavorites(next);
    localStorage.setItem("compliance-watch:favorite-regulations", JSON.stringify(next));
  }

  const data = catalogResource.data;
  const hasSearch = activeFilterEntries(params).length > 0;
  const rows = useMemo(() => {
    if (!data) return [];
    let next: RegulationRow[] = data.items.map((document) => ({ kind: "catalog" as const, id: document.document_id, document }));
    const versionFilter = params.get("version_status");
    if (versionFilter && versionFilter !== "switching") next = next.filter((row) => row.kind === "catalog" && versionState(row.document) === versionFilter);
    const applicabilityFilter = params.get("applicability");
    if (applicabilityFilter) next = next.filter((row) => row.kind === "catalog" && applicabilityState(row.document.applicability_status) === applicabilityFilter);
    if (params.get("official_only") === "true") next = next.filter((row) => row.kind === "catalog" && row.document.evidence_count > 0 && Boolean(row.document.official_url));
    if (params.get("include_company") === "true" && companyResource.data?.status === "available") {
      next.push(...companyResource.data.items.filter((source) => companyMatches(source, params)).map((source) => ({ kind: "company" as const, id: `company:${source.item_id}`, source })));
    }
    const view = params.get("view");
    if (view === "recent") next = next.filter((row) => recent.includes(row.id)).sort((a, b) => recent.indexOf(a.id) - recent.indexOf(b.id));
    if (view === "favorites") next = next.filter((row) => favorites.includes(row.id)).sort((a, b) => favorites.indexOf(a.id) - favorites.indexOf(b.id));
    const sort = params.get("sort") ?? "relevance";
    if (sort !== "relevance") next = [...next].sort((left, right) => {
      if (sort === "identifier") return rowSearchText(left).localeCompare(rowSearchText(right), "zh-CN");
      if (left.kind !== "catalog" || right.kind !== "catalog") return left.kind === "catalog" ? -1 : 1;
      if (sort === "updated") return right.document.verified_at.localeCompare(left.document.verified_at);
      if (sort === "effective") return (right.document.current_version?.effective_from ?? "").localeCompare(left.document.current_version?.effective_from ?? "");
      return applicabilityState(left.document.applicability_status).localeCompare(applicabilityState(right.document.applicability_status));
    });
    return next;
  }, [companyResource.data, data, favorites, params, recent]);

  const jurisdictions = data?.catalog_summary.jurisdictions ?? ["中国", "欧盟", "美国", "加拿大", "日本", "韩国", "澳大利亚", "国际"];
  return (
    <div className="page page--wide regulation-search-page">
      <PageHeader eyebrow="法规检索" title="法规、标准与版本检索" description="按目标市场、产品类别和认证领域，查询当前有效的法规、标准、认证规则及官方版本，并完成产品适用性确认。" />
      <RegulationSearchPanel params={params} draft={draft} jurisdictions={jurisdictions} onDraftChange={setDraft} onSubmit={submit} onChange={changeParam} onReset={clearAll} />
      <QuickSearchPresets onPreset={applyPreset} onView={openView} />
      <ActiveFilterBar params={params} onRemove={(name) => changeParam(name, "")} onClear={clearAll} />
      {!hasSearch ? (
        <div className="regulation-start-state"><span><PanelRightOpen size={22} /></span><div><h2>输入标准号、目标市场或认证项目开始检索</h2><p>也可以使用上方快捷入口。系统只展示当前已有的真实法规对象和公司历史资料，不用示例内容补齐空白。</p></div></div>
      ) : catalogResource.loading ? <SkeletonTable /> : catalogResource.error || !data ? (
        <ErrorState error={catalogResource.error} onRetry={catalogResource.refresh} message="法规资料暂时无法读取。请确认本地服务正在运行后重试；页面不会展示内部错误明细。" />
      ) : (
        <section className="regulation-results" aria-label="法规检索结果">
          <SearchResultSummary rows={rows} />
          {data.as_of_is_future ? <div className="regulation-future-note"><CircleAlert size={16} />检查日期晚于当前日期，结果只按当前已知版本事实推演，不代表未来已核验结论。</div> : null}
          <ResultsToolbar sort={params.get("sort") ?? "relevance"} density={density} onSort={(value) => changeParam("sort", value === "relevance" ? "" : value)} onDensity={setDensity} />
          {rows.length ? <RegulationResultTable rows={rows} density={density} asOf={data.resolved_as_of_date} favorites={favorites} onOpen={openRow} onWorkflow={openRow} onFavorite={toggleFavorite} /> : (
            <EmptyState title="未找到完全匹配的法规或标准" body="可以放宽筛选条件、包含公司历史资料，或前往待确认来源提交线索。" action={<div className="regulation-empty-actions"><button className="button button--secondary" type="button" onClick={clearAll}>放宽筛选条件</button><button className="button button--ghost" type="button" onClick={() => changeParam("include_company", "true")}>搜索公司历史资料</button><Link className="button button--ghost" to="/compliance-watch/sources/candidates">提交法规来源线索</Link></div>} />
          )}
        </section>
      )}
      {data ? <DataCoveragePanel data={data} company={companyResource.data} companyError={Boolean(companyResource.error) || companyResource.data?.status === "invalid"} /> : null}
      {selectedRow?.kind === "catalog" ? <RegulationDetailDrawer key={`${selectedRow.id}:${selectedWorkflow ?? "detail"}`} document={selectedRow.document} asOf={data?.resolved_as_of_date ?? params.get("as_of") ?? ""} initialAction={selectedWorkflow} onClose={() => { setSelectedRow(null); setSelectedWorkflow(null); }} /> : selectedRow?.kind === "company" ? <CompanyDetailDrawer source={selectedRow.source} onClose={() => { setSelectedRow(null); setSelectedWorkflow(null); }} /> : null}
    </div>
  );
}
