import { Plus } from "lucide-react"
import { Fragment } from "react"
import { Link } from "react-router-dom"
import { RailGroup } from "@/components/shell/RailGroup"
import { SidebarGroupAction, SidebarMenuSkeleton } from "@/components/ui/sidebar"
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

interface AccountListProps {
  accounts: Account[]
  balances?: Record<string, Balance>
  activeId: string | null
  loading?: boolean
  onSelect: (id: string) => void
}

/**
 * The accounts module's rail section: institutions, then their accounts with
 * the one figure each is about.
 *
 * Two deliberate choices. The account's identifier (type + last four) gets its
 * own line rather than being appended to the name — appending it meant a long
 * name truncated away the only thing distinguishing two accounts at the same
 * bank. And the institution is a text group header, not a logo tile: the marks
 * are monochrome single-path glyphs, and at rail size they mask down to an
 * unreadable solid block. Logos belong where there's room for them
 * (Connections, and the account header).
 */
export function AccountList({ accounts, balances, activeId, loading, onSelect }: AccountListProps) {
  return (
    <RailGroup
      label="Accounts"
      testId="account-list"
      action={
        <SidebarGroupAction
          className="static"
          render={<Link to="/settings/connections" />}
          aria-label="Connect a bank"
          title="Connect a bank"
        >
          <Plus />
        </SidebarGroupAction>
      }
    >
      {loading && (
        <div data-testid="account-list-loading">
          <SidebarMenuSkeleton />
          <SidebarMenuSkeleton />
          <SidebarMenuSkeleton />
        </div>
      )}

      {!loading && accounts.length === 0 && (
        <p className="px-2 py-1 type-caption">Your linked accounts will appear here.</p>
      )}

      {!loading &&
        groupAccounts(accounts).map((group) => (
          <Fragment key={group.name}>
            <h3 className="truncate px-2 pt-3 pb-1 type-caption first-of-type:pt-1">
              {group.name}
            </h3>
            <ul className="flex w-full min-w-0 flex-col gap-0.5">
              {group.accounts.map((account) => {
                const active = account.id === activeId
                const type = formatAccountType(account)
                const balance = primaryBalance(account, balances?.[account.id])
                return (
                  <li key={account.id}>
                    <button
                      type="button"
                      aria-current={active ? "true" : undefined}
                      onClick={() => onSelect(account.id)}
                      className={cn(
                        "flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left outline-none transition-colors motion-fast focus-visible:ring-2 focus-visible:ring-sidebar-ring",
                        active
                          ? "bg-sidebar-accent text-sidebar-accent-foreground"
                          : "hover:bg-sidebar-accent/50",
                      )}
                    >
                      <span className="min-w-0 flex-1">
                        <span
                          className={cn("block truncate type-body", active && "font-medium")}
                          title={account.name}
                        >
                          {account.name}
                        </span>
                        <span className="block truncate type-caption">
                          {type ? `${type} ···· ${account.last_four}` : `···· ${account.last_four}`}
                        </span>
                      </span>
                      {balance && <span className="numeric shrink-0 type-body">{balance}</span>}
                    </button>
                  </li>
                )
              })}
            </ul>
          </Fragment>
        ))}
    </RailGroup>
  )
}
