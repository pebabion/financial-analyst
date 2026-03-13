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
        <button
          key={account.id}
          onClick={() => onSelect(account.id)}
          className={`w-full rounded-lg border p-4 text-left transition-colors ${
            selectedId === account.id
              ? "border-primary bg-primary/5"
              : "border-border hover:border-primary/50"
          }`}
        >
          <div className="text-sm text-muted-foreground">{account.institution.name}</div>
          <div className="font-medium">
            {account.name} &middot;&middot;&middot;&middot; {account.last_four}
          </div>
          <div className="text-sm text-muted-foreground capitalize">
            {account.type} &mdash; {account.subtype}
          </div>
        </button>
      ))}
    </div>
  )
}
