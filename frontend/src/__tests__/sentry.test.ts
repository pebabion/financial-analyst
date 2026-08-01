import * as Sentry from "@sentry/react"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { initSentry } from "@/lib/sentry"

vi.mock("@sentry/react", () => ({ init: vi.fn() }))

const env = (overrides: Record<string, unknown> = {}) =>
  ({ MODE: "production", ...overrides }) as unknown as ImportMetaEnv

describe("initSentry", () => {
  beforeEach(() => vi.mocked(Sentry.init).mockClear())

  it("stays off when no DSN is configured", () => {
    expect(initSentry(env())).toBe(false)
    expect(Sentry.init).not.toHaveBeenCalled()
  })

  it("initialises when a DSN is present", () => {
    expect(initSentry(env({ VITE_SENTRY_DSN: "https://public@o0.ingest.sentry.io/1" }))).toBe(true)
    expect(Sentry.init).toHaveBeenCalledOnce()
  })

  // The app renders real balances and account numbers, so the options that
  // keep data out of a third party are the ones worth locking.
  it("does not send personally identifying data", () => {
    initSentry(env({ VITE_SENTRY_DSN: "https://public@o0.ingest.sentry.io/1" }))
    expect(vi.mocked(Sentry.init).mock.calls[0][0]).toMatchObject({ sendDefaultPii: false })
  })

  it("enables no integrations, so Session Replay cannot record the DOM", () => {
    initSentry(env({ VITE_SENTRY_DSN: "https://public@o0.ingest.sentry.io/1" }))
    expect(vi.mocked(Sentry.init).mock.calls[0][0]?.integrations).toEqual([])
  })

  it("keeps performance tracing off", () => {
    initSentry(env({ VITE_SENTRY_DSN: "https://public@o0.ingest.sentry.io/1" }))
    expect(vi.mocked(Sentry.init).mock.calls[0][0]).toMatchObject({ tracesSampleRate: 0 })
  })
})
