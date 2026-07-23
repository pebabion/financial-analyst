import { InstitutionLogo } from "@/components/InstitutionLogo"
import { formatCurrency } from "@/lib/formatters"
import { cn } from "@/lib/utils"
import type { Account, Balance } from "@/types/banking"

/** Turn a raw Teller subtype like "credit_card" into "Credit card". */
function formatAccountType(account: Account): string {
  const raw = (account.subtype || account.type || "").replace(/_/g, " ").trim()
  return raw ? raw.charAt(0).toUpperCase() + raw.slice(1) : ""
}

/**
 * The single figure a person cares about for an account: what's owed on a credit
 * card (its ledger), otherwise available cash (falling back to the ledger).
 */
function primaryBalance(account: Account, balance?: Balance): string | null {
  if (!balance) return null
  const raw = account.type === "credit" ? balance.ledger : (balance.available ?? balance.ledger)
  return raw == null ? null : formatCurrency(raw)
}

interface AccountListProps {
  accounts: Account[]
  selectedId: string | null
  onSelect: (id: string) => void
  balances?: Record<string, Balance>
}

export function AccountList({ accounts, selectedId, onSelect, balances }: AccountListProps) {
  // Group by institution, preserving the order accounts arrive in.
  const groups: { name: string; accounts: Account[] }[] = []
  for (const account of accounts) {
    const name = account.institution.name
    const group = groups.find((g) => g.name === name)
    if (group) group.accounts.push(account)
    else groups.push({ name, accounts: [account] })
  }

  return (
    <div className="flex flex-col gap-5">
      {groups.map((group) => (
        <div key={group.name} className="flex flex-col gap-2">
          <div className="flex items-center gap-2 px-1">
            <InstitutionLogo name={group.name} className="size-6 rounded-md" />
            <span className="type-caption font-semibold uppercase tracking-wider">
              {group.name}
            </span>
          </div>

          <div className="overflow-hidden rounded-xl border bg-card shadow-card">
            {group.accounts.map((account, i) => {
              const selected = selectedId === account.id
              const type = formatAccountType(account)
              const balance = primaryBalance(account, balances?.[account.id])
              return (
                <button
                  key={account.id}
                  type="button"
                  onClick={() => onSelect(account.id)}
                  aria-current={selected}
                  className={cn(
                    "flex w-full items-center gap-3 px-4 py-3 text-left outline-none transition-colors motion-fast focus-visible:relative focus-visible:z-10 focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset",
                    i > 0 && "border-t",
                    selected ? "bg-primary/5" : "hover:bg-muted",
                  )}
                >
                  <span
                    className={cn(
                      "h-8 w-0.5 shrink-0 rounded-full transition-colors motion-fast",
                      selected ? "bg-primary" : "bg-transparent",
                    )}
                  />
                  <div className="min-w-0 flex-1">
                    <span className="block truncate type-label">
                      {account.name}
                      <span className="text-muted-foreground"> ···· {account.last_four}</span>
                    </span>
                    {type && <span className="mt-0.5 block type-caption">{type}</span>}
                  </div>
                  {balance && <span className="numeric shrink-0 type-label">{balance}</span>}
                </button>
              )
            })}
          </div>
        </div>
      ))}
    </div>
  )
}
