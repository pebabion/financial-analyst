import { test, expect } from "./fixtures"

test.describe("Subscription page", () => {
  test("shows the current plan and its available action", async ({ page }) => {
    await page.goto("/subscription")
    await expect(page.getByRole("heading", { name: "Subscription" })).toBeVisible()
    await expect(page.getByText("Current plan")).toBeVisible()
    await expect(
      page.getByRole("button", {
        name: /Start free trial|Upgrade to Pro|Subscribe now|Manage subscription/i,
      }),
    ).toBeVisible()
  })
})
