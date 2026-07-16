import {
  ArrowLeft,
  CheckCircle2,
  FileCheck2,
  LockKeyhole,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import {
  api,
  asBoolean,
  asNumber,
  asRecord,
  asRows,
  asText,
  formatDate,
  type JsonRecord,
} from "../../api/client";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  StatusBadge,
} from "../../components/ui";
import { useResource } from "../../hooks/useResource";

function Panel({
  title,
  subtitle,
  action,
  children,
}: {
  title: string;
  subtitle?: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return <section className="panel">
    <header className="panel__header">
      <div><h2>{title}</h2>{subtitle ? <p>{subtitle}</p> : null}</div>
      {action}
    </header>
    {children}
  </section>;
}

function Field({ label, value, children }: { label: string; value?: ReactNode; children?: ReactNode }) {
  return <div className="field"><dt>{label}</dt><dd>{children ?? value ?? "—"}</dd></div>;
}

const readinessReasonLabels: Record<string, string> = {
  notification_not_approved: "原通知正文未保持批准状态",
  simulation_not_dispatchable: "受控演练事件不可进入发送链路",
  outbox_not_approved: "目标与范围尚未独立批准",
  target_config_invalid: "固定目标配置无效",
  target_not_configured: "目标已不在当前 allowlist",
  target_config_changed: "目标配置指纹已变化",
  target_disabled: "固定目标当前已停用",
  local_preview_not_dispatchable: "当前目标仅允许本地预览",
  delivery_not_authorized: "外部发送尚未获得授权",
  dispatch_adapter_unavailable: "没有可用且获授权的发送适配器",
};

const readinessCheckLabels: Record<string, string> = {
  notification_approved: "通知正文已批准",
  event_not_simulation: "事件不是受控演练",
  outbox_approved: "目标与范围已批准",
  target_config_valid: "固定目标配置有效",
  target_config_current: "目标配置指纹仍一致",
  target_enabled: "目标当前启用",
  external_channel: "目标是外部通道",
  delivery_authorized: "外部发送已获授权",
  dispatch_adapter_available: "发送适配器可用",
};

function ReceiptList({ receipts }: { receipts: JsonRecord[] }) {
  if (!receipts.length) {
    return <EmptyState title="尚无发送前复核 receipt" body="Outbox 独立批准后，可记录一次零副作用 preflight 来证明当前阻断原因。" />;
  }
  return <div className="dispatch-receipt-list">{receipts.map((receipt) => <article key={asText(receipt.dispatch_id)}>
    <header>
      <span><strong>尝试 #{asNumber(receipt.attempt_no)}</strong><small>{formatDate(receipt.created_at)}</small></span>
      <StatusBadge value={receipt.outcome} />
    </header>
    <p>{readinessReasonLabels[asText(receipt.reason_code)] ?? asText(receipt.reason_code)}</p>
    <dl className="field-grid">
      <Field label="外部写入" value={asBoolean(receipt.external_write) ? "1" : "0"} />
      <Field label="回读" value={asText(receipt.readback_status)} />
      <Field label="Outbox 版本" value={`v${asNumber(receipt.outbox_version)}`} />
      <Field label="耗时" value={`${asNumber(receipt.duration_ms)} ms`} />
    </dl>
  </article>)}</div>;
}

export function NotificationOutboxPage() {
  const { outboxId = "" } = useParams();
  const resource = useResource(() => api.notificationOutbox(outboxId), [outboxId]);
  const outbox = asRecord(resource.data);
  const approvals = asRows(outbox, "approvals");
  const receipts = asRows(outbox, "dispatch_receipts");
  const readiness = asRecord(outbox.dispatch_readiness);
  const checks = asRecord(readiness.checks);
  const boundary = asRecord(outbox.boundary);
  const status = asText(outbox.status, "draft");

  const [reviewer, setReviewer] = useState("scope_reviewer");
  const [reviewNote, setReviewNote] = useState("");
  const [targetScopeConfirmed, setTargetScopeConfirmed] = useState(false);
  const [reviewNoDispatchConfirmed, setReviewNoDispatchConfirmed] = useState(false);
  const [reviewPending, setReviewPending] = useState<"reviewed" | "approved" | "rejected" | null>(null);
  const [reviewError, setReviewError] = useState<unknown>(null);

  const [preflightActor, setPreflightActor] = useState("local_operator");
  const [preflightReason, setPreflightReason] = useState("");
  const [preflightConfirmed, setPreflightConfirmed] = useState(false);
  const [preflightPending, setPreflightPending] = useState(false);
  const [preflightError, setPreflightError] = useState<unknown>(null);

  function resetReviewConfirmations() {
    setTargetScopeConfirmed(false);
    setReviewNoDispatchConfirmed(false);
  }

  async function review(nextStatus: "reviewed" | "approved" | "rejected") {
    setReviewPending(nextStatus);
    setReviewError(null);
    try {
      await api.reviewNotificationOutbox(outboxId, {
        status: nextStatus,
        reviewer,
        note: reviewNote,
        payload_hash: asText(outbox.payload_hash),
        target_config_fingerprint: asText(outbox.target_config_fingerprint),
        expected_version: asNumber(outbox.current_version),
        confirm_target_scope: true,
        confirm_no_dispatch: true,
      });
      setReviewNote("");
      resetReviewConfirmations();
      resource.refresh();
    } catch (error) {
      setReviewError(error);
    } finally {
      setReviewPending(null);
    }
  }

  async function runPreflight() {
    setPreflightPending(true);
    setPreflightError(null);
    try {
      await api.preflightNotificationDispatch(outboxId, {
        actor: preflightActor,
        reason: preflightReason,
        payload_hash: asText(outbox.payload_hash),
        target_config_fingerprint: asText(outbox.target_config_fingerprint),
        expected_version: asNumber(outbox.current_version),
        confirm_preflight_only: true,
      });
      setPreflightReason("");
      setPreflightConfirmed(false);
      resource.refresh();
    } catch (error) {
      setPreflightError(error);
    } finally {
      setPreflightPending(false);
    }
  }

  const nextReviewStatus = status === "draft" ? "reviewed" : status === "reviewed" ? "approved" : null;
  const reasonCode = asText(readiness.reason_code, "outbox_not_approved");
  const eventId = asText(outbox.event_id);

  return <div className="page">
    <Link className="back-link" to={eventId ? `/compliance-watch/changes/${encodeURIComponent(eventId)}/notification-preview` : "/compliance-watch/changes"}><ArrowLeft size={15} />返回通知正文审核</Link>
    <PageHeader
      eyebrow="OUTBOX & PREFLIGHT"
      title="通知 Outbox 发送前复核"
      description="正文、目标范围、发送授权和实际副作用分层控制。当前页面只能准备、审批和记录阻断证据，不能发送。"
      action={<button className="button button--ghost" onClick={resource.refresh}><RefreshCw size={16} />刷新</button>}
    />
    <div className="guardrail-strip" role="note">
      <span><LockKeyhole size={15} />固定目标 allowlist</span>
      <span><ShieldCheck size={15} />payload / 目标指纹绑定</span>
      <span><FileCheck2 size={15} />receipt 追加不可变</span>
      <span><ShieldAlert size={15} />dispatch endpoint 不存在</span>
    </div>
    {resource.loading ? <LoadingState /> : null}
    {resource.error ? <ErrorState error={resource.error} onRetry={resource.refresh} /> : null}
    {!resource.loading && !resource.error ? <>
      <div className="outbox-readiness-banner" role="status">
        <ShieldAlert />
        <div><strong>发送保持阻断</strong><span>{readinessReasonLabels[reasonCode] ?? reasonCode}</span></div>
        <StatusBadge value="blocked" />
      </div>
      <div className="detail-layout notification-layout">
        <div className="detail-layout__main">
          <Panel title="绑定对象" subtitle="身份字段与 payload/目标指纹不可覆盖；配置漂移后必须重新准备。" action={<StatusBadge value={status} />}>
            <dl className="field-grid outbox-binding-grid">
              <Field label="固定目标" value={asText(outbox.target_label, asText(outbox.target_id))} />
              <Field label="通道" value={asText(outbox.channel)} />
              <Field label="Outbox 版本" value={`v${asNumber(outbox.current_version)}`} />
              <Field label="通知状态"><StatusBadge value={outbox.notification_status} /></Field>
              <Field label="事件研判"><StatusBadge value={outbox.event_review_status} /></Field>
              <Field label="受控演练" value={asBoolean(outbox.simulation) ? "是" : "否"} />
            </dl>
            <div className="outbox-hash-stack">
              <span><strong>Payload hash</strong><code>{asText(outbox.payload_hash)}</code></span>
              <span><strong>目标配置指纹</strong><code>{asText(outbox.target_config_fingerprint)}</code></span>
            </div>
          </Panel>

          <Panel title={`目标 / 范围审核履历（${approvals.length}）`} subtitle="正文批准不等于目标批准；每一步都绑定当前版本与两份哈希。">
            {approvals.length ? <div className="review-list">{approvals.map((approval) => <div key={asText(approval.approval_id)}>
              <StatusBadge value={approval.status} />
              <span><strong>{asText(approval.reviewer)}</strong><p>{asText(approval.note)}</p></span>
              <time>v{asNumber(approval.outbox_version)} · {formatDate(approval.created_at)}</time>
            </div>)}</div> : <EmptyState title="尚未独立审核目标范围" body="先完成 reviewed，再由另一轮明确动作进入 approved；不能从 draft 跳过。" />}
          </Panel>

          <Panel title={`发送前复核 receipt（${receipts.length}）`} subtitle="固定 outcome / reason code / readback 状态可在不读取正文的情况下解释阻断。">
            <ReceiptList receipts={receipts} />
          </Panel>
        </div>

        <aside className="detail-layout__side outbox-action-rail">
          <Panel title="当前发送门" subtitle="每项检查均由服务端重新计算，浏览器不是权限边界。">
            <div className="outbox-check-list">{Object.entries(checks).map(([key, value]) => <div key={key} className={asBoolean(value) ? "is-pass" : "is-blocked"}>
              {asBoolean(value) ? <CheckCircle2 size={15} /> : <XCircle size={15} />}
              <span>{readinessCheckLabels[key] ?? key}</span>
            </div>)}</div>
            <dl className="field-grid field-grid--single">
              <Field label="外部写入" value={asBoolean(boundary.external_write) ? "1" : "0"} />
              <Field label="发送端点" value={asBoolean(boundary.dispatch_available) ? "可用" : "不存在"} />
              <Field label="回读能力" value={asBoolean(boundary.readback_available) ? "可用" : "不可用"} />
              <Field label="身份校验" value={asBoolean(boundary.identity_verified) ? "已验证" : "本机标签，不是身份"} />
            </dl>
          </Panel>

          {nextReviewStatus ? <Panel title={nextReviewStatus === "reviewed" ? "核对目标与范围" : "批准本地 Outbox"} subtitle="审核本身不会调用网络，也不会赋予生产发送权限。">
            <div className="review-form outbox-review-form">
              <label className="form-field"><span>审核人审计标签</span><input minLength={2} maxLength={120} value={reviewer} onChange={(event) => { setReviewer(event.target.value); resetReviewConfirmations(); }} /></label>
              <label className="form-field"><span>审核说明</span><textarea minLength={4} maxLength={1000} value={reviewNote} placeholder="说明已核对的目标、范围与限制。" onChange={(event) => { setReviewNote(event.target.value); resetReviewConfirmations(); }} /></label>
              <label className="project-control-confirm"><input type="checkbox" checked={targetScopeConfirmed} onChange={(event) => setTargetScopeConfirmed(event.target.checked)} /><span><strong>我已核对固定目标和范围</strong><small>目标配置变化后当前 Outbox 将失效。</small></span></label>
              <label className="project-control-confirm"><input type="checkbox" checked={reviewNoDispatchConfirmed} onChange={(event) => setReviewNoDispatchConfirmed(event.target.checked)} /><span><strong>我确认审核不会发送</strong><small>本机审计标签不构成 SSO 或外部授权。</small></span></label>
              {reviewError ? <ErrorState error={reviewError} /> : null}
              <div className="button-stack">
                <button className="button button--primary" disabled={reviewer.trim().length < 2 || reviewNote.trim().length < 4 || !targetScopeConfirmed || !reviewNoDispatchConfirmed || reviewPending !== null} onClick={() => void review(nextReviewStatus)}><ShieldCheck size={16} />{reviewPending === nextReviewStatus ? "正在记录…" : nextReviewStatus === "reviewed" ? "标记目标已复核" : "批准本地 Outbox"}</button>
                <button className="button button--danger-ghost" disabled={reviewer.trim().length < 2 || reviewNote.trim().length < 4 || !targetScopeConfirmed || !reviewNoDispatchConfirmed || reviewPending !== null} onClick={() => void review("rejected")}><XCircle size={16} />{reviewPending === "rejected" ? "正在记录…" : "驳回 Outbox"}</button>
              </div>
            </div>
          </Panel> : null}

          {status === "approved" ? <Panel title="记录发送前复核" subtitle="只生成 blocked receipt；不会发送、不会回读、不会改变 Outbox 状态。">
            <div className="review-form outbox-preflight-form">
              <label className="form-field"><span>操作人审计标签</span><input minLength={2} maxLength={120} value={preflightActor} onChange={(event) => { setPreflightActor(event.target.value); setPreflightConfirmed(false); }} /></label>
              <label className="form-field"><span>复核说明</span><textarea minLength={4} maxLength={1000} value={preflightReason} placeholder="记录本次检查目的；正文不会进入普通审计。" onChange={(event) => { setPreflightReason(event.target.value); setPreflightConfirmed(false); }} /></label>
              <label className="project-control-confirm"><input type="checkbox" checked={preflightConfirmed} onChange={(event) => setPreflightConfirmed(event.target.checked)} /><span><strong>我确认只执行 preflight</strong><small>该动作固定 external_write=0、readback=not_attempted。</small></span></label>
              {preflightError ? <ErrorState error={preflightError} /> : null}
              <button className="button button--primary" disabled={preflightActor.trim().length < 2 || preflightReason.trim().length < 4 || !preflightConfirmed || preflightPending} onClick={() => void runPreflight()}><FileCheck2 size={16} />{preflightPending ? "正在记录…" : "记录阻断证据（不会发送）"}</button>
            </div>
          </Panel> : null}
        </aside>
      </div>
    </> : null}
  </div>;
}
