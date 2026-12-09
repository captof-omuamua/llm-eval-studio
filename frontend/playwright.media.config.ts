import { defineConfig, devices } from "@playwright/test";

// Media capture against an ALREADY RUNNING backend (:8000) + frontend (:3000) with real data.
// Run: npm run media
export default defineConfig({
  testDir: "./tests/media",
  workers: 1,
  timeout: 180_000,
  reporter: [["list"]],
  use: {
    baseURL: process.env.FRONTEND_URL ?? "http://127.0.0.1:3000",
    viewport: { width: 1440, height: 900 },
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } }],
});
