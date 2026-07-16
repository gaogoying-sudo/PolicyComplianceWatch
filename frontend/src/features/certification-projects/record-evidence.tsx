import {
  CheckCircle2,
  CircleSlash2,
  Database,
  History,
  ShieldCheck,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  api,
  formatDate,
  type CertificationProjectDetailResponse,
  type CertificationProjectRecordEvidenceReviewBody,
} from "../../api/client";
import { EmptyState, ErrorState, LocalActorHelp } from "../../components/ui";
import { MutationReceipt } from "./shared";

type RecordEvidence =
  CertificationProjectDetailResponse["structured_record_evidence"][number];
type Disposition = CertificationProjectRecordEvidenceReviewBody["disposition"];

const stateLabels: Record<RecordEvidence["decision_state"], string> = {
  pending: "待人工处置",
  adopted: "已采用到项目范围",
  rejected: "已驳回归属",
  superseded: "旧资料记录已失效",
};

function stateTone(state: RecordEvidence["decision_state"]) {
  if (state === "adopted") return "success";
  if (state === "rejected") return "critical";
  if (state === "pending") return "warning";
  return "neutral";
}

export function ProjectRecordEvidenceReview({
  projectId,
  projectUpdatedAt,
  items,
  summary,
  onChanged,
}: {
  projectId: string;
  projectUpdatedAt: string;
  items: CertificationProjectDetailResponse["structured_record_evidence"];
  summary: CertificationProjectDetailResponse["structured_record_evidence_summary"];
  onChanged: (data: CertificationProjectDetailResponse) => void;
}) {
  const [selectedSnapshotId, setSelectedSnapshotId] = useState("");
  const [disposition, setDisposition] = useState<Disposition>("adopted");
  const [scopeNote, setScopeNote] = useState("");
  const [actor, setActor] = useState("");
  const [reason, setReason] = useState("");
  const [snapshotReviewed, setSnapshotReviewed] = useState(false);
  const [scopeOnly, setScopeOnly] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [receipt, setReceipt] = useState("");

  const selected = useMemo(
    () => items.find((item) => item.snapshot_id === selectedSnapshotId),
    [items, selectedSnapshotId],
  );

  useEffect(() => {
    setSelectedSnapshotId("");
    setDisposition("adopted");
    setScopeNote("");
    setActor("");
    setReason("");
    setSnapshotReviewed(false);
    setScopeOnly(false);
    setError(null);
    setReceipt("");
  }, [projectId]);

  function choose(item: RecordEvidence, nextDisposition: Disposition) {
    setSelectedSnapshotId(item.snapshot_id);
    setDisposition(nextDisposition);
    setScopeNote(item.review?.scope_note ?? "");
    setSnapshotReviewed(false);
    setScopeOnly(false);
    setError(null);
    setReceipt("");
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setReceipt("");
    if (!selected || !selected.eligible_for_review) {
      setError(new Error("只能确认当前且可审核的资料记录。"));
      return;
    }
    if (scopeNote.trim().length < 4) {
      setError(new Error("请填写至少 4 个字符的项目范围说明。"));
      return;
    }
    if (actor.trim().length < 2 || reason.trim().length < 4) {
      setError(new Error("需要明确操作人和至少 4 个字符的处置原因。"));
      return;
    }
    if (!snapshotReviewed || !scopeOnly) {
      setError(new Error("请完成资料核对和项目范围边界两项确认。"));
      return;
    }
    setPending(true);
    try {
      const updated = await api.reviewCertificationProjectRecordEvidence(
        projectId,
        selected.snapshot_id,
        {
          disposition,
          scope_note: scopeNote.trim(),
          expected_project_updated_at: projectUpdatedAt,
          actor: actor.trim(),
          reason: reason.trim(),
          confirm_snapshot_reviewed: true,
          acknowledge_project_scope_only: true,
        },
      );
      setReceipt(
        disposition === "adopted"
          ? "资料记录已采用到项目范围；项目阶段、签字和风险状态均未改变"
          : "已记录该资料不归属于本项目；原始资料和历史均未删除",
      );
      setSnapshotReviewed(false);
      setScopeOnly(false);
      onChanged(updated);
    } catch (mutationError) {
      setError(mutationError);
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="panel project-record-evidence-panel">
      <div className="panel__header">
        <div>
          <h2>表格资料采用情况</h2>
          <p>回看已保存的最小资料记录，再由人决定是否纳入当前项目；驳回不会删除原始资料。</p>
        </div>
        <span className="badge badge--warning">{summary.pending} 条待处置</span>
      </div>

      <div className="project-record-evidence-boundary">
        <ShieldCheck />
        <span>
          <strong>项目范围关系，不是技术放行</strong>
          <small>采用结果不能批准项目阶段、完成签字、登记或关闭风险，也不会发送通知。</small>
        </span>
        <div>
          <em>{summary.adopted} 已采用</em>
          <em>{summary.rejected} 已驳回</em>
          {summary.superseded ? <em>{summary.superseded} 已失效</em> : null}
        </div>
      </div>

      {items.length ? (
        <div className="project-record-evidence-list">
          {items.map((item) => (
            <article
              key={item.snapshot_id}
              className={selectedSnapshotId === item.snapshot_id ? "is-selected" : ""}
            >
              <header>
                <span><Database /><strong>{item.source_display_name}</strong></span>
                <span className={`badge badge--${stateTone(item.decision_state)}`}>
                  {stateLabels[item.decision_state]}
                </span>
              </header>
              <div className="project-record-evidence-cells">
                {item.cells.map((cell) => (
                  <span key={cell.source_field}>
                    <strong>{cell.source_field}</strong>
                    <em>{cell.display_value || "空值"}</em>
                  </span>
                ))}
              </div>
              <footer>
                <span>
                  资料保存于 {formatDate(item.created_at)}
                </span>
                {item.review ? (
                  <span>
                    {item.review.reviewed_by} · v{item.review.current_version} · {item.review.scope_note}
                  </span>
                ) : (
                  <span>尚无当前项目处置记录</span>
                )}
              </footer>
              {item.review_versions.length ? (
                <details>
                  <summary><History />采用历史 · {item.review_versions.length}</summary>
                  <ol>
                    {item.review_versions.map((version) => (
                      <li key={version.version_id}>
                        <strong>v{version.version_no} · {stateLabels[version.disposition]}</strong>
                        <span>{version.scope_note}</span>
                        <small>{version.reviewed_by} · {formatDate(version.created_at)} · {version.reason}</small>
                      </li>
                    ))}
                  </ol>
                </details>
              ) : null}
              {item.eligible_for_review ? (
                <div className="project-record-evidence-actions">
                  <button type="button" className="button button--ghost" onClick={() => choose(item, "adopted")}>
                    <CheckCircle2 />采用到项目
                  </button>
                  <button type="button" className="button button--ghost" onClick={() => choose(item, "rejected")}>
                    <CircleSlash2 />驳回归属
                  </button>
                </div>
              ) : null}
            </article>
          ))}
        </div>
      ) : (
        <EmptyState
          title="尚无可确认的表格资料"
          body="请先在“数据连接”中确认字段含义，预览并选择需要保留的最小记录；系统不会替责任人选取业务资料。"
        />
      )}

      {selected ? (
        <form className="project-record-evidence-review" onSubmit={submit}>
          <header>
            <div>
              <strong>确认当前资料归属</strong>
              <small>{selected.source_display_name} · 提交时会再次确认资料仍是最新版本，且项目未被其他人改动</small>
            </div>
            <span>将新增一条采用记录</span>
          </header>
          <div className="project-control-tabs" role="group" aria-label="记录证据处置">
            <button type="button" aria-pressed={disposition === "adopted"} className={disposition === "adopted" ? "is-active" : ""} onClick={() => { setDisposition("adopted"); setSnapshotReviewed(false); setScopeOnly(false); }}>采用到项目范围</button>
            <button type="button" aria-pressed={disposition === "rejected"} className={disposition === "rejected" ? "is-active" : ""} onClick={() => { setDisposition("rejected"); setSnapshotReviewed(false); setScopeOnly(false); }}>驳回项目归属</button>
          </div>
          <label className="form-field">
            <span>项目范围说明 *</span>
            <textarea required minLength={4} maxLength={500} value={scopeNote} onChange={(event) => { setScopeNote(event.target.value); setSnapshotReviewed(false); setScopeOnly(false); }} placeholder="说明该资料与当前项目的关系或不适用原因" />
          </label>
          <div className="form-grid form-grid--two">
            <label className="form-field"><span>操作人 *</span><input required minLength={2} maxLength={120} value={actor} onChange={(event) => { setActor(event.target.value); setSnapshotReviewed(false); setScopeOnly(false); }} /><LocalActorHelp /></label>
            <label className="form-field"><span>处置原因 *</span><input required minLength={4} maxLength={1000} value={reason} onChange={(event) => { setReason(event.target.value); setSnapshotReviewed(false); setScopeOnly(false); }} /></label>
          </div>
          <label className="project-control-confirm"><input type="checkbox" checked={snapshotReviewed} onChange={(event) => setSnapshotReviewed(event.target.checked)} /><span><strong>我已核对当前最小资料记录及其原始来源</strong><small>页面只保存本次选择，不会改写或覆盖原始资料。</small></span></label>
          <label className="project-control-confirm"><input type="checkbox" checked={scopeOnly} onChange={(event) => setScopeOnly(event.target.checked)} /><span><strong>我确认本动作只建立或驳回项目范围关系</strong><small>该结果不能批准项目阶段、完成签字或改变风险状态，也不会发送通知。</small></span></label>
          {error ? <ErrorState error={error} /> : null}
          {receipt ? <MutationReceipt detail="本次决定已保存在本机并保留历史；不会删除或改动原始资料。">{receipt}</MutationReceipt> : null}
          <footer>
            <button className="button button--primary" disabled={pending || !snapshotReviewed || !scopeOnly}>
              {pending ? "正在保存…" : disposition === "adopted" ? "确认采用到项目" : "确认驳回归属"}
            </button>
            <span>提交前会再次确认项目未被其他人改动</span>
          </footer>
        </form>
      ) : null}
    </section>
  );
}
