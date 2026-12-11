import { ArrowUpRight } from "lucide-react"
import { Link } from "react-router-dom"
import { portfolioTotals } from "@/components/accounts/AccountList"
import { formatCurrency } from "@/lib/formatters"
import { cn } from "@/lib/utils"
import type { Account, Balance } from "@/types/banking"

interface HomeSnapshotProps {
  accounts: Account[]
  balances: Balance[]
  className?: string
}

/**
 * The user's money at a glance, under the composer on the chat home.
 *
 * A greeting and a text box could belong to any chatbot. Real figures are what
 * make the first screen this product's — and they answer the question most
 * visits start with before it has to be typed. The whole strip is one link to
 * Accounts, where each figure is broken down.
 *
 * Renders nothing until at least one account has a balance: a net worth of
 * $0.00 that corrects itself a moment later is a wrong number on screen.
 */
export function HomeSnapshot({ accounts, balances, className }: HomeSnapshotProps) {
  const byAccount: Record<string, Balance> = {}
  for (const b of balances) byAccount[b.account_id] = b
  if (!accounts.some((a) => byAccount[a.id])) return null

  const totals = portfolioTotals(accounts, byAccount)
  const figures = [
    { label: "Net worth", value: totals.net, show: true, negative: totals.net < 0 },
    { label: "Cash", value: totals.cash, show: totals.cashCount > 0 },
    { label: "Investments", value: totals.invested, show: totals.investedCount > 0 },
    { label: "Owed", value: totals.owed, show: totals.owedCount > 0 },
  ].filter((f) => f.show)

  return (
    <Link
      to="/accounts"
      data-slot="home-snapshot"
      aria-label="Your accounts at a glance. Open Accounts."
      className={cn(
        "group relative flex flex-wrap gap-x-6 gap-y-4 rounded-2xl border bg-card/60 py-4 pr-10 pl-5 outline-none transition-[border-color,background-color] motion-fast hover:border-ring/40 hover:bg-card focus-visible:ring-2 focus-visible:ring-ring",
        className,
      )}
    >
      {figures.map((figure, i) => (
        <div key={figure.label} className="min-w-28 flex-1">
          <div className="type-caption">{figure.label}</div>
          <div
            className={cn(
              "numeric mt-0.5",
              i === 0 ? "type-heading" : "type-body-lg text-muted-foreground",
              figure.negative && "text-negative",
            )}
          >
            {formatCurrency(figure.value)}
          </div>
        </div>
      ))}
      <ArrowUpRight
        aria-hidden
        className="absolute top-4 right-4 size-4 text-muted-foreground transition-colors motion-fast group-hover:text-foreground"
      />
    </Link>
  )
}
