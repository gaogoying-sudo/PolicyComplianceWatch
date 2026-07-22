import {
  ArrowUpRight,
  BookOpen,
  Database,
  Factory,
  FileCheck2,
  FileSearch,
  ListChecks,
  Search,
  ShieldAlert,
  TestTube2,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, type KnowledgeSearchResponse } from "../../api/client";
import { EmptyState, ErrorState, LoadingState, PageHeader } from "../../components/ui";
import { useResource } from "../../hooks/useResource";

const EMPTY_SEARCH: KnowledgeSearchResponse = {
  query: "",
  match_mode: "phrase",
  items: [],
  system_work_records: [],
  total: 0,
  system_work_record_total: 0,
  limit: 20,
  providers: [],
  coverage_status: "unavailable",
  generated_at: "",
  boundary_notice: "",
};

const providerLabels: Record<string, string> = {
  knowledge_hub: "认证知识库",
  work_management: "工作资料库",
};

const statusLabels: Record<string, string> = {
  healthy: "可用",
  degraded: "部分可用",
  unavailable: "不可用",
  available: "资料完整",
  partial: "资料可能不全",
  missing: "尚无资料",
};

const sourceTypeLabels: Record<string, string> = {
  obsidian: "知识卡片",
  markdown: "知识卡片",
  document: "文档",
  document_chunk: "文档片段",
  knowledge_chunk: "知识片段",
  meeting_verbatim: "会议文字记录",
  meeting_summary: "会议纪要",
  meeting: "会议记录",
  wiki: "知识库文档",
  sheet: "表格",
  bitable: "多维表格",
};

const INTERNAL_KNOWLEDGE_SECTIONS = ["来源与新鲜度", "所属项目", "已确认关系", "待确认关系"];

function readableHeading(value: string, title: string) {
  const parts = value
    .split(">")
    .map((part) => part.trim().replace(/^#{1,6}\s*/, ""))
    .filter(Boolean)
    .filter((part) => part !== title)
    .filter((part) => !INTERNAL_KNOWLEDGE_SECTIONS.includes(part));
  return parts.at(-1) ?? "";
}

function readableExcerpt(value: string) {
  if (
    INTERNAL_KNOWLEDGE_SECTIONS.some((section) => value.includes(section)) ||
    value.includes("[[") ||
    value.includes("`related`")
  ) {
    return "这份资料已经找到；当前摘要主要是资料关系信息，请打开原始来源查看完整内容。";
  }
  return value
    .replace(/\[\[[^\]|]+\|([^\]]+)\]\]/g, "$1")
    .replace(/\[\[([^\]]+)\]\]/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/^#{1,6}\s*/gm, "")
    .replace(/\s+/g, " ")
    .trim();
}

const experienceEntries = [
  { title: "设计 Checklist", description: "查认证要求、设计检查项和已评估做法", query: "Checklist", matchMode: "phrase", icon: ListChecks },
  { title: "测试与整改", description: "查 EMC/安规测试条件、问题和整改经验", query: "EMC测试 安规测试 漏电流整改", matchMode: "any", icon: TestTube2 },
  { title: "报告与证书", description: "查报告审核、型号覆盖和证书交付经验", query: "认证报告 认证证书", matchMode: "any", icon: FileCheck2 },
  { title: "审厂与一致性", description: "查审厂准备、量产一致性和关键件要求", query: "审厂 量产一致性", matchMode: "any", icon: Factory },
] as const;

type KnowledgeItem = KnowledgeSearchResponse["items"][number];
type KnowledgeMatchMode = KnowledgeSearchResponse["match_mode"];
const MEETING_SOURCE_TYPES = new Set(["meeting", "meeting_summary", "meeting_verbatim"]);

function titleMatchesQuery(title: string, query: string, matchMode: KnowledgeMatchMode) {
  const normalizedTitle = title.toLocaleLowerCase();
  const terms = matchMode === "any"
    ? query.split(/\s+/).filter((term) => term.length >= 2)
    : [query];
  return terms.some((term) => normalizedTitle.includes(term.toLocaleLowerCase()));
}

function isNonMeetingOriginal(item: KnowledgeItem) {
  const meetingTitle = /^(?:智能纪要|文字记录)\s*[：:]/.test(item.title.trim());
  return !MEETING_SOURCE_TYPES.has(item.source_type) && !meetingTitle;
}

