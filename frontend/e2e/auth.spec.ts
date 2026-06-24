import { clerk, setupClerkTestingToken } from "@clerk/testing/playwright"
import { expect, test } from "@playwright/test"

test.describe("Authentication", () => {
  test("shows sign-in form for unauthenticated users", async ({ page }) => {
    await setupClerkTestingToken({ page })
    await page.goto("/", { waitUntil: "domcontentloaded" })
    await expect(page.locator(".cl-signIn-root")).toBeVisible({ timeout: 30000 })
  })

  test("can sign in and see the chat landing", async ({ page }) => {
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

    await expect(page.getByRole("link", { name: "Chat" })).toBeVisible()
    await expect(page.getByText("Finance", { exact: true })).toBeVisible()
    await expect(
      page.getByRole("heading", { name: "Chat about your finances" }),
    ).toBeVisible()
  })
})
