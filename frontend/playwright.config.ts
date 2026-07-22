import { defineConfig, devices } from "@playwright/test";

const runtimeEnv = (globalThis as {
  process?: { env?: Record<string, string | undefined> };
}).process?.env ?? {};
const apiPort = runtimeEnv.CW_TEST_API_PORT ?? "8765";
const webPort = runtimeEnv.CW_TEST_WEB_PORT ?? "4173";
const browserExecutable = runtimeEnv.CW_TEST_BROWSER_EXECUTABLE;
const browserChannel = browserExecutable || runtimeEnv.CW_TEST_BROWSER_CHANNEL === "bundled"
  ? undefined
  : runtimeEnv.CW_TEST_BROWSER_CHANNEL ?? "chrome";

const reuseExistingServer = !runtimeEnv.CI;
const webServers = [
  {
    command:
      `python3 ../scripts/run_certification_refresh.py compliance-watch serve --host 127.0.0.1 --port ${apiPort}`,
    url: `http://127.0.0.1:${apiPort}/api/v1/system/health`,
    reuseExistingServer,
    timeout: 60_000,
  },
];
if (webPort !== apiPort) {
  webServers.push({
    command: `npm run dev -- --port ${webPort}`,
    url: `http://127.0.0.1:${webPort}/compliance-watch/overview`,
    reuseExistingServer,
    timeout: 60_000,
  });
}

export default defineConfig({
  testDir: "./tests",
  timeout: 30_000,
  fullyParallel: false,
  retries: 0,
  use: {
    baseURL: `http://127.0.0.1:${webPort}`,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "desktop-chrome",
      use: {
        ...devices["Desktop Chrome"],
        ...(browserChannel ? { channel: browserChannel } : {}),
        ...(browserExecutable ? { launchOptions: { executablePath: browserExecutable } } : {}),
      },
    },
  ],
  webServer: webServers,
});
