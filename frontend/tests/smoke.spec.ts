import { expect, test, type Page } from "@playwright/test";

async function openProductRoute(page: Page, route: string) {
  const response = await page.goto(route);
  expect(response, `missing navigation response for ${route}`).not.toBeNull();
  expect(response?.ok(), `route failed: ${route}`).toBeTruthy();
  await expect(page.getByRole("main")).toBeVisible();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
}

async function expectNoHorizontalOverflow(page: Page, route: string) {
  await openProductRoute(page, route);
  const dimensions = await page.evaluate(() => ({
    clientWidth: document.documentElement.clientWidth,
    scrollWidth: document.documentElement.scrollWidth,
  }));
  expect(
    dimensions.scrollWidth,
    `${route} overflowed by ${dimensions.scrollWidth - dimensions.clientWidth}px`,
  ).toBeLessThanOrEqual(dimensions.clientWidth + 1);
}

const humanFacingMachineTerms = [
  "schema",
  "hash",
  "receipt",
  "locator",
  "payload",
  "outbox",
  "dispatch",
  "readback",
  "external_write",
  "api",
  "checkpoint",
  "projection",
  "orchestration",
  "fail-closed",
  "外部写入",
  "证据链",
  "控制面",
  "元数据",
  "切片",
] as const;

const projectWorkspaceMachineTerms = [
  ...humanFacingMachineTerms,
  "owner-only",
  "项目令牌",
  "不可变",
  "版本化",
  "结构化",
  "快照",
  "映射",
  "wbs",
  "ncr",
] as const;

test("workbench leads with human tasks and global search opens the experience library", async ({ page }) => {
  const overviewResponse = page.waitForResponse((response) =>
    response.url().endsWith("/api/v1/overview"),
  );
  const healthResponse = page.waitForResponse((response) =>
    response.url().endsWith("/api/v1/system/health"),
  );
  await openProductRoute(page, "/compliance-watch/overview");

  const overview = (await (await overviewResponse).json()) as {
    certification_readiness?: {
      counts?: {
        candidate_groups?: number;
        high_signal_specific_document_groups?: number;
        high_signal_message_only_groups?: number;
      };
      stages?: Array<{ key?: string; label?: string; status?: string }>;
      next_action?: { label?: string; route?: string };
      boundary?: { automatic_business_state_change?: boolean };
    };
  };
  const response = await healthResponse;
  expect(response.ok()).toBeTruthy();
  const health = (await response.json()) as {
    schema?: string;
    external_delivery_enabled?: boolean;
    connectors?: Array<{
      label?: string;
      status?: string;
      coverage_status?: string;
    }>;
  };
  expect(health.schema).toBe("compliance-watch-health/v1");
  expect(health.external_delivery_enabled).toBe(false);
  await expect(page.getByText("当前资料", { exact: true })).toBeVisible();
  await expect(page.getByText("安全模式", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: "今天要处理什么？" })).toBeVisible();
  await expect(page.getByRole("link", { name: /查法规与标准/ })).toBeVisible();
  await expect(page.getByRole("link", { name: /看 Checklist 原件/ })).toHaveAttribute("href", "/compliance-watch/checklists");
  await expect(page.getByRole("heading", { level: 2, name: "当前工作进展" })).toBeVisible();
  const connectorStatusLabels: Record<string, string> = {
    healthy: "正常可用",
    degraded: "部分受限",
    unavailable: "暂不可用",
    available: "可用",
    partial: "部分可用",
    missing: "尚缺资料",
    unknown: "状态未知",
  };
  expect(health.connectors?.length).toBeGreaterThan(0);
  for (const connector of health.connectors ?? []) {
    const status = connectorStatusLabels[connector.status ?? ""];
    const coverageStatus = connectorStatusLabels[connector.coverage_status ?? ""];
    expect(status, `unmapped connector status: ${connector.status}`).toBeTruthy();
    expect(
      coverageStatus,
      `unmapped connector coverage: ${connector.coverage_status}`,
    ).toBeTruthy();
    const row = page.locator(".connector-row").filter({ hasText: connector.label ?? "" });
    await expect(row).toContainText(status);
    await expect(row).toContainText(coverageStatus);
  }
  expect(await page.getByText("误报", { exact: true }).count()).toBeGreaterThan(0);
  await expect(page.getByText("查看不会修改原始资料", { exact: true })).toBeVisible();
  await expect(page.getByText("未经授权不会发送消息", { exact: true })).toBeVisible();
  await expect(page.getByTestId("certification-readiness-candidates")).toHaveText(
    String(overview.certification_readiness?.counts?.candidate_groups ?? 0),
  );
  await expect(page.getByTestId("certification-readiness-next-action")).toContainText(
    overview.certification_readiness?.next_action?.label ?? "",
  );
  await expect(page.getByTestId("certification-readiness-next-action")).toContainText(
    `有直接资料 ${overview.certification_readiness?.counts?.high_signal_specific_document_groups ?? 0}`,
  );
  await expect(page.getByTestId("certification-readiness-next-action")).toContainText(
    `只有消息线索 ${overview.certification_readiness?.counts?.high_signal_message_only_groups ?? 0}`,
  );
  await expect(
    page.getByTestId("certification-readiness-next-action").getByRole("link", {
      name: overview.certification_readiness?.next_action?.label ?? "",
    }),
  ).toHaveAttribute(
    "href",
    overview.certification_readiness?.next_action?.route ?? "",
  );
  expect(overview.certification_readiness?.stages).toHaveLength(5);
  await expect(page.getByRole("heading", { level: 3, name: "认证工作进度" })).toBeVisible();
  const stageRail = page.getByTestId("certification-readiness-stages");
  await expect(stageRail.locator("li")).toHaveCount(5);
  await expect(stageRail).toContainText("整理项目线索");
  await expect(stageRail).toContainText("跟踪法规变化");
  await expect(stageRail).toContainText("已发送");
  expect(overview.certification_readiness?.boundary?.automatic_business_state_change).toBe(false);

  const search = page.getByRole("textbox", { name: "全局搜索" });
  await search.fill("IEC 61010-1");
  await search.press("Enter");
  await expect(page).toHaveURL(/\/compliance-watch\/knowledge\?q=IEC(?:%20|\+)61010-1$/);
  await expect(page.getByRole("heading", { level: 1, name: "先看已有 Checklist，再找过去怎么做" })).toBeVisible();
});

test("weekly digest keeps curation manual and generates only a hash-bound local preview", async ({ page }) => {
  const firstId = `cwevent_${"1".repeat(20)}`;
  const secondId = `cwevent_${"2".repeat(20)}`;
  const blockedId = `cwevent_${"3".repeat(20)}`;
  const contentHash = "a".repeat(64);
  const window = {
    week_start: "2026-07-13",
    week_end: "2026-07-19",
    start_at: "2026-07-13T00:00:00+08:00",
    end_at_exclusive: "2026-07-20T00:00:00+08:00",
  };
  const boundary = {
    upstream_write: false,
    external_write: false,
    dispatch_available: false,
    automatic_ranking: false,
    persisted: false,
  };
  const candidate = (eventId: string, summary: string, severity: string) => ({
    event_id: eventId,
    severity,
    summary,
    status: "valid_update",
    simulation: false,
    created_at: "2026-07-16T09:00:00+08:00",
    source_name: "Official fixture source",
    target_name: "Official fixture target",
    source_url: "https://example.com/regulation",
    notification_id: `cwnotify_${eventId.slice(-20)}`,
    notification_status: "reviewed",
    notification_review_count: 1,
    eligible_for_digest: true,
    eligibility_blockers: [],
  });
  const first = candidate(firstId, "First verified regulatory update", "P1");
  const second = candidate(secondId, "Second verified regulatory update", "P2");
  const blocked = {
    ...candidate(blockedId, "Controlled simulation evidence", "P2"),
    status: "false_positive",
    simulation: true,
    eligible_for_digest: false,
    eligibility_blockers: [
      { code: "controlled_simulation", label: "受控演练事件不能进入周摘要候选" },
    ],
  };
  let previewRequest: { selected_event_ids?: string[] } | undefined;
  let monitoringReviewRequest: Record<string, unknown> | undefined;
  let monitoringReviewVersion = 0;
  const monitoringSnapshotHash = "d".repeat(64);
  const monitoringSnapshot = {
    schema: "compliance-watch-weekly-monitoring-coverage-snapshot/v1",
    window,
    scope: {
      active_source_count: 2,
      active_target_count: 2,
      source_ids: ["source-a", "source-b"],
      targets: [
        { target_id: "target-a", source_id: "source-a", target_version: 1, target_updated_at: "2026-07-15T08:00:00+08:00", source_updated_at: "2026-07-15T08:00:00+08:00" },
        { target_id: "target-b", source_id: "source-b", target_version: 1, target_updated_at: "2026-07-15T08:00:00+08:00", source_updated_at: "2026-07-15T08:00:00+08:00" },
      ],
    },
    latest_real_run: {
      run_id: `cwrun_${"e".repeat(20)}`,
      started_at: "2026-07-16T08:00:00+08:00",
      completed_at: "2026-07-16T08:01:00+08:00",
      status: "success",
      targets_planned: 2,
      targets_checked: 2,
      fetch_success: 2,
      fetch_failed: 0,
      external_writes: 0,
      fetched_target_ids: ["target-a", "target-b"],
      successful_target_ids: ["target-a", "target-b"],
      failed_target_ids: [],
      scope_unchanged_since_run: true,
      full_scope_coverage: true,
    },
    changes: { change_events: 3, eligible_change_events: 2, change_facts_hash: "c".repeat(64) },
    external_write_runs: 0,
    eligibility: {
      no_change_allowed: false,
      blockers: [
        { code: "change_events_present", label: "本周已记录 3 个变化事件，需要逐项处理" },
        { code: "eligible_changes_present", label: "其中 2 个变化仍可进入人工回顾" },
      ],
    },
  };
  const monitoringReviewResponse = () => {
    const current = monitoringReviewVersion
      ? {
          review_id: `cwweekreview_${"f".repeat(20)}`,
          week_start: "2026-07-13",
          outcome: "followup_required",
          review_summary: String(monitoringReviewRequest?.review_summary ?? ""),
          coverage_gap: String(monitoringReviewRequest?.coverage_gap ?? ""),
          next_action: String(monitoringReviewRequest?.next_action ?? ""),
          reviewer: String(monitoringReviewRequest?.reviewer ?? ""),
          reason: String(monitoringReviewRequest?.reason ?? ""),
          coverage_snapshot_hash: monitoringSnapshotHash,
          current_version_id: `cwweekreviewv_${"1".repeat(20)}`,
          current_version: monitoringReviewVersion,
          created_at: "2026-07-16T10:10:00+08:00",
          updated_at: "2026-07-16T10:10:00+08:00",
          snapshot_status: "current",
        }
      : null;
    return {
      schema: "compliance-watch-weekly-monitoring-review/v1",
      generated_at: "2026-07-16T10:00:00+08:00",
      coverage_snapshot_hash: monitoringSnapshotHash,
      coverage_snapshot: monitoringSnapshot,
      review: current,
      versions: current ? [{
        version_id: current.current_version_id,
        review_id: current.review_id,
        version_no: current.current_version,
        week_start: current.week_start,
        outcome: current.outcome,
        review_summary: current.review_summary,
        coverage_gap: current.coverage_gap,
        next_action: current.next_action,
        coverage_snapshot_hash: monitoringSnapshotHash,
        changed_by: current.reviewer,
        reason: current.reason,
        created_at: current.created_at,
        snapshot_status: "current",
      }] : [],
      boundary: {
        automatic_no_change: false,
        regulatory_applicability_confirmed: false,
        dispatch_available: false,
        actor_label_is_authentication: false,
        persisted: true,
        upstream_write: false,
        external_write: false,
      },
    };
  };
  await page.route("**/api/v1/digests/weekly**", async (route) => {
    if (route.request().url().includes("/monitoring-review")) {
      if (route.request().method() === "PUT") {
        monitoringReviewRequest = route.request().postDataJSON() as Record<string, unknown>;
        monitoringReviewVersion = 1;
      }
      await route.fulfill({
        contentType: "application/json",
        body: JSON.stringify(monitoringReviewResponse()),
      });
      return;
    }
    if (route.request().url().endsWith("/preview")) {
      previewRequest = route.request().postDataJSON() as { selected_event_ids?: string[] };
      const selected = (previewRequest.selected_event_ids ?? []).map((eventId) =>
        eventId === secondId ? second : first,
      );
      await route.fulfill({
        contentType: "application/json",
        body: JSON.stringify({
          schema: "compliance-watch-weekly-digest-preview/v1",
          title: "法规监控周摘要 · 2026-07-13 至 2026-07-19",
          window,
          items: selected,
          operational_summary: {
            monitoring: { active_sources: 2, active_targets: 2, connector_count: 4, connector_coverage: "partial", latest_connector_check_at: "2026-07-16T08:00:00+08:00" },
            runs: { total: 8, success: 6, partial: 1, failed: 1, blocked: 0, external_write_detected: 0 },
          },
          boundary_notice: "本地预览，不持久化、不发送。",
          content_hash: contentHash,
          generated_at: "2026-07-16T10:00:00+08:00",
          selected_count: selected.length,
          boundary,
        }),
      });
      return;
    }
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        schema: "compliance-watch-weekly-digest/v1",
        status: "ready_with_exclusions",
        generated_at: "2026-07-16T10:00:00+08:00",
        window,
        summary: { change_events: 3, eligible_change_events: 2, excluded_change_events: 1, notifications: 3, notifications_reviewed: 2, notifications_approved: 0, notifications_rejected: 0 },
        monitoring: { active_sources: 2, active_targets: 2, connector_count: 4, connector_coverage: "partial", latest_connector_check_at: "2026-07-16T08:00:00+08:00" },
        runs: { total: 8, success: 6, partial: 1, failed: 1, blocked: 0, external_write_detected: 0 },
        items: [first, second, blocked],
        candidate_pool_truncated: false,
        boundary,
        boundary_notice: "本地预览，不持久化、不发送。",
      }),
    });
  });

  await openProductRoute(page, "/compliance-watch/digests/weekly?week=2026-07-13");
  await expect(page.getByText("由人选择顺序，不会自动发布")).toBeVisible();
  await expect(page.locator(".weekly-digest-candidate", { hasText: "Controlled simulation evidence" }).getByRole("button", { name: "加入摘要" })).toBeDisabled();
  await page.locator(".weekly-digest-candidate", { hasText: "First verified regulatory update" }).getByRole("button", { name: "加入摘要" }).click();
  await page.locator(".weekly-digest-candidate", { hasText: "Second verified regulatory update" }).getByRole("button", { name: "加入摘要" }).click();
  await page.getByRole("button", { name: "上移第 2 项" }).click();
  const previewResponse = page.waitForResponse((response) =>
    response.url().endsWith("/api/v1/digests/weekly/preview"),
  );
  await page.getByRole("button", { name: "生成回顾预览" }).click();
  expect((await previewResponse).ok()).toBeTruthy();

  expect(previewRequest?.selected_event_ids).toEqual([secondId, firstId]);
  await expect(page.getByTestId("weekly-digest-preview")).toBeVisible();
  await expect(page.getByText(contentHash)).toHaveCount(0);
  await expect(page.getByText("这份预览不会保存或发送", { exact: false })).toBeVisible();
  await expect(page.getByRole("button", { name: /发布广播/ })).toHaveCount(0);

  const monitoringReview = page.getByTestId("weekly-monitoring-review");
  await expect(monitoringReview.getByText("对外发送", { exact: true })).toBeVisible();
  await expect(monitoringReview.getByText("外部写入", { exact: true })).toHaveCount(0);
  await expect(monitoringReview.getByText("为什么现在不能记录“未发现需处理变化”")).toBeVisible();
  await monitoringReview.getByLabel("人工复核结论 *").selectOption("followup_required");
  await monitoringReview.getByLabel("复核人 *").fill("weekly reviewer");
  await monitoringReview.getByLabel("复核摘要 *").fill("已核对本周当前监控范围、最新真实运行和三条变化记录。");
  await monitoringReview.getByLabel("覆盖缺口 *").fill("两条变化仍需人工完成内容研判");
  await monitoringReview.getByLabel("下一步 *").fill("逐条回到官方来源完成复核并记录结论");
  await monitoringReview.getByLabel("记录原因 *").fill("记录本周监控覆盖复核结果");
  await monitoringReview.getByText("我已核对当前监控目标、最新真实运行和本周变化").click();
  await monitoringReview.getByText("我确认本次只保存人工复核，不发送消息，也不确认法规适用性").click();
  await expect(monitoringReview.getByRole("button", { name: "保存人工复核" })).toBeEnabled();
  await monitoringReview.getByLabel("复核摘要 *").fill("已核对本周当前监控范围、最新真实运行和三条变化记录；内容已修订。");
  await expect(monitoringReview.getByRole("checkbox").nth(0)).not.toBeChecked();
  await expect(monitoringReview.getByRole("checkbox").nth(1)).not.toBeChecked();
  await expect(monitoringReview.getByRole("button", { name: "保存人工复核" })).toBeDisabled();
  await monitoringReview.getByText("我已核对当前监控目标、最新真实运行和本周变化").click();
  await monitoringReview.getByText("我确认本次只保存人工复核，不发送消息，也不确认法规适用性").click();
  const reviewResponse = page.waitForResponse((response) =>
    response.url().includes("/api/v1/digests/weekly/monitoring-review")
      && response.request().method() === "PUT",
  );
  await monitoringReview.getByRole("button", { name: "保存人工复核" }).click();
  expect((await reviewResponse).ok()).toBeTruthy();
  expect(monitoringReviewRequest?.outcome).toBe("followup_required");
  expect(monitoringReviewRequest?.confirm_current_coverage_reviewed).toBe(true);
  await expect(monitoringReview.getByText("覆盖复核已保存")).toBeVisible();
  await expect(monitoringReview.getByLabel("记录原因 *")).toHaveValue("");
  await expect(monitoringReview.getByRole("checkbox").nth(0)).not.toBeChecked();
  await expect(monitoringReview.getByRole("checkbox").nth(1)).not.toBeChecked();
  await expect(monitoringReview.getByRole("button", { name: "保存新版本" })).toBeDisabled();
});

test("notification scope separates content approval, target review, and blocked sending", async ({ page }) => {
  const eventId = `cwevent_${"4".repeat(20)}`;
  const notificationId = `cwnotify_${"5".repeat(20)}`;
  const outboxId = `cwoutbox_${"6".repeat(20)}`;
  const payloadHash = "a".repeat(64);
  const targetFingerprint = "b".repeat(64);
  let currentTargetFingerprint = targetFingerprint;
  let outboxStatus: "draft" | "reviewed" | "approved" = "draft";
  let outboxVersion = 1;
  let approvals: Array<Record<string, unknown>> = [];
  let receipts: Array<Record<string, unknown>> = [];
  let prepareBody: Record<string, unknown> | undefined;
  let preflightBody: Record<string, unknown> | undefined;
  let nonPreflightDispatchCalls = 0;

  function outboxResponse() {
    const targetConfigCurrent = currentTargetFingerprint === targetFingerprint;
    const reasonCode = !targetConfigCurrent
      ? "target_config_changed"
      : outboxStatus === "approved"
        ? "local_preview_not_dispatchable"
        : "outbox_not_approved";
    return {
      outbox_id: outboxId,
      notification_id: notificationId,
      event_id: eventId,
      target_id: "local_preview",
      target_label: "本地预览",
      channel: "local_markdown",
      payload_hash: payloadHash,
      target_config_fingerprint: targetFingerprint,
      target_config_version: 1,
      status: outboxStatus,
      current_version: outboxVersion,
      prepared_by: "local_operator",
      preparation_reason: "prepare controlled local outbox evidence",
      created_at: "2026-07-16T17:00:00+08:00",
      updated_at: "2026-07-16T17:00:00+08:00",
      notification_status: "approved",
      event_review_status: "valid_update",
      simulation: false,
      approvals,
      dispatch_receipts: receipts,
      dispatch_readiness: {
        ready: false,
        reason_code: reasonCode,
        checks: {
          notification_approved: true,
          event_not_simulation: true,
          outbox_approved: outboxStatus === "approved",
          target_config_valid: true,
          target_config_current: targetConfigCurrent,
          target_enabled: true,
          external_channel: false,
          delivery_authorized: false,
          dispatch_adapter_available: false,
        },
        current_target_fingerprint: currentTargetFingerprint,
        config_version: 1,
        external_write: false,
        dispatch_available: false,
      },
      boundary: {
        local_control_plane_only: true,
        identity_verified: false,
        preflight_only: true,
        dispatch_available: false,
        external_write: false,
        readback_available: false,
      },
    };
  }

  await page.route(`**/api/v1/changes/${eventId}/notification-preview`, async (route) => {
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        notification_id: notificationId,
        event_id: eventId,
        status: "approved",
        event_review_status: "valid_update",
        simulation: false,
        content_hash: payloadHash,
        markdown: "# Controlled local notification\n\nNo external delivery is authorized.",
        reviews: [],
        outbox_targets: [{ target_id: "local_preview", label: "本地预览", channel: "local_markdown", enabled: true, target_config_fingerprint: targetFingerprint }],
        outboxes: [],
        outbox_config: { schema_version: "compliance-watch-notification-targets/v1", config_version: 1, delivery_enabled: false, config_valid: true, reason_codes: [] },
        external_write: false,
        dispatch_available: false,
      }),
    });
  });
  await page.route(`**/api/v1/notifications/${notificationId}/outbox`, async (route) => {
    prepareBody = route.request().postDataJSON() as Record<string, unknown>;
    await route.fulfill({ contentType: "application/json", body: JSON.stringify(outboxResponse()) });
  });
  await page.route(`**/api/v1/notification-outbox/${outboxId}`, async (route) => {
    if (route.request().method() !== "GET") {
      nonPreflightDispatchCalls += 1;
    }
    await route.fulfill({ contentType: "application/json", body: JSON.stringify(outboxResponse()) });
  });
  await page.route(`**/api/v1/notification-outbox/${outboxId}/reviews`, async (route) => {
    const body = route.request().postDataJSON() as Record<string, unknown>;
    outboxStatus = body.status as "reviewed" | "approved";
    outboxVersion += 1;
    approvals = [...approvals, {
      approval_id: `cwoutapproval_${String(outboxVersion).padStart(20, "0")}`,
      outbox_version: outboxVersion,
      status: outboxStatus,
      reviewer: body.reviewer,
      note: body.note,
      payload_hash: payloadHash,
      target_config_fingerprint: targetFingerprint,
      created_at: "2026-07-16T17:01:00+08:00",
    }];
    await route.fulfill({ contentType: "application/json", body: JSON.stringify(outboxResponse()) });
  });
  await page.route(`**/api/v1/notification-outbox/${outboxId}/dispatch-preflight`, async (route) => {
    preflightBody = route.request().postDataJSON() as Record<string, unknown>;
    receipts = [{
      dispatch_id: `cwdispatch_${"7".repeat(20)}`,
      outbox_version: outboxVersion,
      attempt_no: 1,
      outcome: "blocked",
      reason_code: "local_preview_not_dispatchable",
      payload_hash: payloadHash,
      target_config_fingerprint: targetFingerprint,
      current_target_fingerprint: currentTargetFingerprint,
      preflight_fingerprint: "c".repeat(64),
      actor: preflightBody.actor,
      external_write: false,
      readback_status: "not_attempted",
      duration_ms: 0,
      created_at: "2026-07-16T17:02:00+08:00",
    }];
    await route.fulfill({ contentType: "application/json", body: JSON.stringify(outboxResponse()) });
  });

  await openProductRoute(page, `/compliance-watch/changes/${eventId}/notification-preview`);
  const preparePanel = page.locator(".detail-layout__side .panel").filter({ has: page.getByRole("heading", { name: "准备接收目标", exact: true }) });
  await preparePanel.getByLabel("准备说明").fill("prepare an owner-only local outbox rehearsal");
  await preparePanel.getByText("我已核对固定目标与接收范围").click();
  await preparePanel.getByText("我确认本动作不会发送").click();
  await preparePanel.getByRole("button", { name: "保存本地接收目标" }).click();
  await expect(page).toHaveURL(`/compliance-watch/notification-outbox/${outboxId}`);
  expect(prepareBody).toMatchObject({
    target_id: "local_preview",
    payload_hash: payloadHash,
    confirm_target_scope: true,
    confirm_no_dispatch: true,
  });
  expect(JSON.stringify(prepareBody)).not.toContain("webhook");
  expect(JSON.stringify(prepareBody)).not.toContain("recipient");

  const reviewPanel = page.locator(".panel").filter({ has: page.getByRole("heading", { name: "核对接收对象与范围", exact: true }) });
  await reviewPanel.getByLabel("审核说明").fill("fixed target and scope checked");
  await reviewPanel.getByText("我已核对固定接收对象和适用范围").click();
  await reviewPanel.getByText("我确认本次记录不会发送消息").click();
  await reviewPanel.getByRole("button", { name: "记录范围已复核" }).click();
  await expect(page.getByRole("heading", { name: "确认本地接收范围", exact: true })).toBeVisible();

  const approvePanel = page.locator(".panel").filter({ has: page.getByRole("heading", { name: "确认本地接收范围", exact: true }) });
  await approvePanel.getByLabel("审核说明").fill("approved only for local preflight evidence");
  await approvePanel.getByText("我已核对固定接收对象和适用范围").click();
  await approvePanel.getByText("我确认本次记录不会发送消息").click();
  await approvePanel.getByRole("button", { name: "确认本地接收范围" }).click();
  await expect(page.getByText("当前目标仅允许本地预览")).toBeVisible();

  const preflightPanel = page.locator(".panel").filter({ has: page.getByRole("heading", { name: "记录发送条件检查", exact: true }) });
  await preflightPanel.getByLabel("复核说明").fill("record current blockers without delivery");
  await preflightPanel.getByText("我确认只检查发送条件").click();
  await preflightPanel.getByRole("button", { name: "记录阻断证据（不会发送）" }).click();
  expect(preflightBody).toMatchObject({
    payload_hash: payloadHash,
    target_config_fingerprint: targetFingerprint,
    expected_version: 3,
    confirm_preflight_only: true,
  });
  expect(nonPreflightDispatchCalls).toBe(0);
  await expect(page.getByText("是否对外发送").last()).toBeVisible();
  await expect(page.getByText("否", { exact: true }).last()).toBeVisible();
  await expect(page.getByText("未尝试", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: /^发送$/ })).toHaveCount(0);

  currentTargetFingerprint = "d".repeat(64);
  await page.reload();
  await expect(page.getByText("接收对象配置已经变化，需要返回通知草稿重新准备范围。")).toBeVisible();
  await expect(page.getByText("接收对象配置没有变化").locator("..")).toHaveClass(/is-blocked/);

  const notificationInterfaceText = (await page.locator([
    ".page-header",
    ".guardrail-strip",
    ".outbox-readiness-banner",
    ".panel__header",
    ".outbox-check-list",
    ".review-form",
    ".state-panel",
  ].join(", ")).allInnerTexts()).join("\n").toLowerCase();
  for (const term of humanFacingMachineTerms) {
    expect(notificationInterfaceText, `notification scope exposed machine term ${term}`).not.toContain(term);
  }

  await page.setViewportSize({ width: 390, height: 844 });
  const dimensions = await page.evaluate(() => ({
    clientWidth: document.documentElement.clientWidth,
    scrollWidth: document.documentElement.scrollWidth,
  }));
  expect(dimensions.scrollWidth).toBeLessThanOrEqual(dimensions.clientWidth + 1);
});

test("notification pages explain loading, missing, failed, and restricted states", async ({ page }) => {
  const missingOutboxId = `cwoutbox_${"8".repeat(20)}`;
  let releaseMissingOutbox!: () => void;
  const missingOutboxGate = new Promise<void>((resolve) => {
    releaseMissingOutbox = resolve;
  });
  await page.route(`**/api/v1/notification-outbox/${missingOutboxId}`, async (route) => {
    await missingOutboxGate;
    await route.fulfill({ contentType: "application/json", body: "{}" });
  });

  await page.goto(`/compliance-watch/notification-outbox/${missingOutboxId}`);
  await expect(page.getByText("正在读取接收对象和发送条件…", { exact: true })).toBeVisible();
  releaseMissingOutbox();
  await expect(page.getByText("找不到这份接收范围记录", { exact: true })).toBeVisible();
  await expect(page.getByText(/返回通知草稿，从当前固定接收对象重新准备/)).toBeVisible();

  const failedOutboxId = `cwoutbox_${"9".repeat(20)}`;
  await page.route(`**/api/v1/notification-outbox/${failedOutboxId}`, async (route) => {
    await route.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({ detail: "temporary fixture failure" }),
    });
  });
  await page.goto(`/compliance-watch/notification-outbox/${failedOutboxId}`);
  await expect(page.getByRole("alert").getByText("数据读取失败", { exact: true })).toBeVisible();
  await expect(page.getByText(/失败不会触发发送或改变现有审核状态/)).toBeVisible();
  await expect(page.getByRole("button", { name: "重试" })).toBeVisible();

  const missingEventId = `cwevent_${"8".repeat(20)}`;
  await page.route(`**/api/v1/changes/${missingEventId}/notification-preview`, async (route) => {
    await route.fulfill({ contentType: "application/json", body: "{}" });
  });
  await page.goto(`/compliance-watch/changes/${missingEventId}/notification-preview`);
  await expect(page.getByText("找不到这份通知草稿", { exact: true })).toBeVisible();
  await expect(page.getByText(/返回法规变化详情，从当前内容重新准备/)).toBeVisible();

  const restrictedEventId = `cwevent_${"9".repeat(20)}`;
  await page.route(`**/api/v1/changes/${restrictedEventId}/notification-preview`, async (route) => {
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        notification_id: `cwnotify_${"9".repeat(20)}`,
        event_id: restrictedEventId,
        status: "approved",
        event_review_status: "valid_update",
        simulation: false,
        markdown: "# Reviewed local notification",
        reviews: [],
        outboxes: [],
        outbox_targets: [{
          target_id: "local_preview",
          label: "本地预览",
          channel: "local_markdown",
          enabled: true,
        }],
        outbox_config: {
          config_valid: false,
          delivery_enabled: false,
        },
        dispatch_available: false,
      }),
    });
  });
  await page.goto(`/compliance-watch/changes/${restrictedEventId}/notification-preview`);
  await expect(page.getByText("固定接收对象配置需要核对", { exact: true })).toBeVisible();
  await expect(page.getByText(/页面不会改用临时目标/)).toBeVisible();
  await expect(page.getByRole("button", { name: "保存本地接收目标" })).toHaveCount(0);
});

test("lazy route loading keeps the shell visible and reports module progress", async ({ page }) => {
  let releaseModule!: () => void;
  const moduleGate = new Promise<void>((resolve) => {
    releaseModule = resolve;
  });
  await page.route("**/src/features/knowledge/pages.tsx*", async (route) => {
    await moduleGate;
    await route.continue();
  });

  const navigation = page.goto("/compliance-watch/knowledge");
  try {
    await expect(page.locator(".brand strong", { hasText: "认证工作台" })).toBeVisible();
    await expect(page.getByRole("status")).toContainText("正在加载产品模块…");
  } finally {
    releaseModule();
  }
  const response = await navigation;
  expect(response?.ok()).toBeTruthy();
  await expect(page.getByRole("heading", { level: 1, name: "先看已有 Checklist，再找过去怎么做" })).toBeVisible();
});

test("knowledge search returns minimal real evidence and live provider health", async ({ page }) => {
  const searchResponse = page.waitForResponse((response) =>
    response.url().includes("/api/v1/knowledge/search?q=EMC"),
  );
  await openProductRoute(page, "/compliance-watch/knowledge?q=EMC");
  const response = await searchResponse;
  expect(response.ok()).toBeTruthy();
  const payload = (await response.json()) as {
    total?: number;
    items?: Array<{ excerpt?: string; read_only?: boolean }>;
    providers?: Array<{ provider_id?: string; status?: string }>;
  };
  expect(payload.total).toBeGreaterThan(0);
  expect(payload.items?.[0]?.read_only).toBe(true);
  expect(payload.items?.[0]?.excerpt?.length).toBeLessThanOrEqual(360);
  expect(payload.providers?.some((item) => item.provider_id === "work_management")).toBe(true);
  await expect(page.getByText("先复用经验，再确认当前结论")).toBeVisible();
  await expect(page.getByText("浏览不会修改原始资料")).toBeVisible();
  await expect(page.getByRole("link", { name: /打开原始来源/ }).first()).toBeVisible();
});

