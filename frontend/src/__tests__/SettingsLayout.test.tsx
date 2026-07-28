import { render, screen } from "@testing-library/react"
import { Route, Routes } from "react-router-dom"
import { describe, expect, it, vi } from "vitest"

vi.mock("@clerk/clerk-react", () => ({
  useClerk: () => ({ signOut: vi.fn() }),
  useUser: () => ({ user: null }),
}))

import { SettingsLayout } from "@/components/SettingsLayout"
import { ShellHarness } from "./shellHarness"

function renderAt(path: string) {
  return render(
    <ShellHarness initialEntries={[path]}>
      <Routes>
        <Route path="/settings" element={<SettingsLayout />}>
          <Route path="connections" element={<div data-testid="outlet" />} />
          <Route path="appearance" element={<div data-testid="outlet" />} />
        </Route>
      </Routes>
    </ShellHarness>,
  )
}

describe("SettingsLayout", () => {
  it("renders the heading and routed outlet", () => {
    renderAt("/settings/connections")
    expect(screen.getByRole("heading", { level: 1, name: "Settings" })).toBeInTheDocument()
    expect(screen.getByTestId("outlet")).toBeInTheDocument()
  })

  it("renders a rail link for each settings sub-route", () => {
    renderAt("/settings/connections")
    const sections: [string, string][] = [
      ["Connections", "/settings/connections"],
      ["Appearance", "/settings/appearance"],
      ["Subscription", "/settings/subscription"],
    ]
    for (const [label, href] of sections) {
      expect(screen.getByRole("link", { name: label })).toHaveAttribute("href", href)
    }
  })

  it("marks the open section as current", () => {
    renderAt("/settings/appearance")
    // Base UI renders boolean state as a bare attribute: present when active.
    expect(screen.getByRole("link", { name: "Appearance" })).toHaveAttribute("data-active")
    expect(screen.getByRole("link", { name: "Connections" })).not.toHaveAttribute("data-active")
  })

  it("no longer hosts Accounts, which is a module of its own", () => {
    renderAt("/settings/connections")
    expect(screen.queryByRole("link", { name: "Accounts" })).not.toBeInTheDocument()
  })

  it("leaves navigation and sign-out to the shell", () => {
    renderAt("/settings/connections")
    // The rail owns module switching and the account menu owns sign-out, so
    // Settings no longer ships a "Back to chat" link or its own sign-out.
    expect(screen.queryByRole("link", { name: "Back to chat" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Sign out" })).not.toBeInTheDocument()
  })
})
