import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"
import { ThemeProvider, useTheme } from "@/contexts/ThemeContext"

function Probe() {
  const { theme, resolvedTheme, setTheme } = useTheme()
  return (
    <div>
      <span data-testid="theme">{theme}</span>
      <span data-testid="resolved">{resolvedTheme}</span>
      <button type="button" onClick={() => setTheme("light")}>
        set-light
      </button>
      <button type="button" onClick={() => setTheme("dark")}>
        set-dark
      </button>
      <button type="button" onClick={() => setTheme("system")}>
        set-system
      </button>
    </div>
  )
}

function renderWithProvider() {
  return render(
    <ThemeProvider>
      <Probe />
    </ThemeProvider>,
  )
}

/** Minimal matchMedia stub; returns the given preference and captures listeners. */
function stubMatchMedia(prefersDark: boolean) {
  const listeners: ((e: { matches: boolean }) => void)[] = []
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: prefersDark,
    media: query,
    addEventListener: (_: string, cb: (e: { matches: boolean }) => void) => listeners.push(cb),
    removeEventListener: () => {},
  }))
  return listeners
}

afterEach(() => {
  vi.unstubAllGlobals()
  localStorage.clear()
  document.documentElement.classList.remove("dark")
})

describe("ThemeProvider", () => {
  it("defaults to system, resolving light without an OS dark preference", () => {
    renderWithProvider()
    expect(screen.getByTestId("theme")).toHaveTextContent("system")
    expect(screen.getByTestId("resolved")).toHaveTextContent("light")
    expect(document.documentElement.classList.contains("dark")).toBe(false)
  })

  it("resolves system to dark when the OS prefers dark", () => {
    stubMatchMedia(true)
    renderWithProvider()
    expect(screen.getByTestId("resolved")).toHaveTextContent("dark")
    expect(document.documentElement.classList.contains("dark")).toBe(true)
  })

  it("applies and persists an explicit dark choice", async () => {
    renderWithProvider()
    await userEvent.click(screen.getByText("set-dark"))
    expect(document.documentElement.classList.contains("dark")).toBe(true)
    expect(localStorage.getItem("theme")).toBe("dark")
  })

  it("clears the stored key when returning to system", async () => {
    renderWithProvider()
    await userEvent.click(screen.getByText("set-dark"))
    await userEvent.click(screen.getByText("set-system"))
    expect(localStorage.getItem("theme")).toBeNull()
    expect(document.documentElement.classList.contains("dark")).toBe(false)
  })

  it("restores a stored choice on mount", () => {
    localStorage.setItem("theme", "dark")
    renderWithProvider()
    expect(screen.getByTestId("theme")).toHaveTextContent("dark")
    expect(document.documentElement.classList.contains("dark")).toBe(true)
  })

  it("ignores an unknown stored value", () => {
    localStorage.setItem("theme", "hotdog")
    renderWithProvider()
    expect(screen.getByTestId("theme")).toHaveTextContent("system")
  })

  it("follows live OS preference changes while in system mode", async () => {
    const listeners = stubMatchMedia(false)
    renderWithProvider()
    expect(screen.getByTestId("resolved")).toHaveTextContent("light")
    const { act } = await import("react")
    act(() => {
      for (const cb of listeners) cb({ matches: true })
    })
    expect(screen.getByTestId("resolved")).toHaveTextContent("dark")
    expect(document.documentElement.classList.contains("dark")).toBe(true)
  })

  it("an explicit choice overrides the OS preference", async () => {
    stubMatchMedia(true)
    renderWithProvider()
    await userEvent.click(screen.getByText("set-light"))
    expect(screen.getByTestId("resolved")).toHaveTextContent("light")
    expect(document.documentElement.classList.contains("dark")).toBe(false)
  })
})
