import { cn } from "@/lib/utils"
import type { Account } from "@/types/teller"

interface AccountListProps {
  accounts: Account[]
  selectedId: string | null
  onSelect: (id: string) => void
}

/** Turn a raw Teller subtype like "credit_card" into "Credit card". */
function formatAccountType(account: Account): string {
  const raw = (account.subtype || account.type || "").replace(/_/g, " ").trim()
  return raw ? raw.charAt(0).toUpperCase() + raw.slice(1) : ""
}

export function AccountList({ accounts, selectedId, onSelect }: AccountListProps) {
  return (
    <div className="flex flex-col gap-1">
      {accounts.map((account) => {
        const selected = selectedId === account.id
        return (
          <button
            key={account.id}
            type="button"
            onClick={() => onSelect(account.id)}
            aria-current={selected}
            className={cn(
              "w-full rounded-lg border px-3 py-2.5 text-left transition-colors motion-fast",
              selected ? "border-primary bg-primary/5" : "border-transparent hover:bg-muted",
            )}
          >
            <span className="block truncate type-label">
              {account.name}
              <span className="text-muted-foreground"> ···· {account.last_four}</span>
            </span>
            <span className="mt-0.5 block type-caption">
              {account.institution.name} · {formatAccountType(account)}
            </span>
          </button>
        )
      })}
    </div>
  )
}
