import { expect, test, type Page } from "@playwright/test";

async function openRoute(page: Page, route: string) {
  const response = await page.goto(route);
  expect(response?.ok(), `route failed: ${route}`).toBeTruthy();
  await expect(page.getByRole("main")).toBeVisible();
}

test("regulation search exposes the bilingual entry and the clause-level comparison view", async ({ page }) => {
  const responsePromise = page.waitForResponse((response) => {
    const url = new URL(response.url());
    return url.pathname === "/api/v1/normative-documents" && url.searchParams.get("q") === "RoHS";
  });
  await openRoute(page, "/compliance-watch/standards?q=RoHS&as_of=2026-07-22");
  const payload = await (await responsePromise).json() as {
    total: number;
    items: Array<{ identifier: string; bilingual_clause_count: number }>;
  };
  expect(payload.total).toBe(1);
  expect(payload.items[0]?.identifier).toBe("2011/65/EU");
  expect(payload.items[0]?.bilingual_clause_count).toBe(4);

  const results = page.getByRole("region", { name: "法规检索结果" });
  await expect(results.getByRole("cell", { name: /2011\/65\/EU/ })).toBeVisible();
  const compareEntry = results.getByRole("link", { name: "查看原文对照" });
  await expect(compareEntry).toBeVisible();

  const clauseTextsResponse = page.waitForResponse((response) =>
    new URL(response.url()).pathname === "/api/v1/normative-documents/cwstd_eu_rohs_2011_65/clause-texts",
  );
  await compareEntry.click();
  const compare = await (await clauseTextsResponse).json() as {
    display_mode: string;
    bilingual_clause_count: number;
    translation_status_counts: { machine_reference: number };
    boundary: { machine_reference_is_unconfirmed: boolean; applicability_confirmed: boolean };
    items: Array<{ clause_ref: string; translation_status: string }>;
  };
  expect(compare.display_mode).toBe("bilingual");
  expect(compare.bilingual_clause_count).toBe(4);
  expect(compare.translation_status_counts.machine_reference).toBe(4);
  expect(compare.boundary.machine_reference_is_unconfirmed).toBe(true);
  expect(compare.boundary.applicability_confirmed).toBe(false);
  expect(compare.items.map((item) => item.clause_ref)).toEqual([
    "Article 1",
    "Article 2(1)",
    "Article 4(1)",
    "Annex II",
  ]);

  await expect(page.getByRole("heading", { name: "原文与中文逐条对照" })).toBeVisible();
  await expect(page.getByText("Official Journal text · 2011", { exact: false }).first()).toBeVisible();
  await expect(page.getByRole("link", { name: /打开本版本官方来源/ })).toHaveAttribute("target", "_blank");
  await expect(page.getByText(/不得作为官方中文版本或正式认证依据/)).toBeVisible();

  const list = page.getByRole("region", { name: "条款级原文与中文对照" });
  await expect(list.getByText("Article 1", { exact: true })).toBeVisible();
  await expect(list.getByText("Article 4(1)", { exact: true })).toBeVisible();
  await expect(list.getByText("Annex II", { exact: true })).toBeVisible();
  await expect(list.getByText("机器参考译文 · 未经确认", { exact: true })).toHaveCount(4);
  await expect(list.getByText(/does not contain the substances listed in Annex II/)).toBeVisible();
  await expect(list.getByText(/不含有附件二所列物质/)).toBeVisible();
  await expect(list.getByText(/中文为机器参考译文/).first()).toBeVisible();
});

test("regulations without bilingual texts hide the entry and state the gap honestly", async ({ page }) => {
  await openRoute(page, "/compliance-watch/standards?q=%E6%AC%A7%E7%9B%9F%20EMC&as_of=2026-07-22");
  const results = page.getByRole("region", { name: "法规检索结果" });
  await expect(results.getByRole("cell", { name: /2014\/30\/EU/ })).toBeVisible();
  await expect(results.getByRole("link", { name: "查看原文对照" })).toHaveCount(0);

  await openRoute(page, "/compliance-watch/standards/cwstd_eu_emc_2014_30/clause-texts?as_of=2026-07-22");
  await expect(page.getByRole("heading", { name: "原文与中文逐条对照" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "此法规尚未登记条款级对照文本" })).toBeVisible();
  await expect(page.getByText(/不会用生成内容补齐/)).toBeVisible();
});
