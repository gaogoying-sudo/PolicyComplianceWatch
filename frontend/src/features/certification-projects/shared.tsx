import { CheckCircle2, Link2 } from "lucide-react";
import type { ReactNode } from "react";
import type { CertificationControlEvidenceRefInput } from "../../api/client";

export function MutationReceipt({
  children,
  detail = "结果只保存在本机；不会修改原始资料或发送消息。",
}: {
  children: ReactNode;
  detail?: ReactNode;
}) {
  return (
    <div className="inline-receipt" role="status" aria-live="polite">
      <CheckCircle2 size={18} />
      <div><strong>{children}</strong><span>{detail}</span></div>
    </div>
  );
}

export type ControlEvidenceDraft = {
  source_url: string;
  label: string;
  evidence_status: CertificationControlEvidenceRefInput["evidence_status"];
  note: string;
};

type SavedControlEvidence = {
  source_kind: string;
  source_url?: string | null;
  label: string;
  evidence_status: CertificationControlEvidenceRefInput["evidence_status"];
  note: string;
};

export const emptyControlEvidenceDraft = (): ControlEvidenceDraft => ({
  source_url: "",
  label: "",
  evidence_status: "candidate",
  note: "",
});

export function hasControlEvidenceDraft(value: ControlEvidenceDraft): boolean {
  return Boolean(
    value.source_url.trim() || value.label.trim() || value.note.trim(),
  );
}

export function retainedControlEvidence(
  evidence: SavedControlEvidence[],
): CertificationControlEvidenceRefInput[] {
  return evidence.flatMap((item) =>
    item.source_kind === "https" && item.source_url
      ? [{
          source_kind: "https" as const,
          source_ref: "" as const,
          source_url: item.source_url,
          source_version: "" as const,
          label: item.label,
          evidence_status: item.evidence_status,
          note: item.note,
        }]
      : [],
  );
}

export function buildControlEvidencePayload(
  retained: CertificationControlEvidenceRefInput[],
  draft: ControlEvidenceDraft,
): CertificationControlEvidenceRefInput[] {
  if (!hasControlEvidenceDraft(draft)) return retained;
  const sourceUrl = draft.source_url.trim();
  const label = draft.label.trim();
  if (!sourceUrl || label.length < 2) {
    throw new Error("新增证据需要 HTTPS URL 和至少 2 个字符的标签。");
  }
  let parsed: URL;
  try {
    parsed = new URL(sourceUrl);
  } catch {
    throw new Error("证据来源必须是有效的 HTTPS URL。");
  }
  if (parsed.protocol !== "https:") {
    throw new Error("证据来源只允许 HTTPS URL。");
  }
  if (retained.length >= 20) {
    throw new Error("单个对象最多保留 20 条证据引用。");
  }
  return [...retained, {
    source_kind: "https",
    source_ref: "",
    source_url: sourceUrl,
    source_version: "",
    label,
    evidence_status: draft.evidence_status,
    note: draft.note.trim(),
  }];
}

const evidenceStatusLabels: Record<
  CertificationControlEvidenceRefInput["evidence_status"],
  string
> = {
  candidate: "候选",
  partial: "部分佐证",
  confirmed: "已人工确认",
};

export function ControlEvidenceFields({
  value,
  onChange,
  retained = [],
  disabled = false,
  title = "补充一条对象级证据",
}: {
  value: ControlEvidenceDraft;
  onChange: (value: ControlEvidenceDraft) => void;
  retained?: CertificationControlEvidenceRefInput[];
  disabled?: boolean;
  title?: string;
}) {
  const update = <K extends keyof ControlEvidenceDraft>(
    key: K,
    next: ControlEvidenceDraft[K],
  ) => onChange({ ...value, [key]: next });
  return (
    <fieldset className="test-execution-evidence control-evidence-fields" disabled={disabled}>
      <legend>
        <Link2 size={14} />
        {disabled ? "对象级证据已锁定" : title}
        {retained.length ? ` · 已保留 ${retained.length} 条` : ""}
      </legend>
      {retained.length ? (
        <ul className="control-evidence-fields__retained">
          {retained.map((item, index) => (
            <li key={`${item.source_url}-${index}`}>
              <a href={item.source_url} target="_blank" rel="noreferrer">
                {item.label}
              </a>
              <span>{evidenceStatusLabels[item.evidence_status]}</span>
              {item.note ? <small>{item.note}</small> : null}
            </li>
          ))}
        </ul>
      ) : null}
      <div className="form-grid form-grid--two">
        <label className="form-field">
          <span>HTTPS 原始来源</span>
          <input
            type="url"
            value={value.source_url}
            onChange={(event) => update("source_url", event.target.value)}
            placeholder="https://…/evidence"
          />
        </label>
        <label className="form-field">
          <span>证据标签</span>
          <input
            minLength={2}
            maxLength={300}
            value={value.label}
            onChange={(event) => update("label", event.target.value)}
            placeholder="说明该链接证明的对象与范围"
          />
        </label>
      </div>
      <div className="form-grid form-grid--two">
        <label className="form-field">
          <span>证据状态</span>
          <select
            value={value.evidence_status}
            onChange={(event) => update(
              "evidence_status",
              event.target.value as ControlEvidenceDraft["evidence_status"],
            )}
          >
            <option value="candidate">候选</option>
            <option value="partial">部分佐证</option>
            <option value="confirmed">已人工确认</option>
          </select>
        </label>
        <label className="form-field">
          <span>最小定位备注</span>
          <input
            maxLength={500}
            value={value.note}
            onChange={(event) => update("note", event.target.value)}
            placeholder="只写足以复核的定位说明"
          />
        </label>
      </div>
    </fieldset>
  );
}
