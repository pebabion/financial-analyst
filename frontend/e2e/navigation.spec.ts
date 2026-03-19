import { test, expect } from "./fixtures"

test.describe("Navigation", () => {
  test("sidebar shows all nav items", async ({ page }) => {
    await expect(page.getByText("Finance")).toBeVisible()
    await expect(page.getByText("Accounts")).toBeVisible()
    await expect(page.getByText("Connections")).toBeVisible()
    await expect(page.getByText("Worker")).toBeVisible()
  })

  test("navigates to Connections page", async ({ page }) => {
    await page.getByRole("link", { name: "Connections" }).click()
    await expect(page).toHaveURL("/connections")
    await expect(page.getByRole("heading", { name: "Connections" })).toBeVisible()
  })

  test("navigates to Worker page", async ({ page }) => {
    await page.getByRole("link", { name: "Worker" }).click()
    await expect(page).toHaveURL("/worker")
    await expect(page.getByRole("heading", { name: "Worker Status" })).toBeVisible()
  })
})
