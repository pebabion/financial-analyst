import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { StatCard } from "@/components/ui/stat-card"
import { formatCurrency } from "@/lib/formatters"
import type { Balance } from "@/types/teller"

interface BalanceCardProps {
  balance: Balance | null
  loading: boolean
}

export function BalanceCard({ balance, loading }: BalanceCardProps) {
  if (loading) {
    return (
      <Card>
        <CardContent className="py-6 text-muted-foreground">Loading balances...</CardContent>
      </Card>
    )
  }
  if (!balance) return null

  return (
    <Card>
      <CardHeader>
        <CardTitle>Balances</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="grid grid-cols-2 gap-4">
          <StatCard label="Available" value={formatCurrency(balance.available)} />
          <StatCard label="Ledger" value={formatCurrency(balance.ledger)} />
        </div>
      </CardContent>
    </Card>
  )
}
