import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  CheckCircle2,
  ClipboardCheck,
  FileLock2,
  Plus,
  ShieldCheck,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  api,
  formatDate,
  type CertificationProjectDetailResponse,
} from "../../api/client";
import { EmptyState, ErrorState, LoadingState, LocalActorHelp } from "../../components/ui";
import { useResource } from "../../hooks/useResource";
import { MutationReceipt } from "./shared";
import { ProjectChecklistExecution } from "./project-checklist-execution";

type ProjectChecklist = CertificationProjectDetailResponse["project_checklists"][number];
type ProjectChecklistSummary = CertificationProjectDetailResponse["project_checklist_summary"];

export function ProjectChecklists({
  projectId,
  projectUpdatedAt,
  projectStatus,
  items,
  summary,
  onChanged,
  onProjectUpdatedAt,
}: {
  projectId: string;
  projectUpdatedAt: string;
  projectStatus: CertificationProjectDetailResponse["project"]["status"];
  items: ProjectChecklist[];
  summary: ProjectChecklistSummary;
  onChanged: (value: CertificationProjectDetailResponse) => void;
  onProjectUpdatedAt: (updatedAt: string) => void;
}) {
  const templatePageSize = 50;
  const canCreate = projectStatus === "active" && summary.total < 50;
  const [formOpen, setFormOpen] = useState(false);
  const [formProjectUpdatedAt, setFormProjectUpdatedAt] = useState("");
  const [projectVersionChanged, setProjectVersionChanged] = useState(false);
  const [templateOffset, setTemplateOffset] = useState(0);
  const [templateVersionId, setTemplateVersionId] = useState("");
  const [actor, setActor] = useState("");
  const [reason, setReason] = useState("");
  const [scopeReviewed, setScopeReviewed] = useState(false);
  const [boundaryAcknowledged, setBoundaryAcknowledged] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [saved, setSaved] = useState(false);
  const [expandedChecklistIds, setExpandedChecklistIds] = useState<Set<string>>(
    () => new Set(),
  );
  const templates = useResource(
    () => api.checklistTemplates(templatePageSize, templateOffset),
    [templateOffset],
    formOpen && canCreate,
  );

  const copiedVersionIds = useMemo(
    () => new Set(items.map((item) => item.template_version_id)),
    [items],
  );
  const availableTemplates = useMemo(
    () => (templates.data?.items ?? []).filter(
      (template) => !copiedVersionIds.has(template.template_version_id),
    ),
    [copiedVersionIds, templates.data?.items],
  );
  const selectedTemplate = useMemo(
    () => availableTemplates.find(
      (template) => template.template_version_id === templateVersionId,
    ) ?? null,
    [availableTemplates, templateVersionId],
  );

  useEffect(() => {
    if (
      templateVersionId &&
      !availableTemplates.some(
        (template) => template.template_version_id === templateVersionId,
      )
    ) {
      setTemplateVersionId("");
      setScopeReviewed(false);
      setBoundaryAcknowledged(false);
    }
  }, [availableTemplates, templateVersionId]);

  useEffect(() => {
    if (
      formOpen &&
      formProjectUpdatedAt &&
      projectUpdatedAt !== formProjectUpdatedAt
    ) {
      setProjectVersionChanged(true);
      setScopeReviewed(false);
      setBoundaryAcknowledged(false);
      setSaved(false);
    }
  }, [formOpen, formProjectUpdatedAt, projectUpdatedAt]);

  function resetConfirmations() {
    setScopeReviewed(false);
    setBoundaryAcknowledged(false);
    setSaved(false);
    setError(null);
  }

  function moveTemplatePage(nextOffset: number) {
    setTemplateVersionId("");
    setTemplateOffset(nextOffset);
    resetConfirmations();
  }

  function toggleChecklistItems(projectChecklistId: string, open: boolean) {
    setExpandedChecklistIds((current) => {
      const next = new Set(current);
      if (open) next.add(projectChecklistId);
      else next.delete(projectChecklistId);
      return next;
    });
  }

  const ready =
    templateVersionId.length > 0 &&
    actor.trim().length >= 2 &&
    reason.trim().length >= 4 &&
    scopeReviewed &&
    boundaryAcknowledged &&
    formProjectUpdatedAt.length > 0 &&
    !projectVersionChanged;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!ready || pending || projectStatus !== "active") return;
    setPending(true);
    setError(null);
    setSaved(false);
    try {
      const response = await api.createCertificationProjectChecklist(projectId, {
        template_version_id: templateVersionId,
        expected_project_updated_at: formProjectUpdatedAt,
        actor: actor.trim(),
        reason: reason.trim(),
        confirm_template_version_and_scope_reviewed: scopeReviewed,
        acknowledge_copy_has_no_execution_or_approval: boundaryAcknowledged,
      });
      onChanged(response);
      setFormOpen(false);
      setTemplateVersionId("");
      setActor("");
      setReason("");
      setScopeReviewed(false);
      setBoundaryAcknowledged(false);
      setSaved(true);
    } catch (caught) {
      setError(caught);
    } finally {
      setPending(false);
    }
  }

  const templatePage = templates.data;
  const hasOtherTemplatePages = Boolean(
    templatePage && (
      templatePage.offset > 0 ||
      templatePage.offset + templatePage.items.length < templatePage.total
    ),
  );
  const templatePagination = templatePage && hasOtherTemplatePages ? (
      <nav className="pagination" aria-label="项目可用 Checklist 模板分页">
        <span>
          显示 {templatePage.offset + 1}–
          {templatePage.offset + templatePage.items.length} / {templatePage.total}
        </span>
        <div>
          <button
            className="button button--ghost"
            type="button"
            disabled={templatePage.offset === 0}
            onClick={() => moveTemplatePage(
              Math.max(0, templatePage.offset - templatePage.limit),
            )}
          >
            <ArrowLeft size={14} />上一页
          </button>
          <button
            className="button button--ghost"
            type="button"
            disabled={
              templatePage.offset + templatePage.items.length >= templatePage.total
            }
            onClick={() => moveTemplatePage(
              templatePage.offset + templatePage.limit,
            )}
          >
            下一页<ArrowRight size={14} />
          </button>
        </div>
      </nav>
    ) : null;

  return (
    <section className="panel project-checklist-panel">
      <div className="panel__header">
        <div>
          <h2>项目 Checklist</h2>
          <p>只从已发布的固定模板版本建立项目副本；模板以后更新也不会改写这里的检查项。</p>
        </div>
        <button
          className="button button--ghost"
          type="button"
          disabled={projectStatus !== "active" || summary.total >= 50}
          onClick={() => {
            if (formOpen) {
              setFormOpen(false);
            } else {
              setFormProjectUpdatedAt(projectUpdatedAt);
              setProjectVersionChanged(false);
              setTemplateOffset(0);
              setFormOpen(true);
            }
            resetConfirmations();
          }}
        >
          <Plus size={15} />{formOpen ? "收起建立表单" : "从固定模板建立"}
        </button>
      </div>

      <div className="project-checklist-guardrail">
        <FileLock2 size={19} />
        <div>
          <strong>副本建立后保持原样</strong>
          <span>当前只确认项目范围，不分配责任人、日期或执行结果，也不创建风险、不符合项、签字或 Gate 决定。</span>
        </div>
        <span>{summary.total} 份 · {summary.total_items} 项</span>
      </div>

      {saved ? (
        <MutationReceipt detail="固定版本已复制到当前项目；尚未启用执行，也未改变风险、签字或 Gate。">
          项目 Checklist 已建立
        </MutationReceipt>
      ) : null}

      {formOpen ? (
        <form className="project-checklist-form" onSubmit={submit}>
          {projectVersionChanged ? (
            <div className="project-checklist-version-warning" role="alert">
              <AlertTriangle size={18} />
              <span>项目内容已在本表单打开后变化。旧确认已清空；请收起并重新打开表单，再核对当前项目版本。</span>
            </div>
          ) : null}
          {templates.loading || (!templates.data && !templates.error) ? (
            <LoadingState label="正在读取已发布 Checklist 模板…" />
          ) : templates.error ? (
            <ErrorState
              error={templates.error}
              onRetry={templates.refresh}
              message="未能读取已发布模板。当前项目没有发生变化，请重试。"
            />
          ) : availableTemplates.length ? (
            <>
              <div className="form-grid form-grid--three">
                <label className="form-field project-checklist-form__template">
                  <span>已发布固定模板 *</span>
                  <select
                    value={templateVersionId}
                    onChange={(event) => {
                      setTemplateVersionId(event.target.value);
                      resetConfirmations();
                    }}
                  >
                    <option value="">请选择固定版本</option>
                    {availableTemplates.map((template) => (
                      <option
                        key={template.template_version_id}
                        value={template.template_version_id}
                      >
                        {template.title} · {template.intended_stage} · v{template.version_no} · {template.item_count} 项
                      </option>
                    ))}
                  </select>
                </label>
                <label className="form-field">
                  <span>本机操作人 *</span>
                  <input
                    value={actor}
                    minLength={2}
                    maxLength={120}
                    onChange={(event) => {
                      setActor(event.target.value);
                      resetConfirmations();
                    }}
                  />
                  <LocalActorHelp />
                </label>
                <label className="form-field">
                  <span>建立原因 *</span>
                  <input
                    value={reason}
                    minLength={4}
                    maxLength={1000}
                    onChange={(event) => {
                      setReason(event.target.value);
                      resetConfirmations();
                    }}
                    placeholder="说明为什么该固定版本适用于当前项目"
                  />
                </label>
              </div>
              {selectedTemplate ? (
                <section className="project-checklist-template-preview" aria-label="待核对固定模板">
                  <span><FileLock2 size={17} /></span>
                  <div>
                    <small>{selectedTemplate.intended_stage} · 固定 v{selectedTemplate.version_no} · {selectedTemplate.item_count} 项</small>
                    <strong>{selectedTemplate.title}</strong>
                    <p>{selectedTemplate.purpose}</p>
                    <dl>
                      <div><dt>适用范围</dt><dd>{selectedTemplate.scope_note}</dd></div>
                      <div><dt>维护角色</dt><dd>{selectedTemplate.maintainer_role}</dd></div>
                    </dl>
                  </div>
                  <Link
                    className="route-link"
                    target="_blank"
                    rel="noreferrer"
                    to={`/compliance-watch/checklist-templates/published/${encodeURIComponent(selectedTemplate.template_version_id)}`}
                  >
                    新窗口回放固定版本 <ArrowUpRight size={14} />
                  </Link>
                </section>
              ) : null}
              {templatePagination}
              <div className="project-control-confirm">
                <label>
                  <input
                    type="checkbox"
                    checked={scopeReviewed}
                    disabled={projectVersionChanged}
                    onChange={(event) => setScopeReviewed(event.target.checked)}
                  />
                  <span>我已回放并核对固定模板版本的用途、阶段、范围限制和检查项，确认它适用于当前项目范围。</span>
                </label>
                <label>
                  <input
                    type="checkbox"
                    checked={boundaryAcknowledged}
                    disabled={projectVersionChanged}
                    onChange={(event) => setBoundaryAcknowledged(event.target.checked)}
                  />
                  <span>我理解本动作只建立项目副本，不分配责任或日期、不记录执行结果，也不创建风险、不符合项、技术签字或 Gate 决定。</span>
                </label>
              </div>
              {error ? (
                <ErrorState
                  error={error}
                  message="项目 Checklist 未建立。请刷新项目和模板后重新核对；失败不会留下部分副本。"
                />
              ) : null}
              <footer className="project-checklist-form__footer">
                <span>最多 50 份；同一固定版本在一个项目中只能建立一次。</span>
                <button
                  className="button button--primary"
                  type="submit"
                  disabled={!ready || pending || projectStatus !== "active"}
                >
                  {pending ? "正在建立…" : "确认建立项目副本"}
                </button>
              </footer>
            </>
          ) : (
            <>
              <EmptyState
                title={templates.data?.total ? (hasOtherTemplatePages ? "本页已发布版本都已进入本项目" : "当前已发布版本都已进入本项目") : "还没有已发布 Checklist 模板"}
                body={templates.data?.total ? (hasOtherTemplatePages ? "可切换其他页继续选择；如需不同内容，应先从当前原件另建草稿并完成责任角色审核。" : "如需不同内容，应先从当前原件另建草稿并完成责任角色审核，不能覆盖现有项目副本。") : "先到 Checklist 模板页，从历史原件整理草稿并完成责任角色审核；未发布草稿不能进入项目。"}
                action={<Link className="button button--secondary" to="/compliance-watch/checklist-templates">前往 Checklist 模板</Link>}
              />
              {templatePagination}
            </>
          )}
        </form>
      ) : null}

      {items.length ? (
        <div className="project-checklist-grid">
          {items.map((item) => (
            <article key={item.project_checklist_id}>
              <header>
                <span><ClipboardCheck size={18} /></span>
                <div><small>{item.intended_stage} · 固定 v{item.template_version_no}</small><strong>{item.title}</strong></div>
                <span className="badge badge--success"><CheckCircle2 size={13} />已锁定</span>
              </header>
              <p>{item.purpose}</p>
              <dl>
                <div><dt>检查项</dt><dd>{item.item_count} 项</dd></div>
                <div><dt>来源原件</dt><dd>{item.source_asset_title}</dd></div>
                <div><dt>维护角色</dt><dd>{item.maintainer_role}</dd></div>
                <div><dt>建立时间</dt><dd>{formatDate(item.created_at)}</dd></div>
              </dl>
              <details
                onToggle={(event) => toggleChecklistItems(
                  item.project_checklist_id,
                  event.currentTarget.open,
                )}
              >
                <summary>查看适用范围与 {item.item_count} 项内容</summary>
                <p>{item.scope_note}</p>
                {expandedChecklistIds.has(item.project_checklist_id) ? (
                  <ProjectChecklistExecution
                    projectId={projectId}
                    projectChecklistId={item.project_checklist_id}
                    projectUpdatedAt={projectUpdatedAt}
                    enabled
                    onProjectUpdatedAt={onProjectUpdatedAt}
                  />
                ) : null}
              </details>
              <footer>
                <span><ShieldCheck size={15} />由 {item.created_by} 建立；本机标签不等于组织身份验证。</span>
                <Link to={`/compliance-watch/checklist-templates/published/${encodeURIComponent(item.template_version_id)}`}>回看固定模板</Link>
              </footer>
            </article>
          ))}
        </div>
      ) : (
        <EmptyState
          title="当前项目还没有 Checklist"
          body="从已发布固定版本建立后，这里会保留项目范围内的检查项；不会自动带入历史负责人、状态或附件。"
        />
      )}
    </section>
  );
}
