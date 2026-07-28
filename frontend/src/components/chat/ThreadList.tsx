import type { Thread } from "@langchain/langgraph-sdk"
import { SquarePen, Trash2 } from "lucide-react"
import { Fragment } from "react"
import { RailGroup } from "@/components/shell/RailGroup"
import {
  SidebarGroupAction,
  SidebarMenu,
  SidebarMenuAction,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarMenuSkeleton,
} from "@/components/ui/sidebar"
import { threadTitle } from "@/lib/agent"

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

interface ThreadListProps {
  threads: Thread[]
  activeId: string | null
  loading?: boolean
  disabled?: boolean
  newDisabled?: boolean
  onNew: () => void
  onSelect: (id: string) => void
  onDelete: (id: string) => void
}

/**
 * The chat module's rail section: conversation history, newest first, with the
 * new-chat verb in the group header. One section, one variant — the mobile
 * drawer renders this same tree because the shell's sidebar *is* the drawer
 * below md.
 */
export function ThreadList({
  threads,
  activeId,
  loading,
  disabled,
  newDisabled,
  onNew,
  onSelect,
  onDelete,
}: ThreadListProps) {
  return (
    <RailGroup
      label="Chats"
      testId="thread-list"
      action={
        <SidebarGroupAction
          className="static"
          aria-label="New chat"
          title="New chat"
          onClick={onNew}
          disabled={disabled || newDisabled}
        >
          <SquarePen />
        </SidebarGroupAction>
      }
    >
      {loading && (
        <div data-testid="thread-list-loading">
          <SidebarMenuSkeleton />
          <SidebarMenuSkeleton />
          <SidebarMenuSkeleton />
        </div>
      )}

      {!loading && threads.length === 0 && (
        <p className="px-2 py-1 type-caption">Your conversations will appear here.</p>
      )}

      {!loading &&
        groupThreads(threads).map((group) => (
          <Fragment key={group.label}>
            <h3 className="px-2 pt-3 pb-1 type-caption first-of-type:pt-1">{group.label}</h3>
            <SidebarMenu>
              {group.threads.map((t) => {
                const title = threadTitle(t)
                return (
                  <SidebarMenuItem key={t.thread_id}>
                    <SidebarMenuButton
                      isActive={t.thread_id === activeId}
                      disabled={disabled}
                      title={title}
                      onClick={() => onSelect(t.thread_id)}
                      className="pr-7"
                    >
                      <span>{title}</span>
                    </SidebarMenuButton>
                    <SidebarMenuAction
                      showOnHover
                      aria-label={`Delete ${title}`}
                      onClick={() => onDelete(t.thread_id)}
                      className="hover:bg-transparent hover:text-destructive"
                    >
                      <Trash2 className="size-3.5!" />
                    </SidebarMenuAction>
                  </SidebarMenuItem>
                )
              })}
            </SidebarMenu>
          </Fragment>
        ))}
    </RailGroup>
  )
}
