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
}

export interface Transaction {
  id: string
  account_id: string
  date: string
  description: string
  amount: string
  status: string
  type: string
  category: string
  details: {
    processing_status: string
    category: string
    counterparty?: { name: string; type: string }
  }
}