test("experience search keeps system work records out of business results", async ({ page }) => {
  const searchResponse = page.waitForResponse((response) => {
    const url = new URL(response.url());
    return url.pathname === "/api/v1/knowledge/search" && url.searchParams.get("q") === "EMC 测试";
  });
  await openProductRoute(page, "/compliance-watch/knowledge?q=EMC%20%E6%B5%8B%E8%AF%95");
  const response = await searchResponse;
  expect(response.ok()).toBeTruthy();
  const payload = (await response.json()) as {
    total: number;
    items: Array<{ title: string }>;
    system_work_records: Array<{ title: string }>;
    system_work_record_total: number;
  };
  expect(payload.total).toBeGreaterThan(0);
  expect(payload.items.every((item) => !item.title.startsWith("Codex 对话 ·"))).toBe(true);
  expect(payload.system_work_record_total).toBeGreaterThan(0);
  expect(payload.system_work_records.every((item) => item.title.startsWith("Codex 对话 ·"))).toBe(true);
  await expect(page.getByText(`找到 ${payload.total} 份可继续核对的业务资料`, { exact: true })).toBeVisible();
  await expect(page.getByText(`系统工作记录（${payload.system_work_record_total}）`, { exact: true })).toBeVisible();
  await expect(page.locator(".knowledge-system-results")).not.toHaveAttribute("open", "");
  await expect(page.locator(".knowledge-system-results .knowledge-result:visible")).toHaveCount(0);
  await page.locator(".knowledge-system-results > summary").click();
  await expect(page.locator(".knowledge-system-results .knowledge-result:visible")).toHaveCount(
    payload.system_work_record_total,
  );
  await expect(page.getByText("自动沉淀的 Codex 工作过程保留供追溯，不计入上方业务资料数量。", { exact: true })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.locator(".knowledge-system-results > summary")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0);
});

test("experience category entries search either business topic without becoming fuzzy", async ({ page }) => {
  test.setTimeout(60_000);
  await openProductRoute(page, "/compliance-watch/knowledge");
  const testResponse = page.waitForResponse((response) => {
    const url = new URL(response.url());
    return url.pathname === "/api/v1/knowledge/search"
      && url.searchParams.get("q") === "EMC测试 安规测试 漏电流整改"
      && url.searchParams.get("match") === "any";
  });
  await page.getByRole("button", { name: /测试与整改/ }).click();
  const testPayload = (await (await testResponse).json()) as {
    total: number;
    match_mode: string;
    items: Array<{
      title: string;
      source_system: string;
      source_type: string;
      source_url: string | null;
    }>;
  };
  const testOriginalCount = testPayload.items.filter((item) =>
    (item.title.includes("EMC测试") || item.title.includes("安规测试") || item.title.includes("漏电流整改"))
      && !["meeting", "meeting_summary", "meeting_verbatim"].includes(item.source_type)
      && !/^(?:智能纪要|文字记录)\s*[：:]/.test(item.title)
      && Boolean(item.source_url)
      && (item.source_system !== "knowledge_hub" || item.source_type !== "obsidian" || item.title.endsWith(" - 原文"))
  ).length;
  expect(testPayload.match_mode).toBe("any");
  expect(testOriginalCount).toBeGreaterThan(0);
  await expect(page.getByText(
    `${testOriginalCount} 份可直接打开的测试或整改原件，另有 ${testPayload.total - testOriginalCount} 条相关经验提及`,
    { exact: true },
  )).toBeVisible();
  await expect(page.getByText(`可直接打开的测试方案或整改资料（${testOriginalCount}）`, { exact: true })).toBeVisible();
  await expect(page.locator(".knowledge-related-results")).not.toHaveAttribute("open", "");

  await openProductRoute(page, "/compliance-watch/knowledge");
  const reportResponse = page.waitForResponse((response) => {
    const url = new URL(response.url());
    return url.pathname === "/api/v1/knowledge/search"
      && url.searchParams.get("q") === "认证报告 认证证书"
      && url.searchParams.get("match") === "any";
  });
  await page.getByRole("button", { name: /报告与证书/ }).click();
  const reportPayload = (await (await reportResponse).json()) as {
    total: number;
    match_mode: string;
    items: Array<{ title: string }>;
  };
  expect(reportPayload.match_mode).toBe("any");
  expect(reportPayload.total).toBeGreaterThan(0);
  const reportOriginalCount = reportPayload.items.filter((item) =>
    item.title.includes("认证报告") || item.title.includes("认证证书")
  ).length;
  expect(reportOriginalCount).toBe(0);
  await expect(page.getByText(
    `${reportOriginalCount} 份标题明确的认证报告或证书原件，另有 ${reportPayload.total - reportOriginalCount} 条相关经验提及`,
    { exact: true },
  )).toBeVisible();
  await expect(page.getByText("尚未找到标题明确的认证报告或证书原件", { exact: true })).toBeVisible();
  await expect(page.getByText("一般测试报告不能替代认证报告或证书。", { exact: true })).toBeVisible();
  await expect(page.locator(".knowledge-related-results")).not.toHaveAttribute("open", "");
  await expect(page.locator(".knowledge-related-results .knowledge-result:visible")).toHaveCount(0);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0);

  const factoryResponse = page.waitForResponse((response) => {
    const url = new URL(response.url());
    return url.pathname === "/api/v1/knowledge/search"
      && url.searchParams.get("q") === "审厂 量产一致性"
      && url.searchParams.get("match") === "any";
  });
  await openProductRoute(page, "/compliance-watch/knowledge?q=%E5%AE%A1%E5%8E%82%20%E9%87%8F%E4%BA%A7%E4%B8%80%E8%87%B4%E6%80%A7&match=any");
  const factoryPayload = (await (await factoryResponse).json()) as {
    total: number;
    match_mode: string;
    items: Array<{ title: string; source_type: string }>;
  };
  expect(factoryPayload.match_mode).toBe("any");
  expect(factoryPayload.total).toBeGreaterThan(0);
  const factoryOriginalCount = factoryPayload.items.filter((item) =>
    (item.title.includes("审厂") || item.title.includes("量产一致性"))
      && !["meeting", "meeting_summary", "meeting_verbatim"].includes(item.source_type)
      && !/^(?:智能纪要|文字记录)\s*[：:]/.test(item.title)
  ).length;
  expect(factoryOriginalCount).toBeGreaterThan(0);
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByText(
    `${factoryOriginalCount} 份标题明确的审厂或量产一致性原件，另有 ${factoryPayload.total - factoryOriginalCount} 条相关经验提及`,
    { exact: true },
  )).toBeVisible();
  await expect(page.getByText(`可直接打开的审厂或量产一致性资料（${factoryOriginalCount}）`, { exact: true })).toBeVisible();
  await expect(page.locator(".knowledge-related-results")).not.toHaveAttribute("open", "");
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0);
});

test("report and certificate originals never promote meeting-title mentions", async ({ page }) => {
  await page.route("**/api/v1/knowledge/search?*", async (route) => {
    const url = new URL(route.request().url());
    if (url.searchParams.get("q") !== "认证报告 认证证书") {
      await route.fallback();
      return;
    }
    const item = (suffix: string, sourceType: string, title: string, sourceUrl: string | null = null) => ({
      result_id: `cwsearch_${suffix.repeat(20)}`,
      source_ref: `cwsearch_${suffix.repeat(20)}`,
      source_system: "work_management",
      source_type: sourceType,
      title,
      heading: "",
      excerpt: "认证报告需要回到原始资料核对。",
      source_url: sourceUrl,
      modified_at: "2026-07-17T09:00:00+08:00",
      evidence_status: "candidate",
      read_only: true,
    });
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        query: "认证报告 认证证书",
        match_mode: "any",
        items: [
          item("a", "docx", "3.0 EMC 认证报告", "https://example.com/certification-report"),
          item("b", "meeting_summary", "认证报告评审会议"),
        ],
        system_work_records: [],
        total: 2,
        system_work_record_total: 0,
        limit: 20,
        providers: [],
        coverage_status: "available",
        generated_at: "2026-07-17T09:00:00+08:00",
        boundary_notice: "只读线索",
      }),
    });
  });

  await openProductRoute(
    page,
    "/compliance-watch/knowledge?q=%E8%AE%A4%E8%AF%81%E6%8A%A5%E5%91%8A%20%E8%AE%A4%E8%AF%81%E8%AF%81%E4%B9%A6&match=any",
  );

  await expect(page.getByText("1 份标题明确的认证报告或证书原件，另有 1 条相关经验提及", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "3.0 EMC 认证报告" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "认证报告评审会议" })).not.toBeVisible();
  await page.locator(".knowledge-related-results > summary").click();
  await expect(page.getByRole("heading", { level: 2, name: "认证报告评审会议" })).toBeVisible();
});

test("Checklist and experience entry shows real Checklist assets without a search step", async ({ page }) => {
  const searchResponse = page.waitForResponse((response) =>
    response.url().includes("/api/v1/knowledge/search?q=Checklist"),
  );
  await openProductRoute(page, "/compliance-watch/knowledge");
  const response = await searchResponse;
  expect(response.ok()).toBeTruthy();
  const payload = (await response.json()) as { total?: number; items?: Array<{ title?: string }> };
  expect(payload.total).toBeGreaterThanOrEqual(3);
  const originalCount = payload.items?.filter((item) => item.title?.toLocaleLowerCase().includes("checklist")).length ?? 0;
  const mentionCount = (payload.items?.length ?? 0) - originalCount;
  await expect(page.getByText("当前已有 Checklist", { exact: true })).toBeVisible();
  await expect(page.getByText(`${originalCount} 份 Checklist 原件，另有 ${mentionCount} 条相关经验提及`, { exact: true })).toBeVisible();
  await expect(page.getByText(`可直接打开的 Checklist（${originalCount}）`, { exact: true })).toBeVisible();
  await expect(page.locator(".knowledge-related-results")).not.toHaveAttribute("open", "");
  await expect(page.locator(".knowledge-result:visible")).toHaveCount(originalCount);
  await expect(page.getByRole("heading", { level: 2, name: "04.Checklist - 原文" })).toBeVisible();
});

test("Checklist originals can be browsed and filtered without exposing attachment links", async ({ page }) => {
  const metadataId = `cwcheckasset_${"0".repeat(20)}`;
  const dvtId = `cwcheckasset_${"1".repeat(20)}`;
  const draftId = `cwcheckdraft_${"4".repeat(20)}`;
  const draftVersionId = `cwcheckdraftv_${"7".repeat(20)}`;
  const templateId = `cwchecktpl_${"8".repeat(20)}`;
  const templateVersionId = `cwchecktplv_${"9".repeat(20)}`;
  const reviewId = `cwcheckreview_${"a".repeat(20)}`;
  const retrospectiveSuggestionId = `cwcheckretro_${"b".repeat(20)}`;
  const retrospectiveReviewId = `cwcheckretrorev_${"c".repeat(20)}`;
  const revisionDraftId = `cwcheckdraft_${"d".repeat(20)}`;
  const revisionDraftVersionId = `cwcheckdraftv_${"e".repeat(20)}`;
  const missingAssetId = `cwcheckasset_${"5".repeat(20)}`;
  const missingDraftId = `cwcheckdraft_${"6".repeat(20)}`;
  const sourceContentFingerprint = "a".repeat(64);
  const draftContentHash = "b".repeat(64);
  const asset = (
    assetId: string,
    title: string,
    stage: string,
    availability: "ready" | "metadata_only",
    expectedItemCount: number | null,
  ) => ({
    asset_id: assetId,
    title,
    stage,
    asset_type: "historical_original",
    availability,
    availability_reason: availability === "ready"
      ? "当前 7 列字段已核对，可只读浏览历史原件。"
      : "已找到原始资料入口，但当前没有可安全逐项读取的字段。",
    row_browsing_available: availability === "ready",
    expected_item_count: expectedItemCount,
    field_names: availability === "ready" ? ["域", "模块", "负责人", "准备项", "3.0完成情况明细", "完成状态", "附件或链接"] : [],
    source_url: "https://example.feishu.cn/wiki/checklist-source",
    source_checked_at: "2026-07-17T10:00:00+08:00",
    source_modified_at: "2026-07-16",
    relationship_note: availability === "ready"
      ? "与其他试产阶段原件共享 42 项历史骨架；并列展示不代表模板继承关系已确认。"
      : "当前只确认原始资料入口；尚未形成可逐项浏览的字段。",
    template_status: "not_promoted",
  });
  const items = [
    asset(metadataId, "04.Checklist", "通用 Checklist", "metadata_only", null),
    asset(dvtId, "3.0 DVT 试产 Checklist", "DVT", "ready", 42),
    asset(`cwcheckasset_${"2".repeat(20)}`, "3.0 DVT2 试产 Checklist", "DVT2", "ready", 42),
    asset(`cwcheckasset_${"3".repeat(20)}`, "3.0 EVT-2 试产 Checklist", "EVT-2", "ready", 42),
  ];
  const rows = Array.from({ length: 42 }, (_, index) => ({
    item_id: `cwcheckitem_${String(index + 1).padStart(20, "0")}`,
    position: index + 1,
    domain: index < 21 ? "整机" : "模块",
    module: index < 14 ? "结构" : index < 28 ? "电气" : "软件",
    owner: index % 2 ? "责任人乙" : "责任人甲",
    preparation_item: `检查项 ${index + 1}`,
    completion_detail: index < 23 ? "已核对历史记录" : "",
    completion_status: index < 23 ? "已完成" : index < 32 ? "进行中" : "",
    attachment_or_link: index % 3 === 0 ? "请回原始资料查看" : "",
  }));
  let detailFailure = false;
  let draftSaveFailure = true;
  let reviewSaveFailure = true;
  let submittedDraft: Record<string, any> | null = null;
  let submittedReview: Record<string, any> | null = null;
  let submittedRetrospectiveReview: Record<string, any> | null = null;
  let submittedRevisionDraft: Record<string, any> | null = null;
  let draftDetail: Record<string, any> | null = null;
  let revisionDraftDetail: Record<string, any> | null = null;
  let retrospectiveReviewed = false;

  await page.route("**/api/v1/checklist-assets**", async (route) => {
    const pathname = new URL(route.request().url()).pathname;
    if (pathname.endsWith(`/${dvtId}/template-drafts`)) {
      if (draftSaveFailure) {
        draftSaveFailure = false;
        await route.fulfill({ status: 409, json: { detail: "checklist_sheet_schema_changed" } });
        return;
      }
      submittedDraft = route.request().postDataJSON() as Record<string, any>;
      const selected = new Set(submittedDraft.selected_item_ids as string[]);
      draftDetail = {
        draft: {
          draft_id: draftId,
          source_asset_id: dvtId,
          source_asset_title: items[1].title,
          draft_kind: "source_selection",
          revision_of_template_id: null,
          base_template_version_id: null,
          base_template_version_no: null,
          base_template_content_hash: null,
          applied_suggestion_count: 0,
          title: submittedDraft.title,
          purpose: submittedDraft.purpose,
          intended_stage: submittedDraft.intended_stage,
          scope_note: submittedDraft.scope_note,
          maintainer_role: submittedDraft.maintainer_role,
          item_count: selected.size,
          status: "draft",
          created_by: submittedDraft.actor,
          current_version: 1,
          review_status: "unreviewed",
          published_template_id: null,
          created_at: "2026-07-17T11:00:00+08:00",
          updated_at: "2026-07-17T11:00:00+08:00",
        },
        items: rows.filter((row) => selected.has(row.item_id)).map((row) => ({
          source_item_id: row.item_id,
          source_position: row.position,
          domain: row.domain,
          module: row.module,
          check_item: row.preparation_item,
        })),
        applied_suggestion_ids: [],
        review_state: {
          draft_version_id: draftVersionId,
          draft_version_no: 1,
          draft_content_hash: draftContentHash,
        },
        review: null,
        publication: null,
        boundary: {
          local_private_draft: true,
          source_original_modified: false,
          historical_owner_copied: false,
          historical_execution_state_copied: false,
          attachment_copied: false,
          review_recorded: false,
          published: false,
          approved: false,
          template_version_fixed: false,
          retrospective_revision: false,
          automatic_template_change: false,
          existing_project_copies_unchanged: true,
          project_copy_created: false,
          execution_enabled: false,
          upstream_write: false,
          external_write: false,
        },
      };
      await route.fulfill({ json: draftDetail });
      return;
    }
    if (pathname.endsWith(`/${dvtId}`)) {
      if (detailFailure) {
        await route.fulfill({ status: 503, json: { detail: "controlled read failure" } });
        return;
      }
      await route.fulfill({
        json: {
          asset: items[1],
          rows,
          summary: {
            total_items: 42,
            expected_item_count: 42,
            item_count_matches_expected: true,
            filled_status_count: 32,
            blank_status_count: 10,
            domains: ["整机", "模块"],
            modules: ["结构", "电气", "软件"],
            status_values: ["已完成", "进行中"],
            warnings: [],
          },
          receipt: {
            status: "success",
            row_count: 42,
            field_count: 7,
            hidden_value_count: 14,
            truncated_value_count: 0,
            read_at: "2026-07-17T10:30:00+08:00",
            has_more: false,
            content_fingerprint: sourceContentFingerprint,
          },
          boundary: {
            fixed_allowlist_only: true,
            live_read_only: true,
            max_rows: 100,
            historical_original: true,
            automatic_template_promotion: false,
            project_execution_enabled: false,
            source_tokens_exposed: false,
            raw_cells_exposed: false,
            upstream_write: false,
            external_write: false,
            business_values_persisted: false,
          },
        },
      });
      return;
    }
    if (pathname.endsWith(`/${metadataId}`)) {
      await route.fulfill({
        json: {
          asset: items[0],
          rows: [],
          summary: {
            total_items: 0,
            expected_item_count: null,
            item_count_matches_expected: false,
            filled_status_count: 0,
            blank_status_count: 0,
            domains: [],
            modules: [],
            status_values: [],
            warnings: ["row_browsing_unavailable"],
          },
          receipt: {
            status: "not_read",
            row_count: 0,
            field_count: 0,
            hidden_value_count: 0,
            truncated_value_count: 0,
            read_at: "2026-07-17T10:30:00+08:00",
            has_more: false,
            content_fingerprint: null,
          },
          boundary: {
            fixed_allowlist_only: true,
            live_read_only: true,
            max_rows: 100,
            historical_original: true,
            automatic_template_promotion: false,
            project_execution_enabled: false,
            source_tokens_exposed: false,
            raw_cells_exposed: false,
            upstream_write: false,
            external_write: false,
            business_values_persisted: false,
          },
        },
      });
      return;
    }
    if (pathname.endsWith(`/${missingAssetId}`)) {
      await route.fulfill({ status: 404, json: { detail: "checklist_asset_not_found" } });
      return;
    }
    await route.fulfill({
      json: {
        items,
        total: 4,
        summary: { row_browsable: 3, metadata_only: 1, needs_review: 0, unavailable: 0 },
        generated_at: "2026-07-17T10:00:00+08:00",
        boundary: {
          fixed_allowlist_only: true,
          live_rows_included: false,
          historical_originals_only: true,
          automatic_template_promotion: false,
          project_execution_enabled: false,
          upstream_write: false,
          external_write: false,
          business_values_persisted: false,
        },
      },
    });
  });
  await page.route(`**/api/v1/checklist-template-drafts/${draftId}`, async (route) => {
    if (!draftDetail) {
      await route.fulfill({ status: 404, json: { detail: "draft not created" } });
      return;
    }
    await route.fulfill({ json: draftDetail });
  });
  await page.route(`**/api/v1/checklist-template-drafts/${draftId}/review`, async (route) => {
    if (!draftDetail) {
      await route.fulfill({ status: 404, json: { detail: "draft not created" } });
      return;
    }
    if (reviewSaveFailure) {
      reviewSaveFailure = false;
      await route.fulfill({ status: 409, json: { detail: "checklist_source_content_changed" } });
      return;
    }
    submittedReview = route.request().postDataJSON() as Record<string, any>;
    const publication = {
      template_id: templateId,
      template_version_id: templateVersionId,
      version_no: 1,
      origin_draft_id: draftId,
      review_id: reviewId,
      source_asset_id: dvtId,
      source_asset_title: items[1].title,
      title: draftDetail.draft.title,
      purpose: draftDetail.draft.purpose,
      intended_stage: draftDetail.draft.intended_stage,
      scope_note: draftDetail.draft.scope_note,
      maintainer_role: draftDetail.draft.maintainer_role,
      item_count: draftDetail.draft.item_count,
      content_hash: draftContentHash,
      status: "published",
      published_by: submittedReview.reviewer,
      publisher_role: submittedReview.reviewer_role,
      publication_reason: submittedReview.reason,
      published_at: "2026-07-17T11:30:00+08:00",
    };
    const review = {
      review_id: reviewId,
      draft_id: draftId,
      draft_version_id: draftVersionId,
      draft_version_no: 1,
      decision: "approved",
      reviewer: submittedReview.reviewer,
      reviewer_role: submittedReview.reviewer_role,
      reason: submittedReview.reason,
      published_template_id: templateId,
      created_at: "2026-07-17T11:30:00+08:00",
    };
    draftDetail = {
      ...draftDetail,
      draft: {
        ...draftDetail.draft,
        review_status: "approved",
        published_template_id: templateId,
      },
      review,
      publication,
      boundary: {
        ...draftDetail.boundary,
        review_recorded: true,
        published: true,
        approved: true,
        template_version_fixed: true,
      },
    };
    await route.fulfill({ json: draftDetail });
  });
  await page.route(`**/api/v1/checklist-template-drafts/${missingDraftId}`, async (route) => {
    await route.fulfill({ status: 404, json: { detail: "checklist_template_draft_not_found" } });
  });
  await page.route(`**/api/v1/checklist-template-versions/${templateVersionId}`, async (route) => {
    if (!draftDetail?.publication || !draftDetail.review) {
      await route.fulfill({ status: 404, json: { detail: "checklist_template_version_not_found" } });
      return;
    }
    await route.fulfill({
      json: {
        template: draftDetail.publication,
        items: draftDetail.items,
        review: draftDetail.review,
        boundary: {
          local_private_template: true,
          published_version_fixed: true,
          source_original_modified: false,
          project_copy_created: false,
          execution_enabled: false,
          technical_signoff_completed: false,
          gate_approved: false,
          upstream_write: false,
          external_write: false,
        },
      },
    });
  });
  await page.route(`**/api/v1/checklist-template-drafts/${revisionDraftId}`, async (route) => {
    if (!revisionDraftDetail) {
      await route.fulfill({ status: 404, json: { detail: "checklist_template_draft_not_found" } });
      return;
    }
    await route.fulfill({ json: revisionDraftDetail });
  });
  await page.route(`**/api/v1/checklist-retrospective-suggestions/${retrospectiveSuggestionId}/review`, async (route) => {
    submittedRetrospectiveReview = route.request().postDataJSON() as Record<string, any>;
    retrospectiveReviewed = true;
    await route.fulfill({
      json: {
        suggestion_id: retrospectiveSuggestionId,
        project_id: `cwproject_${"1".repeat(20)}`,
        project_checklist_id: `cwprojcheck_${"2".repeat(20)}`,
        execution_id: `cwcheckexec_${"3".repeat(20)}`,
        execution_version_id: `cwcheckexecv_${"4".repeat(20)}`,
        execution_version_no: 2,
        template_id: templateId,
        template_version_id: templateVersionId,
        template_version_no: 1,
        original_source_item_id: rows[0].item_id,
        original_source_position: 1,
        original_domain: rows[0].domain,
        original_module: rows[0].module,
        original_check_item: rows[0].preparation_item,
        suggestion_type: "update_item",
        proposed_domain: rows[0].domain,
        proposed_module: rows[0].module,
        proposed_check_item: "检查送测样机并保留最差工况记录",
        proposal_note: "项目执行发现原检查项没有明确要求保留最差工况记录。",
        evidence_refs: [{
          source_kind: "https",
          source_ref: "",
          source_url: "https://example.com/checklist-retrospective/evidence",
          source_version: "",
          label: "项目复盘证据",
          evidence_status: "confirmed",
          note: "已核对项目执行版本。",
        }],
        content_hash: "c".repeat(64),
        created_by: "project_coordinator",
        reason: "记录项目经验回流建议",
        created_at: "2026-07-17T12:00:00+08:00",
        review_status: "approved",
        review: {
          review_id: retrospectiveReviewId,
          decision: "approved",
          reviewer: submittedRetrospectiveReview.reviewer,
          reviewer_role: submittedRetrospectiveReview.reviewer_role,
          reason: submittedRetrospectiveReview.reason,
          created_at: "2026-07-17T12:10:00+08:00",
        },
        consumed_draft_id: null,
        boundary: {
          execution_snapshot_immutable: true,
          confirmed_https_evidence_required: true,
          automatic_template_change: false,
          automatic_project_copy_update: false,
          technical_signoff_completed: false,
          gate_approved: false,
          upstream_write: false,
          external_write: false,
        },
      },
    });
  });
  await page.route("**/api/v1/checklist-templates**", async (route) => {
    if (route.request().url().includes("/revision-drafts")) {
      submittedRevisionDraft = route.request().postDataJSON() as Record<string, any>;
      revisionDraftDetail = {
        draft: {
          draft_id: revisionDraftId,
          source_asset_id: dvtId,
          source_asset_title: items[1].title,
          draft_kind: "retrospective_revision",
          revision_of_template_id: templateId,
          base_template_version_id: templateVersionId,
          base_template_version_no: 1,
          base_template_content_hash: draftContentHash,
          applied_suggestion_count: 1,
          title: draftDetail?.draft.title,
          purpose: draftDetail?.draft.purpose,
          intended_stage: draftDetail?.draft.intended_stage,
          scope_note: draftDetail?.draft.scope_note,
          maintainer_role: draftDetail?.draft.maintainer_role,
          item_count: 2,
          status: "draft",
          created_by: submittedRevisionDraft.actor,
          current_version: 1,
          review_status: "unreviewed",
          published_template_id: null,
          created_at: "2026-07-17T12:20:00+08:00",
          updated_at: "2026-07-17T12:20:00+08:00",
        },
        items: [
          {
            source_item_id: rows[0].item_id,
            source_position: 1,
            domain: rows[0].domain,
            module: rows[0].module,
            check_item: "检查送测样机并保留最差工况记录",
            origin_kind: "retrospective_update",
            origin_suggestion_id: retrospectiveSuggestionId,
          },
          {
            source_item_id: rows[1].item_id,
            source_position: 2,
            domain: rows[1].domain,
            module: rows[1].module,
            check_item: rows[1].preparation_item,
          },
        ],
        applied_suggestion_ids: [retrospectiveSuggestionId],
        review_state: {
          draft_version_id: revisionDraftVersionId,
          draft_version_no: 1,
          draft_content_hash: "d".repeat(64),
        },
        review: null,
        publication: null,
        boundary: {
          local_private_draft: true,
          source_original_modified: false,
          historical_owner_copied: false,
          historical_execution_state_copied: false,
          attachment_copied: false,
          review_recorded: false,
          published: false,
          approved: false,
          template_version_fixed: false,
          retrospective_revision: true,
          automatic_template_change: false,
          existing_project_copies_unchanged: true,
          project_copy_created: false,
          execution_enabled: false,
          upstream_write: false,
          external_write: false,
        },
      };
      await route.fulfill({ json: revisionDraftDetail });
      return;
    }
    if (route.request().url().includes("/retrospective-suggestions")) {
      const suggestion = {
        suggestion_id: retrospectiveSuggestionId,
        project_id: `cwproject_${"1".repeat(20)}`,
        project_checklist_id: `cwprojcheck_${"2".repeat(20)}`,
        execution_id: `cwcheckexec_${"3".repeat(20)}`,
        execution_version_id: `cwcheckexecv_${"4".repeat(20)}`,
        execution_version_no: 2,
        template_id: templateId,
        template_version_id: templateVersionId,
        template_version_no: 1,
        original_source_item_id: rows[0].item_id,
        original_source_position: 1,
        original_domain: rows[0].domain,
        original_module: rows[0].module,
        original_check_item: rows[0].preparation_item,
        suggestion_type: "update_item",
        proposed_domain: rows[0].domain,
        proposed_module: rows[0].module,
        proposed_check_item: "检查送测样机并保留最差工况记录",
        proposal_note: "项目执行发现原检查项没有明确要求保留最差工况记录。",
        evidence_refs: [{
          source_kind: "https",
          source_ref: "",
          source_url: "https://example.com/checklist-retrospective/evidence",
          source_version: "",
          label: "项目复盘证据",
          evidence_status: "confirmed",
          note: "已核对项目执行版本。",
        }],
        content_hash: "c".repeat(64),
        created_by: "project_coordinator",
        reason: "记录项目经验回流建议",
        created_at: "2026-07-17T12:00:00+08:00",
        review_status: retrospectiveReviewed ? "approved" : "unreviewed",
        review: retrospectiveReviewed ? {
          review_id: retrospectiveReviewId,
          decision: "approved",
          reviewer: submittedRetrospectiveReview?.reviewer,
          reviewer_role: submittedRetrospectiveReview?.reviewer_role,
          reason: submittedRetrospectiveReview?.reason,
          created_at: "2026-07-17T12:10:00+08:00",
        } : null,
        consumed_draft_id: revisionDraftDetail ? revisionDraftId : null,
        boundary: {
          execution_snapshot_immutable: true,
          confirmed_https_evidence_required: true,
          automatic_template_change: false,
          automatic_project_copy_update: false,
          technical_signoff_completed: false,
          gate_approved: false,
          upstream_write: false,
          external_write: false,
        },
      };
      await route.fulfill({
        json: {
          items: [suggestion],
          total: 1,
          limit: 100,
          offset: 0,
          current_template_version_id: templateVersionId,
          current_template_version_no: 1,
          summary: {
            unreviewed: retrospectiveReviewed ? 0 : 1,
            approved: retrospectiveReviewed ? 1 : 0,
            changes_requested: 0,
            available_for_revision: retrospectiveReviewed && !revisionDraftDetail ? 1 : 0,
          },
          boundary: {
            manual_review_required: true,
            approved_suggestion_is_not_template_change: true,
            revision_draft_required: true,
            published_version_required: true,
            existing_project_copies_immutable: true,
            upstream_write: false,
            external_write: false,
          },
        },
      });
      return;
    }
    await route.fulfill({
      json: {
        items: draftDetail?.publication ? [draftDetail.publication] : [],
        total: draftDetail?.publication ? 1 : 0,
        limit: 50,
        offset: 0,
        boundary: {
          local_private_template: true,
          published_version_fixed: true,
          source_original_modified: false,
          project_copy_created: false,
          execution_enabled: false,
          technical_signoff_completed: false,
          gate_approved: false,
          upstream_write: false,
          external_write: false,
        },
      },
    });
  });

  await openProductRoute(page, "/compliance-watch/checklists");
  await expect(page.getByRole("heading", { level: 1, name: "直接浏览已有 Checklist" })).toBeVisible();
  await expect(page.locator(".checklist-asset-card")).toHaveCount(4);
  await expect(page.locator(".checklist-asset-card", { hasText: "04.Checklist" })).toContainText("只有原始入口");
  await page.locator(".checklist-asset-card", { hasText: "3.0 DVT 试产 Checklist" }).getByRole("link", { name: "浏览检查项" }).click();

  await expect(page).toHaveURL(new RegExp(`/compliance-watch/checklists/${dvtId}$`));
  await expect(page.getByRole("heading", { level: 1, name: "3.0 DVT 试产 Checklist" })).toBeVisible();
  await expect(page.getByText("本次读取42 项")).toBeVisible();
  await expect(page.locator(".checklist-table tbody tr")).toHaveCount(42);
  await page.getByLabel("完成状态").selectOption("进行中");
  await expect(page.getByRole("heading", { level: 2, name: "检查项（9 / 42）" })).toBeVisible();
  await expect(page.locator(".checklist-table tbody tr")).toHaveCount(9);
  await page.getByRole("button", { name: "清除筛选" }).click();
  await page.getByLabel("搜索检查项").fill("检查项 24");
  await expect(page.getByRole("heading", { level: 2, name: "检查项（1 / 42）" })).toBeVisible();
  await expect(page.getByText("检查项 24", { exact: true })).toBeVisible();
  await expect(page.locator("main")).not.toContainText("internalToken");

  await page.getByRole("button", { name: "清除筛选" }).click();
  await page.getByRole("button", { name: "整理模板草稿" }).click();
  await page.getByLabel("选择检查项 1", { exact: true }).check();
  await page.getByLabel("选择检查项 2", { exact: true }).check();
  await page.getByLabel("模板草稿名称 *").fill("DVT 送测准备模板草稿");
  await page.getByLabel("用途 *").fill("用于人工核对 DVT 阶段送测前的最小准备范围。");
  await page.getByLabel("适用范围与限制 *").fill("只适用于人工重新核对后的送测准备，不代表测试或放行完成。");
  await page.getByLabel("模板维护角色 *").fill("认证运营与专业责任人");
  await page.getByLabel("本机记录人 *").fill("local_operator");
  await page.getByLabel("本次整理原因 *").fill("整理两条已逐项核对的历史原件内容");
  const saveDraft = page.getByRole("button", { name: "保存模板草稿" });
  await expect(saveDraft).toBeDisabled();
  await page.getByLabel("我已逐项核对当前原件与所选检查项。").check();
  await page.getByLabel(/我确认本次只保存本机模板草稿/).check();
  await expect(saveDraft).toBeEnabled();
  await saveDraft.click();

  await expect(page.getByRole("alert")).toContainText("原件可能已变化或暂时无法读取");
  await expect(page.getByRole("alert")).not.toContainText("checklist_sheet_schema_changed");
  await saveDraft.click();

  await expect(page).toHaveURL(new RegExp(`/compliance-watch/checklist-templates/${draftId}$`));
  await expect(page.getByRole("heading", { level: 1, name: "DVT 送测准备模板草稿" })).toBeVisible();
  await expect(page.locator(".checklist-template-item-list article")).toHaveCount(2);
  await expect(page.getByText("这份草稿尚未审核", { exact: true })).toBeVisible();
  await expect(page.locator("main")).not.toContainText("责任人甲");
  await expect(page.locator("main")).not.toContainText("已完成");
  expect(submittedDraft).toMatchObject({
    source_content_fingerprint: sourceContentFingerprint,
    selected_item_ids: [rows[0].item_id, rows[1].item_id],
    confirm_selected_items_reviewed: true,
    acknowledge_draft_only: true,
  });
  expect(JSON.stringify(submittedDraft)).not.toContain("责任人甲");
  expect(JSON.stringify(submittedDraft)).not.toContain("completion_status");
  expect(JSON.stringify(submittedDraft)).not.toContain("attachment_or_link");

  await page.getByLabel("责任角色 *").fill("认证模板责任人");
  await page.getByLabel("本机审核人标签 *").fill("local_reviewer");
  await page.getByLabel("审核理由 *").fill("已逐项核对用途、适用范围和两条检查项，可以发布固定 v1。");
  const publishTemplate = page.getByRole("button", { name: "批准并发布 v1" });
  await expect(publishTemplate).toBeDisabled();
  await page.getByLabel("本机审核人标签 *").press("Enter");
  expect(submittedReview).toBeNull();
  await page.getByLabel("我已回放并核对全部检查项、用途、适用阶段、范围限制。").check();
  await page.getByLabel(/我理解该决定不可覆盖/).check();
  await expect(publishTemplate).toBeEnabled();
  await publishTemplate.click();
  await expect(page.getByRole("alert")).toContainText("原件或草稿可能已变化");
  await expect(page.getByRole("alert")).not.toContainText("checklist_source_content_changed");
  await publishTemplate.click();
  await expect(page.getByText("这份草稿已审核并发布固定 v1", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "审核已批准" })).toBeVisible();
  expect(submittedReview).toMatchObject({
    draft_version_id: draftVersionId,
    draft_content_hash: draftContentHash,
    decision: "approved",
    reviewer: "local_reviewer",
    reviewer_role: "认证模板责任人",
    confirm_content_and_scope_reviewed: true,
    acknowledge_publication_boundary: true,
  });
  expect(JSON.stringify(submittedReview)).not.toContain("检查项 1");

  await page.getByRole("link", { name: "查看已发布 v1" }).click();
  await expect(page).toHaveURL(new RegExp(`/compliance-watch/checklist-templates/published/${templateVersionId}$`));
  await expect(page.getByText("这是固定的已发布 v1", { exact: true })).toBeVisible();
  await expect(page.locator(".checklist-template-item-list article")).toHaveCount(2);
  await expect(page.getByRole("heading", { level: 2, name: "发布审核记录" })).toBeVisible();
  await expect(page.locator("main")).not.toContainText("责任人甲");

  const retrospectiveLoop = page.locator(".checklist-retrospective-loop");
  await expect(retrospectiveLoop.getByRole("heading", { level: 2, name: "项目经验回流" })).toBeVisible();
  await retrospectiveLoop.getByRole("button", { name: "审核这条建议" }).click();
  await retrospectiveLoop.getByLabel("责任角色 *").fill("认证模板责任人");
  await retrospectiveLoop.getByLabel("本机审核人 *").fill("template_owner");
  await retrospectiveLoop.getByLabel("审核理由 *").fill("执行版本和 confirmed 证据支持这项模板措辞更新。");
  await retrospectiveLoop.getByRole("checkbox", { name: /我已核对原检查项、执行版本/ }).check();
  await retrospectiveLoop.getByRole("checkbox", { name: /我理解批准建议不会直接发布模板/ }).check();
  await retrospectiveLoop.getByRole("button", { name: "记录审核决定" }).click();
  await expect(retrospectiveLoop.getByText("已批准", { exact: true })).toBeVisible();
  expect(submittedRetrospectiveReview).toMatchObject({
    suggestion_content_hash: "c".repeat(64),
    decision: "approved",
    confirm_suggestion_and_evidence_reviewed: true,
    acknowledge_review_does_not_publish_template: true,
  });
  await retrospectiveLoop.getByLabel(/修改 · 检查送测样机并保留最差工况记录/).check();
  await retrospectiveLoop.getByLabel("本机维护人 *").fill("template_maintainer");
  await retrospectiveLoop.getByLabel("建立修订原因 *").fill("把已审核的项目经验纳入连续模板修订草稿");
  await retrospectiveLoop.getByRole("checkbox", { name: /我已逐条核对已批准建议/ }).check();
  await retrospectiveLoop.getByRole("checkbox", { name: /我理解修订草稿仍需审核发布/ }).check();
  await retrospectiveLoop.getByRole("button", { name: "建立修订草稿" }).click();
  await expect(page).toHaveURL(new RegExp(`/compliance-watch/checklist-templates/${revisionDraftId}$`));
  await expect(page.getByText("这份 v2 修订草稿尚未审核", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "批准并发布 v2" })).toBeDisabled();
  expect(submittedRevisionDraft).toMatchObject({
    base_template_version_id: templateVersionId,
    approved_suggestion_ids: [retrospectiveSuggestionId],
    confirm_approved_suggestions_and_result_reviewed: true,
    acknowledge_existing_project_copies_unchanged: true,
  });

  await page.setViewportSize({ width: 390, height: 844 });
  await expectNoHorizontalOverflow(page, `/compliance-watch/checklist-templates/${revisionDraftId}`);

  await openProductRoute(page, `/compliance-watch/checklists/${metadataId}`);
  await expect(page.getByText("这份原件暂时不能逐项浏览", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "回飞书查看原件" })).toBeVisible();

  detailFailure = true;
  await openProductRoute(page, `/compliance-watch/checklists/${dvtId}`);
  await expect(page.getByRole("alert")).toContainText("未能读取这份 Checklist");
  await expect(page.getByRole("button", { name: "重试" })).toBeVisible();

  await openProductRoute(page, `/compliance-watch/checklists/${missingAssetId}`);
  await expect(page.getByText("这份 Checklist 原件不存在", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "返回原件目录" })).toBeVisible();

  await openProductRoute(page, `/compliance-watch/checklist-templates/${missingDraftId}`);
  await expect(page.getByText("这份模板草稿不存在", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "返回模板列表" })).toBeVisible();
});

