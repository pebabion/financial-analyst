import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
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
import type { Transaction } from "@/types/teller"

interface TransactionListProps {
  transactions: Transaction[] | null
  loading: boolean
}

export function TransactionList({ transactions, loading }: TransactionListProps) {
  if (loading) {
    return (
      <Card>
        <CardContent className="py-6 text-muted-foreground">Loading transactions...</CardContent>
      </Card>
    )
  }
  if (!transactions || transactions.length === 0) {
    return (
      <Card>
        <CardContent className="py-6 text-muted-foreground">No transactions found.</CardContent>
      </Card>
    )
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Transactions</CardTitle>
      </CardHeader>
      <CardContent>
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
              <TableRow key={txn.id}>
                <TableCell className="whitespace-nowrap">{txn.date}</TableCell>
                <TableCell>{txn.description}</TableCell>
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
      </CardContent>
    </Card>
  )
}
