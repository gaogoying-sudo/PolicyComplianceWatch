import {
  AlertTriangle,
  ArrowLeft,
  ArrowUpRight,
  CheckCircle2,
  ClipboardCheck,
  FileSpreadsheet,
  Filter,
  Save,
  Search,
  ShieldCheck,
} from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  api,
  ApiError,
  type ChecklistAssetCatalogResponse,
  type ChecklistAssetDetailResponse,
  type ChecklistTemplateDraftCreateBody,
} from "../../api/client";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  LocalActorHelp,
  PageHeader,
} from "../../components/ui";
import { useResource } from "../../hooks/useResource";

type ChecklistAsset = ChecklistAssetCatalogResponse["items"][number];
type ChecklistRow = ChecklistAssetDetailResponse["rows"][number];

const availabilityLabels: Record<ChecklistAsset["availability"], string> = {
  ready: "可逐项浏览",
  metadata_only: "只有原始入口",
  needs_review: "需要重新核对",
  unavailable: "暂不可用",
};

const availabilityTones: Record<ChecklistAsset["availability"], string> = {
  ready: "success",
  metadata_only: "neutral",
  needs_review: "warning",
  unavailable: "critical",
};

function dateOnly(value?: string | null) {
  return value && /^\d{4}-\d{2}-\d{2}/.test(value) ? value.slice(0, 10) : "尚未核对";
}

function SourceLink({ url, label = "打开飞书原件" }: { url?: string | null; label?: string }) {
  if (!url) return null;
  return (
    <a href={url} target="_blank" rel="noreferrer" className="route-link">
      {label}<ArrowUpRight size={15} aria-hidden="true" />
    </a>
  );
}

function AssetCard({ asset }: { asset: ChecklistAsset }) {
  return (
    <article className="checklist-asset-card">
      <header>
        <span className="checklist-asset-card__icon"><FileSpreadsheet size={20} /></span>
        <div>
          <span>{asset.stage}</span>
          <h2>{asset.title}</h2>
        </div>
        <span className={`badge badge--${availabilityTones[asset.availability]}`}>
          {availabilityLabels[asset.availability]}
        </span>
      </header>
      <p>{asset.availability_reason}</p>
      <dl className="checklist-asset-facts">
        <div>
          <dt>检查项</dt>
          <dd>{asset.expected_item_count ? `历史骨架 ${asset.expected_item_count} 项` : "尚未形成逐项结构"}</dd>
        </div>
        <div>
          <dt>最近核对</dt>
          <dd>{dateOnly(asset.source_checked_at)}</dd>
        </div>
      </dl>
      <p className="checklist-asset-card__relationship">{asset.relationship_note}</p>
      <footer>
        <SourceLink url={asset.source_url} />
        {asset.row_browsing_available ? (
          <Link className="button button--primary" to={`/compliance-watch/checklists/${encodeURIComponent(asset.asset_id)}`}>
            浏览检查项
          </Link>
        ) : null}
      </footer>
    </article>
  );
}

export function ChecklistAssetsPage() {
  const resource = useResource(() => api.checklistAssets(), []);
  const data = resource.data;

  return (
    <div className="page checklist-page">
      <PageHeader
        eyebrow="CHECKLIST 原件"
        title="直接浏览已有 Checklist"
        description="这里固定收录已核对的历史原件。先看真实检查项，再决定是否值得人工整理成模板。"
      />

      <section className="checklist-boundary" aria-label="使用边界">
        <ShieldCheck size={21} />
        <div>
          <strong>查看和筛选不会修改飞书原文</strong>
          <span>这些资料仍是历史原件，不会被自动升级为正式模板，也不会自动带入认证项目。</span>
        </div>
        {data ? <span>{data.summary.row_browsable} 份可逐项浏览</span> : null}
      </section>

      {resource.loading ? (
        <LoadingState label="正在读取 Checklist 原件目录…" />
      ) : resource.error ? (
        <ErrorState
          error={resource.error}
          onRetry={resource.refresh}
          message="未能读取 Checklist 原件目录。请确认本机服务已启动后重试。"
        />
      ) : data ? (
        <section className="checklist-assets-grid" aria-label="Checklist 原件目录">
          {data.items.map((asset) => <AssetCard asset={asset} key={asset.asset_id} />)}
        </section>
      ) : null}
    </div>
  );
}