test("primary work page headers stay human-facing", async ({ page }) => {
  const routes = [
    "/compliance-watch/overview",
    "/compliance-watch/standards",
    "/compliance-watch/checklists",
    "/compliance-watch/checklist-templates",
    "/compliance-watch/knowledge",
    "/compliance-watch/projects",
    "/compliance-watch/changes",
    "/compliance-watch/digests/weekly",
  ];
  for (const route of routes) {
    await openProductRoute(page, route);
    const headerText = (await page.locator(".page-header").innerText()).toLocaleLowerCase();
    for (const term of humanFacingMachineTerms) {
      expect(headerText, `${route} exposed machine term ${term}`).not.toContain(term);
    }
  }
});

test("experience library separates Checklist originals from meeting mentions", async ({ page }) => {
  const searchResponse = page.waitForResponse((response) =>
    response.url().includes("/api/v1/knowledge/search?q=Checklist"),
  );
  await openProductRoute(page, "/compliance-watch/knowledge?q=Checklist");
  const response = await searchResponse;
  expect(response.ok()).toBeTruthy();
  const payload = (await response.json()) as { total?: number; items?: Array<{ title?: string }> };
  expect(payload.total).toBeGreaterThanOrEqual(3);
  const originalCount = payload.items?.filter((item) => item.title?.toLocaleLowerCase().includes("checklist")).length ?? 0;
  const mentionCount = (payload.items?.length ?? 0) - originalCount;
  await expect(page.getByText(`${originalCount} 份 Checklist 原件，另有 ${mentionCount} 条相关经验提及`, { exact: true })).toBeVisible();
  await expect(page.getByText(`展开查看提到 Checklist 的相关经验（${mentionCount}）`, { exact: true })).toBeVisible();
  await expect(page.locator(".knowledge-related-results")).not.toHaveAttribute("open", "");
  await expect(page.getByRole("heading", { level: 2, name: "04.Checklist - 原文" })).toBeVisible();
  expect(await page.getByText("标题直接匹配", { exact: true }).count()).toBeGreaterThanOrEqual(3);
  await page.locator(".knowledge-related-results > summary").click();
  expect(await page.getByText("正文中提到", { exact: true }).count()).toBe(mentionCount);
  const visibleResults = await page.locator(".knowledge-results").innerText();
  expect(visibleResults).not.toContain("`related`");
  expect(visibleResults).not.toContain("[[");
});

test("standard library keeps official evidence separate from product applicability", async ({ page }) => {
  const listingResponse = page.waitForResponse((response) =>
    response.url().includes("/api/v1/normative-documents") && !response.url().includes("cwstd_"),
  );
  await openProductRoute(page, "/compliance-watch/standards?q=2014%2F35%2FEU&as_of=2026-07-17");
  const response = await listingResponse;
  expect(response.ok()).toBeTruthy();
  const listing = (await response.json()) as {
    total?: number;
    items?: Array<{ identifier?: string; applicability_status?: string; clause_count?: number }>;
  };
  const lvd = listing.items?.find((item) => item.identifier === "2014/35/EU");
  expect(listing.total).toBeGreaterThan(0);
  expect(lvd?.applicability_status).toBe("unassessed");
  expect(lvd?.clause_count).toBe(5);
  await expect(page.getByRole("heading", { level: 1, name: "法规、标准与版本检索" })).toBeVisible();
  const lvdRow = page.locator(".regulation-table tbody tr").filter({ hasText: "2014/35/EU" });
  await expect(lvdRow.getByText("未判断", { exact: true })).toBeVisible();
  await expect(lvdRow.getByRole("link", { name: "官方来源可用" })).toBeVisible();
  await lvdRow.getByRole("button", { name: "查看详情", exact: true }).click();
  await expect(page.getByRole("dialog", { name: "2014/35/EU" })).toBeVisible();
  await expect(page.getByText("尚未形成产品适用性结论。", { exact: true })).toBeVisible();
  await page.goto("/compliance-watch/standards/cwstd_eu_lvd_2014_35?as_of=2026-07-17");
  await expect(page.getByRole("heading", { level: 1, name: "EU Low Voltage Directive" })).toBeVisible();
  await expect(page.locator(".normative-clause-row")).toHaveCount(5);
  await expect(page.getByText("产品适用性").last()).toBeVisible();
  await expect(page.getByText("未评估").last()).toBeVisible();

  await expect(page.getByRole("link", { name: /查看版本事实与资料缺口/ })).toBeVisible();
  await page.goto(
    "/compliance-watch/standards/cwstd_eu_lvd_2014_35/compare"
      + "?from=cwstdv_eu_lvd_2014_oj&to=cwstdv_eu_lvd_2026_05_30&as_of=2026-07-17",
  );
  await expect(page.getByRole("heading", { level: 1, name: "法规版本对照" })).toBeVisible();
  await expect(page.getByText("资料不足，不能判断法规条款的新增或删除")).toBeVisible();
  await expect(page.getByLabel("基线版本")).toBeVisible();
  await expect(page.getByLabel("对照版本")).toBeVisible();
  expect(await page.locator(".normative-comparison-row").count()).toBeGreaterThan(0);
  const comparisonUrl = new URL(page.url());
  comparisonUrl.searchParams.set("from", "not-a-server-version");
  await page.goto(comparisonUrl.toString());
  await expect(page.getByRole("heading", { level: 1, name: "法规版本对照" })).toBeVisible();
  expect(await page.getByLabel("基线版本").inputValue()).not.toBe("not-a-server-version");
  await page.getByRole("link", { name: /返回 .*版本轨迹/ }).click();

  await page.locator(".normative-clause-row").first().click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Article 1");
  await expect(page.getByRole("heading", { level: 2, name: "工程解释草稿" })).toBeVisible();
  await expect(page.getByText("解释草稿", { exact: true })).toBeVisible();
  await expect(page.getByText(/检查时点：2026-07-17/)).toBeVisible();
  const futureClauseUrl = new URL(page.url());
  futureClauseUrl.searchParams.set("as_of", "2015-01-01");
  await page.goto(futureClauseUrl.toString());
  await expect(page.getByRole("alert").filter({ hasText: "该版本在检查日期尚未实施" })).toBeVisible();
  await expect(page.getByText("检查时点状态", { exact: true })).toBeVisible();
  await expect(page.getByText("即将实施", { exact: true }).last()).toBeVisible();
});

test("standard search resolves official aliases and keeps comparison direction chronological", async ({ page }) => {
  const aliasResponse = page.waitForResponse((response) =>
    response.url().includes("/api/v1/normative-documents?q=3C"),
  );
  await openProductRoute(page, "/compliance-watch/standards?q=3C");
  const aliasPayload = (await (await aliasResponse).json()) as {
    total?: number;
    items?: Array<{ identifier?: string; matched_aliases?: string[] }>;
  };
  expect(aliasPayload.total).toBe(1);
  expect(aliasPayload.items?.[0]?.identifier).toBe("CNCA-C07-01:2024");
  expect(aliasPayload.items?.[0]?.matched_aliases).toEqual(["3C"]);
  await expect(page.getByRole("button", { name: "关键词：3C", exact: true })).toBeVisible();
  await expect(page.locator(".regulation-name > span")).toContainText("CNCA-C07-01:2024");

  const detailResponse = page.waitForResponse((response) =>
    response.url().includes("/api/v1/normative-documents/cwstd_cn_gb_4706_1"),
  );
  await openProductRoute(page, "/compliance-watch/standards/cwstd_cn_gb_4706_1");
  const detail = (await (await detailResponse).json()) as {
    document: { current_version_id?: string };
    versions: Array<{ version_id: string; temporal_status: string }>;
  };
  await expect(page.getByRole("link", { name: /查看版本事实与资料缺口/ })).toBeVisible();
  await page.goto(
    "/compliance-watch/standards/cwstd_cn_gb_4706_1/compare?as_of=2026-07-17",
  );
  const upcoming = detail.versions.find((version) => version.temporal_status === "upcoming");
  const historical = detail.versions.find((version) => version.temporal_status === "historical");
  if (upcoming) {
    expect(await page.getByLabel("基线版本").inputValue()).toBe(detail.document.current_version_id);
    expect(await page.getByLabel("对照版本").inputValue()).toBe(upcoming.version_id);
  } else {
    expect(await page.getByLabel("基线版本").inputValue()).toBe(historical?.version_id);
    expect(await page.getByLabel("对照版本").inputValue()).toBe(detail.document.current_version_id);
  }
});

test("structured source registry exposes real private metadata without promoting business facts", async ({ page }) => {
  const listingResponse = page.waitForResponse((response) =>
    response.url().endsWith("/api/v1/structured-sources"),
  );
  await openProductRoute(page, "/compliance-watch/system/structured-sources");
  const response = await listingResponse;
  expect(response.ok()).toBeTruthy();
  const listing = (await response.json()) as {
    total?: number;
    summary?: { api_verified?: number; metadata_only?: number };
    items?: Array<{
      source_id?: string;
      coverage_status?: string;
      field_snapshot_status?: string;
    }>;
  };
  expect(listing.total).toBe(listing.items?.length);
  expect(listing.total).toBeGreaterThanOrEqual(16);
  const apiVerified = listing.items?.filter(
    (item) => item.field_snapshot_status === "api_verified",
  ).length ?? 0;
  const metadataOnly = listing.items?.filter(
    (item) => item.coverage_status === "metadata_only",
  ).length ?? 0;
  expect(listing.summary?.api_verified).toBe(apiVerified);
  expect(listing.summary?.metadata_only).toBe(metadataOnly);
  expect(apiVerified).toBeGreaterThanOrEqual(11);
  await expect(page.getByText("默认只登记来源关系与字段合同；最小记录值另行受控保存")).toBeVisible();
  await expect(page.getByText("上游只读 · 外部写入 0")).toBeVisible();

  const verifiedSource = listing.items?.find((item) => item.field_snapshot_status === "api_verified");
  expect(verifiedSource?.source_id).toBeTruthy();
  await openProductRoute(
    page,
    `/compliance-watch/system/structured-sources/${encodeURIComponent(verifiedSource?.source_id ?? "")}`,
  );
  await expect(page.getByRole("heading", { level: 2, name: "API 核验快照" })).toBeVisible();
  await expect(page.getByText("字段合同已核验 · 业务未确认", { exact: true }).first()).toBeVisible();
  await expect(page.getByText(/业务值持久化 0/)).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "字段语义人工确认" })).toBeVisible();
  await expect(page.getByText(/只确认“原字段名 → 标准字段族”的含义/)).toBeVisible();
  await expect(page.getByRole("button", { name: "保存草稿" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "确认字段语义" })).toBeDisabled();
  await expect(page.getByRole("heading", { level: 2, name: "不可变映射版本" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "禁止自动确认" })).toBeVisible();
  await expect(page.getByRole("link", { name: /打开原始来源/ })).toBeVisible();
});

test("ambiguous Sheet locator requires live metadata review and persists no title", async ({ page, request }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const listingResponse = await request.get("/api/v1/structured-sources");
  expect(listingResponse.ok()).toBeTruthy();
  const listing = (await listingResponse.json()) as {
    items?: Array<{
      source_id?: string;
      source_kind?: string;
      coverage_status?: string;
      field_snapshot_status?: string;
    }>;
  };
  const sourceId = listing.items?.find(
    (item) => item.source_kind === "sheet"
      && item.coverage_status === "metadata_only"
      && item.field_snapshot_status !== "api_verified",
  )?.source_id;
  expect(sourceId).toBeTruthy();
  const detailResponse = await request.get(
    `/api/v1/structured-sources/${encodeURIComponent(sourceId ?? "")}`,
  );
  expect(detailResponse.ok()).toBeTruthy();
  const detail = (await detailResponse.json()) as any;
  expect(detail.versions?.[0]?.source_locator?.sheet).toBeFalsy();

  const candidateOne = "cwsheetloc_11111111111111111111";
  const candidateTwo = "cwsheetloc_22222222222222222222";
  const contextHash = "a".repeat(64);
  const candidates = {
    source_id: sourceId,
    source_version_no: detail.source.current_version,
    selection_context_hash: contextHash,
    items: [
      { candidate_ref: candidateOne, label: "EMC 总览", position: 1 },
      { candidate_ref: candidateTwo, label: "EMC 条款主表", position: 2 },
    ],
    total: 2,
    generated_at: "2026-07-16T17:30:00+08:00",
    boundary: {
      live_metadata_read_only: true,
      business_cells_read: false,
      sheet_titles_persisted: false,
      upstream_write: false,
      external_write: false,
    },
  };
  const updatedVersion = {
    ...detail.versions[0],
    version_id: "cwstructv_33333333333333333333",
    version_no: detail.source.current_version + 1,
    source_locator: { ...detail.versions[0].source_locator, sheet: "opaque-server-locator" },
    coverage_summary: "已由人工选择稳定子表定位；尚未运行字段核验。",
    content_hash: "b".repeat(64),
    observed_at: "2026-07-16T17:31:00+08:00",
    created_at: "2026-07-16T17:31:00+08:00",
    field_snapshot_status: "screen_observed",
  };
  const updatedDetail = {
    ...detail,
    source: {
      ...detail.source,
      current_version: updatedVersion.version_no,
      current_version_ref: updatedVersion.version_id,
      field_snapshot_status: "screen_observed",
      coverage_status: "metadata_only",
      health_status: "partial",
      coverage_summary: updatedVersion.coverage_summary,
    },
    versions: [updatedVersion, ...detail.versions],
  };

  let submitted: Record<string, unknown> | null = null;
  await page.route(
    `**/api/v1/structured-sources/${encodeURIComponent(sourceId ?? "")}`,
    async (route) => route.fulfill({ json: detail }),
  );
  await page.route(
    `**/api/v1/structured-sources/${encodeURIComponent(sourceId ?? "")}/sheet-locator-candidates`,
    async (route) => route.fulfill({ json: candidates }),
  );
  await page.route(
    `**/api/v1/structured-sources/${encodeURIComponent(sourceId ?? "")}/sheet-locator`,
    async (route) => {
      submitted = route.request().postDataJSON() as Record<string, unknown>;
      await route.fulfill({ json: updatedDetail });
    },
  );

  await openProductRoute(
    page,
    `/compliance-watch/system/structured-sources/${encodeURIComponent(sourceId ?? "")}`,
  );
  await expect(page.getByRole("heading", { level: 2, name: "子表定位与字段核验" })).toBeVisible();
  await expect(page.getByText("人工选择门", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "读取当前子表列表" }).click();
  await expect(page.getByText("EMC 条款主表", { exact: true })).toBeVisible();
  await page.getByRole("radio", { name: /EMC 条款主表/ }).check();
  await page.getByLabel("审核人（本机审计标签）").fill("local reviewer");
  await page.getByLabel("选择原因").fill("reviewed current workbook scope");
  const save = page.getByRole("button", { name: "保存稳定定位" });
  await expect(save).toBeDisabled();
  await page.getByLabel(/我已回到当前原始工作簿/).check();
  await page.getByLabel(/本动作只保存稳定 locator/).check();
  await expect(save).toBeEnabled();
  await save.click();

  await expect.poll(() => submitted).not.toBeNull();
  expect(submitted).toMatchObject({
    source_version_no: detail.source.current_version,
    selection_context_hash: contextHash,
    candidate_ref: candidateTwo,
    confirm_original_workbook_reviewed: true,
    acknowledge_locator_only: true,
  });
  expect(JSON.stringify(submitted)).not.toContain("EMC 条款主表");
  expect(JSON.stringify(submitted)).not.toContain("opaque-server-locator");
  await expect(page.getByText("定位已选 · 待核验", { exact: true })).toBeVisible();
  await expect(page.getByText(/verify-structured-sources/)).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});

test("run audit opens a bounded read-only receipt detail", async ({ page }) => {
  const listingResponse = page.waitForResponse((response) =>
    response.url().endsWith("/api/v1/system/runs"),
  );
  await openProductRoute(page, "/compliance-watch/system/runs");
  const response = await listingResponse;
  expect(response.ok()).toBeTruthy();
  const listing = (await response.json()) as {
    total?: number;
    items?: Array<{ run_id?: string; external_writes?: number; receipt?: unknown }>;
  };
  expect(listing.total).toBeGreaterThan(0);
  expect(listing.items?.[0]?.external_writes).toBe(0);

  const detailResponse = page.waitForResponse((item) =>
    /\/api\/v1\/system\/runs\/cwrun_[0-9a-f]{20}$/.test(item.url()),
  );
  await page.getByRole("link", { name: /查看运行/ }).first().click();
  const detail = await detailResponse;
  expect(detail.ok()).toBeTruthy();
  const payload = (await detail.json()) as {
    boundary?: { upstream_write?: boolean; external_write_detected?: boolean };
    boundary_notice?: string;
    receipt?: unknown;
  };
  expect(payload.boundary?.upstream_write).toBe(false);
  expect(payload.boundary?.external_write_detected).toBe(false);
  expect(payload.boundary_notice).toContain("不触发重跑");
  expect(JSON.stringify(payload.receipt)).not.toContain("/Users/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("运行详情");
  await expect(page.getByRole("heading", { level: 2, name: "标准化 Receipt" })).toBeVisible();
  await expect(page.getByText("未记录外部写入", { exact: true })).toBeVisible();
  await expect(page.locator(".run-receipt-json")).toBeVisible();
});

test("operations health adapts the infrastructure frame to real local evidence", async ({ page }) => {
  const healthResponse = page.waitForResponse((response) =>
    response.url().endsWith("/api/v1/system/health"),
  );
  const runsResponse = page.waitForResponse((response) =>
    response.url().endsWith("/api/v1/system/runs"),
  );
  const retentionResponse = page.waitForResponse((response) =>
    response.url().endsWith("/api/v1/system/backup-retention"),
  );

  await openProductRoute(page, "/compliance-watch/system/operations");
  const health = (await (await healthResponse).json()) as {
    connectors?: Array<{ label?: string; attention_reason?: string }>;
    upstream_write?: boolean;
    external_delivery_enabled?: boolean;
  };
  expect((await runsResponse).ok()).toBeTruthy();
  expect((await retentionResponse).ok()).toBeTruthy();
  await expect(page.getByRole("heading", { level: 1, name: "系统运营健康" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "数据入口连接状态" })).toBeVisible();
  for (const connector of health.connectors ?? []) {
    await expect(page.getByText(connector.label ?? "", { exact: true })).toBeVisible();
    if (connector.attention_reason) {
      await expect(
        page.locator(".operations-connectors-table tr", { hasText: connector.label ?? "" })
          .locator(".operations-connector-attention"),
      ).toBeVisible();
    }
  }
  await expect(page.getByText("上游写入", { exact: true })).toBeVisible();
  await expect(page.getByText("外部发送", { exact: true })).toBeVisible();
  expect(health.upstream_write).toBe(false);
  expect(health.external_delivery_enabled).toBe(false);
  await expect(page.getByRole("link", { name: /运行回放/ })).toHaveAttribute(
    "href",
    "/compliance-watch/system/runs",
  );
  await expect(page.getByRole("button", { name: /导出/ })).toHaveCount(0);

  await page.setViewportSize({ width: 390, height: 844 });
  const dimensions = await page.evaluate(() => ({
    clientWidth: document.documentElement.clientWidth,
    scrollWidth: document.documentElement.scrollWidth,
  }));
  expect(dimensions.scrollWidth).toBeLessThanOrEqual(dimensions.clientWidth + 1);
  await expect(
    page.getByText("可见对象", { exact: true }).filter({ visible: true }).first(),
  ).toBeVisible();
});

test("backup retention stays manual, hash-bound, and unavailable to web deletion", async ({ page }) => {
  type RetentionStatus = "draft" | "manual_ready";
  const planHash = "a".repeat(64);
  const retentionResponse = (status: RetentionStatus, version: number) => ({
    policy_configured: true,
    policy: {
      policy_id: "backup_retention",
      status,
      retain_all_days: 7,
      weekly_retention_weeks: 8,
      monthly_retention_months: 6,
      minimum_complete_backups: 3,
      reviewer: "retention reviewer",
      reason: "review local restore coverage",
      current_version: version,
      created_at: "2026-07-16T08:00:00+08:00",
      updated_at: "2026-07-16T08:10:00+08:00",
    },
    versions: [],
    plan: {
      status: status === "manual_ready" ? "ready" : "draft",
      generated_at: "2026-07-16T08:10:00+08:00",
      plan_hash: planHash,
      policy: {
        status,
        retain_all_days: 7,
        weekly_retention_weeks: 8,
        monthly_retention_months: 6,
        minimum_complete_backups: 3,
        current_version: version,
      },
      summary: {
        backup_count: 2,
        total_bytes: 3072,
        protected_count: 1,
        retained_count: 0,
        delete_candidate_count: 1,
        delete_candidate_bytes: 1024,
        invalid_count: 0,
        unmanaged_entry_count: 0,
      },
      items: [
        {
          backup_id: `cwbackup_${"a".repeat(20)}`,
          created_at: "2026-01-01T08:00:00+08:00",
          backup_kind: "manual",
          completeness: "complete",
          total_bytes: 1024,
          database_schema_version: 15,
          inventory_state: "valid",
          error_code: "",
          action: "delete",
          action_reason: "outside_retention_windows",
        },
        {
          backup_id: `cwbackup_${"b".repeat(20)}`,
          created_at: "2026-07-16T07:00:00+08:00",
          backup_kind: "manual",
          completeness: "complete",
          total_bytes: 2048,
          database_schema_version: 15,
          inventory_state: "valid",
          error_code: "",
          action: "protect",
          action_reason: "minimum_recovery_floor",
        },
      ],
      boundary: {
        automatic_prune: false,
        web_delete_enabled: false,
        pre_restore_backups_protected: true,
        incomplete_backups_protected: true,
        upstream_write: false,
        external_write: false,
      },
    },
    boundary: {
      automatic_prune: false,
      web_delete_enabled: false,
      actor_label_is_authentication: false,
      cli_confirmation_required: true,
      upstream_write: false,
      external_write: false,
    },
  });
  let response = retentionResponse("draft", 1);
  let submitted: Record<string, unknown> | null = null;

  await page.route("**/api/v1/system/backup-retention", async (route) => {
    if (route.request().method() === "PUT") {
      submitted = route.request().postDataJSON() as Record<string, unknown>;
      response = retentionResponse("manual_ready", 2);
    }
    await route.fulfill({ json: response });
  });

  await openProductRoute(page, "/compliance-watch/system/retention");
  await expect(page.getByText("Web 删除关闭", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "备份清单与计划" })).toBeVisible();
  await expect(page.locator("button").filter({ hasText: "删除" })).toHaveCount(0);

  const save = page.getByRole("button", { name: "保存并标记人工可执行" });
  await page.getByLabel("策略状态").selectOption("manual_ready");
  await page.getByRole("textbox", { name: /审核人/ }).fill("retention reviewer");
  await page.getByRole("textbox", { name: "保存原因 *" }).fill("review local restore coverage");
  await expect(save).toBeDisabled();
  await page.getByRole("checkbox", { name: /最低恢复基线/ }).check();
  await page.getByRole("checkbox", { name: /手工 CLI 执行资格/ }).check();
  await expect(save).toBeEnabled();
  await save.click();

  expect(submitted).toMatchObject({
    status: "manual_ready",
    expected_version: 1,
    confirm_recovery_floor_reviewed: true,
    acknowledge_manual_execution_only: true,
  });
  await expect(page.getByText("策略已标记为人工可执行；仍未删除任何备份")).toBeVisible();
  await expect(page.getByText("当前计划哈希", { exact: true })).toBeVisible();
  await expect(page.getByText(planHash, { exact: true })).toBeVisible();
  await expect(page.getByText("页面没有删除端点。")).toBeVisible();
});

test("structured source semantic mapping requires explicit review and stays local-only", async ({ page, request }) => {
  const listingResponse = await request.get("/api/v1/structured-sources");
  expect(listingResponse.ok()).toBeTruthy();
  const listing = (await listingResponse.json()) as {
    items?: Array<{ source_id?: string; field_snapshot_status?: string }>;
  };
  const sourceId = listing.items?.find(
    (item) => item.field_snapshot_status === "api_verified",
  )?.source_id;
  expect(sourceId).toBeTruthy();
  const detailResponse = await request.get(
    `/api/v1/structured-sources/${encodeURIComponent(sourceId ?? "")}`,
  );
  expect(detailResponse.ok()).toBeTruthy();
  const detail = (await detailResponse.json()) as any;
  const sourceField = detail.semantic_mapping_gate?.observed_fields?.[0] as string | undefined;
  const targetField = detail.semantic_mapping_gate?.normalized_fields?.[0] as string | undefined;
  expect(sourceField).toBeTruthy();
  expect(targetField).toBeTruthy();
  detail.source.semantic_mapping_status = "not_started";
  detail.source.semantic_mapping_count = 0;
  detail.semantic_mapping_review = null;
  detail.semantic_mapping_versions = [];
  detail.semantic_mapping_gate.status = "not_started";

  let submitted: Record<string, unknown> | null = null;
  await page.route(
    `**/api/v1/structured-sources/${encodeURIComponent(sourceId ?? "")}`,
    async (route) => route.fulfill({ json: detail }),
  );
  await page.route(
    `**/api/v1/structured-sources/${encodeURIComponent(sourceId ?? "")}/semantic-mapping`,
    async (route) => {
      submitted = route.request().postDataJSON() as Record<string, unknown>;
      const now = "2026-07-16T12:00:00+08:00";
      const confirmed = {
        ...detail,
        source: {
          ...detail.source,
          semantic_mapping_status: "confirmed",
          semantic_mapping_count: 1,
        },
        semantic_mapping_review: {
          source_id: sourceId,
          source_version_no: detail.semantic_mapping_gate.source_version_no,
          schema_fingerprint: detail.semantic_mapping_gate.schema_fingerprint,
          status: "confirmed",
          field_map: { [sourceField ?? ""]: [targetField ?? ""] },
          reviewer: "local_reviewer",
          reason: "reviewed current field contract",
          current_version: 1,
          created_at: now,
          updated_at: now,
        },
        semantic_mapping_versions: [],
        semantic_mapping_gate: { ...detail.semantic_mapping_gate, status: "confirmed" },
      };
      await route.fulfill({ json: confirmed });
    },
  );

  await openProductRoute(
    page,
    `/compliance-watch/system/structured-sources/${encodeURIComponent(sourceId ?? "")}`,
  );
  await page.getByLabel(`${sourceField} 对应的标准字段`).selectOption([targetField ?? ""]);
  await page.getByLabel("审核人（本机审计标签）").fill("local_reviewer");
  await page.getByLabel("审核原因").fill("reviewed current field contract");
  await page.getByLabel(/我已回到当前原始表头/).check();
  await page.getByLabel(/我确认这不等于业务值/).check();
  await page.getByRole("button", { name: "确认字段语义" }).click();

  await expect.poll(() => submitted).not.toBeNull();
  expect(submitted?.status).toBe("confirmed");
  expect(submitted?.confirm_semantic_mapping).toBe(true);
  expect(submitted?.acknowledge_business_values_unconfirmed).toBe(true);
  expect(submitted?.field_map).toEqual({ [sourceField ?? ""]: [targetField ?? ""] });
  await expect(page.getByText("语义已确认", { exact: true }).first()).toBeVisible();
});

