import { expect, test } from "./fixtures"

/**
 * Asserts against data seeded through the backend's real sync path
 * (institution "E2E Bank", account "E2E Checking", transactions
 * "ROCKET RIDES E2E" / "PAYROLL E2E", available balance $1,234.56).
 * Only runs when the seeding job sets E2E_SEED=1.
 */
test.describe("Seeded banking data", () => {
  test.skip(process.env.E2E_SEED !== "1", "requires E2E_SEED=1 and a seeded backend")

  test("connections page lists the seeded institution", async ({ page }) => {
    await page.goto("/settings/connections")
    await expect(page.getByRole("heading", { name: "Connections" })).toBeVisible()
    await expect(page.getByText("E2E Bank").first()).toBeVisible()
  })

  test("accounts module shows the seeded account, balance, and transactions", async ({ page }) => {
    await page.goto("/accounts")

    // Rail rows are buttons (name, then "<type> ···· <last_four>"); select ours
    // explicitly rather than relying on the first-account fallback.
    const account = page.getByTestId("account-list").getByRole("button", { name: /E2E Checking/ })
    await expect(account).toBeVisible()
    await account.click()

    // formatCurrency renders $1234.56 as "$1,234.56".
    await expect(page.getByText(/\$1,234\.56/).first()).toBeVisible()

    // Transactions for the selected account.
    await expect(page.getByText("ROCKET RIDES E2E").first()).toBeVisible()
    await expect(page.getByText("PAYROLL E2E").first()).toBeVisible()
  })
})
