import { clerk } from "@clerk/testing/playwright"
import { expect, test } from "@playwright/test"

test.describe("Authentication", () => {
  test("shows sign-in form for unauthenticated users", async ({ page }) => {
    await page.goto("/")
    await expect(page.locator(".cl-signIn-root")).toBeVisible()
  })

  test("can sign in and see the dashboard", async ({ page }) => {
    await page.goto("/")
    await clerk.signIn({
      page,
      signInParams: {
        strategy: "password",
        identifier: process.env.E2E_CLERK_USER_EMAIL!,
        password: process.env.E2E_CLERK_USER_PASSWORD!,
      },
    })
    await expect(page.getByText("Accounts")).toBeVisible()
    await expect(page.getByText("Finance")).toBeVisible()
  })
})
