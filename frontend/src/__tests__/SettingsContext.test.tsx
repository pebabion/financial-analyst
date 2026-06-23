import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import type { ReactNode } from "react"
import { beforeEach, describe, expect, it, vi } from "vitest"

const mockGetToken = vi.fn()
const mockApiFetch = vi.fn()
const auth = { isSignedIn: true }

vi.mock("@clerk/clerk-react", () => ({
  useAuth: () => ({ getToken: mockGetToken, isSignedIn: auth.isSignedIn }),
}))

vi.mock("@/lib/api", () => ({
  apiFetch: (...args: unknown[]) => mockApiFetch(...args),
}))

import { SettingsProvider, useSettings } from "@/contexts/SettingsContext"

function Consumer() {
  const { environment, setEnvironment, loading } = useSettings()
  return (
    <div>
      <span data-testid="env">{environment}</span>
      <span data-testid="loading">{String(loading)}</span>
      <button type="button" onClick={() => setEnvironment("production")}>
        switch
      </button>
    </div>
  )
}

function renderProvider(children: ReactNode) {
  return render(<SettingsProvider>{children}</SettingsProvider>)
}

describe("SettingsContext", () => {
  beforeEach(() => {
    mockGetToken.mockReset().mockResolvedValue("tok")
    mockApiFetch.mockReset()
    auth.isSignedIn = true
  })

  it("loads the environment from the API", async () => {
    mockApiFetch.mockResolvedValueOnce({ teller_environment: "production" })
    renderProvider(<Consumer />)
    await waitFor(() => expect(screen.getByTestId("env").textContent).toBe("production"))
    expect(screen.getByTestId("loading").textContent).toBe("false")
    expect(mockApiFetch).toHaveBeenCalledWith("/settings", "tok")
  })

  it("setEnvironment PUTs and updates state", async () => {
    mockApiFetch.mockResolvedValueOnce({ teller_environment: "sandbox" })
    renderProvider(<Consumer />)
    await waitFor(() => expect(screen.getByTestId("loading").textContent).toBe("false"))

    mockApiFetch.mockResolvedValueOnce({})
    await userEvent.click(screen.getByText("switch"))

    await waitFor(() => expect(screen.getByTestId("env").textContent).toBe("production"))
    expect(mockApiFetch).toHaveBeenLastCalledWith(
      "/settings",
      "tok",
      expect.objectContaining({ method: "PUT" }),
    )
  })

  it("does not load when signed out", () => {
    auth.isSignedIn = false
    renderProvider(<Consumer />)
    expect(mockApiFetch).not.toHaveBeenCalled()
    expect(screen.getByTestId("env").textContent).toBe("sandbox")
  })
})
