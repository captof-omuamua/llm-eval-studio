import { expect, test, chromium } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const OUT = process.env.MEDIA_DIR ?? path.resolve(__dirname, "../../../docs/media");
const BASE = process.env.FRONTEND_URL ?? "http://127.0.0.1:3000";
const API = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";
const SIZE = { width: 1440, height: 900 };

type RunLite = { id: string; status: string; dataset_id: string; summary: { pass_rate: number } | null };

/** Pick the most recent done run, and a second done run on the same dataset (best pass-rate gap). */
async function pickRuns(): Promise<{ head: RunLite; base: RunLite }> {
  const runs = (await (await fetch(`${API}/api/runs`)).json()) as RunLite[];
  const done = runs.filter((r) => r.status === "done" && r.summary);
  if (done.length < 2) throw new Error("Need at least two finished runs on one dataset to capture media");
  for (const head of done) {
    const peers = done.filter((r) => r.id !== head.id && r.dataset_id === head.dataset_id);
    if (peers.length) {
      peers.sort((a, b) => Math.abs(b.summary!.pass_rate - head.summary!.pass_rate) - Math.abs(a.summary!.pass_rate - head.summary!.pass_rate));
      return { head, base: peers[0] };
    }
  }
  throw new Error("No two done runs share a dataset");
}

async function settle(page: import("@playwright/test").Page) {
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(400);
}

test("screenshots", async ({ page }) => {
  fs.mkdirSync(OUT, { recursive: true });
  await page.setViewportSize(SIZE);
  const { head, base } = await pickRuns();
  const shot = (name: string) => page.screenshot({ path: path.join(OUT, name) });

  await page.goto(BASE + "/");
  await expect(page.getByTestId("run-row").first()).toBeVisible();
  await settle(page);
  await shot("runs.png");

  await page.goto(`${BASE}/runs/${head.id}`);
  await expect(page.getByTestId("histogram")).toBeVisible();
  await settle(page);
  await shot("run-detail.png");

  // prefer a failed item with a judge section if any, else first row
  await page.getByTestId("filter-failed").click();
  await settle(page);
  const rows = page.getByTestId("result-row");
  if ((await rows.count()) === 0) await page.getByTestId("filter-all").click();
  await rows.first().click();
  await expect(page.getByTestId("trace-drawer")).toBeVisible();
  await expect(page.getByTestId("trace-messages")).toBeVisible();
  await page.waitForTimeout(400);
  await shot("trace.png");

  await page.goto(`${BASE}/compare?base=${base.id}&head=${head.id}`);
  await expect(page.getByTestId("compare-result")).toBeVisible();
  await settle(page);
  await shot("compare.png");

  await page.goto(`${BASE}/runs/new`);
  await expect(page.getByTestId("run-dataset")).toBeVisible();
  await settle(page);
  await shot("new-run.png");
});

test("tour video", async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const tmp = fs.mkdtempSync(path.join(OUT, ".video-"));
  const { head, base } = await pickRuns();
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: SIZE, recordVideo: { dir: tmp, size: SIZE } });
  const page = await ctx.newPage();
  const pause = (ms = 1200) => page.waitForTimeout(ms);

  await page.goto(BASE + "/");
  await expect(page.getByTestId("run-row").first()).toBeVisible();
  await pause(1800);
  await page.mouse.wheel(0, 500);
  await pause();
  await page.goto(`${BASE}/runs/${head.id}`);
  await expect(page.getByTestId("histogram")).toBeVisible();
  await pause(1500);
  await page.mouse.wheel(0, 500);
  await pause();
  await page.getByTestId("result-row").first().click();
  await expect(page.getByTestId("trace-drawer")).toBeVisible();
  await pause(1800);
  await page.keyboard.press("j");
  await pause(1200);
  await page.keyboard.press("Escape");
  await pause(500);
  await page.goto(`${BASE}/compare?base=${base.id}&head=${head.id}`);
  await expect(page.getByTestId("compare-result")).toBeVisible();
  await pause(1800);
  await page.mouse.wheel(0, 500);
  await pause(1200);

  const video = page.video();
  await ctx.close();
  await video!.saveAs(path.join(OUT, "tour.webm"));
  await browser.close();
  fs.rmSync(tmp, { recursive: true, force: true });
});
