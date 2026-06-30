import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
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
        <CardHeader>
          <CardTitle>Balances</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 gap-4">
            {["available", "ledger"].map((k) => (
              <div key={k} className="space-y-2">
                <Skeleton className="h-3 w-16" />
                <Skeleton className="h-7 w-28" />
              </div>
            ))}
          </div>
        </CardContent>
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
