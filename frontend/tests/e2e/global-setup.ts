import fs from "node:fs";
import path from "node:path";

export default function globalSetup() {
  const db = path.resolve(__dirname, "../../../backend/e2e.db");
  for (const f of [db, `${db}-wal`, `${db}-shm`]) {
    try {
      fs.rmSync(f, { force: true });
    } catch {
      /* a running server may hold the file; reuseExistingServer runs keep it */
    }
  }
}
