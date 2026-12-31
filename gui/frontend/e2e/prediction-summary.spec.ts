import { test, expect } from "@playwright/test";

test("Predictions performance follows date range and fixture filters without pooling replay", async ({page})=>{
  await page.goto("http://127.0.0.1:18504");
  await page.getByLabel("Username").fill("viewer");
  await page.getByLabel("Password").fill("disposable-browser-test");
  await page.getByRole("button",{name:"Sign in"}).click();
  await page.getByRole("link",{name:"Predictions",exact:true}).click();
  const summary=page.getByRole("region",{name:"Selected range performance"});
  await expect(summary).toContainText("No scored recorded forecasts in this selection.");
  await page.getByLabel("Date",{exact:true}).fill("2026-12-28");
  await page.getByLabel("Through (optional)").fill("2026-12-29");
  await expect(summary).toContainText("2026-12-28 – 2026-12-29");
  await expect(summary).toContainText("100.0%");
  await expect(summary).toContainText("1.0 pts");
  await expect(summary).toContainText("Scheduled tipoff only");
  await expect(summary).toContainText("Retrospective replay");
  await expect(summary).toContainText("0.0%");
  await page.getByLabel("Status",{exact:true}).selectOption("scheduled");
  await expect(summary).not.toContainText("100.0%");
  await expect(summary).not.toContainText("Retrospective replay");
  await expect(summary).toContainText("No scored recorded forecasts in this selection.");
});
