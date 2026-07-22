import { expect, test, type Page } from "@playwright/test";

async function openRoute(page: Page, route: string) {
  const response = await page.goto(route);
  expect(response?.ok(), `route failed: ${route}`).toBeTruthy();
  await expect(page.getByRole("main")).toBeVisible();
}

test("regulation search starts with the engineer task and completes search to detail", async ({ page }) => {
  await openRoute(page, "/compliance-watch/standards");
  await expect(page.getByRole("heading", { name: "法规、标准与版本检索" })).toBeVisible();
  await expect(page.getByRole("search", { name: "法规、标准与版本检索" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "输入标准号、目标市场或认证项目开始检索" })).toBeVisible();
  await expect(page.getByText("运行范围入口", { exact: true })).toHaveCount(0);
  await expect(page.getByText("监控 last-good", { exact: true })).toHaveCount(0);

  const responsePromise = page.waitForResponse((response) => {
    const url = new URL(response.url());
    return url.pathname === "/api/v1/normative-documents" && url.searchParams.get("q") === "欧盟 EMC";
  });
  const search = page.getByLabel("输入标准号、法规名称、认证项目或关键词");
  await search.fill("欧盟 EMC");
  await search.press("Enter");
  const payload = await (await responsePromise).json() as {
    total: number;
    items: Array<{ identifier: string; matched_aliases: string[] }>;
  };
  expect(payload.total).toBe(1);
  expect(payload.items[0]?.identifier).toBe("2014/30/EU");
  expect(payload.items[0]?.matched_aliases.length).toBeGreaterThanOrEqual(2);
  const results = page.getByRole("region", { name: "法规检索结果" });
  await expect(results.getByText("找到", { exact: false }).first()).toContainText("1");
  await expect(results.getByRole("cell", { name: /2014\/30\/EU/ })).toBeVisible();
  await expect(results.getByRole("link", { name: "官方来源可用" })).toHaveAttribute("target", "_blank");

  await results.getByRole("button", { name: "查看详情" }).click();
  const drawer = page.getByRole("dialog", { name: "2014/30/EU" });
  await expect(drawer).toBeVisible();
  await expect(drawer.getByRole("heading", { name: "基本信息" })).toBeVisible();
  await expect(drawer.getByRole("heading", { name: "版本记录" })).toBeVisible();
  await expect(drawer.getByRole("heading", { name: "官方来源与证据" })).toBeVisible();
  await drawer.getByRole("button", { name: /加入 Checklist/ }).click();
  const checklistDialog = page.getByRole("dialog", { name: "加入 Checklist" });
  await expect(checklistDialog.getByText("法规到 Checklist 的写入接口尚未提供", { exact: true })).toBeVisible();
  await expect(checklistDialog.getByText(/不会在本机外观层生成假记录/)).toBeVisible();
});

test("regulation search keeps company history visibly separate from official catalog", async ({ page }) => {
  const companyInventoryResponse = page.waitForResponse((response) =>
    new URL(response.url()).pathname === "/api/v1/normative-company-sources",
  );
  await openRoute(page, "/compliance-watch/standards?q=GB%2FT%204706.52&include_company=true&as_of=2026-07-19");
  const inventory = await (await companyInventoryResponse).json() as {
    items: Array<{ screening_status: string; original_content_url: string | null }>;
    boundary: {
      source_reference_exposed: boolean;
      private_locator_exposed: boolean;
      product_applicability_confirmed: boolean;
      candidate_auto_promoted: boolean;
      deterministic_crosswalk_only: boolean;
      upstream_write: boolean;
    };
  };
  expect(inventory.items).toHaveLength(87);
  expect(inventory.items.filter((item) => item.screening_status === "directly_reusable_original")).toHaveLength(3);
  expect(inventory.items.filter((item) => item.original_content_url)).toHaveLength(3);
  expect(inventory.boundary).toEqual({
    source_reference_exposed: false,
    private_locator_exposed: false,
    product_applicability_confirmed: false,
    candidate_auto_promoted: false,
    deterministic_crosswalk_only: true,
    upstream_write: false,
  });
  expect(JSON.stringify(inventory.items)).not.toContain("source_ref");
  expect(JSON.stringify(inventory.items)).not.toContain("row_number");
  const companyRows = page.locator(".regulation-table__company-row");
  await expect(companyRows).toHaveCount(1);
  await expect(companyRows.getByText("公司历史资料", { exact: true }).first()).toBeVisible();
  await expect(companyRows.getByText(/尚未完成官方版本和适用性核验/)).toBeVisible();
  await companyRows.getByRole("button", { name: "查看详情" }).click();
  const drawer = page.getByRole("dialog", { name: "公司历史资料详情" });
  await expect(drawer.getByText("尚未完成官方版本和适用性核验", { exact: true })).toBeVisible();
  await expect(drawer.getByRole("link", { name: /本机阅读公司副本/ })).toBeVisible();
});

