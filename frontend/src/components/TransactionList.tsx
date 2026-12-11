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
 * Category is conditional: it only appears when some row has one, and it gives
 * way below `sm`, where four columns pushed the amount — the one figure the
 * table exists for — off the right edge of a phone. A column where every cell
 * reads "—" spends a fifth of the width to say nothing.
 *
 * Status has no column at all. Nearly every row is posted, so the column was
 * empty space with one badge in it; the exception now rides beside the
 * description it qualifies.
 *
 * Colour marks the exception, not the rule: money in is `positive`, money out is
 * plain ink. Painting every row red and green means neither carries signal.
 */
export function TransactionList({ transactions, loading }: TransactionListProps) {
  if (loading) {
    return (
      <div className="flex flex-col gap-4 rounded-xl border bg-card px-4 py-4 shadow-card">
        {["r1", "r2", "r3", "r4", "r5"].map((r) => (
          <div key={r} className="flex items-center gap-4">
            <Skeleton className="h-4 w-12" />
            <Skeleton className="h-4 flex-1" />
            <Skeleton className="h-4 w-20" />
          </div>
        ))}
      </div>
    )
  }
  if (!transactions || transactions.length === 0) {
    return (
      <div className="rounded-xl border bg-card px-6 py-14 text-center type-body text-muted-foreground shadow-card">
        No transactions yet for this account.
      </div>
    )
  }

  const showCategory = transactions.some((t) => category(t) !== null)

  return (
    <div className="enter-fade overflow-hidden rounded-xl border bg-card shadow-card">
      <Table className="table-fixed">
        <TableHeader>
          <TableRow>
            <TableHead className="w-20 sm:w-28">Date</TableHead>
            <TableHead>Description</TableHead>
            {showCategory && <TableHead className="hidden w-44 sm:table-cell">Category</TableHead>}
            <TableHead className="w-28 text-right sm:w-36">Amount</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {transactions.map((txn) => {
            const amount = Number(txn.amount)
            const counterparty = txn.details?.counterparty?.name
            const pending = Boolean(txn.status) && txn.status !== "posted"
            return (
              <TableRow key={txn.id} className="hover:bg-muted/40">
                <TableCell className="numeric text-muted-foreground">
                  {formatLedgerDate(txn.date)}
                </TableCell>
                <TableCell>
                  <span className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
                    <span className="truncate type-label" title={txn.description}>
                      {txn.description}
                    </span>
                    {pending && <StatusBadge status={txn.status} />}
                  </span>
                  {counterparty && counterparty !== txn.description && (
                    <span className="block truncate type-caption">{counterparty}</span>
                  )}
                </TableCell>
                {showCategory && (
                  <TableCell className="hidden truncate text-muted-foreground first-letter:uppercase sm:table-cell">
                    {category(txn) ?? "—"}
                  </TableCell>
                )}
                <TableCell
                  className={cn("numeric text-right type-label", amount > 0 && "text-positive")}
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
