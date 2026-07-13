import { defineConfig, devices } from "@playwright/test"

const isCI = !!process.env.CI

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: isCI,
  retries: isCI ? 2 : 0,
  workers: isCI ? 1 : undefined,
  reporter: isCI ? "github" : "html",
  globalSetup: "./e2e/global.setup.ts",
  timeout: isCI ? 60000 : 30000,
  use: {
    baseURL: "http://localhost:5173",
    trace: "on-first-retry",
    screenshot: "only-on-failure",
  },
  projects: isCI
    ? [
        { name: "chromium", use: { ...devices["Desktop Chrome"] }, testIgnore: /mobile\.spec\.ts/ },
        // Mobile checks run chromium-only in CI to keep runtime in check.
        {
          name: "mobile-chromium",
          use: { ...devices["iPhone 14"], defaultBrowserType: "chromium" },
          testMatch: /mobile\.spec\.ts/,
        },
      ]
    : [
        { name: "chromium", use: { ...devices["Desktop Chrome"] }, testIgnore: /mobile\.spec\.ts/ },
        { name: "firefox", use: { ...devices["Desktop Firefox"] }, testIgnore: /mobile\.spec\.ts/ },
        { name: "webkit", use: { ...devices["Desktop Safari"] }, testIgnore: /mobile\.spec\.ts/ },
        {
          name: "mobile-chromium",
          use: { ...devices["iPhone 14"], defaultBrowserType: "chromium" },
          testMatch: /mobile\.spec\.ts/,
        },
      ],
  webServer: {
    command: isCI ? "pnpm preview --port 5173" : "pnpm dev",
    url: "http://localhost:5173",
    reuseExistingServer: !isCI,
    timeout: isCI ? 120000 : 60000,
  },
})