test("regulation search keeps monitoring management off the page and offers business coverage links", async ({ page }) => {
  let monitoringCoverageRequests = 0;
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/api/v1/normative-monitoring-coverage") monitoringCoverageRequests += 1;
  });
  await openRoute(page, "/compliance-watch/standards?q=%E4%B8%AD%E5%9B%BD&as_of=2026-07-19");
  await expect(page.getByText("运行范围入口", { exact: true })).toHaveCount(0);
  await expect(page.getByText("自动监控中", { exact: true })).toHaveCount(0);
  await expect(page.getByText("监控 last-good", { exact: true })).toHaveCount(0);
  expect(monitoringCoverageRequests).toBe(0);

  await page.getByText("数据覆盖与可信度", { exact: true }).click();
  const coverage = page.locator(".regulation-coverage-panel");
  await expect(coverage.getByText("已核验法规对象", { exact: false })).toBeVisible();
  await expect(coverage.getByText("已登记版本", { exact: false })).toBeVisible();
  await expect(coverage.getByText("有官方来源证据", { exact: false })).toBeVisible();
  await expect(coverage.getByRole("link", { name: "查看法规来源管理" })).toBeVisible();
  await expect(coverage.getByRole("link", { name: "查看系统状态" })).toBeVisible();
  await expect(coverage.getByRole("link", { name: "查看待确认来源" })).toBeVisible();
});

test("regulation search handles empty results with useful recovery actions", async ({ page }) => {
  await openRoute(page, "/compliance-watch/standards?q=no-such-official-object&as_of=2026-07-17");
  await expect(page.getByRole("heading", { name: "未找到完全匹配的法规或标准" })).toBeVisible();
  await expect(page.getByRole("button", { name: "放宽筛选条件" })).toBeVisible();
  await expect(page.getByRole("button", { name: "搜索公司历史资料" })).toBeVisible();
  await expect(page.getByRole("link", { name: "提交法规来源线索" })).toBeVisible();
});

test("regulation detail resolves one date across current version, evidence, and gaps", async ({ page }) => {
  await openRoute(page, "/compliance-watch/standards/cwstd_cn_gb_4706_1?as_of=2026-07-17");
  await expect(page.locator(".normative-clause-panel__header h2")).toHaveText("GB 4706.1-2005");
  await expect(page.getByText("尚未结合具体产品判断适用性", { exact: true })).toBeVisible();
  await expect(page.getByText("产品/型号或明确产品类别", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: /查看版本事实与资料缺口/ })).toBeVisible();
  await page.getByLabel("详情检查日期").fill("2099-08-01");
  await expect(page.locator(".normative-clause-panel__header h2")).toHaveText("GB/T 4706.1-2024");
  await expect(page.getByText("截至 2099-08-01", { exact: false })).toBeVisible();
  await expect(page.getByText("按当前已知版本元数据推演", { exact: false })).toBeVisible();
  await page.getByRole("link", { name: /查看版本事实与资料缺口/ }).click();
  await expect(page.getByRole("heading", { name: "法规版本对照" })).toBeVisible();
  await expect(page.getByText("资料不足，不能判断法规条款的新增或删除", { exact: false })).toBeVisible();
});

test("CCC rule remains current and exposes the basis-list notice as a related update", async ({ page }) => {
  await openRoute(page, "/compliance-watch/standards/cwstd_cn_cnca_c07_01_2024?as_of=2026-07-17");
  await expect(page.locator(".normative-clause-panel__header h2")).toHaveText("CNCA-C07-01:2024 · 2024-07-01 实施");
  const versionSources = page.locator(".normative-evidence-group").filter({ hasText: "本版本直接来源" });
  await expect(versionSources.getByText("国家认监委 2024 年第 7 号公告", { exact: true })).toBeVisible();
  await expect(versionSources.getByText("CNCA-C07-01:2024 官方规则附件", { exact: true })).toBeVisible();
  const related = page.locator(".normative-related-documents");
  await expect(related.getByText("CNCA 2024年第29号公告", { exact: true })).toBeVisible();
  await expect(related.getByText("调整认证依据清单", { exact: true })).toBeVisible();
});

test("regulation search stays usable at 390px and hides internal server errors", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openRoute(page, "/compliance-watch/standards?q=CCC&as_of=2026-07-17");
  await expect(page.locator(".regulation-table")).toBeVisible();
  const layout = await page.evaluate(() => ({
    clientWidth: document.documentElement.clientWidth,
    scrollWidth: document.documentElement.scrollWidth,
  }));
  expect(layout.scrollWidth).toBeLessThanOrEqual(layout.clientWidth + 1);

  await page.route("**/api/v1/normative-documents**", async (route) => {
    await route.fulfill({
      status: 500,
      contentType: "application/json",
      body: JSON.stringify({ detail: "sensitive/internal/path traceback" }),
    });
  });
  await openRoute(page, "/compliance-watch/standards?q=trigger-error");
  await expect(page.getByText(/法规资料暂时无法读取/)).toBeVisible();
  await expect(page.getByText(/sensitive\/internal\/path/)).toHaveCount(0);
});

test("regulation coverage reports an invalid company inventory as a partial data problem", async ({ page }) => {
  await page.route("**/api/v1/normative-company-sources", async (route) => {
    const response = await route.fetch();
    const payload = await response.json();
    payload.status = "invalid";
    payload.items = [];
    payload.summary = { ...payload.summary, status: "invalid", candidate_count: 0 };
    await route.fulfill({ response, json: payload });
  });
  await openRoute(page, "/compliance-watch/standards?q=CCC&as_of=2026-07-19");
  await page.getByText("数据覆盖与可信度", { exact: true }).click();
  await expect(page.getByText("部分资料异常", { exact: true })).toBeVisible();
  await expect(page.getByText(/traceback|locator|payload/)).toHaveCount(0);
});
