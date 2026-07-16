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
  LocalActorHelp,
  PageHeader,
  StatusBadge,
  statusLabel,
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
  notification_not_approved: "通知内容尚未保持确认状态，需要返回上一步重新核对。",
  simulation_not_dispatchable: "这是受控演练记录，不能进入真实发送流程。",
  outbox_not_approved: "接收对象与范围尚未完成独立确认。",
  target_config_invalid: "固定接收对象的配置不完整，暂不能继续。",
  target_not_configured: "接收对象已不在当前固定清单中，需要重新选择。",
  target_config_changed: "接收对象配置已经变化，需要返回通知草稿重新准备范围。",
  target_disabled: "当前接收对象已停用，需要重新选择。",
  local_preview_not_dispatchable: "当前目标仅允许本地预览",
  delivery_not_authorized: "外部发送尚未获得授权",
  dispatch_adapter_unavailable: "尚未配置并授权真实发送方式",
};

const readinessCheckLabels: Record<string, string> = {
  notification_approved: "通知内容已经确认",
  event_not_simulation: "不是受控演练记录",
  outbox_approved: "接收对象与范围已经确认",
  target_config_valid: "固定接收对象配置完整",
  target_config_current: "接收对象配置没有变化",
  target_enabled: "接收对象当前可选",
  external_channel: "接收对象不是本地预览",
  delivery_authorized: "外部发送已获授权",
  dispatch_adapter_available: "真实发送方式已配置并授权",
};

const unknownReadinessReason = "存在尚未识别的发送阻断，请联系管理员查看技术记录。";

