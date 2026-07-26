import { useEffect, useMemo, useState } from "react"
import { Link } from "react-router-dom"
import { AccountList } from "@/components/AccountList"
import { ErrorState } from "@/components/ErrorState"
import { SectionHeading } from "@/components/SectionHeading"
import { TransactionList } from "@/components/TransactionList"
import { UpgradePrompt } from "@/components/UpgradePrompt"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { useApi } from "@/hooks/useApi"
import { useEntitlements } from "@/hooks/useEntitlements"
import { usePageTitle } from "@/hooks/usePageTitle"
import { formatCurrency, formatDateTime } from "@/lib/formatters"
import type { Account, Balance, Transaction } from "@/types/banking"

function plural(n: number, word: string): string {
  return `${n} ${word}${n === 1 ? "" : "s"}`
}

export function DashboardPage() {
  usePageTitle("Accounts")
  const [selectedAccountId, setSelectedAccountId] = useState<string | null>(null)
  const { isPro, isLoaded: entitlementsLoaded } = useEntitlements()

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

  // Open on the first account so the page never greets the user with an empty panel.
  useEffect(() => {
    if (!selectedAccountId && accounts && accounts.length > 0) {
      setSelectedAccountId(accounts[0].id)
    }
  }, [accounts, selectedAccountId])

  const { data: transactions, loading: txnLoading } = useApi<Transaction[]>(
    selectedAccountId ? `/banking/accounts/${selectedAccountId}/transactions` : null,
  )

  const selectedAccount = accounts?.find((a) => a.id === selectedAccountId) ?? null
  const selectedBalance = selectedAccountId ? balances[selectedAccountId] : undefined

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

  if (accountsError) {
    return (
      <div className="flex flex-col gap-6">
        <SectionHeading
          title="Accounts"
          description="Balances and transactions across your linked banks."
        />
        <ErrorState
          title="Couldn't load accounts"
          message={accountsError}
          onRetry={refetchAccounts}
        />
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <SectionHeading
        title="Accounts"
        description="Balances and transactions across your linked banks."
      />

      {/* Free accounts keep their data but stop syncing, so the numbers below
          are a snapshot. Saying so is the honest thing to do with financial
          figures — and it is the most convincing upgrade prompt we have. */}
      {entitlementsLoaded && !isPro && accounts && accounts.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card p-4 shadow-card">
          <p className="type-body text-muted-foreground">
            These balances stopped updating when your Pro access ended. Upgrade to resume syncing.
          </p>
          <UpgradePrompt compact title="" description="" />
        </div>
      )}

      {accountsLoading ? (
        <div className="flex flex-col gap-6">
          <div className="grid gap-3 sm:grid-cols-2">
            {["s1", "s2"].map((s) => (
              <div key={s} className="rounded-xl border bg-card p-4 shadow-card">
                <Skeleton className="h-3 w-16" />
                <Skeleton className="mt-2 h-7 w-28" />
              </div>
            ))}
          </div>
          <div className="overflow-hidden rounded-xl border bg-card shadow-card">
            {["a1", "a2", "a3"].map((a, i) => (
              <div
                key={a}
                className={i > 0 ? "flex gap-3 border-t px-4 py-3" : "flex gap-3 px-4 py-3"}
              >
                <div className="flex-1 space-y-1.5">
                  <Skeleton className="h-4 w-40" />
                  <Skeleton className="h-3 w-24" />
                </div>
                <Skeleton className="h-4 w-20" />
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

          <AccountList
            accounts={accounts}
            selectedId={selectedAccountId}
            onSelect={setSelectedAccountId}
            balances={balances}
          />

          {selectedAccount && (
            <div className="flex flex-col gap-4 border-t pt-6">
              <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
                <h3 className="type-heading">
                  {selectedAccount.name}
                  <span className="text-muted-foreground"> ···· {selectedAccount.last_four}</span>
                </h3>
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
      )}
    </div>
  )
}
