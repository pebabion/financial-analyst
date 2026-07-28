import { expect, test } from "./fixtures"

test.describe("Navigation", () => {
  test("chat landing shows the account menu", async ({ page }) => {
    await expect(page.getByRole("button", { name: "Account menu" })).toBeVisible()
  })

  test("opens Settings from the account menu", async ({ page }) => {
    await page.getByRole("button", { name: "Account menu" }).click()
    await page.getByRole("menuitem", { name: "Settings" }).click()
    await expect(page).toHaveURL("/settings/connections")
  })

  test("lands on chat from the bare domain", async ({ page }) => {
    await page.goto("/")
    await expect(page).toHaveURL("/chat")
    await expect(page.getByTestId("thread-rail")).toBeVisible()
  })

  test("carries a legacy /?thread= link into the chat route", async ({ page }) => {
    // Links shared before chat had its own path must still open their thread.
    await page.goto("/?thread=legacy-thread-id")
    await expect(page).toHaveURL("/chat?thread=legacy-thread-id")
  })

  test("switches between the Chat and Accounts modules from the rail", async ({ page }) => {
    await page.getByTestId("thread-rail").getByRole("link", { name: "Accounts" }).click()
    await expect(page).toHaveURL("/accounts")
    await expect(page.getByTestId("account-rail")).toBeVisible()

    await page.getByTestId("account-rail").getByRole("link", { name: "Chat" }).click()
    await expect(page).toHaveURL("/chat")
    await expect(page.getByTestId("thread-rail")).toBeVisible()
  })

  test("redirects the old settings tab to the Accounts module", async ({ page }) => {
    await page.goto("/settings/accounts")
    await expect(page).toHaveURL("/accounts")
  })

  test("navigates between settings sub-routes via tabs", async ({ page }) => {
    await page.goto("/settings/appearance")

    await page.getByRole("link", { name: "Connections" }).click()
    await expect(page).toHaveURL("/settings/connections")
    await expect(page.getByRole("heading", { name: "Connections" })).toBeVisible()
  })

  test("returns to chat from settings", async ({ page }) => {
    await page.goto("/settings/connections")
    await page.getByRole("link", { name: "Back to chat" }).click()
    await expect(page).toHaveURL("/chat")
    await expect(page.getByRole("button", { name: "Account menu" })).toBeVisible()
  })
})