test("structured source preview creates a controlled minimum evidence snapshot", async ({ page, request }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const listingResponse = await request.get("/api/v1/structured-sources");
  expect(listingResponse.ok()).toBeTruthy();
  const listing = (await listingResponse.json()) as {
    items?: Array<{ source_id?: string; source_kind?: string; field_snapshot_status?: string }>;
  };
  const sourceId = listing.items?.find(
    (item) => item.source_kind === "bitable" && item.field_snapshot_status === "api_verified",
  )?.source_id;
  expect(sourceId).toBeTruthy();
  const detailResponse = await request.get(
    `/api/v1/structured-sources/${encodeURIComponent(sourceId ?? "")}`,
  );
  expect(detailResponse.ok()).toBeTruthy();
  const detail = (await detailResponse.json()) as any;
  const sourceField = detail.semantic_mapping_gate?.observed_fields?.[0] as string | undefined;
  const normalizedField = detail.semantic_mapping_gate?.normalized_fields?.[0] as string | undefined;
  expect(sourceField).toBeTruthy();
  expect(normalizedField).toBeTruthy();
  detail.source.semantic_mapping_status = "confirmed";
  detail.source.semantic_mapping_count = 1;
  detail.record_preview_gate = {
    status: "ready",
    available: true,
    source_version_no: detail.source.current_version,
    schema_fingerprint: detail.semantic_mapping_gate.schema_fingerprint,
    semantic_mapping_version: 1,
    available_fields: [sourceField],
    max_fields: 8,
    max_records: 20,
    blockers: [],
  };

  let submitted: Record<string, unknown> | null = null;
  let captureSubmitted: Record<string, unknown> | null = null;
  await page.route(
    `**/api/v1/structured-sources/${encodeURIComponent(sourceId ?? "")}`,
    async (route) => route.fulfill({ json: detail }),
  );
  await page.route(
    `**/api/v1/structured-sources/${encodeURIComponent(sourceId ?? "")}/records/preview`,
    async (route) => {
      submitted = route.request().postDataJSON() as Record<string, unknown>;
      await route.fulfill({
        json: {
          source_id: sourceId,
          source_version_no: detail.source.current_version,
          schema_fingerprint: detail.semantic_mapping_gate.schema_fingerprint,
          semantic_mapping_version: 1,
          fields: [sourceField],
          records: [{
            record_ref: "cwrecord_11111111111111111111",
            preview_content_hash: "1".repeat(64),
            cells: [{
              source_field: sourceField,
              normalized_fields: [normalizedField],
              display_value: "Project Alpha",
              value_state: "present",
            }],
          }, {
            record_ref: "cwrecord_22222222222222222222",
            preview_content_hash: "2".repeat(64),
            cells: [{
              source_field: sourceField,
              normalized_fields: [normalizedField],
              display_value: "Project Beta",
              value_state: "present",
            }],
          }],
          has_more: true,
          receipt: {
            status: "success",
            record_count: 2,
            field_count: 1,
            hidden_value_count: 0,
            truncated_value_count: 0,
            observed_at: "2026-07-16T12:00:00+08:00",
          },
          boundary: {
            live_read_only: true,
            upstream_write: false,
            external_write: false,
            business_values_persisted: false,
            upstream_record_ids_exposed: false,
            project_control_evidence_enabled: false,
          },
        },
      });
    },
  );
  await page.route(
    `**/api/v1/structured-sources/${encodeURIComponent(sourceId ?? "")}/records/cwrecord_*/evidence-snapshots`,
    async (route) => {
      const recordRef = route.request().url().match(/records\/(cwrecord_[0-9a-f]+)\/evidence-snapshots/)?.[1];
      await route.fulfill({
        json: {
          source_id: sourceId,
          record_ref: recordRef,
          items: [],
          current_snapshot_id: null,
          total: 0,
          truncated: false,
        },
      });
    },
  );
  await page.route(
    `**/api/v1/structured-sources/${encodeURIComponent(sourceId ?? "")}/records/evidence-snapshots`,
    async (route) => {
      captureSubmitted = route.request().postDataJSON() as Record<string, unknown>;
      const captured = {
        ...detail,
        record_evidence_snapshots: [{
          snapshot_id: "cwrowsnap_22222222222222222222",
          source_id: sourceId,
          source_version_no: detail.source.current_version,
          schema_fingerprint: detail.semantic_mapping_gate.schema_fingerprint,
          semantic_mapping_version: 1,
          record_ref: "cwrecord_22222222222222222222",
          evidence_status: "confirmed",
          cells: [{
            source_field: sourceField,
            normalized_fields: [normalizedField],
            display_value: "Project Beta",
            value_state: "present",
          }],
          content_hash: "3".repeat(64),
          supersedes_snapshot_id: null,
          superseded_by_snapshot_id: null,
          is_current: true,
          captured_by: "local_reviewer",
          reason: "capture_minimum_record_evidence",
          created_at: "2026-07-16T12:05:00+08:00",
        }],
        record_evidence_gate: detail.record_preview_gate,
        record_evidence_boundary: {
          live_read_only: true,
          upstream_write: false,
          external_write: false,
          minimal_value_persistence_enabled: true,
          persisted_values_are_bounded_and_redacted: true,
          upstream_record_ids_exposed: false,
          complete_rows_persisted: false,
          audit_contains_business_values: false,
          project_control_evidence_enabled: false,
          deletion_available: false,
          correction_via_supersession: true,
        },
      };
      await route.fulfill({ json: captured });
    },
  );

  await openProductRoute(
    page,
    `/compliance-watch/system/structured-sources/${encodeURIComponent(sourceId ?? "")}`,
  );
  const previewButton = page.getByRole("button", { name: "读取即时预览" });
  await expect(previewButton).toBeDisabled();
  await page.getByRole("checkbox", { name: sourceField }).check();
  await page.getByLabel("即时预览操作人").fill("local_reviewer");
  await expect(page.getByLabel("即时预览用途")).toHaveValue("核对已确认字段的当前值形状");
  await page.getByLabel(/我确认本次只读访问当前飞书来源/).check();
  await page.getByLabel(/我确认记录值仅供本页临时核对/).check();
  await expect(previewButton).toBeEnabled();
  await previewButton.click();

  await expect.poll(() => submitted).not.toBeNull();
  expect(submitted?.fields).toEqual([sourceField]);
  expect(submitted?.limit).toBe(10);
  expect(submitted?.reason).toBe("verify_selected_field_values");
  expect(submitted?.confirm_live_read).toBe(true);
  expect(submitted?.acknowledge_values_ephemeral).toBe(true);
  expect(JSON.stringify(submitted)).not.toContain("record_id");
  await expect(page.getByText("只读预览完成", { exact: true })).toBeVisible();
  await expect(page.getByText("Project Alpha", { exact: true })).toBeVisible();
  await expect(page.getByText("本次预览阶段持久化 0", { exact: true })).toBeVisible();
  await expect(page.getByText(/上游还有更多记录/)).toBeVisible();
  await page.getByRole("radio", { name: "临时记录 1" }).check();
  await page.getByLabel("证据状态").selectOption("confirmed");
  const captureButton = page.getByRole("button", { name: "保存最小证据快照" });
  await expect(captureButton).toBeDisabled();
  await page.getByLabel(/我确认只保留当前选择的/).check();
  await page.getByLabel(/我确认该快照只证明本次观察/).check();
  await page.getByLabel(/我已回到原始记录核对/).check();
  await expect(captureButton).toBeEnabled();
  await page.getByRole("radio", { name: "临时记录 2" }).check();
  await expect(captureButton).toBeDisabled();
  await expect(page.getByLabel(/我确认只保留当前选择的/)).not.toBeChecked();
  await expect(page.getByLabel(/我确认该快照只证明本次观察/)).not.toBeChecked();
  await page.getByLabel("证据状态").selectOption("confirmed");
  await page.getByLabel(/我确认只保留当前选择的/).check();
  await page.getByLabel(/我确认该快照只证明本次观察/).check();
  await page.getByLabel(/我已回到原始记录核对/).check();
  await expect(captureButton).toBeEnabled();
  await captureButton.click();

  await expect.poll(() => captureSubmitted).not.toBeNull();
  expect(captureSubmitted?.record_ref).toBe("cwrecord_22222222222222222222");
  expect(captureSubmitted?.preview_content_hash).toBe("2".repeat(64));
  expect(captureSubmitted?.fields).toEqual([sourceField]);
  expect(captureSubmitted?.evidence_status).toBe("confirmed");
  expect(captureSubmitted?.reason).toBe("capture_minimum_record_evidence");
  expect(captureSubmitted?.confirm_live_read).toBe(true);
  expect(captureSubmitted?.acknowledge_unselected_values_ephemeral).toBe(true);
  expect(captureSubmitted?.confirm_minimal_snapshot_retention).toBe(true);
  expect(captureSubmitted?.acknowledge_not_control_evidence).toBe(true);
  expect(captureSubmitted?.confirm_object_scope).toBe(true);
  expect(JSON.stringify(captureSubmitted)).not.toContain("Project Alpha");
  expect(JSON.stringify(captureSubmitted)).not.toContain("record_id");
  await expect(page.getByText(/最小记录证据快照已保存/)).toBeVisible();
  await expect(page.getByText("记录归属已核对", { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0);

  await page.getByRole("button", { name: "清除页面预览" }).click();
  await expect(page.getByText("只读预览完成", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Project Beta", { exact: true })).toBeVisible();
});

test("certification intake exposes real candidate clusters without inventing formal projects", async ({ page }) => {
  const listingResponse = page.waitForResponse((response) =>
    response.url().includes("/api/v1/certification-intake?") &&
    !response.url().match(/\/api\/v1\/certification-intake\/cwintake_/),
  );
  await openProductRoute(page, "/compliance-watch/certification-intake");
  const response = await listingResponse;
  expect(response.ok()).toBeTruthy();
  const listing = (await response.json()) as {
    total?: number;
    coverage?: {
      upstream_health?: string;
      upstream_health_observed_at?: string | null;
      live_connector?: {
        status?: string;
        coverage_status?: string;
        observed_upstream_status?: string;
        checked_at?: string;
      } | null;
      external_write?: boolean;
    };
    summary?: { formal_projects?: number; high_signal_groups?: number };
    source_registry?: { total?: number; api_verified?: number };
  };
  expect(listing.total).toBeGreaterThan(0);
  const formalProjects = listing.summary?.formal_projects ?? 0;
  expect(formalProjects).toBeGreaterThanOrEqual(0);
  expect(listing.summary?.high_signal_groups).toBeGreaterThan(0);
  expect(listing.coverage?.upstream_health).toBeTruthy();
  expect(listing.coverage?.upstream_health_observed_at).toBeTruthy();
  const liveConnector = listing.coverage?.live_connector;
  const observedUpstreamStatus = liveConnector?.observed_upstream_status;
  const expectedLiveStates = {
    ok: { status: "healthy", coverageStatus: "available" },
    warn: { status: "healthy", coverageStatus: "available" },
    critical: { status: "degraded", coverageStatus: "partial" },
    invalid: { status: "degraded", coverageStatus: "available" },
    unknown: { status: "healthy", coverageStatus: "available" },
    unavailable: { status: "unavailable", coverageStatus: "missing" },
  } as const;
  expect(Object.keys(expectedLiveStates)).toContain(observedUpstreamStatus);
  const expectedLiveState = observedUpstreamStatus
    ? expectedLiveStates[
      observedUpstreamStatus as keyof typeof expectedLiveStates
    ]
    : undefined;
  expect(expectedLiveState).toBeTruthy();
  if (!expectedLiveState) throw new Error("live connector state is unmapped");
  expect(liveConnector?.status).toBe(expectedLiveState.status);
  expect(liveConnector?.coverage_status).toBe(expectedLiveState.coverageStatus);
  expect(liveConnector?.checked_at).toBeTruthy();
  expect(listing.coverage?.external_write).toBe(false);
  expect(listing.source_registry?.total).toBeGreaterThanOrEqual(16);
  expect(listing.source_registry?.api_verified).toBeGreaterThanOrEqual(11);
  expect(listing.source_registry?.api_verified).toBeLessThanOrEqual(
    listing.source_registry?.total ?? 0,
  );
  await expect(page.getByText("候选工作簇不等于认证项目")).toBeVisible();
  if (formalProjects > 0) {
    await expect(
      page.getByText(`已建立 ${formalProjects} 个正式项目，继续核对剩余候选`),
    ).toBeVisible();
  } else {
    await expect(page.getByText("还需要选择并确认首个真实项目")).toBeVisible();
  }
  const readiness = page.locator(".intake-readiness");
  const expectedUpstreamLabel = {
    ok: "资料健康",
    warn: "资料有告警",
    critical: "资料需要先复核",
  }[listing.coverage?.upstream_health ?? ""];
  const expectedCoverageLabel = {
    available: "资料可用",
    partial: "资料可能不完整",
    missing: "尚缺资料",
  }[liveConnector?.coverage_status ?? ""];
  expect(expectedUpstreamLabel).toBeTruthy();
  expect(expectedCoverageLabel).toBeTruthy();
  await expect(readiness).toContainText(`线索资料：${expectedUpstreamLabel}`);
  await expect(readiness).toContainText(`当前可读范围：${expectedCoverageLabel}`);

  const detailResponse = page.waitForResponse((item) =>
    /\/api\/v1\/certification-intake\/cwintake_[0-9a-f]{20}$/.test(item.url()),
  );
  await page.getByRole("link", { name: /^审阅 / }).first().click();
  const detail = await detailResponse;
  expect(detail.ok()).toBeTruthy();
  const payload = (await detail.json()) as {
    promotion_gate?: { status?: string; eligible_for_promotion?: boolean; reasons?: unknown[] };
  };
  expect(payload.promotion_gate?.status).toBe("blocked");
  expect(payload.promotion_gate?.eligible_for_promotion).toBe(false);
  expect(payload.promotion_gate?.reasons?.length).toBeGreaterThanOrEqual(4);
  await expect(page.getByRole("heading", { level: 2, name: "晋升阻断条件" })).toBeVisible();
  await expect(page.getByText("群聊候选尚未人工归并为认证项目")).toBeVisible();

  const reviewResponse = page.waitForResponse((item) =>
    /\/api\/v1\/certification-intake\/cwintake_[0-9a-f]{20}\/review$/.test(item.url())
      && item.request().method() === "GET",
  );
  await page.getByRole("link", { name: "建立试点确认草稿" }).click();
  const review = await reviewResponse;
  expect(review.ok()).toBeTruthy();
  const reviewPayload = (await review.json()) as {
    boundary?: {
      upstream_write?: boolean;
      external_write?: boolean;
      formal_project_created?: boolean;
    };
    selection_gate?: { formal_promotion_eligible?: boolean };
  };
  expect(reviewPayload.boundary?.upstream_write).toBe(false);
  expect(reviewPayload.boundary?.external_write).toBe(false);
  expect(reviewPayload.boundary?.formal_project_created).toBe(false);
  expect(reviewPayload.selection_gate?.formal_promotion_eligible).toBe(false);
  await expect(page.getByRole("heading", { level: 1, name: "试点确认草稿" })).toBeVisible();
  await expect(page.getByText("当前只是本地草稿，尚未建档")).toBeVisible();
  await expect(page.getByRole("button", { name: "保存草稿" })).toBeVisible();
  await expect(page.getByRole("button", { name: "标记为待人工确认" })).toBeVisible();
});

test("certification intake narrows pilot review by candidate-specific document coverage", async ({ page }) => {
  await openProductRoute(page, "/compliance-watch/certification-intake?document_coverage=toString");
  await expect(page.getByLabel("按证据覆盖筛选")).toHaveValue("");

  const coveredResponse = page.waitForResponse((response) =>
    response.url().includes("/api/v1/certification-intake?")
      && response.url().includes("document_coverage=specific_documents"),
  );
  await openProductRoute(
    page,
    "/compliance-watch/certification-intake?signal_strength=high&document_coverage=specific_documents",
  );
  const coveredPayload = (await (await coveredResponse).json()) as {
    items?: Array<{
      sample_count?: number;
      specific_document_count?: number;
      ready_specific_document_count?: number;
    }>;
  };
  expect(coveredPayload.items?.length).toBeGreaterThan(0);
  expect(coveredPayload.items?.every((item) => (item.specific_document_count ?? 0) > 0)).toBe(true);
  await expect(page.getByLabel("按证据覆盖筛选")).toHaveValue("specific_documents");
  await expect(page.getByText(/候选证据 · \d+ 条样本 · 特异文档 \d+\/\d+ 份可读/).first()).toBeVisible();
  await expect(page.getByText(/候选特异文档 \d+\/\d+ 份可读/).first()).toBeVisible();

  const messageOnlyResponse = page.waitForResponse((response) =>
    response.url().includes("/api/v1/certification-intake?")
      && response.url().includes("document_coverage=message_only"),
  );
  await page.getByLabel("按证据覆盖筛选").selectOption("message_only");
  const messageOnlyPayload = (await (await messageOnlyResponse).json()) as {
    items?: Array<{ specific_document_count?: number }>;
  };
  expect(messageOnlyPayload.items?.length).toBeGreaterThan(0);
  expect(messageOnlyPayload.items?.every((item) => item.specific_document_count === 0)).toBe(true);
  await expect(page.getByText(/候选特异文档 0\/0 份可读/).first()).toBeVisible();
  expect(new URL(page.url()).searchParams.get("document_coverage")).toBe("message_only");
});

test("certification intake exposes and filters local review progress", async ({ page }) => {
  const initialResponse = page.waitForResponse((response) =>
    response.url().includes("/api/v1/certification-intake?")
      && !response.url().includes("review_status=")
  );
  await openProductRoute(
    page,
    "/compliance-watch/certification-intake?review_status=toString",
  );
  await expect(page.getByLabel("按核对进度筛选")).toHaveValue("");
  const initialPayload = (await (await initialResponse).json()) as {
    total?: number;
    items?: Array<{
      review_status?: string;
      review_version?: number | null;
      review_updated_at?: string | null;
      project_id?: string | null;
    }>;
  };
  await expect(page.getByRole("columnheader", { name: "核对进度" })).toBeVisible();
  const selectedStatus = initialPayload.items?.[0]?.review_status;
  const reviewStatusLabels: Record<string, string> = {
    not_started: "未开始",
    draft: "草稿",
    ready_for_confirmation: "待人工确认",
    stale: "证据已变化",
    established: "已建立项目",
  };
  if (selectedStatus) {
    expect(reviewStatusLabels[selectedStatus]).toBeTruthy();
    const filteredResponse = page.waitForResponse((response) =>
      response.url().includes("/api/v1/certification-intake?")
        && response.url().includes(`review_status=${selectedStatus}`),
    );
    await page.getByLabel("按核对进度筛选").selectOption(selectedStatus);
    const payload = (await (await filteredResponse).json()) as typeof initialPayload;
    expect(payload.items?.length).toBeGreaterThan(0);
    expect(payload.items?.every((item) => item.review_status === selectedStatus)).toBe(true);
    if (selectedStatus === "not_started") {
      expect(payload.items?.every((item) =>
        item.review_version === null
          && item.review_updated_at === null
          && item.project_id === null,
      )).toBe(true);
    }
    if (selectedStatus === "established") {
      expect(payload.items?.every((item) => Boolean(item.project_id))).toBe(true);
    }
    await expect(page.locator(".intake-review-progress").first()).toContainText(
      reviewStatusLabels[selectedStatus],
    );
    expect(new URL(page.url()).searchParams.get("review_status")).toBe(selectedStatus);
  } else {
    expect(initialPayload.total).toBe(0);
    await expect(page.getByText("没有匹配的候选工作簇")).toBeVisible();
  }

  await page.setViewportSize({ width: 1024, height: 900 });
  expect(
    await page.locator(".intake-toolbar").evaluate((element) =>
      getComputedStyle(element).gridTemplateColumns.split(" ").length
    ),
  ).toBe(2);

  await page.setViewportSize({ width: 768, height: 900 });
  expect(
    await page.locator(".intake-toolbar").evaluate((element) =>
      getComputedStyle(element).gridTemplateColumns.split(" ").length
    ),
  ).toBe(1);
  expect(
    await page.evaluate(() =>
      document.documentElement.scrollWidth - document.documentElement.clientWidth
    ),
  ).toBe(0);

  await page.setViewportSize({ width: 390, height: 844 });
  if (selectedStatus) {
    await expect(
      page.locator(".intake-candidate-title__mobile-meta .intake-review-progress").first(),
    ).toContainText(reviewStatusLabels[selectedStatus]);
  }
  expect(
    await page.evaluate(() =>
      document.documentElement.scrollWidth - document.documentElement.clientWidth
    ),
  ).toBe(0);
});

test("certification intake opens disappeared candidates through historical review", async ({ page }) => {
  let candidateId = "";
  let candidateTitle = "";
  await page.route("**/api/v1/certification-intake?**", async (route) => {
    const response = await route.fetch();
    const payload = (await response.json()) as {
      items?: Array<{
        candidate_id: string;
        title: string;
        candidate_available?: boolean;
        review_status?: string;
        review_version?: number | null;
        review_updated_at?: string | null;
        project_id?: string | null;
      }>;
    };
    const candidate = payload.items?.[0];
    if (!candidate) throw new Error("certification intake candidate missing");
    candidateId = candidate.candidate_id;
    candidateTitle = candidate.title;
    candidate.candidate_available = false;
    candidate.review_status = "stale";
    candidate.review_version = 1;
    candidate.review_updated_at = "2026-07-26T13:30:00+08:00";
    candidate.project_id = null;
    await route.fulfill({ response, json: payload });
  });

  await openProductRoute(page, "/compliance-watch/certification-intake");
  expect(candidateId).toMatch(/^cwintake_[0-9a-f]{20}$/);
  const titleLink = page.getByRole("link", { name: candidateTitle, exact: true }).first();
  await expect(titleLink).toHaveAttribute(
    "href",
    `/compliance-watch/certification-intake/${candidateId}/review`,
  );
  await expect(
    page.getByText(
      "当前候选已从接管清单消失 · 仅回放已保存的核对记录",
      { exact: true },
    ),
  ).toBeVisible();
  await expect(
    page.getByRole("checkbox", { name: `历史候选不可比较 ${candidateTitle}` }),
  ).toBeDisabled();
  await expect(
    page.getByRole("link", { name: `回放核对记录 ${candidateTitle}` }).first(),
  ).toHaveAttribute(
    "href",
    `/compliance-watch/certification-intake/${candidateId}/review`,
  );

  const reviewResponse = page.waitForResponse((response) =>
    response.url().endsWith(`/api/v1/certification-intake/${candidateId}/review`)
      && response.request().method() === "GET"
  );
  await titleLink.click();
  expect((await reviewResponse).ok()).toBeTruthy();
  await expect(page).toHaveURL(
    new RegExp(`/compliance-watch/certification-intake/${candidateId}/review$`),
  );
  await expect(page.getByRole("heading", { level: 1, name: "试点确认草稿" })).toBeVisible();
});

test("certification intake updates guidance after a formal project exists", async ({ page }) => {
  await page.route("**/api/v1/certification-intake?**", async (route) => {
    const response = await route.fetch();
    const payload = (await response.json()) as {
      summary?: { formal_projects?: number };
    };
    if (!payload.summary) throw new Error("certification intake summary missing");
    payload.summary.formal_projects = 1;
    await route.fulfill({ response, json: payload });
  });

  await openProductRoute(page, "/compliance-watch/certification-intake");
  const projectSummary = page.locator(".intake-summary--gate");
  await expect(projectSummary).toContainText("正式项目");
  await expect(projectSummary).toContainText("1");
  await expect(projectSummary).toContainText("已由人工确认建档");
  await expect(page.getByText("已建立 1 个正式项目，继续核对剩余候选")).toBeVisible();
  await expect(page.getByText("还需要选择并确认首个真实项目")).toHaveCount(0);
  await expect(page.getByText("人工确认前保持 0")).toHaveCount(0);
});

test("certification intake exposes a transparent reversible first review scope", async ({ page }) => {
  await openProductRoute(page, "/compliance-watch/certification-intake");
  const scope = page.getByLabel("首批人工核对范围");
  await expect(scope.getByText("固定条件：高信号 + 有候选特异文档。高信号只表示规则命中强度；这里不评分、不推荐，也不判断项目适用性。")).toBeVisible();

  const scopedResponse = page.waitForResponse((response) =>
    response.url().includes("/api/v1/certification-intake?")
      && response.url().includes("signal_strength=high")
      && response.url().includes("document_coverage=specific_documents"),
  );
  const scopeButton = page.getByRole("button", { name: "查看首批人工核对范围" });
  await scopeButton.click();
  const scopedPayload = (await (await scopedResponse).json()) as {
    total?: number;
    items?: Array<{ signal_strength?: string; specific_document_count?: number }>;
  };
  expect(scopedPayload.items?.length).toBeGreaterThan(0);
  expect(scopedPayload.items?.every((item) =>
    item.signal_strength === "high" && (item.specific_document_count ?? 0) > 0,
  )).toBe(true);
  await expect(page.getByRole("button", { name: "撤销这组条件" })).toHaveAttribute("aria-pressed", "true");
  await expect(scope.getByText(`当前范围 ${scopedPayload.total} 个`)).toBeVisible();
  await expect(page.getByLabel("按信号强度筛选")).toHaveValue("high");
  await expect(page.getByLabel("按证据覆盖筛选")).toHaveValue("specific_documents");
  expect(new URL(page.url()).searchParams.get("signal_strength")).toBe("high");
  expect(new URL(page.url()).searchParams.get("document_coverage")).toBe("specific_documents");

  const resetResponse = page.waitForResponse((response) => {
    if (!response.url().includes("/api/v1/certification-intake?")) return false;
    const search = new URL(response.url()).searchParams;
    return !search.has("signal_strength") && !search.has("document_coverage");
  });
  await page.getByRole("button", { name: "撤销这组条件" }).click();
  expect((await resetResponse).ok()).toBeTruthy();
  await expect(page.getByRole("button", { name: "查看首批人工核对范围" })).toHaveAttribute("aria-pressed", "false");
  expect(new URL(page.url()).searchParams.get("signal_strength")).toBeNull();
  expect(new URL(page.url()).searchParams.get("document_coverage")).toBeNull();
});

test("certification intake compares only explicitly selected candidate evidence", async ({ page }) => {
  await openProductRoute(
    page,
    "/compliance-watch/certification-intake?compare=..%2F..%2Fprivate%2Ccwintake_invalid",
  );
  await expect(page.locator(".intake-compare-panel")).toHaveCount(0);

  await openProductRoute(page, "/compliance-watch/certification-intake?signal_strength=high");
  const checkboxes = page.locator('.intake-table tbody input[type="checkbox"]');
  expect(await checkboxes.count()).toBeGreaterThanOrEqual(4);

  const firstDetailResponse = page.waitForResponse((response) =>
    /\/api\/v1\/certification-intake\/cwintake_[0-9a-f]{20}$/.test(response.url()),
  );
  await checkboxes.nth(0).click();
  const firstDetail = await firstDetailResponse;
  expect(firstDetail.ok()).toBeTruthy();
  const firstCandidateId = firstDetail.url().match(/(cwintake_[0-9a-f]{20})$/)?.[1];
  expect(firstCandidateId).toBeTruthy();
  const firstDetailPayload = (await firstDetail.json()) as {
    related_documents?: Array<{ title?: string; updated_at?: string | null; source_url?: string | null }>;
  };
  await expect(page.locator(".intake-compare-card")).toHaveCount(1);
  const firstDocumentSection = page.locator(".intake-compare-card__documents").first();
  await expect(firstDocumentSection).toBeVisible();
  const firstDocuments = firstDetailPayload.related_documents ?? [];
  if (firstDocuments.length) {
    await expect(firstDocumentSection.locator("li")).toHaveCount(Math.min(2, firstDocuments.length));
    await expect(firstDocumentSection.getByText(firstDocuments[0].title ?? "", { exact: true })).toBeVisible();
    const firstDocumentFreshness = firstDocuments[0].updated_at
      ? `更新于 ${firstDocuments[0].updated_at.slice(0, 10)}`
      : "更新时间待核对";
    await expect(firstDocumentSection.getByText(new RegExp(`${firstDocumentFreshness} · 资料 1/${firstDocuments.length}`))).toBeVisible();
  } else {
    await expect(firstDocumentSection.getByText("未发现候选特异文档；这不表示原始资料不存在。")).toBeVisible();
  }
  await expect(page.locator(".intake-compare-grid")).toHaveClass(/intake-compare-grid--1/);
  expect(
    await page.locator(".intake-compare-grid").evaluate((element) =>
      getComputedStyle(element).gridTemplateColumns.split(" ").length,
    ),
  ).toBe(1);
  await page.route(
    `**/api/v1/certification-intake/${firstCandidateId}`,
    async (route) => route.fulfill({
      status: 404,
      contentType: "application/json",
      body: JSON.stringify({ detail: "candidate no longer available" }),
    }),
  );
  await checkboxes.nth(1).click();
  await expect(page.getByRole("heading", { level: 2, name: "试点候选比较" })).toBeVisible();
  await expect(page.locator(".intake-compare-card")).toHaveCount(1);
  await expect(page.getByText(
    "1 个所选候选已无法从当前清单读取；其余候选仍可比较，历史项请从核对记录回放。",
    { exact: true },
  )).toBeVisible();
  await expect(page.locator(".intake-compare-grid")).toHaveClass(/intake-compare-grid--1/);
  expect(
    await page.locator(".intake-compare-grid").evaluate((element) =>
      getComputedStyle(element).gridTemplateColumns.split(" ").length,
    ),
  ).toBe(1);
  expect(new URL(page.url()).searchParams.get("compare")?.split(",")).toHaveLength(2);
  await expect(page.getByText("只比较候选证据覆盖与活跃度，不生成综合分、不自动推荐，也不改变任何业务状态。")).toBeVisible();

  await page.unroute(`**/api/v1/certification-intake/${firstCandidateId}`);
  await checkboxes.nth(2).click();
  await expect(page.locator(".intake-compare-card")).toHaveCount(3);
  await expect(page.locator(".intake-compare-grid")).toHaveClass(/intake-compare-grid--3/);
  expect(
    await page.locator(".intake-compare-grid").evaluate((element) =>
      getComputedStyle(element).gridTemplateColumns.split(" ").length,
    ),
  ).toBe(3);
  await expect(page.locator(".intake-compare-card__documents")).toHaveCount(3);
  await expect(checkboxes.nth(3)).toBeDisabled();
  await expect(page.getByRole("link", { name: "查看证据" })).toHaveCount(3);
  await expect(page.getByRole("link", { name: "准备试点草稿" })).toHaveCount(3);

  await page.getByRole("button", { name: /^移出比较 / }).first().click();
  await expect(page.locator(".intake-compare-card")).toHaveCount(2);
  expect(new URL(page.url()).searchParams.get("compare")?.split(",")).toHaveLength(2);
});

test("certification project control shows the real empty ledger without implying approval", async ({ page }) => {
  const listingResponse = page.waitForResponse((response) =>
    response.url().endsWith("/api/v1/certification-projects"),
  );
  await openProductRoute(page, "/compliance-watch/projects");
  const response = await listingResponse;
  expect(response.ok()).toBeTruthy();
  const payload = (await response.json()) as {
    total?: number;
    summary?: { pending_gates?: number; pending_signoffs?: number; open_risks?: number };
    boundary?: { external_write?: boolean; automatic_gate_approval?: boolean };
  };
  expect(payload.total).toBe(0);
  expect(payload.summary?.pending_gates).toBe(0);
  expect(payload.summary?.pending_signoffs).toBe(0);
  expect(payload.summary?.open_risks).toBe(0);
  expect(payload.boundary?.external_write).toBe(false);
  expect(payload.boundary?.automatic_gate_approval).toBe(false);
  await expect(page.getByRole("heading", { level: 1, name: "认证项目" })).toBeVisible();
  await expect(page.getByText("建档不等于技术放行")).toBeVisible();
  await expect(page.getByText("尚无已确认的认证项目")).toBeVisible();
});

test("explicit pilot confirmation creates only a local fail-closed project skeleton", async ({ page }) => {
  const candidateId = "cwintake_eeeeeeeeeeeeeeeeeeee";
  const projectId = "cwproject_ffffffffffffffffffff";
  const snapshotHash = "a".repeat(64);
  const checklistTemplateId = "cwchecktpl_11111111111111111111";
  const checklistTemplateVersionId = "cwchecktplv_22222222222222222222";
  const checklistTemplate = {
    template_id: checklistTemplateId,
    template_version_id: checklistTemplateVersionId,
    version_no: 1,
    origin_draft_id: "cwcheckdraft_33333333333333333333",
    review_id: "cwcheckreview_44444444444444444444",
    source_asset_id: "cwcheckasset_55555555555555555555",
    source_asset_title: "3.0 DVT 试产 Checklist",
    title: "DVT 送测准备固定模板",
    purpose: "用于项目责任人核对 DVT 送测前的最小准备范围。",
    intended_stage: "DVT",
    scope_note: "只适用于人工核对后的当前项目，不代表测试或放行完成。",
    maintainer_role: "认证运营与专业责任人",
    item_count: 2,
    content_hash: "b".repeat(64),
    status: "published",
    published_by: "Template reviewer",
    publisher_role: "认证模板责任人",
    publication_reason: "已核对固定模板用途、范围和检查项，允许发布。",
    published_at: "2026-07-17T06:00:00+08:00",
  };
  const checklistItems = [
    {
      source_item_id: "cwcheckitem_66666666666666666666",
      source_position: 1,
      domain: "整机",
      module: "送测准备",
      check_item: "核对送测样机和受控资料版本。",
    },
    {
      source_item_id: "cwcheckitem_77777777777777777777",
      source_position: 2,
      domain: "EMC",
      module: "测试条件",
      check_item: "核对测试模式和最差工况依据。",
    },
  ];
  const projectDetail = {
    project: {
      project_id: projectId,
      source_candidate_id: candidateId,
      source_review_version: 3,
      candidate_snapshot_hash: snapshotHash,
      status: "active",
      product: "Verified product family",
      product_models: ["Model A"],
      target_markets: ["EU"],
      reported_gate: "G1",
      project_owner: "Confirmed owner",
      evidence_scope: "Checked linked source scope.",
      evidence_status: "scope_confirmed",
      confirmed_by: "Local confirmer",
      confirmation_reason: "Create the verified pilot control record",
      current_version: 1,
      created_at: "2026-07-16T10:00:00+08:00",
      updated_at: "2026-07-16T10:00:00+08:00",
    },
    gates: ["G0", "G1", "G2", "G3", "G4", "G5", "G6"].map((gate) => ({
      project_id: projectId,
      gate_code: gate,
      gate_label: `${gate} gate`,
      process_status: "not_started",
      technical_status: "unassessed",
      evidence_status: "missing",
      decision_status: "pending",
      decided_by: "",
      decision_reason: "",
      decided_at: "",
      updated_at: "2026-07-16T10:00:00+08:00",
    })),
    technical_signoffs: Array.from({ length: 9 }, (_, index) => ({
      project_id: projectId,
      signoff_code: `signoff_${index + 1}`,
      signoff_label: `Technical signoff ${index + 1}`,
      status: "unassigned",
      signer: "",
      professional_role: "",
      backup_signer: "",
      conclusion: "",
      evidence_count: 0,
      signed_at: "",
      updated_at: "2026-07-16T10:00:00+08:00",
      capability_coverage: null,
    })),
    signoff_capability_coverage_summary: {
      total_signoffs: 9,
      assessed: 0,
      unassessed: 9,
      internal_covered: 0,
      external_support_required: 0,
      capability_gap: 0,
      stale: 0,
    },
    open_risks: [],
    closed_risks: [],
    work_items: [],
    work_plan_summary: {
      total: 0,
      open: 0,
      planned: 0,
      in_progress: 0,
      blocked: 0,
      ready_for_review: 0,
      completed: 0,
      cancelled: 0,
      overdue: 0,
      next_action_item_id: null,
    },
    nonconformities: [],
    nonconformity_summary: {
      total: 0,
      open: 0,
      analysis_in_progress: 0,
      corrective_action_in_progress: 0,
      verification_pending: 0,
      closed: 0,
      overdue: 0,
    },
    test_plans: [],
    test_execution_summary: {
      total_plans: 0,
      open_plans: 0,
      scheduled_or_running_plans: 0,
      closed_plans: 0,
      stale_plan_bindings: 0,
      total_runs: 0,
      active_runs: 0,
      completed_runs: 0,
      failed_or_partial_runs: 0,
    },
    project_evidence: [],
    structured_record_evidence: [{
      snapshot_id: "cwrowsnap_22222222222222222222",
      source_id: "cwstruct_11111111111111111111",
      source_display_name: "Verified project risk register",
      source_kind: "bitable",
      source_version_no: 1,
      semantic_mapping_version: 1,
      record_ref: "cwrecord_33333333333333333333",
      evidence_status: "confirmed",
      cells: [{
        source_field: "Project",
        normalized_fields: ["project"],
        display_value: "Project Alpha",
        value_state: "present",
      }],
      created_at: "2026-07-16T09:55:00+08:00",
      superseded_by_snapshot_id: null,
      is_current: true,
      eligible_for_review: true,
      decision_state: "pending",
      review: null,
      review_versions: [],
    }],
    structured_record_evidence_summary: {
      total: 1,
      pending: 1,
      adopted: 0,
      rejected: 0,
      superseded: 0,
      truncated: false,
    },
    configuration_baselines: [],
    configuration_baseline_summary: {
      total: 0,
      draft: 0,
      ready_for_review: 0,
      stale_or_partial: 0,
      pending_technical_review: 0,
      accepted_current: 0,
      rejected_current: 0,
      review_stale: 0,
      controlled_artifact_refs: 0,
      baselines_with_controlled_artifacts: 0,
      version_transitions: 0,
      assessed_transitions: 0,
      pending_current_transition: 0,
      current_followup_required: 0,
      signoff_support_mappings: 0,
      current_signoff_supports: 0,
      current_signoff_non_supports: 0,
      current_signoff_followups: 0,
      signoff_support_stale: 0,
    },
    project_checklists: [],
    project_checklist_summary: {
      total: 0,
      total_items: 0,
    },
    source_review: {
      candidate_id: candidateId,
      review_version: 3,
      candidate_snapshot_hash: snapshotHash,
      evidence_scope: "Checked linked source scope.",
    },
    boundary: {
      upstream_write: false,
      external_write: false,
      reported_gate_is_approval: false,
      any_gate_approved: false,
      any_technical_signoff_completed: false,
      project_evidence_does_not_approve_gate: true,
      record_evidence_project_scope_only: true,
      record_evidence_control_use_enabled: false,
      configuration_baseline_draft_only: true,
      configuration_baseline_automatic_extraction: false,
      configuration_baseline_technical_release: false,
      configuration_baseline_control_use_enabled: false,
      configuration_baseline_technical_review_available: true,
      configuration_baseline_review_is_control_signoff: false,
      configuration_baseline_review_identity_verified: false,
      configuration_baseline_controlled_artifacts_version_bound: true,
      configuration_baseline_artifacts_complete_signoff: false,
      configuration_baseline_change_assessment_manual: true,
      configuration_baseline_change_assessment_is_signoff: false,
      configuration_baseline_change_assessment_auto_diff: false,
      configuration_baseline_signoff_support_manual: true,
      configuration_baseline_signoff_support_completes_signoff: false,
      configuration_baseline_signoff_support_approves_gate: false,
      configuration_baseline_signoff_support_identity_verified: false,
      signoff_capability_coverage_manual: true,
      signoff_capability_coverage_completes_signoff: false,
      signoff_capability_coverage_approves_gate: false,
      signoff_capability_coverage_external_outreach: false,
      work_plan_manual_only: true,
      work_plan_creates_external_tasks: false,
      work_item_completion_approves_gate: false,
      work_item_completion_completes_signoff: false,
      test_execution_manual_only: true,
      test_result_creates_nonconformity: false,
      test_result_approves_gate: false,
      test_result_completes_signoff: false,
      test_execution_external_write: false,
      project_checklist_version_locked: true,
      project_checklist_execution_enabled: true,
      project_checklist_execution_manual_only: true,
      project_checklist_execution_completion_approves_gate: false,
      project_checklist_creates_risk: false,
      project_checklist_creates_nonconformity: false,
      project_checklist_completes_signoff: false,
      project_checklist_approves_gate: false,
    },
  };
  const evidenceDetail = {
    ...projectDetail,
    project: {
      ...projectDetail.project,
      updated_at: "2026-07-16T10:05:00+08:00",
    },
    project_evidence: [{
      evidence_link_id: "cwevidence_33333333333333333333",
      project_id: projectId,
      object_type: "project",
      object_key: "scope",
      source_kind: "knowledge",
      source_ref: "cwsearch_44444444444444444444",
      source_url: null,
      source_version: "2026-07-16T09:45:00+08:00",
      label: "Verified knowledge evidence",
      evidence_status: "candidate",
      note: "定位：EMC / sample",
      added_by: "Evidence reviewer",
      reason: "Bind the reviewed knowledge lead",
      created_at: "2026-07-16T10:05:00+08:00",
      updated_at: "2026-07-16T10:05:00+08:00",
    }],
  };
  const recordReviewedDetail = {
    ...evidenceDetail,
    project: {
      ...evidenceDetail.project,
      updated_at: "2026-07-16T10:06:00+08:00",
    },
    structured_record_evidence: [{
      ...projectDetail.structured_record_evidence[0],
      decision_state: "adopted",
      review: {
        review_id: "cwprojrec_44444444444444444444",
        project_id: projectId,
        snapshot_id: "cwrowsnap_22222222222222222222",
        disposition: "adopted",
        scope_note: "Use this record only for the reviewed project scope.",
        reviewed_by: "Evidence reviewer",
        reason: "Adopt the reviewed record snapshot",
        current_version: 1,
        created_at: "2026-07-16T10:06:00+08:00",
        updated_at: "2026-07-16T10:06:00+08:00",
      },
      review_versions: [{
        version_id: "cwprojrecv_55555555555555555555",
        review_id: "cwprojrec_44444444444444444444",
        project_id: projectId,
        snapshot_id: "cwrowsnap_22222222222222222222",
        version_no: 1,
        disposition: "adopted",
        scope_note: "Use this record only for the reviewed project scope.",
        reviewed_by: "Evidence reviewer",
        reason: "Adopt the reviewed record snapshot",
        created_at: "2026-07-16T10:06:00+08:00",
      }],
    }],
    structured_record_evidence_summary: {
      total: 1,
      pending: 0,
      adopted: 1,
      rejected: 0,
      superseded: 0,
      truncated: false,
    },
  };
  const mockRisk = {
    risk_id: "cwrisk_11111111111111111111",
    project_id: projectId,
    title: "Verified project evidence gap",
    fact_pattern: "A required source review is still open for the project milestone.",
    impact: "The milestone may move.",
    severity: "high",
    status: "open",
    owner: "Project coordinator",
    next_action: "Complete the source review.",
    due_date: "",
    escalation_trigger: "Escalate if the review remains open.",
    evidence_status: "candidate",
    reported_by: "Project coordinator",
    reason: "Record the manually verified project risk",
    created_at: "2026-07-16T10:10:00+08:00",
    updated_at: "2026-07-16T10:10:00+08:00",
    evidence_refs: [],
    transition_history: [],
  };
  const riskDetail = { ...projectDetail, open_risks: [mockRisk] };
  const escalatedDetail = {
    ...projectDetail,
    open_risks: [{
      ...mockRisk,
      status: "escalated",
      updated_at: "2026-07-16T10:11:00+08:00",
      transition_history: [{
        transition_id: "cwrisktransition_22222222222222222222",
        project_id: projectId,
        risk_id: mockRisk.risk_id,
        action: "escalate",
        from_status: "open",
        to_status: "escalated",
        summary: "Escalate after the documented trigger was reached.",
        evidence_refs: [],
        actor: "Project coordinator",
        reason: "Escalate the verified schedule risk",
        created_at: "2026-07-16T10:11:00+08:00",
      }],
    }],
  };
  let currentProjectDetail: any = projectDetail;
  let workPlanSubmission: Record<string, any> | null = null;
  let capabilityCoverageSubmission: Record<string, any> | null = null;
  let evidencePostCount = 0;
  let checklistTemplateListGetCount = 0;
  let checklistPostCount = 0;
  let checklistSubmission: Record<string, any> | null = null;
  let checklistExpectedProjectUpdatedAt = "";
  let checklistExecutionSubmission: Record<string, any> | null = null;
  let checklistRetrospectiveSubmission: Record<string, any> | null = null;
  let currentChecklistDetail: any = null;
  const duplicatePairId = "cwduppair_66666666666666666666";
  const duplicatePairFingerprint = "6".repeat(64);
  const duplicateRightSnapshotId = "cwrowsnap_77777777777777777777";
  let duplicateUpdatedAt = "";
  let duplicateResolution: Record<string, unknown> | null = null;
  let duplicateResolutionVersions: Array<Record<string, unknown>> = [];
  const duplicatePairBase = {
    pair_id: duplicatePairId,
    pair_fingerprint: duplicatePairFingerprint,
    shared_fields: ["project"],
    left: {
      snapshot_id: projectDetail.structured_record_evidence[0].snapshot_id,
      source_id: projectDetail.structured_record_evidence[0].source_id,
      source_display_name: "Verified project risk register",
      source_kind: "bitable",
      source_version_no: 1,
      semantic_mapping_version: 1,
      evidence_status: "confirmed",
      cells: projectDetail.structured_record_evidence[0].cells,
      created_at: "2026-07-16T09:55:00+08:00",
      project_review_version: 1,
    },
    right: {
      snapshot_id: duplicateRightSnapshotId,
      source_id: "cwstruct_88888888888888888888",
      source_display_name: "Verified sample requirement register",
      source_kind: "bitable",
      source_version_no: 2,
      semantic_mapping_version: 1,
      evidence_status: "confirmed",
      cells: [{
        source_field: "项目名称",
        normalized_fields: ["project"],
        display_value: "PROJECT ALPHA",
        value_state: "present",
      }],
      created_at: "2026-07-16T09:56:00+08:00",
      project_review_version: 1,
    },
  };
  const duplicatePayload = () => {
    const decisionState = (duplicateResolution?.decision as string | undefined) ?? "pending";
    return {
      project: {
        ...currentProjectDetail.project,
        updated_at: duplicateUpdatedAt || currentProjectDetail.project.updated_at,
      },
      items: [{
        ...duplicatePairBase,
        decision_state: decisionState,
        resolution: duplicateResolution,
        resolution_versions: duplicateResolutionVersions,
      }],
      historical_resolutions: [],
      summary: {
        total_pairs: 1,
        visible_pairs: 1,
        pending: decisionState === "pending" ? 1 : 0,
        same_object: decisionState === "same_object" ? 1 : 0,
        different_objects: decisionState === "different_objects" ? 1 : 0,
        needs_followup: decisionState === "needs_followup" ? 1 : 0,
        historical: 0,
        truncated: false,
      },
      boundary: {
        candidate_matching_only: true,
        automatic_merge: false,
        snapshot_mutation: false,
        control_evidence_enabled: false,
        upstream_write: false,
        external_write: false,
      },
    };
  };
  const configurationBaselineId = "cwbase_cccccccccccccccccccc";
  const configurationSubmissions: Array<Record<string, any>> = [];
  const configurationVersions: Array<Record<string, any>> = [];
  const configurationChangeAssessments: Array<Record<string, any>> = [];
  const configurationSignoffSupports: Array<Record<string, any>> = [];
  let configurationTechnicalReview: Record<string, any> | null = null;
  const testPlanId = "cwtestplan_10101010101010101010";
  const testRunId = "cwtestrun_20202020202020202020";
  const testPlanSubmissions: Array<Record<string, any>> = [];
  const testRunSubmissions: Array<Record<string, any>> = [];
  const testPlanVersions: Array<Record<string, any>> = [];
  const testRunVersions: Array<Record<string, any>> = [];
  let currentTestPlan: Record<string, any> | null = null;
  let currentTestRun: Record<string, any> | null = null;
  const attachTestExecution = (updatedAt: string) => {
    if (currentTestPlan) currentTestPlan.runs = currentTestRun ? [currentTestRun] : [];
    currentProjectDetail = {
      ...currentProjectDetail,
      project: { ...currentProjectDetail.project, updated_at: updatedAt },
      test_plans: currentTestPlan ? [currentTestPlan] : [],
      test_execution_summary: {
        total_plans: currentTestPlan ? 1 : 0,
        open_plans: currentTestPlan && !["closed", "cancelled"].includes(currentTestPlan.status) ? 1 : 0,
        scheduled_or_running_plans: currentTestPlan && ["scheduled", "in_execution"].includes(currentTestPlan.status) ? 1 : 0,
        closed_plans: currentTestPlan?.status === "closed" ? 1 : 0,
        stale_plan_bindings: 0,
        total_runs: currentTestRun ? 1 : 0,
        active_runs: currentTestRun?.status === "in_progress" ? 1 : 0,
        completed_runs: currentTestRun?.status === "completed" ? 1 : 0,
        failed_or_partial_runs: currentTestRun?.status === "completed" && ["fail", "partial"].includes(currentTestRun.result) ? 1 : 0,
      },
    };
    return currentProjectDetail;
  };
  const saveConfigurationBaseline = (body: Record<string, any>) => {
    const versionNo = configurationVersions.length + 1;
    const updatedAt = versionNo === 1
      ? "2026-07-16T10:07:00+08:00"
      : "2026-07-16T10:08:00+08:00";
    const version = {
      version_id: `cwbasev_${String(versionNo).repeat(20)}`,
      baseline_id: configurationBaselineId,
      project_id: projectId,
      version_no: versionNo,
      baseline_name: body.baseline_name,
      model_scope: body.model_scope,
      review_status: body.review_status,
      items: (body.items as Array<Record<string, any>>).map((item, index) => ({
        item_id: `cwbaseitem_${String(index + 1).repeat(20)}`,
        category: item.category,
        item_name: item.item_name,
        declared_value: item.declared_value,
        note: item.note,
        snapshot_refs: (item.snapshot_ids as string[]).map((snapshotId) => ({
          snapshot_id: snapshotId,
          source_id: projectDetail.structured_record_evidence[0].source_id,
          source_display_name: projectDetail.structured_record_evidence[0].source_display_name,
          created_at: projectDetail.structured_record_evidence[0].created_at,
          is_current: true,
          project_disposition: "adopted",
          eligible: true,
        })),
      })),
      controlled_artifacts: (body.controlled_artifacts as Array<Record<string, any>>).map(
        (artifact, index) => ({
          artifact_ref_id: `cwbaseartifact_${String(index + 1).repeat(20)}`,
          version_id: `cwbasev_${String(versionNo).repeat(20)}`,
          artifact_kind: artifact.artifact_kind,
          document_title: artifact.document_title,
          document_identifier: artifact.document_identifier,
          revision: artifact.revision,
          source_url: artifact.source_url,
          evidence_status: artifact.evidence_status,
          applicability_note: artifact.applicability_note,
          created_at: updatedAt,
        }),
      ),
      content_hash: String(versionNo).repeat(64),
      changed_by: body.actor,
      reason: body.reason,
      created_at: updatedAt,
      evidence_state: (body.items as Array<Record<string, any>>).some(
        (item) => (item.snapshot_ids as string[]).length > 0,
      ) ? "ready" : "unlinked",
      controlled_artifact_state: (body.controlled_artifacts as Array<Record<string, any>>).length > 0 &&
        (body.controlled_artifacts as Array<Record<string, any>>).every(
          (artifact) => artifact.evidence_status === "confirmed",
        ) ? "ready" : (body.controlled_artifacts as Array<Record<string, any>>).length ? "partial" : "unlinked",
    };
    configurationVersions.unshift(version);
    const currentChangeAssessment = configurationChangeAssessments.find(
      (assessment) => assessment.to_version_no === versionNo,
    ) ?? null;
    const detail = {
      ...recordReviewedDetail,
      project: { ...recordReviewedDetail.project, updated_at: updatedAt },
      configuration_baselines: [{
        ...version,
        current_version: versionNo,
        updated_at: updatedAt,
        versions: [...configurationVersions],
        technical_review: configurationTechnicalReview,
        change_assessments: [...configurationChangeAssessments],
        current_change_assessment: currentChangeAssessment,
        signoff_supports: [...configurationSignoffSupports],
      }],
      configuration_baseline_summary: {
        total: 1,
        draft: body.review_status === "draft" ? 1 : 0,
        ready_for_review: body.review_status === "ready_for_review" ? 1 : 0,
        stale_or_partial: 0,
        pending_technical_review: body.review_status === "ready_for_review" ? 1 : 0,
        accepted_current: 0,
        rejected_current: 0,
        review_stale: 0,
        controlled_artifact_refs: body.controlled_artifacts.length,
        baselines_with_controlled_artifacts: body.controlled_artifacts.length ? 1 : 0,
        version_transitions: Math.max(0, versionNo - 1),
        assessed_transitions: configurationChangeAssessments.length,
        pending_current_transition: versionNo > 1 && !currentChangeAssessment ? 1 : 0,
        current_followup_required: currentChangeAssessment &&
          currentChangeAssessment.impact_disposition !== "no_identified_impact" ? 1 : 0,
        signoff_support_mappings: configurationSignoffSupports.length,
        current_signoff_supports: configurationSignoffSupports.filter(
          (support) => support.binding_state === "current" && support.support_disposition === "supports",
        ).length,
        current_signoff_non_supports: configurationSignoffSupports.filter(
          (support) => support.binding_state === "current" && support.support_disposition === "does_not_support",
        ).length,
        current_signoff_followups: configurationSignoffSupports.filter(
          (support) => support.binding_state === "current" && support.support_disposition === "needs_followup",
        ).length,
        signoff_support_stale: configurationSignoffSupports.filter(
          (support) => support.binding_state === "stale",
        ).length,
      },
    };
    currentProjectDetail = detail;
    return detail;
  };

  await page.route(`**/api/v1/certification-intake/${candidateId}/review`, async (route) => {
    await route.fulfill({
      json: {
        candidate: {
          candidate_id: candidateId,
          title: "Verified pilot candidate",
          dominant_category: "emc",
          signal_strength: "high",
          evidence_status: "candidate",
          hit_count: 4,
          hit_count_30d: 2,
          latest_hit: "2026-07-16T09:00:00+08:00",
          category_counts: { emc: 4 },
          matched_terms: ["EMC"],
          promotion_status: "blocked",
        },
        candidate_snapshot_hash: snapshotHash,
        coverage: { status: "candidate_only", upstream_health: "critical" },
        review: {
          candidate_id: candidateId,
          candidate_snapshot_hash: snapshotHash,
          status: "ready_for_confirmation",
          product: "Verified product family",
          product_models: ["Model A"],
          target_markets: ["EU"],
          current_gate: "G1",
          evidence_scope: "Checked linked source scope.",
          project_owner: "Confirmed owner",
          reviewer: "Local confirmer",
          reason: "Complete verified pilot scope",
          current_version: 3,
          created_at: "2026-07-16T09:00:00+08:00",
          updated_at: "2026-07-16T09:30:00+08:00",
        },
        versions: [],
        selection_gate: {
          status: "ready_for_confirmation",
          ready_for_confirmation: true,
          missing_fields: [],
          formal_promotion_eligible: false,
          local_project_establishment_eligible: true,
          promotion_blockers: [
            { code: "human_confirmation_required", label: "试点仍需人工确认" },
            { code: "technical_signoff_missing", label: "九个技术签字点尚未完成" },
            { code: "upstream_health_gate", label: "上游健康门未通过" },
          ],
        },
        boundary: {
          upstream_write: false,
          external_write: false,
          formal_project_created: false,
          project_id: null,
        },
      },
    });
  });
  await page.route(
    `**/api/v1/certification-intake/${candidateId}/establish-project`,
    async (route) => route.fulfill({ json: projectDetail }),
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}`,
    async (route) => route.fulfill({ json: currentProjectDetail }),
  );
  await page.route("**/api/v1/checklist-templates**", async (route) => {
    checklistTemplateListGetCount += 1;
    await route.fulfill({
      json: {
        items: [checklistTemplate],
        total: 1,
        limit: 50,
        offset: 0,
        boundary: {
          local_private_template: true,
          published_version_fixed: true,
          source_original_modified: false,
          project_copy_created: false,
          execution_enabled: false,
          technical_signoff_completed: false,
          gate_approved: false,
          upstream_write: false,
          external_write: false,
        },
      },
    });
  });
  await page.route(
    `**/api/v1/certification-projects/${projectId}/checklists`,
    async (route) => {
      checklistPostCount += 1;
      checklistSubmission = route.request().postDataJSON() as Record<string, any>;
      checklistExpectedProjectUpdatedAt = currentProjectDetail.project.updated_at;
      const createdAt = "2026-07-16T10:15:00+08:00";
      const projectChecklist = {
        project_checklist_id: "cwprojcheck_88888888888888888888",
        project_id: projectId,
        template_id: checklistTemplateId,
        template_version_id: checklistTemplateVersionId,
        template_version_no: 1,
        template_content_hash: checklistTemplate.content_hash,
        source_asset_id: checklistTemplate.source_asset_id,
        source_asset_title: checklistTemplate.source_asset_title,
        title: checklistTemplate.title,
        purpose: checklistTemplate.purpose,
        intended_stage: checklistTemplate.intended_stage,
        scope_note: checklistTemplate.scope_note,
        maintainer_role: checklistTemplate.maintainer_role,
        item_count: checklistItems.length,
        items: checklistItems,
        created_by: checklistSubmission.actor,
        reason: checklistSubmission.reason,
        created_at: createdAt,
        version_locked: true,
      };
      currentProjectDetail = {
        ...currentProjectDetail,
        project: { ...currentProjectDetail.project, updated_at: createdAt },
        project_checklists: [projectChecklist],
        project_checklist_summary: { total: 1, total_items: checklistItems.length },
      };
      currentChecklistDetail = {
        project_checklist: projectChecklist,
        project_status: "active",
        project_updated_at: createdAt,
        executions: [],
        retrospective_suggestions: [],
        execution_summary: {
          total_items: checklistItems.length,
          recorded: 0,
          not_started: 0,
          in_progress: 0,
          blocked: 0,
          completed: 0,
          not_applicable: 0,
          unrecorded: checklistItems.length,
          open_deviations: 0,
          retrospective_suggestions: 0,
          approved_retrospective_suggestions: 0,
        },
        boundary: {
          copy_snapshot_immutable: true,
          execution_manual_only: true,
          object_evidence_https_only: true,
          automatic_risk_creation: false,
          automatic_nonconformity_creation: false,
          automatic_signoff_completion: false,
          automatic_gate_approval: false,
          upstream_write: false,
          external_write: false,
        },
      };
      await route.fulfill({ json: currentProjectDetail });
    },
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/checklists/cwprojcheck_88888888888888888888`,
    async (route) => route.fulfill({ json: currentChecklistDetail }),
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/checklists/cwprojcheck_88888888888888888888/items/${checklistItems[0].source_item_id}/execution`,
    async (route) => {
      const payload = route.request().postDataJSON() as Record<string, any>;
      checklistExecutionSubmission = payload;
      const previous = currentChecklistDetail.executions[0] ?? null;
      const versionNo = previous ? previous.current_version + 1 : 1;
      const updatedAt = versionNo === 1
        ? "2026-07-16T10:16:00+08:00"
        : "2026-07-16T10:17:00+08:00";
      const version = {
        execution_version_id: versionNo === 1
          ? "cwcheckexecv_99999999999999999999"
          : "cwcheckexecv_88888888888888888888",
        execution_id: "cwcheckexec_99999999999999999999",
        project_checklist_id: "cwprojcheck_88888888888888888888",
        project_id: projectId,
        source_item_id: checklistItems[0].source_item_id,
        source_position: checklistItems[0].source_position,
        version_no: versionNo,
        owner: payload.owner,
        planned_date: payload.planned_date,
        status: payload.status,
        execution_note: payload.execution_note,
        deviation_status: payload.deviation_status,
        deviation_summary: payload.deviation_summary,
        evidence_refs: payload.evidence_refs,
        content_hash: String(10 - versionNo).repeat(64),
        changed_by: payload.actor,
        reason: payload.reason,
        created_at: updatedAt,
      };
      const secondExecutionVersion = {
        execution_version_id: "cwcheckexecv_77777777777777777777",
        execution_id: "cwcheckexec_77777777777777777777",
        project_checklist_id: "cwprojcheck_88888888888888888888",
        project_id: projectId,
        source_item_id: checklistItems[1].source_item_id,
        source_position: checklistItems[1].source_position,
        version_no: 1,
        owner: "EMC reviewer",
        planned_date: "2026-08-09",
        status: "completed",
        execution_note: "The test mode and worst-case rationale were reviewed.",
        deviation_status: "none",
        deviation_summary: "",
        evidence_refs: payload.evidence_refs,
        content_hash: "7".repeat(64),
        changed_by: "Project coordinator",
        reason: "Complete the second item for retrospective switching coverage",
        created_at: updatedAt,
      };
      const secondExecution = {
        ...secondExecutionVersion,
        current_version: 1,
        updated_at: updatedAt,
        versions: [secondExecutionVersion],
        version_history_truncated: false,
      };
      currentChecklistDetail = {
        ...currentChecklistDetail,
        project_updated_at: updatedAt,
        executions: [{
          ...version,
          current_version: versionNo,
          updated_at: updatedAt,
          versions: [...(previous?.versions ?? []), version],
          version_history_truncated: false,
        }, ...(versionNo === 2 ? [secondExecution] : [])],
        execution_summary: {
          ...currentChecklistDetail.execution_summary,
          recorded: versionNo === 2 ? 2 : 1,
          in_progress: payload.status === "in_progress" ? 1 : 0,
          completed: payload.status === "completed" ? (versionNo === 2 ? 2 : 1) : 0,
          unrecorded: versionNo === 2 ? 0 : checklistItems.length - 1,
        },
      };
      currentProjectDetail = {
        ...currentProjectDetail,
        project: { ...currentProjectDetail.project, updated_at: updatedAt },
      };
      await route.fulfill({ json: currentChecklistDetail });
    },
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/checklists/cwprojcheck_88888888888888888888/retrospective-suggestions`,
    async (route) => {
      const payload = route.request().postDataJSON() as Record<string, any>;
      checklistRetrospectiveSubmission = payload;
      const execution = currentChecklistDetail.executions[0];
      const suggestion = {
        suggestion_id: "cwcheckretro_77777777777777777777",
        project_id: projectId,
        project_checklist_id: "cwprojcheck_88888888888888888888",
        execution_id: execution.execution_id,
        execution_version_id: payload.execution_version_id,
        execution_version_no: payload.expected_execution_version,
        template_id: checklistTemplateId,
        template_version_id: checklistTemplateVersionId,
        template_version_no: 1,
        original_source_item_id: checklistItems[0].source_item_id,
        original_source_position: checklistItems[0].source_position,
        original_domain: checklistItems[0].domain,
        original_module: checklistItems[0].module,
        original_check_item: checklistItems[0].check_item,
        suggestion_type: payload.suggestion_type,
        proposed_domain: payload.proposed_domain,
        proposed_module: payload.proposed_module,
        proposed_check_item: payload.proposed_check_item,
        proposal_note: payload.proposal_note,
        evidence_refs: payload.evidence_refs,
        content_hash: "7".repeat(64),
        created_by: payload.actor,
        reason: payload.reason,
        created_at: "2026-07-16T10:18:00+08:00",
        review_status: "unreviewed",
        review: null,
        consumed_draft_id: null,
        boundary: {
          execution_snapshot_immutable: true,
          confirmed_https_evidence_required: true,
          automatic_template_change: false,
          automatic_project_copy_update: false,
          technical_signoff_completed: false,
          gate_approved: false,
          upstream_write: false,
          external_write: false,
        },
      };
      currentChecklistDetail = {
        ...currentChecklistDetail,
        retrospective_suggestions: [suggestion],
        execution_summary: {
          ...currentChecklistDetail.execution_summary,
          retrospective_suggestions: 1,
        },
      };
      await route.fulfill({ json: suggestion });
    },
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/work-items`,
    async (route) => {
      const payload = route.request().postDataJSON() as Record<string, any>;
      workPlanSubmission = payload;
      const updatedAt = "2026-07-16T10:14:00+08:00";
      const workItemId = "cwworkitem_12121212121212121212";
      const version = {
        work_item_version_id: "cwworkitemv_34343434343434343434",
        work_item_id: workItemId,
        project_id: projectId,
        version_no: 1,
        item_type: payload.item_type,
        gate_code: payload.gate_code,
        title: payload.title,
        description: payload.description,
        owner: payload.owner,
        status: "planned",
        due_date: payload.due_date,
        blocked_reason: "",
        completion_note: "",
        dependency_ids: payload.dependency_ids,
        sequence_no: payload.sequence_no,
        changed_by: payload.actor,
        reason: payload.reason,
        created_at: updatedAt,
      };
      const workItem = {
        ...version,
        current_version: 1,
        updated_at: updatedAt,
        dependencies_ready: true,
        blocking_dependency_ids: [],
        versions: [version],
      };
      currentProjectDetail = {
        ...currentProjectDetail,
        project: { ...currentProjectDetail.project, updated_at: updatedAt },
        work_items: [workItem],
        work_plan_summary: {
          total: 1,
          open: 1,
          planned: 1,
          in_progress: 0,
          blocked: 0,
          ready_for_review: 0,
          completed: 0,
          cancelled: 0,
          overdue: 0,
          next_action_item_id: workItemId,
        },
      };
      await route.fulfill({ json: currentProjectDetail });
    },
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/record-evidence/duplicate-candidates`,
    async (route) => route.fulfill({ json: duplicatePayload() }),
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/record-evidence/duplicate-resolutions/${duplicatePairId}`,
    async (route) => {
      const payload = route.request().postDataJSON() as Record<string, unknown>;
      duplicateUpdatedAt = "2026-07-16T10:09:00+08:00";
      duplicateResolution = {
        resolution_id: "cwdupres_99999999999999999999",
        project_id: projectId,
        pair_id: duplicatePairId,
        left_snapshot_id: duplicatePairBase.left.snapshot_id,
        right_snapshot_id: duplicateRightSnapshotId,
        pair_fingerprint: duplicatePairFingerprint,
        decision: payload.decision,
        preferred_snapshot_id: payload.preferred_snapshot_id,
        decision_note: payload.decision_note,
        reviewed_by: payload.actor,
        reason: payload.reason,
        current_version: 1,
        created_at: duplicateUpdatedAt,
        updated_at: duplicateUpdatedAt,
      };
      duplicateResolutionVersions = [{
        version_id: "cwdupresv_aaaaaaaaaaaaaaaaaaaa",
        ...duplicateResolution,
        version_no: 1,
      }];
      await route.fulfill({ json: duplicatePayload() });
    },
  );
  await page.route("**/api/v1/knowledge/search?q=EMC&limit=10", async (route) => {
    await route.fulfill({
      json: {
        query: "EMC",
        items: [{
          result_id: "cwsearch_44444444444444444444",
          source_ref: "cwsearch_44444444444444444444",
          source_system: "knowledge_hub",
          source_type: "knowledge_chunk",
          title: "Verified knowledge evidence",
          heading: "EMC / sample",
          excerpt: "A bounded evidence excerpt for project source review.",
          source_url: null,
          modified_at: "2026-07-16T09:45:00+08:00",
          evidence_status: "candidate",
          read_only: true,
        }],
        total: 1,
        limit: 10,
        providers: [{
          provider_id: "knowledge_hub",
          label: "Knowledge Hub",
          status: "healthy",
          coverage_status: "available",
          result_count: 1,
          reason_code: null,
        }],
        coverage_status: "available",
        generated_at: "2026-07-16T10:04:00+08:00",
        boundary_notice: "Read-only evidence lead.",
      },
    });
  });
  await page.route(
    `**/api/v1/certification-projects/${projectId}/evidence-links`,
    async (route) => {
      evidencePostCount += 1;
      currentProjectDetail = evidenceDetail;
      await route.fulfill({ json: evidenceDetail });
    },
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/record-evidence/cwrowsnap_22222222222222222222/review`,
    async (route) => {
      currentProjectDetail = recordReviewedDetail;
      await route.fulfill({ json: recordReviewedDetail });
    },
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/configuration-baselines`,
    async (route) => {
      const payload = route.request().postDataJSON() as Record<string, any>;
      configurationSubmissions.push(payload);
      await route.fulfill({ json: saveConfigurationBaseline(payload) });
    },
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/configuration-baselines/${configurationBaselineId}`,
    async (route) => {
      const payload = route.request().postDataJSON() as Record<string, any>;
      configurationSubmissions.push(payload);
      await route.fulfill({ json: saveConfigurationBaseline(payload) });
    },
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/configuration-baselines/${configurationBaselineId}/change-assessment`,
    async (route) => {
      const payload = route.request().postDataJSON() as Record<string, any>;
      const baseline = currentProjectDetail.configuration_baselines[0];
      const updatedAt = "2026-07-16T10:09:00+08:00";
      const versionNo = configurationChangeAssessments.length + 1;
      const changeVersion = {
        change_version_id: `cwbasechangev_${String(versionNo).repeat(20)}`,
        change_id: "cwbasechange_33333333333333333333",
        baseline_id: configurationBaselineId,
        project_id: projectId,
        version_no: versionNo,
        from_version_no: baseline.current_version - 1,
        to_version_no: baseline.current_version,
        from_content_hash: configurationVersions[1].content_hash,
        to_content_hash: configurationVersions[0].content_hash,
        impact_disposition: payload.impact_disposition,
        change_summary: payload.change_summary,
        impact_areas: payload.impact_areas,
        affected_models: payload.affected_models,
        verification_plan: payload.verification_plan,
        evidence_refs: payload.evidence_refs,
        assessed_by: payload.actor,
        professional_role: payload.professional_role,
        reason: payload.reason,
        created_at: updatedAt,
      };
      const assessment = {
        ...changeVersion,
        current_version: versionNo,
        updated_at: updatedAt,
        versions: [changeVersion],
      };
      configurationChangeAssessments.splice(0, configurationChangeAssessments.length, assessment);
      currentProjectDetail = {
        ...currentProjectDetail,
        project: { ...currentProjectDetail.project, updated_at: updatedAt },
        configuration_baselines: [{
          ...baseline,
          change_assessments: [assessment],
          current_change_assessment: assessment,
        }],
        configuration_baseline_summary: {
          ...currentProjectDetail.configuration_baseline_summary,
          assessed_transitions: 1,
          pending_current_transition: 0,
          current_followup_required: payload.impact_disposition === "no_identified_impact" ? 0 : 1,
        },
      };
      await route.fulfill({ json: currentProjectDetail });
    },
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/configuration-baselines/${configurationBaselineId}/technical-review`,
    async (route) => {
      const payload = route.request().postDataJSON() as Record<string, any>;
      const baseline = currentProjectDetail.configuration_baselines[0];
      const updatedAt = "2026-07-16T10:10:00+08:00";
      const reviewVersion = {
        review_version_id: "cwbasereviewv_eeeeeeeeeeeeeeeeeeee",
        review_id: "cwbasereview_dddddddddddddddddddd",
        baseline_id: configurationBaselineId,
        project_id: projectId,
        version_no: 1,
        baseline_version_no: baseline.current_version,
        baseline_content_hash: baseline.content_hash,
        decision: payload.decision,
        conclusion: payload.conclusion,
        evidence_refs: payload.evidence_refs,
        reviewed_by: payload.actor,
        professional_role: payload.professional_role,
        reason: payload.reason,
        created_at: updatedAt,
      };
      configurationTechnicalReview = {
        ...reviewVersion,
        current_version: 1,
        updated_at: updatedAt,
        binding_state: "current",
        versions: [reviewVersion],
      };
      currentProjectDetail = {
        ...currentProjectDetail,
        project: { ...currentProjectDetail.project, updated_at: updatedAt },
        configuration_baselines: [{
          ...baseline,
          technical_review: configurationTechnicalReview,
        }],
        configuration_baseline_summary: {
          ...currentProjectDetail.configuration_baseline_summary,
          pending_technical_review: 0,
          accepted_current: payload.decision === "accepted" ? 1 : 0,
          rejected_current: payload.decision === "rejected" ? 1 : 0,
          review_stale: 0,
        },
      };
      await route.fulfill({ json: currentProjectDetail });
    },
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/test-plans`,
    async (route) => {
      const payload = route.request().postDataJSON() as Record<string, any>;
      testPlanSubmissions.push(payload);
      const baseline = currentProjectDetail.configuration_baselines[0];
      const updatedAt = "2026-07-16T10:10:30+08:00";
      const version = {
        test_plan_version_id: "cwtestplanv_30303030303030303030",
        test_plan_id: testPlanId,
        project_id: projectId,
        version_no: 1,
        baseline_id: payload.baseline_id,
        baseline_version_no: payload.expected_baseline_version,
        baseline_content_hash: baseline.content_hash,
        gate_code: payload.gate_code,
        title: payload.title,
        test_type: payload.test_type,
        laboratory: payload.laboratory,
        test_basis: payload.test_basis,
        model_scope: payload.model_scope,
        sample_configuration: payload.sample_configuration,
        software_version: payload.software_version,
        operating_modes: payload.operating_modes,
        worst_case_rationale: payload.worst_case_rationale,
        planned_start_date: payload.planned_start_date,
        planned_end_date: payload.planned_end_date,
        owner: payload.owner,
        status: "draft",
        evidence_refs: payload.evidence_refs,
        content_hash: "4".repeat(64),
        execution_fingerprint: "5".repeat(64),
        changed_by: payload.actor,
        reason: payload.reason,
        created_at: updatedAt,
      };
      testPlanVersions.unshift(version);
      currentTestPlan = {
        ...version,
        current_version: 1,
        updated_at: updatedAt,
        baseline_binding_state: "current",
        baseline_review_state: "accepted_current",
        execution_gate: {
          baseline_current: true,
          baseline_ready_for_review: true,
          baseline_technical_review_accepted: true,
          confirmed_plan_evidence: true,
          status_allows_run: false,
          ready_for_run: false,
        },
        close_gate: {
          has_runs: false,
          has_completed_run: false,
          all_runs_terminal: false,
          all_run_bindings_current: true,
          ready_for_closure: false,
        },
        runs: [],
        versions: [...testPlanVersions],
      };
      await route.fulfill({ json: attachTestExecution(updatedAt) });
    },
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/test-plans/${testPlanId}`,
    async (route) => {
      const payload = route.request().postDataJSON() as Record<string, any>;
      testPlanSubmissions.push(payload);
      const updatedAt = `2026-07-16T10:10:${40 + testPlanVersions.length}+08:00`;
      const versionNo = testPlanVersions.length + 1;
      const version = {
        ...currentTestPlan,
        test_plan_version_id: `cwtestplanv_${String(versionNo).repeat(20)}`,
        version_no: versionNo,
        status: payload.status,
        changed_by: payload.actor,
        reason: payload.reason,
        created_at: updatedAt,
      };
      delete version.current_version;
      delete version.updated_at;
      delete version.baseline_binding_state;
      delete version.baseline_review_state;
      delete version.execution_gate;
      delete version.close_gate;
      delete version.runs;
      delete version.versions;
      testPlanVersions.unshift(version);
      currentTestPlan = {
        ...version,
        current_version: versionNo,
        updated_at: updatedAt,
        baseline_binding_state: "current",
        baseline_review_state: "accepted_current",
        execution_gate: {
          baseline_current: true,
          baseline_ready_for_review: true,
          baseline_technical_review_accepted: true,
          confirmed_plan_evidence: true,
          status_allows_run: ["scheduled", "in_execution"].includes(payload.status),
          ready_for_run: ["scheduled", "in_execution"].includes(payload.status),
        },
        close_gate: {
          has_runs: Boolean(currentTestRun),
          has_completed_run: currentTestRun?.status === "completed",
          all_runs_terminal: Boolean(currentTestRun && ["completed", "aborted"].includes(currentTestRun.status)),
          all_run_bindings_current: true,
          ready_for_closure: false,
        },
        runs: currentTestRun ? [currentTestRun] : [],
        versions: [...testPlanVersions],
      };
      await route.fulfill({ json: attachTestExecution(updatedAt) });
    },
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/test-plans/${testPlanId}/runs`,
    async (route) => {
      const payload = route.request().postDataJSON() as Record<string, any>;
      testRunSubmissions.push(payload);
      const updatedAt = "2026-07-16T10:10:50+08:00";
      const version = {
        test_run_version_id: "cwtestrunv_40404040404040404040",
        test_run_id: testRunId,
        test_plan_id: testPlanId,
        project_id: projectId,
        version_no: 1,
        plan_version_no: currentTestPlan?.current_version,
        plan_execution_fingerprint: currentTestPlan?.execution_fingerprint,
        run_label: payload.run_label,
        sample_identifier: payload.sample_identifier,
        started_on: "",
        ended_on: "",
        status: "planned",
        result: "unassessed",
        factual_observation: "",
        deviation_summary: "",
        evidence_refs: [],
        operator_label: payload.operator_label,
        content_hash: "6".repeat(64),
        changed_by: payload.actor,
        reason: payload.reason,
        created_at: updatedAt,
      };
      testRunVersions.unshift(version);
      currentTestRun = {
        ...version,
        current_version: 1,
        updated_at: updatedAt,
        binding_state: "current",
        ncr_followup_required: false,
        versions: [...testRunVersions],
      };
      await route.fulfill({ json: attachTestExecution(updatedAt) });
    },
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/test-plans/${testPlanId}/runs/${testRunId}`,
    async (route) => {
      const payload = route.request().postDataJSON() as Record<string, any>;
      testRunSubmissions.push(payload);
      const updatedAt = "2026-07-16T10:10:55+08:00";
      const versionNo = testRunVersions.length + 1;
      const version = {
        ...currentTestRun,
        test_run_version_id: `cwtestrunv_${String(versionNo).repeat(20)}`,
        version_no: versionNo,
        started_on: payload.started_on,
        ended_on: payload.ended_on,
        status: payload.status,
        result: payload.result,
        factual_observation: payload.factual_observation,
        deviation_summary: payload.deviation_summary,
        evidence_refs: payload.evidence_refs,
        operator_label: payload.operator_label,
        content_hash: "7".repeat(64),
        changed_by: payload.actor,
        reason: payload.reason,
        created_at: updatedAt,
      };
      delete version.current_version;
      delete version.updated_at;
      delete version.binding_state;
      delete version.ncr_followup_required;
      delete version.versions;
      testRunVersions.unshift(version);
      currentTestRun = {
        ...version,
        current_version: versionNo,
        updated_at: updatedAt,
        binding_state: "current",
        ncr_followup_required: payload.status === "completed" && ["fail", "partial"].includes(payload.result),
        versions: [...testRunVersions],
      };
      await route.fulfill({ json: attachTestExecution(updatedAt) });
    },
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/configuration-baselines/${configurationBaselineId}/signoff-supports/*`,
    async (route) => {
      const payload = route.request().postDataJSON() as Record<string, any>;
      const baseline = currentProjectDetail.configuration_baselines[0];
      const signoffCode = decodeURIComponent(new URL(route.request().url()).pathname.split("/").at(-1) ?? "");
      const signoff = currentProjectDetail.technical_signoffs.find(
        (item: Record<string, any>) => item.signoff_code === signoffCode,
      );
      const updatedAt = "2026-07-16T10:11:00+08:00";
      const versionNo = (configurationSignoffSupports[0]?.current_version ?? 0) + 1;
      const supportVersion = {
        support_version_id: `cwbasesupportv_${String(versionNo).repeat(20)}`,
        support_id: "cwbasesupport_ffffffffffffffffffff",
        baseline_id: configurationBaselineId,
        project_id: projectId,
        signoff_code: signoffCode,
        version_no: versionNo,
        review_id: baseline.technical_review.review_id,
        review_version_id: baseline.technical_review.review_version_id,
        review_version_no: baseline.technical_review.current_version,
        baseline_version_no: baseline.current_version,
        baseline_content_hash: baseline.content_hash,
        support_disposition: payload.support_disposition,
        support_scope: payload.support_scope,
        limitations: payload.limitations,
        mapped_by: payload.actor,
        professional_role: payload.professional_role,
        reason: payload.reason,
        created_at: updatedAt,
      };
      const previousVersions = configurationSignoffSupports[0]?.versions ?? [];
      const support = {
        ...supportVersion,
        signoff_label: signoff?.signoff_label ?? signoffCode,
        signoff_status: signoff?.status ?? "unassigned",
        current_version: versionNo,
        updated_at: updatedAt,
        binding_state: "current",
        versions: [supportVersion, ...previousVersions],
      };
      configurationSignoffSupports.splice(0, configurationSignoffSupports.length, support);
      currentProjectDetail = {
        ...currentProjectDetail,
        project: { ...currentProjectDetail.project, updated_at: updatedAt },
        configuration_baselines: [{
          ...baseline,
          signoff_supports: [support],
        }],
        configuration_baseline_summary: {
          ...currentProjectDetail.configuration_baseline_summary,
          signoff_support_mappings: 1,
          current_signoff_supports: payload.support_disposition === "supports" ? 1 : 0,
          current_signoff_non_supports: payload.support_disposition === "does_not_support" ? 1 : 0,
          current_signoff_followups: payload.support_disposition === "needs_followup" ? 1 : 0,
          signoff_support_stale: 0,
        },
      };
      await route.fulfill({ json: currentProjectDetail });
    },
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/gates/G0`,
    async (route) => {
      currentProjectDetail = projectDetail;
      await route.fulfill({ json: currentProjectDetail });
    },
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/signoffs/signoff_1/capability-coverage`,
    async (route) => {
      const payload = route.request().postDataJSON() as Record<string, any>;
      capabilityCoverageSubmission = payload;
      const updatedAt = "2026-07-16T10:12:00+08:00";
      const version = {
        coverage_version_id: "cwcoveragev_11111111111111111111",
        coverage_id: "cwcoverage_22222222222222222222",
        project_id: projectId,
        signoff_code: "signoff_1",
        version_no: 1,
        assignment_fingerprint: "3".repeat(64),
        coverage_disposition: payload.coverage_disposition,
        external_support_party: payload.external_support_party,
        coverage_scope: payload.coverage_scope,
        gap_summary: payload.gap_summary,
        action_owner: payload.action_owner,
        next_action: payload.next_action,
        escalation_trigger: payload.escalation_trigger,
        target_date: payload.target_date,
        assessed_by: payload.actor,
        reason: payload.reason,
        created_at: updatedAt,
      };
      const coverage = {
        ...version,
        current_version: 1,
        updated_at: updatedAt,
        binding_state: "current",
        versions: [version],
      };
      currentProjectDetail = {
        ...projectDetail,
        project: { ...projectDetail.project, updated_at: updatedAt },
        technical_signoffs: projectDetail.technical_signoffs.map((item) =>
          item.signoff_code === "signoff_1" ? { ...item, capability_coverage: coverage } : item,
        ),
        signoff_capability_coverage_summary: {
          ...projectDetail.signoff_capability_coverage_summary,
          assessed: 1,
          unassessed: 8,
          capability_gap: 1,
        },
      };
      await route.fulfill({ json: currentProjectDetail });
    },
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/signoffs/signoff_1/assignment`,
    async (route) => {
      const payload = route.request().postDataJSON() as Record<string, any>;
      const updatedAt = "2026-07-16T10:13:00+08:00";
      currentProjectDetail = {
        ...currentProjectDetail,
        project: { ...currentProjectDetail.project, updated_at: updatedAt },
        technical_signoffs: currentProjectDetail.technical_signoffs.map((item: Record<string, any>) =>
          item.signoff_code === "signoff_1"
            ? {
              ...item,
              status: "assigned",
              signer: payload.signer,
              professional_role: payload.professional_role,
              backup_signer: payload.backup_signer,
              updated_at: updatedAt,
              capability_coverage: item.capability_coverage
                ? { ...item.capability_coverage, binding_state: "stale" }
                : null,
            }
            : item,
        ),
        signoff_capability_coverage_summary: {
          ...currentProjectDetail.signoff_capability_coverage_summary,
          capability_gap: 0,
          stale: 1,
        },
      };
      await route.fulfill({ json: currentProjectDetail });
    },
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/risks`,
    async (route) => {
      currentProjectDetail = riskDetail;
      await route.fulfill({ json: riskDetail });
    },
  );
  await page.route(
    `**/api/v1/certification-projects/${projectId}/risks/${mockRisk.risk_id}/transition`,
    async (route) => {
      currentProjectDetail = escalatedDetail;
      await route.fulfill({ json: escalatedDetail });
    },
  );

  await openProductRoute(page, `/compliance-watch/certification-intake/${candidateId}/review`);
  await expect(page.getByRole("heading", { level: 2, name: "建立认证项目" })).toBeVisible();
  await page.getByRole("checkbox", { name: /我已核对项目范围与来源证据/ }).check();
  await page.getByRole("checkbox", { name: /我确认技术状态仍未评估/ }).check();
  await page.getByLabel("建档原因 *").fill("Create the verified pilot control record");

  const request = page.waitForRequest((item) =>
    item.method() === "POST" && item.url().endsWith(`/${candidateId}/establish-project`),
  );
  await page.getByRole("button", { name: "确认并建立本机项目" }).click();
  const body = (await request).postDataJSON() as {
    expected_review_version?: number;
    confirm_scope_and_sources?: boolean;
    acknowledge_unassessed_technical_state?: boolean;
  };
  expect(body.expected_review_version).toBe(3);
  expect(body.confirm_scope_and_sources).toBe(true);
  expect(body.acknowledge_unassessed_technical_state).toBe(true);
  await expect(page).toHaveURL(new RegExp(`/compliance-watch/projects/${projectId}$`));
  await expect(page.getByRole("heading", { level: 1, name: "Verified product family" })).toBeVisible();
  await expect(page.getByText("G1 · 人工填写的当前阶段 · 进行中", { exact: true })).toBeVisible();
  await expect(page.getByText("当前由负责人报告", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 2, name: "G0–G6 阶段状态" })).toBeVisible();
  await expect(page.locator(".project-signoff-list article")).toHaveCount(9);
  await expect(page.getByText("自动放行关闭", { exact: true })).toBeVisible();
  const projectPageText = (await page.locator([
    "main .panel__header h2",
    "main .panel__header p",
    "main button",
    "main .form-field > span:first-child",
    "main fieldset > legend",
    "main .project-control-confirm",
    "main .state-panel",
    "main .project-boundary",
  ].join(", ")).allInnerTexts()).join("\n").toLowerCase();
  for (const machineTerm of projectWorkspaceMachineTerms) {
    expect(projectPageText, `project work page exposed machine term: ${machineTerm}`).not.toContain(machineTerm);
  }

  const evidenceLinker = page.locator(".project-evidence-linker");
  await evidenceLinker.getByLabel("搜索项目证据知识").fill("EMC");
  await evidenceLinker.getByLabel("搜索项目证据知识").press("Enter");
  await evidenceLinker.getByRole("button", { name: /Verified knowledge evidence/ }).click();
  await evidenceLinker.getByLabel("引用状态").selectOption("confirmed");
  await evidenceLinker.getByRole("button", { name: "HTTPS 链接" }).click();
  await expect(evidenceLinker.getByLabel("引用状态")).toHaveValue("candidate");
  await expect(evidenceLinker.getByLabel("最小定位备注")).toHaveValue("");
  await evidenceLinker.getByRole("button", { name: "知识检索" }).click();
  await evidenceLinker.getByRole("button", { name: /Verified knowledge evidence/ }).click();
  await evidenceLinker.getByLabel("操作人 *").fill("Evidence reviewer");
  await evidenceLinker.getByLabel("关联原因 *").fill("Bind the reviewed knowledge lead");
  await evidenceLinker.getByRole("checkbox", { name: /我已打开或核对所选来源/ }).check();
  await evidenceLinker.getByLabel("搜索项目证据知识").press("Enter");
  expect(evidencePostCount).toBe(0);
  await evidenceLinker.getByRole("button", { name: /Verified knowledge evidence/ }).click();
  await evidenceLinker.getByRole("checkbox", { name: /我已打开或核对所选来源/ }).check();
  const evidenceRequest = page.waitForRequest((item) =>
    item.method() === "POST" && item.url().endsWith(`/certification-projects/${projectId}/evidence-links`),
  );
  await evidenceLinker.getByRole("button", { name: "关联到项目范围" }).click();
  const evidenceBody = (await evidenceRequest).postDataJSON() as {
    evidence_ref?: { source_kind?: string; source_ref?: string; evidence_status?: string };
    expected_project_updated_at?: string;
    confirm_source_reviewed?: boolean;
  };
  expect(evidenceBody.evidence_ref?.source_kind).toBe("knowledge");
  expect(evidenceBody.evidence_ref?.source_ref).toBe("cwsearch_44444444444444444444");
  expect(evidenceBody.evidence_ref?.evidence_status).toBe("candidate");
  expect(evidenceBody.expected_project_updated_at).toBe("2026-07-16T10:00:00+08:00");
  expect(evidenceBody.confirm_source_reviewed).toBe(true);
  expect(evidencePostCount).toBe(1);
  await expect(page.locator(".project-evidence-list article")).toHaveCount(1);
  await expect(page.getByText("本机引用", { exact: true })).toBeVisible();

  const recordReview = page.locator(".project-record-evidence-panel");
  await expect(recordReview.getByText("Project Alpha", { exact: true })).toBeVisible();
  await recordReview.getByRole("button", { name: "采用到项目" }).click();
  await recordReview.getByLabel("项目范围说明 *").fill("Use this record only for the reviewed project scope.");
  await recordReview.getByLabel("操作人 *").fill("Evidence reviewer");
  await recordReview.getByLabel("处置原因 *").fill("Adopt the reviewed record snapshot");
  await recordReview.getByRole("checkbox", { name: /我已核对当前最小资料记录/ }).check();
  await recordReview.getByRole("checkbox", { name: /我确认本动作只建立或驳回项目范围关系/ }).check();
  const recordReviewRequest = page.waitForRequest((item) =>
    item.method() === "PUT" && item.url().endsWith(`/record-evidence/cwrowsnap_22222222222222222222/review`),
  );
  await recordReview.getByRole("button", { name: "确认采用到项目" }).click();
  const recordReviewBody = (await recordReviewRequest).postDataJSON() as Record<string, unknown>;
  expect(recordReviewBody.disposition).toBe("adopted");
  expect(recordReviewBody.expected_project_updated_at).toBe("2026-07-16T10:05:00+08:00");
  expect(recordReviewBody.confirm_snapshot_reviewed).toBe(true);
  expect(recordReviewBody.acknowledge_project_scope_only).toBe(true);
  expect(recordReviewBody).not.toHaveProperty("cells");
  expect(recordReviewBody).not.toHaveProperty("record_ref");
  await expect(recordReview.getByText("已采用到项目范围", { exact: true })).toBeVisible();
  await expect(recordReview.getByText(/项目阶段、签字和风险状态均未改变/)).toBeVisible();

  const configurationPanel = page.locator(".project-configuration-panel");
  await expect(
    configurationPanel.getByRole("heading", { level: 2, name: "产品配置基线", exact: true }),
  ).toBeVisible();
  await expect(configurationPanel.getByText("尚无产品配置基线", { exact: true })).toBeVisible();
  await configurationPanel.getByRole("button", { name: "新建草稿" }).click();
  await configurationPanel.getByLabel("配置基线名称 *").fill("Model A pre-test configuration");
  await configurationPanel.getByLabel("配置基线适用型号 Model A").check();
  await configurationPanel.getByLabel("配置基线复核状态").selectOption("ready_for_review");
  await configurationPanel.getByLabel("配置项 1 名称").fill("Main PCB revision");
  const declaredValue = configurationPanel.getByLabel("配置项 1 人工声明值");
  await declaredValue.fill("REV-B-manual");
  await configurationPanel.getByLabel("配置项 1 备注").fill(
    "Manually checked against the controlled design package.",
  );
  await configurationPanel.getByLabel(
    /配置项 1 引用资料 1 Verified project risk register/,
  ).check();
  await configurationPanel.getByRole("button", { name: "添加受控资料" }).click();
  await configurationPanel.getByLabel("受控资料 1 类型").selectOption("bom");
  await configurationPanel.getByLabel("受控资料 1 标题").fill("Model A controlled main BOM");
  await configurationPanel.getByLabel("受控资料 1 文档号").fill("BOM-MODEL-A");
  await configurationPanel.getByLabel("受控资料 1 精确版本").fill("REV-C");
  await configurationPanel.getByLabel("受控资料 1 证据状态").selectOption("confirmed");
  await configurationPanel.getByLabel("受控资料 1 来源 URL").fill(
    "https://example.com/controlled-design/model-a-bom-rev-c",
  );
  await configurationPanel.getByLabel("受控资料 1 适用范围备注").fill(
    "Applies to the selected Model A pre-test configuration.",
  );
  await configurationPanel.getByLabel("操作人 *").fill("Configuration reviewer");
  await configurationPanel.getByLabel("保存原因 *").fill(
    "Create the reviewed product configuration draft",
  );
  const manualValues = configurationPanel.getByRole("checkbox", {
    name: /我确认所有配置值均由人工核对后录入/,
  });
  const notTechnicalRelease = configurationPanel.getByRole("checkbox", {
    name: /我确认当前基线不是技术放行或量产基线/,
  });
  const controlledArtifactsReviewed = configurationPanel.getByRole("checkbox", {
    name: /我确认受控工程资料的文档号、精确版本和适用范围已人工核对/,
  });
  await manualValues.check();
  await controlledArtifactsReviewed.check();
  await notTechnicalRelease.check();
  await declaredValue.fill("REV-B-manual-confirmed");
  await expect(manualValues).not.toBeChecked();
  await expect(controlledArtifactsReviewed).not.toBeChecked();
  await expect(notTechnicalRelease).not.toBeChecked();
  await manualValues.check();
  await controlledArtifactsReviewed.check();
  await notTechnicalRelease.check();
  const baselineCreateRequest = page.waitForRequest((item) =>
    item.method() === "POST" && item.url().endsWith(
      `/certification-projects/${projectId}/configuration-baselines`,
    ),
  );
  await configurationPanel.getByRole("button", { name: "建立配置基线草稿" }).click();
  const baselineCreateBody = (await baselineCreateRequest).postDataJSON() as Record<string, any>;
  expect(baselineCreateBody.model_scope).toEqual(["Model A"]);
  expect(baselineCreateBody.review_status).toBe("ready_for_review");
  expect(baselineCreateBody.items[0].declared_value).toBe("REV-B-manual-confirmed");
  expect(baselineCreateBody.items[0].snapshot_ids).toEqual([
    "cwrowsnap_22222222222222222222",
  ]);
  expect(baselineCreateBody.controlled_artifacts).toHaveLength(1);
  expect(baselineCreateBody.controlled_artifacts[0]).toMatchObject({
    artifact_kind: "bom",
    document_identifier: "BOM-MODEL-A",
    revision: "REV-C",
    evidence_status: "confirmed",
  });
  expect(baselineCreateBody.expected_project_updated_at).toBe("2026-07-16T10:06:00+08:00");
  expect(baselineCreateBody.confirm_values_manually_entered).toBe(true);
  expect(baselineCreateBody.confirm_controlled_artifacts_reviewed).toBe(true);
  expect(baselineCreateBody.acknowledge_not_technical_release).toBe(true);
  expect(JSON.stringify(baselineCreateBody)).not.toContain("Project Alpha");
  expect(baselineCreateBody).not.toHaveProperty("cells");
  expect(baselineCreateBody).not.toHaveProperty("record_ref");
  await expect(configurationPanel.getByText("REV-B-manual-confirmed", { exact: true })).toBeVisible();
  await expect(configurationPanel.getByText("Model A controlled main BOM", { exact: true })).toBeVisible();
  await expect(configurationPanel.getByText(/BOM-MODEL-A · REV-C · confirmed/)).toBeVisible();
  await expect(configurationPanel.getByText(/配置基线已建立|配置基线草稿 v1 已建立/)).toBeVisible();
  await expect(configurationPanel.getByText(/当前 v1/)).toBeVisible();

  await configurationPanel.getByRole("button", { name: "修订草稿" }).click();
  await configurationPanel.getByLabel("配置项 1 人工声明值").fill("REV-C-manual-confirmed");
  await configurationPanel.getByLabel("操作人 *").fill("Configuration reviewer");
  await configurationPanel.getByLabel("保存原因 *").fill(
    "Append a reviewed configuration correction",
  );
  await configurationPanel.getByRole("checkbox", {
    name: /我确认所有配置值均由人工核对后录入/,
  }).check();
  await configurationPanel.getByRole("checkbox", {
    name: /我确认受控工程资料的文档号、精确版本和适用范围已人工核对/,
  }).check();
  await configurationPanel.getByRole("checkbox", {
    name: /我确认当前基线不是技术放行或量产基线/,
  }).check();
  const baselineUpdateRequest = page.waitForRequest((item) =>
    item.method() === "PUT" && item.url().endsWith(
      `/configuration-baselines/${configurationBaselineId}`,
    ),
  );
  await configurationPanel.getByRole("button", { name: "追加基线修订" }).click();
  const baselineUpdateBody = (await baselineUpdateRequest).postDataJSON() as Record<string, any>;
  expect(baselineUpdateBody.expected_baseline_version).toBe(1);
  expect(baselineUpdateBody.expected_project_updated_at).toBe("2026-07-16T10:07:00+08:00");
  expect(baselineUpdateBody.items[0].declared_value).toBe("REV-C-manual-confirmed");
  expect(baselineUpdateBody.controlled_artifacts[0].revision).toBe("REV-C");
  expect(JSON.stringify(baselineUpdateBody)).not.toContain("Project Alpha");
  await expect(configurationPanel.getByText("REV-C-manual-confirmed", { exact: true })).toBeVisible();
  await expect(configurationPanel.getByText(/当前 v2/)).toBeVisible();
  await configurationPanel.getByText(/基线修改历史 · 2/).click();
  await expect(configurationPanel.getByText(/v1 · 待复核/)).toBeVisible();
  expect(configurationSubmissions).toHaveLength(2);

  await expect(configurationPanel.getByText(/v1 → v2 尚无人工影响说明/)).toBeVisible();
  await configurationPanel.getByRole("button", { name: "评估当前版本变更" }).click();
  const changeAssessmentForm = configurationPanel.locator(".project-configuration-change-form");
  await changeAssessmentForm.getByLabel("影响处置 *").selectOption("verification_required");
  await changeAssessmentForm.getByLabel("本次专业角色 *").fill("Hardware EMC change reviewer");
  const changeSummary = changeAssessmentForm.getByLabel("人工变更摘要 *");
  await changeSummary.fill(
    "The PCB declaration changed from the reviewed v1 value to the controlled v2 value.",
  );
  await changeAssessmentForm.getByRole("checkbox", { name: "硬件" }).check();
  await changeAssessmentForm.getByRole("checkbox", { name: "BOM / 关键件" }).check();
  await changeAssessmentForm.getByRole("checkbox", { name: "Model A" }).check();
  await changeAssessmentForm.getByLabel("验证 / 跟进计划 *").fill(
    "Verify the PCB-to-BOM relationship and retain the reviewed result before release.",
  );
  await changeAssessmentForm.getByLabel("证据 URL").fill(
    "https://example.com/controlled-design/model-a-change-v1-v2",
  );
  await changeAssessmentForm.getByLabel("证据标签").fill(
    "Controlled model A adjacent-version evidence",
  );
  await changeAssessmentForm.getByLabel("最小定位备注").fill("PCB and BOM revision section");
  await changeAssessmentForm.getByLabel("评估人 / 操作人 *").fill("Configuration reviewer");
  await changeAssessmentForm.getByLabel("评估原因 *").fill(
    "Record the manual impact assessment for the current version transition",
  );
  const versionsCompared = changeAssessmentForm.getByRole("checkbox", {
    name: /我确认已逐项核对相邻两个基线版本/,
  });
  const changeBoundary = changeAssessmentForm.getByRole("checkbox", {
    name: /我确认该影响说明不是九签字/,
  });
  await versionsCompared.check();
  await changeBoundary.check();
  await changeSummary.fill(
    "The PCB declaration changed from the reviewed v1 value to the controlled v2 value and scope remains Model A.",
  );
  await expect(versionsCompared).not.toBeChecked();
  await expect(changeBoundary).not.toBeChecked();
  await versionsCompared.check();
  await changeBoundary.check();
  const changeAssessmentRequest = page.waitForRequest((item) =>
    item.method() === "PUT" && item.url().endsWith(
      `/configuration-baselines/${configurationBaselineId}/change-assessment`,
    ),
  );
  await changeAssessmentForm.getByRole("button", { name: "记录人工影响说明" }).click();
  const changeAssessmentBody = (await changeAssessmentRequest).postDataJSON() as Record<string, any>;
  expect(changeAssessmentBody.impact_disposition).toBe("verification_required");
  expect(changeAssessmentBody.impact_areas).toEqual(["hardware", "bom_component"]);
  expect(changeAssessmentBody.affected_models).toEqual(["Model A"]);
  expect(changeAssessmentBody.expected_project_updated_at).toBe("2026-07-16T10:08:00+08:00");
  expect(changeAssessmentBody.expected_baseline_version).toBe(2);
  expect(changeAssessmentBody.expected_from_content_hash).toBe("1".repeat(64));
  expect(changeAssessmentBody.expected_to_content_hash).toBe("2".repeat(64));
  expect(changeAssessmentBody.expected_assessment_version).toBe(0);
  expect(changeAssessmentBody.confirm_adjacent_versions_compared).toBe(true);
  expect(changeAssessmentBody.acknowledge_not_signoff_or_gate).toBe(true);
  expect(changeAssessmentBody.evidence_refs).toHaveLength(1);
  expect(changeAssessmentBody).not.toHaveProperty("cells");
  expect(changeAssessmentBody).not.toHaveProperty("record_ref");
  await expect(configurationPanel.getByText("需要验证或补测", { exact: true })).toBeVisible();
  await expect(configurationPanel.getByText(/九个技术签字和项目阶段未改变/)).toBeVisible();
  await expect(configurationPanel.getByText(/变更评估历史 · 1/)).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  await configurationPanel.getByRole("button", { name: "专业复核" }).click();
  const technicalReviewForm = configurationPanel.locator(".project-configuration-review-form");
  await technicalReviewForm.getByLabel("复核结论 *").fill(
    "Current model scope and manual baseline values match the controlled design package.",
  );
  await technicalReviewForm.getByLabel("本次专业角色 *").fill("Hardware safety reviewer");
  await technicalReviewForm.getByLabel("证据 URL").fill(
    "https://example.com/controlled-design/model-a-baseline-v2",
  );
  const technicalEvidenceLabel = technicalReviewForm.getByLabel("证据标签");
  await technicalEvidenceLabel.fill("Controlled model A design package");
  await technicalReviewForm.getByLabel("最小定位备注").fill("Section 3, baseline revision 2");
  await technicalReviewForm.getByLabel("复核人 / 操作人 *").fill("Configuration reviewer");
  await technicalReviewForm.getByLabel("复核原因 *").fill(
    "Record professional review for the current immutable baseline version",
  );
  const professionalResponsibility = technicalReviewForm.getByRole("checkbox", {
    name: /我确认由相应专业责任人核对当前基线版本/,
  });
  const identityBoundary = technicalReviewForm.getByRole("checkbox", {
    name: /我确认当前操作人文字只用于本机协作记录/,
  });
  await professionalResponsibility.check();
  await identityBoundary.check();
  await technicalEvidenceLabel.fill("Controlled model A design package, reviewed");
  await expect(professionalResponsibility).not.toBeChecked();
  await expect(identityBoundary).not.toBeChecked();
  await professionalResponsibility.check();
  await identityBoundary.check();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  const technicalReviewRequest = page.waitForRequest((item) =>
    item.method() === "PUT" && item.url().endsWith(
      `/configuration-baselines/${configurationBaselineId}/technical-review`,
    ),
  );
  await technicalReviewForm.getByRole("button", { name: "记录专业复核" }).click();
  const technicalReviewBody = (await technicalReviewRequest).postDataJSON() as Record<string, any>;
  expect(technicalReviewBody.decision).toBe("accepted");
  expect(technicalReviewBody.expected_project_updated_at).toBe("2026-07-16T10:09:00+08:00");
  expect(technicalReviewBody.expected_baseline_version).toBe(2);
  expect(technicalReviewBody.expected_review_version).toBe(0);
  expect(technicalReviewBody.confirm_professional_responsibility).toBe(true);
  expect(technicalReviewBody.acknowledge_local_audit_label_only).toBe(true);
  expect(technicalReviewBody.evidence_refs).toHaveLength(1);
  expect(technicalReviewBody.evidence_refs[0].source_kind).toBe("https");
  expect(technicalReviewBody).not.toHaveProperty("cells");
  expect(technicalReviewBody).not.toHaveProperty("record_ref");
  await expect(configurationPanel.getByText("专业复核已接受", { exact: true })).toBeVisible();
  await expect(configurationPanel.getByText(/九个技术签字和项目阶段未改变/)).toBeVisible();
  await expect(configurationPanel.getByText(/专业复核历史 · 1/)).toBeVisible();

  const testExecutionPanel = page.locator(".project-test-execution");
  await testExecutionPanel.getByRole("button", { name: "建立测试计划" }).click();
  let testPlanForm = testExecutionPanel.locator(".test-plan-form");
  await testPlanForm.getByRole("checkbox", { name: "Model A" }).check();
  await testPlanForm.getByLabel("测试计划标题 *").fill("Model A EMC immunity laboratory plan");
  await testPlanForm.getByLabel("测试类型").selectOption("third_party_formal");
  await testPlanForm.getByLabel("测试依据 * · 每行一项").fill("IEC 61000-4-2\nIEC 61000-4-3");
  await testPlanForm.getByLabel("运行工况 * · 每行一项").fill("maximum load\nstandby transition");
  await testPlanForm.getByLabel("样机配置 *").fill("Reviewed Model A configuration baseline version two.");
  await testPlanForm.getByLabel("软件版本").fill("v1.2.3-test");
  await testPlanForm.getByLabel("最差工况依据 *").fill("Maximum load and standby transitions cover the reviewed worst cases.");
  await testPlanForm.getByLabel("实验室 / 内部场地 *").fill("Accredited EMC laboratory");
  await testPlanForm.getByLabel("计划开始").fill("2026-08-10");
  await testPlanForm.getByLabel("计划结束").fill("2026-08-12");
  await testPlanForm.getByLabel("测试协调责任人 *").fill("Test coordinator");
  await testPlanForm.getByLabel("HTTPS 原始来源").fill("https://example.com/lab/test-plan-evidence");
  await testPlanForm.getByLabel("证据标签").fill("Reviewed test plan evidence");
  await testPlanForm.getByLabel("证据状态").selectOption("confirmed");
  await testPlanForm.getByLabel("本机操作人 *").fill("Test coordinator");
  await testPlanForm.getByLabel("本次原因 *").fill("Create the reviewed laboratory plan draft");
  await testPlanForm.getByText("我已核对配置基线、适用型号、样机、测试依据与最差工况。").click();
  await testPlanForm.getByText("我确认计划或关闭状态不会自动批准项目阶段、完成技术签字、创建不符合项或发送消息。").click();
  await testPlanForm.getByRole("button", { name: "建立测试计划草稿" }).click();
  await expect(testExecutionPanel.getByText("Model A EMC immunity laboratory plan", { exact: true })).toBeVisible();
  expect(testPlanSubmissions[0]).toMatchObject({
    baseline_id: configurationBaselineId,
    expected_baseline_version: 2,
    model_scope: ["Model A"],
    confirm_sample_basis_and_worst_case: true,
    acknowledge_plan_not_gate_signoff_or_dispatch: true,
  });

  await testExecutionPanel.getByRole("button", { name: "管理计划" }).click();
  testPlanForm = testExecutionPanel.locator(".test-plan-form");
  await testPlanForm.getByLabel("计划状态").selectOption("ready_for_review");
  await testPlanForm.getByLabel("本机操作人 *").fill("Test coordinator");
  await testPlanForm.getByLabel("本次原因 *").fill("Move the reviewed plan to review");
  await testPlanForm.getByText("我已核对配置基线、适用型号、样机、测试依据与最差工况。").click();
  await testPlanForm.getByText("我确认计划或关闭状态不会自动批准项目阶段、完成技术签字、创建不符合项或发送消息。").click();
  await testPlanForm.getByRole("button", { name: "保存测试计划修订" }).click();
  await expect(testExecutionPanel.getByText("待复核", { exact: true })).toBeVisible();

  await testExecutionPanel.getByRole("button", { name: "管理计划" }).click();
  testPlanForm = testExecutionPanel.locator(".test-plan-form");
  await testPlanForm.getByLabel("计划状态").selectOption("scheduled");
  await testPlanForm.getByLabel("本机操作人 *").fill("Test coordinator");
  await testPlanForm.getByLabel("本次原因 *").fill("Schedule the accepted-baseline test plan");
  await testPlanForm.getByText("我已核对配置基线、适用型号、样机、测试依据与最差工况。").click();
  await testPlanForm.getByText("我确认计划或关闭状态不会自动批准项目阶段、完成技术签字、创建不符合项或发送消息。").click();
  await testPlanForm.getByRole("button", { name: "保存测试计划修订" }).click();
  await expect(testExecutionPanel.getByText("已排期", { exact: true })).toBeVisible();
  expect(testPlanSubmissions.at(-1)).toMatchObject({
    status: "scheduled",
    expected_test_plan_version: 2,
  });

  await testExecutionPanel.getByRole("button", { name: "建立运行" }).click();
  let testRunForm = testExecutionPanel.locator(".test-run-form");
  await testRunForm.getByLabel("运行标签 *").fill("ESD immunity run one");
  await testRunForm.getByLabel("样机标识 *").fill("sample-A-reviewed");
  await testRunForm.getByLabel("操作人 / 实验室标签 *").fill("Lab operator label");
  await testRunForm.getByLabel("本机操作人 *").fill("Test coordinator");
  await testRunForm.getByLabel("本次原因 *").fill("Record the planned laboratory run");
  await testRunForm.getByText("我已核对计划版本、样机标识和本次操作人标签。").click();
  await testRunForm.getByText("我确认测试结果不会自动创建不符合项、批准项目阶段、完成技术签字或发送消息。").click();
  await testRunForm.getByRole("button", { name: "建立测试运行" }).click();
  await expect(testExecutionPanel.getByText("ESD immunity run one", { exact: true })).toBeVisible();
  expect(testRunSubmissions[0]).toMatchObject({
    expected_test_plan_version: 3,
    confirm_plan_sample_and_operator: true,
    acknowledge_result_not_ncr_gate_or_signoff: true,
  });

  await testExecutionPanel.getByRole("button", { name: "管理计划" }).click();
  testPlanForm = testExecutionPanel.locator(".test-plan-form");
  await expect(testPlanForm.getByText(/对象级证据已锁定/)).toBeVisible();
  await expect(testPlanForm.getByLabel("HTTPS 原始来源")).toBeDisabled();
  await expect(testPlanForm.getByText(/已有测试运行后，样机、依据、工况、排期和证据绑定不可改写/)).toBeVisible();
  await testPlanForm.getByRole("button", { name: "关闭测试计划表单" }).click();

  await testExecutionPanel.getByRole("button", { name: "更新运行" }).click();
  testRunForm = testExecutionPanel.locator(".test-run-form");
  await testRunForm.getByLabel("运行状态").selectOption("in_progress");
  await testRunForm.getByLabel("开始日期").fill("2026-08-10");
  await testRunForm.getByLabel("本机操作人 *").fill("Test coordinator");
  await testRunForm.getByLabel("本次原因 *").fill("Record the observed laboratory start");
  await testRunForm.getByText("我已核对本次状态、日期、事实观察、结果与证据。").click();
  await testRunForm.getByText("我确认测试结果不会自动创建不符合项、批准项目阶段、完成技术签字或发送消息。").click();
  await testRunForm.getByRole("button", { name: "保存运行更新" }).click();
  await expect(testExecutionPanel.getByText("执行中 · 未评估", { exact: true })).toBeVisible();
  expect(testRunSubmissions.at(-1)).toMatchObject({
    status: "in_progress",
    result: "unassessed",
    expected_test_run_version: 1,
    confirm_observation_result_and_evidence: true,
  });
  await expect(testExecutionPanel.getByText("不会对外发送", { exact: true })).toBeVisible();

  await configurationPanel.getByRole("button", { name: "建立支持关系" }).click();
  const supportForm = configurationPanel.locator(".project-configuration-signoff-support-form");
  await supportForm.getByLabel("技术签字点 *").selectOption("signoff_1");
  await supportForm.getByLabel("支持处置 *").selectOption("supports");
  const supportScope = supportForm.getByLabel("支持范围 *");
  await supportScope.fill(
    "The current immutable configuration review supports the selected technical signoff scope.",
  );
  await supportForm.getByLabel("限制与未覆盖项 *").fill(
    "It does not complete the signoff or replace independent test and report evidence.",
  );
  await supportForm.getByLabel("本次专业角色 *").fill("Hardware safety reviewer");
  await supportForm.getByLabel("操作人 *").fill("Configuration reviewer");
  await supportForm.getByLabel("记录原因 *").fill(
    "Record the manually reviewed relationship to the independent signoff scope",
  );
  const supportScopeConfirmed = supportForm.getByRole("checkbox", {
    name: /我确认已逐项核对当前专业复核与所选技术签字范围/,
  });
  const supportBoundaryConfirmed = supportForm.getByRole("checkbox", {
    name: /我确认本支持关系不完成技术签字/,
  });
  await supportScopeConfirmed.check();
  await supportBoundaryConfirmed.check();
  await supportScope.fill(
    "The current immutable configuration review supports the selected technical signoff scope for Model A.",
  );
  await expect(supportScopeConfirmed).not.toBeChecked();
  await expect(supportBoundaryConfirmed).not.toBeChecked();
  await supportScopeConfirmed.check();
  await supportBoundaryConfirmed.check();
  const supportRequest = page.waitForRequest((item) =>
    item.method() === "PUT" && item.url().endsWith(
      `/configuration-baselines/${configurationBaselineId}/signoff-supports/signoff_1`,
    ),
  );
  await supportForm.getByRole("button", { name: "保存支持关系" }).click();
  const supportBody = (await supportRequest).postDataJSON() as Record<string, any>;
  expect(supportBody.support_disposition).toBe("supports");
  expect(supportBody.expected_project_updated_at).toBe("2026-07-16T10:10:55+08:00");
  expect(supportBody.expected_baseline_version).toBe(2);
  expect(supportBody.expected_review_version).toBe(1);
  expect(supportBody.expected_support_version).toBe(0);
  expect(supportBody.confirm_review_and_signoff_scope).toBe(true);
  expect(supportBody.acknowledge_support_not_signoff_decision).toBe(true);
  expect(supportBody).not.toHaveProperty("evidence_refs");
  expect(supportBody).not.toHaveProperty("cells");
  await expect(configurationPanel.getByText("支持该签字范围", { exact: true })).toBeVisible();
  await expect(configurationPanel.getByText(/签字状态与项目阶段未改变/)).toBeVisible();
  await expect(configurationPanel.getByText(/支持关系历史 · 1/)).toBeVisible();
  await expect(page.getByText("0/9", { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await page.setViewportSize({ width: 1280, height: 720 });

  const duplicateWorkbench = page.locator(".project-duplicate-panel");
  await expect(
    duplicateWorkbench.getByRole("heading", { level: 2, name: "可能重复的资料" }),
  ).toBeVisible();
  await expect(duplicateWorkbench.getByText("PROJECT ALPHA", { exact: true })).toBeVisible();
  await expect(
    duplicateWorkbench.getByText("精确值匹配只是候选，不是合并决定", { exact: true }),
  ).toBeVisible();
  await duplicateWorkbench.getByRole("button", { name: "开始人工解析" }).click();
  await duplicateWorkbench.getByLabel("解析结论 *").selectOption("same_object");
  await duplicateWorkbench.getByLabel("首选资料 *").selectOption(duplicateRightSnapshotId);
  await duplicateWorkbench.getByLabel("逐项核对说明 *").fill(
    "Both reviewed sources describe the same project scope object.",
  );
  await duplicateWorkbench.getByLabel("操作人 *").fill("Duplicate reviewer");
  await duplicateWorkbench.getByLabel("解析原因 *").fill(
    "Compare both adopted snapshots before resolving the candidate",
  );
  const pairReviewedCheckbox = duplicateWorkbench.getByRole("checkbox", {
    name: /我已逐项核对两份资料/,
  });
  const noMergeCheckbox = duplicateWorkbench.getByRole("checkbox", {
    name: /我确认本动作不会合并资料/,
  });
  await pairReviewedCheckbox.check();
  await noMergeCheckbox.check();
  await duplicateWorkbench.getByLabel("逐项核对说明 *").fill(
    "Both reviewed sources describe the same project object within the confirmed scope.",
  );
  await expect(pairReviewedCheckbox).not.toBeChecked();
  await expect(noMergeCheckbox).not.toBeChecked();
  await pairReviewedCheckbox.check();
  await noMergeCheckbox.check();
  const duplicateRequest = page.waitForRequest((item) =>
    item.method() === "PUT" && item.url().endsWith(`/duplicate-resolutions/${duplicatePairId}`),
  );
  await duplicateWorkbench.getByRole("button", { name: "保存人工解析" }).click();
  const duplicateBody = (await duplicateRequest).postDataJSON() as Record<string, unknown>;
  expect(duplicateBody.pair_fingerprint).toBe(duplicatePairFingerprint);
  expect(duplicateBody.decision).toBe("same_object");
  expect(duplicateBody.preferred_snapshot_id).toBe(duplicateRightSnapshotId);
  expect(duplicateBody.expected_project_updated_at).toBe("2026-07-16T10:11:00+08:00");
  expect(duplicateBody.confirm_pair_reviewed).toBe(true);
  expect(duplicateBody.acknowledge_no_merge_or_control_use).toBe(true);
  expect(duplicateBody).not.toHaveProperty("cells");
  expect(duplicateBody).not.toHaveProperty("record_ref");
  await expect(
    duplicateWorkbench.getByText(/两份原始资料仍独立保留/),
  ).toBeVisible();
  await expect(
    duplicateWorkbench.getByText("人工判定同一对象", { exact: true }),
  ).toBeVisible();

  await page.getByRole("button", { name: "管理 G0" }).click();
  const gateControl = page.locator(".project-gates-panel .project-control-form");
  await gateControl.getByLabel("流程状态").selectOption("completed");
  await gateControl.getByLabel("技术状态").selectOption("accepted");
  await gateControl.getByLabel("Gate 证据状态").selectOption("confirmed");
  await gateControl.getByLabel("证据 HTTPS URL").fill("https://example.com/evidence/g0");
  await gateControl.getByLabel("证据标签").fill("G0 verified evidence");
  await gateControl.getByLabel("操作人 *").fill("Gate reviewer");
  await gateControl.getByLabel("原因 *").fill("Prepare G0 with reviewed evidence");
  await gateControl.getByRole("checkbox", { name: /我已核对本次 Gate 范围/ }).check();
  const gateRequest = page.waitForRequest((item) =>
    item.method() === "PUT" && item.url().endsWith(`/certification-projects/${projectId}/gates/G0`),
  );
  await gateControl.getByRole("button", { name: "保存四维状态" }).click();
  const gateBody = (await gateRequest).postDataJSON() as {
    process_status?: string;
    technical_status?: string;
    evidence_status?: string;
    evidence_refs?: Array<{ source_kind?: string; source_ref?: string }>;
    confirm_status_and_evidence_reviewed?: boolean;
  };
  expect(gateBody.process_status).toBe("completed");
  expect(gateBody.technical_status).toBe("accepted");
  expect(gateBody.evidence_status).toBe("confirmed");
  expect(gateBody.evidence_refs?.[0]?.source_kind).toBe("https");
  expect(gateBody.evidence_refs?.[0]?.source_ref).toBe("");
  expect(gateBody.confirm_status_and_evidence_reviewed).toBe(true);

  await page.getByRole("button", { name: "评估能力覆盖 Technical signoff 1" }).click();
  const capabilityControl = page.locator(".project-capability-form");
  await capabilityControl.getByLabel("覆盖处置 *").selectOption("capability_gap");
  await capabilityControl.getByLabel("覆盖范围 *").fill(
    "Current EMC design review coverage for Model A and the reported G1 scope.",
  );
  const capabilityGap = capabilityControl.getByLabel("能力限制或缺口 *");
  await capabilityGap.fill("No confirmed internal backup capability is recorded.");
  await capabilityControl.getByLabel("行动责任人 *").fill("Certification operations owner");
  await capabilityControl.getByLabel("目标日期").fill("2026-08-01");
  await capabilityControl.getByLabel("下一动作 *").fill(
    "Confirm an internal backup reviewer or a separately approved external support route.",
  );
  await capabilityControl.getByLabel("升级触发 *").fill(
    "Escalate before the design review Gate is prepared.",
  );
  await capabilityControl.getByLabel("评估人 *").fill("Coverage reviewer");
  await capabilityControl.getByLabel("本次评估原因 *").fill(
    "Record the current capability gap without assigning or contacting anyone",
  );
  const coverageScopeConfirmed = capabilityControl.getByRole("checkbox", {
    name: /我已核对当前责任分配、覆盖范围和能力限制/,
  });
  const coverageBoundaryConfirmed = capabilityControl.getByRole("checkbox", {
    name: /我确认本评估不完成技术签字、不批准 Gate/,
  });
  await coverageScopeConfirmed.check();
  await coverageBoundaryConfirmed.check();
  await capabilityGap.fill("No confirmed internal primary or backup capability is recorded.");
  await expect(coverageScopeConfirmed).not.toBeChecked();
  await expect(coverageBoundaryConfirmed).not.toBeChecked();
  await coverageScopeConfirmed.check();
  await coverageBoundaryConfirmed.check();
  const capabilityRequest = page.waitForRequest((item) =>
    item.method() === "PUT" && item.url().endsWith(`/signoffs/signoff_1/capability-coverage`),
  );
  await capabilityControl.getByRole("button", { name: "记录能力覆盖评估" }).click();
  const capabilityBody = (await capabilityRequest).postDataJSON() as Record<string, any>;
  expect(capabilityBody.coverage_disposition).toBe("capability_gap");
  expect(capabilityBody.external_support_party).toBe("");
  expect(capabilityBody.expected_project_updated_at).toBe("2026-07-16T10:00:00+08:00");
  expect(capabilityBody.expected_signoff_updated_at).toBe("2026-07-16T10:00:00+08:00");
  expect(capabilityBody.expected_coverage_version).toBe(0);
  expect(capabilityBody.confirm_coverage_scope_and_assignment).toBe(true);
  expect(capabilityBody.acknowledge_plan_not_signoff_or_outreach).toBe(true);
  expect(capabilityCoverageSubmission).toEqual(capabilityBody);
  await expect(capabilityControl.getByText(/签字、Gate 与外部联系均未改变/)).toBeVisible();
  await expect(page.locator(".project-signoff-list article").first().getByText("当前能力缺口", { exact: true })).toBeVisible();
  await expect(page.getByText("0/9", { exact: true }).first()).toBeVisible();

  await page.getByRole("button", { name: "管理签字 Technical signoff 1" }).click();
  const signoffControl = page.locator(".project-signoffs-panel .project-control-form");
  await signoffControl.getByLabel("签字人 *").fill("Technical signer");
  await signoffControl.getByLabel("专业角色 *").fill("EMC engineer");
  await signoffControl.getByLabel("备份人").fill("Backup EMC engineer");
  await signoffControl.getByLabel("操作人 *").fill("Project coordinator");
  await signoffControl.getByLabel("原因 *").fill("Assign the reviewed technical scope");
  await signoffControl.getByRole("checkbox", { name: /我已核对签字范围/ }).check();
  const signoffRequest = page.waitForRequest((item) =>
    item.method() === "PUT" && item.url().endsWith(`/signoffs/signoff_1/assignment`),
  );
  await signoffControl.getByRole("button", { name: "保存责任分配" }).click();
  const signoffBody = (await signoffRequest).postDataJSON() as {
    signer?: string;
    professional_role?: string;
    confirm_signer_scope?: boolean;
  };
  expect(signoffBody.signer).toBe("Technical signer");
  expect(signoffBody.professional_role).toBe("EMC engineer");
  expect(signoffBody.confirm_signer_scope).toBe(true);
  await expect(page.locator(".project-signoff-list article").first().getByText("覆盖评估已失效", { exact: true })).toBeVisible();
  await expect(page.getByText("0/9", { exact: true }).first()).toBeVisible();

  await page.getByRole("button", { name: "登记风险" }).click();
  const riskControl = page.locator(".project-risk-create");
  await riskControl.getByLabel("风险标题 *").fill("Verified project evidence gap");
  await riskControl.getByLabel("来源事实 *").fill("A required source review is still open for the project milestone.");
  await riskControl.getByLabel("严重度").selectOption("high");
  await riskControl.getByLabel("登记人 *").fill("Project coordinator");
  await riskControl.getByLabel("登记原因 *").fill("Record the manually verified project risk");
  await riskControl.getByRole("checkbox", { name: /我已核对风险范围/ }).check();
  const riskRequest = page.waitForRequest((item) =>
    item.method() === "POST" && item.url().endsWith(`/certification-projects/${projectId}/risks`),
  );
  await riskControl.getByRole("button", { name: "登记风险" }).click();
  const riskBody = (await riskRequest).postDataJSON() as {
    severity?: string;
    evidence_status?: string;
    confirm_risk_scope_and_evidence?: boolean;
  };
  expect(riskBody.severity).toBe("high");
  expect(riskBody.evidence_status).toBe("candidate");
  expect(riskBody.confirm_risk_scope_and_evidence).toBe(true);

  await expect(page.getByRole("button", { name: `管理风险 ${mockRisk.title}` })).toBeVisible();
  await page.getByRole("button", { name: `管理风险 ${mockRisk.title}` }).click();
  const transitionControl = page.locator(".project-risk-transition");
  await transitionControl.getByLabel("升级风险说明 *").fill("Escalate after the documented trigger was reached.");
  await transitionControl.getByLabel("操作人 *").fill("Project coordinator");
  await transitionControl.getByLabel("原因 *").fill("Escalate the verified schedule risk");
  await transitionControl.getByRole("checkbox", { name: /我已核对本次风险状态/ }).check();
  const transitionRequest = page.waitForRequest((item) =>
    item.method() === "POST" && item.url().endsWith(`/risks/${mockRisk.risk_id}/transition`),
  );
  await transitionControl.getByRole("button", { name: "升级风险" }).click();
  const transitionBody = (await transitionRequest).postDataJSON() as {
    action?: string;
    expected_updated_at?: string;
    confirm_transition_scope_and_evidence?: boolean;
  };
  expect(transitionBody.action).toBe("escalate");
  expect(transitionBody.expected_updated_at).toBe(mockRisk.updated_at);
  expect(transitionBody.confirm_transition_scope_and_evidence).toBe(true);

  const workPlan = page.locator(".project-work-plan");
  await expect(workPlan.getByText("尚无项目行动计划", { exact: true })).toBeVisible();
  await workPlan.getByRole("button", { name: "建立计划项" }).click();
  const workPlanForm = workPlan.locator(".project-work-plan-form");
  const workItemTitle = workPlanForm.getByLabel("标题 *");
  await workItemTitle.fill("Confirm the first project scope");
  await workPlanForm.getByLabel("完成定义 / 输出说明").fill(
    "Produce a reviewable record of product, model, market, and source scope.",
  );
  await workPlanForm.getByLabel("责任人 *").fill("Project coordinator");
  await workPlanForm.getByLabel("截止日期").fill("2026-08-01");
  await workPlanForm.getByLabel("本机操作人 *").fill("Project coordinator");
  await workPlanForm.getByLabel("本次原因 *").fill(
    "Record the manually agreed first project action",
  );
  const planScopeConfirmed = workPlanForm.getByRole("checkbox", {
    name: /我已核对本项范围、责任、Gate 与前置依赖/,
  });
  const planBoundaryConfirmed = workPlanForm.getByRole("checkbox", {
    name: /我确认该计划只写本机/,
  });
  await planScopeConfirmed.check();
  await planBoundaryConfirmed.check();
  await expect(planScopeConfirmed).toBeChecked();
  await expect(planBoundaryConfirmed).toBeChecked();
  await workItemTitle.fill("Confirm the reviewed first project scope");
  await expect(planScopeConfirmed).not.toBeChecked();
  await expect(planBoundaryConfirmed).not.toBeChecked();
  await planScopeConfirmed.check();
  await planBoundaryConfirmed.check();
  const workPlanRequest = page.waitForRequest((item) =>
    item.method() === "POST" && item.url().endsWith(`/certification-projects/${projectId}/work-items`),
  );
  await workPlanForm.getByRole("button", { name: "建立计划项" }).click();
  const workPlanBody = (await workPlanRequest).postDataJSON() as Record<string, any>;
  expect(workPlanBody.title).toBe("Confirm the reviewed first project scope");
  expect(workPlanBody.expected_project_updated_at).toBe("2026-07-16T10:00:00+08:00");
  expect(workPlanBody.confirm_plan_scope_and_dependencies).toBe(true);
  expect(workPlanBody.acknowledge_local_plan_only_no_external_task).toBe(true);
  expect(workPlanBody).not.toHaveProperty("status");
  expect(workPlanSubmission).toEqual(workPlanBody);
  await expect(workPlan.getByText("当前下一动作 · 已计划", { exact: true })).toBeVisible();
  await expect(workPlan.getByText("Confirm the reviewed first project scope", { exact: true })).toHaveCount(2);
  await expect(workPlan.getByText("修改历史 · 1", { exact: true })).toBeVisible();
  await expect(page.getByText("0/9", { exact: true }).first()).toBeVisible();

  const projectChecklists = page.locator(".project-checklist-panel");
  await expect(projectChecklists.getByText("当前项目还没有 Checklist", { exact: true })).toBeVisible();
  expect(checklistTemplateListGetCount).toBe(0);
  await projectChecklists.getByRole("button", { name: "从固定模板建立" }).click();
  const checklistForm = projectChecklists.locator(".project-checklist-form");
  await checklistForm.getByLabel("已发布固定模板 *").selectOption(checklistTemplateVersionId);
  expect(checklistTemplateListGetCount).toBe(1);
  await expect(checklistForm.getByRole("region", { name: "待核对固定模板" })).toContainText(checklistTemplate.scope_note);
  await expect(checklistForm.getByRole("link", { name: /新窗口回放固定版本/ })).toHaveAttribute("target", "_blank");
  await checklistForm.getByLabel("本机操作人 *").fill("Project coordinator");
  const checklistReason = checklistForm.getByLabel("建立原因 *");
  await checklistReason.fill("Use the reviewed fixed DVT checklist for this project");
  const checklistScopeConfirmed = checklistForm.getByRole("checkbox", {
    name: /我已回放并核对固定模板版本的用途、阶段、范围限制和检查项/,
  });
  const checklistBoundaryConfirmed = checklistForm.getByRole("checkbox", {
    name: /我理解本动作只建立项目副本/,
  });
  await checklistScopeConfirmed.check();
  await checklistBoundaryConfirmed.check();
  await checklistReason.fill("Use the reviewed fixed DVT checklist for the current project");
  await expect(checklistScopeConfirmed).not.toBeChecked();
  await expect(checklistBoundaryConfirmed).not.toBeChecked();
  await checklistScopeConfirmed.check();
  await checklistReason.press("Enter");
  expect(checklistPostCount).toBe(0);
  await expect(checklistForm.getByRole("button", { name: "确认建立项目副本" })).toBeDisabled();
  await checklistBoundaryConfirmed.check();
  const checklistRequest = page.waitForRequest((item) =>
    item.method() === "POST" && item.url().endsWith(`/certification-projects/${projectId}/checklists`),
  );
  await checklistForm.getByRole("button", { name: "确认建立项目副本" }).click();
  const checklistBody = (await checklistRequest).postDataJSON() as Record<string, any>;
  expect(checklistBody.template_version_id).toBe(checklistTemplateVersionId);
  expect(checklistBody.expected_project_updated_at).toBe(checklistExpectedProjectUpdatedAt);
  expect(checklistBody.confirm_template_version_and_scope_reviewed).toBe(true);
  expect(checklistBody.acknowledge_copy_has_no_execution_or_approval).toBe(true);
  expect(checklistSubmission).toEqual(checklistBody);
  expect(checklistPostCount).toBe(1);
  await expect(projectChecklists.getByText("项目 Checklist 已建立", { exact: true })).toBeVisible();
  await expect(projectChecklists.getByText(checklistTemplate.title, { exact: true })).toBeVisible();
  await expect(projectChecklists.getByText("1 份 · 2 项", { exact: true })).toBeVisible();
  await expect(checklistForm).toHaveCount(0);
  await expect(projectChecklists.getByText(checklistItems[0].check_item, { exact: true })).toHaveCount(0);
  await projectChecklists.getByText("查看适用范围与 2 项内容", { exact: true }).click();
  await expect(projectChecklists.getByText(checklistItems[0].check_item, { exact: true })).toBeVisible();
  const checklistExecution = projectChecklists.locator(".project-checklist-execution");
  await expect(checklistExecution.getByText("人工分配、记录结果与偏差", { exact: true })).toBeVisible();
  await expect(checklistExecution.getByText("尚未分配责任或记录执行状态", { exact: true })).toHaveCount(2);
  await checklistExecution.getByRole("button", { name: "记录" }).first().click();
  const checklistExecutionForm = checklistExecution.locator(".project-checklist-execution-form");
  await checklistExecutionForm.getByLabel("执行责任人 *").fill("EMC owner");
  await checklistExecutionForm.getByLabel("计划日期").fill("2026-08-08");
  await checklistExecutionForm.getByLabel("执行状态 *").selectOption("in_progress");
  await checklistExecutionForm.getByLabel("执行事实或状态说明").fill("The project sample and method are being checked manually.");
  await checklistExecutionForm.getByLabel("HTTPS 原始来源").fill("https://example.com/project-checklist/evidence-1");
  await checklistExecutionForm.getByLabel("证据标签").fill("Project checklist execution evidence");
  await checklistExecutionForm.getByLabel("证据状态").selectOption("confirmed");
  await checklistExecutionForm.getByLabel("最小定位备注").fill("Reviewed for this project item.");
  await checklistExecutionForm.getByLabel("本机操作人 *").fill("Project coordinator");
  await checklistExecutionForm.getByLabel("本次更新原因 *").fill("Record the manually verified checklist execution state");
  await checklistExecutionForm.getByRole("checkbox", { name: /我已核对本项目固定副本中的具体检查项/ }).check();
  await checklistExecutionForm.getByRole("checkbox", { name: /我理解本记录不会自动创建风险或 NCR/ }).check();
  const checklistExecutionRequest = page.waitForRequest((item) =>
    item.method() === "PUT" && item.url().endsWith(`/items/${checklistItems[0].source_item_id}/execution`),
  );
  await checklistExecutionForm.getByRole("button", { name: "确认保存执行记录" }).click();
  const checklistExecutionBody = (await checklistExecutionRequest).postDataJSON() as Record<string, any>;
  expect(checklistExecutionBody.expected_project_updated_at).toBe("2026-07-16T10:15:00+08:00");
  expect(checklistExecutionBody.expected_execution_version).toBe(0);
  expect(checklistExecutionBody.status).toBe("in_progress");
  expect(checklistExecutionBody.confirm_item_scope_and_evidence_reviewed).toBe(true);
  expect(checklistExecutionBody.acknowledge_execution_not_ncr_signoff_or_gate).toBe(true);
  expect(checklistExecutionSubmission).toEqual(checklistExecutionBody);
  await expect(checklistExecution.getByText("执行记录已保存为新版本", { exact: true })).toBeVisible();
  await expect(checklistExecution.locator(".badge").filter({ hasText: /^进行中$/ })).toBeVisible();
  await expect(checklistExecution.getByText("EMC owner · 2026-08-08 · 第 1 版", { exact: true })).toBeVisible();
  await expect(checklistExecutionForm.getByRole("link", { name: "Project checklist execution evidence" })).toHaveAttribute(
    "href",
    "https://example.com/project-checklist/evidence-1",
  );
  const retainedChecklistEvidence = checklistExecutionForm.locator(".control-evidence-fields__retained");
  await expect(retainedChecklistEvidence.getByText("已人工确认", { exact: true })).toBeVisible();
  await expect(retainedChecklistEvidence.getByText("Reviewed for this project item.", { exact: true })).toBeVisible();
  await expect(checklistExecutionForm.getByText(/当前内容未变化/)).toBeVisible();
  await expect(checklistExecutionForm.getByRole("button", { name: "确认保存执行记录" })).toBeDisabled();

  await checklistExecutionForm.getByLabel("执行状态 *").selectOption("completed");
  await checklistExecutionForm.getByLabel("执行事实或状态说明 *").fill("The sample, controlled material version, and worst-case condition record were reviewed.");
  await checklistExecutionForm.getByLabel("本次更新原因 *").fill("Complete the item after reviewing the controlled execution evidence");
  await checklistExecutionForm.getByRole("checkbox", { name: /我已核对本项目固定副本中的具体检查项/ }).check();
  await checklistExecutionForm.getByRole("checkbox", { name: /我理解本记录不会自动创建风险或 NCR/ }).check();
  const completedExecutionRequest = page.waitForRequest((item) =>
    item.method() === "PUT" && item.url().endsWith(`/items/${checklistItems[0].source_item_id}/execution`),
  );
  await checklistExecutionForm.getByRole("button", { name: "确认保存执行记录" }).click();
  const completedExecutionBody = (await completedExecutionRequest).postDataJSON() as Record<string, any>;
  expect(completedExecutionBody.expected_execution_version).toBe(1);
  expect(completedExecutionBody.status).toBe("completed");
  await expect(checklistExecution.locator(".badge").filter({ hasText: /^已完成$/ })).toHaveCount(2);
  await expect(checklistExecution.getByRole("button", { name: "复盘" })).toHaveCount(2);

  await checklistExecution.getByRole("button", { name: "复盘" }).first().click();
  const retrospectiveForm = checklistExecution.locator(".project-checklist-retrospective-form");
  await expect(retrospectiveForm.getByText("请至少修改领域、模块或检查项内容中的一项。", { exact: true })).toBeVisible();
  await retrospectiveForm.getByLabel("复盘事实与改进理由 *").fill("The project showed that the original wording omitted the worst-case condition record.");
  await retrospectiveForm.getByLabel("本机提议人 *").fill("Project coordinator");
  await retrospectiveForm.getByLabel("建立建议原因 *").fill("Return one evidence-backed lesson to the template owner");
  await checklistExecution.getByRole("button", { name: "复盘" }).nth(1).click();
  await expect(retrospectiveForm.locator(".project-checklist-execution-form__title strong")).toHaveText(checklistItems[1].check_item);
  await expect(retrospectiveForm.getByLabel("复盘事实与改进理由 *")).toHaveValue("");
  await expect(retrospectiveForm.getByLabel("本机提议人 *")).toHaveValue("");
  await checklistExecution.getByRole("button", { name: "复盘" }).first().click();
  await retrospectiveForm.getByLabel("复盘事实与改进理由 *").fill("The project showed that the original wording omitted the worst-case condition record.");
  await retrospectiveForm.getByLabel("本机提议人 *").fill("Project coordinator");
  await retrospectiveForm.getByLabel("建立建议原因 *").fill("Return one evidence-backed lesson to the template owner");
  await retrospectiveForm.getByRole("checkbox", { name: /我已核对绑定的执行版本/ }).check();
  await retrospectiveForm.getByRole("checkbox", { name: /我理解本次只形成待审核建议/ }).check();
  await expect(retrospectiveForm.getByRole("button", { name: "保存复盘建议" })).toBeDisabled();
  await retrospectiveForm.getByLabel("修改后的检查项 *").fill("Verify the sample, controlled material version, and worst-case condition record.");
  await retrospectiveForm.getByRole("checkbox", { name: /我已核对绑定的执行版本/ }).check();
  await retrospectiveForm.getByRole("checkbox", { name: /我理解本次只形成待审核建议/ }).check();
  const retrospectiveRequest = page.waitForRequest((item) =>
    item.method() === "POST" && item.url().endsWith("/retrospective-suggestions"),
  );
  await retrospectiveForm.getByRole("button", { name: "保存复盘建议" }).click();
  const retrospectiveBody = (await retrospectiveRequest).postDataJSON() as Record<string, any>;
  expect(retrospectiveBody.execution_version_id).toBe("cwcheckexecv_88888888888888888888");
  expect(retrospectiveBody.expected_execution_version).toBe(2);
  expect(retrospectiveBody.confirm_execution_and_evidence_reviewed).toBe(true);
  expect(retrospectiveBody.acknowledge_suggestion_does_not_change_template).toBe(true);
  expect(checklistRetrospectiveSubmission).toEqual(retrospectiveBody);
  await expect(retrospectiveForm.getByText("复盘建议已保存，等待模板责任人审核", { exact: true })).toBeVisible();
  await expect(retrospectiveForm.getByText("待审核", { exact: true })).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "评估能力覆盖 Technical signoff 1" }).click();
  await expect(page.locator(".project-capability-form")).toBeVisible();
  const controlDimensions = await page.evaluate(() => ({
    clientWidth: document.documentElement.clientWidth,
    scrollWidth: document.documentElement.scrollWidth,
  }));
  expect(
    controlDimensions.scrollWidth,
    `active project controls overflowed by ${controlDimensions.scrollWidth - controlDimensions.clientWidth}px`,
  ).toBeLessThanOrEqual(controlDimensions.clientWidth + 1);
});

test("nonconformity closure requires completed actions and confirmed verification evidence", async ({ page }) => {
  const projectId = "cwproject_1234567890abcdef1234";
  const nonconformityId = "cwncr_1234567890abcdef1234";
  const workItemId = "cwworkitem_1234567890abcdef1234";
  const projectUpdatedAt = "2026-07-16T19:00:00+08:00";
  const findingEvidence = {
    source_kind: "https",
    source_ref: "",
    source_url: "https://example.com/lab/finding-001",
    source_version: "",
    label: "Original reviewed lab finding",
    evidence_status: "confirmed",
    note: "Reviewed against the tested configuration.",
  };
  const workItem = {
    work_item_id: workItemId,
    project_id: projectId,
    item_type: "action",
    gate_code: "G3",
    title: "Implement and review the corrective action",
    description: "Complete the reviewed correction before effectiveness verification.",
    owner: "Corrective action owner",
    status: "completed",
    due_date: "2026-07-20",
    blocked_reason: "",
    completion_note: "Correction completed and independently reviewed.",
    dependency_ids: [],
    dependencies_ready: true,
    sequence_no: 1,
    current_version: 4,
    created_by: "Project coordinator",
    reason: "Record the controlled corrective action",
    created_at: "2026-07-16T18:00:00+08:00",
    updated_at: "2026-07-16T18:40:00+08:00",
    versions: [],
  };
  const version = {
    nonconformity_version_id: "cwncrv_1234567890abcdef1234",
    nonconformity_id: nonconformityId,
    project_id: projectId,
    version_no: 4,
    gate_code: "G3",
    origin_type: "lab_test",
    title: "Conducted emission result exceeded the reviewed limit",
    observed_fact: "The reviewed laboratory result exceeded the stated limit at one frequency.",
    requirement_ref: "Reviewed report section 4.2",
    affected_scope: "Model A sample and the reviewed test configuration.",
    severity: "high",
    owner: "EMC technical owner",
    target_date: "2026-07-25",
    status: "verification_pending",
    root_cause_state: "confirmed",
    root_cause_method: "5 Whys and bench reproduction",
    root_cause_summary: "The technical owner confirmed the assembly grounding path as the bounded root cause.",
    corrective_work_item_ids: [workItemId],
    verification_summary: "The completed correction is awaiting independent effectiveness evidence.",
    finding_evidence_refs: [findingEvidence],
    verification_evidence_refs: [],
    changed_by: "Verification owner",
    reason: "Move the completed correction into verification",
    created_at: "2026-07-16T18:50:00+08:00",
  };
  const nonconformity = {
    ...version,
    current_version: 4,
    updated_at: projectUpdatedAt,
    corrective_work_items: [workItem],
    closure_gate: {
      root_cause_confirmed: true,
      corrective_actions_linked: true,
      corrective_actions_completed: true,
      verification_summary_present: true,
      confirmed_verification_evidence: false,
      ready_for_closure: false,
    },
    versions: [version],
  };
  let currentDetail: any = {
    project: {
      project_id: projectId,
      status: "active",
      product: "Verified product family",
      product_models: ["Model A"],
      target_markets: ["EU"],
      updated_at: projectUpdatedAt,
    },
    work_items: [workItem],
    nonconformities: [nonconformity],
  };
  let updateBody: Record<string, any> | null = null;

  await page.route(`**/api/v1/certification-projects/${projectId}`, async (route) => {
    await route.fulfill({ json: currentDetail });
  });
  await page.route(
    `**/api/v1/certification-projects/${projectId}/nonconformities/${nonconformityId}`,
    async (route) => {
      updateBody = route.request().postDataJSON() as Record<string, any>;
      const closedAt = "2026-07-16T19:10:00+08:00";
      const closedVersion = {
        ...version,
        nonconformity_version_id: "cwncrv_abcdef1234567890abcd",
        version_no: 5,
        status: "closed",
        verification_summary: updateBody.verification_summary,
        verification_evidence_refs: updateBody.verification_evidence_refs,
        changed_by: updateBody.actor,
        reason: updateBody.reason,
        created_at: closedAt,
      };
      currentDetail = {
        ...currentDetail,
        project: { ...currentDetail.project, updated_at: closedAt },
        nonconformities: [{
          ...closedVersion,
          current_version: 5,
          updated_at: closedAt,
          corrective_work_items: [workItem],
          closure_gate: {
            root_cause_confirmed: true,
            corrective_actions_linked: true,
            corrective_actions_completed: true,
            verification_summary_present: true,
            confirmed_verification_evidence: true,
            ready_for_closure: true,
          },
          versions: [closedVersion, version],
        }],
      };
      await route.fulfill({ json: currentDetail });
    },
  );

  await page.setViewportSize({ width: 390, height: 844 });
  await openProductRoute(
    page,
    `/compliance-watch/projects/${projectId}/nonconformities/${nonconformityId}`,
  );
  await expect(page.getByRole("heading", { level: 1, name: version.title })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "根因分析" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "整改行动" })).toBeVisible();
  await expect(page.getByText("条件不足，暂不能关闭", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Export PDF" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Submit Verification" })).toHaveCount(0);

  await page.getByLabel("目标状态").selectOption("closed");
  await page.getByLabel("验证说明").fill(
    "Independent retest confirmed effectiveness for the reviewed configuration.",
  );
  const verificationFields = page.locator("fieldset.ncr-evidence-fields").filter({
    hasText: "新增验证证据",
  });
  await verificationFields.getByLabel("HTTPS 原始来源").fill(
    "https://example.com/lab/retest-001",
  );
  await verificationFields.getByLabel("证据标签").fill("Independent retest evidence");
  await verificationFields.getByLabel("证据状态").selectOption("confirmed");
  await verificationFields.getByLabel("最小定位备注").fill(
    "Reviewed for the same product and test configuration.",
  );
  await page.getByLabel("本机操作人 *").fill("Verification owner");
  await page.getByLabel("本次原因 *").fill(
    "Close only after reviewing independent effectiveness evidence",
  );
  await page.getByRole("checkbox", { name: /我已核对根因状态、整改行动/ }).check();
  await page.getByRole("checkbox", { name: /关闭不会自动批准 Gate/ }).check();

  const updateRequest = page.waitForRequest((request) =>
    request.method() === "PUT"
      && request.url().endsWith(
        `/certification-projects/${projectId}/nonconformities/${nonconformityId}`,
      ),
  );
  await page.getByRole("button", { name: "验证并关闭" }).click();
  await updateRequest;
  expect(updateBody?.status).toBe("closed");
  expect(updateBody?.expected_project_updated_at).toBe(projectUpdatedAt);
  expect(updateBody?.expected_nonconformity_version).toBe(4);
  expect(updateBody?.corrective_work_item_ids).toEqual([workItemId]);
  expect(updateBody?.verification_evidence_refs).toHaveLength(1);
  expect(updateBody?.verification_evidence_refs[0].evidence_status).toBe("confirmed");
  expect(updateBody?.confirm_analysis_actions_and_evidence).toBe(true);
  expect(updateBody?.acknowledge_closure_not_gate_signoff_or_risk).toBe(true);
  expect(updateBody).not.toHaveProperty("gate_decision");
  expect(updateBody).not.toHaveProperty("signoff_status");

  await expect(page.getByText("已验证关闭", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("关闭资料已满足", { exact: true })).toBeVisible();
  const dimensions = await page.evaluate(() => ({
    clientWidth: document.documentElement.clientWidth,
    scrollWidth: document.documentElement.scrollWidth,
  }));
  expect(
    dimensions.scrollWidth,
    `nonconformity detail overflowed by ${dimensions.scrollWidth - dimensions.clientWidth}px`,
  ).toBeLessThanOrEqual(dimensions.clientWidth + 1);
});

test("review form resets across routes and enforces both stale review states", async ({ page }) => {
  const candidateA = "cwintake_aaaaaaaaaaaaaaaaaaaa";
  const candidateB = "cwintake_bbbbbbbbbbbbbbbbbbbb";
  const candidateC = "cwintake_cccccccccccccccccccc";
  const candidateD = "cwintake_dddddddddddddddddddd";
  await page.route("**/api/v1/certification-intake/*/review", async (route) => {
    const candidateId = new URL(route.request().url()).pathname.split("/").at(-2) ?? "";
    const archived = candidateId === candidateC;
    const changedSnapshot = candidateId === candidateD;
    const hasDraft = candidateId === candidateA || archived || changedSnapshot;
    await route.fulfill({
      json: {
        candidate: {
          candidate_id: candidateId,
          title: archived ? "Archived Candidate" : changedSnapshot ? "Changed Candidate" : hasDraft ? "Candidate A" : "Candidate B",
          dominant_category: "emc",
          signal_strength: "high",
          evidence_status: "candidate",
          hit_count: 1,
          hit_count_30d: 1,
          latest_hit: "2026-07-16T00:00:00+08:00",
          category_counts: { emc: 1 },
          matched_terms: ["EMC"],
          promotion_status: "blocked",
        },
        candidate_snapshot_hash: (changedSnapshot ? "d" : hasDraft ? "a" : "b").repeat(64),
        coverage: {},
        review: hasDraft ? {
          candidate_id: candidateId,
          candidate_snapshot_hash: "a".repeat(64),
          status: "draft",
          product: archived ? "Archived Product" : "Product A",
          product_models: [archived ? "ARCH-1" : "A-1"],
          target_markets: ["EU"],
          current_gate: "G0",
          evidence_scope: archived ? "Archived evidence" : "Candidate A evidence",
          project_owner: "",
          reviewer: "Reviewer A",
          reason: "initial review",
          current_version: 1,
          created_at: "2026-07-16T00:00:00+08:00",
          updated_at: "2026-07-16T00:00:00+08:00",
        } : null,
        versions: [],
        selection_gate: {
          status: archived || changedSnapshot ? "stale" : hasDraft ? "draft" : "not_started",
          ready_for_confirmation: false,
          missing_fields: hasDraft ? [] : ["product"],
          formal_promotion_eligible: false,
          promotion_blockers: archived
            ? [{ code: "candidate_missing_from_current_intake", label: "候选已从当前 intake 投影消失，历史仅可回放" }]
            : changedSnapshot
              ? [{ code: "candidate_snapshot_stale", label: "候选证据快照已变化" }]
            : [{ code: "human_confirmation_required", label: "试点仍需人工确认" }],
        },
        boundary: {
          upstream_write: false,
          external_write: false,
          formal_project_created: false,
        },
      },
    });
  });

  await openProductRoute(page, `/compliance-watch/certification-intake/${candidateA}/review`);
  const product = page.locator('input[placeholder="已核对的产品或产品系列"]');
  await expect(product).toHaveValue("Product A");

  await page.evaluate((nextCandidate) => {
    window.history.pushState({}, "", `/compliance-watch/certification-intake/${nextCandidate}/review`);
    window.dispatchEvent(new PopStateEvent("popstate"));
  }, candidateB);
  await expect(page).toHaveURL(new RegExp(`${candidateB}/review$`));
  await expect(product).toHaveValue("");

  await page.evaluate((nextCandidate) => {
    window.history.pushState({}, "", `/compliance-watch/certification-intake/${nextCandidate}/review`);
    window.dispatchEvent(new PopStateEvent("popstate"));
  }, candidateC);
  await expect(page).toHaveURL(new RegExp(`${candidateC}/review$`));
  await expect(product).toHaveValue("Archived Product");
  await expect(product).toBeDisabled();
  await expect(page.getByText("历史只读", { exact: true })).toBeVisible();
  await expect(page.getByText("这条线索已不在当前资料范围中，不再评估是否可建档；当前内容只用于查看历史。")).toBeVisible();
  await expect(page.getByText("最小试点范围字段已齐；项目责任和技术签字仍以下方阻断为准。")).toHaveCount(0);
  const reviewFields = page.locator(".intake-review-fields");
  await expect(reviewFields).toHaveAttribute("disabled", "");
  expect(
    await reviewFields.locator("input, select, textarea").evaluateAll((controls) =>
      controls.length > 0 && controls.every((control) => control.matches(":disabled")),
    ),
  ).toBe(true);
  await expect(page.getByText("以下内容是上次保存的脱敏历史记录，只能查看，不能编辑、保存或建档。")).toBeVisible();
  const intakeLinks = page.getByRole("link", { name: "返回认证接管台" });
  await expect(intakeLinks).toHaveCount(2);
  for (let index = 0; index < 2; index += 1) {
    await expect(intakeLinks.nth(index)).toHaveAttribute(
      "href",
      "/compliance-watch/certification-intake",
      "/compliance-watch/projects",
    );
  }
  await expect(page.getByRole("button", { name: "保存草稿" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "标记为待人工确认" })).toBeDisabled();

  await page.evaluate((nextCandidate) => {
    window.history.pushState({}, "", `/compliance-watch/certification-intake/${nextCandidate}/review`);
    window.dispatchEvent(new PopStateEvent("popstate"));
  }, candidateD);
  await expect(page).toHaveURL(new RegExp(`${candidateD}/review$`));
  const staleAcknowledgement = page.getByRole("checkbox", { name: /我已重新打开并核对候选资料/ });
  await expect(staleAcknowledgement).toBeVisible();
  await page.getByLabel("保存原因 *").fill("rechecked changed candidate evidence");
  const saveDraft = page.getByRole("button", { name: "保存草稿" });
  await expect(saveDraft).toBeDisabled();
  await staleAcknowledgement.check();
  await expect(saveDraft).toBeEnabled();

  const putRequest = page.waitForRequest((request) =>
    request.method() === "PUT" && request.url().endsWith(`/${candidateD}/review`),
  );
  await saveDraft.click();
  const payload = (await putRequest).postDataJSON() as {
    candidate_snapshot_hash?: string;
    reviewed_previous_snapshot_hash?: string | null;
  };
  expect(payload.candidate_snapshot_hash).toBe("d".repeat(64));
  expect(payload.reviewed_previous_snapshot_hash).toBe("a".repeat(64));
  await expect(page.getByText("草稿 v1 已保存")).toBeVisible();
});

test("nested target routes reject a target from another source context", async ({ page }) => {
  await page.route("**/api/v1/**", async (route) => {
    const pathname = new URL(route.request().url()).pathname;
    if (pathname === "/api/v1/sources/source-b") {
      await route.fulfill({
        json: {
          source_id: "source-b",
          name: "Source B",
          official_domain: "example.com",
          status: "active_test",
          targets: [],
        },
      });
      return;
    }
    if (pathname === "/api/v1/targets/target-a/versions") {
      await route.fulfill({ json: { items: [], total: 0 } });
      return;
    }
    if (pathname === "/api/v1/targets/target-a") {
      await route.fulfill({
        json: {
          target_id: "target-a",
          source_id: "source-a",
          name: "Target from source A",
          canonical_url: "https://example.com/regulation",
          monitoring_intent: "Monitor official changes",
          frequency: "weekly",
          status: "active_test",
          source_status: "active_test",
          official_domain: "example.com",
          current_version: 1,
          topics: [],
          standards: [],
          products: [],
          markets: [],
          change_types: [],
          exclusions: [],
        },
      });
      return;
    }
    await route.continue();
  });

  for (const suffix of ["edit", "test", "versions"]) {
    await openProductRoute(
      page,
      `/compliance-watch/sources/source-b/targets/target-a/${suffix}`,
    );
    await expect(
      page.getByText("监控目标不属于当前来源，请从正确的来源详情进入。"),
    ).toBeVisible();
  }
});

test.describe("390px responsive safety", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("candidate intake keeps evidence review visible without inner horizontal scrolling", async ({ page }) => {
    await openProductRoute(page, "/compliance-watch/certification-intake?signal_strength=high");

    const tableWrap = page.locator(".intake-table-panel .table-wrap");
    const firstRow = page.locator(".intake-table tbody tr").first();
    await expect(firstRow.getByText(/候选证据 · \d+ 条样本 · 特异文档 \d+\/\d+ 份可读/)).toBeVisible();
    await expect(firstRow.getByRole("link", { name: /^核对证据 / })).toBeVisible();

    const dimensions = await tableWrap.evaluate((element) => ({
      clientWidth: element.clientWidth,
      scrollWidth: element.scrollWidth,
    }));
    expect(dimensions.scrollWidth).toBeLessThanOrEqual(dimensions.clientWidth);

    const detailResponse = page.waitForResponse((response) =>
      /\/api\/v1\/certification-intake\/cwintake_[0-9a-f]{20}$/.test(response.url()),
    );
    await firstRow.getByRole("link", { name: /^核对证据 / }).click();
    expect((await detailResponse).ok()).toBeTruthy();
    await expect(page.getByRole("heading", { level: 2, name: "晋升阻断条件" })).toBeVisible();
  });

  test("implemented routes do not create page-level horizontal overflow", async ({ page, request }) => {
    const routes = [
      "/compliance-watch/overview",
      "/compliance-watch/certification-intake",
      "/compliance-watch/sources",
      "/compliance-watch/sources/candidates",
      "/compliance-watch/changes",
      "/compliance-watch/digests/weekly",
      "/compliance-watch/standards",
      "/compliance-watch/knowledge?q=EMC",
      "/compliance-watch/system/structured-sources",
      "/compliance-watch/system/operations",
      "/compliance-watch/system/runs",
      "/compliance-watch/system/retention",
    ];

    const sourcesResponse = await request.get("/api/v1/sources");
    expect(sourcesResponse.ok()).toBeTruthy();
    const sources = (await sourcesResponse.json()) as { items?: Array<{ source_id?: string }> };
    const sourceId = sources.items?.[0]?.source_id;
    if (sourceId) {
      const encodedSource = encodeURIComponent(sourceId);
      routes.push(
        `/compliance-watch/sources/${encodedSource}`,
        `/compliance-watch/sources/${encodedSource}/edit`,
        `/compliance-watch/sources/${encodedSource}/targets/new`,
      );
      const sourceResponse = await request.get(`/api/v1/sources/${encodedSource}`);
      expect(sourceResponse.ok()).toBeTruthy();
      const source = (await sourceResponse.json()) as { targets?: Array<{ target_id?: string }> };
      const targetId = source.targets?.[0]?.target_id;
      if (targetId) {
        const encodedTarget = encodeURIComponent(targetId);
        routes.push(
          `/compliance-watch/sources/${encodedSource}/targets/${encodedTarget}/edit`,
          `/compliance-watch/sources/${encodedSource}/targets/${encodedTarget}/test`,
          `/compliance-watch/sources/${encodedSource}/targets/${encodedTarget}/versions`,
        );
      }
    }

    const intakeResponse = await request.get("/api/v1/certification-intake?limit=3");
    expect(intakeResponse.ok()).toBeTruthy();
    const intake = (await intakeResponse.json()) as {
      items?: Array<{ candidate_id?: string }>;
    };
    const intakeCandidateIds = (intake.items ?? [])
      .map((item) => item.candidate_id)
      .filter((candidateId): candidateId is string => Boolean(candidateId));
    const intakeCandidateId = intakeCandidateIds[0];
    if (intakeCandidateId) {
      routes.push(
        `/compliance-watch/certification-intake/${encodeURIComponent(intakeCandidateId)}`,
        `/compliance-watch/certification-intake/${encodeURIComponent(intakeCandidateId)}/review`,
      );
    }
    if (intakeCandidateIds.length >= 2) {
      routes.push(
        `/compliance-watch/certification-intake?compare=${intakeCandidateIds.map(encodeURIComponent).join("%2C")}`,
      );
    }

    const changesResponse = await request.get("/api/v1/changes?limit=1");
    expect(changesResponse.ok()).toBeTruthy();
    const changes = (await changesResponse.json()) as { items?: Array<{ event_id?: string }> };
    const eventId = changes.items?.[0]?.event_id;
    if (eventId) {
      const encoded = encodeURIComponent(eventId);
      routes.push(
        `/compliance-watch/changes/${encoded}`,
        `/compliance-watch/changes/${encoded}/notification-preview`,
      );
    }

    const standardsResponse = await request.get("/api/v1/normative-documents?limit=1");
    expect(standardsResponse.ok()).toBeTruthy();
    const standards = (await standardsResponse.json()) as {
      items?: Array<{ document_id?: string }>;
    };
    const documentId = standards.items?.[0]?.document_id;
    if (documentId) {
      const encodedDocument = encodeURIComponent(documentId);
      routes.push(`/compliance-watch/standards/${encodedDocument}`);
      const standardResponse = await request.get(
        `/api/v1/normative-documents/${encodedDocument}`,
      );
      expect(standardResponse.ok()).toBeTruthy();
      const standard = (await standardResponse.json()) as {
        clauses?: Array<{ clause_id?: string }>;
        versions?: Array<{ version_id?: string }>;
      };
      const versionIds = (standard.versions ?? [])
        .map((version) => version.version_id)
        .filter((versionId): versionId is string => Boolean(versionId));
      if (versionIds.length >= 2) {
        routes.push(
          `/compliance-watch/standards/${encodedDocument}/compare?from=${encodeURIComponent(versionIds[1])}&to=${encodeURIComponent(versionIds[0])}`,
        );
      }
      const clauseId = standard.clauses?.[0]?.clause_id;
      if (clauseId) {
        routes.push(
          `/compliance-watch/standards/${encodedDocument}/clauses/${encodeURIComponent(clauseId)}`,
        );
      }
    }

    const structuredSourcesResponse = await request.get("/api/v1/structured-sources?limit=1");
    expect(structuredSourcesResponse.ok()).toBeTruthy();
    const structuredSources = (await structuredSourcesResponse.json()) as {
      items?: Array<{ source_id?: string }>;
    };
    const structuredSourceId = structuredSources.items?.[0]?.source_id;
    if (structuredSourceId) {
      routes.push(
        `/compliance-watch/system/structured-sources/${encodeURIComponent(structuredSourceId)}`,
      );
    }

    const runsResponse = await request.get("/api/v1/system/runs?limit=1");
    expect(runsResponse.ok()).toBeTruthy();
    const runs = (await runsResponse.json()) as { items?: Array<{ run_id?: string }> };
    const runId = runs.items?.[0]?.run_id;
    if (runId) {
      routes.push(`/compliance-watch/system/runs/${encodeURIComponent(runId)}`);
    }

    for (const route of routes) {
      await expectNoHorizontalOverflow(page, route);
      const clippedHeaders = await page.locator(".panel__header").evaluateAll((headers) =>
        headers
          .filter((header) => header.scrollWidth > header.clientWidth + 1)
          .map((header) => header.textContent?.trim().slice(0, 80) ?? "unknown header"),
      );
      expect(clippedHeaders, `${route} contains a clipped panel header`).toEqual([]);
    }

    await page.goto("/compliance-watch/overview");
    await page.getByRole("button", { name: "打开导航" }).click();
    await expect(page.getByRole("navigation", { name: "主导航" })).toBeVisible();
    await page.getByRole("button", { name: "关闭导航" }).first().click();
    await expect(page.locator(".sidebar")).not.toHaveClass(/sidebar--open/);
  });
});
