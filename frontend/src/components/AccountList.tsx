import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import type { Account } from "@/types/teller"

interface AccountListProps {
  accounts: Account[]
  selectedId: string | null
  onSelect: (id: string) => void
}

export function AccountList({ accounts, selectedId, onSelect }: AccountListProps) {
  return (
    <div className="space-y-3">
      <h2 className="text-lg font-semibold">Accounts</h2>
      {accounts.map((account) => (
        <Card
          key={account.id}
          className={`cursor-pointer transition-colors ${
            selectedId === account.id
              ? "border-primary bg-primary/5"
              : "hover:border-primary/50"
          }`}
          onClick={() => onSelect(account.id)}
        >
          <CardContent className="p-4">
            <div className="text-sm text-muted-foreground">{account.institution.name}</div>
            <div className="font-medium">
              {account.name} &middot;&middot;&middot;&middot; {account.last_four}
            </div>
            <div className="text-sm text-muted-foreground capitalize">
              {account.type} &mdash; {account.subtype}
            </div>
          </CardContent>
        </Card>
      ))}
    </div>
  )
}
