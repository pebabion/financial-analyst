import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it } from "vitest"
import { ThemeProvider } from "@/contexts/ThemeContext"
import { AppearancePage } from "@/pages/AppearancePage"

function renderPage() {
  return render(
    <ThemeProvider>
      <AppearancePage />
    </ThemeProvider>,
  )
}

afterEach(() => {
  localStorage.clear()
  document.documentElement.classList.remove("dark")
})

describe("AppearancePage", () => {
  it("offers light, dark, and system options with system selected by default", () => {
    renderPage()
    expect(screen.getByRole("button", { name: /light/i })).toHaveAttribute("aria-pressed", "false")
    expect(screen.getByRole("button", { name: /dark/i })).toHaveAttribute("aria-pressed", "false")
    expect(screen.getByRole("button", { name: /system/i })).toHaveAttribute("aria-pressed", "true")
  })

  it("selecting Dark applies the theme and persists it", async () => {
    renderPage()
    await userEvent.click(screen.getByRole("button", { name: /dark/i }))
    expect(screen.getByRole("button", { name: /dark/i })).toHaveAttribute("aria-pressed", "true")
    expect(document.documentElement.classList.contains("dark")).toBe(true)
    expect(localStorage.getItem("theme")).toBe("dark")
  })

  it("selecting Light after Dark switches back", async () => {
    renderPage()
    await userEvent.click(screen.getByRole("button", { name: /dark/i }))
    await userEvent.click(screen.getByRole("button", { name: /light/i }))
    expect(document.documentElement.classList.contains("dark")).toBe(false)
    expect(localStorage.getItem("theme")).toBe("light")
  })

  it("reflects a previously stored choice", () => {
    localStorage.setItem("theme", "light")
    renderPage()
    expect(screen.getByRole("button", { name: /light/i })).toHaveAttribute("aria-pressed", "true")
  })
})
