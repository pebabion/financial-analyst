import { expect, test } from "./fixtures"

test.describe("Navigation", () => {
  test("chat landing shows the account menu", async ({ page }) => {
    await expect(page.getByRole("heading", { name: "Chat about your finances" })).toBeVisible()
    await expect(page.getByRole("button", { name: "Account menu" })).toBeVisible()
  })

  test("opens Settings from the account menu", async ({ page }) => {
    await page.getByRole("button", { name: "Account menu" }).click()
    await page.getByRole("menuitem", { name: "Settings" }).click()
    await expect(page).toHaveURL("/settings/accounts")
  })

  test("navigates between settings sub-routes via tabs", async ({ page }) => {
    await page.goto("/settings/accounts")

    await page.getByRole("link", { name: "Connections" }).click()
    await expect(page).toHaveURL("/settings/connections")
    await expect(page.getByRole("heading", { name: "Connections" })).toBeVisible()

    await page.getByRole("link", { name: "Worker" }).click()
    await expect(page).toHaveURL("/settings/worker")
    await expect(page.getByRole("heading", { name: "Worker Status" })).toBeVisible()
  })

  test("returns to chat from settings", async ({ page }) => {
    await page.goto("/settings/accounts")
    await page.getByRole("link", { name: "Back to chat" }).click()
    await expect(page).toHaveURL("/")
    await expect(page.getByRole("heading", { name: "Chat about your finances" })).toBeVisible()
  })
})
