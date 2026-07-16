import {
  AlertTriangle,
  ArrowLeft,
  ArrowUpRight,
  Braces,
  CheckCircle2,
  DatabaseZap,
  FileSpreadsheet,
  FileText,
  History,
  MapPin,
  RefreshCw,
  Save,
  Search,
  ShieldAlert,
  Workflow,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import {
  api,
  type StructuredSourceDetailResponse,
  type StructuredSourceRecordEvidenceChainResponse,
  type StructuredSourceRecordPreviewResponse,
  type StructuredSourceSheetLocatorCandidatesResponse,
} from "../../api/client";
import { EmptyState, ErrorState, LoadingState, PageHeader } from "../../components/ui";
import { useResource } from "../../hooks/useResource";

const archetypeLabels: Record<string, string> = {
  project_plan_risk: "项目计划与风险",
  product_sample_baseline: "产品/样机与基线",
  regulation_market: "法规与市场准入",
  test_checklist_evidence: "测试/Checklist/证据",
  report_certificate_delivery: "报告/证书与交付",
  institution_resource: "机构与资源",
  navigation_process_experience: "导航/流程/经验",
};

const statusLabels: Record<string, string> = {
  healthy: "健康",
  partial: "部分覆盖",
  degraded: "降级",
  unavailable: "不可用",
  metadata_only: "仅元数据",
  schema_verified: "字段可读 · 业务未确认",
  records_sampled: "样本可读 · 业务未确认",
  screen_observed: "页面观察",
  api_verified: "字段合同已核验 · 业务未确认",
  historical_api_verified: "历史最后成功核验",
  read_only: "只读",
  private: "私有",
  restricted: "受限",
  bitable: "多维表格",
  sheet: "电子表格",
  wiki: "知识库入口",
  not_started: "未开始",
  draft: "审核草稿",
  confirmed: "语义已确认",
  stale: "需重新核对",
};

const mappingBlockerLabels: Record<string, string> = {
  backend_contract_outdated: "本地 API 仍在运行旧合同；请重启 Compliance Watch 服务后再审核",
  field_snapshot_not_api_verified: "当前字段合同尚未通过 API 核验",
  current_schema_snapshot_missing: "当前来源版本缺少可绑定的字段快照",
  normalized_fields_missing: "当前来源合同没有可选的标准字段族",
};

const recordPreviewBlockerLabels: Record<string, string> = {
  backend_contract_outdated: "本地 API 仍在运行旧合同；请重启 Compliance Watch 服务后再预览",
  semantic_mapping_not_confirmed: "字段语义尚未由人工确认",
  record_preview_requires_bitable: "即时记录预览首版只支持已定位的多维表格",
  structured_source_not_healthy: "当前来源健康状态不是 healthy",
  confirmed_preview_fields_missing: "当前语义审核没有可读取的已确认字段",
};

const previewValueStateLabels: Record<string, string> = {
  empty: "空值",
  present: "可见",
  truncated: "已截断",
  hidden: "复杂值已隐藏",
};

const recordEvidenceReasonLabels: Record<string, string> = {
  capture_minimum_record_evidence: "首次保存最小记录证据",
  correct_minimum_record_evidence: "更正既有最小记录证据",
};

const recordPreviewReasonCode = "verify_selected_field_values" as const;

const fieldLabels: Record<string, string> = {
  project: "项目",
  risk: "风险",
  issue: "问题",
  action: "动作",
  evidence_ref: "证据引用",
  certification_body: "认证机构",
  lab: "实验室",
  capability: "能力",
  quote: "报价",
  lead_time: "周期",
  market_path: "市场路径",
  product: "产品",
  product_model: "型号",
  sample_requirement: "样机需求",
  product_baseline: "产品基线",
  market: "市场",
  normative_document: "法规/标准",
  normative_version: "法规版本",
  effective_date: "生效日期",
  market_requirement: "市场要求",
  test_requirement: "测试要求",
  test_case: "测试项目",
  limit: "限值",
  setup: "布置",
  report: "报告",
  certificate: "证书",
  model_coverage: "型号覆盖",
  deliverable_ref: "交付引用",
  requirement: "要求",
  check_item: "检查项",
  implementation_review: "实现评审",
  source_catalog: "来源目录",
  source_archetype: "来源原型",
  retention_policy: "保留规则",
  navigation_ref: "导航引用",
  certification_program: "认证方案",
  official_source_ref: "官方来源引用",
  validity_rule: "有效期规则",
  source_schema_version: "来源结构版本",
  original_field_map: "原字段映射",
  process_template: "流程模板",
  role_capability: "角色能力",
  milestone: "里程碑",
  status_history: "状态履历",
  escalation: "升级",
  certification_project: "认证项目",
  project_risk: "项目风险",
  project_milestone: "项目里程碑",
  test_limit: "测试限值",
  test_setup: "测试布置",
};

const confirmationLabels: Record<string, string> = {
  owner: "责任人",
  deadline: "截止日期",
  closure_status: "关闭状态",
  technical_conclusion: "技术结论",
  contact_freshness: "联系人新鲜度",
  quote_validity: "报价有效期",
  lead_time: "交付周期",
  g2_sample_baseline: "G2 样机基线",
  technical_signoff: "技术签字",
  applicability: "产品适用性",
  official_version: "官方版本",
  jurisdiction_difference: "国家/地区差异",
  test_method: "测试方法",
  limit: "限值",
  equipment_classification: "设备分类",
  technical_review: "技术复核",
  current_role_owner: "当前角色责任",
  process_currency: "流程时效性",
  executor: "执行人",
  planned_date: "计划日期",
  actual_date: "实际日期",
  completion_status: "完成状态",
  technical_acceptance: "技术验收",
  scope: "适用范围",
  final_version: "最终版本",
  implementation_status: "实现状态",
  controlled_product_evidence: "受控产品证据",
  catalog_currency: "目录新鲜度",
  duplicate_policy: "去重规则",
  market_applicability: "市场适用性",
  product_scope: "产品范围",
  validity_date: "有效日期",
};

function label(value: string) {
  return statusLabels[value] ?? archetypeLabels[value] ?? fieldLabels[value] ?? confirmationLabels[value] ?? value;
}

function dateOnly(value?: string | null) {
  if (!value) return "未观察到";
  return /^\d{4}-\d{2}-\d{2}/.test(value) ? value.slice(0, 10) : value;
}

function revision(value: string) {
  if (value === "unavailable") return "未提供稳定 revision";
  if (value.startsWith("schema-sha256:")) return `schema:${value.slice(14, 26)}…`;
  return value;
}

function compactFingerprint(value: string) {
  return value.length > 18 ? `${value.slice(0, 12)}…${value.slice(-4)}` : value;
}

function RegistryStatus({ value }: { value: string }) {
  const tone = ["healthy", "confirmed"].includes(value)
    ? "success"
    : ["api_verified", "schema_verified", "records_sampled"].includes(value)
      ? "info"
    : ["degraded", "unavailable"].includes(value)
      ? "critical"
      : ["partial", "draft", "stale"].includes(value)
        ? "warning"
        : "neutral";
  return <span className={`badge badge--${tone}`}>{label(value)}</span>;
}

function Page({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`page ${className}`.trim()}>{children}</div>;
}

function RegistryBoundary() {
  return (
    <div className="registry-boundary">
      <ShieldAlert size={19} />
      <div>
        <strong>默认只登记来源关系与字段合同；最小记录值另行受控保存</strong>
        <span>只有经即时预览、内容哈希绑定和独立确认的一条记录可保存限量脱敏值；责任、截止、完成、法规适用性和技术结论仍需回到原始来源并由责任人确认。</span>
      </div>
      <span className="badge badge--success">上游只读 · 外部写入 0</span>
    </div>
  );
}

function TagList({ values, empty }: { values: string[]; empty: string }) {
  if (!values.length) return <span className="registry-empty-inline">{empty}</span>;
  return <div className="registry-tags">{values.map((value) => <span key={value}>{label(value)}</span>)}</div>;
}

function SheetLocatorReview({
  detail,
  onReplace,
}: {
  detail: StructuredSourceDetailResponse;
  onReplace: (value: StructuredSourceDetailResponse) => void;
}) {
  const { source } = detail;
  const currentLocator = detail.versions[0]?.source_locator ?? {};
  const selectedSheet = currentLocator.sheet ?? "";
  const [candidates, setCandidates] = useState<StructuredSourceSheetLocatorCandidatesResponse | null>(null);
  const [selectedRef, setSelectedRef] = useState("");
  const [actor, setActor] = useState("");
  const [reason, setReason] = useState("");
  const [confirmWorkbook, setConfirmWorkbook] = useState(false);
  const [acknowledgeLocator, setAcknowledgeLocator] = useState(false);
  const [loading, setLoading] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    setCandidates(null);
    setSelectedRef("");
    setActor("");
    setReason("");
    setConfirmWorkbook(false);
    setAcknowledgeLocator(false);
    setError("");
  }, [source.source_id, source.current_version]);

  if (source.source_kind !== "sheet" || source.field_snapshot_status === "api_verified") {
    return null;
  }

  async function loadCandidates() {
    setLoading(true);
    setError("");
    try {
      const next = await api.structuredSourceSheetLocatorCandidates(source.source_id);
      setCandidates(next);
      setSelectedRef("");
      setConfirmWorkbook(false);
      setAcknowledgeLocator(false);
    } catch (reasonValue) {
      setError(reasonValue instanceof Error ? reasonValue.message : "读取子表元数据失败。");
    } finally {
      setLoading(false);
    }
  }

  async function saveSelection() {
    if (!candidates) return;
    setPending(true);
    setError("");
    try {
      const next = await api.selectStructuredSourceSheetLocator(source.source_id, {
        source_version_no: candidates.source_version_no,
        selection_context_hash: candidates.selection_context_hash,
        candidate_ref: selectedRef,
        actor: actor.trim(),
        reason: reason.trim(),
        confirm_original_workbook_reviewed: true,
        acknowledge_locator_only: true,
      });
      onReplace(next);
    } catch (reasonValue) {
      setError(reasonValue instanceof Error ? reasonValue.message : "保存子表定位失败。");
    } finally {
      setPending(false);
    }
  }

  if (selectedSheet) {
    return (
      <section className="panel sheet-locator-panel">
        <div className="panel__header">
          <div><h2>子表定位与字段核验</h2><p>稳定 locator 已写入 owner-only 清单；仍需通过唯一入口执行只读字段核验。</p></div>
          <span className="badge badge--warning">定位已选 · 待核验</span>
        </div>
        <div className="sheet-locator-next">
          <CheckCircle2 size={18} />
          <div>
            <strong>已保存稳定子表定位</strong>
            <span>子表标题未持久化，尚未读取业务单元格，也没有提升任何业务事实状态。</span>
            <code>python3 scripts/run_certification_refresh.py compliance-watch verify-structured-sources</code>
          </div>
        </div>
      </section>
    );
  }

  const canSubmit = Boolean(
    candidates
    && selectedRef
    && actor.trim().length >= 2
    && reason.trim().length >= 4
    && confirmWorkbook
    && acknowledgeLocator,
  );
  return (
    <section className="panel sheet-locator-panel">
      <div className="panel__header">
        <div><h2>子表定位与字段核验</h2><p>工作簿含多个子表时由责任人选择；系统不会按标题、顺序或首表自动猜测。</p></div>
        <span className="badge badge--warning">人工选择门</span>
      </div>
      {!candidates ? (
        <div className="sheet-locator-intro">
          <FileSpreadsheet size={19} />
          <div>
            <strong>当前缺少稳定子表 locator</strong>
            <span>点击后只读取当前工作簿的子表元数据；不读取单元格、记录或附件，不把标题写入清单与审计。</span>
          </div>
          <button className="button button--secondary" type="button" onClick={() => void loadCandidates()} disabled={loading}>
            <RefreshCw size={15} />{loading ? "读取中…" : "读取当前子表列表"}
          </button>
        </div>
      ) : (
        <form onSubmit={(event) => event.preventDefault()}>
          <div className="sheet-locator-binding">
            <span><Braces size={16} /><strong>绑定当前工作簿元数据</strong></span>
            <code>来源 v{candidates.source_version_no} · {compactFingerprint(candidates.selection_context_hash)}</code>
            <small>{candidates.total} 个候选；选择保存前服务端会再次只读枚举，元数据变化即拒绝。</small>
          </div>
          <fieldset className="sheet-locator-options">
            <legend>选择与该认证来源对应的子表</legend>
            {candidates.items.map((candidate) => (
              <label key={candidate.candidate_ref}>
                <input
                  type="radio"
                  name="sheet-locator-candidate"
                  value={candidate.candidate_ref}
                  checked={selectedRef === candidate.candidate_ref}
                  onChange={() => {
                    setSelectedRef(candidate.candidate_ref);
                    setConfirmWorkbook(false);
                    setAcknowledgeLocator(false);
                  }}
                />
                <span><strong>{candidate.label}</strong><small>子表序号 {candidate.position} · 标题仅用于本次人工辨认</small></span>
              </label>
            ))}
          </fieldset>
          <div className="sheet-locator-review-fields">
            <label><span>审核人（本机审计标签）</span><input value={actor} onChange={(event) => setActor(event.target.value)} maxLength={120} placeholder="请输入审核人" /></label>
            <label><span>选择原因</span><textarea value={reason} onChange={(event) => setReason(event.target.value)} maxLength={1000} rows={3} placeholder="说明为何该子表对应当前来源范围" /></label>
          </div>
          <div className="sheet-locator-confirmations">
            <label><input type="checkbox" checked={confirmWorkbook} onChange={(event) => setConfirmWorkbook(event.target.checked)} /><span>我已回到当前原始工作簿核对子表标题与来源范围。</span></label>
            <label><input type="checkbox" checked={acknowledgeLocator} onChange={(event) => setAcknowledgeLocator(event.target.checked)} /><span>我确认本动作只保存稳定 locator，不确认字段语义、业务值或技术结论。</span></label>
          </div>
          <div className="sheet-locator-actions">
            <span>保存后仍需运行唯一入口字段核验；不会写飞书或自动读取整表。</span>
            <button className="button button--ghost" type="button" onClick={() => void loadCandidates()} disabled={loading || pending}>
              <RefreshCw size={15} />重新读取
            </button>
            <button className="button button--primary" type="button" onClick={() => void saveSelection()} disabled={pending || !canSubmit}>
              <Save size={15} />{pending ? "保存中…" : "保存稳定定位"}
            </button>
          </div>
        </form>
      )}
      {error ? <div className="inline-feedback inline-feedback--error" role="alert">{error}</div> : null}
    </section>
  );
}

