import type { LucideIcon } from "lucide-react"
import type { ReactNode } from "react"
import { cn } from "@/lib/utils"

interface EmptyStateProps {
  /** Names the thing that is missing — a wallet for accounts, a link for banks. */
  icon?: LucideIcon
  title: string
  description?: ReactNode
  /** The one way forward. An empty state with no action is a dead end. */
  action?: ReactNode
  className?: string
}

/**
 * What a screen shows when it has nothing to show: what is missing, why, and
 * the one thing to do about it. Centred in whatever space the caller gives it.
 *
 * It replaces a run of dashed boxes holding a single grey sentence, pinned to
 * the top of an otherwise blank canvas — which read as a layout that failed to
 * load rather than as a state the app had planned for.
 */
export function EmptyState({ icon: Icon, title, description, action, className }: EmptyStateProps) {
  return (
    <div
      data-slot="empty-state"
      className={cn("flex flex-col items-center px-6 py-12 text-center", className)}
    >
      {Icon && (
        <div className="mb-4 flex size-11 items-center justify-center rounded-xl border bg-card text-muted-foreground shadow-card">
          <Icon aria-hidden className="size-5" />
        </div>
      )}
      <h2 className="type-heading">{title}</h2>
      {description && (
        <p className="mt-1.5 max-w-sm text-balance type-body text-muted-foreground">
          {description}
        </p>
      )}
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}