function rowMatches(
  row: ChecklistRow,
  query: string,
  domain: string,
  module: string,
  status: string,
) {
  if (domain && row.domain !== domain) return false;
  if (module && row.module !== module) return false;
  if (status === "__blank__" && row.completion_status) return false;
  if (status && status !== "__blank__" && row.completion_status !== status) return false;
  if (!query) return true;
  const haystack = [
    row.domain,
    row.module,
    row.owner,
    row.preparation_item,
    row.completion_detail,
    row.completion_status,
  ].join(" ").toLocaleLowerCase();
  return haystack.includes(query.toLocaleLowerCase());
}

function ChecklistRows({ detail }: { detail: ChecklistAssetDetailResponse }) {
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [domain, setDomain] = useState("");
  const [module, setModule] = useState("");
  const [status, setStatus] = useState("");
  const [draftOpen, setDraftOpen] = useState(false);
  const [selectedItemIds, setSelectedItemIds] = useState<string[]>([]);
  const [title, setTitle] = useState("");
  const [purpose, setPurpose] = useState("");
  const [intendedStage, setIntendedStage] = useState(detail.asset.stage);
  const [scopeNote, setScopeNote] = useState("");
  const [maintainerRole, setMaintainerRole] = useState("");
  const [actor, setActor] = useState("");
  const [reason, setReason] = useState("");
  const [itemsReviewed, setItemsReviewed] = useState(false);
  const [draftBoundaryAcknowledged, setDraftBoundaryAcknowledged] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const filtered = useMemo(
    () => detail.rows.filter((row) => rowMatches(row, query.trim(), domain, module, status)),
    [detail.rows, domain, module, query, status],
  );
  const draftReady = Boolean(
    detail.summary.item_count_matches_expected
    && detail.receipt.content_fingerprint,
  );

  function invalidateConfirmations() {
    setItemsReviewed(false);
    setDraftBoundaryAcknowledged(false);
    setError(null);
  }

  function toggleItem(itemId: string) {
    setSelectedItemIds((current) => current.includes(itemId)
      ? current.filter((candidate) => candidate !== itemId)
      : [...current, itemId]);
    invalidateConfirmations();
  }

  function selectFiltered() {
    setSelectedItemIds((current) => Array.from(new Set([
      ...current,
      ...filtered.map((row) => row.item_id),
    ])));
    invalidateConfirmations();
  }

  function clearSelected() {
    setSelectedItemIds([]);
    invalidateConfirmations();
  }

  async function saveTemplateDraft(event: FormEvent) {
    event.preventDefault();
    const sourceContentFingerprint = detail.receipt.content_fingerprint;
    if (!sourceContentFingerprint || !selectedItemIds.length) return;
    setPending(true);
    setError(null);
    try {
      const body: ChecklistTemplateDraftCreateBody = {
        source_content_fingerprint: sourceContentFingerprint,
        selected_item_ids: selectedItemIds,
        title,
        purpose,
        intended_stage: intendedStage,
        scope_note: scopeNote,
        maintainer_role: maintainerRole,
        actor,
        reason,
        confirm_selected_items_reviewed: true,
        acknowledge_draft_only: true,
      };
      const created = await api.createChecklistTemplateDraft(detail.asset.asset_id, body);
      navigate(`/compliance-watch/checklist-templates/${encodeURIComponent(created.draft.draft_id)}`);
    } catch (reasonCaught) {
      setError(reasonCaught);
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="checklist-browser" aria-labelledby="checklist-items-heading">
      <header className="checklist-browser__header">
        <div>
          <span>历史原件内容</span>
          <h2 id="checklist-items-heading">检查项（{filtered.length} / {detail.summary.total_items}）</h2>
        </div>
        <div className="checklist-browser__actions">
          <span>本次只读查看</span>
          <button
            className="button button--secondary"
            type="button"
            disabled={!draftReady}
            onClick={() => {
              setDraftOpen((current) => !current);
              setError(null);
            }}
          ><ClipboardCheck size={15} />{draftOpen ? "收起模板整理" : "整理模板草稿"}</button>
        </div>
      </header>

      {draftOpen ? (
        <form className="checklist-template-builder" onSubmit={saveTemplateDraft}>
          <header>
            <div>
              <strong>从当前原件人工整理模板草稿</strong>
              <span>已选 {selectedItemIds.length} 项。草稿只复制领域、模块和检查项；历史负责人、完成情况、状态与附件不会带入。</span>
            </div>
            <div>
              <button className="button button--ghost" type="button" onClick={selectFiltered}>选择当前筛选</button>
              <button className="button button--ghost" type="button" disabled={!selectedItemIds.length} onClick={clearSelected}>清空选择</button>
            </div>
          </header>
          <div className="checklist-template-builder__fields">
            <label className="form-field">
              <span>模板草稿名称 *</span>
              <input required minLength={4} maxLength={160} value={title} onChange={(event) => { setTitle(event.target.value); invalidateConfirmations(); }} placeholder="例如：DVT 送测准备模板草稿" />
            </label>
            <label className="form-field">
              <span>适用阶段 *</span>
              <input required minLength={2} maxLength={80} value={intendedStage} onChange={(event) => { setIntendedStage(event.target.value); invalidateConfirmations(); }} />
            </label>
            <label className="form-field checklist-template-builder__wide">
              <span>用途 *</span>
              <textarea required minLength={8} maxLength={1200} value={purpose} onChange={(event) => { setPurpose(event.target.value); invalidateConfirmations(); }} placeholder="说明这份草稿准备解决什么工作任务" />
            </label>
            <label className="form-field checklist-template-builder__wide">
              <span>适用范围与限制 *</span>
              <textarea required minLength={8} maxLength={1200} value={scopeNote} onChange={(event) => { setScopeNote(event.target.value); invalidateConfirmations(); }} placeholder="说明产品、市场、项目阶段或需要重新确认的边界" />
            </label>
            <label className="form-field">
              <span>模板维护角色 *</span>
              <input required minLength={2} maxLength={160} value={maintainerRole} onChange={(event) => { setMaintainerRole(event.target.value); invalidateConfirmations(); }} placeholder="例如：认证运营与 EMC 责任人" />
            </label>
            <label className="form-field">
              <span>本机记录人 *</span>
              <input required minLength={2} maxLength={120} value={actor} onChange={(event) => { setActor(event.target.value); invalidateConfirmations(); }} />
              <LocalActorHelp />
            </label>
            <label className="form-field checklist-template-builder__wide">
              <span>本次整理原因 *</span>
              <textarea required minLength={4} maxLength={1000} value={reason} onChange={(event) => { setReason(event.target.value); invalidateConfirmations(); }} placeholder="说明为何选择这些检查项，以及已经核对到什么范围" />
            </label>
          </div>
          <div className="checklist-template-builder__confirmations">
            <label><input type="checkbox" checked={itemsReviewed} onChange={(event) => setItemsReviewed(event.target.checked)} /><span>我已逐项核对当前原件与所选检查项。</span></label>
            <label><input type="checkbox" checked={draftBoundaryAcknowledged} onChange={(event) => setDraftBoundaryAcknowledged(event.target.checked)} /><span>我确认本次只保存本机模板草稿，不代表模板已发布、项目已执行或阶段已放行。</span></label>
          </div>
          {error ? (
            <ErrorState
              error={error}
              message="未能保存模板草稿。原件可能已变化或暂时无法读取，请刷新页面后重新核对并选择检查项。"
            />
          ) : null}
          <footer>
            <span>提交时会再次读取原件；原件内容变化后必须刷新并重新选择。</span>
            <button className="button button--primary" type="submit" disabled={pending || !selectedItemIds.length || !itemsReviewed || !draftBoundaryAcknowledged}><Save size={15} />{pending ? "正在保存…" : "保存模板草稿"}</button>
          </footer>
        </form>
      ) : null}

      <div className="checklist-filters" aria-label="筛选检查项">
        <label className="checklist-search-field">
          <span>搜索检查项</span>
          <div><Search size={16} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="输入模块、负责人或准备项" /></div>
        </label>
        <label>
          <span>领域</span>
          <select value={domain} onChange={(event) => setDomain(event.target.value)}>
            <option value="">全部领域</option>
            {detail.summary.domains.map((value) => <option value={value} key={value}>{value}</option>)}
          </select>
        </label>
        <label>
          <span>模块</span>
          <select value={module} onChange={(event) => setModule(event.target.value)}>
            <option value="">全部模块</option>
            {detail.summary.modules.map((value) => <option value={value} key={value}>{value}</option>)}
          </select>
        </label>
        <label>
          <span>完成状态</span>
          <select value={status} onChange={(event) => setStatus(event.target.value)}>
            <option value="">全部状态</option>
            {detail.summary.status_values.map((value) => <option value={value} key={value}>{value}</option>)}
            {detail.summary.blank_status_count ? <option value="__blank__">尚未填写</option> : null}
          </select>
        </label>
        {(query || domain || module || status) ? (
          <button type="button" className="button button--ghost" onClick={() => {
            setQuery("");
            setDomain("");
            setModule("");
            setStatus("");
          }}><Filter size={15} />清除筛选</button>
        ) : null}
      </div>

      {filtered.length ? (
        <div className="checklist-table-wrap">
          <table className="checklist-table">
            <thead>
              <tr>
                <th scope="col">{draftOpen ? "选择 / 序号" : "序号"}</th>
                <th scope="col">领域 / 模块</th>
                <th scope="col">负责人</th>
                <th scope="col">准备项</th>
                <th scope="col">完成情况</th>
                <th scope="col">状态</th>
                <th scope="col">附件</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((row) => (
                <tr key={row.item_id}>
                  <td>{draftOpen ? <label className="checklist-row-select"><input type="checkbox" aria-label={`选择检查项 ${row.position}`} checked={selectedItemIds.includes(row.item_id)} onChange={() => toggleItem(row.item_id)} /><span>{row.position}</span></label> : row.position}</td>
                  <td><strong>{row.domain || "未填写领域"}</strong><span>{row.module || "未填写模块"}</span></td>
                  <td>{row.owner || "待确认"}</td>
                  <td>{row.preparation_item || "未填写准备项"}</td>
                  <td>{row.completion_detail || "尚未填写"}</td>
                  <td><span className={`checklist-status ${row.completion_status ? "" : "checklist-status--blank"}`}>{row.completion_status || "尚未填写"}</span></td>
                  <td>{row.attachment_or_link || "无"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <EmptyState title="当前筛选没有匹配项" body="可清除部分筛选条件，或换一个关键词继续查找。" />
      )}
    </section>
  );
}

export function ChecklistAssetDetailPage() {
  const { assetId = "" } = useParams();
  const resource = useResource(() => api.checklistAsset(assetId), [assetId]);
  const data = resource.data;
  const warningSet = new Set(data?.summary.warnings ?? []);

  return (
    <div className="page checklist-page">
      <Link className="back-link" to="/compliance-watch/checklists"><ArrowLeft size={15} />返回 Checklist 原件</Link>
      <PageHeader
        eyebrow={data?.asset.stage ?? "CHECKLIST 原件"}
        title={data?.asset.title ?? "Checklist 原件"}
        description="浏览历史检查项并按领域、模块和状态筛选；当前内容不会自动变成正式模板或项目执行结论。"
        action={<SourceLink url={data?.asset.source_url} />}
      />

      {resource.loading ? (
        <LoadingState label="正在只读读取历史检查项…" />
      ) : resource.error instanceof ApiError && resource.error.status === 404 ? (
        <EmptyState
          title="这份 Checklist 原件不存在"
          body="它可能已从固定资料目录移除，或当前链接已经失效。请返回原件目录重新选择。"
          action={<Link className="button button--primary" to="/compliance-watch/checklists">返回原件目录</Link>}
        />
      ) : resource.error ? (
        <ErrorState
          error={resource.error}
          onRetry={resource.refresh}
          message="未能读取这份 Checklist。请确认本机飞书读取工具、资料权限和本机服务后重试；原件不会被修改。"
        />
      ) : data ? (
        <>
          <section className="checklist-detail-summary" aria-label="原件概况">
            <article><CheckCircle2 /><span>本次读取<strong>{data.summary.total_items} 项</strong></span></article>
            <article><FileSpreadsheet /><span>已填写状态<strong>{data.summary.filled_status_count} 项</strong></span></article>
            <article><AlertTriangle /><span>尚未填写状态<strong>{data.summary.blank_status_count} 项</strong></span></article>
          </section>

          {warningSet.has("item_count_changed") ? (
            <div className="checklist-warning" role="alert"><AlertTriangle /><span><strong>检查项数量与已核对骨架不一致</strong>请先回原件核对新增、删除或空行，再决定是否继续使用。</span></div>
          ) : null}
          {warningSet.has("status_values_unfilled") ? (
            <div className="checklist-warning" role="status"><AlertTriangle /><span><strong>这份原件的完成状态尚未填写</strong>可以参考检查项结构，但不能据此判断执行进度或完成情况。</span></div>
          ) : null}

          {data.asset.row_browsing_available ? (
            <ChecklistRows detail={data} />
          ) : (
            <EmptyState
              title="这份原件暂时不能逐项浏览"
              body={data.asset.availability_reason}
              action={<SourceLink url={data.asset.source_url} label="回飞书查看原件" />}
            />
          )}

          <section className="checklist-read-note">
            <ShieldCheck size={18} />
            <span>读取于 {dateOnly(data.receipt.read_at)} · 查看不改原文 · 附件内容请回飞书原件核对</span>
          </section>
        </>
      ) : null}
    </div>
  );
}
