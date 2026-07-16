import {
  CheckCircle2,
  History,
  Link2,
  ShieldCheck,
  TriangleAlert,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  api,
  formatDate,
  type CertificationProjectConfigurationBaselineSignoffSupportBody,
  type CertificationProjectDetailResponse,
} from "../../api/client";
import { ErrorState } from "../../components/ui";

type Baseline = CertificationProjectDetailResponse["configuration_baselines"][number];
type Signoff = CertificationProjectDetailResponse["technical_signoffs"][number];
type Support = Baseline["signoff_supports"][number];
type SupportDisposition = CertificationProjectConfigurationBaselineSignoffSupportBody["support_disposition"];

const dispositionOptions: Array<{ value: SupportDisposition; label: string }> = [
  { value: "supports", label: "支持该签字范围" },
  { value: "does_not_support", label: "不支持该签字范围" },
  { value: "needs_followup", label: "仍需跟进后判断" },
];

const dispositionLabels = Object.fromEntries(
  dispositionOptions.map((item) => [item.value, item.label]),
) as Record<SupportDisposition, string>;

function dispositionTone(support: Support) {
  if (support.binding_state === "stale") return "critical";
  if (support.support_disposition === "supports") return "success";
  if (support.support_disposition === "needs_followup") return "warning";
  return "neutral";
}

