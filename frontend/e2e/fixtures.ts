import { setupClerkTestingToken } from "@clerk/testing/playwright"
import { test as base, expect } from "@playwright/test"

/**
 * Extended test fixture that signs in via Clerk before each test.
 * Uses setupClerkTestingToken to bypass bot detection, then signs in
 * through the Clerk UI form.
 */
export const test = base.extend({
  page: async ({ page }, use) => {
    await setupClerkTestingToken({ page })
    await page.goto("/")

    // Fill the Clerk sign-in form
    await page.getByRole("textbox", { name: /email/i }).fill(process.env.E2E_CLERK_USER_EMAIL!)
    await page.getByRole("button", { name: "Continue", exact: true }).click()
    await page.locator("input[type='password']").fill(process.env.E2E_CLERK_USER_PASSWORD!)
    await page.getByRole("button", { name: "Continue", exact: true }).click()

    // Wait for the dashboard to load after sign-in
    await expect(page.getByText("Accounts")).toBeVisible({ timeout: 15000 })
    await use(page)
  },
})

export { expect }
