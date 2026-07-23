import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

const mockGetToken = vi.fn().mockResolvedValue("test-token")

vi.mock("@clerk/clerk-react", () => ({
  useAuth: () => ({ getToken: mockGetToken }),
}))

let mockLinking = false
const mockOpen = vi.fn()
vi.mock("@/hooks/useStripeLink", () => ({
  useStripeLink: () => ({ open: mockOpen, linking: mockLinking }),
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

  it("has connect buttons in the header and the empty state", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () => Promise.resolve([]),
    })

    render(<ConnectionsPage />)

    await waitFor(() => {
      expect(screen.getAllByRole("button", { name: /connect a bank/i }).length).toBeGreaterThan(1)
    })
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

  it("calls disconnect endpoint", async () => {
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

    await user.click(screen.getByText(/disconnect/i))

    await waitFor(() => {
      expect(mockFetch).toHaveBeenCalledWith(
        expect.stringContaining("/connections/enr_1"),
        expect.objectContaining({ method: "DELETE" }),
      )
    })
  })
})

describe("connect button linking state", () => {
  it("disables and relabels the button while linking", async () => {
    mockLinking = true
    mockFetch.mockResolvedValueOnce({ ok: true, status: 200, json: async () => [] })
    render(<ConnectionsPage />)
    const button = await screen.findByRole("button", { name: "Connecting…" })
    expect(button).toBeDisabled()
    mockLinking = false
  })

  it("opens the Stripe link flow on click", async () => {
    mockFetch.mockResolvedValueOnce({ ok: true, status: 200, json: async () => [] })
    render(<ConnectionsPage />)
    await userEvent.click(await screen.findByRole("button", { name: "Connect a bank" }))
    expect(mockOpen).toHaveBeenCalled()
  })
})
