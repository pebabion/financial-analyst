import { clerk } from "@clerk/testing/playwright"
import { test as base, expect } from "@playwright/test"

/**
 * Extended test fixture that signs in via Clerk before each test.
 * Requires E2E_CLERK_USER_EMAIL and E2E_CLERK_USER_PASSWORD env vars.
 */
export const test = base.extend({
  page: async ({ page }, use) => {
    await page.goto("/")
    await clerk.signIn({
      page,
      signInParams: {
        strategy: "password",
        identifier: process.env.E2E_CLERK_USER_EMAIL!,
        password: process.env.E2E_CLERK_USER_PASSWORD!,
      },
    })
    await page.waitForURL("/")
    await use(page)
  },
})

export { expect }
