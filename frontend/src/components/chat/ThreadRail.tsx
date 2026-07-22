import type { Thread } from "@langchain/langgraph-sdk"
import { SquarePen, Trash2 } from "lucide-react"
import { Fragment } from "react"
import { EnvironmentBadgeLink } from "@/components/EnvironmentBadge"
import { UserMenu } from "@/components/UserMenu"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { threadTitle } from "@/lib/agent"
import { cn } from "@/lib/utils"

export interface ThreadGroup {
  label: string
  threads: Thread[]
}

const DAY_MS = 24 * 60 * 60 * 1000

function startOfDay(date: Date): number {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime()
}

/** Threads bucketed by recency for the rail. Exported for direct unit tests. */
export function groupThreads(threads: Thread[], now: Date = new Date()): ThreadGroup[] {
  const today = startOfDay(now)
  const buckets: Record<string, Thread[]> = {
    Today: [],
    Yesterday: [],
    "Previous 7 days": [],
    Earlier: [],
  }
  for (const thread of threads) {
    const day = startOfDay(new Date(thread.updated_at))
    const label =
      day >= today
        ? "Today"
        : day >= today - DAY_MS
          ? "Yesterday"
          : day >= today - 7 * DAY_MS
            ? "Previous 7 days"
            : "Earlier"
    buckets[label].push(thread)
  }
  return Object.entries(buckets)
    .map(([label, items]) => ({ label, threads: items }))
    .filter((group) => group.threads.length > 0)
}

interface ThreadRailProps {
  threads: Thread[]
  activeId: string | null
  loading?: boolean
  disabled?: boolean
  /** "rail": persistent desktop column (hidden <md). "sheet": fills the
   * mobile history drawer. Same content in both — no forked lists. */
  variant?: "rail" | "sheet"
  onNew: () => void
  onSelect: (id: string) => void
  onDelete: (id: string) => void
}

/**
 * Always-visible thread navigation: history is how you move around a chat
 * workspace, not a footnote on the home screen. Each row is a single hover
 * surface — title and delete share the same background.
 */
export function ThreadRail({
  threads,
  activeId,
  loading,
  disabled,
  variant = "rail",
  onNew,
  onSelect,
  onDelete,
}: ThreadRailProps) {
  return (
    <aside
      data-slot="thread-rail"
      data-testid={variant === "rail" ? "thread-rail" : "thread-rail-sheet"}
      className={cn(
        "flex flex-col",
        variant === "rail"
          ? "hidden w-64 shrink-0 border-border/60 border-r py-5 pr-4 md:flex"
          : "h-full w-full px-3 py-5",
      )}
    >
      <div className="mb-4 flex items-center justify-between pl-2.5">
        <div className="flex items-center gap-2">
          <h2 className="type-label text-foreground">Chats</h2>
          <EnvironmentBadgeLink />
        </div>
        <Button
          variant="ghost"
          size="icon"
          aria-label="New chat"
          title="New chat"
          onClick={onNew}
          disabled={disabled}
          className="relative size-7 text-muted-foreground after:absolute after:-inset-2 hover:text-foreground"
        >
          <SquarePen className="size-4" />
        </Button>
      </div>

      {/* Thread list scrolls; the account footer stays pinned to the bottom.
       * overflow-x is clipped: the delete buttons' after:-inset-2 hit areas
       * extend past the right edge and would otherwise add a horizontal
       * scrollbar. Thin scrollbar — a full-width one eats the narrow rail. */}
      <div className="flex min-h-0 flex-1 flex-col gap-0.5 overflow-x-hidden overflow-y-auto [scrollbar-color:var(--border)_transparent] [scrollbar-width:thin]">
        {loading && (
          <div className="flex flex-col gap-2 pl-2.5" data-testid="thread-rail-loading">
            <Skeleton className="h-4 w-full max-w-40" />
            <Skeleton className="h-4 w-full max-w-48" />
            <Skeleton className="h-4 w-full max-w-32" />
          </div>
        )}

        {!loading && threads.length === 0 && (
          <p className="pl-2.5 type-caption">Your conversations will appear here.</p>
        )}

        {!loading &&
          groupThreads(threads).map((group) => (
            <Fragment key={group.label}>
              <h3 className="px-2.5 pt-4 pb-1.5 type-caption first-of-type:pt-0">{group.label}</h3>
              {group.threads.map((t) => {
                const active = t.thread_id === activeId
                return (
                  <div
                    key={t.thread_id}
                    className={cn(
                      "group flex items-center rounded-lg transition-colors motion-fast",
                      active ? "bg-muted" : "hover:bg-muted/60",
                    )}
                  >
                    <button
                      type="button"
                      disabled={disabled}
                      aria-current={active ? "true" : undefined}
                      title={threadTitle(t)}
                      onClick={() => onSelect(t.thread_id)}
                      className={cn(
                        "min-w-0 flex-1 truncate rounded-lg py-2 pl-2.5 text-left type-body outline-none focus-visible:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset max-md:py-2.5",
                        active ? "font-medium text-foreground" : "text-muted-foreground",
                      )}
                    >
                      {threadTitle(t)}
                    </button>
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={`Delete ${threadTitle(t)}`}
                      onClick={() => onDelete(t.thread_id)}
                      className="relative mr-1 size-6 shrink-0 text-muted-foreground opacity-0 transition-[color,opacity] motion-fast after:absolute after:-inset-2 hover:bg-transparent hover:text-destructive focus-visible:opacity-100 group-hover:opacity-100 max-md:opacity-100"
                    >
                      <Trash2 className="size-3.5" />
                    </Button>
                  </div>
                )
              })}
            </Fragment>
          ))}
      </div>

      <div className="mt-2 border-border/60 border-t pt-2">
        <UserMenu variant="rail" />
      </div>
    </aside>
  )
}
