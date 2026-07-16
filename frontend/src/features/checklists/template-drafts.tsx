import {
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  ClipboardCheck,
  FileCheck2,
  Layers3,
  ShieldCheck,
  UserRoundCog,
} from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, ApiError, formatDate } from "../../api/client";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
} from "../../components/ui";
import { useResource } from "../../hooks/useResource";

export function ChecklistTemplateDraftsPage() {
  const pageSize = 50;
  const [offset, setOffset] = useState(0);
  const resource = useResource(
    () => api.checklistTemplateDrafts(pageSize, offset),
    [offset],
  );
  const data = resource.data;

  return (
    <div className="page checklist-page">
      <PageHeader
        eyebrow="CHECKLIST 模板草稿"
        title="查看人工整理的模板草稿"
        description="这里保存从历史原件逐项核对后整理的本机草稿。先回放内容和适用边界，再由责任人决定后续审核与发布。"
        action={<Link className="button button--secondary" to="/compliance-watch/checklists">从原件开始整理</Link>}
      />

      <section className="checklist-boundary" aria-label="模板草稿边界">
        <ShieldCheck size={21} />
        <div>
          <strong>当前全部是本机草稿</strong>
          <span>没有模板发布、项目副本或执行状态；历史负责人、完成状态和附件也不会从原件带入。</span>
        </div>
        {data ? <span>{data.total} 份草稿</span> : null}
      </section>

      {resource.loading ? (
        <LoadingState label="正在读取模板草稿…" />
      ) : resource.error ? (
        <ErrorState error={resource.error} onRetry={resource.refresh} message="未能读取本机模板草稿。请确认本机服务已启动后重试。" />
      ) : data?.items.length ? (
        <>
          <section className="checklist-template-grid" aria-label="模板草稿列表">
            {data.items.map((draft) => (
              <article className="checklist-template-card" key={draft.draft_id}>
                <header>
                  <span><ClipboardCheck size={18} /></span>
                  <div><small>{draft.intended_stage}</small><h2>{draft.title}</h2></div>
                  <span className="badge badge--warning">草稿</span>
                </header>
                <p>{draft.purpose}</p>
                <dl>
                  <div><dt>检查项</dt><dd>{draft.item_count} 项</dd></div>
                  <div><dt>原件</dt><dd>{draft.source_asset_title}</dd></div>
                  <div><dt>维护角色</dt><dd>{draft.maintainer_role}</dd></div>
                  <div><dt>最近保存</dt><dd>{formatDate(draft.updated_at)}</dd></div>
                </dl>
                <footer>
                  <span>{draft.scope_note}</span>
                  <Link className="route-link" to={`/compliance-watch/checklist-templates/${encodeURIComponent(draft.draft_id)}`}>查看草稿 <ArrowUpRight size={15} /></Link>
                </footer>
              </article>
            ))}
          </section>
          {data.total > data.items.length ? (
            <nav className="pagination" aria-label="模板草稿分页">
              <span>显示 {data.offset + 1}–{data.offset + data.items.length} / {data.total}</span>
              <div>
                <button className="button button--ghost" type="button" disabled={data.offset === 0} onClick={() => setOffset(Math.max(0, data.offset - data.limit))}><ArrowLeft size={14} />上一页</button>
                <button className="button button--ghost" type="button" disabled={data.offset + data.items.length >= data.total} onClick={() => setOffset(data.offset + data.limit)}>下一页<ArrowRight size={14} /></button>
              </div>
            </nav>
          ) : null}
        </>
      ) : (
        <EmptyState
          title="还没有模板草稿"
          body="先打开一份可逐项浏览的 Checklist 原件，筛选并勾选需要保留的检查项，再人工填写用途和适用范围。"
          action={<Link className="button button--primary" to="/compliance-watch/checklists">浏览 Checklist 原件</Link>}
        />
      )}
    </div>
  );
}

export function ChecklistTemplateDraftDetailPage() {
  const { draftId = "" } = useParams();
  const resource = useResource(() => api.checklistTemplateDraft(draftId), [draftId]);
  const data = resource.data;
  const draft = data?.draft;
  return (
    <div className="page checklist-page">
      <Link className="back-link" to="/compliance-watch/checklist-templates"><ArrowLeft size={15} />返回模板草稿</Link>
      <PageHeader
        eyebrow={draft ? `${draft.intended_stage} · 模板草稿` : "CHECKLIST 模板草稿"}
        title={draft?.title ?? "模板草稿"}
        description={draft?.purpose ?? "回放人工整理的检查项、适用范围与维护责任；当前内容尚未发布。"}
        action={draft ? <Link className="button button--secondary" to={`/compliance-watch/checklists/${encodeURIComponent(draft.source_asset_id)}`}>查看来源原件</Link> : undefined}
      />

      {resource.loading ? (
        <LoadingState label="正在读取模板草稿…" />
      ) : resource.error instanceof ApiError && resource.error.status === 404 ? (
        <EmptyState
          title="这份模板草稿不存在"
          body="它可能尚未保存成功，或当前链接已经失效。请返回草稿列表重新选择。"
          action={<Link className="button button--primary" to="/compliance-watch/checklist-templates">返回草稿列表</Link>}
        />
      ) : resource.error ? (
        <ErrorState error={resource.error} onRetry={resource.refresh} message="未能读取这份模板草稿。请返回草稿列表后重试。" />
      ) : data && draft ? (
        <>
          <section className="checklist-boundary" aria-label="草稿使用边界">
            <ShieldCheck size={21} />
            <div>
              <strong>这份内容尚未发布</strong>
              <span>可用于人工核对和后续治理设计；不能直接带入项目、记录执行结果或作为阶段放行依据。</span>
            </div>
            <span>本机草稿</span>
          </section>

          <section className="checklist-template-facts" aria-label="模板草稿概况">
            <article><FileCheck2 /><span>检查项<strong>{draft.item_count} 项</strong></span></article>
            <article><Layers3 /><span>来源原件<strong>{draft.source_asset_title}</strong></span></article>
            <article><UserRoundCog /><span>维护角色<strong>{draft.maintainer_role}</strong></span></article>
          </section>

          <section className="panel checklist-template-scope">
            <div className="panel__header"><div><h2>适用范围与限制</h2><p>后续审核或发布前必须重新确认产品、市场、阶段和专业责任。</p></div></div>
            <p>{draft.scope_note}</p>
            <small>由 {draft.created_by} 于 {formatDate(draft.created_at)} 保存；本机记录人不等于正式审核人或签字人。</small>
          </section>

          <section className="panel checklist-template-items">
            <div className="panel__header"><div><h2>草稿检查项</h2><p>只保留从原件人工选择的领域、模块和检查内容，不包含历史执行状态。</p></div><span className="badge badge--neutral">{draft.item_count} 项</span></div>
            <div className="checklist-template-item-list">
              {data.items.map((item, index) => (
                <article key={item.source_item_id}>
                  <span>{index + 1}</span>
                  <div><small>{item.domain || "未填写领域"} · {item.module || "未填写模块"}</small><strong>{item.check_item || "未填写检查项"}</strong></div>
                </article>
              ))}
            </div>
          </section>

          <section className="checklist-read-note">
            <ShieldCheck size={18} />
            <span>只保存在本机 · 未修改飞书原件 · 未创建项目副本 · 未启用执行</span>
          </section>
        </>
      ) : null}
    </div>
  );
}
