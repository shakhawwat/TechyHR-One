import { defineConfig, devices } from "@playwright/test";

const e2ePort = Number(process.env.E2E_PORT ?? 3100);
const baseURL = process.env.PLAYWRIGHT_BASE_URL ?? `http://127.0.0.1:${e2ePort}`;
const backendBaseURL = process.env.PLAYWRIGHT_API_BASE_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  testDir: ".",
  testMatch: [
    "tests/e2e/**/*.spec.ts",
    "e2e/**/*.spec.ts",
  ],
  timeout: 300_000,
  expect: {
    timeout: 30_000,
  },
  use: { 
    baseURL, 
    trace: "on-first-retry",
    actionTimeout: 30_000,
    navigationTimeout: 60_000,
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: ".venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000",
      cwd: "../backend",
      env: {
        ...process.env,
        DEBUG: "false",
        ENVIRONMENT: "test",
        LLM_DRAFT_ENABLED: "false",
        CORS_ALLOWED_ORIGINS: JSON.stringify([
          "http://localhost:3000",
          "http://127.0.0.1:3000",
          "http://localhost:3100",
          "http://127.0.0.1:3100",
        ]),
      },
      url: `${backendBaseURL}/openapi.json`,
      reuseExistingServer: true,
      timeout: 120_000,
    },
    {
      command: "npm run dev:e2e",
      env: {
        ...process.env,
        NEXT_PUBLIC_API_BASE_URL: backendBaseURL,
      },
      url: `${baseURL}/support`,
      reuseExistingServer: true,
      timeout: 120_000,
    },
  ],
});
