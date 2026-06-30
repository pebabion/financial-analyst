import { expect, test } from "./fixtures"

test.describe("Worker Status page", () => {
  test("renders health and job history sections", async ({ page }) => {
    await page.goto("/settings/worker")
    await expect(page.getByRole("heading", { name: "Sync & worker" })).toBeVisible()
    await expect(page.getByText("Health", { exact: true })).toBeVisible()
    await expect(page.getByText("Job History", { exact: true })).toBeVisible()
  })
})
