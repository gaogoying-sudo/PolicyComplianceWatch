import {
  ArrowUpRight,
  BookOpen,
  CheckCircle2,
  Database,
  Link2,
  Search,
  ShieldCheck,
} from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import {
  api,
  formatDate,
  type CertificationProjectDetailResponse,
  type CertificationProjectEvidenceRefInput,
  type KnowledgeSearchResponse,
  type StructuredSourceListResponse,
} from "../../api/client";
import { EmptyState, ErrorState, LoadingState } from "../../components/ui";

type EvidenceLink = CertificationProjectDetailResponse["project_evidence"][number];
type SourceMode = CertificationProjectEvidenceRefInput["source_kind"];
type SelectedSource = Pick<
  CertificationProjectEvidenceRefInput,
  "source_kind" | "source_ref" | "source_url" | "source_version" | "label"
>;

const sourceLabels: Record<SourceMode, string> = {
  knowledge: "知识检索",
  structured_source: "结构化飞书来源",
  https: "HTTPS 原始链接",
};

const statusLabels: Record<string, string> = {
  candidate: "候选线索",
  partial: "部分佐证",
  confirmed: "人工确认",
};

function sourceTone(source: EvidenceLink) {
  if (source.evidence_status === "confirmed") return "success";
  if (source.evidence_status === "partial") return "warning";
  return "neutral";
}

