import { Plus } from "lucide-react"
import { Fragment } from "react"
import { Link } from "react-router-dom"
import { InstitutionLogo } from "@/components/InstitutionLogo"
import { RailFooter } from "@/components/RailFooter"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { formatCurrency } from "@/lib/formatters"
import { cn } from "@/lib/utils"
import type { Account, Balance } from "@/types/banking"

export interface AccountGroup {
  name: string
  accounts: Account[]
}

/** Accounts bucketed by institution, in arrival order. Exported for tests. */
export function groupAccounts(accounts: Account[]): AccountGroup[] {
  const groups: AccountGroup[] = []
  for (const account of accounts) {
    const name = account.institution.name
    const group = groups.find((g) => g.name === name)
    if (group) group.accounts.push(account)
    else groups.push({ name, accounts: [account] })
  }
  return groups
}

/** Turn a raw subtype like "credit_card" into "Credit card". */
export function formatAccountType(account: Account): string {
  const raw = (account.subtype || account.type || "").replace(/_/g, " ").trim()
  return raw ? raw.charAt(0).toUpperCase() + raw.slice(1) : ""
}

/**
 * The single figure a person cares about for an account: what's owed on a credit
 * card (its ledger), otherwise available cash (falling back to the ledger).
 */
export function primaryBalance(account: Account, balance?: Balance): string | null {
  if (!balance) return null
  const raw = account.type === "credit" ? balance.ledger : (balance.available ?? balance.ledger)
  return raw == null ? null : formatCurrency(raw)
}

interface AccountRailProps {
  accounts: Account[]
  balances?: Record<string, Balance>
  activeId: string | null
  loading?: boolean
  /** "rail": persistent desktop column (hidden <md). "sheet": fills the
   * mobile drawer. Same content in both — no forked lists. */
  variant?: "rail" | "sheet"
  onSelect: (id: string) => void
}

/**
 * Always-visible account navigation, the Accounts module's answer to the chat
 * thread rail: pick an account here, read its balance and transactions in the
 * pane beside it.
 */
export function AccountRail({
  accounts,
  balances,
  activeId,
  loading,
  variant = "rail",
  onSelect,
}: AccountRailProps) {
  return (
    <aside
      data-slot="account-rail"
      data-testid={variant === "rail" ? "account-rail" : "account-rail-sheet"}
      className={cn(
        "flex flex-col",
        variant === "rail"
          ? "hidden w-64 shrink-0 border-border/60 border-r py-5 pr-4 md:flex"
          : "h-full w-full px-3 py-5",
      )}
    >
      <div className="mb-4 flex items-center justify-between pl-2.5">
        <h2 className="type-label text-foreground">Accounts</h2>
        <Button
          nativeButton={false}
          render={<Link to="/settings/connections" />}
          variant="ghost"
          size="icon"
          aria-label="Connect a bank"
          title="Connect a bank"
          className="relative size-7 text-muted-foreground after:absolute after:-inset-2 hover:text-foreground"
        >
          <Plus className="size-4" />
        </Button>
      </div>

      {/* The list scrolls; the module switcher and account menu stay pinned. */}
      <div className="flex min-h-0 flex-1 flex-col gap-0.5 overflow-x-hidden overflow-y-auto [scrollbar-color:var(--border)_transparent] [scrollbar-width:thin]">
        {loading && (
          <div className="flex flex-col gap-2 pl-2.5" data-testid="account-rail-loading">
            <Skeleton className="h-4 w-full max-w-40" />
            <Skeleton className="h-4 w-full max-w-48" />
            <Skeleton className="h-4 w-full max-w-32" />
          </div>
        )}

        {!loading && accounts.length === 0 && (
          <p className="pl-2.5 type-caption">Your linked accounts will appear here.</p>
        )}

        {!loading &&
          groupAccounts(accounts).map((group) => (
            <Fragment key={group.name}>
              <div className="flex items-center gap-2 px-2.5 pt-4 pb-1.5 first-of-type:pt-0">
                <InstitutionLogo name={group.name} className="size-5 rounded-md" />
                <h3 className="min-w-0 truncate type-caption">{group.name}</h3>
              </div>
              {group.accounts.map((account) => {
                const active = account.id === activeId
                const type = formatAccountType(account)
                const balance = primaryBalance(account, balances?.[account.id])
                return (
                  <button
                    key={account.id}
                    type="button"
                    aria-current={active ? "true" : undefined}
                    onClick={() => onSelect(account.id)}
                    className={cn(
                      "flex items-center gap-2 rounded-lg py-2 pr-2 pl-2.5 text-left outline-none transition-colors motion-fast focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset max-md:py-2.5",
                      active ? "bg-muted" : "hover:bg-muted/60",
                    )}
                  >
                    <span className="min-w-0 flex-1">
                      <span
                        className={cn(
                          "block truncate type-body",
                          active ? "font-medium text-foreground" : "text-muted-foreground",
                        )}
                      >
                        {account.name}
                        <span className="text-muted-foreground"> ···· {account.last_four}</span>
                      </span>
                      {type && <span className="mt-0.5 block type-caption">{type}</span>}
                    </span>
                    {balance && (
                      <span className="numeric shrink-0 type-caption text-foreground">
                        {balance}
                      </span>
                    )}
                  </button>
                )
              })}
            </Fragment>
          ))}
      </div>

      <RailFooter />
    </aside>
  )
}
