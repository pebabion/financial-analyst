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
import { formatCurrency } from "@/lib/formatters"
import { cn } from "@/lib/utils"
import type { Transaction } from "@/types/banking"

interface TransactionListProps {
  transactions: Transaction[] | null
  loading: boolean
}

export function TransactionList({ transactions, loading }: TransactionListProps) {
  if (loading) {
    return (
      <div className="flex flex-col gap-3 rounded-xl border bg-card p-4 shadow-card">
        {["r1", "r2", "r3", "r4", "r5"].map((r) => (
          <div key={r} className="flex items-center gap-4">
            <Skeleton className="h-4 w-20" />
            <Skeleton className="h-4 flex-1" />
            <Skeleton className="h-4 w-16" />
          </div>
        ))}
      </div>
    )
  }
  if (!transactions || transactions.length === 0) {
    return (
      <div className="rounded-xl border py-8 text-center type-body text-muted-foreground">
        No transactions found.
      </div>
    )
  }

  return (
    <div className="enter-fade overflow-hidden rounded-xl border bg-card shadow-card">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Date</TableHead>
            <TableHead>Description</TableHead>
            <TableHead className="text-right">Amount</TableHead>
            <TableHead>Status</TableHead>
            <TableHead>Category</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {transactions.map((txn) => (
            <TableRow key={txn.id} className="hover:bg-transparent">
              <TableCell className="whitespace-nowrap">{txn.date}</TableCell>
              <TableCell className="max-w-[16rem] truncate" title={txn.description}>
                {txn.description}
              </TableCell>
              <TableCell
                className={cn(
                  "numeric whitespace-nowrap text-right",
                  Number(txn.amount) < 0 ? "text-negative" : "text-positive",
                )}
              >
                {formatCurrency(txn.amount)}
              </TableCell>
              <TableCell>
                <StatusBadge status={txn.status} />
              </TableCell>
              <TableCell className="capitalize">{txn.details?.category ?? "—"}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}
