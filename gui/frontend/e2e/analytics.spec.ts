import { test, expect, type Page } from "@playwright/test";
async function login(page: Page, role: "admin" | "viewer" = "viewer") {
  await page.goto("/");
  await page.getByLabel("Username").fill(role);
  await page
    .getByLabel("Password")
    .fill(
      role === "admin" ? "disposable-admin-test" : "disposable-browser-test",
    );
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(
    page.getByRole("heading", { name: "Forecast overview" }),
  ).toBeVisible();
}
test("history pagination and filters, separate performance cohorts and charts", async ({
  page,
}) => {
  const errors: string[] = [];
  const external: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("request", (r) => {
    if (!r.url().startsWith("http://127.0.0.1:18502/")) external.push(r.url());
  });
  await login(page);
  await page.getByRole("link", { name: "Prediction history" }).click();
  await expect(
    page.getByRole("heading", { name: "Prediction history" }),
  ).toBeVisible();
  await expect(page.locator(".data-table tbody tr")).toHaveCount(20);
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await expect(page.locator(".pager:not(.daily-pager)")).toContainText("Page 2");
  await page.getByLabel("History window").selectOption("7");
  await expect(page.locator(".pager:not(.daily-pager)")).toContainText("Page 1");
  await page.getByLabel("Timing evidence").selectOption("schedule_only");
  await expect(page.locator(".data-table tbody tr").first()).toContainText(
    "Schedule only",
  );
  await page.getByLabel("Team search").fill("not-a-real-team");
  await expect(page.getByText("No records match your filters.")).toBeVisible();
  await page.getByRole("link", { name: "Model performance" }).click();
  await expect(
    page.getByRole("heading", { name: "Head-to-head metrics" }),
  ).toBeVisible();
  await expect(page.locator(".js-plotly-plot .main-svg").first()).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Drift monitoring" }),
  ).toBeVisible();
  await page.getByLabel("Timing evidence").selectOption("schedule_only");
  await expect(
    page.getByRole("heading", { name: "Head-to-head metrics" }),
  ).toBeVisible();
  await page.screenshot({
    path: "test-results/performance.png",
    fullPage: true,
  });
  await page.getByRole("link", { name: "Model registry" }).click();
  await expect(
    page.getByText("Viewer access is read-only.", { exact: false }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Simulate promotion" }),
  ).toHaveCount(0);
  expect(errors).toEqual([]);
  expect(external).toEqual([]);
});
test("admin rehearses promotion, retraining plan and rollback", async ({
  page,
}) => {
  await login(page, "admin");
  await page.getByRole("link", { name: "Model registry" }).click();
  const challenger = page
    .locator(".model-tile")
    .filter({ has: page.getByRole("heading", { name: "demo-model-0.2" }) });
  await challenger.getByRole("button", { name: "Simulate promotion" }).click();
  await expect(
    page.getByRole("heading", { name: "Review: Simulate promotion" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Confirm simulation" }).click();
  await expect(challenger.getByText("Preview champion")).toBeVisible();
  await challenger
    .getByRole("button", { name: "Review retraining plan" })
    .click();
  await page.getByRole("button", { name: "Confirm simulation" }).click();
  await expect(page.locator(".data-table tbody tr").first()).toContainText(
    "Record retraining plan",
  );
  await page.getByRole("button", { name: "Simulate rollback" }).click();
  await page.getByRole("button", { name: "Confirm simulation" }).click();
  await expect(
    page
      .locator(".model-tile")
      .filter({ has: page.getByRole("heading", { name: "demo-model-0.1" }) })
      .getByText("Preview champion"),
  ).toBeVisible();
  await expect(page.locator(".data-table tbody tr")).toHaveCount(3);
  await page.screenshot({ path: "test-results/registry.png", fullPage: true });
});
test("mobile analytics and unavailable states", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await login(page);
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("link", { name: "Prediction history" }).click();
  await expect(page.locator(".data-table tbody tr")).toHaveCount(20);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
  await page.goto("http://127.0.0.1:18503");
  await page.getByLabel("Username").fill("viewer");
  await page.getByLabel("Password").fill("disposable-browser-test");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("link", { name: "Model performance" }).click();
  await expect(
    page.getByRole("heading", { name: "Model performance" }),
  ).toBeVisible();
  await expect(
    page.getByText("Simulated stale snapshot. Forecasts are withheld."),
  ).toHaveCount(2);
  await expect(page.locator(".js-plotly-plot")).toHaveCount(0);
});
