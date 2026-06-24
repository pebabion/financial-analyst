import { expect, test } from "./fixtures"

test.describe("Connections page", () => {
  test("shows empty state with connect button", async ({ page }) => {
    await page.goto("/settings/connections")
    await expect(page.getByRole("heading", { name: "Connections" })).toBeVisible()
    await expect(page.getByRole("button", { name: "Connect a Bank" })).toBeVisible()
  })
})
