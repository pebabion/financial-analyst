import { render, screen } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it, vi } from "vitest"

const settings = { environment: "sandbox" as "sandbox" | "production", loading: false }

vi.mock("@/contexts/SettingsContext", () => ({
  useSettings: () => settings,
}))

import { EnvironmentBadge, EnvironmentBadgeLink } from "@/components/EnvironmentBadge"

describe("EnvironmentBadge", () => {
  it("shows Demo in the sandbox environment", () => {
    settings.environment = "sandbox"
    render(<EnvironmentBadge />)
    expect(screen.getByText("Demo")).toBeInTheDocument()
  })

  it("shows Live in a non-sandbox environment", () => {
    settings.environment = "production"
    render(<EnvironmentBadge />)
    expect(screen.getByText("Live")).toBeInTheDocument()
  })

  it("shows a neutral placeholder while the environment loads", () => {
    settings.loading = true
    render(<EnvironmentBadge />)
    expect(screen.getByLabelText("Loading environment")).toBeInTheDocument()
    expect(screen.queryByText("Demo")).not.toBeInTheDocument()
    settings.loading = false
  })

  it("links the visible context to environment settings", () => {
    settings.environment = "sandbox"
    render(
      <MemoryRouter>
        <EnvironmentBadgeLink />
      </MemoryRouter>,
    )
    expect(
      screen.getByRole("link", { name: "Demo environment — manage environment" }),
    ).toHaveAttribute("href", "/settings/environment")
  })
})
