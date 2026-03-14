import { useState } from "react"
import { AccountList } from "@/components/AccountList"
import { BalanceCard } from "@/components/BalanceCard"
import { TransactionList } from "@/components/TransactionList"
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
    <div className="flex flex-1 gap-6">
      {/* Left column — accounts */}
      <div className="w-80 shrink-0">
        {accountsLoading && <div className="text-muted-foreground">Loading accounts...</div>}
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
  )
}