function isOpenableTestOriginal(item: KnowledgeItem) {
  const isKnowledgeProjection = item.source_system === "knowledge_hub"
    && item.source_type === "obsidian";
  return isNonMeetingOriginal(item)
    && Boolean(item.source_url)
    && (!isKnowledgeProjection || item.title.endsWith(" - 原文"));
}

function KnowledgeResultCard({
  item,
  query,
  matchMode,
  systemRecord = false,
}: {
  item: KnowledgeItem;
  query: string;
  matchMode: KnowledgeMatchMode;
  systemRecord?: boolean;
}) {
  const titleMatch = titleMatchesQuery(item.title, query, matchMode);
  return (
    <article className="knowledge-result" key={item.result_id}>
      <div className="knowledge-result__meta">
        <span><BookOpen size={13} />{providerLabels[item.source_system] ?? item.source_system}</span>
        <span>{sourceTypeLabels[item.source_type] ?? "资料"}</span>
        <span>{systemRecord ? "系统工作记录" : titleMatch ? "标题直接匹配" : "正文中提到"}</span>
      </div>
      <h2>{item.title}</h2>
      {readableHeading(item.heading, item.title) ? <h3>{readableHeading(item.heading, item.title)}</h3> : null}
      <p>{readableExcerpt(item.excerpt)}</p>
      <footer>
        <span>更新时间 {item.modified_at || "未提供"}</span>
        {item.source_url ? (
          <a className="button button--ghost" href={item.source_url} target="_blank" rel="noreferrer">
            打开原始来源<ArrowUpRight size={15} />
          </a>
        ) : <span>原始链接未同步</span>}
      </footer>
    </article>
  );
}

function SearchStatus({ value }: { value: string }) {
  const tone = value === "healthy" || value === "available"
    ? "success"
    : value === "degraded" || value === "partial"
      ? "warning"
      : "critical";
  return <span className={`badge badge--${tone}`}>{statusLabels[value] ?? value}</span>;
}

