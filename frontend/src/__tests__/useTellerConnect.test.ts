import { renderHook, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const mockGetToken = vi.fn()
const mockApiFetch = vi.fn()
// Hoisted so the (also hoisted) vi.mock factory can read it.
const { settings } = vi.hoisted(() => ({
  settings: { environment: "sandbox" as "sandbox" | "production" },
}))

vi.mock("@clerk/clerk-react", () => ({
  useAuth: () => ({ getToken: mockGetToken }),
}))

vi.mock("@/contexts/SettingsContext", () => ({
  useSettings: () => ({ environment: settings.environment }),
}))

vi.mock("@/lib/api", () => ({
  apiFetch: (...args: unknown[]) => mockApiFetch(...args),
}))

interface SuccessPayload {
  enrollment: { id: string; institution: { id: string; name: string } }
  accessToken: string
}
interface SetupConfig {
  applicationId: string
  environment?: "sandbox" | "development" | "production"
  onSuccess: (payload: SuccessPayload) => Promise<void>
}

const openSpy = vi.fn()
let capturedConfig: SetupConfig | undefined

function installTellerConnect() {
  ;(globalThis as unknown as { TellerConnect: unknown }).TellerConnect = {
    setup: (config: SetupConfig) => {
      capturedConfig = config
      return { open: openSpy }
    },
  }
}

describe("useTellerConnect", () => {
  beforeEach(() => {
    vi.resetModules()
    mockGetToken.mockReset().mockResolvedValue("tok")
    mockApiFetch.mockReset().mockResolvedValue({})
    openSpy.mockReset()
    capturedConfig = undefined
    settings.environment = "sandbox"
    installTellerConnect()
  })

  afterEach(() => {
    vi.unstubAllEnvs()
  })

  it("opens the widget and posts the enrollment on success", async () => {
    vi.stubEnv("VITE_TELLER_APPLICATION_ID", "app_test")
    const { useTellerConnect } = await import("@/hooks/useTellerConnect")
    const userOnSuccess = vi.fn()

    const { result } = renderHook(() => useTellerConnect(userOnSuccess))
    result.current.open()
    expect(openSpy).toHaveBeenCalled()

    await capturedConfig?.onSuccess({
      enrollment: { id: "enr_1", institution: { id: "inst_1", name: "Test Bank" } },
      accessToken: "tok_x",
    })

    await waitFor(() => expect(mockApiFetch).toHaveBeenCalled())
    const [path, token, init] = mockApiFetch.mock.calls[0] as [string, string, RequestInit]
    expect(path).toBe("/connections")
    expect(token).toBe("tok")
    expect(init.method).toBe("POST")
    expect(JSON.parse(init.body as string)).toMatchObject({
      enrollment_id: "enr_1",
      access_token: "tok_x",
      institution_id: "inst_1",
      institution_name: "Test Bank",
    })
    expect(userOnSuccess).toHaveBeenCalled()
  })

  it("connects the sandbox tier in Teller's sandbox environment", async () => {
    vi.stubEnv("VITE_TELLER_APPLICATION_ID", "app_test")
    settings.environment = "sandbox"
    const { useTellerConnect } = await import("@/hooks/useTellerConnect")
    renderHook(() => useTellerConnect()).result.current.open()
    expect(capturedConfig?.environment).toBe("sandbox")
  })

  it("maps the Live tier to Teller's development environment by default", async () => {
    vi.stubEnv("VITE_TELLER_APPLICATION_ID", "app_test")
    settings.environment = "production"
    const { useTellerConnect } = await import("@/hooks/useTellerConnect")
    renderHook(() => useTellerConnect()).result.current.open()
    expect(capturedConfig?.environment).toBe("development")
  })

  it("respects VITE_TELLER_LIVE_ENVIRONMENT to flip Live to production", async () => {
    vi.stubEnv("VITE_TELLER_APPLICATION_ID", "app_test")
    vi.stubEnv("VITE_TELLER_LIVE_ENVIRONMENT", "production")
    settings.environment = "production"
    const { useTellerConnect } = await import("@/hooks/useTellerConnect")
    renderHook(() => useTellerConnect()).result.current.open()
    expect(capturedConfig?.environment).toBe("production")
  })

  it("does nothing when the application id is missing", async () => {
    vi.stubEnv("VITE_TELLER_APPLICATION_ID", "")
    const errSpy = vi.spyOn(console, "error").mockImplementation(() => {})
    const { useTellerConnect } = await import("@/hooks/useTellerConnect")

    const { result } = renderHook(() => useTellerConnect())
    result.current.open()

    expect(openSpy).not.toHaveBeenCalled()
    expect(errSpy).toHaveBeenCalled()
    errSpy.mockRestore()
  })
})
