import { z } from "zod";
import type { components, paths } from "./schema";

export type OverviewResponse =
  paths["/api/v1/overview"]["get"]["responses"]["200"]["content"]["application/json"];
export type WeeklyDigestResponse =
  paths["/api/v1/digests/weekly"]["get"]["responses"]["200"]["content"]["application/json"];
export type WeeklyDigestPreviewResponse =
  paths["/api/v1/digests/weekly/preview"]["post"]["responses"]["200"]["content"]["application/json"];
export type WeeklyMonitoringReviewResponse =
  paths["/api/v1/digests/weekly/monitoring-review"]["get"]["responses"]["200"]["content"]["application/json"];
export type CertificationIntakeListResponse =
  paths["/api/v1/certification-intake"]["get"]["responses"]["200"]["content"]["application/json"];
export type CertificationIntakeDetailResponse =
  paths["/api/v1/certification-intake/{candidate_id}"]["get"]["responses"]["200"]["content"]["application/json"];
export type CertificationIntakeReviewResponse =
  paths["/api/v1/certification-intake/{candidate_id}/review"]["get"]["responses"]["200"]["content"]["application/json"];
export type CertificationProjectListResponse =
  paths["/api/v1/certification-projects"]["get"]["responses"]["200"]["content"]["application/json"];
export type CertificationProjectDetailResponse =
  paths["/api/v1/certification-projects/{project_id}"]["get"]["responses"]["200"]["content"]["application/json"];
export type CertificationProjectChecklistDetailResponse =
  paths["/api/v1/certification-projects/{project_id}/checklists/{project_checklist_id}"]["get"]["responses"]["200"]["content"]["application/json"];
export type CertificationProjectRecordDuplicateListResponse =
  paths["/api/v1/certification-projects/{project_id}/record-evidence/duplicate-candidates"]["get"]["responses"]["200"]["content"]["application/json"];
export type CandidateListResponse =
  paths["/api/v1/source-candidates"]["get"]["responses"]["200"]["content"]["application/json"];
export type CandidateResponse =
  paths["/api/v1/source-candidates/{candidate_id}"]["get"]["responses"]["200"]["content"]["application/json"];
export type SourceListResponse =
  paths["/api/v1/sources"]["get"]["responses"]["200"]["content"]["application/json"];
export type SourceResponse =
  paths["/api/v1/sources/{source_id}"]["get"]["responses"]["200"]["content"]["application/json"];
export type TargetResponse =
  paths["/api/v1/targets/{target_id}"]["get"]["responses"]["200"]["content"]["application/json"];
export type ChangeListResponse =
  paths["/api/v1/changes"]["get"]["responses"]["200"]["content"]["application/json"];
export type ChangeResponse =
  paths["/api/v1/changes/{event_id}"]["get"]["responses"]["200"]["content"]["application/json"];
export type NotificationResponse =
  paths["/api/v1/changes/{event_id}/notification-preview"]["get"]["responses"]["200"]["content"]["application/json"];
export type NotificationOutboxResponse = components["schemas"]["NotificationOutboxResponse"];
export type RunsResponse =
  paths["/api/v1/system/runs"]["get"]["responses"]["200"]["content"]["application/json"];
export type RunDetailResponse =
    paths["/api/v1/system/runs/{run_id}"]["get"]["responses"]["200"]["content"]["application/json"];
export type BackupRetentionResponse =
    paths["/api/v1/system/backup-retention"]["get"]["responses"]["200"]["content"]["application/json"];
export type HealthResponse =
  paths["/api/v1/system/health"]["get"]["responses"]["200"]["content"]["application/json"];
export type KnowledgeSearchResponse =
  paths["/api/v1/knowledge/search"]["get"]["responses"]["200"]["content"]["application/json"];
export type ChecklistAssetCatalogResponse =
  paths["/api/v1/checklist-assets"]["get"]["responses"]["200"]["content"]["application/json"];
export type ChecklistAssetDetailResponse =
  paths["/api/v1/checklist-assets/{asset_id}"]["get"]["responses"]["200"]["content"]["application/json"];
export type ChecklistTemplateDraftListResponse =
  paths["/api/v1/checklist-template-drafts"]["get"]["responses"]["200"]["content"]["application/json"];
