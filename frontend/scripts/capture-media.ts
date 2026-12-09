// Runs the media Playwright spec against an already running backend + frontend.
//   npx tsx scripts/capture-media.ts
// Output: ../docs/media/{runs,run-detail,trace,compare,new-run}.png and tour.webm (1440x900).
import { spawnSync } from "node:child_process";

const r = spawnSync("npx", ["playwright", "test", "-c", "playwright.media.config.ts"], {
  stdio: "inherit",
  shell: true,
});
process.exit(r.status ?? 1);
