import { useMemo } from "react"
import { Link, useSearchParams } from "react-router-dom"
import { AccountList, formatAccountType } from "@/components/accounts/AccountList"
import { ErrorState } from "@/components/ErrorState"
import { InstitutionLogo } from "@/components/InstitutionLogo"
import { Page, PageHeader, PageScroll } from "@/components/Page"
import { RailSection } from "@/components/shell/rail-slot"
import { TransactionList } from "@/components/TransactionList"
import { UpgradePrompt } from "@/components/UpgradePrompt"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { StatCard } from "@/components/ui/stat-card"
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

  // Honest split: cash you hold vs. what you owe on cards. Only sum what we
  // have. `owed` is kept positive — it's a magnitude, and a minus sign in front
  // of a debt reads as a double negative.
  const totals = useMemo(() => {
    let cash = 0
    let cashCount = 0
    let owed = 0
    let cardCount = 0
    for (const account of accounts ?? []) {
      const bal = balances[account.id]
      if (account.type === "credit") {
        cardCount++
        if (bal?.ledger != null) owed += Math.abs(Number(bal.ledger))
      } else {
        cashCount++
        const v = bal?.available ?? bal?.ledger
        if (v != null) cash += Number(v)
      }
    }
    return { cash, cashCount, owed, cardCount, net: cash - owed }
  }, [accounts, balances])

  const rail = (
    <RailSection>
      <AccountList
        accounts={accounts ?? []}
        balances={balances}
        activeId={selectedAccountId}
        loading={accountsLoading}
        onSelect={(id) => setSearchParams({ account: id })}
      />
    </RailSection>
  )

  if (accountsError) {
    return (
      <Page>
        {rail}
        <PageHeader title="Accounts" />
        <PageScroll>
          <ErrorState
            title="Couldn't load accounts"
            message={accountsError}
            onRetry={refetchAccounts}
          />
        </PageScroll>
      </Page>
    )
  }

  if (accountsLoading) {
    return (
      <Page>
        {rail}
        <PageHeader title="Accounts" />
        <PageScroll>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {["s1", "s2", "s3"].map((s) => (
              <div key={s} className="rounded-xl border bg-card p-5 shadow-card">
                <Skeleton className="h-3 w-16" />
                <Skeleton className="mt-3 h-9 w-32" />
              </div>
            ))}
          </div>
          <div className="mt-8 flex flex-col gap-3 rounded-xl border bg-card p-4 shadow-card">
            {["r1", "r2", "r3", "r4"].map((r) => (
              <div key={r} className="flex items-center gap-4">
                <Skeleton className="h-4 w-20" />
                <Skeleton className="h-4 flex-1" />
                <Skeleton className="h-4 w-16" />
              </div>
            ))}
          </div>
        </PageScroll>
      </Page>
    )
  }

  if (!accounts || accounts.length === 0) {
    return (
      <Page>
        {rail}
        <PageHeader title="Accounts" />
        <PageScroll width="prose">
          <div className="flex flex-col items-center gap-4 rounded-xl border border-dashed py-16 text-center">
            <p className="max-w-sm type-body-lg text-muted-foreground">
              No accounts yet. Connect a bank to start tracking balances and transactions.
            </p>
            <Button nativeButton={false} render={<Link to="/settings/connections" />}>
              Connect a bank
            </Button>
          </div>
        </PageScroll>
      </Page>
    )
  }

  return (
    <Page>
      {rail}

      <PageHeader
        icon={
          selectedAccount ? (
            <InstitutionLogo name={selectedAccount.institution.name} className="size-10" />
          ) : undefined
        }
        title={selectedAccount?.name ?? "Accounts"}
        description={
          selectedAccount
            ? [
                selectedAccount.institution.name,
                formatAccountType(selectedAccount),
                `···· ${selectedAccount.last_four}`,
              ]
                .filter(Boolean)
                .join(" · ")
            : undefined
        }
        meta={
          selectedBalance && (
            <dl className="flex flex-wrap gap-x-8 gap-y-1">
              {selectedBalance.available != null && (
                <div>
                  <dt className="type-eyebrow">Available</dt>
                  <dd className="numeric type-heading">
                    {formatCurrency(selectedBalance.available)}
                  </dd>
                </div>
              )}
              {selectedBalance.ledger != null && (
                <div>
                  <dt className="type-eyebrow">Ledger</dt>
                  <dd className="numeric type-heading">{formatCurrency(selectedBalance.ledger)}</dd>
                </div>
              )}
            </dl>
          )
        }
      />

      <PageScroll>
        <div className="enter-fade flex flex-col gap-8">
          {/* Free accounts keep their data but stop syncing, so the numbers below
              are a snapshot. Saying so is the honest thing to do with financial
              figures — and it is the most convincing upgrade prompt we have. */}
          {entitlementsLoaded && !isPro && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-4 shadow-card">
              <p className="type-body text-muted-foreground">
                These balances stopped updating when your Pro access ended. Upgrade to resume
                syncing.
              </p>
              <UpgradePrompt compact title="" description="" />
            </div>
          )}

          {(totals.cashCount > 0 || totals.cardCount > 0) && (
            <section>
              <h2 className="type-eyebrow">All accounts</h2>
              <div className="mt-3 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {totals.cashCount > 0 && (
                  <StatCard
                    label="Cash"
                    value={formatCurrency(totals.cash)}
                    hint={plural(totals.cashCount, "account")}
                  />
                )}
                {totals.cardCount > 0 && (
                  <StatCard
                    label="Owed on cards"
                    value={formatCurrency(totals.owed)}
                    hint={plural(totals.cardCount, "card")}
                  />
                )}
                {totals.cashCount > 0 && totals.cardCount > 0 && (
                  <StatCard
                    label="Net"
                    value={formatCurrency(totals.net)}
                    hint="Cash minus card balances"
                    tone={totals.net < 0 ? "negative" : "default"}
                  />
                )}
              </div>
            </section>
          )}

          {selectedAccount && (
            <section className="flex flex-col gap-3">
              <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
                <h2 className="type-eyebrow">Transactions</h2>
                {selectedBalance && (
                  <span className="type-caption">
                    Balance updated {formatDateTime(selectedBalance.updated_at)}
                  </span>
                )}
              </div>
              <TransactionList transactions={transactions} loading={txnLoading} />
            </section>
          )}
        </div>
      </PageScroll>
    </Page>
  )
}
