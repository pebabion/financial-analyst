import type { ReactNode } from "react"
import { cn } from "@/lib/utils"

interface RailGroupProps {
  /** Names what's in the list, e.g. "Chats". Rendered as an eyebrow. */
  label: string
  /** One icon button — the group's primary verb (new chat, connect a bank). */
  action?: ReactNode
  /** Stable hook for e2e — the rail is where cross-module navigation happens. */
  testId?: string
  className?: string
  children: ReactNode
}

/**
 * The scaffold every rail section shares: an eyebrow header with at most one
 * action, then a list that scrolls on its own so the shell's footer stays put.
 *
 * `overflow-x` is clipped because row action buttons carry `after:-inset-2` hit
 * areas that overhang the right edge and would otherwise add a horizontal
 * scrollbar to a 16rem column.
 */
export function RailGroup({ label, action, testId, className, children }: RailGroupProps) {
  return (
    <div
      data-slot="rail-group"
      data-testid={testId}
      className={cn("flex min-h-0 flex-1 flex-col", className)}
    >
      <div className="flex h-8 shrink-0 items-center justify-between gap-2 px-3">
        <span className="type-eyebrow">{label}</span>
        {action}
      </div>
      <div className="min-h-0 flex-1 overflow-x-hidden overflow-y-auto px-2 pb-2 [scrollbar-color:var(--sidebar-border)_transparent] [scrollbar-width:thin]">
        {children}
      </div>
    </div>
  )
}