export type ChecklistTemplateDraftDetailResponse =
  paths["/api/v1/checklist-template-drafts/{draft_id}"]["get"]["responses"]["200"]["content"]["application/json"];
export type ChecklistTemplateListResponse =
  paths["/api/v1/checklist-templates"]["get"]["responses"]["200"]["content"]["application/json"];
export type ChecklistTemplateDetailResponse =
  paths["/api/v1/checklist-template-versions/{template_version_id}"]["get"]["responses"]["200"]["content"]["application/json"];
export type ChecklistRetrospectiveSuggestionResponse =
  paths["/api/v1/checklist-retrospective-suggestions/{suggestion_id}/review"]["post"]["responses"]["200"]["content"]["application/json"];
export type ChecklistRetrospectiveListResponse =
  paths["/api/v1/checklist-templates/{template_id}/retrospective-suggestions"]["get"]["responses"]["200"]["content"]["application/json"];
export type NormativeDocumentListResponse =
  paths["/api/v1/normative-documents"]["get"]["responses"]["200"]["content"]["application/json"];
export type NormativeMonitoringCoverageResponse =
  paths["/api/v1/normative-monitoring-coverage"]["get"]["responses"]["200"]["content"]["application/json"];
export type NormativeCompanySourceInventoryResponse =
  paths["/api/v1/normative-company-sources"]["get"]["responses"]["200"]["content"]["application/json"];
export type NormativeDocumentDetailResponse =
  paths["/api/v1/normative-documents/{document_id}"]["get"]["responses"]["200"]["content"]["application/json"];
export type NormativeClauseDetailResponse =
  paths["/api/v1/normative-clauses/{clause_id}"]["get"]["responses"]["200"]["content"]["application/json"];
export type NormativeClauseBilingualResponse =
  paths["/api/v1/normative-documents/{document_id}/clause-texts"]["get"]["responses"]["200"]["content"]["application/json"];
export type StructuredSourceListResponse =
  paths["/api/v1/structured-sources"]["get"]["responses"]["200"]["content"]["application/json"];
export type StructuredSourceDetailResponse =
  paths["/api/v1/structured-sources/{source_id}"]["get"]["responses"]["200"]["content"]["application/json"];
export type StructuredSourceSheetLocatorCandidatesResponse =
  paths["/api/v1/structured-sources/{source_id}/sheet-locator-candidates"]["get"]["responses"]["200"]["content"]["application/json"];
export type StructuredSourceRecordPreviewResponse =
  paths["/api/v1/structured-sources/{source_id}/records/preview"]["post"]["responses"]["200"]["content"]["application/json"];

