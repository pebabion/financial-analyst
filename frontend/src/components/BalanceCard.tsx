import type { Balance } from "@/types/teller"

interface BalanceCardProps {
  balance: Balance | null
  loading: boolean
}

function formatCurrency(value: string) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(
    Number(value),
  )
}

export function BalanceCard({ balance, loading }: BalanceCardProps) {
  if (loading) {
    return <div className="rounded-lg border p-4 text-muted-foreground">Loading balances...</div>
  }
  if (!balance) return null

  return (
    <div className="rounded-lg border p-4">
      <h3 className="mb-3 text-lg font-semibold">Balances</h3>
      <div className="grid grid-cols-2 gap-4">
        <div>
          <div className="text-sm text-muted-foreground">Available</div>
          <div className="text-2xl font-bold">{formatCurrency(balance.available)}</div>
        </div>
        <div>
          <div className="text-sm text-muted-foreground">Ledger</div>
          <div className="text-2xl font-bold">{formatCurrency(balance.ledger)}</div>
        </div>
      </div>
    </div>
  )
}
