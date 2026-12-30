import { test, expect } from "@playwright/test";

test("Predictions shows the latest scored day and responds to selected game date", async ({page})=>{
  await page.goto("http://127.0.0.1:18504");
  await page.getByLabel("Username").fill("viewer");
  await page.getByLabel("Password").fill("disposable-browser-test");
  await page.getByRole("button",{name:"Sign in"}).click();
  await page.getByRole("link",{name:"Predictions",exact:true}).click();
  const summary=page.getByRole("region",{name:"Daily prediction results"});
  await expect(summary).toContainText("Latest recorded results");
  await expect(summary).toContainText("December 28");
  await expect(summary).toContainText("100.0%");
  await expect(summary).toContainText("1.0 pts");
  await expect(summary).toContainText("Scheduled tipoff only");
  await expect(summary.getByLabel("Daily results model")).toHaveValue("season-test-candidate / champion");
  await summary.getByRole("button",{name:"View this day"}).click();
  await expect(page.getByRole("combobox",{name:"Date",exact:true})).toHaveValue("2026-12-28");
  await expect(summary).toContainText("Daily results");
  await page.getByRole("combobox",{name:"Date",exact:true}).selectOption("2026-12-29");
  await expect(summary).toContainText("No scored forecasts for this date yet.");
  await expect(summary).not.toContainText("100.0%");
});
