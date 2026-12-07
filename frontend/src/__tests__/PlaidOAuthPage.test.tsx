import { act, render, screen, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

const mockNavigate = vi.fn()
const mockGetToken = vi.fn().mockResolvedValue("test-token")

const plaidLink = vi.hoisted(() => ({
  open: vi.fn(),
  config: null as null | {
    token: string | null
    receivedRedirectUri?: string
    onSuccess: (publicToken: string) => void
    onExit: (error: null) => void
  },
}))

vi.mock("react-plaid-link", () => ({
  usePlaidLink: (config: NonNullable<typeof plaidLink.config>) => {
    plaidLink.config = config
    return { open: plaidLink.open, ready: config.token !== null, error: null }
  },
}))

vi.mock("@clerk/clerk-react", () => ({
  useAuth: () => ({ getToken: mockGetToken }),
}))

vi.mock("react-router-dom", () => ({
  Link: ({ children, to }: { children: React.ReactNode; to: string }) => (
    <a href={to}>{children}</a>
  ),
  useNavigate: () => mockNavigate,
}))

const mockFetch = vi.fn()
global.fetch = mockFetch

import { PlaidOAuthPage } from "@/pages/PlaidOAuthPage"

describe("PlaidOAuthPage", () => {
  beforeEach(() => {
    sessionStorage.clear()
    mockFetch.mockReset()
    mockNavigate.mockReset()
    plaidLink.open.mockReset()
    plaidLink.config = null
  })

  it("resumes Link with the saved token and the URL the bank returned to", async () => {
    sessionStorage.setItem("financier.plaid.linkToken", "link-production-abc")
    window.history.pushState({}, "", "/plaid/oauth?oauth_state_id=state-1")

    render(<PlaidOAuthPage />)

    await waitFor(() => expect(plaidLink.open).toHaveBeenCalledTimes(1))
    expect(plaidLink.config?.token).toBe("link-production-abc")
    expect(plaidLink.config?.receivedRedirectUri).toContain("oauth_state_id=state-1")

    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 201,
      json: () => Promise.resolve({ id: "enr_new", institution_name: "Chase" }),
    })
    act(() => plaidLink.config?.onSuccess("public-production-xyz"))

    await waitFor(() =>
      expect(mockNavigate).toHaveBeenCalledWith("/settings/connections", { replace: true }),
    )
    expect(JSON.parse(mockFetch.mock.calls[0][1].body)).toEqual({
      link_token: "link-production-abc",
      public_token: "public-production-xyz",
    })
    expect(sessionStorage.getItem("financier.plaid.linkToken")).toBeNull()
  })

  it("sends the user back to Connections when nothing can be resumed", () => {
    render(<PlaidOAuthPage />)

    expect(screen.getByText(/can't be resumed here/i)).toBeInTheDocument()
    expect(screen.getByRole("link", { name: /back to connections/i })).toHaveAttribute(
      "href",
      "/settings/connections",
    )
    expect(plaidLink.open).not.toHaveBeenCalled()
  })
})
