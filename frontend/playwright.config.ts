import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  timeout: 30_000,
  fullyParallel: false,
  retries: 0,
  use: {
    baseURL: "http://127.0.0.1:4173",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "desktop-chrome", use: { ...devices["Desktop Chrome"], channel: "chrome" } },
  ],
  webServer: [
    {
      command:
        "python3 ../scripts/run_certification_refresh.py compliance-watch serve --host 127.0.0.1 --port 8765",
      url: "http://127.0.0.1:8765/api/v1/system/health",
      reuseExistingServer: true,
      timeout: 60_000,
    },
    {
      command: "npm run dev -- --port 4173",
      url: "http://127.0.0.1:4173/compliance-watch/overview",
      reuseExistingServer: true,
      timeout: 60_000,
    },
  ],
});