function SemanticMappingReview({
  detail,
  onReplace,
}: {
  detail: StructuredSourceDetailResponse;
  onReplace: (value: StructuredSourceDetailResponse) => void;
}) {
  const { source, semantic_mapping_review: review } = detail;
  const mappingStatus = source.semantic_mapping_status ?? "not_started";
  const gate = detail.semantic_mapping_gate ?? {
    status: "not_started" as const,
    editable: false,
    source_version_no: source.current_version,
    schema_fingerprint: "",
    observed_fields: [],
    normalized_fields: source.normalized_fields,
    blockers: ["backend_contract_outdated"],
  };
  const currentVersion = detail.versions[0];
  const seedMap = review?.field_map ?? currentVersion?.original_field_map ?? {};
  const [fieldMap, setFieldMap] = useState<Record<string, string[]>>({});
  const [actor, setActor] = useState(review?.reviewer ?? "");
  const [reason, setReason] = useState("");
  const [confirmedMeaning, setConfirmedMeaning] = useState(false);
  const [acknowledgedValues, setAcknowledgedValues] = useState(false);
  const [reviewedPreviousBinding, setReviewedPreviousBinding] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  useEffect(() => {
    setFieldMap(
      Object.fromEntries(
        gate.observed_fields.map((field) => [
          field,
          (seedMap[field] ?? []).filter((target) => gate.normalized_fields.includes(target)),
        ]),
      ),
    );
    setActor(review?.reviewer ?? "");
    setReason("");
    setConfirmedMeaning(false);
    setAcknowledgedValues(false);
    setReviewedPreviousBinding(false);
    setError("");
  }, [gate.schema_fingerprint, review?.current_version]);

  const observedSchema = new Map(
    (detail.field_snapshots.find(
      (snapshot) => snapshot.source_version_no === gate.source_version_no,
    )?.field_schema ?? []).map((field) => [field.name, field]),
  );
  const mappingCount = Object.values(fieldMap).filter((targets) => targets.length).length;

  function updateField(sourceField: string, targets: string[]) {
    setFieldMap((current) => ({ ...current, [sourceField]: targets }));
    setSuccess("");
  }

  async function save(status: "draft" | "confirmed") {
    setError("");
    setSuccess("");
    setPending(true);
    try {
      const next = await api.saveStructuredSourceSemanticMapping(source.source_id, {
        source_version_no: gate.source_version_no,
        schema_fingerprint: gate.schema_fingerprint,
        status,
        field_map: Object.fromEntries(
          Object.entries(fieldMap).filter(([, targets]) => targets.length),
        ),
        actor: actor.trim(),
        reason: reason.trim(),
        expected_version: review?.current_version,
        confirm_semantic_mapping: status === "confirmed" && confirmedMeaning,
        acknowledge_business_values_unconfirmed:
          status === "confirmed" && acknowledgedValues,
        reviewed_previous_source_version_no:
          mappingStatus === "stale" && reviewedPreviousBinding
            ? review?.source_version_no
            : undefined,
        reviewed_previous_schema_fingerprint:
          mappingStatus === "stale" && reviewedPreviousBinding
            ? review?.schema_fingerprint
            : undefined,
      });
      onReplace(next);
      setSuccess(status === "confirmed" ? "字段语义已人工确认并写入不可变履历。" : "字段语义草稿已保存。 ");
    } catch (reasonValue) {
      setError(reasonValue instanceof Error ? reasonValue.message : "保存字段语义审核失败。 ");
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="panel semantic-mapping-panel">
      <div className="panel__header">
        <div>
          <h2>字段语义人工确认</h2>
          <p>只确认“原字段名 → 标准字段族”的含义；不读取业务单元格，不确认责任、日期、完成或技术结论。</p>
        </div>
        <RegistryStatus value={mappingStatus} />
      </div>

      {!gate.editable ? (
        <div className="semantic-mapping-blocked" role="status">
          <AlertTriangle size={18} />
          <div>
            <strong>当前来源不能进入语义审核</strong>
            <ul>{gate.blockers.map((item) => <li key={item}>{mappingBlockerLabels[item] ?? item}</li>)}</ul>
          </div>
        </div>
      ) : (
        <form onSubmit={(event) => event.preventDefault()}>
          <div className="semantic-mapping-binding">
            <span><Braces size={16} /><strong>绑定当前字段快照</strong></span>
            <code>来源 v{gate.source_version_no} · {compactFingerprint(gate.schema_fingerprint)}</code>
            <small>当前映射 {mappingCount}/{gate.observed_fields.length} 个观察字段；未选择的字段保持“未确认”。</small>
          </div>

          {mappingStatus === "stale" ? (
            <label className="semantic-mapping-rebind">
              <input
                type="checkbox"
                checked={reviewedPreviousBinding}
                onChange={(event) => setReviewedPreviousBinding(event.target.checked)}
              />
              <span><strong>当前字段合同已变化</strong>我已对照旧绑定与当前字段快照，确认本次保存可重新绑定。</span>
            </label>
          ) : null}

          <div className="semantic-mapping-table" role="group" aria-label="字段语义映射">
            <div className="semantic-mapping-table__head">
              <span>当前观察字段</span><span>人工选择标准字段</span><span>审核状态</span>
            </div>
            {gate.observed_fields.map((sourceField) => {
              const schema = observedSchema.get(sourceField);
              const selected = fieldMap[sourceField] ?? [];
              return (
                <div className="semantic-mapping-row" key={sourceField}>
                  <div>
                    <strong>{sourceField}</strong>
                    <small>{schema?.field_type ?? "unknown"}{schema?.multiple ? " · 多值" : ""}</small>
                  </div>
                  <select
                    multiple
                    size={Math.min(Math.max(gate.normalized_fields.length, 2), 4)}
                    aria-label={`${sourceField} 对应的标准字段`}
                    value={selected}
                    onChange={(event) => updateField(
                      sourceField,
                      Array.from(event.currentTarget.selectedOptions, (option) => option.value),
                    )}
                  >
                    {gate.normalized_fields.map((target) => (
                      <option key={target} value={target}>{label(target)}</option>
                    ))}
                  </select>
                  <span className={`badge badge--${selected.length ? "info" : "neutral"}`}>
                    {selected.length ? `${selected.length} 项待确认` : "未映射"}
                  </span>
                </div>
              );
            })}
          </div>
          <p className="semantic-mapping-select-help">可按住 Command/Ctrl 选择多项；映射只描述字段语义，不代表该列任一业务值可信。</p>

          <div className="semantic-mapping-review-fields">
            <label><span>审核人（本机审计标签）</span><input value={actor} onChange={(event) => setActor(event.target.value)} maxLength={120} placeholder="请输入审核人" /></label>
            <label><span>审核原因</span><textarea value={reason} onChange={(event) => setReason(event.target.value)} maxLength={1000} rows={3} placeholder="说明核对依据与本次变更原因" /></label>
          </div>
          <div className="semantic-mapping-confirmations">
            <label><input type="checkbox" checked={confirmedMeaning} onChange={(event) => setConfirmedMeaning(event.target.checked)} /><span>我已回到当前原始表头/字段合同核对这些字段含义。</span></label>
            <label><input type="checkbox" checked={acknowledgedValues} onChange={(event) => setAcknowledgedValues(event.target.checked)} /><span>我确认这不等于业务值、责任、日期、状态、法规适用性或技术结论已确认。</span></label>
          </div>
          {error ? <div className="inline-feedback inline-feedback--error" role="alert">{error}</div> : null}
          {success ? <div className="inline-feedback inline-feedback--success" role="status">{success}</div> : null}
          <div className="semantic-mapping-actions">
            <span>所有版本只写 owner-only 私有库；上游写入与外部发送均为 0。</span>
            <button className="button button--secondary" type="button" disabled={pending || !actor.trim() || reason.trim().length < 4 || (mappingStatus === "stale" && !reviewedPreviousBinding)} onClick={() => save("draft")}>
              <Save size={15} />{pending ? "保存中…" : "保存草稿"}
            </button>
            <button className="button button--primary" type="button" disabled={pending || mappingCount === 0 || !actor.trim() || reason.trim().length < 4 || !confirmedMeaning || !acknowledgedValues || (mappingStatus === "stale" && !reviewedPreviousBinding)} onClick={() => save("confirmed")}>
              <CheckCircle2 size={15} />{pending ? "确认中…" : "确认字段语义"}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}

function RecordPreviewPanel({
  detail,
  onReplace,
}: {
  detail: StructuredSourceDetailResponse;
  onReplace: (value: StructuredSourceDetailResponse) => void;
}) {
  const { source } = detail;
  const gate = detail.record_preview_gate ?? {
    status: "blocked" as const,
    available: false,
    source_version_no: source.current_version,
    schema_fingerprint: "",
    semantic_mapping_version: 0,
    available_fields: [],
    max_fields: 8 as const,
    max_records: 20 as const,
    blockers: ["backend_contract_outdated"],
  };
  const [selectedFields, setSelectedFields] = useState<string[]>([]);
  const [limit, setLimit] = useState(10);
  const [actor, setActor] = useState("");
  const [confirmRead, setConfirmRead] = useState(false);
  const [acknowledgeEphemeral, setAcknowledgeEphemeral] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [preview, setPreview] = useState<StructuredSourceRecordPreviewResponse | null>(null);
  const [selectedRecordRef, setSelectedRecordRef] = useState("");
  const [evidenceStatus, setEvidenceStatus] = useState<"candidate" | "confirmed">("candidate");
  const [confirmRetention, setConfirmRetention] = useState(false);
  const [acknowledgeNoControl, setAcknowledgeNoControl] = useState(false);
  const [confirmObjectScope, setConfirmObjectScope] = useState(false);
  const [confirmSupersession, setConfirmSupersession] = useState(false);
  const [selectedChain, setSelectedChain] = useState<StructuredSourceRecordEvidenceChainResponse | null>(null);
  const [chainPending, setChainPending] = useState(false);
  const [chainError, setChainError] = useState("");
  const [capturePending, setCapturePending] = useState(false);
  const [captureError, setCaptureError] = useState("");
  const [captureReceipt, setCaptureReceipt] = useState("");
  const evidenceSnapshots = detail.record_evidence_snapshots ?? [];
  const bindingKey = `${source.source_id}:${gate.source_version_no}:${gate.schema_fingerprint}:${gate.semantic_mapping_version}`;

  function resetCaptureConfirmations() {
    setEvidenceStatus("candidate");
    setConfirmRetention(false);
    setAcknowledgeNoControl(false);
    setConfirmObjectScope(false);
    setConfirmSupersession(false);
    setCaptureError("");
    setCaptureReceipt("");
  }

  function resetRecordSelection() {
    setSelectedRecordRef("");
    setSelectedChain(null);
    setChainPending(false);
    setChainError("");
    resetCaptureConfirmations();
  }

  function clearPreviewState() {
    setPreview(null);
    resetRecordSelection();
  }

  useEffect(() => {
    setSelectedFields([]);
    setLimit(Math.min(10, gate.max_records));
    setActor("");
    setConfirmRead(false);
    setAcknowledgeEphemeral(false);
    setError("");
    clearPreviewState();
  }, [bindingKey, gate.max_records]);

  function toggleField(field: string, checked: boolean) {
    clearPreviewState();
    setError("");
    setSelectedFields((current) => {
      if (checked) return current.includes(field) || current.length >= gate.max_fields ? current : [...current, field];
      return current.filter((item) => item !== field);
    });
  }

  function changeLimit(value: number) {
    clearPreviewState();
    setLimit(Math.max(1, Math.min(gate.max_records, value || 1)));
  }

  function changeActor(value: string) {
    clearPreviewState();
    setActor(value);
  }

  async function runPreview() {
    setPending(true);
    setError("");
    setPreview(null);
    try {
      if (!confirmRead || !acknowledgeEphemeral) {
        throw new Error("请先完成本次只读访问与临时值边界确认。 ");
      }
      const response = await api.previewStructuredSourceRecords(source.source_id, {
        source_version_no: gate.source_version_no,
        schema_fingerprint: gate.schema_fingerprint,
        semantic_mapping_version: gate.semantic_mapping_version,
        fields: selectedFields,
        limit,
        actor: actor.trim(),
        reason: recordPreviewReasonCode,
        confirm_live_read: confirmRead,
        acknowledge_values_ephemeral: acknowledgeEphemeral,
      });
      setPreview(response);
      resetRecordSelection();
    } catch (reasonValue) {
      setError(reasonValue instanceof Error ? reasonValue.message : "即时记录预览失败。 ");
    } finally {
      setPending(false);
    }
  }

  async function selectRecord(recordRef: string) {
    resetCaptureConfirmations();
    setSelectedRecordRef(recordRef);
    setSelectedChain(null);
    setChainPending(true);
    setChainError("");
    try {
      const response = await api.structuredSourceRecordEvidenceChain(source.source_id, recordRef);
      if (response.record_ref !== recordRef) throw new Error("记录证据链与当前选择不匹配。 ");
      setSelectedChain(response);
    } catch (reasonValue) {
      setChainError(reasonValue instanceof Error ? reasonValue.message : "记录证据链读取失败。 ");
    } finally {
      setChainPending(false);
    }
  }

  async function captureEvidenceSnapshot() {
    setCapturePending(true);
    setCaptureError("");
    setCaptureReceipt("");
    try {
      const selectedRecord = preview?.records.find((record) => record.record_ref === selectedRecordRef);
      if (!selectedRecord || !selectedChain) throw new Error("请重新选择记录并核对当前证据链。 ");
      const supersedesSnapshotId = selectedChain.current_snapshot_id;
      if (
        !confirmRead
        || !acknowledgeEphemeral
        || !confirmRetention
        || !acknowledgeNoControl
        || (evidenceStatus === "confirmed" && !confirmObjectScope)
        || (Boolean(supersedesSnapshotId) && !confirmSupersession)
      ) {
        throw new Error("请重新完成与当前记录绑定的全部保存确认。 ");
      }
      const response = await api.captureStructuredSourceRecordEvidence(source.source_id, {
        source_version_no: gate.source_version_no,
        schema_fingerprint: gate.schema_fingerprint,
        semantic_mapping_version: gate.semantic_mapping_version,
        fields: selectedFields,
        preview_limit: limit,
        record_ref: selectedRecordRef,
        preview_content_hash: selectedRecord.preview_content_hash,
        evidence_status: evidenceStatus,
        actor: actor.trim(),
        reason: supersedesSnapshotId ? "correct_minimum_record_evidence" : "capture_minimum_record_evidence",
        confirm_live_read: confirmRead,
        acknowledge_unselected_values_ephemeral: acknowledgeEphemeral,
        confirm_minimal_snapshot_retention: confirmRetention,
        acknowledge_not_control_evidence: acknowledgeNoControl,
        confirm_object_scope: confirmObjectScope,
        supersedes_snapshot_id: supersedesSnapshotId,
        confirm_supersession: confirmSupersession,
      });
      onReplace(response);
      const recordSnapshots = response.record_evidence_snapshots.filter((snapshot) => snapshot.record_ref === selectedRecordRef);
      const current = recordSnapshots.find((snapshot) => snapshot.is_current);
      setSelectedChain({
        source_id: source.source_id,
        record_ref: selectedRecordRef,
        items: recordSnapshots,
        current_snapshot_id: current?.snapshot_id ?? null,
        total: Math.max(selectedChain.total + 1, recordSnapshots.length),
        truncated: selectedChain.truncated,
      });
      setCaptureReceipt("最小记录证据快照已保存");
      resetCaptureConfirmations();
      setCaptureReceipt("最小记录证据快照已保存");
    } catch (reasonValue) {
      setCaptureError(reasonValue instanceof Error ? reasonValue.message : "记录证据快照保存失败。 ");
    } finally {
      setCapturePending(false);
    }
  }

  const canPreview = gate.available
    && selectedFields.length > 0
    && /^[A-Za-z0-9_.:@-]{2,64}$/.test(actor.trim())
    && confirmRead
    && acknowledgeEphemeral;
  const selectedRecord = preview?.records.find((record) => record.record_ref === selectedRecordRef);
  const currentSnapshot = selectedChain?.items.find((snapshot) => snapshot.is_current);
  const canCapture = Boolean(preview)
    && Boolean(selectedRecord)
    && Boolean(selectedChain)
    && !chainPending
    && !chainError
    && confirmRead
    && acknowledgeEphemeral
    && confirmRetention
    && acknowledgeNoControl
    && (evidenceStatus !== "confirmed" || confirmObjectScope)
    && (!currentSnapshot || confirmSupersession)
    && !capturePending;

  return (
    <section className="panel record-preview-panel">
      <div className="panel__header">
        <div>
          <h2>即时记录预览</h2>
          <p>只读请求当前多维表格的已确认字段；值仅停留在本次页面内，不写领域库、日志或项目证据。</p>
        </div>
        <span className={`badge badge--${gate.available ? "success" : "warning"}`}>
          {gate.available ? "可预览" : "已阻断"}
        </span>
      </div>

      {!gate.available ? (
        <div className="record-preview-blocked" role="status">
          <AlertTriangle size={18} />
          <div>
            <strong>当前来源不能读取业务记录</strong>
            <ul>{gate.blockers.map((item) => <li key={item}>{recordPreviewBlockerLabels[item] ?? item}</li>)}</ul>
          </div>
        </div>
      ) : (
        <form onSubmit={(event) => event.preventDefault()}>
          <div className="record-preview-binding">
            <span><DatabaseZap size={16} /><strong>绑定当前只读合同</strong></span>
            <code>来源 v{gate.source_version_no} · 语义审核 v{gate.semantic_mapping_version} · {compactFingerprint(gate.schema_fingerprint)}</code>
            <small>单次最多 {gate.max_fields} 个字段、{gate.max_records} 条；提交前服务端会重新核对当前 schema 与人工语义审核。</small>
          </div>

          <fieldset className="record-preview-fields">
            <legend>选择已确认字段</legend>
            <div>
              {gate.available_fields.map((field) => {
                const checked = selectedFields.includes(field);
                return (
                  <label key={field}>
                    <input
                      type="checkbox"
                      checked={checked}
                      disabled={!checked && selectedFields.length >= gate.max_fields}
                      onChange={(event) => toggleField(field, event.target.checked)}
                    />
                    <span>{field}</span>
                  </label>
                );
              })}
            </div>
            <small>已选择 {selectedFields.length}/{gate.max_fields}；只会请求这些字段，不读取整行全部列。</small>
          </fieldset>

          <div className="record-preview-config">
            <label>
              <span>最多读取条数</span>
              <input aria-label="即时预览条数" type="number" min={1} max={gate.max_records} value={limit} onChange={(event) => changeLimit(Number(event.target.value))} />
            </label>
            <label>
              <span>操作人（本机审计标签）</span>
              <input aria-label="即时预览操作人" value={actor} onChange={(event) => changeActor(event.target.value)} maxLength={64} pattern="[A-Za-z0-9_.:@-]+" placeholder="例如 local_reviewer" />
            </label>
            <label className="record-preview-config__reason">
              <span>受控操作用途</span>
              <input aria-label="即时预览用途" value="核对已确认字段的当前值形状" readOnly />
              <small>审计只保存固定原因代码，浏览器不能把业务值、字段名或原始记录 ID 写进原因字段。</small>
            </label>
          </div>

          <div className="record-preview-confirmations">
            <label><input type="checkbox" checked={confirmRead} onChange={(event) => setConfirmRead(event.target.checked)} /><span>我确认本次只读访问当前飞书来源，不修改上游对象。</span></label>
            <label><input type="checkbox" checked={acknowledgeEphemeral} onChange={(event) => setAcknowledgeEphemeral(event.target.checked)} /><span>我确认记录值仅供本页临时核对，不持久化、不下载、不进入项目或控制证据。</span></label>
          </div>

          {error ? <div className="inline-feedback inline-feedback--error" role="alert">{error}</div> : null}
          <div className="record-preview-actions">
            <span>上游记录 ID 永不返回；复杂值隐藏，文本最长显示 160 字。</span>
            {preview ? <button className="button button--secondary" type="button" onClick={clearPreviewState}>清除页面预览</button> : null}
            <button className="button button--primary" type="button" disabled={pending || !canPreview} onClick={runPreview}>
              <DatabaseZap size={15} />{pending ? "只读读取中…" : "读取即时预览"}
            </button>
          </div>
        </form>
      )}

      {preview ? (
        <div className="record-preview-results">
          <div className="record-preview-receipt" role="status" aria-live="polite">
            <CheckCircle2 size={17} />
            <span><strong>只读预览完成</strong>{preview.receipt.record_count} 条记录 · {preview.receipt.field_count} 个字段 · 隐藏 {preview.receipt.hidden_value_count} · 截断 {preview.receipt.truncated_value_count}</span>
            <span className="badge badge--success">本次预览阶段持久化 0</span>
          </div>
          {preview.records.length ? (
            <div className="record-preview-records">
              {preview.records.map((record, index) => (
                <article key={record.record_ref} className={selectedRecordRef === record.record_ref ? "is-selected" : ""}>
                  <header>
                    <label className="record-preview-selector">
                      <input
                        type="radio"
                        name="record-evidence-selection"
                        value={record.record_ref}
                        checked={selectedRecordRef === record.record_ref}
                        onChange={() => void selectRecord(record.record_ref)}
                      />
                      <span>临时记录 {index + 1}</span>
                    </label>
                    <code>{compactFingerprint(record.record_ref)}</code>
                  </header>
                  <div>
                    {record.cells.map((cell) => (
                      <section key={cell.source_field}>
                        <header><strong>{cell.source_field}</strong><span className={`badge badge--${cell.value_state === "present" ? "info" : cell.value_state === "hidden" ? "warning" : "neutral"}`}>{previewValueStateLabels[cell.value_state] ?? cell.value_state}</span></header>
                        <p>{cell.display_value || "—"}</p>
                        <small>{cell.normalized_fields.map(label).join(" · ")}</small>
                      </section>
                    ))}
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <EmptyState title="当前查询没有返回记录" body="没有用演示数据补齐；可回到原始来源确认视图范围或稍后重试。" />
          )}
          {preview.has_more ? <p className="record-preview-more">上游还有更多记录；本次仍停在用户选择的限额内，不自动翻页。</p> : null}
          {chainPending ? <div className="inline-feedback" role="status">正在核对这条记录的当前不可变证据链…</div> : null}
          {chainError ? <div className="inline-feedback inline-feedback--error" role="alert">{chainError}；保存保持阻断。</div> : null}
          {selectedRecordRef && selectedChain ? (
            <div className="record-evidence-capture">
              <header>
                <div><strong>保存最小记录证据快照</strong><span>服务端会再次只读拉取并重算记录引用，不接受浏览器提交的显示值。</span></div>
                <span className="badge badge--warning">owner-only 持久化</span>
              </header>
              <div className="record-evidence-capture__config">
                <label>
                  <span>证据状态</span>
                  <select value={evidenceStatus} onChange={(event) => { const value = event.target.value as "candidate" | "confirmed"; setEvidenceStatus(value); if (value === "candidate") setConfirmObjectScope(false); }}>
                    <option value="candidate">候选记录快照</option>
                    <option value="confirmed">记录归属已核对（尚未关联业务对象）</option>
                  </select>
                </label>
                <label>
                  <span>{currentSnapshot ? "必须更正当前链头" : "证据链模式"}</span>
                  <input
                    aria-label="证据链模式"
                    value={currentSnapshot ? `更正 ${compactFingerprint(currentSnapshot.snapshot_id)} · ${dateOnly(currentSnapshot.created_at)}` : "首次保存，建立唯一根快照"}
                    readOnly
                  />
                </label>
              </div>
              <div className="record-preview-confirmations">
                <label><input type="checkbox" checked={confirmRetention} onChange={(event) => setConfirmRetention(event.target.checked)} /><span>我确认只保留当前选择的 {selectedFields.length} 个脱敏字段值；未选字段、原始 record ID 和完整行不落库。</span></label>
                <label><input type="checkbox" checked={acknowledgeNoControl} onChange={(event) => setAcknowledgeNoControl(event.target.checked)} /><span>我确认该快照只证明本次观察与对象范围，不批准 Gate、不完成签字、不关闭风险。</span></label>
                {evidenceStatus === "confirmed" ? <label><input type="checkbox" checked={confirmObjectScope} onChange={(event) => setConfirmObjectScope(event.target.checked)} /><span>我已回到原始记录核对其归属；该状态尚未关联任何项目或业务对象，也不等于业务/技术结论已确认。</span></label> : null}
                {currentSnapshot ? <label><input type="checkbox" checked={confirmSupersession} onChange={(event) => setConfirmSupersession(event.target.checked)} /><span>我确认新快照用于更正当前链头 {compactFingerprint(currentSnapshot.snapshot_id)}；旧版本继续保留且不可修改或删除。</span></label> : null}
              </div>
              {captureError ? <div className="inline-feedback inline-feedback--error" role="alert">{captureError}</div> : null}
              {captureReceipt ? <div className="inline-feedback inline-feedback--success" role="status">{captureReceipt}；上游写入 0，外部发送 0，控制证据门仍关闭。</div> : null}
              <div className="record-preview-actions">
                <span>保存前会二次只读并核对预览内容哈希；值漂移时必须重新预览。</span>
                <button className="button button--primary" type="button" disabled={!canCapture} onClick={captureEvidenceSnapshot}>
                  <Save size={15} />{capturePending ? "重新核对并保存中…" : "保存最小证据快照"}
                </button>
              </div>
            </div>
          ) : null}
        </div>
      ) : null}

      <div className="record-evidence-history">
        <div className="record-evidence-history__header">
          <div><strong>最小记录证据快照</strong><span>回放最近 20 个不可变版本；选中记录时另行核对其当前链头，更正只追加 supersedes 关系。</span></div>
          <span className="badge badge--neutral">{evidenceSnapshots.length} 个版本</span>
        </div>
        {evidenceSnapshots.length ? (
          <div className="record-evidence-history__items">
            {evidenceSnapshots.map((snapshot) => (
              <article key={snapshot.snapshot_id}>
                <header>
                  <span><strong>{snapshot.evidence_status === "confirmed" ? "记录归属已核对" : "候选快照"}</strong><code>{compactFingerprint(snapshot.snapshot_id)}</code></span>
                  <span className={`badge badge--${snapshot.is_current ? snapshot.evidence_status === "confirmed" ? "success" : "info" : "neutral"}`}>{snapshot.is_current ? "当前版本" : "已被更正"}</span>
                </header>
                <div className="record-evidence-history__cells">
                  {snapshot.cells.map((cell) => <span key={cell.source_field}><strong>{cell.source_field}</strong><em>{cell.display_value || "—"}</em></span>)}
                </div>
                <footer>
                  <span>{snapshot.captured_by} · {dateOnly(snapshot.created_at)}</span>
                  <span>{recordEvidenceReasonLabels[snapshot.reason] ?? "历史受控原因"}</span>
                  {snapshot.supersedes_snapshot_id ? <span>更正自 {compactFingerprint(snapshot.supersedes_snapshot_id)}</span> : <span>唯一根快照</span>}
                  {snapshot.superseded_by_snapshot_id ? <span>被 {compactFingerprint(snapshot.superseded_by_snapshot_id)} 更正</span> : null}
                  <span>尚未关联项目 · 非 Gate/签字/风险控制证据</span>
                </footer>
              </article>
            ))}
          </div>
        ) : <EmptyState title="还没有最小记录证据快照" body="先完成字段语义确认和即时预览，再由人工选择一条记录；系统不会自动保存业务值。" />}
      </div>
    </section>
  );
}

export function StructuredSourcesPage() {
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const archetype = params.get("source_archetype") ?? "";
  const [draft, setDraft] = useState(query);
  useEffect(() => setDraft(query), [query]);
  const requestSearch = useMemo(() => {
    const next = new URLSearchParams();
    if (query) next.set("q", query);
    if (archetype) next.set("source_archetype", archetype);
    const value = next.toString();
    return value ? `?${value}` : "";
  }, [archetype, query]);
  const resource = useResource(() => api.structuredSources(requestSearch), [requestSearch]);

  function submit(event: FormEvent) {
    event.preventDefault();
    const next = new URLSearchParams(params);
    const value = draft.trim();
    if (value) next.set("q", value);
    else next.delete("q");
    next.delete("offset");
    setParams(next);
  }

  function changeArchetype(value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set("source_archetype", value);
    else next.delete("source_archetype");
    next.delete("offset");
    setParams(next);
  }

  if (resource.loading) return <Page><LoadingState label="正在读取结构化来源注册…" /></Page>;
  if (resource.error || !resource.data) return <Page><ErrorState error={resource.error} onRetry={resource.refresh} /></Page>;

  const data = resource.data;
  return (
    <Page className="page--wide registry-page">
      <PageHeader
        eyebrow="FEDERATED SOURCES · SLICE 7A"
        title="结构化数据源注册"
        description="把既有飞书表、知识页和过程资料登记为可追溯来源原型；先看覆盖、字段合同和确认门，再决定哪些记录进入认证台账。"
      />
      <RegistryBoundary />

      <section className="registry-summary" aria-label="结构化来源统计">
        <article><DatabaseZap /><span>已登记来源<strong>{data.total}</strong><small>固定私有清单</small></span></article>
        <article className="registry-summary--attention"><ShieldAlert /><span>需继续核验<strong>{data.summary.attention}</strong><small>健康非 healthy</small></span></article>
        <article><FileSpreadsheet /><span>API 字段合同<strong>{data.summary.api_verified}</strong><small>仅技术可读 · {data.summary.metadata_only} 个仍仅元数据</small></span></article>
        <article><History /><span>合同版本<strong>{data.summary.mapping_versions}</strong><small>不可变、可回放</small></span></article>
        <article><Workflow /><span>来源原型<strong>{Object.keys(data.summary.archetypes).length}</strong><small>目标 7 类</small></span></article>
      </section>

      <form className="toolbar registry-toolbar" role="search" onSubmit={submit}>
        <label className="toolbar-search">
          <Search size={17} />
          <input
            aria-label="搜索结构化来源"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            placeholder="搜索来源名称、稳定键或覆盖说明"
          />
          <button className="button button--secondary" type="submit">搜索</button>
        </label>
        <label className="registry-filter">
          <span>来源原型</span>
          <select aria-label="按来源原型筛选" value={archetype} onChange={(event) => changeArchetype(event.target.value)}>
            <option value="">全部 7 类</option>
            {Object.entries(archetypeLabels).map(([value, text]) => <option value={value} key={value}>{text}</option>)}
          </select>
        </label>
        <div className="toolbar__meta">{query || archetype ? `找到 ${data.total} 个匹配来源` : `查询于 ${dateOnly(data.generated_at)}`}</div>
      </form>

      <section className="panel registry-table-panel">
        <div className="panel__header">
          <div><h2>来源与字段合同</h2><p>每行对应一个真实入口；API 核验只提升字段证据，不提升业务事实。</p></div>
          <span className="badge badge--neutral">只读视图</span>
        </div>
        {data.items.length ? (
          <div className="table-wrap">
            <table className="registry-table">
              <thead><tr><th>来源</th><th>来源原型</th><th>覆盖 / 健康</th><th>字段合同</th><th>当前合同</th><th>观察时间</th><th aria-label="操作" /></tr></thead>
              <tbody>
                {data.items.map((source) => (
                  <tr key={source.source_id}>
                    <td>
                      <div className="registry-source-cell">
                        <span><FileText size={17} /></span>
                        <div><strong>{source.display_name}</strong><small>{label(source.source_kind)} · {label(source.privacy_level)}</small></div>
                      </div>
                    </td>
                    <td><strong>{label(source.source_archetype)}</strong><span className="cell-subtitle">{source.target_object_types.length} 类目标对象</span></td>
                    <td><RegistryStatus value={source.health_status} /><span className="cell-subtitle">{label(source.coverage_status)}</span></td>
                    <td><RegistryStatus value={source.field_snapshot_status} /><span className="cell-subtitle">观察字段 {source.observed_field_count} · 语义映射 {source.semantic_mapping_count ?? 0} · {label(source.semantic_mapping_status ?? "not_started")}</span></td>
                    <td><strong>{source.mapping_version}</strong><span className="cell-subtitle">schema {source.schema_version}</span></td>
                    <td><strong>{dateOnly(source.latest_observed_at)}</strong><span className="cell-subtitle">源更新 {dateOnly(source.latest_source_modified_at)}</span></td>
                    <td><Link className="row-action" aria-label={`查看 ${source.display_name}`} to={`/compliance-watch/system/structured-sources/${encodeURIComponent(source.source_id)}`}><ArrowUpRight size={15} /></Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title="没有匹配的结构化来源" body="调整关键词或来源原型；系统不会用演示连接器补齐空结果。" />
        )}
      </section>
    </Page>
  );
}

export function StructuredSourceDetailPage() {
  const { sourceId = "" } = useParams();
  const resource = useResource(() => api.structuredSource(sourceId), [sourceId]);

  if (resource.loading) return <Page><LoadingState label="正在读取来源与映射版本…" /></Page>;
  if (resource.error || !resource.data) return <Page><ErrorState error={resource.error} onRetry={resource.refresh} /></Page>;

  const { source, versions, field_snapshots: fieldSnapshots } = resource.data;
  const current = versions[0];
  const latestSnapshot = fieldSnapshots[0];
  const currentSnapshot = latestSnapshot?.source_version_no === source.current_version
    && source.field_snapshot_status === "api_verified";
  const locatorEntries = Object.entries(current.source_locator).filter(([key]) => key !== "url");
  return (
    <Page className="page--wide registry-page">
      <Link className="back-link" to="/compliance-watch/system/structured-sources"><ArrowLeft size={15} />返回数据源注册</Link>
      <PageHeader
        eyebrow={`${label(source.source_archetype)} · ${label(source.source_kind)}`}
        title={source.display_name}
        description={source.coverage_summary}
        action={<a className="button button--secondary" href={source.source_url} target="_blank" rel="noreferrer">打开原始来源 <ArrowUpRight size={15} /></a>}
      />
      <RegistryBoundary />

      <div className="registry-detail-grid">
        <div>
          <section className="panel">
            <div className="panel__header"><div><h2>当前来源合同</h2><p>注册信息只描述入口、覆盖和可晋升对象，不代表表内业务状态已确认。</p></div><RegistryStatus value={source.health_status} /></div>
            <dl className="field-grid">
              <div className="field"><dt>访问方式</dt><dd>{label(source.access_mode)}</dd></div>
              <div className="field"><dt>覆盖状态</dt><dd>{label(source.coverage_status)}</dd></div>
              <div className="field"><dt>字段快照</dt><dd>{label(source.field_snapshot_status)}</dd></div>
              <div className="field"><dt>隐私级别</dt><dd>{label(source.privacy_level)}</dd></div>
              <div className="field"><dt>来源 revision</dt><dd>{revision(source.source_revision)}</dd></div>
              <div className="field"><dt>Schema</dt><dd>{source.schema_version}</dd></div>
              <div className="field"><dt>字段合同版本</dt><dd>{source.mapping_version}</dd></div>
              <div className="field"><dt>观察时间</dt><dd>{dateOnly(source.latest_observed_at)}</dd></div>
            </dl>
          </section>

          <section className="panel">
            <div className="panel__header"><div><h2>标准字段与目标对象</h2><p>标准字段用于查询；API 字段只证明结构可读，语义映射仍需人工复核。</p></div><span className="badge badge--neutral">v{source.current_version}</span></div>
            <div className="registry-contract-grid">
              <article><header><Workflow size={16} /><strong>标准字段族</strong></header><TagList values={source.normalized_fields} empty="尚无标准字段" /></article>
              <article><header><DatabaseZap size={16} /><strong>可映射对象</strong></header><TagList values={source.target_object_types} empty="尚无目标对象" /></article>
            </div>
          </section>

          <SheetLocatorReview detail={resource.data} onReplace={resource.replace} />

          <section className="panel registry-verification-panel">
            <div className="panel__header">
              <div><h2>API 核验快照</h2><p>只保留字段名、类型、revision 与样本计数；业务单元格和记录值不落库。</p></div>
              {latestSnapshot
                ? <RegistryStatus value={currentSnapshot ? "api_verified" : "historical_api_verified"} />
                : <RegistryStatus value="screen_observed" />}
            </div>
            {latestSnapshot ? (
              <>
                <dl className="registry-verification-metrics">
                  <div><dt>对象类型</dt><dd>{label(latestSnapshot.resolved_object_type)}</dd></div>
                  <div><dt>观察字段</dt><dd>{latestSnapshot.field_count}</dd></div>
                  <div><dt>有限样本</dt><dd>{latestSnapshot.sample_shape.sample_rows} 行 · 非空 {latestSnapshot.sample_shape.non_empty_field_count}</dd></div>
                  <div><dt>核验时间</dt><dd>{dateOnly(latestSnapshot.verified_at)}</dd></div>
                </dl>
                <details className="registry-schema-details" open>
                  <summary>
                    <span><FileSpreadsheet size={16} />字段合同</span>
                    <code>{compactFingerprint(latestSnapshot.schema_fingerprint)}</code>
                  </summary>
                  <div className="registry-schema-fields">
                    {latestSnapshot.field_schema.map((field) => (
                      <span key={`${field.position}-${field.name}`}>
                        <strong>{field.name}</strong>
                        <small>{field.field_type}{field.multiple ? " · 多值" : ""}</small>
                      </span>
                    ))}
                  </div>
                </details>
                <p className="registry-verification-note">
                  上游 revision {compactFingerprint(latestSnapshot.upstream_revision)} · lark-cli {latestSnapshot.cli_version} · 业务值持久化 0
                </p>
              </>
            ) : (
              <div className="registry-verification-empty">
                当前入口仅完成页面观察或对象解析；缺少明确子表定位时不会猜测字段，也不会冒充 API 已核验。
              </div>
            )}
          </section>

          <SemanticMappingReview detail={resource.data} onReplace={resource.replace} />

          <RecordPreviewPanel detail={resource.data} onReplace={resource.replace} />

          <section className="panel">
            <div className="panel__header"><div><h2>不可变映射版本</h2><p>内容哈希相同的重复导入不会产生新版本；字段或定位变化会追加版本。</p></div><History size={18} /></div>
            <div className="registry-version-list">
              {versions.map((version) => (
                <details key={version.version_id} open={version.version_no === source.current_version}>
                  <summary>
                    <span><strong>版本 {version.version_no}</strong><small>{version.mapping_version} · {version.schema_version}</small></span>
                    <RegistryStatus value={version.field_snapshot_status} />
                    <time>{dateOnly(version.observed_at)}</time>
                  </summary>
                  <div>
                    <p>{version.coverage_summary}</p>
                    <dl>
                      <div><dt>来源 revision</dt><dd>{revision(version.source_revision)}</dd></div>
                      <div><dt>内容哈希</dt><dd><code>{version.content_hash.slice(0, 16)}…</code></dd></div>
                      <div><dt>字段合同</dt><dd>观察 {version.observed_field_count} · 已确认映射 {version.confirmed_mapping_count}</dd></div>
                      <div><dt>注册时间</dt><dd>{dateOnly(version.created_at)}</dd></div>
                    </dl>
                  </div>
                </details>
              ))}
            </div>
          </section>
        </div>

        <aside className="registry-detail-side">
          <section className="panel">
            <div className="panel__header"><div><h2>来源定位</h2><p>最小定位信息，不复制表格正文。</p></div><MapPin size={17} /></div>
            <dl className="registry-locator-list">
              {locatorEntries.map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}
            </dl>
            <a className="canonical-link" href={source.source_url} target="_blank" rel="noreferrer"><ArrowUpRight size={15} />回到飞书原始入口</a>
          </section>
          <section className="panel registry-gate-panel">
            <div className="panel__header"><div><h2>禁止自动确认</h2><p>下列字段必须保留人工或技术责任确认门。</p></div><ShieldAlert size={17} /></div>
            <ul>{source.blocked_confirmations.map((item) => <li key={item}><ShieldAlert size={15} /><span>{label(item)}</span></li>)}</ul>
          </section>
          <div className="registry-receipt-note">
            <CheckCircle2 size={17} />
            <span><strong>本地核验已留痕</strong>版本、字段快照、审计和 run receipt 均保存在 owner-only 私有目录；未读取或保存整表正文。</span>
          </div>
        </aside>
      </div>
    </Page>
  );
}
