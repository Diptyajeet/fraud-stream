import { defineConfig, devices } from "@playwright/test";

// On a Windows laptop, use the Edge that is already there. CI installs Chromium.
const channel = process.env.CI ? undefined : "msedge";
// Give each run its own port to run several at once. Each port has its own database.
const address = `http://127.0.0.1:${process.env.SITE_PORT ?? 8002}`;
const desktop = { ...devices["Desktop Chrome"], channel };

export default defineConfig({
  testDir: "e2e",
  testIgnore: "demo.spec.ts", // needs playwright.demo.config.ts
  workers: 1, // the tests share one database
  forbidOnly: !!process.env.CI,
  timeout: 20_000,
  expect: { timeout: 5_000 },
  use: { baseURL: address, trace: "retain-on-failure" },
  projects: [
    { name: "desktop light", use: { ...desktop, colorScheme: "light" } },
    { name: "desktop dark", use: { ...desktop, colorScheme: "dark" } },
    { name: "phone", use: { ...devices["Pixel 7"], channel } },
  ],
  webServer: {
    command: `"${process.env.PYTHON ?? "python"}" -m tests.site_server`,
    cwd: "..",
    url: `${address}/health`,
    timeout: 60_000,
  },
});
