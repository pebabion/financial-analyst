import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

vi.mock("@clerk/clerk-react", () => ({
  useUser: () => ({
    user: {
      fullName: "Test User",
      imageUrl: "https://example.com/avatar.png",
      primaryEmailAddress: { emailAddress: "test@example.com" },
    },
  }),
  useClerk: () => ({ signOut: vi.fn() }),
}))

vi.mock("react-router-dom", () => ({ useNavigate: () => vi.fn() }))
vi.mock("@/contexts/SettingsContext", () => ({
  useSettings: () => ({ environment: "sandbox" }),
}))

import { UserMenu } from "@/components/UserMenu"
import { ThemeProvider } from "@/contexts/ThemeContext"

describe("UserMenu (real dropdown)", () => {
  it("opens the menu and exposes items on click", async () => {
    render(<UserMenu />)
    const trigger = screen.getByRole("button", { name: "Account menu" })
    await userEvent.click(trigger)
    // does the menu open and expose role=menuitem?
    const items = await screen.findAllByRole("menuitem")
    expect(items.map((i) => i.textContent)).toEqual(
      expect.arrayContaining(["Settings", "Subscription", "Log out"]),
    )
  })

  it("switches the theme from the Theme submenu", async () => {
    render(
      <ThemeProvider>
        <UserMenu />
      </ThemeProvider>,
    )
    await userEvent.click(screen.getByRole("button", { name: "Account menu" }))
    await userEvent.click(await screen.findByRole("menuitem", { name: /theme/i }))
    await userEvent.click(await screen.findByRole("menuitemradio", { name: "Dark" }))
    expect(document.documentElement.classList.contains("dark")).toBe(true)
    expect(localStorage.getItem("theme")).toBe("dark")
    localStorage.clear()
    document.documentElement.classList.remove("dark")
  })
})
