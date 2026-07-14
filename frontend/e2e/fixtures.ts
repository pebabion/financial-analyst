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

    // Wait for the app shell to load after sign-in. Use the chat composer as
    // the readiness signal — it is present on every viewport, whereas the
    // account menu now lives in the sidebar/drawer (hidden on mobile).
    await expect(page.getByLabelText("Message")).toBeVisible({ timeout: 15000 })
    await use(page)
  },
})

export { expect }
