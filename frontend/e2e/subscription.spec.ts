import { test, expect } from "./fixtures"

test.describe("Subscription page", () => {
  test("shows free plan with upgrade option", async ({ page }) => {
    await page.goto("/subscription")
    await expect(page.getByRole("heading", { name: "Subscription" })).toBeVisible()
    await expect(page.getByText("Current plan")).toBeVisible()
    await expect(page.getByRole("button", { name: "Upgrade to Pro" })).toBeVisible()
  })
})