export function KnowledgeSearchPage() {
  const [params, setParams] = useSearchParams();
  const requestedQuery = (params.get("q") ?? "").trim().slice(0, 120);
  const requestedMatchMode = params.get("match") === "any" ? "any" : "phrase";
  const query = requestedQuery || "Checklist";
  const [draft, setDraft] = useState(requestedQuery);
  useEffect(() => setDraft(requestedQuery), [requestedQuery]);
  const search = useMemo(() => {
    const next = new URLSearchParams();
    next.set("q", query);
    next.set("limit", "20");
    if (requestedMatchMode === "any") next.set("match", "any");
    return `?${next.toString()}`;
  }, [query, requestedMatchMode]);
  const resource = useResource(() => api.knowledgeSearch(search), [search]);
  const data = resource.data ?? EMPTY_SEARCH;
  const normalizedQuery = data.query.trim().toLocaleLowerCase();
  const isChecklistQuery = normalizedQuery === "checklist";
  const isTestRemediationQuery = data.match_mode === "any"
    && normalizedQuery === "emc测试 安规测试 漏电流整改";
  const isReportCertificateQuery = data.match_mode === "any"
    && normalizedQuery === "认证报告 认证证书";
  const isFactoryConsistencyQuery = data.match_mode === "any"
    && normalizedQuery === "审厂 量产一致性";
  const isOriginalCatalogQuery = isTestRemediationQuery
    || isReportCertificateQuery
    || isFactoryConsistencyQuery;
  const titleDirectItems = data.items.filter((item) =>
    titleMatchesQuery(item.title, normalizedQuery, data.match_mode),
  );
  const directItems = isTestRemediationQuery
    ? titleDirectItems.filter(isOpenableTestOriginal)
    : isOriginalCatalogQuery
      ? titleDirectItems.filter(isNonMeetingOriginal)
      : titleDirectItems;
  const directItemIds = new Set(directItems.map((item) => item.result_id));
  const relatedItems = data.items.filter((item) => !directItemIds.has(item.result_id));
  const relatedQueryLabel = data.match_mode === "any"
    ? data.query.split(/\s+/).filter(Boolean).join("”或“")
    : data.query;
  const resultSummary = isChecklistQuery
    ? `${directItems.length} 份 Checklist 原件，另有 ${relatedItems.length} 条相关经验提及`
    : isTestRemediationQuery
      ? `${directItems.length} 份可直接打开的测试或整改原件，另有 ${relatedItems.length} 条相关经验提及`
      : isReportCertificateQuery
        ? `${directItems.length} 份标题明确的认证报告或证书原件，另有 ${relatedItems.length} 条相关经验提及`
        : isFactoryConsistencyQuery
          ? `${directItems.length} 份标题明确的审厂或量产一致性原件，另有 ${relatedItems.length} 条相关经验提及`
          : `找到 ${data.total} 份可继续核对的业务资料`;
  const directGroupEyebrow = isChecklistQuery
    ? "Checklist 原件"
    : isTestRemediationQuery
      ? "测试与整改原件"
      : isReportCertificateQuery
        ? "认证交付原件"
        : isFactoryConsistencyQuery
          ? "审厂与一致性原件"
          : "优先查看";
  const directGroupTitle = isChecklistQuery
    ? "可直接打开的 Checklist"
    : isTestRemediationQuery
      ? "可直接打开的测试方案或整改资料"
      : isReportCertificateQuery
        ? "标题明确的认证报告或证书"
        : isFactoryConsistencyQuery
          ? "可直接打开的审厂或量产一致性资料"
          : "标题直接匹配的资料";
  const relatedGroupTitle = isChecklistQuery
    ? `展开查看提到 Checklist 的相关经验（${relatedItems.length}）`
    : isOriginalCatalogQuery
      ? `展开查看提到“${relatedQueryLabel}”的相关会议与经验（${relatedItems.length}）`
      : `查看正文中提到“${relatedQueryLabel}”的相关经验（${relatedItems.length}）`;
  const missingOriginalCopy = isTestRemediationQuery
    ? {
        title: "尚未找到可直接打开的测试或整改原件",
        body: "会议提及不能替代测试方案、原始记录或已核对的整改资料。",
      }
    : isReportCertificateQuery
      ? {
          title: "尚未找到标题明确的认证报告或证书原件",
          body: "一般测试报告不能替代认证报告或证书。",
        }
      : isFactoryConsistencyQuery
        ? {
            title: "尚未找到标题明确的审厂或量产一致性原件",
            body: "会议提及不能替代审厂准备资料或量产一致性清单。",
          }
        : null;

  function submit(event: FormEvent) {
    event.preventDefault();
    const value = draft.trim().slice(0, 120);
    const next = new URLSearchParams();
    if (value.length >= 2) next.set("q", value);
    setParams(next);
  }

  function useSuggestion(value: string, matchMode: "phrase" | "any" = "phrase") {
    setDraft(value);
    const next = new URLSearchParams({ q: value });
    if (matchMode === "any") next.set("match", "any");
    setParams(next);
  }

  return (
    <div className="page page--wide">
      <PageHeader
        eyebrow="Checklist 与认证经验"
        title="先看已有 Checklist，再找过去怎么做"
        description="直接查看已经沉淀的设计检查、试产验证和认证资料，也可以继续检索测试整改、报告证书、审厂和历史项目经验。"
        action={<Link className="button button--primary" to="/compliance-watch/checklists"><ListChecks size={16} />浏览 Checklist 原件</Link>}
      />

      <div className="knowledge-boundary">
        <ShieldAlert size={19} />
        <div>
          <strong>先复用经验，再确认当前结论</strong>
          <span>历史资料可以告诉你过去怎么做；法规是否适用、整改是否有效和最终签字，仍由当前责任人确认。</span>
        </div>
        <span>浏览不会修改原始资料</span>
      </div>

      <form className="knowledge-search" role="search" onSubmit={submit}>
        <Search size={21} />
        <input
          aria-label="搜索 Checklist 与认证经验"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          minLength={2}
          maxLength={120}
          placeholder="例如：认证要求 Checklist、EMC 测试、整改案例、报告审核"
        />
        <button className="button button--primary" type="submit" disabled={draft.trim().length < 2}>
          搜索
        </button>
      </form>
      <div className="knowledge-suggestions" aria-label="建议检索词">
        <span>建议：</span>
        {["Checklist", "EMC 测试", "整改", "认证报告", "认证证书", "审厂", "量产一致性"].map((item) => (
          <button type="button" onClick={() => useSuggestion(item)} key={item}>{item}</button>
        ))}
      </div>

      {!requestedQuery ? (
        <div className="knowledge-intro experience-intro">
          <FileSearch size={28} />
          <h2>除了 Checklist，还可以找什么？</h2>
          <p>按工作场景继续查测试、整改、报告、证书和审厂经验；下面同时列出当前已经找到的 Checklist。</p>
          <div className="experience-entry-grid">
            {experienceEntries.map(({ title, description, query: entryQuery, matchMode, icon: Icon }) => (
              <button type="button" key={title} onClick={() => useSuggestion(entryQuery, matchMode)}>
                <Icon />
                <span><strong>{title}</strong><small>{description}</small></span>
                <ArrowUpRight />
              </button>
            ))}
          </div>
        </div>
      ) : null}

      {resource.loading ? (
        <LoadingState label="正在查找已有 Checklist 与经验…" />
      ) : resource.error ? (
        <ErrorState error={resource.error} onRetry={resource.refresh} />
      ) : (
        <div className="knowledge-layout">
          <aside className="knowledge-providers" aria-label="资料来源状态">
            <header><Database size={16} />资料来源</header>
            {data.providers.map((provider) => (
              <article key={provider.provider_id}>
                <div>
                  <strong>{providerLabels[provider.provider_id] ?? provider.label}</strong>
                  <small>{provider.result_count} 条业务资料</small>
                  {provider.system_work_record_count ? <small>另有 {provider.system_work_record_count} 条系统记录</small> : null}
                </div>
                <SearchStatus value={provider.status} />
                <SearchStatus value={provider.coverage_status} />
              </article>
            ))}
            <p>如果某个来源暂时不可用，搜索结果可能不完整；你仍可打开已有结果核对原文。</p>
          </aside>

          <section className="knowledge-results">
            <header>
              <div>
                <span>{requestedQuery ? `搜索“${data.query}”` : "当前已有 Checklist"}</span>
                <strong>{resultSummary}</strong>
              </div>
              <SearchStatus value={data.coverage_status} />
            </header>
            {data.items.length || isOriginalCatalogQuery ? (
              <>
                {directItems.length ? (
                  <section className="knowledge-result-group" aria-labelledby="knowledge-direct-heading">
                    <header>
                      <div>
                        <span>{directGroupEyebrow}</span>
                        <strong id="knowledge-direct-heading">{directGroupTitle}（{directItems.length}）</strong>
                      </div>
                    </header>
                    {directItems.map((item) => (
                      <KnowledgeResultCard
                        item={item}
                        query={data.query}
                        matchMode={data.match_mode}
                        key={item.result_id}
                      />
                    ))}
                  </section>
                ) : null}
                {isOriginalCatalogQuery && !directItems.length && missingOriginalCopy ? (
                  <section className="knowledge-result-group" aria-label={`${directGroupEyebrow}清单`}>
                    <header>
                      <div>
                        <span>{directGroupEyebrow}</span>
                        <strong>{directGroupTitle}（0）</strong>
                      </div>
                    </header>
                    <EmptyState
                      title={missingOriginalCopy.title}
                      body={missingOriginalCopy.body}
                    />
                  </section>
                ) : null}
                {relatedItems.length ? (
                  <details
                    className="knowledge-related-results"
                    open={Boolean(requestedQuery) && !isChecklistQuery && !isOriginalCatalogQuery}
                  >
                    <summary>{relatedGroupTitle}</summary>
                    <div>
                      {relatedItems.map((item) => (
                        <KnowledgeResultCard
                          item={item}
                          query={data.query}
                          matchMode={data.match_mode}
                          key={item.result_id}
                        />
                      ))}
                    </div>
                  </details>
                ) : null}
              </>
            ) : (
              <EmptyState
                title={requestedQuery ? "没有找到相关经验" : "当前还没有找到 Checklist"}
                body={requestedQuery ? "可换用产品、市场、测试项目、整改问题或报告类型继续搜索；也可以回到法规检索查当前要求。" : "可输入 Checklist 名称、产品或试产阶段继续查找；系统不会用示例内容冒充真实资料。"}
              />
            )}
            {data.system_work_records.length ? (
              <details className="knowledge-system-results">
                <summary>系统工作记录（{data.system_work_record_total}）</summary>
                <div>
                  <p>自动沉淀的 Codex 工作过程保留供追溯，不计入上方业务资料数量。</p>
                  {data.system_work_records.map((item) => (
                    <KnowledgeResultCard
                      item={item}
                      query={data.query}
                      matchMode={data.match_mode}
                      systemRecord
                      key={item.result_id}
                    />
                  ))}
                </div>
              </details>
            ) : null}
          </section>
        </div>
      )}
    </div>
  );
}
