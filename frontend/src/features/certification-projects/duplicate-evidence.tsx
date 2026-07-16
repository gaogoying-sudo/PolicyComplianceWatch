import {
  CheckCircle2,
  CircleHelp,
  CircleSlash2,
  Database,
  Files,
  History,
  ShieldCheck,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  api,
  formatDate,
  type CertificationProjectRecordDuplicateListResponse,
  type CertificationProjectRecordDuplicateResolutionBody,
} from "../../api/client";
import { EmptyState, ErrorState, LoadingState } from "../../components/ui";
import { useResource } from "../../hooks/useResource";

type DuplicatePair =
  CertificationProjectRecordDuplicateListResponse["items"][number];
type DuplicateSnapshot = DuplicatePair["left"];
type Decision = CertificationProjectRecordDuplicateResolutionBody["decision"];

const decisionLabels: Record<DuplicatePair["decision_state"], string> = {
  pending: "待人工解析",
  same_object: "人工判定同一对象",
  different_objects: "人工判定不同对象",
  needs_followup: "需要补充核对",
};

const decisionDescriptions: Record<Decision, string> = {
  same_object: "两份快照描述同一业务对象；仅选一份作为本页回放锚点，不合并或删除快照。",
  different_objects: "相同字段值属于不同业务对象；两份快照继续独立保留。",
  needs_followup: "当前证据不足以判断；保留候选并记录待核对事项。",
};

function decisionTone(state: DuplicatePair["decision_state"]) {
  if (state === "same_object") return "success";
  if (state === "different_objects") return "neutral";
  if (state === "needs_followup") return "critical";
  return "warning";
}

function snapshotLabel(snapshot: DuplicateSnapshot) {
  return `${snapshot.source_display_name} · ${snapshot.snapshot_id.slice(-8)}`;
}

function SnapshotCard({
  snapshot,
  sharedFields,
  preferred,
}: {
  snapshot: DuplicateSnapshot;
  sharedFields: string[];
  preferred: boolean;
}) {
  return (
    <article className={preferred ? "is-preferred" : ""}>
      <header>
        <span>
          <Database />
          <strong>{snapshot.source_display_name}</strong>
        </span>
        {preferred ? <span className="badge badge--success">回放锚点</span> : null}
      </header>
      <div className="project-duplicate-cells">
        {snapshot.cells.map((cell) => {
          const matched = cell.normalized_fields.some((field) =>
            sharedFields.includes(field),
          );
          return (
            <span key={cell.source_field} className={matched ? "is-match" : ""}>
              <strong>{cell.source_field}</strong>
              <em>{cell.display_value || "空值"}</em>
              <small>
                {cell.normalized_fields.length
                  ? `标准字段：${cell.normalized_fields.join("、")}`
                  : "未映射标准字段"}
              </small>
            </span>
          );
        })}
      </div>
      <footer>
        <span>项目采用审核 v{snapshot.project_review_version}</span>
        <span>{formatDate(snapshot.created_at)}</span>
        <code>{snapshot.snapshot_id}</code>
      </footer>
    </article>
  );
}

