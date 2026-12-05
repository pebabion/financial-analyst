import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { mockEntitlements, resetEntitlements, setFree } from "./entitlementsStub"

const mockGetToken = vi.fn().mockResolvedValue("test-token")

vi.mock("@/hooks/useEntitlements", () => ({
  useEntitlements: () => mockEntitlements,
}))

vi.mock("@clerk/clerk-react", () => ({
  useAuth: () => ({ getToken: mockGetToken }),
}))

vi.mock("react-router-dom", () => ({
  Link: ({ children, to }: { children: React.ReactNode; to: string }) => (
    <a href={to}>{children}</a>
  ),
}))

// Mock fetch globally
const mockFetch = vi.fn()
global.fetch = mockFetch

import { ConnectionsPage } from "@/pages/ConnectionsPage"

describe("ConnectionsPage", () => {
  beforeEach(() => {
    resetEntitlements()
    mockFetch.mockReset()
  })

  it("renders empty state", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () => Promise.resolve([]),
    })

    render(<ConnectionsPage />)

    await waitFor(() => {
      expect(screen.getByText(/no bank connections/i)).toBeInTheDocument()
    })
  })

  it("renders connection list", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () =>
        Promise.resolve([
          {
            id: "enr_1",
            institution_name: "Chase",
            created_at: "2026-03-01T00:00:00",
            disconnected_at: null,
          },
          {
            id: "enr_3",
            institution_name: "American Express",
            created_at: "2026-02-19T00:00:00",
            disconnected_at: null,
          },
        ]),
    })

    render(<ConnectionsPage />)

    await waitFor(() => {
      expect(screen.getByText("Chase")).toBeInTheDocument()
    })
    expect(screen.getByText("American Express")).toBeInTheDocument()
    expect(screen.getAllByText(/disconnect/i).length).toBeGreaterThan(0)
  })

  it("shows disconnected enrollments separately", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () =>
        Promise.resolve([
          {
            id: "enr_2",
            institution_name: "Wells Fargo",
            created_at: "2026-01-01T00:00:00",
            disconnected_at: "2026-02-01T00:00:00",
          },
          {
            id: "enr_4",
            institution_name: "Bank of America",
            created_at: "2026-01-08T00:00:00",
            disconnected_at: "2026-03-01T00:00:00",
          },
        ]),
    })

    render(<ConnectionsPage />)

    await waitFor(() => {
      expect(screen.getByText("Wells Fargo")).toBeInTheDocument()
      expect(screen.getByText("Disconnected")).toBeInTheDocument()
    })
    expect(screen.getByText("Bank of America")).toBeInTheDocument()
  })

  it("shows recovery states without offering a link flow", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () =>
        Promise.resolve([
          {
            id: "enr_chase",
            institution_name: "Chase",
            created_at: "2026-01-01T00:00:00",
            disconnected_at: null,
            state: "needs_attention",
            recovery_action: "relink",
          },
          {
            id: "enr_amex",
            institution_name: "American Express",
            created_at: "2026-01-01T00:00:00",
            disconnected_at: "2026-02-01T00:00:00",
            state: "disconnected",
            recovery_action: "reconnect",
          },
        ]),
    })
    render(<ConnectionsPage />)

    expect(await screen.findByText("Authentication needs to be renewed")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /reconnect|connect again/i })).toBeNull()
  })

  it("offers no way to link a bank while linking is unavailable", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () => Promise.resolve([]),
    })

    render(<ConnectionsPage />)

    expect(await screen.findByText(/linking a bank is unavailable/i)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /connect a bank/i })).toBeNull()
  })

  it("shows a recoverable error state when the load fails", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 500,
      text: () => Promise.resolve("boom"),
    })

    render(<ConnectionsPage />)

    await waitFor(() => {
      expect(screen.getByText("Couldn't load connections")).toBeInTheDocument()
    })
    expect(screen.getByRole("button", { name: /try again/i })).toBeInTheDocument()
  })

  it("asks for confirmation before calling the disconnect endpoint", async () => {
    const user = userEvent.setup()

    // Initial load
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () =>
        Promise.resolve([
          {
            id: "enr_1",
            institution_name: "Chase",
            created_at: "2026-03-01T00:00:00",
            disconnected_at: null,
          },
        ]),
    })

    render(<ConnectionsPage />)

    await waitFor(() => {
      expect(screen.getByText("Chase")).toBeInTheDocument()
    })

    // Mock disconnect + refresh
    mockFetch.mockResolvedValueOnce({ ok: true, status: 204 })
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () => Promise.resolve([]),
    })

    await user.click(screen.getByRole("button", { name: "Disconnect" }))

    expect(screen.getByRole("alertdialog")).toBeInTheDocument()
    expect(screen.getByText("Disconnect Chase?")).toBeInTheDocument()
    expect(mockFetch).toHaveBeenCalledTimes(1)

    await user.click(screen.getByRole("button", { name: "Disconnect bank" }))

    await waitFor(() => {
      expect(mockFetch).toHaveBeenCalledWith(
        expect.stringContaining("/connections/enr_1"),
        expect.objectContaining({ method: "DELETE" }),
      )
    })
  })

  it("does not disconnect when confirmation is canceled", async () => {
    const user = userEvent.setup()
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () =>
        Promise.resolve([
          {
            id: "enr_1",
            institution_name: "Chase",
            created_at: "2026-03-01T00:00:00",
            disconnected_at: null,
          },
        ]),
    })

    render(<ConnectionsPage />)
    await screen.findByText("Chase")

    await user.click(screen.getByRole("button", { name: "Disconnect" }))
    await user.click(screen.getByRole("button", { name: "Cancel" }))

    await waitFor(() => {
      expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument()
    })
    expect(mockFetch).toHaveBeenCalledTimes(1)
  })
})

describe("plan gating", () => {
  beforeEach(() => {
    resetEntitlements()
    mockFetch.mockResolvedValue({ ok: true, status: 200, json: async () => [] })
  })

  it("offers the trial to a never-trialed user", async () => {
    setFree({ canStartTrial: true })
    render(<ConnectionsPage />)

    expect(await screen.findByRole("button", { name: "Start free trial" })).toBeInTheDocument()
  })

  it("offers an upgrade to a lapsed user", async () => {
    setFree({ canStartTrial: false })
    render(<ConnectionsPage />)

    expect(await screen.findByRole("button", { name: "Upgrade to Pro" })).toBeInTheDocument()
  })

  it("tells a free user their connections stopped syncing", async () => {
    setFree()
    render(<ConnectionsPage />)

    expect(await screen.findByText(/Syncing resumes when you upgrade/i)).toBeInTheDocument()
  })
})

describe("plan not yet known", () => {
  beforeEach(() => {
    resetEntitlements()
    mockFetch.mockResolvedValue({ ok: true, status: 200, json: async () => [] })
  })

  it("shows no plan-dependent action until entitlements load", async () => {
    /** Rendering the not-Pro branch first flashes "Upgrade to Pro" at a
     * paying customer on every visit to this page. */
    setFree({ isLoaded: false })
    render(<ConnectionsPage />)

    expect(screen.queryByRole("button", { name: /Upgrade to Pro/ })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /Start free trial/ })).not.toBeInTheDocument()
  })

  it("does not show the upgrade panel over the empty state while loading", async () => {
    setFree({ isLoaded: false })
    render(<ConnectionsPage />)

    await waitFor(() =>
      expect(screen.queryByText(/Connect your first bank/i)).not.toBeInTheDocument(),
    )
  })
})
