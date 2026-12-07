import { act, render, screen, waitFor } from "@testing-library/react"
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

// Plaid Link is a third-party iframe; stand in for it. Tests drive Link's
// callbacks through `plaidLink`, the way the real handler would.
const plaidLink = vi.hoisted(() => ({
  open: vi.fn(),
  token: null as string | null,
  onSuccess: null as null | ((publicToken: string) => void),
  onExit: null as null | ((error: { display_message: string | null } | null) => void),
}))

vi.mock("react-plaid-link", () => ({
  usePlaidLink: (config: {
    token: string | null
    onSuccess: (publicToken: string) => void
    onExit: (error: { display_message: string | null } | null) => void
  }) => {
    plaidLink.token = config.token
    plaidLink.onSuccess = config.onSuccess
    plaidLink.onExit = config.onExit
    return { open: plaidLink.open, ready: config.token !== null, error: null }
  },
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

  it("links a bank: Link token, Plaid Link, exchange, then a fresh list", async () => {
    const user = userEvent.setup()
    plaidLink.open.mockReset()
    mockFetch.mockResolvedValueOnce({ ok: true, status: 200, json: () => Promise.resolve([]) })

    render(<ConnectionsPage />)
    await screen.findByText(/no bank connections yet/i)

    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () => Promise.resolve({ link_token: "link-production-abc", expiration: "2026-12-08" }),
    })
    await user.click(screen.getByRole("button", { name: /connect a bank/i }))

    await waitFor(() => expect(plaidLink.open).toHaveBeenCalledTimes(1))
    expect(mockFetch).toHaveBeenLastCalledWith(
      expect.stringContaining("/plaid/link-token"),
      expect.objectContaining({ method: "POST" }),
    )

    // The exchange, then the list reload with the new bank in it.
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 201,
      json: () => Promise.resolve({ id: "enr_new", institution_name: "Chase" }),
    })
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () =>
        Promise.resolve([
          {
            id: "enr_new",
            institution_name: "Chase",
            created_at: "2026-12-07T00:00:00",
            disconnected_at: null,
            state: "active",
            recovery_action: null,
          },
        ]),
    })
    act(() => plaidLink.onSuccess?.("public-production-xyz"))

    expect(await screen.findByText("Chase")).toBeInTheDocument()
    const exchange = mockFetch.mock.calls.find(([url]) => String(url).includes("/plaid/exchange"))
    expect(exchange).toBeDefined()
    expect(JSON.parse(exchange?.[1].body)).toEqual({
      link_token: "link-production-abc",
      public_token: "public-production-xyz",
    })
  })

  it("shows Plaid's message when Link exits with an error", async () => {
    const user = userEvent.setup()
    mockFetch.mockResolvedValueOnce({ ok: true, status: 200, json: () => Promise.resolve([]) })
    render(<ConnectionsPage />)
    await screen.findByText(/no bank connections yet/i)

    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () => Promise.resolve({ link_token: "link-production-abc", expiration: "2026-12-08" }),
    })
    await user.click(screen.getByRole("button", { name: /connect a bank/i }))
    await waitFor(() => expect(plaidLink.token).toBe("link-production-abc"))

    act(() => plaidLink.onExit?.({ display_message: "The bank is down. Try later." }))

    expect(await screen.findByRole("alert")).toHaveTextContent("The bank is down. Try later.")
    expect(screen.getByRole("button", { name: /connect a bank/i })).toBeEnabled()
  })

  it("says so when the Link token can't be fetched", async () => {
    const user = userEvent.setup()
    mockFetch.mockResolvedValueOnce({ ok: true, status: 200, json: () => Promise.resolve([]) })
    render(<ConnectionsPage />)
    await screen.findByText(/no bank connections yet/i)

    mockFetch.mockResolvedValueOnce({ ok: false, status: 503, text: () => Promise.resolve("") })
    await user.click(screen.getByRole("button", { name: /connect a bank/i }))

    expect(await screen.findByRole("alert")).toHaveTextContent(/couldn't start linking/i)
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

  it("gives a free user no way to link a bank", async () => {
    setFree()
    render(<ConnectionsPage />)

    await screen.findByText(/no bank connections yet/i)
    expect(screen.queryByRole("button", { name: /connect a bank/i })).toBeNull()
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
