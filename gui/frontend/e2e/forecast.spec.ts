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
  await expect(page.locator(".forecast-row")).toHaveCount(8);
  await page.screenshot({ path: "test-results/overview.png", fullPage: true });
  await page.getByRole("button", { name: "View predictions" }).click();
  await page.getByLabel("Status").selectOption("postponed");
  await expect(page.locator(".forecast-row")).toHaveCount(1);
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
  await expect(page.getByRole("img", { name: "Offensive, defensive and net rating comparison chart" })).toBeVisible();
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
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
  const region = page.getByRole("region", { name: /Forecast table/ });
  expect(await region.evaluate((el) => el.scrollWidth > el.clientWidth)).toBe(
    true,
  );
  await region.evaluate((el) => {
    el.scrollLeft = el.scrollWidth;
  });
  await expect(
    page.getByRole("button", { name: "Matchup analysis" }).first(),
  ).toBeVisible();
  await region.evaluate((el) => {
    el.scrollLeft = 0;
  });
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

test("theme preference persists and table sorting keeps forecasts intact", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await signIn(page);
  const table = page.getByRole("table");
  await expect(table.locator("tbody tr")).toHaveCount(8);
  await table.getByRole("button", { name: "Home win" }).click();
  await expect(
    table.getByRole("columnheader", { name: "Home win" }),
  ).toHaveAttribute("aria-sort", "descending");
  const percentages = await table
    .locator(".table-prob > span:last-child")
    .allTextContents();
  const numeric = percentages.map(Number.parseFloat);
  expect(numeric).toEqual([...numeric].sort((a, b) => b - a));
  await expect(table.locator("tbody tr").last()).toContainText(
    "No forecast available",
  );
  await table.getByRole("button", { name: "Home win" }).click();
  await expect(
    table.getByRole("columnheader", { name: "Home win" }),
  ).toHaveAttribute("aria-sort", "ascending");
  await page.screenshot({
    path: "test-results/overview-light.png",
    fullPage: true,
  });
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.getByRole("button", { name: "Matchup analysis" }).first().click();
  await expect(page.getByRole("img", { name: "Offensive, defensive and net rating comparison chart" })).toBeVisible();
  await page.getByRole("button", { name: "Switch to dark theme" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.getByRole("img", { name: "Offensive, defensive and net rating comparison chart" })).toBeVisible();
  await page.getByRole("link", { name: "Overview" }).click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
});

test("live read-only projection displays candidate and separate timing evidence", async ({page}) => {
  const errors: string[] = [];
  page.on("pageerror", e => errors.push(e.message));
  await page.goto("http://127.0.0.1:18504");
  await signIn(page);
  await expect(page.getByText("LIVE CANDIDATE", {exact:true})).toBeVisible();
  await expect(page.locator(".forecast-row")).toHaveCount(2);
  await expect(page.getByText("TBD", {exact:true})).toBeVisible();
  await page.getByRole("button",{name:"Matchup analysis"}).first().click();
  await expect(page.getByRole("heading",{name:"Team comparison"})).toBeVisible();
  await expect(page.getByText("Fixture Player")).toBeVisible();
  await page.getByLabel("Team",{exact:true}).fill("ZZZ");
  await expect(page.getByText("No games match these filters.")).toBeVisible();
  await page.getByRole("link",{name:"Model performance"}).click();
  await expect(page.getByText("2 / 2 eligible games replayed")).toBeVisible();
  await expect(page.locator(".daily-kpis")).toContainText("50.0%");
  await expect(page.locator(".trend-legend").getByText("7-day rolling",{exact:false})).toBeVisible();
  await page.getByLabel("Team",{exact:true}).selectOption("CLE");
  await expect(page.locator(".daily-kpis")).toContainText("100.0%");
  await page.getByRole("button",{name:"Clear filters"}).click();
  await page.getByLabel("Date",{exact:true}).fill("2026-12-28");
  await expect(page.locator(".daily-kpis")).toContainText("0.0%");
  await page.getByRole("button",{name:"Clear filters"}).click();
  await page.getByLabel("Primary model").selectOption("recorded");
  await expect(page.locator(".daily-kpis")).toContainText("100.0%");
  await page.getByText("Day by day and individual games").click();
  await page.locator(".date-open").first().click();
  await expect(page.locator(".daily-detail")).toContainText("Correct");
  await page.getByLabel("Primary model").selectOption("2025-26");
  await expect(page.locator(".daily-kpis")).toContainText("5.0 pts");
  await expect(page.locator(".trend svg")).toContainText("2025-10-29");
  await page.screenshot({path:"test-results/scorecard.png",fullPage:true});
  await page.getByRole("link",{name:"Model diagnostics"}).click();
  await expect(page.getByText("Fixture logistic")).toBeVisible();
  await page.getByRole("button",{name:"Prospective performance"}).click();
  await expect(page.getByText("No eligible scored records for this window.")).toBeVisible();
  await page.getByLabel("Timing evidence").selectOption("schedule_only");
  await expect(page.getByRole("heading",{name:"season-test-candidate / champion"})).toBeVisible();
  await page.getByRole("link",{name:"Model registry"}).click();
  await expect(page.getByText("Not deployed",{exact:true})).toBeVisible();
  await expect(page.getByRole("button",{name:"Simulate promotion"})).toHaveCount(0);
  await page.getByRole("link",{name:"Historical games"}).click();
  await expect(page.getByText("2 games · Actual scores are results, not forecasts.")).toBeVisible();
  await page.getByRole("combobox",{name:"Season",exact:true}).selectOption("2024-25");
  await page.getByText("2024-10-29 · Celtics 90 @ Hawks 100").click();
  await expect(page.getByText("Season record entering game")).toBeVisible();
  await expect(page.getByRole("heading",{name:"Chronological validation backtest"})).toBeVisible();
  await page.getByText("Full archived predictor matrix", {exact:false}).click();
  await expect(page.getByText("Rolling window not full")).toBeVisible();
  await page.getByLabel("Missing only").check();
  await expect(page.getByRole("cell",{name:"100.0%"})).toBeVisible();
  expect(errors).toEqual([]);
});
