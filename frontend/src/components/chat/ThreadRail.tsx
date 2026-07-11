import type { Thread } from "@langchain/langgraph-sdk"
import { SquarePen, Trash2 } from "lucide-react"
import { Fragment } from "react"
import { Button } from "@/components/ui/button"
import { threadTitle } from "@/lib/agent"
import { cn } from "@/lib/utils"

export interface ThreadGroup {
  label: string
  threads: Thread[]
}

/** Threads bucketed by recency for the rail. Exported for direct unit tests. */
export function groupThreads(threads: Thread[], now: Date = new Date()): ThreadGroup[] {
  const today: Thread[] = []
  const earlier: Thread[] = []
  for (const thread of threads) {
    const updated = new Date(thread.updated_at)
    const sameDay =
      updated.getFullYear() === now.getFullYear() &&
      updated.getMonth() === now.getMonth() &&
      updated.getDate() === now.getDate()
    ;(sameDay ? today : earlier).push(thread)
  }
  return [
    { label: "Today", threads: today },
    { label: "Earlier", threads: earlier },
  ].filter((group) => group.threads.length > 0)
}

interface ThreadRailProps {
  threads: Thread[]
  activeId: string | null
  disabled?: boolean
  onNew: () => void
  onSelect: (id: string) => void
  onDelete: (id: string) => void
}

/**
 * Always-visible thread navigation: history is how you move around a chat
 * workspace, not a footnote on the home screen.
 */
export function ThreadRail({
  threads,
  activeId,
  disabled,
  onNew,
  onSelect,
  onDelete,
}: ThreadRailProps) {
  return (
    <aside
      data-slot="thread-rail"
      data-testid="thread-rail"
      className="hidden w-60 shrink-0 flex-col overflow-y-auto border-r border-border/60 py-4 pr-3 md:flex"
    >
      <Button
        variant="outline"
        size="sm"
        onClick={onNew}
        disabled={disabled}
        className="mb-3 justify-start gap-2"
      >
        <SquarePen className="size-4" />
        New chat
      </Button>
      {groupThreads(threads).map((group) => (
        <Fragment key={group.label}>
          <h2 className="px-2 pt-3 pb-1 type-caption text-muted-foreground first-of-type:pt-0">
            {group.label}
          </h2>
          {group.threads.map((t) => (
            <div key={t.thread_id} className="group flex items-center">
              <button
                type="button"
                disabled={disabled}
                onClick={() => onSelect(t.thread_id)}
                className={cn(
                  "min-w-0 flex-1 truncate rounded-md px-2 py-1.5 text-left type-body text-muted-foreground transition-colors motion-fast hover:bg-muted",
                  t.thread_id === activeId && "bg-muted font-medium text-foreground",
                )}
              >
                {threadTitle(t)}
              </button>
              <Button
                variant="ghost"
                size="icon"
                aria-label={`Delete ${threadTitle(t)}`}
                onClick={() => onDelete(t.thread_id)}
                className="size-7 shrink-0 text-muted-foreground opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
              >
                <Trash2 className="size-4" />
              </Button>
            </div>
          ))}
        </Fragment>
      ))}
    </aside>
  )
}
