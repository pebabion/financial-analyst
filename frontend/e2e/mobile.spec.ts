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

  test("history drawer opens even when the composer is gated", async ({ page }) => {
    // The thread rail is hidden on phones — history lives in the drawer.
    await expect(page.getByTestId("thread-rail")).toBeHidden()
    await page.getByRole("button", { name: "Chat history" }).click()
    await expect(page.getByTestId("thread-rail-sheet")).toBeVisible()
    await expect(page.getByTestId("thread-rail-sheet").getByText("Chats")).toBeVisible()

    // Esc dismisses the drawer.
    await page.keyboard.press("Escape")
    await expect(page.getByTestId("thread-rail-sheet")).toBeHidden()
  })

  test("accounts module reaches its rail through the same drawer pattern", async ({ page }) => {
    await page.goto("/accounts")
    await expect(page.getByTestId("account-rail")).toBeHidden()
    await page.getByRole("button", { name: "Account list" }).click()
    const sheet = page.getByTestId("account-rail-sheet")
    await expect(sheet).toBeVisible()
    // The module switcher travels with the rail, so Chat stays one tap away.
    await expect(sheet.getByRole("link", { name: "Chat" })).toBeVisible()
  })
})