export type AcceptCandidateBody = components["schemas"]["AcceptCandidateAction"];
export type SourceUpdateBody = components["schemas"]["SourceUpdate"];
export type TargetCreateBody = components["schemas"]["TargetCreate"];
export type TargetUpdateBody = components["schemas"]["TargetUpdate"];
export type EventReviewBody = components["schemas"]["EventReview"];
export type NotificationReviewBody = components["schemas"]["NotificationReview"];
export type NotificationOutboxPrepareBody = components["schemas"]["NotificationOutboxPrepareAction"];
export type NotificationOutboxReviewBody = components["schemas"]["NotificationOutboxReviewAction"];
export type NotificationDispatchPreflightBody = components["schemas"]["NotificationDispatchPreflightAction"];
export type ReviewActionBody = components["schemas"]["ReviewAction"];
export type CertificationIntakeReviewBody = components["schemas"]["CertificationIntakeReviewUpsert"];
export type CertificationProjectEstablishBody = components["schemas"]["CertificationProjectEstablishAction"];
export type CertificationProjectEvidenceRefInput = components["schemas"]["CertificationProjectEvidenceRefInput"];
export type CertificationControlEvidenceRefInput = components["schemas"]["CertificationControlEvidenceRefInput"];
export type CertificationProjectEvidenceLinkBody = components["schemas"]["CertificationProjectEvidenceLinkAction"];
export type CertificationProjectRecordEvidenceReviewBody = components["schemas"]["CertificationProjectRecordEvidenceReviewAction"];
export type CertificationProjectRecordDuplicateResolutionBody = components["schemas"]["CertificationProjectRecordDuplicateResolutionAction"];
export type CertificationProjectChecklistCreateBody = components["schemas"]["CertificationProjectChecklistCreateAction"];
export type CertificationProjectChecklistExecutionUpsertBody = components["schemas"]["CertificationProjectChecklistExecutionUpsertAction"];
export type ChecklistRetrospectiveSuggestionCreateBody = components["schemas"]["ChecklistRetrospectiveSuggestionCreateAction"];
export type ChecklistRetrospectiveReviewBody = components["schemas"]["ChecklistRetrospectiveReviewAction"];
export type CertificationProjectConfigurationBaselineCreateBody = components["schemas"]["CertificationProjectConfigurationBaselineCreateAction"];
export type CertificationProjectConfigurationBaselineUpdateBody = components["schemas"]["CertificationProjectConfigurationBaselineUpdateAction"];
export type CertificationProjectConfigurationBaselineTechnicalReviewBody = components["schemas"]["CertificationProjectConfigurationBaselineTechnicalReviewAction"];
export type CertificationProjectConfigurationBaselineSignoffSupportBody = components["schemas"]["CertificationProjectConfigurationBaselineSignoffSupportAction"];
export type CertificationProjectConfigurationBaselineChangeAssessmentBody = components["schemas"]["CertificationProjectConfigurationBaselineChangeAssessmentAction"];
export type CertificationProjectRiskCreateBody = components["schemas"]["CertificationProjectRiskCreateAction"];
export type CertificationProjectRiskTransitionBody = components["schemas"]["CertificationProjectRiskTransitionAction"];
export type CertificationProjectSignoffAssignmentBody = components["schemas"]["CertificationProjectSignoffAssignmentAction"];
export type CertificationProjectSignoffCapabilityCoverageBody = components["schemas"]["CertificationProjectSignoffCapabilityCoverageAction"];
export type CertificationProjectSignoffDecisionBody = components["schemas"]["CertificationProjectSignoffDecisionAction"];
export type CertificationProjectGateUpdateBody = components["schemas"]["CertificationProjectGateUpdateAction"];
export type CertificationProjectGateDecisionBody = components["schemas"]["CertificationProjectGateDecisionAction"];
export type CertificationProjectWorkItemCreateBody = components["schemas"]["CertificationProjectWorkItemCreateAction"];
export type CertificationProjectWorkItemUpdateBody = components["schemas"]["CertificationProjectWorkItemUpdateAction"];
export type CertificationProjectNonconformityCreateBody = components["schemas"]["CertificationProjectNonconformityCreateAction"];
export type CertificationProjectNonconformityUpdateBody = components["schemas"]["CertificationProjectNonconformityUpdateAction"];
export type CertificationProjectTestPlanCreateBody = components["schemas"]["CertificationProjectTestPlanCreateAction"];
export type CertificationProjectTestPlanUpdateBody = components["schemas"]["CertificationProjectTestPlanUpdateAction"];
export type CertificationProjectTestRunCreateBody = components["schemas"]["CertificationProjectTestRunCreateAction"];
export type CertificationProjectTestRunUpdateBody = components["schemas"]["CertificationProjectTestRunUpdateAction"];
export type StructuredSourceSemanticMappingBody = components["schemas"]["StructuredSourceSemanticMappingUpsert"];
export type StructuredSourceSheetLocatorSelectionBody = components["schemas"]["StructuredSourceSheetLocatorSelectionAction"];
export type StructuredSourceRecordPreviewBody = components["schemas"]["StructuredSourceRecordPreviewAction"];
export type StructuredSourceRecordEvidenceCaptureBody = components["schemas"]["StructuredSourceRecordEvidenceCaptureAction"];
export type StructuredSourceRecordEvidenceChainResponse = components["schemas"]["StructuredSourceRecordEvidenceChainResponse"];
export type BackupRetentionPolicyBody = components["schemas"]["BackupRetentionPolicyUpsert"];
export type WeeklyDigestPreviewBody = components["schemas"]["WeeklyDigestPreviewAction"];
export type WeeklyMonitoringReviewBody = components["schemas"]["WeeklyMonitoringReviewAction"];
export type NormativeManualQueryReviewBody = components["schemas"]["NormativeManualQueryReviewAction"];
export type ChecklistTemplateDraftCreateBody = components["schemas"]["ChecklistTemplateDraftCreateAction"];
export type ChecklistTemplateReviewBody = components["schemas"]["ChecklistTemplateReviewAction"];
export type ChecklistTemplateRevisionDraftCreateBody = components["schemas"]["ChecklistTemplateRevisionDraftCreateAction"];

