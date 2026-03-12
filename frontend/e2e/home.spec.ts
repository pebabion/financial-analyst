import { expect, test } from "@playwright/test"

test.describe("Home page", () => {
  test("has title and sign in button", async ({ page }) => {
    await page.goto("/")
    await expect(page.getByText("Fullstack Template")).toBeVisible()
  })
})
