import {
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  ClipboardCheck,
  FileCheck2,
  GitBranch,
  Layers3,
  Lightbulb,
  ShieldCheck,
  UserRoundCog,
} from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  api,
  ApiError,
  formatDate,
  type ChecklistTemplateDraftDetailResponse,
  type ChecklistTemplateDetailResponse,
  type ChecklistRetrospectiveReviewBody,
  type ChecklistTemplateReviewBody,
  type ChecklistTemplateRevisionDraftCreateBody,
} from "../../api/client";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  LocalActorHelp,
  PageHeader,
} from "../../components/ui";
import { useResource } from "../../hooks/useResource";

const reviewStatusLabels = {
  unreviewed: "待审核",
  approved: "已发布",
  changes_requested: "需要重整",
} as const;

export function ChecklistTemplateDraftsPage() {
  const pageSize = 50;
  const [draftOffset, setDraftOffset] = useState(0);
  const [templateOffset, setTemplateOffset] = useState(0);
  const drafts = useResource(
    () => api.checklistTemplateDrafts(pageSize, draftOffset),
    [draftOffset],
  );
  const templates = useResource(
    () => api.checklistTemplates(pageSize, templateOffset),
    [templateOffset],
  );
  const draftData = drafts.data;
  const templateData = templates.data;

  return (
    <div className="page checklist-page">
      <PageHeader
        eyebrow="CHECKLIST 模板"
        title="管理已发布模板和待审草稿"
        description="先从历史原件逐项整理草稿，再由责任角色回放全部内容并留下审核决定。只有批准后形成的固定版本才能进入后续项目副本。"
        action={<Link className="button button--secondary" to="/compliance-watch/checklists">从原件开始整理</Link>}
      />

      <section className="checklist-boundary" aria-label="模板治理边界">
        <ShieldCheck size={21} />
        <div>
          <strong>发布版本固定，不会跟随原件静默变化</strong>
          <span>本机审核记录不等于身份验证、技术签字或 Gate 批准；当前仍没有项目副本和执行状态。</span>
        </div>
        {templateData && draftData ? <span>{templateData.total} 份已发布 · {draftData.total} 份草稿</span> : null}
      </section>

      <section className="checklist-template-section" aria-labelledby="published-template-title">
        <header className="checklist-template-section__header">
          <div><h2 id="published-template-title">已发布模板</h2><p>每张卡片对应一个固定版本；后续更新不会覆盖当前版本。</p></div>
          {templateData ? <span className="badge badge--success">{templateData.total} 份</span> : null}
        </header>
        {templates.loading ? (
          <LoadingState label="正在读取已发布模板…" />
        ) : templates.error ? (
          <ErrorState error={templates.error} onRetry={templates.refresh} message="未能读取已发布模板。请确认本机服务已启动后重试。" />
        ) : templateData?.items.length ? (
          <>
            <section className="checklist-template-grid" aria-label="已发布模板列表">
              {templateData.items.map((template) => (
                <article className="checklist-template-card checklist-template-card--published" key={template.template_id}>
                  <header>
                    <span><FileCheck2 size={18} /></span>
                    <div><small>{template.intended_stage}</small><h2>{template.title}</h2></div>
                    <span className="badge badge--success">已发布 v{template.version_no}</span>
                  </header>
                  <p>{template.purpose}</p>
                  <dl>
                    <div><dt>检查项</dt><dd>{template.item_count} 项</dd></div>
                    <div><dt>来源原件</dt><dd>{template.source_asset_title}</dd></div>
                    <div><dt>维护角色</dt><dd>{template.maintainer_role}</dd></div>
                    <div><dt>发布时间</dt><dd>{formatDate(template.published_at)}</dd></div>
                  </dl>
                  <footer>
                    <span>{template.scope_note}</span>
                    <Link className="route-link" to={`/compliance-watch/checklist-templates/published/${encodeURIComponent(template.template_version_id)}`}>查看固定版本 <ArrowUpRight size={15} /></Link>
                  </footer>
                </article>
              ))}
            </section>
            {templateData.total > templateData.items.length ? (
              <nav className="pagination" aria-label="已发布模板分页">
                <span>显示 {templateData.offset + 1}–{templateData.offset + templateData.items.length} / {templateData.total}</span>
                <div>
                  <button className="button button--ghost" type="button" disabled={templateData.offset === 0} onClick={() => setTemplateOffset(Math.max(0, templateData.offset - templateData.limit))}><ArrowLeft size={14} />上一页</button>
                  <button className="button button--ghost" type="button" disabled={templateData.offset + templateData.items.length >= templateData.total} onClick={() => setTemplateOffset(templateData.offset + templateData.limit)}>下一页<ArrowRight size={14} /></button>
                </div>
              </nav>
            ) : null}
          </>
        ) : (
          <EmptyState title="还没有已发布模板" body="先打开下方待审草稿，逐项回放检查内容和适用范围，再由责任角色决定批准发布或要求重新整理。" />
        )}
      </section>

      <section className="checklist-template-section" aria-labelledby="draft-template-title">
        <header className="checklist-template-section__header">
          <div><h2 id="draft-template-title">模板草稿与审核记录</h2><p>草稿和审核决定都不可覆盖；要求修改时需要从当前原件另建草稿。</p></div>
          {draftData ? <span className="badge badge--neutral">{draftData.total} 份</span> : null}
        </header>
        {drafts.loading ? (
          <LoadingState label="正在读取模板草稿…" />
        ) : drafts.error ? (
          <ErrorState error={drafts.error} onRetry={drafts.refresh} message="未能读取本机模板草稿。请确认本机服务已启动后重试。" />
        ) : draftData?.items.length ? (
          <>
            <section className="checklist-template-grid" aria-label="模板草稿列表">
              {draftData.items.map((draft) => (
                <article className="checklist-template-card" key={draft.draft_id}>
                  <header>
                    <span><ClipboardCheck size={18} /></span>
                    <div><small>{draft.intended_stage}</small><h2>{draft.title}</h2></div>
                    <span className={`badge ${draft.review_status === "approved" ? "badge--success" : "badge--warning"}`}>{reviewStatusLabels[draft.review_status]}</span>
                  </header>
                  <p>{draft.purpose}</p>
                  <dl>
                    <div><dt>检查项</dt><dd>{draft.item_count} 项</dd></div>
                    <div><dt>原件</dt><dd>{draft.source_asset_title}</dd></div>
                    <div><dt>维护角色</dt><dd>{draft.maintainer_role}</dd></div>
                    <div><dt>保存时间</dt><dd>{formatDate(draft.updated_at)}</dd></div>
                  </dl>
                  <footer>
                    <span>{draft.scope_note}</span>
                    <Link className="route-link" to={`/compliance-watch/checklist-templates/${encodeURIComponent(draft.draft_id)}`}>查看草稿与审核 <ArrowUpRight size={15} /></Link>
                  </footer>
                </article>
              ))}
            </section>
            {draftData.total > draftData.items.length ? (
              <nav className="pagination" aria-label="模板草稿分页">
                <span>显示 {draftData.offset + 1}–{draftData.offset + draftData.items.length} / {draftData.total}</span>
                <div>
                  <button className="button button--ghost" type="button" disabled={draftData.offset === 0} onClick={() => setDraftOffset(Math.max(0, draftData.offset - draftData.limit))}><ArrowLeft size={14} />上一页</button>
                  <button className="button button--ghost" type="button" disabled={draftData.offset + draftData.items.length >= draftData.total} onClick={() => setDraftOffset(draftData.offset + draftData.limit)}>下一页<ArrowRight size={14} /></button>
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
      </section>
    </div>
  );
}

function ChecklistTemplateReviewPanel({
  data,
  onReplace,
}: {
  data: ChecklistTemplateDraftDetailResponse;
  onReplace: (next: ChecklistTemplateDraftDetailResponse) => void;
}) {
  const [decision, setDecision] = useState<ChecklistTemplateReviewBody["decision"]>("approved");
  const [reviewer, setReviewer] = useState("");
  const [reviewerRole, setReviewerRole] = useState("");
  const [reason, setReason] = useState("");
  const [contentReviewed, setContentReviewed] = useState(false);
  const [boundaryAcknowledged, setBoundaryAcknowledged] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);

  function resetConfirmations() {
    setContentReviewed(false);
    setBoundaryAcknowledged(false);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (
      pending
      || reviewer.trim().length < 2
      || reviewerRole.trim().length < 2
      || reason.trim().length < 8
      || !contentReviewed
      || !boundaryAcknowledged
    ) {
      return;
    }
    setPending(true);
    setError(null);
    try {
      const body: ChecklistTemplateReviewBody = {
        draft_version_id: data.review_state.draft_version_id,
        draft_content_hash: data.review_state.draft_content_hash,
        decision,
        reviewer,
        reviewer_role: reviewerRole,
        reason,
        confirm_content_and_scope_reviewed: contentReviewed,
        acknowledge_publication_boundary: boundaryAcknowledged,
      };
      const updated = await api.reviewChecklistTemplateDraft(data.draft.draft_id, body);
      onReplace(updated);
    } catch (caught) {
      setError(caught);
    } finally {
      setPending(false);
    }
  }

  const ready = reviewer.trim().length >= 2
    && reviewerRole.trim().length >= 2
    && reason.trim().length >= 8
    && contentReviewed
    && boundaryAcknowledged;
  const revision = data.draft.draft_kind === "retrospective_revision";
  const publishVersion = revision ? (data.draft.base_template_version_no ?? 0) + 1 : 1;

  return (
    <section className="panel checklist-template-review" aria-labelledby="checklist-template-review-title">
      <div className="panel__header"><div><h2 id="checklist-template-review-title">责任角色审核</h2><p>{revision ? "提交前服务端会重核基线版本、已批准建议与完整修订结果；任何链路变化都会阻断。" : "提交前服务端会重新只读原件；任何内容变化都会阻断本次决定。"}</p></div><span className="badge badge--warning">待审核</span></div>
      <form onSubmit={submit}>
        <div className="checklist-template-review__fields">
          <label className="form-field"><span>审核决定 *</span><select value={decision} onChange={(event) => { setDecision(event.target.value as ChecklistTemplateReviewBody["decision"]); resetConfirmations(); }}><option value="approved">批准并发布固定 v{publishVersion}</option><option value="changes_requested">要求重新整理草稿</option></select></label>
          <label className="form-field"><span>责任角色 *</span><input required minLength={2} maxLength={160} value={reviewerRole} onChange={(event) => { setReviewerRole(event.target.value); resetConfirmations(); }} placeholder="例如：认证模板责任人" /></label>
          <label className="form-field"><span>本机审核人标签 *</span><input required minLength={2} maxLength={120} value={reviewer} onChange={(event) => { setReviewer(event.target.value); resetConfirmations(); }} /><LocalActorHelp /></label>
          <label className="form-field checklist-template-review__wide"><span>审核理由 *</span><textarea required minLength={8} maxLength={1000} rows={4} value={reason} onChange={(event) => { setReason(event.target.value); resetConfirmations(); }} placeholder={decision === "approved" ? "说明已核对的用途、范围和检查项，以及为什么可以发布。" : "说明需要重新整理的范围或检查项。"} /></label>
        </div>
        <div className="checklist-template-builder__confirmations">
          <label><input type="checkbox" checked={contentReviewed} onChange={(event) => setContentReviewed(event.target.checked)} /><span>我已回放并核对全部检查项、用途、适用阶段、范围限制{revision ? "和已批准复盘建议" : ""}。</span></label>
          <label><input type="checkbox" checked={boundaryAcknowledged} onChange={(event) => setBoundaryAcknowledged(event.target.checked)} /><span>我理解该决定不可覆盖；批准只发布本机固定模板版本，既有项目副本不变，也不等于身份验证、技术签字、Gate 批准或项目执行。</span></label>
        </div>
        {error ? <ErrorState error={error} message="未能记录模板审核。原件或草稿可能已变化，请刷新页面后重新核对；若已有审核决定，请回放现有结果。" /> : null}
        <footer><span>只写本机私有库与最小审计，不修改飞书、不创建或改写项目副本、不发送消息。</span><button className="button button--primary" type="submit" disabled={pending || !ready}>{pending ? "正在重新核对…" : decision === "approved" ? `批准并发布 v${publishVersion}` : "记录需要重新整理"}</button></footer>
      </form>
    </section>
  );
}

function ChecklistRetrospectiveLoop({
  template,
}: {
  template: ChecklistTemplateDetailResponse["template"];
}) {
  const navigate = useNavigate();
  const resource = useResource(
    () => api.checklistTemplateRetrospectives(template.template_id),
    [template.template_id, template.template_version_id],
  );
  const [reviewingId, setReviewingId] = useState("");
  const [decision, setDecision] = useState<ChecklistRetrospectiveReviewBody["decision"]>("approved");
  const [reviewer, setReviewer] = useState("");
  const [reviewerRole, setReviewerRole] = useState("");
  const [reviewReason, setReviewReason] = useState("");
  const [suggestionReviewed, setSuggestionReviewed] = useState(false);
  const [reviewBoundaryAcknowledged, setReviewBoundaryAcknowledged] = useState(false);
  const [reviewPending, setReviewPending] = useState(false);
  const [reviewError, setReviewError] = useState<unknown>(null);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [revisionActor, setRevisionActor] = useState("");
  const [revisionReason, setRevisionReason] = useState("");
  const [revisionReviewed, setRevisionReviewed] = useState(false);
  const [copiesAcknowledged, setCopiesAcknowledged] = useState(false);
  const [revisionPending, setRevisionPending] = useState(false);
  const [revisionError, setRevisionError] = useState<unknown>(null);
  const data = resource.data;
  const isCurrentTemplateVersion = data?.current_template_version_id === template.template_version_id;
  const available = useMemo(
    () => (data?.items ?? []).filter((suggestion) => (
      suggestion.review_status === "approved"
      && suggestion.consumed_draft_id === null
      && suggestion.template_version_id === template.template_version_id
    )),
    [data?.items, template.template_version_id],
  );

  function resetReviewConfirmations() {
    setSuggestionReviewed(false);
    setReviewBoundaryAcknowledged(false);
    setReviewError(null);
  }

  function beginReview(suggestionId: string) {
    setReviewingId(suggestionId);
    setDecision("approved");
    setReviewer("");
    setReviewerRole("");
    setReviewReason("");
    resetReviewConfirmations();
  }

  async function submitReview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const suggestion = data?.items.find((item) => item.suggestion_id === reviewingId);
    if (!suggestion || reviewPending || reviewer.trim().length < 2 || reviewerRole.trim().length < 2 || reviewReason.trim().length < 8 || !suggestionReviewed || !reviewBoundaryAcknowledged) return;
    setReviewPending(true);
    setReviewError(null);
    try {
      await api.reviewChecklistRetrospectiveSuggestion(suggestion.suggestion_id, {
        suggestion_content_hash: suggestion.content_hash,
        decision,
        reviewer: reviewer.trim(),
        reviewer_role: reviewerRole.trim(),
        reason: reviewReason.trim(),
        confirm_suggestion_and_evidence_reviewed: true,
        acknowledge_review_does_not_publish_template: true,
      });
      setReviewingId("");
      resource.refresh();
    } catch (caught) {
      setReviewError(caught);
    } finally {
      setReviewPending(false);
    }
  }

  function toggleSuggestion(id: string) {
    setSelectedIds((current) => current.includes(id) ? current.filter((item) => item !== id) : [...current, id]);
    setRevisionReviewed(false);
    setCopiesAcknowledged(false);
    setRevisionError(null);
  }

  async function createRevision(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedIds.length || revisionPending || revisionActor.trim().length < 2 || revisionReason.trim().length < 4 || !revisionReviewed || !copiesAcknowledged) return;
    setRevisionPending(true);
    setRevisionError(null);
    try {
      const body: ChecklistTemplateRevisionDraftCreateBody = {
        base_template_version_id: template.template_version_id,
        approved_suggestion_ids: selectedIds,
        actor: revisionActor.trim(),
        reason: revisionReason.trim(),
        confirm_approved_suggestions_and_result_reviewed: true,
        acknowledge_existing_project_copies_unchanged: true,
      };
      const draft = await api.createChecklistTemplateRevisionDraft(template.template_id, body);
      navigate(`/compliance-watch/checklist-templates/${encodeURIComponent(draft.draft.draft_id)}`);
    } catch (caught) {
      setRevisionError(caught);
    } finally {
      setRevisionPending(false);
    }
  }

  return (
    <section className="panel checklist-retrospective-loop" aria-labelledby="checklist-retrospective-title">
      <div className="panel__header"><div><h2 id="checklist-retrospective-title">项目经验回流</h2><p>项目执行只能提出证据绑定建议；模板责任人先审核建议，再人工选择已批准建议形成连续修订草稿。</p></div>{data ? <span className="badge badge--neutral">{data.total} 条</span> : null}</div>
      {resource.loading ? <LoadingState label="正在读取项目复盘建议…" /> : resource.error ? <ErrorState error={resource.error} onRetry={resource.refresh} message="未能读取这份模板的项目复盘建议。模板内容没有发生变化。" /> : data?.items.length ? (
        <div className="checklist-retrospective-loop__content">
          <div className="checklist-retrospective-list">
            {data.items.map((suggestion) => (
              <article key={suggestion.suggestion_id} className={suggestion.review_status === "approved" ? "is-approved" : suggestion.review_status === "changes_requested" ? "is-rejected" : ""}>
                <header><span><Lightbulb size={16} /></span><div><small>项目执行 v{suggestion.execution_version_no} · 模板 v{suggestion.template_version_no}</small><strong>{suggestion.suggestion_type === "update_item" ? "修改检查项" : suggestion.suggestion_type === "remove_item" ? "删除检查项" : "新增关联检查项"}</strong></div><span className={`badge ${suggestion.review_status === "approved" ? "badge--success" : suggestion.review_status === "changes_requested" ? "badge--critical" : "badge--warning"}`}>{suggestion.review_status === "approved" ? suggestion.consumed_draft_id ? "已进入修订" : "已批准" : suggestion.review_status === "changes_requested" ? "要求修改" : "待审核"}</span></header>
                <div className="checklist-retrospective-diff">
                  <div><small>原检查项</small><p>{suggestion.original_check_item}</p></div>
                  <ArrowRight size={17} />
                  <div><small>建议结果</small><p>{suggestion.suggestion_type === "remove_item" ? "删除该检查项" : suggestion.proposed_check_item}</p></div>
                </div>
                <p>{suggestion.proposal_note}</p>
                <div className="checklist-retrospective-evidence">{suggestion.evidence_refs.map((evidence) => <a key={evidence.source_url ?? evidence.label} href={evidence.source_url ?? undefined} target="_blank" rel="noreferrer">{evidence.label} · {evidence.evidence_status === "confirmed" ? "已确认" : evidence.evidence_status}</a>)}</div>
                {suggestion.review ? <footer><span>{suggestion.review.reviewer_role} · {suggestion.review.reviewer} · {formatDate(suggestion.review.created_at)}</span><p>{suggestion.review.reason}</p></footer> : <button type="button" className="project-manage-button" onClick={() => beginReview(suggestion.suggestion_id)}>审核这条建议</button>}
                {reviewingId === suggestion.suggestion_id ? (
                  <form className="checklist-retrospective-review-form" onSubmit={submitReview}>
                    <div className="form-grid form-grid--three">
                      <label className="form-field"><span>审核决定 *</span><select value={decision} onChange={(event) => { setDecision(event.target.value as ChecklistRetrospectiveReviewBody["decision"]); resetReviewConfirmations(); }}><option value="approved">批准进入修订候选</option><option value="changes_requested">要求重新提出建议</option></select></label>
                      <label className="form-field"><span>责任角色 *</span><input minLength={2} maxLength={160} value={reviewerRole} onChange={(event) => { setReviewerRole(event.target.value); resetReviewConfirmations(); }} /></label>
                      <label className="form-field"><span>本机审核人 *</span><input minLength={2} maxLength={120} value={reviewer} onChange={(event) => { setReviewer(event.target.value); resetReviewConfirmations(); }} /><LocalActorHelp /></label>
                    </div>
                    <label className="form-field"><span>审核理由 *</span><textarea minLength={8} maxLength={1000} value={reviewReason} onChange={(event) => { setReviewReason(event.target.value); resetReviewConfirmations(); }} /></label>
                    <div className="checklist-template-builder__confirmations"><label><input type="checkbox" checked={suggestionReviewed} onChange={(event) => setSuggestionReviewed(event.target.checked)} /><span>我已核对原检查项、执行版本、建议结果和全部证据。</span></label><label><input type="checkbox" checked={reviewBoundaryAcknowledged} onChange={(event) => setReviewBoundaryAcknowledged(event.target.checked)} /><span>我理解批准建议不会直接发布模板或修改任何项目副本。</span></label></div>
                    {reviewError ? <ErrorState error={reviewError} message="建议审核未保存。执行或模板版本可能已变化，请刷新后重新核对。" /> : null}
                    <footer><button type="button" className="button button--ghost" onClick={() => setReviewingId("")}>取消</button><button className="button button--primary" type="submit" disabled={reviewPending || reviewer.trim().length < 2 || reviewerRole.trim().length < 2 || reviewReason.trim().length < 8 || !suggestionReviewed || !reviewBoundaryAcknowledged}>{reviewPending ? "正在保存…" : "记录审核决定"}</button></footer>
                  </form>
                ) : null}
              </article>
            ))}
          </div>
          {available.length && isCurrentTemplateVersion ? (
            <form className="checklist-revision-builder" onSubmit={createRevision}>
              <header><GitBranch size={18} /><div><strong>建立模板 v{template.version_no + 1} 修订草稿</strong><small>只可选择当前 v{template.version_no} 下未应用的已批准建议</small></div></header>
              <fieldset><legend>选择已批准建议 *</legend>{available.map((suggestion) => <label key={suggestion.suggestion_id}><input type="checkbox" checked={selectedIds.includes(suggestion.suggestion_id)} onChange={() => toggleSuggestion(suggestion.suggestion_id)} /><span>{suggestion.suggestion_type === "update_item" ? "修改" : suggestion.suggestion_type === "remove_item" ? "删除" : "新增"} · {suggestion.suggestion_type === "remove_item" ? suggestion.original_check_item : suggestion.proposed_check_item}</span></label>)}</fieldset>
              <div className="form-grid form-grid--two"><label className="form-field"><span>本机维护人 *</span><input minLength={2} maxLength={120} value={revisionActor} onChange={(event) => { setRevisionActor(event.target.value); setRevisionReviewed(false); setCopiesAcknowledged(false); }} /><LocalActorHelp /></label><label className="form-field"><span>建立修订原因 *</span><input minLength={4} maxLength={1000} value={revisionReason} onChange={(event) => { setRevisionReason(event.target.value); setRevisionReviewed(false); setCopiesAcknowledged(false); }} /></label></div>
              <div className="checklist-template-builder__confirmations"><label><input type="checkbox" checked={revisionReviewed} onChange={(event) => setRevisionReviewed(event.target.checked)} /><span>我已逐条核对已批准建议及其应用后的完整检查项结果。</span></label><label><input type="checkbox" checked={copiesAcknowledged} onChange={(event) => setCopiesAcknowledged(event.target.checked)} /><span>我理解修订草稿仍需审核发布，且既有项目副本永远保持原固定版本。</span></label></div>
              {revisionError ? <ErrorState error={revisionError} message="修订草稿未建立。建议可能已被应用，或模板基线已变化；请刷新后重新核对。" /> : null}
              <footer><span>本动作不修改当前 v{template.version_no}，也不回写任何项目。</span><button className="button button--primary" type="submit" disabled={!selectedIds.length || revisionPending || revisionActor.trim().length < 2 || revisionReason.trim().length < 4 || !revisionReviewed || !copiesAcknowledged}>{revisionPending ? "正在建立…" : "建立修订草稿"}</button></footer>
            </form>
          ) : <div className="checklist-retrospective-loop__empty"><GitBranch size={18} /><span>{isCurrentTemplateVersion ? `当前没有可用于 v${template.version_no + 1} 的已批准建议。先审核项目复盘建议；已进入其他修订草稿的建议不会重复使用。` : `当前模板已经是 v${data.current_template_version_no}；本页 v${template.version_no} 只用于历史回放，不能再从旧版本建立修订草稿。`}</span></div>}
        </div>
      ) : <EmptyState title="还没有项目复盘建议" body="项目完成具体 Checklist 检查项后，可从执行工作区提交证据绑定建议；这里不会自动从执行记录生成模板改动。" />}
    </section>
  );
}

export function ChecklistTemplateDraftDetailPage() {
  const { draftId = "" } = useParams();
  const resource = useResource(() => api.checklistTemplateDraft(draftId), [draftId]);
  const data = resource.data;
  const draft = data?.draft;
  const review = data?.review;
  return (
    <div className="page checklist-page">
      <Link className="back-link" to="/compliance-watch/checklist-templates"><ArrowLeft size={15} />返回 Checklist 模板</Link>
      <PageHeader
        eyebrow={draft ? `${draft.intended_stage} · ${draft.draft_kind === "retrospective_revision" ? "模板修订草稿" : "模板草稿"}` : "CHECKLIST 模板草稿"}
        title={draft?.title ?? "模板草稿"}
        description={draft?.purpose ?? "回放人工整理的检查项、适用范围与维护责任，再由责任角色留下不可覆盖的审核决定。"}
        action={data?.publication ? <Link className="button button--secondary" to={`/compliance-watch/checklist-templates/published/${encodeURIComponent(data.publication.template_version_id)}`}>查看已发布 v{data.publication.version_no}</Link> : draft?.draft_kind === "retrospective_revision" && draft.base_template_version_id ? <Link className="button button--secondary" to={`/compliance-watch/checklist-templates/published/${encodeURIComponent(draft.base_template_version_id)}`}>查看基线 v{draft.base_template_version_no}</Link> : draft ? <Link className="button button--secondary" to={`/compliance-watch/checklists/${encodeURIComponent(draft.source_asset_id)}`}>查看来源原件</Link> : undefined}
      />

      {resource.loading ? (
        <LoadingState label="正在读取模板草稿…" />
      ) : resource.error instanceof ApiError && resource.error.status === 404 ? (
        <EmptyState title="这份模板草稿不存在" body="它可能尚未保存成功，或当前链接已经失效。请返回模板列表重新选择。" action={<Link className="button button--primary" to="/compliance-watch/checklist-templates">返回模板列表</Link>} />
      ) : resource.error ? (
        <ErrorState error={resource.error} onRetry={resource.refresh} message="未能读取这份模板草稿。请返回模板列表后重试。" />
      ) : data && draft ? (
        <>
          <section className="checklist-boundary" aria-label="草稿审核边界">
            <ShieldCheck size={21} />
            <div>
              <strong>{review?.decision === "approved" ? `这份草稿已审核并发布固定 v${data.publication?.version_no ?? 1}` : review?.decision === "changes_requested" ? "审核要求重新整理" : draft.draft_kind === "retrospective_revision" ? `这份 v${(draft.base_template_version_no ?? 0) + 1} 修订草稿尚未审核` : "这份草稿尚未审核"}</strong>
              <span>{review ? "审核决定不可覆盖；原草稿继续保留用于回放。" : draft.draft_kind === "retrospective_revision" ? "审核前请核对基线、已批准建议和完整结果；批准后才发布连续新版本。" : "审核前请逐项回放内容；批准后才会形成可复用的固定版本。"}</span>
            </div>
            <span>{review ? reviewStatusLabels[review.decision] : "待审核"}</span>
          </section>

          <section className="checklist-template-facts" aria-label="模板草稿概况">
            <article><FileCheck2 /><span>检查项<strong>{draft.item_count} 项</strong></span></article>
            <article><Layers3 /><span>{draft.draft_kind === "retrospective_revision" ? "修订基线" : "来源原件"}<strong>{draft.draft_kind === "retrospective_revision" ? `模板 v${draft.base_template_version_no}` : draft.source_asset_title}</strong></span></article>
            <article><UserRoundCog /><span>维护角色<strong>{draft.maintainer_role}</strong></span></article>
          </section>

          <section className="panel checklist-template-scope">
            <div className="panel__header"><div><h2>适用范围与限制</h2><p>审核和发布只覆盖这里明确写出的阶段、用途与限制。</p></div></div>
            <p>{draft.scope_note}</p>
            <small>由 {draft.created_by} 于 {formatDate(draft.created_at)} 保存；本机记录人不等于正式身份或签字人。</small>
          </section>

          <section className="panel checklist-template-items">
            <div className="panel__header"><div><h2>草稿检查项</h2><p>{draft.draft_kind === "retrospective_revision" ? `从固定 v${draft.base_template_version_no} 应用 ${draft.applied_suggestion_count} 条已批准建议后的完整结果；不包含项目执行状态。` : "只保留从原件人工选择的领域、模块和检查内容，不包含历史执行状态。"}</p></div><span className="badge badge--neutral">{draft.item_count} 项</span></div>
            <div className="checklist-template-item-list">
              {data.items.map((item, index) => (
                <article key={item.source_item_id}><span>{index + 1}</span><div><small>{item.domain || "未填写领域"} · {item.module || "未填写模块"}{item.origin_kind ? ` · ${item.origin_kind === "retrospective_add" ? "复盘新增" : "复盘修改"}` : ""}</small><strong>{item.check_item || "未填写检查项"}</strong></div></article>
              ))}
            </div>
          </section>

          {review ? (
            <section className="panel checklist-template-review-result">
              <div className="panel__header"><div><h2>{review.decision === "approved" ? "审核已批准" : "审核要求重新整理"}</h2><p>该决定与草稿 v{review.draft_version_no} 绑定，不可覆盖。</p></div><span className={`badge ${review.decision === "approved" ? "badge--success" : "badge--warning"}`}>{reviewStatusLabels[review.decision]}</span></div>
              <p>{review.reason}</p>
              <small>{review.reviewer_role} · {review.reviewer} · {formatDate(review.created_at)}；本机标签不等于组织身份验证或电子签名。</small>
            </section>
          ) : (
            <ChecklistTemplateReviewPanel data={data} onReplace={resource.replace} />
          )}

          <section className="checklist-read-note"><ShieldCheck size={18} /><span>只保存在本机 · 未修改飞书原件 · 草稿审核不会自动创建或改写项目副本、执行记录、签字或 Gate</span></section>
        </>
      ) : null}
    </div>
  );
}

export function ChecklistTemplateDetailPage() {
  const { templateVersionId = "" } = useParams();
  const resource = useResource(
    () => api.checklistTemplateVersion(templateVersionId),
    [templateVersionId],
  );
  const data = resource.data;
  const template = data?.template;
  return (
    <div className="page checklist-page">
      <Link className="back-link" to="/compliance-watch/checklist-templates"><ArrowLeft size={15} />返回 Checklist 模板</Link>
      <PageHeader
        eyebrow={template ? `${template.intended_stage} · 已发布 v${template.version_no}` : "CHECKLIST 已发布模板"}
        title={template?.title ?? "已发布模板"}
        description={template?.purpose ?? "回放经责任角色审核后形成的固定 Checklist 模板版本。"}
        action={template ? <Link className="button button--secondary" to={`/compliance-watch/checklist-templates/${encodeURIComponent(template.origin_draft_id)}`}>查看来源草稿与审核</Link> : undefined}
      />
      {resource.loading ? (
        <LoadingState label="正在读取已发布模板…" />
      ) : resource.error instanceof ApiError && resource.error.status === 404 ? (
        <EmptyState title="这份已发布模板不存在" body="当前链接没有对应的固定模板版本。请返回模板列表重新选择。" action={<Link className="button button--primary" to="/compliance-watch/checklist-templates">返回模板列表</Link>} />
      ) : resource.error ? (
        <ErrorState error={resource.error} onRetry={resource.refresh} message="未能读取这份已发布模板。请返回模板列表后重试。" />
      ) : data && template ? (
        <>
          <section className="checklist-boundary" aria-label="已发布模板边界"><ShieldCheck size={21} /><div><strong>这是固定的已发布 v{template.version_no}</strong><span>原件或后续模板变化不会改写本版本；发布本版本不会自动创建项目副本、执行状态、技术签字或 Gate 决定。</span></div><span>已发布</span></section>
          <section className="checklist-template-facts" aria-label="已发布模板概况">
            <article><FileCheck2 /><span>固定版本<strong>v{template.version_no}</strong></span></article>
            <article><Layers3 /><span>检查项<strong>{template.item_count} 项</strong></span></article>
            <article><UserRoundCog /><span>维护角色<strong>{template.maintainer_role}</strong></span></article>
          </section>
          <section className="panel checklist-template-scope"><div className="panel__header"><div><h2>适用范围与限制</h2><p>项目后续引用必须固定到这个版本，并继续由业务责任人核对项目适用性。</p></div></div><p>{template.scope_note}</p><small>来源原件：{template.source_asset_title} · 发布于 {formatDate(template.published_at)}</small></section>
          <section className="panel checklist-template-items"><div className="panel__header"><div><h2>固定版本检查项</h2><p>这些内容来自发布时已重核的草稿，不包含历史负责人、完成状态或附件。</p></div><span className="badge badge--success">{template.item_count} 项</span></div><div className="checklist-template-item-list">{data.items.map((item, index) => <article key={item.source_item_id}><span>{index + 1}</span><div><small>{item.domain || "未填写领域"} · {item.module || "未填写模块"}{item.origin_kind ? ` · ${item.origin_kind === "retrospective_add" ? "复盘新增" : "复盘修改"}` : ""}</small><strong>{item.check_item || "未填写检查项"}</strong></div></article>)}</div></section>
          <section className="panel checklist-template-review-result"><div className="panel__header"><div><h2>发布审核记录</h2><p>该审核决定绑定来源草稿版本与当前固定版本。</p></div><span className="badge badge--success">已批准</span></div><p>{data.review.reason}</p><small>{data.review.reviewer_role} · {data.review.reviewer} · {formatDate(data.review.created_at)}；本机标签不等于组织身份验证或电子签名。</small></section>
          <ChecklistRetrospectiveLoop template={template} />
          <section className="checklist-read-note"><ShieldCheck size={18} /><span>固定版本 · 只保存在本机 · 项目采用情况回项目查看 · 未启用执行</span></section>
        </>
      ) : null}
    </div>
  );
}
