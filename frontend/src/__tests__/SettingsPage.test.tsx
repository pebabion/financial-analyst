import { render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

const mockHas = vi.fn()
const mockNavigate = vi.fn()

vi.mock("@clerk/clerk-react", () => ({
  useAuth: () => ({ has: mockHas, isLoaded: true }),
}))

vi.mock("react-router-dom", () => ({
  useNavigate: () => mockNavigate,
}))

vi.mock("@/contexts/SettingsContext", () => ({
  useSettings: () => ({
    environment: "sandbox",
    setEnvironment: vi.fn(),
    loading: false,
  }),
}))

import { SettingsPage } from "@/pages/SettingsPage"

describe("SettingsPage", () => {
  it("renders heading and environment options", () => {
    mockHas.mockReturnValue(false)
    render(<SettingsPage />)
    expect(screen.getByText("Settings")).toBeInTheDocument()
    expect(screen.getByText("Demo")).toBeInTheDocument()
    expect(screen.getByText("Live")).toBeInTheDocument()
  })

  it("shows upgrade button linking to subscription when user has no Pro plan", () => {
    mockHas.mockReturnValue(false)
    render(<SettingsPage />)
    expect(screen.getByText("Upgrade to Pro")).toBeInTheDocument()
  })

  it("shows clickable Live option when user has Pro plan", () => {
    mockHas.mockReturnValue(true)
    render(<SettingsPage />)
    expect(screen.queryByText("Upgrade to Pro")).not.toBeInTheDocument()
  })

  it("shows Pro badge when user has no plan", () => {
    mockHas.mockReturnValue(false)
    render(<SettingsPage />)
    expect(screen.getByText("Pro")).toBeInTheDocument()
  })
})
