import { test, expect, type Page } from "@playwright/test";

async function login(page:Page, admin:boolean){
  await page.goto("http://127.0.0.1:18504");
  await page.getByLabel("Username").fill(admin?"admin":"viewer");
  await page.getByLabel("Password").fill(admin?"disposable-admin-test":"disposable-browser-test");
  await page.getByRole("button",{name:"Sign in"}).click();
  await expect(page.getByRole("heading",{name:"Forecast overview"})).toBeVisible();
}

test("admin lifecycle comparison preserves evidence cohorts and exposes no execution controls",async({page})=>{
  const unauthorizedWrites:string[]=[];
  page.on("request",r=>{if(r.method()==="POST"&&!r.url().includes("/auth/"))unauthorizedWrites.push(r.url())});
  await login(page,true);
  await page.getByRole("link",{name:"Model registry"}).click();
  const section=page.locator(".lifecycle");
  await expect(section.getByRole("heading",{name:"Model lifecycle"})).toBeVisible();
  await expect(section.getByText("Promotion blocked",{exact:true})).toBeVisible();
  await expect(section.getByRole("cell",{name:"70.0%",exact:true})).toHaveCount(2);
  await section.getByLabel("Evidence cohort").selectOption("prospective_actual_verified");
  await expect(section.getByText("No paired scored games in this evidence cohort.")).toBeVisible();
  await section.getByLabel("Evidence cohort").selectOption("prospective_schedule_only");
  await expect(section.getByText("Descriptive only; never counts toward promotion. 40 games.")).toBeVisible();
  await section.getByText("Host review commands",{exact:true}).click();
  await expect(section.locator("pre").first()).toContainText("train --plan");
  await expect(section.getByRole("button",{name:/promote|rollback|train/i})).toHaveCount(0);
  await page.getByRole("link",{name:"Model diagnostics"}).click();
  await page.getByRole("button",{name:"Candidate comparison"}).click();
  await expect(page.getByRole("heading",{name:"Paired candidate comparison"})).toBeVisible();
  await page.getByLabel("Model role").selectOption("challenger");
  await expect(page.locator(".lifecycle-table")).toBeVisible();
  expect(unauthorizedWrites).toEqual([]);
});

test("viewer cannot access lifecycle review or candidate comparison tab",async({page})=>{
  await login(page,false);
  await page.getByRole("link",{name:"Model registry"}).click();
  await expect(page.getByRole("heading",{name:"Model lifecycle"})).toHaveCount(0);
  const response=await page.request.get("http://127.0.0.1:18504/api/v1/admin/lifecycle");
  expect(response.status()).toBe(403);
  await page.getByRole("link",{name:"Model diagnostics"}).click();
  await expect(page.getByRole("button",{name:"Candidate comparison"})).toHaveCount(0);
});