export function ConfigurationSignoffSupport({
  projectId,
  projectUpdatedAt,
  projectStatus,
  baseline,
  signoffs,
  isOpen,
  disabled,
  onOpen,
  onClose,
  onChanged,
}: {
  projectId: string;
  projectUpdatedAt: string;
  projectStatus: string;
  baseline: Baseline;
  signoffs: CertificationProjectDetailResponse["technical_signoffs"];
  isOpen: boolean;
  disabled: boolean;
  onOpen: () => void;
  onClose: (message?: string) => void;
  onChanged: (data: CertificationProjectDetailResponse) => void;
}) {
  const defaultSignoffCode = baseline.signoff_supports[0]?.signoff_code
    ?? signoffs[0]?.signoff_code
    ?? "";
  const [selectedSignoffCode, setSelectedSignoffCode] = useState(defaultSignoffCode);
  const [supportDisposition, setSupportDisposition] = useState<SupportDisposition>(
    baseline.technical_review?.decision === "accepted" ? "supports" : "needs_followup",
  );
  const [supportScope, setSupportScope] = useState("");
  const [limitations, setLimitations] = useState("");
  const [professionalRole, setProfessionalRole] = useState("");
  const [actor, setActor] = useState("");
  const [reason, setReason] = useState("");
  const [scopeConfirmed, setScopeConfirmed] = useState(false);
  const [boundaryConfirmed, setBoundaryConfirmed] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const existingSupport = useMemo(
    () => baseline.signoff_supports.find(
      (support) => support.signoff_code === selectedSignoffCode,
    ),
    [baseline.signoff_supports, selectedSignoffCode],
  );
  const selectedSignoff = signoffs.find(
    (signoff) => signoff.signoff_code === selectedSignoffCode,
  );

  function resetConfirmations() {
    setScopeConfirmed(false);
    setBoundaryConfirmed(false);
    setError(null);
  }

  function loadSupport(signoffCode: string) {
    const support = baseline.signoff_supports.find(
      (item) => item.signoff_code === signoffCode,
    );
    setSelectedSignoffCode(signoffCode);
    setSupportDisposition(
      support?.support_disposition
        ?? (baseline.technical_review?.decision === "accepted" ? "supports" : "needs_followup"),
    );
    setSupportScope(support?.support_scope ?? "");
    setLimitations(support?.limitations ?? "");
    setProfessionalRole(support?.professional_role ?? baseline.technical_review?.professional_role ?? "");
    setActor(support?.mapped_by ?? baseline.technical_review?.reviewed_by ?? "");
    setReason("");
    resetConfirmations();
  }

  useEffect(() => {
    if (!isOpen) return;
    loadSupport(defaultSignoffCode);
    // Rebind the form whenever the immutable baseline or professional review changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    isOpen,
    baseline.baseline_id,
    baseline.current_version,
    baseline.technical_review?.current_version,
    defaultSignoffCode,
  ]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    const review = baseline.technical_review;
    if (projectStatus !== "active" || !review || review.binding_state !== "current") {
      setError(new Error("只有 active 项目的当前专业复核可以建立签字支持映射。"));
      return;
    }
    if (!selectedSignoff) {
      setError(new Error("请选择一个当前项目的技术签字点。"));
      return;
    }
    if (supportDisposition === "supports" && review.decision !== "accepted") {
      setError(new Error("只有当前已接受的专业复核才能标记为支持签字范围。"));
      return;
    }
    if (supportScope.trim().length < 8 || limitations.trim().length < 4) {
      setError(new Error("支持范围至少需要 8 个字符，限制至少需要 4 个字符。"));
      return;
    }
    if (professionalRole.trim().length < 2 || actor.trim().length < 2 || reason.trim().length < 4) {
      setError(new Error("请填写专业角色、操作人和至少 4 个字符的映射原因。"));
      return;
    }
    if (!scopeConfirmed || !boundaryConfirmed) {
      setError(new Error("请完成复核/签字范围与非签字/Gate 边界两项确认。"));
      return;
    }

    setPending(true);
    try {
      const updated = await api.mapCertificationProjectConfigurationBaselineSignoffSupport(
        projectId,
        baseline.baseline_id,
        selectedSignoff.signoff_code,
        {
          support_disposition: supportDisposition,
          support_scope: supportScope.trim(),
          limitations: limitations.trim(),
          expected_project_updated_at: projectUpdatedAt,
          expected_baseline_version: baseline.current_version,
          expected_review_version: review.current_version,
          expected_support_version: existingSupport?.current_version ?? 0,
          actor: actor.trim(),
          professional_role: professionalRole.trim(),
          reason: reason.trim(),
          confirm_review_and_signoff_scope: true,
          acknowledge_support_not_signoff_decision: true,
        },
      );
      onChanged(updated);
      onClose(`已记录“${selectedSignoff.signoff_label}”人工支持映射；签字状态与 Gate 未改变`);
    } catch (mutationError) {
      setError(mutationError);
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="project-configuration-signoff-support">
      <header>
        <div>
          <span><Link2 /><strong>九签字支持映射</strong></span>
          <small>人工说明当前专业复核可支持的独立签字范围；映射本身不是签字证据或 Gate 决定。</small>
        </div>
        <button
          className="project-manage-button"
          type="button"
          disabled={
            disabled
            || projectStatus !== "active"
            || !baseline.technical_review
            || baseline.technical_review.binding_state !== "current"
          }
          onClick={onOpen}
        >
          <Link2 />{baseline.signoff_supports.length ? "建立或更新映射" : "建立人工映射"}
        </button>
      </header>

      {baseline.signoff_supports.length ? (
        <div className="project-configuration-signoff-support-list">
          {baseline.signoff_supports.map((support) => (
            <article key={support.support_id} className={support.binding_state === "stale" ? "is-stale" : ""}>
              <header>
                <span>
                  {support.binding_state === "stale" ? <TriangleAlert /> : <CheckCircle2 />}
                  <strong>{support.signoff_label}</strong>
                </span>
                <span className={`badge badge--${dispositionTone(support)}`}>
                  {support.binding_state === "stale"
                    ? "映射已失效"
                    : dispositionLabels[support.support_disposition]}
                </span>
              </header>
              <p>{support.support_scope}</p>
              <small>限制：{support.limitations}</small>
              <div>
                <em>专业复核 v{support.review_version_no}</em>
                <em>签字状态：{support.signoff_status}</em>
                <em>{support.mapped_by} · {support.professional_role}</em>
              </div>
              <details>
                <summary><History />支持映射不可变履历 · {support.versions.length}</summary>
                <ol>
                  {support.versions.map((version) => (
                    <li key={version.support_version_id}>
                      <strong>映射 v{version.version_no} · {dispositionLabels[version.support_disposition]}</strong>
                      <span>{version.support_scope}</span>
                      <small>限制：{version.limitations} · 专业复核 v{version.review_version_no} · {formatDate(version.created_at)}</small>
                    </li>
                  ))}
                </ol>
              </details>
            </article>
          ))}
        </div>
      ) : (
        <div className="project-configuration-signoff-support-empty">
          <ShieldCheck />
          <span><strong>尚无人工支持映射</strong><small>专业复核已单独保留；责任人仍需明确它与九个签字点之间的支持范围和限制。</small></span>
        </div>
      )}

      {isOpen ? (
        <form className="project-configuration-signoff-support-form" onSubmit={submit}>
          <header>
            <div>
              <strong>绑定当前专业复核 v{baseline.technical_review?.current_version}</strong>
              <small>基线或专业复核修订后，本映射自动失效并要求重新核对。</small>
            </div>
            <button type="button" className="button button--ghost" onClick={() => onClose()}>取消</button>
          </header>
          <div className="form-grid form-grid--two">
            <label className="form-field">
              <span>技术签字点 *</span>
              <select
                value={selectedSignoffCode}
                onChange={(event) => loadSupport(event.target.value)}
              >
                {signoffs.map((signoff) => (
                  <option key={signoff.signoff_code} value={signoff.signoff_code}>
                    {signoff.signoff_label} · {signoff.status}
                  </option>
                ))}
              </select>
            </label>
            <label className="form-field">
              <span>支持处置 *</span>
              <select
                value={supportDisposition}
                onChange={(event) => {
                  setSupportDisposition(event.target.value as SupportDisposition);
                  resetConfirmations();
                }}
              >
                {dispositionOptions.map((option) => (
                  <option key={option.value} value={option.value}>{option.label}</option>
                ))}
              </select>
            </label>
          </div>
          <label className="form-field">
            <span>支持范围 *</span>
            <textarea
              required
              minLength={8}
              maxLength={2000}
              value={supportScope}
              onChange={(event) => { setSupportScope(event.target.value); resetConfirmations(); }}
              placeholder="说明当前专业复核可支持该签字点的哪些对象、型号、配置和结论范围"
            />
          </label>
          <label className="form-field">
            <span>限制与未覆盖项 *</span>
            <textarea
              required
              minLength={4}
              maxLength={2000}
              value={limitations}
              onChange={(event) => { setLimitations(event.target.value); resetConfirmations(); }}
              placeholder="明确仍需独立核对的测试、法规、报告、身份或其他边界"
            />
          </label>
          <div className="form-grid form-grid--two">
            <label className="form-field"><span>本次专业角色 *</span><input required minLength={2} maxLength={160} value={professionalRole} onChange={(event) => { setProfessionalRole(event.target.value); resetConfirmations(); }} /></label>
            <label className="form-field"><span>映射人 / 操作人 *</span><input required minLength={2} maxLength={120} value={actor} onChange={(event) => { setActor(event.target.value); resetConfirmations(); }} /><small>本机审计标签，不是登录身份或电子签名。</small></label>
          </div>
          <label className="form-field"><span>映射原因 *</span><input required minLength={4} maxLength={1000} value={reason} onChange={(event) => { setReason(event.target.value); resetConfirmations(); }} placeholder="说明本次建立或改判映射的原因" /></label>
          <label className="project-control-confirm">
            <input type="checkbox" checked={scopeConfirmed} onChange={(event) => setScopeConfirmed(event.target.checked)} />
            <span><strong>我确认已逐项核对当前专业复核与所选技术签字范围</strong><small>支持范围和限制由责任人人工填写，系统不自动推荐或推断。</small></span>
          </label>
          <label className="project-control-confirm">
            <input type="checkbox" checked={boundaryConfirmed} onChange={(event) => setBoundaryConfirmed(event.target.checked)} />
            <span><strong>我确认本映射不完成技术签字、不增加签字证据，也不批准 Gate</strong><small>正式签字仍必须由已分配签字人在独立工作台提交结论和对象级证据。</small></span>
          </label>
          {error ? <ErrorState error={error} /> : null}
          <footer>
            <button className="button button--primary" disabled={pending || !scopeConfirmed || !boundaryConfirmed}>
              <Link2 />{pending ? "正在记录…" : "保存人工支持映射"}
            </button>
            <span>项目令牌 {formatDate(projectUpdatedAt)} · 映射版本 {existingSupport?.current_version ?? 0}</span>
          </footer>
        </form>
      ) : null}
    </section>
  );
}