export function ProjectEvidenceLinker({
  projectId,
  projectUpdatedAt,
  evidence,
  onChanged,
}: {
  projectId: string;
  projectUpdatedAt: string;
  evidence: EvidenceLink[];
  onChanged: (data: CertificationProjectDetailResponse) => void;
}) {
  const [mode, setMode] = useState<SourceMode>("knowledge");
  const [selected, setSelected] = useState<SelectedSource | null>(null);
  const [query, setQuery] = useState("EMC");
  const [knowledge, setKnowledge] = useState<KnowledgeSearchResponse | null>(null);
  const [structured, setStructured] = useState<StructuredSourceListResponse | null>(null);
  const [sourceLoading, setSourceLoading] = useState(false);
  const [sourceError, setSourceError] = useState<unknown>(null);
  const [url, setUrl] = useState("");
  const [label, setLabel] = useState("");
  const [evidenceStatus, setEvidenceStatus] = useState<
    CertificationProjectEvidenceRefInput["evidence_status"]
  >("candidate");
  const [note, setNote] = useState("");
  const [actor, setActor] = useState("");
  const [reason, setReason] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [pending, setPending] = useState(false);
  const [mutationError, setMutationError] = useState<unknown>(null);
  const [receipt, setReceipt] = useState("");

  useEffect(() => {
    setSelected(null);
    setSourceError(null);
    setMutationError(null);
    setReceipt("");
    setConfirmed(false);
    setEvidenceStatus("candidate");
    setNote("");
    setUrl("");
    setLabel("");
    if (mode === "structured_source" && !structured) void loadStructuredSources();
  }, [mode]); // eslint-disable-line react-hooks/exhaustive-deps

  async function searchKnowledge(event?: FormEvent) {
    event?.preventDefault();
    const cleaned = query.trim().slice(0, 120);
    if (cleaned.length < 2) return;
    setSourceLoading(true);
    setSourceError(null);
    setSelected(null);
    try {
      const params = new URLSearchParams({ q: cleaned, limit: "10" });
      setKnowledge(await api.knowledgeSearch(`?${params.toString()}`));
    } catch (error) {
      setSourceError(error);
    } finally {
      setSourceLoading(false);
    }
  }

  async function loadStructuredSources() {
    setSourceLoading(true);
    setSourceError(null);
    setSelected(null);
    try {
      setStructured(await api.structuredSources("?limit=50"));
    } catch (error) {
      setSourceError(error);
    } finally {
      setSourceLoading(false);
    }
  }

  function chooseKnowledge(item: KnowledgeSearchResponse["items"][number]) {
    setSelected({
      source_kind: "knowledge",
      source_ref: item.source_ref,
      source_url: null,
      source_version: "",
      label: item.title,
    });
    setNote(item.heading ? `定位：${item.heading}` : "");
    setEvidenceStatus("candidate");
    setConfirmed(false);
  }

  function chooseStructured(item: StructuredSourceListResponse["items"][number]) {
    setSelected({
      source_kind: "structured_source",
      source_ref: item.current_version_ref,
      source_url: null,
      source_version: "",
      label: item.display_name,
    });
    setNote(`映射 v${item.current_version}；字段可读不等于业务语义已确认。`);
    setEvidenceStatus("candidate");
    setConfirmed(false);
  }

  function prepareHttps() {
    let parsed: URL;
    try {
      parsed = new URL(url.trim());
    } catch {
      throw new Error("请输入有效的 HTTPS 原始来源链接。");
    }
    if (parsed.protocol !== "https:" || label.trim().length < 2) {
      throw new Error("HTTPS 来源需要有效链接和至少 2 个字符的标签。");
    }
    return {
      source_kind: "https" as const,
      source_ref: "",
      source_url: url.trim(),
      source_version: "",
      label: label.trim(),
    };
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setMutationError(null);
    setReceipt("");
    try {
      const source = mode === "https" ? prepareHttps() : selected;
      if (!source) throw new Error("请先从当前来源中选择一条证据线索。");
      if (!confirmed) throw new Error("请确认已打开或核对所选来源。");
      if (actor.trim().length < 2 || reason.trim().length < 4) {
        throw new Error("需要明确操作人和至少 4 个字符的关联原因。");
      }
      setPending(true);
      const updated = await api.linkCertificationProjectEvidence(projectId, {
        evidence_ref: {
          ...source,
          evidence_status: evidenceStatus,
          note: note.trim(),
        },
        expected_project_updated_at: projectUpdatedAt,
        actor: actor.trim(),
        reason: reason.trim(),
        confirm_source_reviewed: true,
      });
      setReceipt("证据线索已关联到项目范围；Gate、签字和风险状态均未改变");
      setConfirmed(false);
      onChanged(updated);
    } catch (error) {
      setMutationError(error);
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="panel project-evidence-panel">
      <div className="panel__header">
        <div>
          <h2>项目证据线索</h2>
          <p>从既有知识、结构化飞书来源或 HTTPS 原文建立稳定引用；不复制正文，也不自动晋升业务状态。</p>
        </div>
        <span className="badge badge--neutral">{evidence.length} 条</span>
      </div>

      {evidence.length ? (
        <div className="project-evidence-list">
          {evidence.map((item) => (
            <article key={item.evidence_link_id}>
              <div className="project-evidence-list__icon">
                {item.source_kind === "knowledge" ? <BookOpen /> : item.source_kind === "structured_source" ? <Database /> : <Link2 />}
              </div>
              <div>
                <span>{sourceLabels[item.source_kind]}</span>
                <strong>{item.label}</strong>
                <small>{item.note || "未填写补充定位"} · {item.source_version || "当前引用"}</small>
                <small>{item.added_by} · {formatDate(item.created_at)} · {item.reason}</small>
              </div>
              <div className="project-evidence-list__actions">
                <span className={`badge badge--${sourceTone(item)}`}>{statusLabels[item.evidence_status]}</span>
                {item.source_url ? <a href={item.source_url} target="_blank" rel="noreferrer" aria-label={`打开证据 ${item.label}`}><ArrowUpRight /></a> : <span title={item.source_ref}>本机引用</span>}
              </div>
            </article>
          ))}
        </div>
      ) : (
        <EmptyState title="尚未关联项目证据" body="先把证据线索绑定到项目范围，再由责任人在具体 Gate、签字或风险动作中决定是否采用。" />
      )}

      <form className="project-evidence-linker" onSubmit={submit}>
        <header>
          <div><ShieldCheck /><span><strong>人工关联证据</strong><small>稳定引用由服务端核验；本机路径、上游主键和正文不会写入项目库。</small></span></div>
          <span>只写本机 · 外部发送 0</span>
        </header>
        <div className="project-control-tabs" role="group" aria-label="项目证据来源">
          <button type="button" aria-pressed={mode === "knowledge"} className={mode === "knowledge" ? "is-active" : ""} onClick={() => setMode("knowledge")}>知识检索</button>
          <button type="button" aria-pressed={mode === "structured_source"} className={mode === "structured_source" ? "is-active" : ""} onClick={() => setMode("structured_source")}>结构化来源</button>
          <button type="button" aria-pressed={mode === "https"} className={mode === "https" ? "is-active" : ""} onClick={() => setMode("https")}>HTTPS 链接</button>
        </div>

        {mode === "knowledge" ? (
          <div className="project-evidence-source-picker">
            <div className="project-evidence-search">
              <Search />
              <input aria-label="搜索项目证据知识" minLength={2} maxLength={120} value={query} onChange={(event) => setQuery(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); void searchKnowledge(); } }} placeholder="例如：EMC 送测配置" />
              <button className="button button--ghost" type="button" disabled={query.trim().length < 2 || sourceLoading} onClick={() => void searchKnowledge()}>检索</button>
            </div>
            {sourceLoading ? <LoadingState label="正在只读检索知识入口…" /> : sourceError ? <ErrorState error={sourceError} onRetry={() => void searchKnowledge()} /> : knowledge ? (
              knowledge.items.length ? <div className="project-evidence-options">{knowledge.items.map((item) => (
                <button type="button" key={item.source_ref} className={selected?.source_ref === item.source_ref ? "is-selected" : ""} onClick={() => chooseKnowledge(item)}>
                  <span><BookOpen />{item.source_system === "knowledge_hub" ? "Knowledge Hub" : "工作管理"}</span>
                  <strong>{item.title}</strong>
                  <small>{item.excerpt}</small>
                  <em>{selected?.source_ref === item.source_ref ? "已选择" : "选用这条线索"}</em>
                </button>
              ))}</div> : <EmptyState title="没有可见命中" body="请更换检索词；私有群正文和不可安全展示的内容会被排除。" />
            ) : <p className="project-evidence-hint">输入至少两个字符，结果只返回最小脱敏摘录和稳定引用。</p>}
          </div>
        ) : mode === "structured_source" ? (
          <div className="project-evidence-source-picker">
            {sourceLoading ? <LoadingState label="正在读取结构化来源注册表…" /> : sourceError ? <ErrorState error={sourceError} onRetry={() => void loadStructuredSources()} /> : structured ? (
              <div className="project-evidence-options project-evidence-options--structured">{structured.items.map((item) => (
                <button type="button" key={item.current_version_ref} className={selected?.source_ref === item.current_version_ref ? "is-selected" : ""} onClick={() => chooseStructured(item)}>
                  <span><Database />{item.source_kind.toUpperCase()} · 映射 v{item.current_version}</span>
                  <strong>{item.display_name}</strong>
                  <small>{item.coverage_summary}</small>
                  <em>{item.field_snapshot_status === "api_verified" ? "字段合同可读 · 业务未确认" : "仅元数据入口"}</em>
                </button>
              ))}</div>
            ) : null}
          </div>
        ) : (
          <div className="form-grid form-grid--two">
            <label className="form-field"><span>原始来源 HTTPS URL *</span><input type="url" required value={url} onChange={(event) => setUrl(event.target.value)} placeholder="https://…/original-source" /></label>
            <label className="form-field"><span>证据标签 *</span><input required minLength={2} maxLength={300} value={label} onChange={(event) => setLabel(event.target.value)} placeholder="说明该链接证明什么" /></label>
          </div>
        )}

        {selected && mode !== "https" ? <div className="project-evidence-selection"><CheckCircle2 /><span><strong>{selected.label}</strong><small>{sourceLabels[selected.source_kind]} · 稳定引用已选择，提交时由服务端重新核验</small></span></div> : null}
        <div className="form-grid form-grid--two">
          <label className="form-field"><span>引用状态</span><select value={evidenceStatus} onChange={(event) => setEvidenceStatus(event.target.value as typeof evidenceStatus)}><option value="candidate">候选线索</option><option value="partial">部分佐证</option><option value="confirmed">人工确认</option></select><small>该状态只描述引用，不改变 Gate、签字或风险。</small></label>
          <label className="form-field"><span>最小定位备注</span><input maxLength={500} value={note} onChange={(event) => setNote(event.target.value)} placeholder="只写足以复核的范围或定位" /></label>
        </div>
        <div className="form-grid form-grid--two">
          <label className="form-field"><span>操作人 *</span><input required minLength={2} maxLength={120} value={actor} onChange={(event) => setActor(event.target.value)} /><small>本机审计标签，不是 SSO 或电子签名。</small></label>
          <label className="form-field"><span>关联原因 *</span><input required minLength={4} maxLength={1000} value={reason} onChange={(event) => setReason(event.target.value)} /></label>
        </div>
        <label className="project-control-confirm"><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} /><span><strong>我已打开或核对所选来源，并确认只把它作为项目证据线索</strong><small>关联不会批准 Gate、完成技术签字、创建风险或发送通知。</small></span></label>
        {mutationError ? <ErrorState error={mutationError} /> : null}
        {receipt ? <div className="inline-receipt" role="status" aria-live="polite"><CheckCircle2 /><div><strong>{receipt}</strong><span>已写入本机私有库和审计；上游写入 0，外部发送 0。</span></div></div> : null}
        <footer><button className="button button--primary" disabled={pending || !confirmed || (mode !== "https" && !selected)}><Link2 />{pending ? "正在关联…" : "关联到项目范围"}</button><span>最近项目更新 {formatDate(projectUpdatedAt)}</span></footer>
      </form>
    </section>
  );
}
