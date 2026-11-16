// Playwright configuration. The tests drive the BUILT UI (ui/dist) served by the real
// backend with the scripted "fake" model, so they need no API key and no network.
// Run "npm run build" first: the backend only serves ui/dist if it exists at start-up.
import { defineConfig, devices } from "@playwright/test";

const python = process.platform === "win32" ? ".venv\\Scripts\\python" : ".venv/bin/python";

export default defineConfig({
  testDir: "./tests",
  workers: 1, // the tests share one backend and one database
  timeout: 60_000,
  reporter: [["list"]],
  use: {
    baseURL: "http://localhost:8765",
    locale: "ar-SA",
    viewport: { width: 1440, height: 900 },
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } }],
  webServer: {
    command: `${python} -m uvicorn naib.api.main:app --port 8765`,
    cwd: "..",
    url: "http://localhost:8765/health",
    reuseExistingServer: true,
    timeout: 120_000,
    env: {
      PYDANTIC_DISABLE_PLUGINS: "1",
      EMBED_DEVICE: "none",
      LLM_PROVIDER: "fake",
      EVALUATION_MODE: "true",
      // Open mode (no access codes), whatever the developer's .env says.
      LAWYER_ACCESS_CODE: "",
      STUDENT_ACCESS_CODE: "",
    },
  },
});
