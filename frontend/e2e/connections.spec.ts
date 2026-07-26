import { expect, test } from "./fixtures"

test.describe("Connections page", () => {
  test("shows the connection state and an available next action", async ({ page }) => {
    await page.goto("/settings/connections")
    await expect(page.getByRole("heading", { name: "Connections" })).toBeVisible()
    await expect(
      page.getByRole("button", {
        name: /Connect a Bank|Start free trial|Upgrade to Pro/i,
      }),
    ).toBeVisible()
  })
})
