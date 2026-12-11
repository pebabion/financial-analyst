import type { ReactNode } from "react"
import { cn } from "@/lib/utils"

/**
 * Width discipline, named by what the content is *for*.
 *
 * `prose` caps the measure because reading text needs one. `data` does not:
 * capping a dashboard at 3xl is what left the accounts module as a narrow strip
 * floating in the middle of a wide canvas with the rail orphaned at the far
 * left. Data fills the canvas and only stops at the point where a table row
 * gets too wide to track across.
 */
const WIDTHS = {
  data: "max-w-[88rem]",
  prose: "max-w-3xl",
  form: "max-w-3xl",
} as const

export type PageWidth = keyof typeof WIDTHS

/** The page frame: full height, no scroll of its own. */
export function Page({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div data-slot="page" className={cn("flex h-full min-h-0 flex-col", className)}>
      {children}
    </div>
  )
}

interface PageHeaderProps {
  /** Rendered as the h1 — accepts nodes so a title can carry an account number. */
  title: ReactNode
  /** Secondary line under the title. */
  description?: ReactNode
  /** Right-aligned metadata (balances, timestamps). Wraps under on narrow. */
  meta?: ReactNode
  /** Right-aligned control. */
  action?: ReactNode
  /** Leading element — an institution logo, an avatar. */
  icon?: ReactNode
  width?: PageWidth
  className?: string
}

/**
 * The page's "you are here". Every module gets one, in the same place, so the
 * subject of the screen is never ambiguous — the accounts module used to open
 * with portfolio totals and no page title at all, which left the first heading
 * on screen belonging to something two levels down.
 */
export function PageHeader({
  title,
  description,
  meta,
  action,
  icon,
  width = "data",
  className,
}: PageHeaderProps) {
  return (
    <div
      data-slot="page-header"
      className={cn("shrink-0 border-b bg-background px-4 py-4 sm:px-6 lg:px-8", className)}
    >
      <div
        className={cn("mx-auto flex w-full flex-wrap items-center gap-x-6 gap-y-3", WIDTHS[width])}
      >
        {icon}
        <div className="min-w-0 flex-1">
          <h1 className="truncate type-heading">{title}</h1>
          {description && <div className="mt-0.5 type-caption">{description}</div>}
        </div>
        {meta}
        {action && <div className="shrink-0">{action}</div>}
      </div>
    </div>
  )
}

/** The page's one scroll container. */
export function PageScroll({
  children,
  width = "data",
  className,
}: {
  children: ReactNode
  width?: PageWidth
  className?: string
}) {
  return (
    // Padding sits on the scroller and the measure on the inner box, the same
    // split PageHeader uses. With both on one element the content ran a gutter
    // narrower than the header above it, so the two left edges never lined up.
    <div
      data-slot="page-scroll"
      className="min-h-0 flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-8 lg:py-8"
    >
      <div className={cn("mx-auto w-full", WIDTHS[width], className)}>{children}</div>
    </div>
  )
}
