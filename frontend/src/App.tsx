import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { LoadingState } from "./components/ui";

const corePages = () => import("./pages");
const standardPages = () => import("./features/standards/pages");
const registryPages = () => import("./features/source-registry/pages");
const knowledgePages = () => import("./features/knowledge/pages");
const checklistPages = () => import("./features/checklists/pages");
const checklistTemplatePages = () => import("./features/checklists/template-drafts");
const intakePages = () => import("./features/certification-intake/pages");
const projectPages = () => import("./features/certification-projects/pages");
const retentionPages = () => import("./features/system/retention");
const operationsHealthPages = () => import("./features/system/operations-health");
const digestPages = () => import("./features/digests/pages");
const notificationPages = () => import("./features/notifications/pages");

const OverviewPage = lazy(() => corePages().then(({ OverviewPage }) => ({ default: OverviewPage })));
const CandidatesPage = lazy(() => corePages().then(({ CandidatesPage }) => ({ default: CandidatesPage })));
const CandidateDetailPage = lazy(() => corePages().then(({ CandidateDetailPage }) => ({ default: CandidateDetailPage })));
const SourcesPage = lazy(() => corePages().then(({ SourcesPage }) => ({ default: SourcesPage })));
const SourceDetailPage = lazy(() => corePages().then(({ SourceDetailPage }) => ({ default: SourceDetailPage })));
const SourceEditPage = lazy(() => corePages().then(({ SourceEditPage }) => ({ default: SourceEditPage })));
const TargetEditorPage = lazy(() => corePages().then(({ TargetEditorPage }) => ({ default: TargetEditorPage })));
const TargetVersionsPage = lazy(() => corePages().then(({ TargetVersionsPage }) => ({ default: TargetVersionsPage })));
const TargetTestPage = lazy(() => corePages().then(({ TargetTestPage }) => ({ default: TargetTestPage })));
const ChangesPage = lazy(() => corePages().then(({ ChangesPage }) => ({ default: ChangesPage })));
const ChangeDetailPage = lazy(() => corePages().then(({ ChangeDetailPage }) => ({ default: ChangeDetailPage })));
const NotificationPreviewPage = lazy(() => corePages().then(({ NotificationPreviewPage }) => ({ default: NotificationPreviewPage })));
const RunsPage = lazy(() => corePages().then(({ RunsPage }) => ({ default: RunsPage })));
const RunDetailPage = lazy(() => corePages().then(({ RunDetailPage }) => ({ default: RunDetailPage })));
const NotFoundPage = lazy(() => corePages().then(({ NotFoundPage }) => ({ default: NotFoundPage })));
const StandardsPage = lazy(() => standardPages().then(({ StandardsPage }) => ({ default: StandardsPage })));
const StandardComparisonPage = lazy(() => standardPages().then(({ StandardComparisonPage }) => ({ default: StandardComparisonPage })));
const StandardClauseTextsPage = lazy(() => standardPages().then(({ StandardClauseTextsPage }) => ({ default: StandardClauseTextsPage })));
const StandardDetailPage = lazy(() => standardPages().then(({ StandardDetailPage }) => ({ default: StandardDetailPage })));
const ClauseDetailPage = lazy(() => standardPages().then(({ ClauseDetailPage }) => ({ default: ClauseDetailPage })));
const StructuredSourcesPage = lazy(() => registryPages().then(({ StructuredSourcesPage }) => ({ default: StructuredSourcesPage })));
const StructuredSourceDetailPage = lazy(() => registryPages().then(({ StructuredSourceDetailPage }) => ({ default: StructuredSourceDetailPage })));
const KnowledgeSearchPage = lazy(() => knowledgePages().then(({ KnowledgeSearchPage }) => ({ default: KnowledgeSearchPage })));
const ChecklistAssetsPage = lazy(() => checklistPages().then(({ ChecklistAssetsPage }) => ({ default: ChecklistAssetsPage })));
const ChecklistAssetDetailPage = lazy(() => checklistPages().then(({ ChecklistAssetDetailPage }) => ({ default: ChecklistAssetDetailPage })));
const ChecklistTemplateDraftsPage = lazy(() => checklistTemplatePages().then(({ ChecklistTemplateDraftsPage }) => ({ default: ChecklistTemplateDraftsPage })));
const ChecklistTemplateDraftDetailPage = lazy(() => checklistTemplatePages().then(({ ChecklistTemplateDraftDetailPage }) => ({ default: ChecklistTemplateDraftDetailPage })));
const ChecklistTemplateDetailPage = lazy(() => checklistTemplatePages().then(({ ChecklistTemplateDetailPage }) => ({ default: ChecklistTemplateDetailPage })));
const CertificationIntakePage = lazy(() => intakePages().then(({ CertificationIntakePage }) => ({ default: CertificationIntakePage })));
const CertificationIntakeReviewPage = lazy(() => intakePages().then(({ CertificationIntakeReviewPage }) => ({ default: CertificationIntakeReviewPage })));
const CertificationIntakeDetailPage = lazy(() => intakePages().then(({ CertificationIntakeDetailPage }) => ({ default: CertificationIntakeDetailPage })));
const CertificationProjectsPage = lazy(() => projectPages().then(({ CertificationProjectsPage }) => ({ default: CertificationProjectsPage })));
const CertificationProjectDetailPage = lazy(() => projectPages().then(({ CertificationProjectDetailPage }) => ({ default: CertificationProjectDetailPage })));
const CertificationProjectNonconformityPage = lazy(() => projectPages().then(({ CertificationProjectNonconformityPage }) => ({ default: CertificationProjectNonconformityPage })));
const BackupRetentionPage = lazy(() => retentionPages().then(({ BackupRetentionPage }) => ({ default: BackupRetentionPage })));
const OperationsHealthPage = lazy(() => operationsHealthPages().then(({ OperationsHealthPage }) => ({ default: OperationsHealthPage })));
const WeeklyDigestPage = lazy(() => digestPages().then(({ WeeklyDigestPage }) => ({ default: WeeklyDigestPage })));
const NotificationOutboxPage = lazy(() => notificationPages().then(({ NotificationOutboxPage }) => ({ default: NotificationOutboxPage })));