export function ProjectRecordDuplicateResolution({
  projectId,
  projectUpdatedAt,
  onProjectTimestampChanged,
}: {
  projectId: string;
  projectUpdatedAt: string;
  onProjectTimestampChanged: (updatedAt: string) => void;
}) {
  const resource = useResource(
    () => api.certificationProjectRecordDuplicateCandidates(projectId),
    [projectId, projectUpdatedAt],
  );
  const [selectedPairId, setSelectedPairId] = useState("");
  const [decision, setDecision] = useState<Decision>("needs_followup");
  const [preferredSnapshotId, setPreferredSnapshotId] = useState("");
  const [decisionNote, setDecisionNote] = useState("");
  const [actor, setActor] = useState("");
  const [reason, setReason] = useState("");
  const [pairReviewed, setPairReviewed] = useState(false);
  const [boundaryAcknowledged, setBoundaryAcknowledged] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [receipt, setReceipt] = useState("");

  const selected = useMemo(
    () => resource.data?.items.find((item) => item.pair_id === selectedPairId),
    [resource.data, selectedPairId],
  );

  useEffect(() => {
    setSelectedPairId("");
    setDecision("needs_followup");
    setPreferredSnapshotId("");
    setDecisionNote("");
    setActor("");
    setReason("");
    setPairReviewed(false);
    setBoundaryAcknowledged(false);
    setError(null);
    setReceipt("");
  }, [projectId]);

  function clearConfirmations() {
    setPairReviewed(false);
    setBoundaryAcknowledged(false);
    setError(null);
    setReceipt("");
  }

  function choose(pair: DuplicatePair) {
    const nextDecision = pair.resolution?.decision ?? "needs_followup";
    setSelectedPairId(pair.pair_id);
    setDecision(nextDecision);
    setPreferredSnapshotId(
      nextDecision === "same_object"
        ? (pair.resolution?.preferred_snapshot_id ?? pair.left.snapshot_id)
        : "",
    );
    setDecisionNote(pair.resolution?.decision_note ?? "");
    setActor("");
    setReason("");
    clearConfirmations();
  }

  function updateDecision(nextDecision: Decision) {
    setDecision(nextDecision);
    setPreferredSnapshotId(
      nextDecision === "same_object" && selected
        ? selected.left.snapshot_id
        : "",
    );
    clearConfirmations();
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setReceipt("");
    if (!selected || !resource.data) {
      setError(new Error("请先选择一组当前重复候选。"));
      return;
    }
    if (decision === "same_object" && !preferredSnapshotId) {
      setError(new Error("判定为同一对象时，必须选择一份回放锚点。"));
      return;
    }
    if (decisionNote.trim().length < 4) {
      setError(new Error("请填写至少 4 个字符的逐项核对说明。"));
      return;
    }
    if (actor.trim().length < 2 || reason.trim().length < 4) {
      setError(new Error("需要明确操作人和至少 4 个字符的解析原因。"));
      return;
    }
    if (!pairReviewed || !boundaryAcknowledged) {
      setError(new Error("请完成快照核对与非合并边界两项确认。"));
      return;
    }
    setPending(true);
    try {
      const updated = await api.reviewCertificationProjectRecordDuplicate(
        projectId,
        selected.pair_id,
        {
          pair_fingerprint: selected.pair_fingerprint,
          decision,
          preferred_snapshot_id:
            decision === "same_object" ? preferredSnapshotId : null,
          decision_note: decisionNote.trim(),
          expected_project_updated_at: resource.data.project.updated_at,
          actor: actor.trim(),
          reason: reason.trim(),
          confirm_pair_reviewed: true,
          acknowledge_no_merge_or_control_use: true,
        },
      );
      resource.replace(updated);
      onProjectTimestampChanged(updated.project.updated_at);
      setReceipt(
        decision === "same_object"
          ? "已记录“同一对象”人工结论；两份快照仍独立保留"
          : decision === "different_objects"
            ? "已记录“不同对象”人工结论；候选将不再待处置"
            : "已记录需要补充核对；系统未作自动归并",
      );
      setPairReviewed(false);
      setBoundaryAcknowledged(false);
    } catch (mutationError) {
      setError(mutationError);
    } finally {
      setPending(false);
    }
  }

  if (resource.loading) {
    return (
      <section className="panel project-duplicate-panel">
        <LoadingState label="正在计算跨来源重复候选…" />
      </section>
    );
  }
  if (resource.error || !resource.data) {
    return (
      <section className="panel project-duplicate-panel">
        <ErrorState error={resource.error} onRetry={resource.refresh} />
      </section>
    );
  }

  const data = resource.data;
  return (
    <section className="panel project-duplicate-panel">
      <div className="panel__header">
        <div>
          <h2>跨来源重复证据解析</h2>
          <p>
            仅对当前项目已采用、且来自不同数据源的最小快照生成候选；必须人工逐项解析。
          </p>
        </div>
        <span className="badge badge--warning">{data.summary.pending} 组待解析</span>
      </div>

      <div className="project-duplicate-boundary">
        <ShieldCheck />
        <span>
          <strong>精确值匹配只是候选，不是合并决定</strong>
          <small>
            系统不合并、不删除、不修改来源快照，也不把解析结果用于 Gate、签字或风险证据门。
          </small>
        </span>
        <div>
          <em>{data.summary.same_object} 同一对象</em>
          <em>{data.summary.different_objects} 不同对象</em>
          <em>{data.summary.needs_followup} 待补充</em>
        </div>
      </div>

      {data.summary.truncated ? (
        <div className="project-duplicate-warning" role="status">
          候选数量已达本机有界回放上限；当前显示 {data.summary.visible_pairs} / {data.summary.total_pairs} 组，不得把未显示项解释为“无重复”。
        </div>
      ) : null}

      {data.items.length ? (
        <div className="project-duplicate-list">
          {data.items.map((pair, index) => (
            <article
              key={pair.pair_id}
              className={selectedPairId === pair.pair_id ? "is-selected" : ""}
            >
              <header>
                <span>
                  <Files />
                  <strong>重复候选 {index + 1}</strong>
                </span>
                <span className={`badge badge--${decisionTone(pair.decision_state)}`}>
                  {decisionLabels[pair.decision_state]}
                </span>
              </header>
              <div className="project-duplicate-shared-fields">
                <span>命中的共同标准字段</span>
                <strong>{pair.shared_fields.join("、")}</strong>
                <small>只表示这些字段的规范化展示值相同。</small>
              </div>
              <div className="project-duplicate-comparison">
                <SnapshotCard
                  snapshot={pair.left}
                  sharedFields={pair.shared_fields}
                  preferred={
                    pair.resolution?.preferred_snapshot_id === pair.left.snapshot_id
                  }
                />
                <SnapshotCard
                  snapshot={pair.right}
                  sharedFields={pair.shared_fields}
                  preferred={
                    pair.resolution?.preferred_snapshot_id === pair.right.snapshot_id
                  }
                />
              </div>
              {pair.resolution ? (
                <div className="project-duplicate-current-resolution">
                  <CheckCircle2 />
                  <span>
                    <strong>
                      v{pair.resolution.current_version} · {decisionLabels[pair.decision_state]}
                    </strong>
                    <small>
                      {pair.resolution.decision_note} · {pair.resolution.reviewed_by} · {formatDate(pair.resolution.updated_at)}
                    </small>
                  </span>
                </div>
              ) : null}
              {pair.resolution_versions.length ? (
                <details className="project-duplicate-history">
                  <summary>
                    <History />解析履历 · {pair.resolution_versions.length}
                  </summary>
                  <ol>
                    {pair.resolution_versions.map((version) => (
                      <li key={version.version_id}>
                        <strong>v{version.version_no} · {decisionLabels[version.decision]}</strong>
                        <span>{version.decision_note}</span>
                        <small>{version.reviewed_by} · {formatDate(version.created_at)} · {version.reason}</small>
                      </li>
                    ))}
                  </ol>
                </details>
              ) : null}
              <footer>
                <button
                  type="button"
                  className="button button--ghost"
                  disabled={data.project.status !== "active"}
                  onClick={() => choose(pair)}
                >
                  <CircleHelp />
                  {pair.resolution ? "更新人工解析" : "开始人工解析"}
                </button>
                <code>{pair.pair_id}</code>
              </footer>
            </article>
          ))}
        </div>
      ) : (
        <EmptyState
          title="尚无跨来源重复候选"
          body="只有两份来自不同数据源、已被本项目采用的当前快照，在同一已映射标准字段上具有相同规范化展示值时，才会出现在这里。"
        />
      )}

      {selected ? (
        <form className="project-duplicate-review" onSubmit={submit}>
          <header>
            <div>
              <strong>人工解析当前候选</strong>
              <small>{selected.left.source_display_name} ↔ {selected.right.source_display_name}</small>
            </div>
            <span>指纹 {selected.pair_fingerprint.slice(0, 12)}…</span>
          </header>
          <label className="form-field">
            <span>解析结论 *</span>
            <select
              value={decision}
              onChange={(event) => updateDecision(event.target.value as Decision)}
            >
              <option value="needs_followup">需要补充核对</option>
              <option value="same_object">人工判定为同一对象</option>
              <option value="different_objects">人工判定为不同对象</option>
            </select>
            <small>{decisionDescriptions[decision]}</small>
          </label>
          {decision === "same_object" ? (
            <label className="form-field">
              <span>回放锚点 *</span>
              <select
                value={preferredSnapshotId}
                onChange={(event) => {
                  setPreferredSnapshotId(event.target.value);
                  clearConfirmations();
                }}
              >
                <option value={selected.left.snapshot_id}>{snapshotLabel(selected.left)}</option>
                <option value={selected.right.snapshot_id}>{snapshotLabel(selected.right)}</option>
              </select>
              <small>锚点只影响本页默认回放，不会覆盖或删除另一份快照。</small>
            </label>
          ) : null}
          <label className="form-field">
            <span>逐项核对说明 *</span>
            <textarea
              required
              minLength={4}
              maxLength={1000}
              value={decisionNote}
              onChange={(event) => {
                setDecisionNote(event.target.value);
                clearConfirmations();
              }}
              placeholder="记录产品/项目边界、差异或待补证的具体依据"
            />
          </label>
          <div className="form-grid form-grid--two">
            <label className="form-field">
              <span>操作人 *</span>
              <input
                required
                minLength={2}
                maxLength={120}
                value={actor}
                onChange={(event) => {
                  setActor(event.target.value);
                  clearConfirmations();
                }}
              />
              <small>本机审计标签，不是 SSO 或电子签名。</small>
            </label>
            <label className="form-field">
              <span>解析原因 *</span>
              <input
                required
                minLength={4}
                maxLength={1000}
                value={reason}
                onChange={(event) => {
                  setReason(event.target.value);
                  clearConfirmations();
                }}
              />
            </label>
          </div>
          <label className="project-control-confirm">
            <input
              type="checkbox"
              checked={pairReviewed}
              onChange={(event) => setPairReviewed(event.target.checked)}
            />
            <span>
              <strong>我已逐项核对两份快照、来源和当前项目范围</strong>
              <small>共同字段值相同本身不足以证明为同一对象。</small>
            </span>
          </label>
          <label className="project-control-confirm">
            <input
              type="checkbox"
              checked={boundaryAcknowledged}
              onChange={(event) => setBoundaryAcknowledged(event.target.checked)}
            />
            <span>
              <strong>我确认本动作不合并快照，也不用于技术控制证据门</strong>
              <small>上游写入、外部发送、Gate、签字和风险状态全部保持不变。</small>
            </span>
          </label>
          {error ? <ErrorState error={error} /> : null}
          {receipt ? (
            <div className="inline-receipt" role="status" aria-live="polite">
              <CheckCircle2 />
              <div>
                <strong>{receipt}</strong>
                <span>已写入当前解析、不可变版本和最小哈希审计；外部写入 0。</span>
              </div>
            </div>
          ) : null}
          <footer>
            <button
              className="button button--primary"
              disabled={pending || !pairReviewed || !boundaryAcknowledged}
            >
              {pending ? "正在保存…" : "保存人工解析"}
            </button>
            <span>项目令牌 {formatDate(data.project.updated_at)}</span>
          </footer>
        </form>
      ) : null}

      {data.historical_resolutions.length ? (
        <details className="project-duplicate-archived">
          <summary>
            <History />已失效解析履历 · {data.historical_resolutions.length}
          </summary>
          <div>
            {data.historical_resolutions.map((item) => (
              <article key={item.resolution_id}>
                <span className="badge badge--neutral">
                  {item.inactive_reason === "candidate_fingerprint_changed"
                    ? "候选指纹已变化"
                    : "不再满足候选条件"}
                </span>
                <strong>v{item.current_version} · {decisionLabels[item.decision]}</strong>
                <p>{item.decision_note}</p>
                <small>{item.reviewed_by} · {formatDate(item.updated_at)} · {item.reason}</small>
              </article>
            ))}
          </div>
        </details>
      ) : null}
    </section>
  );
}
