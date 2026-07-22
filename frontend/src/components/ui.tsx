import type { ReactNode } from "react";
import { AlertTriangle, ArrowUpRight, Inbox, LoaderCircle, WifiOff } from "lucide-react";
import { Link } from "react-router-dom";

const STATUS_LABELS: Record<string, string> = {
  unknown: "状态未知",
  uninitialized: "尚未初始化",
  healthy: "正常可用",
  success: "已完成",
  active: "使用中",
  archived: "已归档",
  active_test: "试运行中",
  available: "可用",
  partial: "部分可用",
  degraded: "部分受限",
  unavailable: "暂不可用",
  missing: "尚缺资料",
  critical: "需要立即处理",
  failed: "未成功",
  blocked: "已阻止",
  pending: "待处理",
  pending_review: "待人工判断",
  needs_review: "待复核",
  reviewed: "已复核",
  previewed: "等待复核",
  approved: "已确认",
  rejected: "未通过",
  candidate: "候选",
  official: "官方来源",
  institutional: "认证机构",
  valid_update: "确认有变化",
  false_positive: "误报",
  needs_followup: "需要跟进",
  watch: "继续观察",
  not_applicable: "不适用",
  closed: "已关闭",
  open: "处理中",
  escalated: "已升级",
  paused: "已暂停",
  disabled: "未启用",
  draft: "草稿",
  ready: "可以继续",
  ready_for_review: "等待复核",
  manual_ready: "可人工执行",
  stale: "需要重新核对",
  scope_confirmed: "资料范围已确认",
  metadata_only: "仅有资料信息",
  current: "当前版本",
  original: "正式公报",
  upcoming: "即将实施",
  historical: "历史版本",
  withdrawn: "已撤回",
  superseded: "已被替代",
  corroborated: "已有佐证",
  confirmed: "已确认",
  unassessed: "待评估",
  documentation_only: "仅供查阅",
  authentic: "正式文本",
  informative: "标准公开信息",
  not_started: "尚未开始",
  unchanged: "没有变化",
  add: "新增内容",
  delete: "删除内容",
  replace: "内容变更",
  added: "新增内容",
  removed: "删除内容",
  modified: "内容变更",
  planned: "已计划",
  scheduled: "已排期",
  in_progress: "进行中",
  in_execution: "执行中",
  analysis_in_progress: "根因分析中",
  corrective_action_in_progress: "整改中",
  verification_pending: "等待验证",
  not_attempted: "未尝试",
  local_markdown: "本地预览",
  feishu: "飞书",
  email: "邮件",
  completed: "已完成",
  cancelled: "已取消",
};

export function statusLabel(value: unknown) {
  const text = typeof value === "string" ? value : "unknown";
  return STATUS_LABELS[text] ?? text.replaceAll("_", " ");
}

export function StatusBadge({ value }: { value: unknown }) {
  const text = typeof value === "string" ? value : "unknown";
  const kind = ["healthy", "success", "active", "active_test", "valid_update", "available", "official", "institutional"].includes(text)
    ? "success"
    : ["critical", "failed", "blocked", "false_positive"].includes(text)
      ? "critical"
    : ["partial", "degraded", "pending_review", "candidate", "watch"].includes(text)
      ? "warning"
      : "neutral";
  return <span className={`badge badge--${kind}`}>{statusLabel(text)}</span>;
}

export function SeverityBadge({ value }: { value: unknown }) {
  const text = typeof value === "string" ? value : "P3";
  return <span className={`severity severity--${text.toLowerCase()}`}>{text}</span>;
}

export function LocalActorHelp() {
  return <small>仅用于本机协作记录，不等于组织身份验证或正式电子签名。</small>;
}

export function LoadingState({ label = "正在读取资料…" }: { label?: string }) {
  return (
    <div className="state-panel" role="status">
      <LoaderCircle className="spin" size={22} />
      <strong>{label}</strong>
      <span>正在读取当前资料，不会用示例内容代替真实结果。</span>
    </div>
  );
}

export function ErrorState({ error, onRetry, message }: { error: unknown; onRetry?: () => void; message?: string }) {
  const offline = !navigator.onLine;
  const detail = message ?? (error instanceof Error ? error.message : "当前资料入口返回了未知错误。");
  return (
    <div className="state-panel state-panel--error" role="alert">
      {offline ? <WifiOff size={22} /> : <AlertTriangle size={22} />}
      <strong>数据读取失败</strong>
      <span>{detail}{offline ? " 当前设备同时报告离线，请一并检查网络与本机服务。" : ""}</span>
      {onRetry ? <button onClick={onRetry}>重试</button> : null}
    </div>
  );
}

export function EmptyState({ title, body, action }: { title: string; body: string; action?: ReactNode }) {
  return (
    <div className="state-panel">
      <Inbox size={22} />
      <strong role="heading" aria-level={2}>{title}</strong>
      <span>{body}</span>
      {action}
    </div>
  );
}

export function PageHeader({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow: string;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="page-header">
      <div>
        <div className="eyebrow">{eyebrow}</div>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {action ? <div className="page-header__actions">{action}</div> : null}
    </div>
  );
}

export function RouteLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link className="route-link" to={to}>
      {children}
      <ArrowUpRight size={15} aria-hidden="true" />
    </Link>
  );
}
