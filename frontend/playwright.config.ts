import { defineConfig, devices } from "@playwright/test";

const CI = !!process.env.CI;
const FRONTEND = "http://127.0.0.1:3000";

export default defineConfig({
  testDir: "./tests/e2e",
  globalSetup: "./tests/e2e/global-setup.ts",
  fullyParallel: false,
  workers: 1,
  retries: CI ? 1 : 0,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: CI ? [["list"], ["html", { open: "never" }]] : [["list"]],
  use: {
    baseURL: FRONTEND,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: "cd ../backend && uv run evalstudio serve",
      url: "http://127.0.0.1:8000/api/health",
      reuseExistingServer: !CI,
      timeout: 120_000,
      stdout: "pipe",
      stderr: "pipe",
      env: { EVALSTUDIO_MOCK_ONLY: "1", DATABASE_URL: "sqlite:///./e2e.db" },
    },
    {
      command: CI ? "npm run build && npm run start" : "npm run dev",
      url: FRONTEND,
      reuseExistingServer: !CI,
      timeout: 300_000,
      env: { NEXT_PUBLIC_API_URL: "http://127.0.0.1:8000" },
    },
  ],
});
