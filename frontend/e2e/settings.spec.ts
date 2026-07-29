import { expect, test } from "./fixtures"

test.describe("Settings page", () => {
  test("redirects the settings index to Connections", async ({ page }) => {
    await page.goto("/settings")
    await expect(page).toHaveURL("/settings/connections")
  })
})
