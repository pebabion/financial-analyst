import type { Transaction } from "@/types/teller"

interface TransactionListProps {
  transactions: Transaction[] | null
  loading: boolean
}

function formatCurrency(value: string) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(
    Number(value),
  )
}

export function TransactionList({ transactions, loading }: TransactionListProps) {
  if (loading) {
    return <div className="text-muted-foreground">Loading transactions...</div>
  }
  if (!transactions || transactions.length === 0) {
    return <div className="text-muted-foreground">No transactions found.</div>
  }

  return (
    <div>
      <h3 className="mb-3 text-lg font-semibold">Transactions</h3>
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full text-sm">
          <thead className="border-b bg-muted/50">
            <tr>
              <th className="px-4 py-2 text-left font-medium">Date</th>
              <th className="px-4 py-2 text-left font-medium">Description</th>
              <th className="px-4 py-2 text-right font-medium">Amount</th>
              <th className="px-4 py-2 text-left font-medium">Status</th>
              <th className="px-4 py-2 text-left font-medium">Category</th>
            </tr>
          </thead>
          <tbody>
            {transactions.map((txn) => (
              <tr key={txn.id} className="border-b last:border-0">
                <td className="whitespace-nowrap px-4 py-2">{txn.date}</td>
                <td className="px-4 py-2">{txn.description}</td>
                <td className="whitespace-nowrap px-4 py-2 text-right font-mono">
                  {formatCurrency(txn.amount)}
                </td>
                <td className="px-4 py-2 capitalize">{txn.status}</td>
                <td className="px-4 py-2 capitalize">{txn.details?.category ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