function ReceiptList({ receipts }: { receipts: JsonRecord[] }) {
  if (!receipts.length) {
    return <EmptyState title="尚未检查发送条件" body="接收对象与范围确认后，可以再次检查当前为什么不能发送；检查本身不会发送消息。" />;
  }
  return <div className="dispatch-receipt-list">{receipts.map((receipt) => <article key={asText(receipt.dispatch_id)}>
    <header>
      <span><strong>尝试 #{asNumber(receipt.attempt_no)}</strong><small>{formatDate(receipt.created_at)}</small></span>
      <StatusBadge value={receipt.outcome} />
    </header>
    <p>{readinessReasonLabels[asText(receipt.reason_code)] ?? unknownReadinessReason}</p>
    <dl className="field-grid">
      <Field label="是否对外发送" value={asBoolean(receipt.external_write) ? "是" : "否"} />
      <Field label="是否取得发送结果" value={statusLabel(receipt.readback_status)} />
      <Field label="范围记录版本" value={`v${asNumber(receipt.outbox_version)}`} />
      <Field label="检查耗时" value={`${asNumber(receipt.duration_ms)} ms`} />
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
  const hasOutbox = Boolean(asText(outbox.outbox_id, ""));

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
      eyebrow="通知对象与发送范围"
      title="核对接收对象和发送条件"
      description="在通知内容确认后，单独核对接收对象、适用范围和当前阻断原因。这里不会发送消息，也不会赋予外部发送权限。"
      action={<button className="button button--ghost" onClick={resource.refresh}><RefreshCw size={16} />刷新</button>}
    />
    <div className="guardrail-strip" role="note">
      <span><LockKeyhole size={15} />接收对象来自固定清单</span>
      <span><ShieldCheck size={15} />内容或对象变化后需重核</span>
      <span><FileCheck2 size={15} />每次检查保留本机记录</span>
      <span><ShieldAlert size={15} />当前没有真实发送功能</span>
    </div>
    {resource.loading ? <LoadingState label="正在读取接收对象和发送条件…" /> : null}
    {resource.error ? <ErrorState error={resource.error} onRetry={resource.refresh} message="当前接收范围记录暂时无法读取。请重试；失败不会触发发送或改变现有审核状态。" /> : null}
    {!resource.loading && !resource.error && !hasOutbox ? <EmptyState title="找不到这份接收范围记录" body="该记录可能已失效或地址不完整。请返回通知草稿，从当前固定接收对象重新准备。" /> : null}
    {!resource.loading && !resource.error && hasOutbox ? <>
      <div className="outbox-readiness-banner" role="status">
        <ShieldAlert />
        <div><strong>当前不能发送</strong><span>{readinessReasonLabels[reasonCode] ?? unknownReadinessReason}</span></div>
        <StatusBadge value="blocked" />
      </div>
      <div className="detail-layout notification-layout">
        <div className="detail-layout__main">
          <Panel title="本次接收对象与范围" subtitle="接收对象或通知内容发生变化后，需要返回上一步重新准备并核对。" action={<StatusBadge value={status} />}>
            <dl className="field-grid outbox-binding-grid">
              <Field label="固定接收对象" value={asText(outbox.target_label, "接收对象待核对")} />
              <Field label="接收方式" value={statusLabel(outbox.channel)} />
              <Field label="范围记录版本" value={`v${asNumber(outbox.current_version)}`} />
              <Field label="通知状态"><StatusBadge value={outbox.notification_status} /></Field>
              <Field label="法规变化判断"><StatusBadge value={outbox.event_review_status} /></Field>
              <Field label="受控演练" value={asBoolean(outbox.simulation) ? "是" : "否"} />
            </dl>
            <details className="outbox-technical-details">
              <summary>查看技术核对信息（管理用途）</summary>
              <div className="outbox-hash-stack">
                <span><strong>内容校验值</strong><code>{asText(outbox.payload_hash)}</code></span>
                <span><strong>接收对象配置校验值</strong><code>{asText(outbox.target_config_fingerprint)}</code></span>
              </div>
            </details>
          </Panel>

          <Panel title={`接收对象与范围复核记录（${approvals.length}）`} subtitle="通知内容确认不等于接收范围确认；每次决定只对应当时的内容和对象配置。">
            {approvals.length ? <div className="review-list">{approvals.map((approval) => <div key={asText(approval.approval_id)}>
              <StatusBadge value={approval.status} />
              <span><strong>{asText(approval.reviewer)}</strong><p>{asText(approval.note)}</p></span>
              <time>v{asNumber(approval.outbox_version)} · {formatDate(approval.created_at)}</time>
            </div>)}</div> : <EmptyState title="尚未核对接收对象与范围" body="先记录一次范围复核，再由下一次明确动作完成确认；不能跳过中间核对。" />}
          </Panel>

          <Panel title={`发送条件检查记录（${receipts.length}）`} subtitle="每次检查只记录当时为什么不能发送，不读取或发送通知正文。">
            <ReceiptList receipts={receipts} />
          </Panel>
        </div>

        <aside className="detail-layout__side outbox-action-rail">
          <Panel title="为什么现在不能发送" subtitle="系统会重新检查每个必要条件；页面上的按钮不会绕过发送权限。">
            {Object.keys(checks).length ? <div className="outbox-check-list">{Object.entries(checks).map(([key, value]) => <div key={key} className={asBoolean(value) ? "is-pass" : "is-blocked"}>
              {asBoolean(value) ? <CheckCircle2 size={15} /> : <XCircle size={15} />}
              <span>{readinessCheckLabels[key] ?? "其他发送条件待核对"}</span>
            </div>)}</div> : <EmptyState title="暂无发送条件明细" body="当前记录没有可回放的检查项。请返回通知草稿，从当前固定接收对象重新准备。" />}
            <dl className="field-grid field-grid--single">
              <Field label="是否已对外发送" value={asBoolean(boundary.external_write) ? "是" : "否"} />
              <Field label="真实发送功能" value={asBoolean(boundary.dispatch_available) ? "可用" : "未开放"} />
              <Field label="发送结果确认" value={asBoolean(boundary.readback_available) ? "可用" : "未开放"} />
              <Field label="操作人身份" value={asBoolean(boundary.identity_verified) ? "已验证" : "仅为本机协作标签"} />
            </dl>
          </Panel>

          {nextReviewStatus ? <Panel title={nextReviewStatus === "reviewed" ? "核对接收对象与范围" : "确认本地接收范围"} subtitle="记录本身不会调用网络，也不会赋予真实发送权限。">
            <div className="review-form outbox-review-form">
              <label className="form-field"><span>审核人</span><input minLength={2} maxLength={120} value={reviewer} onChange={(event) => { setReviewer(event.target.value); resetReviewConfirmations(); }} /><LocalActorHelp /></label>
              <label className="form-field"><span>审核说明</span><textarea minLength={4} maxLength={1000} value={reviewNote} placeholder="说明已核对的目标、范围与限制。" onChange={(event) => { setReviewNote(event.target.value); resetReviewConfirmations(); }} /></label>
              <label className="project-control-confirm"><input type="checkbox" checked={targetScopeConfirmed} onChange={(event) => setTargetScopeConfirmed(event.target.checked)} /><span><strong>我已核对固定接收对象和适用范围</strong><small>接收对象配置变化后，需要返回通知草稿重新准备。</small></span></label>
              <label className="project-control-confirm"><input type="checkbox" checked={reviewNoDispatchConfirmed} onChange={(event) => setReviewNoDispatchConfirmed(event.target.checked)} /><span><strong>我确认本次记录不会发送消息</strong><small>本机审核人文字不构成登录身份或外部授权。</small></span></label>
              {reviewError ? <ErrorState error={reviewError} /> : null}
              <div className="button-stack">
                <button className="button button--primary" disabled={reviewer.trim().length < 2 || reviewNote.trim().length < 4 || !targetScopeConfirmed || !reviewNoDispatchConfirmed || reviewPending !== null} onClick={() => void review(nextReviewStatus)}><ShieldCheck size={16} />{reviewPending === nextReviewStatus ? "正在记录…" : nextReviewStatus === "reviewed" ? "记录范围已复核" : "确认本地接收范围"}</button>
                <button className="button button--danger-ghost" disabled={reviewer.trim().length < 2 || reviewNote.trim().length < 4 || !targetScopeConfirmed || !reviewNoDispatchConfirmed || reviewPending !== null} onClick={() => void review("rejected")}><XCircle size={16} />{reviewPending === "rejected" ? "正在记录…" : "驳回当前范围"}</button>
              </div>
            </div>
          </Panel> : null}

          {status === "approved" ? <Panel title="记录发送条件检查" subtitle="只保存本机阻断记录；不会发送、不会确认发送结果，也不会改变当前范围状态。">
            <div className="review-form outbox-preflight-form">
              <label className="form-field"><span>操作人审计标签</span><input minLength={2} maxLength={120} value={preflightActor} onChange={(event) => { setPreflightActor(event.target.value); setPreflightConfirmed(false); }} /></label>
              <label className="form-field"><span>复核说明</span><textarea minLength={4} maxLength={1000} value={preflightReason} placeholder="记录本次检查目的；正文不会进入普通审计。" onChange={(event) => { setPreflightReason(event.target.value); setPreflightConfirmed(false); }} /></label>
              <label className="project-control-confirm"><input type="checkbox" checked={preflightConfirmed} onChange={(event) => setPreflightConfirmed(event.target.checked)} /><span><strong>我确认只检查发送条件</strong><small>该动作不会对外发送，也不会尝试取得发送结果。</small></span></label>
              {preflightError ? <ErrorState error={preflightError} /> : null}
              <button className="button button--primary" disabled={preflightActor.trim().length < 2 || preflightReason.trim().length < 4 || !preflightConfirmed || preflightPending} onClick={() => void runPreflight()}><FileCheck2 size={16} />{preflightPending ? "正在记录…" : "记录阻断证据（不会发送）"}</button>
            </div>
          </Panel> : null}
        </aside>
      </div>
    </> : null}
  </div>;
}