const ErrorShape = z.object({ detail: z.unknown().optional() }).passthrough();

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      Accept: "application/json",
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
  });
  const payload: unknown = await response.json().catch(() => ({}));
  if (!response.ok) {
    const parsed = ErrorShape.safeParse(payload);
    const detail = parsed.success ? parsed.data.detail : undefined;
    throw new ApiError(response.status, typeof detail === "string" ? detail : `请求失败（${response.status}）`);
  }
  return payload as T;
}

export const api = {
  overview: () => request<OverviewResponse>("/api/v1/overview"),
  weeklyDigest: (search = "") =>
    request<WeeklyDigestResponse>(`/api/v1/digests/weekly${search}`),
  previewWeeklyDigest: (body: WeeklyDigestPreviewBody) =>
    request<WeeklyDigestPreviewResponse>("/api/v1/digests/weekly/preview", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  weeklyMonitoringReview: (search = "") =>
    request<WeeklyMonitoringReviewResponse>(`/api/v1/digests/weekly/monitoring-review${search}`),
  saveWeeklyMonitoringReview: (body: WeeklyMonitoringReviewBody) =>
    request<WeeklyMonitoringReviewResponse>("/api/v1/digests/weekly/monitoring-review", {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  certificationIntake: (search = "") =>
    request<CertificationIntakeListResponse>(`/api/v1/certification-intake${search}`),
  certificationIntakeCandidate: (id: string) =>
    request<CertificationIntakeDetailResponse>(
      `/api/v1/certification-intake/${encodeURIComponent(id)}`,
    ),
  certificationIntakeReview: (id: string) =>
    request<CertificationIntakeReviewResponse>(
      `/api/v1/certification-intake/${encodeURIComponent(id)}/review`,
    ),
  saveCertificationIntakeReview: (id: string, body: CertificationIntakeReviewBody) =>
    request<CertificationIntakeReviewResponse>(
      `/api/v1/certification-intake/${encodeURIComponent(id)}/review`,
      { method: "PUT", body: JSON.stringify(body) },
    ),
  establishCertificationProject: (id: string, body: CertificationProjectEstablishBody) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-intake/${encodeURIComponent(id)}/establish-project`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  certificationProjects: () =>
    request<CertificationProjectListResponse>("/api/v1/certification-projects"),
  certificationProject: (id: string) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}`,
    ),
  createCertificationProjectChecklist: (
    id: string,
    body: CertificationProjectChecklistCreateBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/checklists`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  certificationProjectChecklist: (id: string, projectChecklistId: string) =>
    request<CertificationProjectChecklistDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/checklists/${encodeURIComponent(projectChecklistId)}`,
    ),
  saveCertificationProjectChecklistExecution: (
    id: string,
    projectChecklistId: string,
    sourceItemId: string,
    body: CertificationProjectChecklistExecutionUpsertBody,
  ) =>
    request<CertificationProjectChecklistDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/checklists/${encodeURIComponent(projectChecklistId)}/items/${encodeURIComponent(sourceItemId)}/execution`,
      { method: "PUT", body: JSON.stringify(body) },
    ),
  createChecklistRetrospectiveSuggestion: (
    id: string,
    projectChecklistId: string,
    body: ChecklistRetrospectiveSuggestionCreateBody,
  ) =>
    request<ChecklistRetrospectiveSuggestionResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/checklists/${encodeURIComponent(projectChecklistId)}/retrospective-suggestions`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  createCertificationProjectWorkItem: (
    id: string,
    body: CertificationProjectWorkItemCreateBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/work-items`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  updateCertificationProjectWorkItem: (
    id: string,
    workItemId: string,
    body: CertificationProjectWorkItemUpdateBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/work-items/${encodeURIComponent(workItemId)}`,
      { method: "PUT", body: JSON.stringify(body) },
    ),
  createCertificationProjectNonconformity: (
    id: string,
    body: CertificationProjectNonconformityCreateBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/nonconformities`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  updateCertificationProjectNonconformity: (
    id: string,
    nonconformityId: string,
    body: CertificationProjectNonconformityUpdateBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/nonconformities/${encodeURIComponent(nonconformityId)}`,
      { method: "PUT", body: JSON.stringify(body) },
    ),
  createCertificationProjectTestPlan: (
    id: string,
    body: CertificationProjectTestPlanCreateBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/test-plans`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  updateCertificationProjectTestPlan: (
    id: string,
    testPlanId: string,
    body: CertificationProjectTestPlanUpdateBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/test-plans/${encodeURIComponent(testPlanId)}`,
      { method: "PUT", body: JSON.stringify(body) },
    ),
  createCertificationProjectTestRun: (
    id: string,
    testPlanId: string,
    body: CertificationProjectTestRunCreateBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/test-plans/${encodeURIComponent(testPlanId)}/runs`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  updateCertificationProjectTestRun: (
    id: string,
    testPlanId: string,
    testRunId: string,
    body: CertificationProjectTestRunUpdateBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/test-plans/${encodeURIComponent(testPlanId)}/runs/${encodeURIComponent(testRunId)}`,
      { method: "PUT", body: JSON.stringify(body) },
    ),
  linkCertificationProjectEvidence: (
    id: string,
    body: CertificationProjectEvidenceLinkBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/evidence-links`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  reviewCertificationProjectRecordEvidence: (
    id: string,
    snapshotId: string,
    body: CertificationProjectRecordEvidenceReviewBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/record-evidence/${encodeURIComponent(snapshotId)}/review`,
      { method: "PUT", body: JSON.stringify(body) },
    ),
  certificationProjectRecordDuplicateCandidates: (id: string) =>
    request<CertificationProjectRecordDuplicateListResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/record-evidence/duplicate-candidates`,
    ),
  reviewCertificationProjectRecordDuplicate: (
    id: string,
    pairId: string,
    body: CertificationProjectRecordDuplicateResolutionBody,
  ) =>
    request<CertificationProjectRecordDuplicateListResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/record-evidence/duplicate-resolutions/${encodeURIComponent(pairId)}`,
      { method: "PUT", body: JSON.stringify(body) },
    ),
  createCertificationProjectConfigurationBaseline: (
    id: string,
    body: CertificationProjectConfigurationBaselineCreateBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/configuration-baselines`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  updateCertificationProjectConfigurationBaseline: (
    id: string,
    baselineId: string,
    body: CertificationProjectConfigurationBaselineUpdateBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/configuration-baselines/${encodeURIComponent(baselineId)}`,
      { method: "PUT", body: JSON.stringify(body) },
    ),
  reviewCertificationProjectConfigurationBaseline: (
    id: string,
    baselineId: string,
    body: CertificationProjectConfigurationBaselineTechnicalReviewBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/configuration-baselines/${encodeURIComponent(baselineId)}/technical-review`,
      { method: "PUT", body: JSON.stringify(body) },
    ),
  mapCertificationProjectConfigurationBaselineSignoffSupport: (
    id: string,
    baselineId: string,
    signoffCode: string,
    body: CertificationProjectConfigurationBaselineSignoffSupportBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/configuration-baselines/${encodeURIComponent(baselineId)}/signoff-supports/${encodeURIComponent(signoffCode)}`,
      { method: "PUT", body: JSON.stringify(body) },
    ),
  assessCertificationProjectConfigurationBaselineChange: (
    id: string,
    baselineId: string,
    body: CertificationProjectConfigurationBaselineChangeAssessmentBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/configuration-baselines/${encodeURIComponent(baselineId)}/change-assessment`,
      { method: "PUT", body: JSON.stringify(body) },
    ),
  createCertificationProjectRisk: (id: string, body: CertificationProjectRiskCreateBody) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/risks`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  transitionCertificationProjectRisk: (
    id: string,
    riskId: string,
    body: CertificationProjectRiskTransitionBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/risks/${encodeURIComponent(riskId)}/transition`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  assignCertificationProjectSignoff: (
    id: string,
    signoffCode: string,
    body: CertificationProjectSignoffAssignmentBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/signoffs/${encodeURIComponent(signoffCode)}/assignment`,
      { method: "PUT", body: JSON.stringify(body) },
    ),
  assessCertificationProjectSignoffCapabilityCoverage: (
    id: string,
    signoffCode: string,
    body: CertificationProjectSignoffCapabilityCoverageBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/signoffs/${encodeURIComponent(signoffCode)}/capability-coverage`,
      { method: "PUT", body: JSON.stringify(body) },
    ),
  decideCertificationProjectSignoff: (
    id: string,
    signoffCode: string,
    body: CertificationProjectSignoffDecisionBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/signoffs/${encodeURIComponent(signoffCode)}/decision`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  updateCertificationProjectGate: (
    id: string,
    gateCode: string,
    body: CertificationProjectGateUpdateBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/gates/${encodeURIComponent(gateCode)}`,
      { method: "PUT", body: JSON.stringify(body) },
    ),
  decideCertificationProjectGate: (
    id: string,
    gateCode: string,
    body: CertificationProjectGateDecisionBody,
  ) =>
    request<CertificationProjectDetailResponse>(
      `/api/v1/certification-projects/${encodeURIComponent(id)}/gates/${encodeURIComponent(gateCode)}/decision`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  health: () => request<HealthResponse>("/api/v1/system/health"),
  backupRetention: () =>
    request<BackupRetentionResponse>("/api/v1/system/backup-retention"),
  saveBackupRetentionPolicy: (body: BackupRetentionPolicyBody) =>
    request<BackupRetentionResponse>("/api/v1/system/backup-retention", {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  knowledgeSearch: (search: string) =>
    request<KnowledgeSearchResponse>(`/api/v1/knowledge/search${search}`),
  checklistAssets: () =>
    request<ChecklistAssetCatalogResponse>("/api/v1/checklist-assets"),
  checklistAsset: (id: string) =>
    request<ChecklistAssetDetailResponse>(
      `/api/v1/checklist-assets/${encodeURIComponent(id)}`,
    ),
  checklistTemplateDrafts: (limit = 50, offset = 0) =>
    request<ChecklistTemplateDraftListResponse>(
      `/api/v1/checklist-template-drafts?limit=${limit}&offset=${offset}`,
    ),
  checklistTemplateDraft: (id: string) =>
    request<ChecklistTemplateDraftDetailResponse>(
      `/api/v1/checklist-template-drafts/${encodeURIComponent(id)}`,
    ),
  createChecklistTemplateDraft: (
    assetId: string,
    body: ChecklistTemplateDraftCreateBody,
  ) =>
    request<ChecklistTemplateDraftDetailResponse>(
      `/api/v1/checklist-assets/${encodeURIComponent(assetId)}/template-drafts`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  reviewChecklistTemplateDraft: (
    draftId: string,
    body: ChecklistTemplateReviewBody,
  ) =>
    request<ChecklistTemplateDraftDetailResponse>(
      `/api/v1/checklist-template-drafts/${encodeURIComponent(draftId)}/review`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  checklistTemplates: (limit = 50, offset = 0) =>
    request<ChecklistTemplateListResponse>(
      `/api/v1/checklist-templates?limit=${limit}&offset=${offset}`,
    ),
  checklistTemplateRetrospectives: (templateId: string) =>
    request<ChecklistRetrospectiveListResponse>(
      `/api/v1/checklist-templates/${encodeURIComponent(templateId)}/retrospective-suggestions`,
    ),
  reviewChecklistRetrospectiveSuggestion: (
    suggestionId: string,
    body: ChecklistRetrospectiveReviewBody,
  ) =>
    request<ChecklistRetrospectiveSuggestionResponse>(
      `/api/v1/checklist-retrospective-suggestions/${encodeURIComponent(suggestionId)}/review`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  createChecklistTemplateRevisionDraft: (
    templateId: string,
    body: ChecklistTemplateRevisionDraftCreateBody,
  ) =>
    request<ChecklistTemplateDraftDetailResponse>(
      `/api/v1/checklist-templates/${encodeURIComponent(templateId)}/revision-drafts`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  checklistTemplateVersion: (id: string) =>
    request<ChecklistTemplateDetailResponse>(
      `/api/v1/checklist-template-versions/${encodeURIComponent(id)}`,
    ),
  candidates: (search = "") => request<CandidateListResponse>(`/api/v1/source-candidates${search}`),
  candidate: (id: string) => request<CandidateResponse>(`/api/v1/source-candidates/${encodeURIComponent(id)}`),
  acceptCandidate: (id: string, body: AcceptCandidateBody) =>
    request<SourceResponse>(`/api/v1/source-candidates/${encodeURIComponent(id)}/accept`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  ignoreCandidate: (id: string, body: ReviewActionBody) =>
    request<CandidateResponse>(`/api/v1/source-candidates/${encodeURIComponent(id)}/ignore`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  sources: () => request<SourceListResponse>("/api/v1/sources"),
  source: (id: string) => request<SourceResponse>(`/api/v1/sources/${encodeURIComponent(id)}`),
  updateSource: (id: string, body: SourceUpdateBody) =>
    request<SourceResponse>(`/api/v1/sources/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  pauseSource: (id: string, body: ReviewActionBody) =>
    request<SourceResponse>(`/api/v1/sources/${encodeURIComponent(id)}/pause`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  activateSource: (id: string, body: ReviewActionBody) =>
    request<SourceResponse>(`/api/v1/sources/${encodeURIComponent(id)}/activate`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  sourceVersions: (id: string) =>
    request<Record<string, unknown>>(`/api/v1/sources/${encodeURIComponent(id)}/versions`),
  createTarget: (sourceId: string, body: TargetCreateBody) =>
    request<TargetResponse>(`/api/v1/sources/${encodeURIComponent(sourceId)}/targets`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  target: (id: string) => request<TargetResponse>(`/api/v1/targets/${encodeURIComponent(id)}`),
  updateTarget: (id: string, body: TargetUpdateBody) =>
    request<TargetResponse>(`/api/v1/targets/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  pauseTarget: (id: string, body: ReviewActionBody) =>
    request<TargetResponse>(`/api/v1/targets/${encodeURIComponent(id)}/pause`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  activateTarget: (id: string, body: ReviewActionBody) =>
    request<TargetResponse>(`/api/v1/targets/${encodeURIComponent(id)}/activate`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  targetVersions: (id: string) =>
    request<Record<string, unknown>>(`/api/v1/targets/${encodeURIComponent(id)}/versions`),
  testFetch: (targetId: string) =>
    request<Record<string, unknown>>(`/api/v1/targets/${encodeURIComponent(targetId)}/test-fetch`, {
      method: "POST",
    }),
  changes: () => request<ChangeListResponse>("/api/v1/changes"),
  change: (id: string) => request<ChangeResponse>(`/api/v1/changes/${encodeURIComponent(id)}`),
  reviewChange: (id: string, body: EventReviewBody) =>
    request<ChangeResponse>(`/api/v1/changes/${encodeURIComponent(id)}/reviews`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  notification: (id: string) =>
    request<NotificationResponse>(`/api/v1/changes/${encodeURIComponent(id)}/notification-preview`),
  reviewNotification: (id: string, body: NotificationReviewBody) =>
    request<NotificationResponse>(`/api/v1/notifications/${encodeURIComponent(id)}/reviews`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  prepareNotificationOutbox: (id: string, body: NotificationOutboxPrepareBody) =>
    request<NotificationOutboxResponse>(`/api/v1/notifications/${encodeURIComponent(id)}/outbox`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  notificationOutbox: (id: string) =>
    request<NotificationOutboxResponse>(`/api/v1/notification-outbox/${encodeURIComponent(id)}`),
  reviewNotificationOutbox: (id: string, body: NotificationOutboxReviewBody) =>
    request<NotificationOutboxResponse>(`/api/v1/notification-outbox/${encodeURIComponent(id)}/reviews`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  preflightNotificationDispatch: (id: string, body: NotificationDispatchPreflightBody) =>
    request<NotificationOutboxResponse>(`/api/v1/notification-outbox/${encodeURIComponent(id)}/dispatch-preflight`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  standards: (search = "") =>
    request<NormativeDocumentListResponse>(`/api/v1/normative-documents${search}`),
  normativeCompanySources: () =>
    request<NormativeCompanySourceInventoryResponse>("/api/v1/normative-company-sources"),
  normativeMonitoringCoverage: () =>
    request<NormativeMonitoringCoverageResponse>("/api/v1/normative-monitoring-coverage"),
  recordNormativeManualQueryReview: (
    sourceId: string,
    body: NormativeManualQueryReviewBody,
  ) => request<NormativeMonitoringCoverageResponse>(
    `/api/v1/normative-monitoring-coverage/manual-queries/${encodeURIComponent(sourceId)}/receipts`,
    { method: "POST", body: JSON.stringify(body) },
  ),
  standard: (id: string, versionId = "", asOf = "") => {
    const params = new URLSearchParams();
    if (versionId) params.set("version_id", versionId);
    if (asOf) params.set("as_of", asOf);
    const search = params.toString();
    return request<NormativeDocumentDetailResponse>(
      `/api/v1/normative-documents/${encodeURIComponent(id)}${search ? `?${search}` : ""}`,
    );
  },
  clause: (id: string, asOf = "") =>
    request<NormativeClauseDetailResponse>(
      `/api/v1/normative-clauses/${encodeURIComponent(id)}${asOf ? `?as_of=${encodeURIComponent(asOf)}` : ""}`,
    ),
  standardClauseTexts: (id: string, versionId = "", asOf = "") => {
    const params = new URLSearchParams();
    if (versionId) params.set("version_id", versionId);
    if (asOf) params.set("as_of", asOf);
    const search = params.toString();
    return request<NormativeClauseBilingualResponse>(
      `/api/v1/normative-documents/${encodeURIComponent(id)}/clause-texts${search ? `?${search}` : ""}`,
    );
  },
  structuredSources: (search = "") =>
    request<StructuredSourceListResponse>(`/api/v1/structured-sources${search}`),
  structuredSource: (id: string) =>
    request<StructuredSourceDetailResponse>(`/api/v1/structured-sources/${encodeURIComponent(id)}`),
  structuredSourceSheetLocatorCandidates: (id: string) =>
    request<StructuredSourceSheetLocatorCandidatesResponse>(
      `/api/v1/structured-sources/${encodeURIComponent(id)}/sheet-locator-candidates`,
    ),
  selectStructuredSourceSheetLocator: (
    id: string,
    body: StructuredSourceSheetLocatorSelectionBody,
  ) =>
    request<StructuredSourceDetailResponse>(
      `/api/v1/structured-sources/${encodeURIComponent(id)}/sheet-locator`,
      { method: "PUT", body: JSON.stringify(body) },
    ),
  saveStructuredSourceSemanticMapping: (
    id: string,
    body: StructuredSourceSemanticMappingBody,
  ) =>
    request<StructuredSourceDetailResponse>(
      `/api/v1/structured-sources/${encodeURIComponent(id)}/semantic-mapping`,
      { method: "PUT", body: JSON.stringify(body) },
    ),
  previewStructuredSourceRecords: (
    id: string,
    body: StructuredSourceRecordPreviewBody,
  ) =>
    request<StructuredSourceRecordPreviewResponse>(
      `/api/v1/structured-sources/${encodeURIComponent(id)}/records/preview`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  captureStructuredSourceRecordEvidence: (
    id: string,
    body: StructuredSourceRecordEvidenceCaptureBody,
  ) =>
    request<StructuredSourceDetailResponse>(
      `/api/v1/structured-sources/${encodeURIComponent(id)}/records/evidence-snapshots`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  structuredSourceRecordEvidenceChain: (id: string, recordRef: string) =>
    request<StructuredSourceRecordEvidenceChainResponse>(
      `/api/v1/structured-sources/${encodeURIComponent(id)}/records/${encodeURIComponent(recordRef)}/evidence-snapshots`,
    ),
  runs: () => request<RunsResponse>("/api/v1/system/runs"),
  run: (id: string) =>
    request<RunDetailResponse>(`/api/v1/system/runs/${encodeURIComponent(id)}`),
};

export type JsonRecord = Record<string, unknown>;

export function asRecord(value: unknown): JsonRecord {
  return value && typeof value === "object" && !Array.isArray(value) ? (value as JsonRecord) : {};
}

export function asRows(value: unknown, key = "items"): JsonRecord[] {
  const rows = asRecord(value)[key];
  return Array.isArray(rows) ? rows.map(asRecord) : [];
}

export function asText(value: unknown, fallback = "—"): string {
  return typeof value === "string" && value.trim() ? value : fallback;
}

export function asNumber(value: unknown): number {
  return typeof value === "number" && Number.isFinite(value) ? value : 0;
}

export function asBoolean(value: unknown): boolean {
  return value === true || value === 1;
}

export function asStrings(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
}

export function formatDate(value: unknown, fallback = "—"): string {
  if (typeof value !== "string" || !value) return fallback;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(date);
}

export function formatPercent(value: unknown): string {
  const number = typeof value === "number" && Number.isFinite(value) ? value : 0;
  return `${Math.round(number * 100)}%`;
}
