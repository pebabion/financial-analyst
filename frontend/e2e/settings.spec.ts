import { test, expect } from "./fixtures"

test.describe("Settings page", () => {
  test("renders environment toggle with Demo selected", async ({ page }) => {
    await page.goto("/settings")
    await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible()
    await expect(page.getByText("Environment")).toBeVisible()
    await expect(page.getByRole("button", { name: /Demo/ })).toBeVisible()
    await expect(page.getByText("Live")).toBeVisible()
  })
})
