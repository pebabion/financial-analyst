import { expect, test } from "./fixtures"

/**
 * Mobile-viewport checks (runs only on the mobile-chromium project —
 * iPhone 14 dimensions). Desktop specs are excluded from that project
 * and vice versa via testMatch/testIgnore in playwright.config.ts.
 */
test.describe("Mobile", () => {
  test("chat landing has no horizontal overflow", async ({ page }) => {
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible()
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    )
    expect(overflow).toBeLessThanOrEqual(0)
  })

  test("the rail opens as a drawer even when the composer is gated", async ({ page }) => {
    // One rail, off-canvas on phones: the shell owns the drawer, so both
    // modules reach their rail section through the same control.
    await expect(page.getByTestId("thread-list")).toBeHidden()
    await page.getByRole("button", { name: "Open navigation" }).click()

    const threads = page.getByTestId("thread-list")
    await expect(threads).toBeVisible()
    await expect(threads.getByText("Chats")).toBeVisible()
    // Module navigation lives above the contextual section, not below it.
    await expect(page.getByRole("link", { name: "Accounts" })).toBeVisible()

    // Esc dismisses the drawer.
    await page.keyboard.press("Escape")
    await expect(page.getByTestId("thread-list")).toBeHidden()
  })

  test("the accounts module reaches its rail section through the same drawer", async ({ page }) => {
    await page.goto("/accounts")
    await expect(page.getByTestId("account-list")).toBeHidden()
    await page.getByRole("button", { name: "Open navigation" }).click()
    await expect(page.getByTestId("account-list")).toBeVisible()
    await expect(page.getByRole("link", { name: "Chat" })).toBeVisible()
  })
})
