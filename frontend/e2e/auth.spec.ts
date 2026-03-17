import { setupClerkTestingToken } from "@clerk/testing/playwright"
import { expect, test } from "@playwright/test"

test.describe("Authentication", () => {
  test("shows sign-in form for unauthenticated users", async ({ page }) => {
    await setupClerkTestingToken({ page })
    await page.goto("/")
    await expect(page.locator(".cl-signIn-root")).toBeVisible()
  })

  test("can sign in and see the dashboard", async ({ page }) => {
    await setupClerkTestingToken({ page })
    await page.goto("/")

    await page.getByRole("textbox", { name: /email/i }).fill(process.env.E2E_CLERK_USER_EMAIL!)
    await page.getByRole("button", { name: "Continue", exact: true }).click()
    await page.locator("input[type='password']").fill(process.env.E2E_CLERK_USER_PASSWORD!)
    await page.getByRole("button", { name: "Continue", exact: true }).click()

    await expect(page.getByText("Accounts")).toBeVisible()
    await expect(page.getByText("Finance")).toBeVisible()
  })
})
