import { Skeleton } from "@/components/ui/skeleton"
import { StatusBadge } from "@/components/ui/status-badge"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { formatCurrency, formatLedgerDate } from "@/lib/formatters"
import { cn } from "@/lib/utils"
import type { Transaction } from "@/types/banking"

interface TransactionListProps {
  transactions: Transaction[] | null
  loading: boolean
}

function category(txn: Transaction): string | null {
  return txn.details?.category ?? txn.category ?? null
}

/**
 * The account ledger.
 *
 * Two columns are conditional rather than always-on: Status only appears when
 * some row is *not* posted, and Category only when some row has one. A column
 * where every cell reads "Posted" or every cell reads "—" spends a fifth of the
 * table's width to say nothing, which is what the fixed five-column version did
 * on real data.
 *
 * Colour marks the exception, not the rule: money in is `positive`, money out is
 * plain ink. Painting every row red and green means neither carries signal.
 */
export function TransactionList({ transactions, loading }: TransactionListProps) {
  if (loading) {
    return (
      <div className="flex flex-col gap-3 rounded-xl border bg-card p-4 shadow-card">
        {["r1", "r2", "r3", "r4", "r5"].map((r) => (
          <div key={r} className="flex items-center gap-4">
            <Skeleton className="h-4 w-16" />
            <Skeleton className="h-4 flex-1" />
            <Skeleton className="h-4 w-20" />
          </div>
        ))}
      </div>
    )
  }
  if (!transactions || transactions.length === 0) {
    return (
      <div className="rounded-xl border border-dashed py-12 text-center type-body text-muted-foreground">
        No transactions yet for this account.
      </div>
    )
  }

  const showStatus = transactions.some((t) => t.status && t.status !== "posted")
  const showCategory = transactions.some((t) => category(t) !== null)

  return (
    <div className="enter-fade overflow-hidden rounded-xl border bg-card shadow-card">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="w-24">Date</TableHead>
            <TableHead>Description</TableHead>
            {showCategory && <TableHead className="w-40">Category</TableHead>}
            {showStatus && <TableHead className="w-28">Status</TableHead>}
            <TableHead className="w-36 text-right">Amount</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {transactions.map((txn) => {
            const amount = Number(txn.amount)
            const counterparty = txn.details?.counterparty?.name
            return (
              <TableRow key={txn.id} className="hover:bg-muted/40">
                <TableCell className="numeric whitespace-nowrap text-muted-foreground">
                  {formatLedgerDate(txn.date)}
                </TableCell>
                <TableCell className="max-w-0">
                  <span className="block truncate type-label" title={txn.description}>
                    {txn.description}
                  </span>
                  {counterparty && counterparty !== txn.description && (
                    <span className="block truncate type-caption">{counterparty}</span>
                  )}
                </TableCell>
                {showCategory && (
                  <TableCell className="truncate text-muted-foreground first-letter:uppercase">
                    {category(txn) ?? "—"}
                  </TableCell>
                )}
                {showStatus && (
                  <TableCell>
                    {txn.status && txn.status !== "posted" ? (
                      <StatusBadge status={txn.status} />
                    ) : null}
                  </TableCell>
                )}
                <TableCell
                  className={cn(
                    "numeric whitespace-nowrap text-right type-label",
                    amount > 0 && "text-positive",
                  )}
                >
                  {amount > 0 ? `+${formatCurrency(amount)}` : formatCurrency(amount)}
                </TableCell>
              </TableRow>
            )
          })}
        </TableBody>
      </Table>
    </div>
  )
}
