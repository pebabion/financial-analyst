import { expect, test } from "./fixtures"

test.describe("Settings page", () => {
  test("renders environment toggle with Demo selected", async ({ page }) => {
    await page.goto("/settings/environment")
    await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible()
    await expect(page.getByRole("heading", { level: 2, name: "Environment" })).toBeVisible()
    await expect(page.getByRole("button", { name: /Demo/ })).toBeVisible()
    await expect(page.getByText("Live")).toBeVisible()
  })

  test("redirects the settings index to Accounts", async ({ page }) => {
    await page.goto("/settings")
    await expect(page).toHaveURL("/settings/accounts")
  })
})
