import { expect, Page, test } from "@playwright/test";

async function submitCurrentDiagnosticItem(page: Page) {
  const submitBtn = page.getByRole("button", { name: /Submit Response/i });
  await expect(submitBtn).toBeVisible();

  const radio = page.locator('input[type="radio"]');
  if ((await radio.count()) > 0) {
    await radio.first().check();
  } else {
    const checkbox = page.locator('input[type="checkbox"]');
    if ((await checkbox.count()) > 0) {
      await checkbox.first().check();
    } else {
      const numInput = page.locator('input[type="number"]');
      if ((await numInput.count()) > 0) {
        await numInput.first().fill("0.5");
      } else {
        const textarea = page.locator("textarea");
        if ((await textarea.count()) > 0) {
          await textarea.first().fill("def solution():\n    return 1");
        }
      }
    }
  }
  await submitBtn.click();
  await expect(page.getByText(/Mastery P\(L\) Update/i)).toBeVisible();
}

test("full learner journey across all 13 views, adaptive diagnostics, retention, passport, and settings", async ({
  page,
}) => {
  const pageErrors: string[] = [];
  const serverErrors: string[] = [];
  page.on("pageerror", (err) => pageErrors.push(err.message));
  page.on("response", (res) => {
    if (res.status() >= 500) {
      serverErrors.push(`${res.status()} ${res.url()}`);
    }
  });

  const email = `e2e_${Date.now()}@lifeskill.ai`;
  const password = "StrongE2EPassword123!";

  // 1. Public Landing Page -> Auth
  await page.goto("/");
  await expect(page.getByText(/Understand What You Know/i)).toBeVisible();
  await page.goto("/auth");

  // 2. Register new learner account
  await page.getByRole("button", { name: /Need an account\? Register/i }).click();
  await page.getByPlaceholder("Ada Lovelace").fill("E2E Learner");
  await page.getByPlaceholder("learner@example.com").fill(email);
  await page.getByPlaceholder("Minimum 8 characters").fill(password);
  await page.getByRole("button", { name: /Create Account/i }).click();
  await expect(page).toHaveURL(/\/map$/);

  // 3. Overview "Start Here" -> Guided Onboarding -> Bayesian Priors & Plan
  await page.getByRole("link", { name: /^Overview/i }).click();
  await expect(page).toHaveURL(/\/overview$/);
  await page.getByRole("link", { name: /^Onboarding/i }).click();
  await expect(page).toHaveURL(/\/onboarding$/);
  await page.getByRole("button", { name: /Save Goal & Generate Diagnostic Plan/i }).click();
  await expect(page.getByText(/Priors Initialized/i)).toBeVisible();

  // 4. Adaptive Diagnostic Engine
  await page.getByRole("link", { name: /Start Adaptive Diagnostic/i }).click();
  await expect(page).toHaveURL(/\/diagnose/);
  await submitCurrentDiagnosticItem(page);

  // 5. Knowledge Map -> Inspect downstream concept -> Challenge via 2-Question Probe
  await page.getByRole("link", { name: /Knowledge Map/i }).click();
  await expect(page).toHaveURL(/\/map$/);
  await page.getByLabel("Filter by domain").selectOption("prob-stats");
  const targetNode = page
    .locator(".react-flow__node")
    .filter({ hasText: /Bayes/i })
    .first();
  await expect(targetNode).toBeVisible();
  await targetNode.click({ force: true });
  await expect(page.getByText(/Node Inspection Drawer/i)).toBeVisible();
  const probeLink = page.getByRole("link", { name: /Challenge via 2-Question Probe/i }).first();
  await expect(probeLink).toBeVisible();
  await probeLink.click();
  await expect(page).toHaveURL(/\/diagnose\?probeHypothesis=/);
  await submitCurrentDiagnosticItem(page);

  // 6. Overview, Skill Gap Analyzer, Learning Path, AI Assistant, ML Insights
  await page.getByRole("link", { name: /^Overview/i }).click();
  await expect(page).toHaveURL(/\/overview$/);
  await expect(page.getByText(/Recommended Next Step/i).first()).toBeVisible();

  await page.getByRole("link", { name: /Skill Gap Analyzer/i }).click();
  await expect(page).toHaveURL(/\/gaps$/);
  await expect(page.getByText(/Career Skill Gap Analyzer/i)).toBeVisible();

  await page.getByRole("link", { name: /Learning Path/i }).click();
  await expect(page).toHaveURL(/\/path$/);
  await expect(page.getByText(/Blast-Radius/i).first()).toBeVisible();

  await page.getByRole("link", { name: /AI Assistant/i }).click();
  await expect(page).toHaveURL(/\/assistant$/);
  await expect(page.getByRole("heading", { name: /AI Learning Assistant/i })).toBeVisible();

  await page.getByRole("link", { name: /ML Insights/i }).click();
  await expect(page).toHaveURL(/\/research$/);
  await expect(page.getByText(/Longitudinal Intervention Forensics/i)).toBeVisible();

  // 7. Practice Lab
  await page.getByRole("link", { name: /Practice Lab/i }).click();
  await expect(page).toHaveURL(/\/lab$/);
  await page
    .getByLabel("Practice solution editor")
    .fill(
      "def two_sum(nums, target):\n    seen = {}\n    for i, x in enumerate(nums):\n        if target - x in seen:\n            return [seen[target - x], i]\n        seen[x] = i\n    return []\n"
    );
  await page.getByRole("button", { name: /Run & Submit Solution/i }).click();
  await expect(page.getByText(/Passed/i).first()).toBeVisible();

  // 8. Revision Center -> Schedule 7d/21d checks & run a check
  await page.getByRole("link", { name: /Revision Center/i }).click();
  await expect(page).toHaveURL(/\/revision$/);
  await page.getByRole("button", { name: /Schedule 7d & 21d Retention Checks/i }).click();
  const runCheckBtn = page.getByRole("button", { name: /Run Check/i }).first();
  await expect(runCheckBtn).toBeVisible();
  await runCheckBtn.click();
  await expect(page.getByText(/Delayed Retention Check/i)).toBeVisible();

  // 9. Knowledge Passport -> Issue & Verify PII-free Public Page
  await page.getByRole("link", { name: /Knowledge Passport/i }).click();
  await expect(page).toHaveURL(/\/passport$/);
  await page.getByRole("button", { name: /Issue Signed Passport/i }).click();
  const verifyLink = page.getByRole("link", { name: /Open Public Verify Page/i });
  await expect(verifyLink).toBeVisible();
  const verifyHref = await verifyLink.getAttribute("href");
  expect(verifyHref).toBeTruthy();

  await verifyLink.click();
  await expect(page).toHaveURL(/\/verify\//);
  await expect(page.getByText(/VERIFIED/i).first()).toBeVisible();
  await expect(page.getByText(email)).toHaveCount(0);

  // 10. Settings -> JSON Export & Bulk Revocation -> Public Verify becomes REVOKED
  await page.goto("/settings");
  await expect(page.getByText(/Settings & Privacy Controls/i)).toBeVisible();

  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: /Export Full Data \(JSON\)/i }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toContain("lifeskill-data-export");

  await page.getByRole("button", { name: /Revoke All Shared Links/i }).click();
  await expect(page.getByText(/Revoked/i).first()).toBeVisible();

  await page.goto(verifyHref!);
  await expect(page.getByText(/REVOKED/i).first()).toBeVisible();

  expect(pageErrors).toEqual([]);
  expect(serverErrors).toEqual([]);
});
