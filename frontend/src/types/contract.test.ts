/**
 * Drift-lock between the frontend types and the backend's real wire format.
 *
 * The fixtures in __fixtures__/backend/ are serialized exactly as FastAPI
 * serializes the pydantic response schemas (Decimals as strings, snake_case
 * keys) — they ARE the wire. `satisfies` fails to compile if a TS type
 * requires anything the wire doesn't send, so `pnpm tsc --noEmit` (and this
 * suite) breaks when the schemas drift apart.
 *
 * Note: JSON imports widen literals (e.g. "sandbox" → string), so union
 * fields like Settings.environment are locked at runtime instead.
 */
import { describe, expect, it } from "vitest"
import type { TellerEnvironment } from "@/contexts/SettingsContext"
import accountJson from "./__fixtures__/backend/account.json"
import accountsListJson from "./__fixtures__/backend/accounts-list.json"
import balanceJson from "./__fixtures__/backend/balance.json"
import balanceNullsJson from "./__fixtures__/backend/balance-nulls.json"
import enrollmentJson from "./__fixtures__/backend/enrollment.json"
import enrollmentNaiveJson from "./__fixtures__/backend/enrollment-naive-datetime.json"
import settingsProductionJson from "./__fixtures__/backend/settings-production.json"
import settingsSandboxJson from "./__fixtures__/backend/settings-sandbox.json"
import transactionJson from "./__fixtures__/backend/transaction.json"
import transactionNullsJson from "./__fixtures__/backend/transaction-nulls.json"
import type { Account, Balance, Enrollment, Transaction } from "./banking"

describe("backend wire contract", () => {
  it("Account matches the wire", () => {
    const account = accountJson satisfies Account
    expect(account.id).toBe("acc_test123")

    const accounts = accountsListJson satisfies Account[]
    expect(accounts).toHaveLength(1)
  })

  it("Balance matches the wire — amounts are strings, nullable", () => {
    const balance = balanceJson satisfies Balance
    // Decimals cross the wire as strings, never numbers.
    expect(typeof balance.available).toBe("string")
    expect(balance.available).toBe("1234.56")

    const empty = balanceNullsJson satisfies Balance
    expect(empty.available).toBeNull()
    expect(empty.ledger).toBeNull()
  })

  it("Transaction matches the wire — no `type`, nullable category/details", () => {
    const transaction = transactionJson satisfies Transaction
    expect(typeof transaction.amount).toBe("string")
    expect(transaction.details?.counterparty?.name).toBe("BLUE BOTTLE")
    // The backend dropped Transaction.type — the wire must not carry it.
    expect("type" in transaction).toBe(false)

    const sparse = transactionNullsJson satisfies Transaction
    expect(sparse.category).toBeNull()
    expect(sparse.details).toBeNull()
  })

  it("Enrollment matches the wire — datetimes are strings, tz-aware or naive", () => {
    const enrollment = enrollmentJson satisfies Enrollment
    expect(enrollment.disconnected_at).toBeNull()

    const naive = enrollmentNaiveJson satisfies Enrollment
    expect(naive.created_at).toBe("2026-07-18T10:30:00")
    expect(naive.disconnected_at).not.toBeNull()
  })

  it("Settings environment is one of the values SettingsContext models", () => {
    const environments: TellerEnvironment[] = ["sandbox", "production"]
    const sandbox = settingsSandboxJson satisfies { environment: string }
    const production = settingsProductionJson satisfies { environment: string }
    // JSON imports widen "sandbox" to string, so the union is locked at runtime.
    expect(environments).toContain(sandbox.environment)
    expect(environments).toContain(production.environment)
    expect(sandbox.environment).not.toBe(production.environment)
  })
})
