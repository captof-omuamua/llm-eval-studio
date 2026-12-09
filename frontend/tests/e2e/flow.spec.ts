import { expect, test } from "@playwright/test";

// Serial: later specs build on runs created by earlier ones.
test.describe.configure({ mode: "serial" });

async function createRun(page: import("@playwright/test").Page, model: string) {
  await page.goto("/runs/new");
  await expect(page.getByTestId("run-dataset")).toBeVisible();
  await page.getByTestId("run-dataset").selectOption("gsm8k-100");
  await page.getByTestId("run-model").selectOption(model);
  await page.getByTestId("run-limit").fill("20");
  await page.getByTestId("run-submit").click();
  await page.waitForURL(/\/runs\/[^/]+$/);
  return page.url().split("/").pop()!;
}

test("home loads and datasets are visible", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("brand")).toBeVisible();
  await expect(page.getByTestId("kpi-strip")).toBeVisible();
  await expect(page.getByTestId("kpi-datasets")).not.toHaveText(/—/);
  await page.getByRole("link", { name: "Datasets" }).click();
  await expect(page.getByTestId("dataset-card").first()).toBeVisible();
  await page.getByTestId("dataset-card").filter({ hasText: "gsm8k-100" }).click();
  await expect(page.getByTestId("dataset-items")).toBeVisible();
  await expect(page.getByTestId("dataset-prompts")).toContainText("gsm8k");
});

test("create a mock-good run, watch it finish, open a trace", async ({ page }) => {
  await createRun(page, "mock-good");
  await expect(page.getByTestId("run-title")).toBeVisible();
  await expect(page.getByTestId("status-chip").first()).toHaveAttribute("data-status", "done", { timeout: 60_000 });
  await expect(page.getByTestId("stat-pass-rate")).toContainText("%");
  await expect(page.getByTestId("histogram")).toBeVisible();

  const rows = page.getByTestId("result-row");
  await expect(rows.first()).toBeVisible();
  await rows.first().click();
  const drawer = page.getByTestId("trace-drawer");
  await expect(drawer).toBeVisible();
  await expect(page.getByTestId("trace-output")).not.toBeEmpty();
  await expect(page.getByTestId("trace-messages")).toBeVisible();
  await expect(page.getByTestId("trace-timings")).toContainText("Latency");

  // keyboard: j moves to the next result, Esc closes
  await page.keyboard.press("j");
  await expect(drawer).toContainText("Item #1");
  await page.keyboard.press("Escape");
  await expect(drawer).toBeHidden();

  // filter tabs
  await page.getByTestId("filter-failed").click();
  await expect(page.getByTestId("results-total")).toBeVisible();
});

test("a mock-bad run on the same dataset shows regressions in compare", async ({ page }) => {
  await createRun(page, "mock-bad");
  await expect(page.getByTestId("status-chip").first()).toHaveAttribute("data-status", "done", { timeout: 60_000 });

  await page.goto("/");
  await expect(page.getByTestId("run-row").first()).toBeVisible();
  const done = page.getByTestId("run-row").filter({ has: page.locator('[data-status="done"]') });
  await expect(done.nth(1)).toBeVisible();
  // newest first: [0] = mock-bad (head), [1] = mock-good (base)
  await done.nth(1).getByTestId("run-select").check();
  await done.nth(0).getByTestId("run-select").check();
  await page.getByTestId("compare-button").click();

  await page.waitForURL(/\/compare\?base=.+&head=.+/);
  await expect(page.getByTestId("compare-result")).toBeVisible();
  await expect(page.getByTestId("delta-pass_rate")).toBeVisible();
  const regressed = await page.getByTestId("count-regressed").innerText();
  expect(Number(regressed.replace(/\D/g, ""))).toBeGreaterThan(0);
  await expect(page.getByTestId("group-regressed")).toBeVisible();
  await page.getByTestId("compare-item").first().locator("summary").click();
  await expect(page.getByTestId("head-verdict").first()).toBeVisible();
});