export function App() {
  return (
    <AppShell>
      <Suspense fallback={<div className="page"><LoadingState label="正在加载产品模块…" /></div>}>
        <Routes>
          <Route path="/" element={<Navigate to="/compliance-watch/overview" replace />} />
          <Route path="/compliance-watch" element={<Navigate to="/compliance-watch/overview" replace />} />
          <Route path="/compliance-watch/overview" element={<OverviewPage />} />
          <Route path="/compliance-watch/certification-intake" element={<CertificationIntakePage />} />
          <Route path="/compliance-watch/certification-intake/:candidateId/review" element={<CertificationIntakeReviewPage />} />
          <Route path="/compliance-watch/certification-intake/:candidateId" element={<CertificationIntakeDetailPage />} />
          <Route path="/compliance-watch/projects" element={<CertificationProjectsPage />} />
          <Route path="/compliance-watch/projects/:projectId" element={<CertificationProjectDetailPage />} />
          <Route path="/compliance-watch/projects/:projectId/nonconformities/:nonconformityId" element={<CertificationProjectNonconformityPage />} />
          <Route path="/compliance-watch/sources" element={<SourcesPage />} />
          <Route path="/compliance-watch/sources/candidates" element={<CandidatesPage />} />
          <Route path="/compliance-watch/sources/candidates/:candidateId" element={<CandidateDetailPage />} />
          <Route path="/compliance-watch/sources/:sourceId/edit" element={<SourceEditPage />} />
          <Route path="/compliance-watch/sources/:sourceId/targets/new" element={<TargetEditorPage />} />
          <Route path="/compliance-watch/sources/:sourceId/targets/:targetId/edit" element={<TargetEditorPage />} />
          <Route path="/compliance-watch/sources/:sourceId/targets/:targetId/test" element={<TargetTestPage />} />
          <Route path="/compliance-watch/sources/:sourceId/targets/:targetId/versions" element={<TargetVersionsPage />} />
          <Route path="/compliance-watch/sources/:sourceId" element={<SourceDetailPage />} />
          <Route path="/compliance-watch/changes" element={<ChangesPage />} />
          <Route path="/compliance-watch/changes/:eventId" element={<ChangeDetailPage />} />
          <Route path="/compliance-watch/changes/:eventId/notification-preview" element={<NotificationPreviewPage />} />
          <Route path="/compliance-watch/notification-outbox/:outboxId" element={<NotificationOutboxPage />} />
          <Route path="/compliance-watch/digests/weekly" element={<WeeklyDigestPage />} />
          <Route path="/compliance-watch/standards" element={<StandardsPage />} />
          <Route path="/compliance-watch/standards/:documentId/compare" element={<StandardComparisonPage />} />
          <Route path="/compliance-watch/standards/:documentId/clause-texts" element={<StandardClauseTextsPage />} />
          <Route path="/compliance-watch/standards/:documentId" element={<StandardDetailPage />} />
          <Route path="/compliance-watch/standards/:documentId/clauses/:clauseId" element={<ClauseDetailPage />} />
          <Route path="/compliance-watch/knowledge" element={<KnowledgeSearchPage />} />
          <Route path="/compliance-watch/checklists" element={<ChecklistAssetsPage />} />
          <Route path="/compliance-watch/checklists/:assetId" element={<ChecklistAssetDetailPage />} />
          <Route path="/compliance-watch/checklist-templates" element={<ChecklistTemplateDraftsPage />} />
          <Route path="/compliance-watch/checklist-templates/published/:templateVersionId" element={<ChecklistTemplateDetailPage />} />
          <Route path="/compliance-watch/checklist-templates/:draftId" element={<ChecklistTemplateDraftDetailPage />} />
          <Route path="/compliance-watch/system/structured-sources" element={<StructuredSourcesPage />} />
          <Route path="/compliance-watch/system/structured-sources/:sourceId" element={<StructuredSourceDetailPage />} />
          <Route path="/compliance-watch/system/operations" element={<OperationsHealthPage />} />
          <Route path="/compliance-watch/system/runs" element={<RunsPage />} />
          <Route path="/compliance-watch/system/runs/:runId" element={<RunDetailPage />} />
          <Route path="/compliance-watch/system/retention" element={<BackupRetentionPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </Suspense>
    </AppShell>
  );
}
