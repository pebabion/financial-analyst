import { render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

const settings = { environment: "sandbox" as "sandbox" | "production" }

vi.mock("@/contexts/SettingsContext", () => ({
  useSettings: () => settings,
}))

import { EnvironmentBadge } from "@/components/EnvironmentBadge"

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
})
