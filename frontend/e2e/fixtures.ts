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
    await page.goto("/", { waitUntil: "networkidle" })

    // Wait for Clerk JS to fully initialize before signing in
    await page.waitForFunction(() => (window as any).Clerk?.loaded, null, { timeout: 30000 })

    await clerk.signIn({
      page,
      signInParams: {
        strategy: "password",
        identifier: process.env.E2E_CLERK_USER_EMAIL!,
        password: process.env.E2E_CLERK_USER_PASSWORD!,
      },
    })

    // Wait for the dashboard to load after sign-in
    await expect(page.getByRole("link", { name: "Accounts" })).toBeVisible({ timeout: 15000 })
    await use(page)
  },
})

export { expect }
