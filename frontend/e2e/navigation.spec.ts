import { expect, test } from "./fixtures"

test.describe("Navigation", () => {
  test("sidebar shows all nav items", async ({ page }) => {
    await expect(page.getByText("Finance", { exact: true })).toBeVisible()
    await expect(page.getByRole("link", { name: "Chat" })).toBeVisible()
    await expect(page.getByRole("link", { name: "Settings" })).toBeVisible()
  })

  test("navigates to Connections via Settings", async ({ page }) => {
    await page.getByRole("link", { name: "Settings" }).click()
    await page.getByRole("link", { name: "Connections" }).click()
    await expect(page).toHaveURL("/settings/connections")
    await expect(page.getByRole("heading", { name: "Connections" })).toBeVisible()
  })

  test("navigates to Worker via Settings", async ({ page }) => {
    await page.getByRole("link", { name: "Settings" }).click()
    await page.getByRole("link", { name: "Worker" }).click()
    await expect(page).toHaveURL("/settings/worker")
    await expect(page.getByRole("heading", { name: "Worker Status" })).toBeVisible()
  })
})
