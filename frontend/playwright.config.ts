import { defineConfig, devices } from "@playwright/test";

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
    baseURL: "http://127.0.0.1:5173",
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
      command: "node ./node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5173 --strictPort",
      url: "http://127.0.0.1:5173",
      reuseExistingServer: !!process.env.PW_REUSE_SERVER,
      timeout: 30_000,
      env: {
        VITE_API_BASE_URL: "http://127.0.0.1:8010",
      },
    },
  ],
});
