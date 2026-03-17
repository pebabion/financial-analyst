import { clerk, setupClerkTestingToken } from "@clerk/testing/playwright"
import { expect, test } from "@playwright/test"

test.describe("Authentication", () => {
  test("shows sign-in form for unauthenticated users", async ({ page }) => {
    if (process.env.CI) {
      page.on("console", (msg) => console.log(`[browser] ${msg.type()}: ${msg.text()}`))
      page.on("pageerror", (err) => console.error(`[browser error] ${err.message}`))
    }

    await setupClerkTestingToken({ page })
    await page.goto("/", { waitUntil: "domcontentloaded" })

    // Log page content for debugging if Clerk doesn't load
    if (process.env.CI) {
      const html = await page.content()
      console.log(`[debug] Page title: ${await page.title()}`)
      console.log(`[debug] Body length: ${html.length}`)
      console.log(`[debug] Has clerk class: ${html.includes("cl-")}`)
      console.log(`[debug] Has root div: ${html.includes("id=\"root\"")}`)
    }

    await expect(page.locator(".cl-signIn-root")).toBeVisible({ timeout: 30000 })
  })

  test("can sign in and see the dashboard", async ({ page }) => {
    if (process.env.CI) {
      page.on("console", (msg) => console.log(`[browser] ${msg.type()}: ${msg.text()}`))
      page.on("pageerror", (err) => console.error(`[browser error] ${err.message}`))
    }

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

    await expect(page.getByRole("link", { name: "Accounts" })).toBeVisible()
    await expect(page.getByText("Finance")).toBeVisible()
  })
})
