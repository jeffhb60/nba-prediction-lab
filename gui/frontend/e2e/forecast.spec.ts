import { test, expect, type Page } from "@playwright/test";
async function signIn(page: Page) {
  await page.getByLabel("Username").fill("viewer");
  await page.getByLabel("Password").fill("disposable-browser-test");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(
    page.getByRole("heading", { name: "Forecast overview" }),
  ).toBeVisible();
}
test("authentication, overview, filters, matchup chart and logout", async ({
  page,
}) => {
  const errors: string[] = [];
  const external: string[] = [];
  page.on("request", (r) => {
    if (!r.url().startsWith("http://127.0.0.1:18502/")) external.push(r.url());
  });
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await page.getByLabel("Password").fill("wrong");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toHaveText("Invalid credentials");
  await signIn(page);
  await expect(page.getByText("DEMO DATA", { exact: true })).toBeVisible();
  await expect(page.locator(".game-card")).toHaveCount(8);
  await page.screenshot({ path: "test-results/overview.png", fullPage: true });
  await page.getByRole("button", { name: "View predictions" }).click();
  await page.getByLabel("Status").selectOption("postponed");
  await expect(page.locator(".game-card")).toHaveCount(1);
  await expect(page.getByText("No forecast available")).toBeVisible();
  await page.getByRole("button", { name: "Reset filters" }).click();
  await page
    .getByRole("textbox", { name: "Team search" })
    .fill("this team does not exist");
  await expect(page.getByText("No games match your filters.")).toBeVisible();
  await page.getByRole("button", { name: "Reset filters" }).click();
  await page.getByRole("button", { name: "Matchup analysis" }).first().click();
  await expect(
    page.getByRole("heading", { name: "Team comparison" }),
  ).toBeVisible();
  await expect(page.locator(".js-plotly-plot .main-svg").first()).toBeVisible();
  await expect(
    page.getByRole("heading", { name: /Simulated player form/ }),
  ).toHaveCount(2);
  await page.screenshot({ path: "test-results/matchup.png", fullPage: true });
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Team comparison" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "System status" }).click();
  await expect(page.getByText("Not connected", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  expect(errors).toEqual([]);
  expect(external).toEqual([]);
});
test("mobile navigation and no horizontal overflow", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await signIn(page);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("link", { name: "Predictions" }).click();
  await expect(
    page.getByRole("heading", { name: "Predictions", exact: true }),
  ).toBeVisible();
  await page.screenshot({ path: "test-results/mobile.png", fullPage: true });
});
test("stale scenario withholds every prediction", async ({ page }) => {
  await page.goto("http://127.0.0.1:18503");
  await signIn(page);
  await expect(
    page.getByText("Simulated stale snapshot. Forecasts are withheld."),
  ).toBeVisible();
  await expect(page.getByText("No forecast available")).toHaveCount(8);
});

test("persistent account status and administrator-only audit", async ({
  page,
}) => {
  await page.goto("/");
  await signIn(page);
  await page.getByRole("link", { name: "System status" }).click();
  await expect(page.getByText("Private local SQLite")).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Local administration" }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.getByLabel("Username").fill("admin");
  await page.getByLabel("Password").fill("disposable-admin-test");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("link", { name: "System status" }).click();
  await expect(
    page.getByRole("heading", { name: "Local administration" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Recent audit events" }),
  ).toBeVisible();
  await expect(page.getByText(/auth.login · admin/).first()).toBeVisible();
});
