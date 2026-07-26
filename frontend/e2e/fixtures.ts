import { clerk, setupClerkTestingToken } from "@clerk/testing/playwright"
import { test as base, expect } from "@playwright/test"

/**
 * Extended test fixture that signs in via Clerk before each test.
 * Uses setupClerkTestingToken + clerk.signIn() to authenticate
 * via the Clerk Backend API (no UI interaction needed).
 */
export const test = base.extend({
  page: async ({ page }, use) => {
    await setupClerkTestingToken({ page })
    await page.goto("/", { waitUntil: "domcontentloaded" })
    await page.waitForFunction(() => (window as any).Clerk?.loaded, null, { timeout: 30000 })

    await clerk.signIn({
      page,
      signInParams: {
        strategy: "password",
        identifier: process.env.E2E_CLERK_USER_EMAIL!,
        password: process.env.E2E_CLERK_USER_PASSWORD!,
      },
    })

    // The composer is intentionally absent for free/expired users. The account
    // menu proves that authentication and the app shell are both ready without
    // assuming that this fixture user may start a paid AI run.
    await expect(page.getByRole("button", { name: "Account menu" })).toBeVisible({
      timeout: 15000,
    })
    await use(page)
  },
})

export { expect }
