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
import { EmptyState, ErrorState } from "../../components/ui";

type RecordEvidence =
  CertificationProjectDetailResponse["structured_record_evidence"][number];
type Disposition = CertificationProjectRecordEvidenceReviewBody["disposition"];

const stateLabels: Record<RecordEvidence["decision_state"], string> = {
  pending: "待人工处置",
  adopted: "已采用到项目范围",
  rejected: "已驳回归属",
  superseded: "旧快照已失效",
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
      setError(new Error("只能处置当前且可审核的记录证据快照。"));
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
      setError(new Error("请完成快照核对和项目范围边界两项确认。"));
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
          ? "记录快照已采用到项目范围；所有控制证据门保持关闭"
          : "已记录该快照不归属于本项目；来源快照和历史均未删除",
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
          <h2>结构化记录证据归属</h2>
          <p>回放 owner-only 最小快照，并由人工决定是否纳入当前项目范围；驳回不会删除来源记录。</p>
        </div>
        <span className="badge badge--warning">{summary.pending} 条待处置</span>
      </div>

      <div className="project-record-evidence-boundary">
        <ShieldCheck />
        <span>
          <strong>项目范围关系，不是技术放行</strong>
          <small>采用结果不能批准 Gate、完成签字、登记/关闭风险或触发通知；更正只追加版本。</small>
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
                  快照 <code>{item.snapshot_id}</code> · 捕捉 {formatDate(item.created_at)}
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
                  <summary><History />处置履历 · {item.review_versions.length}</summary>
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
          title="尚无可处置的最小记录证据"
          body="请先在结构化来源工作台完成字段语义审核、受控即时预览和最小快照保存；系统不会替责任人读取或选取业务记录。"
        />
      )}

      {selected ? (
        <form className="project-record-evidence-review" onSubmit={submit}>
          <header>
            <div>
              <strong>处置当前快照</strong>
              <small>{selected.source_display_name} · 提交时服务端重核当前链头与项目并发令牌</small>
            </div>
            <span>v{selected.review?.current_version ?? 0} → 下一版本</span>
          </header>
          <div className="project-control-tabs" role="group" aria-label="记录证据处置">
            <button type="button" aria-pressed={disposition === "adopted"} className={disposition === "adopted" ? "is-active" : ""} onClick={() => { setDisposition("adopted"); setSnapshotReviewed(false); setScopeOnly(false); }}>采用到项目范围</button>
            <button type="button" aria-pressed={disposition === "rejected"} className={disposition === "rejected" ? "is-active" : ""} onClick={() => { setDisposition("rejected"); setSnapshotReviewed(false); setScopeOnly(false); }}>驳回项目归属</button>
          </div>
          <label className="form-field">
            <span>项目范围说明 *</span>
            <textarea required minLength={4} maxLength={500} value={scopeNote} onChange={(event) => { setScopeNote(event.target.value); setSnapshotReviewed(false); setScopeOnly(false); }} placeholder="说明该快照与当前项目的关系或不适用原因" />
          </label>
          <div className="form-grid form-grid--two">
            <label className="form-field"><span>操作人 *</span><input required minLength={2} maxLength={120} value={actor} onChange={(event) => { setActor(event.target.value); setSnapshotReviewed(false); setScopeOnly(false); }} /><small>本机审计标签，不是 SSO 或电子签名。</small></label>
            <label className="form-field"><span>处置原因 *</span><input required minLength={4} maxLength={1000} value={reason} onChange={(event) => { setReason(event.target.value); setSnapshotReviewed(false); setScopeOnly(false); }} /></label>
          </div>
          <label className="project-control-confirm"><input type="checkbox" checked={snapshotReviewed} onChange={(event) => setSnapshotReviewed(event.target.checked)} /><span><strong>我已核对当前最小快照及其来源上下文</strong><small>浏览器只提交快照 ID；展示值不会回传或用于覆盖快照。</small></span></label>
          <label className="project-control-confirm"><input type="checkbox" checked={scopeOnly} onChange={(event) => setScopeOnly(event.target.checked)} /><span><strong>我确认本动作只建立或驳回项目范围关系</strong><small>该结果不能满足 Gate、签字或风险控制证据门，也不会发送通知。</small></span></label>
          {error ? <ErrorState error={error} /> : null}
          {receipt ? <div className="inline-receipt" role="status" aria-live="polite"><CheckCircle2 /><div><strong>{receipt}</strong><span>已写入当前处置、不可变版本和最小审计；外部写入 0。</span></div></div> : null}
          <footer>
            <button className="button button--primary" disabled={pending || !snapshotReviewed || !scopeOnly}>
              {pending ? "正在保存…" : disposition === "adopted" ? "确认采用到项目" : "确认驳回归属"}
            </button>
            <span>项目令牌 {formatDate(projectUpdatedAt)}</span>
          </footer>
        </form>
      ) : null}
    </section>
  );
}
