// TypeScript mirrors of the backend's response schemas (backend/app/schemas/banking.py).
// The wire shapes are locked against real FastAPI serializations in contract.test.ts —
// Decimals arrive as strings, keys are snake_case. Change these together with the
// backend schemas and regenerate the fixtures.

export interface Account {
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

export interface Balance {
  account_id: string
  available: string | null
  ledger: string | null
  updated_at: string
}

export interface Transaction {
  id: string
  account_id: string
  date: string
  description: string
  amount: string
  status: string
  category: string | null
  // Backend sends a free-form dict (or null); these are the keys the app reads.
  details: {
    category?: string | null
    counterparty?: { name: string; type: string } | null
  } | null
}

export interface Enrollment {
  id: string
  institution_name: string
  created_at: string
  disconnected_at: string | null
  state: "active" | "needs_attention" | "disconnected"
  recovery_action: "relink" | "reconnect" | null
}
