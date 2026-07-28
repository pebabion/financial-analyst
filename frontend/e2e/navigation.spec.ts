import { expect, test } from "./fixtures"

test.describe("Navigation", () => {
  test("chat landing shows the brand and the account menu", async ({ page }) => {
    await expect(page.getByRole("button", { name: "Account menu" })).toBeVisible()
    // The rail leads with identity — the app was previously unnamed in its own UI.
    await expect(page.getByRole("img", { name: "Financier" })).toBeVisible()
  })

  test("opens Settings from the account menu", async ({ page }) => {
    await page.getByRole("button", { name: "Account menu" }).click()
    await page.getByRole("menuitem", { name: "Settings" }).click()
    await expect(page).toHaveURL("/settings/connections")
  })

  test("lands on chat from the bare domain", async ({ page }) => {
    await page.goto("/")
    await expect(page).toHaveURL("/chat")
    await expect(page.getByTestId("thread-list")).toBeVisible()
  })

  test("carries a legacy /?thread= link into the chat route", async ({ page }) => {
    // Links shared before chat had its own path must still open their thread.
    await page.goto("/?thread=legacy-thread-id")
    await expect(page).toHaveURL("/chat?thread=legacy-thread-id")
  })

  test("switches between the Chat and Accounts modules from the rail nav", async ({ page }) => {
    await page.getByRole("link", { name: "Accounts" }).click()
    await expect(page).toHaveURL("/accounts")
    await expect(page.getByTestId("account-list")).toBeVisible()

    await page.getByRole("link", { name: "Chat" }).click()
    await expect(page).toHaveURL("/chat")
    await expect(page.getByTestId("thread-list")).toBeVisible()
  })

  test("keeps the rail nav in place across modules and settings", async ({ page }) => {
    // The shell is one surface: the same nav is present on every route, so the
    // contextual section is the only thing that changes.
    for (const [path, section] of [
      ["/chat", "thread-list"],
      ["/accounts", "account-list"],
      ["/settings/connections", "settings-nav"],
    ] as const) {
      await page.goto(path)
      await expect(page.getByTestId(section)).toBeVisible()
      await expect(page.getByRole("link", { name: "Chat" })).toBeVisible()
      await expect(page.getByRole("link", { name: "Accounts" })).toBeVisible()
      await expect(page.getByRole("button", { name: "Account menu" })).toBeVisible()
    }
  })

  test("redirects the old settings tab to the Accounts module", async ({ page }) => {
    await page.goto("/settings/accounts")
    await expect(page).toHaveURL("/accounts")
  })

  test("navigates between settings sub-routes from the rail", async ({ page }) => {
    await page.goto("/settings/appearance")

    await page.getByTestId("settings-nav").getByRole("link", { name: "Connections" }).click()
    await expect(page).toHaveURL("/settings/connections")
    await expect(page.getByRole("heading", { name: "Connections" })).toBeVisible()
  })

  test("returns to chat from settings via the rail nav", async ({ page }) => {
    await page.goto("/settings/connections")
    await page.getByRole("link", { name: "Chat" }).click()
    await expect(page).toHaveURL("/chat")
    await expect(page.getByRole("button", { name: "Account menu" })).toBeVisible()
  })
})
