import { Wallet } from "lucide-react"
import { useMemo } from "react"
import { Link, useSearchParams } from "react-router-dom"
import { AccountList, formatAccountType } from "@/components/accounts/AccountList"
import { EmptyState } from "@/components/EmptyState"
import { ErrorState } from "@/components/ErrorState"
import { InstitutionLogo } from "@/components/InstitutionLogo"
import { Page, PageHeader, PageScroll } from "@/components/Page"
import { RailSection } from "@/components/shell/rail-slot"
import { TransactionList } from "@/components/TransactionList"
import { UpgradePrompt } from "@/components/UpgradePrompt"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { useApi } from "@/hooks/useApi"
import { useEntitlements } from "@/hooks/useEntitlements"
import { usePageTitle } from "@/hooks/usePageTitle"
import { formatCurrency, formatRelativeTime } from "@/lib/formatters"
import { cn } from "@/lib/utils"
import type { Account, Balance, Transaction } from "@/types/banking"

interface Figure {
  label: string
  value: string
}

/**
 * The balances worth showing for one account, in the words a person uses.
 *
 * The lead figure is the one the account is *about*: what you can spend from a
 * bank account, what you owe on a card, what an investment is worth. "Ledger" is
 * the bank's word; on screen it is the current balance. A card's debt is shown
 * as a magnitude under a label that already says "owed".
 */
function accountFigures(account: Account, balance?: Balance): Figure[] {
  if (!balance) return []
  const money = (v: string | null) => (v == null ? null : formatCurrency(v))
  const owed = balance.ledger == null ? null : formatCurrency(Math.abs(Number(balance.ledger)))
  const pairs: [string, string | null][] =
    account.type === "credit"
      ? [
          ["Balance owed", owed],
          ["Available credit", money(balance.available)],
        ]
      : account.type === "investment"
        ? [["Value", money(balance.ledger ?? balance.available)]]
        : [
            ["Available", money(balance.available)],
            ["Current balance", money(balance.ledger)],
          ]
  return pairs.flatMap(([label, value]) => (value == null ? [] : [{ label, value }]))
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

  const figures = selectedAccount ? accountFigures(selectedAccount, selectedBalance) : []

  // Tab title tracks the open account, so multiple tabs are tellable apart.
  usePageTitle(selectedAccount ? selectedAccount.name : "Accounts")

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
          <Skeleton className="h-3 w-20" />
          <Skeleton className="mt-3 h-10 w-56" />
          <div className="mt-10 flex flex-col gap-4 rounded-xl border bg-card p-4 shadow-card">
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
        <PageScroll width="prose" className="flex min-h-full items-center justify-center">
          <EmptyState
            icon={Wallet}
            title="No accounts yet"
            description="Connect a bank and its balances and transactions show up here."
            action={
              <Button nativeButton={false} render={<Link to="/settings/connections" />}>
                Connect a bank
              </Button>
            }
          />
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

          {/* The account's own figures lead its page. The first is the one the
              account is about; the rest qualify it. */}
          {figures.length > 0 && (
            <dl className="flex flex-wrap items-end gap-x-12 gap-y-4">
              {figures.map((figure, i) => (
                <div key={figure.label}>
                  <dt className="type-eyebrow">{figure.label}</dt>
                  <dd
                    className={cn(
                      "numeric",
                      i === 0
                        ? "mt-1 type-display"
                        : "mt-1 pb-1 type-heading text-muted-foreground",
                    )}
                  >
                    {figure.value}
                  </dd>
                </div>
              ))}
            </dl>
          )}

          {selectedAccount && (
            <section className="flex flex-col gap-3">
              <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
                <h2 className="type-eyebrow">Transactions</h2>
                {selectedBalance && (
                  <span className="type-caption" title={selectedBalance.updated_at}>
                    Updated {formatRelativeTime(selectedBalance.updated_at)}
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
