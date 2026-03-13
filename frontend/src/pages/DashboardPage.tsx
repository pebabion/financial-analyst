import { UserButton, useUser } from "@clerk/clerk-react"
import { useState } from "react"
import { Link } from "react-router-dom"
import { AccountList } from "@/components/AccountList"
import { BalanceCard } from "@/components/BalanceCard"
import { TransactionList } from "@/components/TransactionList"
import { buttonVariants } from "@/components/ui/button"
import { useApi } from "@/hooks/useApi"
import type { Account, Balance, Transaction } from "@/types/teller"

export function DashboardPage() {
  const { user } = useUser()
  const [selectedAccountId, setSelectedAccountId] = useState<string | null>(null)

  const { data: accounts, loading: accountsLoading, error: accountsError } =
    useApi<Account[]>("/teller/accounts")

  const { data: balance, loading: balanceLoading } = useApi<Balance>(
    selectedAccountId ? `/teller/accounts/${selectedAccountId}/balances` : null,
  )

  const { data: transactions, loading: txnLoading } = useApi<Transaction[]>(
    selectedAccountId ? `/teller/accounts/${selectedAccountId}/transactions` : null,
  )

  return (
    <div className="flex min-h-screen flex-col bg-background text-foreground">
      <header className="flex items-center justify-between border-b px-6 py-4">
        <div className="flex items-center gap-1">
          <Link to="/" className={buttonVariants({ variant: "ghost" })}>
            Home
          </Link>
          <Link to="/worker" className={buttonVariants({ variant: "ghost" })}>
            Worker
          </Link>
        </div>
        <div className="flex items-center gap-3">
          <span className="text-sm text-muted-foreground">
            {user?.firstName ?? "User"}
          </span>
          <UserButton />
        </div>
      </header>

      <main className="flex flex-1 gap-6 p-6">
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
      </main>
    </div>
  )
}
