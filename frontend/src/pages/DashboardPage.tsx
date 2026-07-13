import { useState } from "react"
import { AccountList } from "@/components/AccountList"
import { BalanceCard } from "@/components/BalanceCard"
import { SectionHeading } from "@/components/SectionHeading"
import { TransactionList } from "@/components/TransactionList"
import { Skeleton } from "@/components/ui/skeleton"
import { useApi } from "@/hooks/useApi"
import type { Account, Balance, Transaction } from "@/types/teller"

export function DashboardPage() {
  const [selectedAccountId, setSelectedAccountId] = useState<string | null>(null)

  const {
    data: accounts,
    loading: accountsLoading,
    error: accountsError,
  } = useApi<Account[]>("/teller/accounts")

  const { data: balance, loading: balanceLoading } = useApi<Balance>(
    selectedAccountId ? `/teller/accounts/${selectedAccountId}/balances` : null,
  )

  const { data: transactions, loading: txnLoading } = useApi<Transaction[]>(
    selectedAccountId ? `/teller/accounts/${selectedAccountId}/transactions` : null,
  )

  return (
    <div className="flex flex-col gap-6">
      <SectionHeading
        title="Accounts"
        description="Balances and transactions across your linked banks."
      />
      <div className="flex min-h-[420px] flex-col gap-6 md:flex-row">
        {/* Left column — accounts */}
        <div className="md:w-72 md:shrink-0">
          {accountsLoading && (
            <div className="flex flex-col gap-1">
              {["a1", "a2", "a3", "a4"].map((a) => (
                <div key={a} className="rounded-lg border border-transparent px-3 py-2.5">
                  <Skeleton className="h-4 w-32" />
                  <Skeleton className="mt-1.5 h-3 w-20" />
                </div>
              ))}
            </div>
          )}
          {accountsError && <div className="text-destructive">Error: {accountsError}</div>}
          {accounts && (
            <AccountList
              accounts={accounts}
              selectedId={selectedAccountId}
              onSelect={setSelectedAccountId}
            />
          )}
        </div>

        {/* Right column — balance + transactions */}
        <div className="flex-1 space-y-6">
          {!selectedAccountId && (
            <div className="flex h-full items-center justify-center text-muted-foreground">
              Select an account to view details
            </div>
          )}
          {selectedAccountId && (
            <>
              <BalanceCard balance={balance} loading={balanceLoading} />
              <TransactionList transactions={transactions} loading={txnLoading} />
            </>
          )}
        </div>
      </div>
    </div>
  )
}
