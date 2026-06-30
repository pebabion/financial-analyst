import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

const mockHas = vi.fn()
const mockNavigate = vi.fn()
const settings = {
  environment: "sandbox" as "sandbox" | "production",
  setEnvironment: vi.fn(),
  loading: false,
}

vi.mock("@clerk/clerk-react", () => ({
  useAuth: () => ({ has: mockHas, isLoaded: true }),
}))

vi.mock("react-router-dom", () => ({
  useNavigate: () => mockNavigate,
}))

vi.mock("@/contexts/SettingsContext", () => ({
  useSettings: () => settings,
}))

import { SettingsPage } from "@/pages/SettingsPage"

describe("SettingsPage", () => {
  beforeEach(() => {
    mockHas.mockReset()
    mockNavigate.mockReset()
    settings.environment = "sandbox"
    settings.loading = false
    settings.setEnvironment = vi.fn()
  })

  it("renders heading and environment options", () => {
    mockHas.mockReturnValue(false)
    render(<SettingsPage />)
    expect(screen.getByRole("heading", { level: 2, name: "Environment" })).toBeInTheDocument()
    expect(screen.getByText("Demo")).toBeInTheDocument()
    expect(screen.getByText("Live")).toBeInTheDocument()
  })

  it("shows a loading state", () => {
    settings.loading = true
    mockHas.mockReturnValue(false)
    const { container } = render(<SettingsPage />)
    expect(container.querySelectorAll('[data-slot="skeleton"]').length).toBeGreaterThan(0)
    expect(screen.queryByText(/loading/i)).not.toBeInTheDocument()
  })

  it("shows upgrade button linking to subscription when user has no Pro plan", () => {
    mockHas.mockReturnValue(false)
    render(<SettingsPage />)
    expect(screen.getByText("Upgrade to Pro")).toBeInTheDocument()
  })

  it("navigates to subscription when clicking upgrade", async () => {
    mockHas.mockReturnValue(false)
    render(<SettingsPage />)
    await userEvent.click(screen.getByText("Upgrade to Pro"))
    expect(mockNavigate).toHaveBeenCalledWith("/settings/subscription")
  })

  it("shows clickable Live option when user has Pro plan", () => {
    mockHas.mockReturnValue(true)
    render(<SettingsPage />)
    expect(screen.queryByText("Upgrade to Pro")).not.toBeInTheDocument()
  })

  it("clicking Demo selects the sandbox environment", async () => {
    mockHas.mockReturnValue(true)
    settings.environment = "production"
    render(<SettingsPage />)
    await userEvent.click(screen.getByText("Demo"))
    expect(settings.setEnvironment).toHaveBeenCalledWith("sandbox")
  })

  it("clicking Live selects the production environment when Pro", async () => {
    mockHas.mockReturnValue(true)
    render(<SettingsPage />)
    await userEvent.click(screen.getByText("Live"))
    expect(settings.setEnvironment).toHaveBeenCalledWith("production")
  })
})
