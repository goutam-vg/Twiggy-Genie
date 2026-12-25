import { defineConfig, devices } from "@playwright/test";

const FRONTEND_PORT = process.env.PW_FRONTEND_PORT || "5173";
const FRONTEND_URL = `http://127.0.0.1:${FRONTEND_PORT}`;

export default defineConfig({
  testDir: "./tests",
  fullyParallel: false,
  workers: 1,
  timeout: 60_000,
  expect: {
    timeout: 15_000,
  },
  reporter: [["list"]],
  use: {
    baseURL: FRONTEND_URL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
  webServer: [
    {
      command: "..\\.venv\\Scripts\\python.exe ..\\backend\\scripts\\run_e2e_server.py --port 8010",
      url: "http://127.0.0.1:8010/health",
      reuseExistingServer: !!process.env.PW_REUSE_SERVER,
      timeout: 30_000,
    },
    {
      command: `node ./node_modules/vite/bin/vite.js --host 127.0.0.1 --port ${FRONTEND_PORT} --strictPort`,
      url: FRONTEND_URL,
      reuseExistingServer: !!process.env.PW_REUSE_SERVER,
      timeout: 30_000,
      env: {
        VITE_API_BASE_URL: "http://127.0.0.1:8010",
      },
    },
  ],
});
