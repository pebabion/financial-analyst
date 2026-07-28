import { PanelLeft } from "lucide-react"
import { useMemo, useState } from "react"
import { Link, useSearchParams } from "react-router-dom"
import { AccountRail } from "@/components/accounts/AccountRail"
import { ErrorState } from "@/components/ErrorState"
import { TransactionList } from "@/components/TransactionList"
import { UpgradePrompt } from "@/components/UpgradePrompt"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet"
import { Skeleton } from "@/components/ui/skeleton"
import { useApi } from "@/hooks/useApi"
import { useEntitlements } from "@/hooks/useEntitlements"
import { usePageTitle } from "@/hooks/usePageTitle"
import { formatCurrency, formatDateTime } from "@/lib/formatters"
import type { Account, Balance, Transaction } from "@/types/banking"

function plural(n: number, word: string): string {
  return `${n} ${word}${n === 1 ? "" : "s"}`
}

export function AccountsPage() {
  const { isPro, isLoaded: entitlementsLoaded } = useEntitlements()
  // The open account lives in the URL (?account=<id>), like the chat module's
  // ?thread=, so a refresh or a shared link reopens the same account.
  const [searchParams, setSearchParams] = useSearchParams()
  const [railOpen, setRailOpen] = useState(false)

  const {
    data: accounts,
    loading: accountsLoading,
    error: accountsError,
    refetch: refetchAccounts,
  } = useApi<Account[]>("/banking/accounts")

  const { data: balanceList } = useApi<Balance[]>("/banking/balances")

  const balances = useMemo(() => {
    const map: Record<string, Balance> = {}
    for (const b of balanceList ?? []) map[b.account_id] = b
    return map
  }, [balanceList])

  // Derived, not stored: an unknown or stale ?account= falls back to the first
  // account, so the pane is never empty and there is no selection to sync.
  const requestedId = searchParams.get("account")
  const selectedAccount =
    accounts?.find((a) => a.id === requestedId) ?? (accounts?.length ? accounts[0] : null)
  const selectedAccountId = selectedAccount?.id ?? null
  const selectedBalance = selectedAccountId ? balances[selectedAccountId] : undefined

  const { data: transactions, loading: txnLoading } = useApi<Transaction[]>(
    selectedAccountId ? `/banking/accounts/${selectedAccountId}/transactions` : null,
  )

  // Tab title tracks the open account, so multiple tabs are tellable apart.
  usePageTitle(selectedAccount ? selectedAccount.name : "Accounts")

  // Honest split: cash you hold vs. what you owe on cards. Only sum what we have.
  const totals = useMemo(() => {
    let cash = 0
    let cashCount = 0
    let cards = 0
    let cardCount = 0
    for (const account of accounts ?? []) {
      const bal = balances[account.id]
      if (account.type === "credit") {
        cardCount++
        if (bal?.ledger != null) cards += Number(bal.ledger)
      } else {
        cashCount++
        const v = bal?.available ?? bal?.ledger
        if (v != null) cash += Number(v)
      }
    }
    return { cash, cashCount, cards, cardCount }
  }, [accounts, balances])

  const railProps = {
    accounts: accounts ?? [],
    balances,
    activeId: selectedAccountId,
    loading: accountsLoading,
    onSelect: (id: string) => setSearchParams({ account: id }),
  }

  const content = accountsError ? (
    <ErrorState title="Couldn't load accounts" message={accountsError} onRetry={refetchAccounts} />
  ) : accountsLoading ? (
    <div className="flex flex-col gap-6">
      <div className="grid gap-3 sm:grid-cols-2">
        {["s1", "s2"].map((s) => (
          <div key={s} className="rounded-xl border bg-card p-4 shadow-card">
            <Skeleton className="h-3 w-16" />
            <Skeleton className="mt-2 h-7 w-28" />
          </div>
        ))}
      </div>
      <div className="flex flex-col gap-3 rounded-xl border bg-card p-4 shadow-card">
        {["r1", "r2", "r3", "r4"].map((r) => (
          <div key={r} className="flex items-center gap-4">
            <Skeleton className="h-4 w-20" />
            <Skeleton className="h-4 flex-1" />
            <Skeleton className="h-4 w-16" />
          </div>
        ))}
      </div>
    </div>
  ) : !accounts || accounts.length === 0 ? (
    <div className="flex flex-col items-center gap-4 rounded-xl border border-dashed py-14 text-center">
      <p className="max-w-sm type-body text-muted-foreground">
        No accounts yet. Connect a bank to start tracking balances and transactions.
      </p>
      <Button nativeButton={false} render={<Link to="/settings/connections" />}>
        Connect a bank
      </Button>
    </div>
  ) : (
    <div className="enter-fade flex flex-col gap-6">
      {/* Free accounts keep their data but stop syncing, so the numbers below
          are a snapshot. Saying so is the honest thing to do with financial
          figures — and it is the most convincing upgrade prompt we have. */}
      {entitlementsLoaded && !isPro && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card p-4 shadow-card">
          <p className="type-body text-muted-foreground">
            These balances stopped updating when your Pro access ended. Upgrade to resume syncing.
          </p>
          <UpgradePrompt compact title="" description="" />
        </div>
      )}

      {(totals.cashCount > 0 || totals.cardCount > 0) && (
        <div className="grid gap-3 sm:grid-cols-2">
          {totals.cashCount > 0 && (
            <div className="rounded-xl border bg-card p-4 shadow-card">
              <div className="type-caption">Cash</div>
              <div className="mt-1 type-title numeric">{formatCurrency(totals.cash)}</div>
              <div className="mt-0.5 type-caption">{plural(totals.cashCount, "account")}</div>
            </div>
          )}
          {totals.cardCount > 0 && (
            <div className="rounded-xl border bg-card p-4 shadow-card">
              <div className="type-caption">Card balances</div>
              <div className="mt-1 type-title numeric">{formatCurrency(totals.cards)}</div>
              <div className="mt-0.5 type-caption">{plural(totals.cardCount, "card")}</div>
            </div>
          )}
        </div>
      )}

      {selectedAccount && (
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
            <h1 className="type-heading">
              {selectedAccount.name}
              <span className="text-muted-foreground"> ···· {selectedAccount.last_four}</span>
            </h1>
            {selectedBalance && (
              <div className="flex flex-wrap justify-end gap-x-4 gap-y-1 type-caption">
                <span>Updated {formatDateTime(selectedBalance.updated_at)}</span>
                {selectedBalance.available != null && (
                  <span>
                    Available{" "}
                    <span className="numeric text-foreground">
                      {formatCurrency(selectedBalance.available)}
                    </span>
                  </span>
                )}
                {selectedBalance.ledger != null && (
                  <span>
                    Ledger{" "}
                    <span className="numeric text-foreground">
                      {formatCurrency(selectedBalance.ledger)}
                    </span>
                  </span>
                )}
              </div>
            )}
          </div>
          <TransactionList transactions={transactions} loading={txnLoading} />
        </div>
      )}
    </div>
  )

  return (
    <div className="flex h-full w-full gap-6">
      <AccountRail {...railProps} />

      {/* Mobile: the rail is hidden <md, so the account list lives in a drawer. */}
      <div
        data-slot="mobile-accounts-toolbar"
        className="absolute top-4 left-2 z-10 flex items-center gap-2 md:hidden"
      >
        <Sheet open={railOpen} onOpenChange={setRailOpen}>
          <SheetTrigger
            render={
              <Button
                variant="ghost"
                size="icon"
                aria-label="Account list"
                className="text-muted-foreground"
              >
                <PanelLeft className="size-5" />
              </Button>
            }
          />
          <SheetContent side="left" className="w-80 max-w-[85vw] gap-0">
            <SheetTitle className="sr-only">Accounts</SheetTitle>
            <AccountRail
              {...railProps}
              variant="sheet"
              onSelect={(id) => {
                setSearchParams({ account: id })
                setRailOpen(false)
              }}
            />
          </SheetContent>
        </Sheet>
      </div>

      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex-1 overflow-y-auto pt-6 pb-10 max-md:pt-16">
          <div className="mx-auto w-full max-w-3xl">{content}</div>
        </div>
      </div>
    </div>
  )
}
