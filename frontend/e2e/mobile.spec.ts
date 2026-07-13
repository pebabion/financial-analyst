import { expect, test } from "./fixtures"

/**
 * Mobile-viewport checks (runs only on the mobile-chromium project —
 * iPhone 14 dimensions). Desktop specs are excluded from that project
 * and vice versa via testMatch/testIgnore in playwright.config.ts.
 */
test.describe("Mobile", () => {
  test("chat landing has no horizontal overflow", async ({ page }) => {
    await expect(page.getByText("What can I help you with today?")).toBeVisible()
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    )
    expect(overflow).toBeLessThanOrEqual(0)
  })

  test("composer is visible and the history drawer opens", async ({ page }) => {
    await expect(page.getByLabel("Message")).toBeVisible()

    // The thread rail is hidden on phones — history lives in the drawer.
    await expect(page.getByTestId("thread-rail")).toBeHidden()
    await page.getByRole("button", { name: "Chat history" }).click()
    await expect(page.getByTestId("thread-rail-sheet")).toBeVisible()
    await expect(page.getByTestId("thread-rail-sheet").getByText("Chats")).toBeVisible()

    // Esc dismisses the drawer.
    await page.keyboard.press("Escape")
    await expect(page.getByTestId("thread-rail-sheet")).toBeHidden()
  })
})
