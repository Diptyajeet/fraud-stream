import { defineConfig, devices } from "@playwright/test";

const channel = process.env.CI ? undefined : "msedge";

// Tests of the public demo. DEMO_URL checks the published site instead of a local build.
export default defineConfig({
  testDir: "e2e",
  testMatch: "demo.spec.ts",
  workers: 2,
  forbidOnly: !!process.env.CI,
  timeout: 90_000, // the first use downloads Python
  use: { baseURL: process.env.DEMO_URL ?? "http://127.0.0.1:4173/fraud-stream/", trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], channel } },
    { name: "phone", use: { ...devices["Pixel 7"], channel } },
  ],
  webServer: process.env.DEMO_URL ? undefined : {
    command: "npx vite preview --mode demo --outDir dist-demo --host 127.0.0.1 --port 4173 --strictPort",
    url: "http://127.0.0.1:4173/fraud-stream/",
  },
});
