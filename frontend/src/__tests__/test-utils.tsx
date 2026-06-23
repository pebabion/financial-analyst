import { render } from "@testing-library/react"
import type { ReactElement } from "react"

/** Shared fixtures + helpers for component/hook tests. */

export interface TestAccount {
  id: string
  enrollment_id: string
  institution: { id: string; name: string }
  name: string
  type: string
  subtype: string
  currency: string
  last_four: string
  status: string
}

export function makeAccount(overrides: Partial<TestAccount> = {}): TestAccount {
  return {
    id: "acc_1",
    enrollment_id: "enr_1",
    institution: { id: "inst_1", name: "Test Bank" },
    name: "Checking",
    type: "depository",
    subtype: "checking",
    currency: "USD",
    last_four: "1234",
    status: "open",
    ...overrides,
  }
}

export function makeEnrollment(overrides: Record<string, unknown> = {}) {
  return {
    id: "enr_1",
    institution_name: "Test Bank",
    created_at: "2026-03-01T00:00:00Z",
    disconnected_at: null,
    ...overrides,
  }
}

/** Build a fetch Response-like object for `global.fetch` mocks. */
export function mockJsonResponse(
  data: unknown,
  { ok = true, status = 200 }: { ok?: boolean; status?: number } = {},
) {
  return {
    ok,
    status,
    json: () => Promise.resolve(data),
    text: () => Promise.resolve(typeof data === "string" ? data : JSON.stringify(data)),
  }
}

/** Thin wrapper around RTL render. Most suites mock providers at module scope,
 *  so this mainly exists as the single rendering entry point for consistency. */
export function renderWithProviders(ui: ReactElement) {
  return render(ui)
}
