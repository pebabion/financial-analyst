import { useAuth, useUser } from "@clerk/clerk-react"
import type { Message, Thread } from "@langchain/langgraph-sdk"
import { useStream } from "@langchain/langgraph-sdk/react"
import { ArrowUp, Plus, SquarePen, Trash2 } from "lucide-react"
import { useCallback, useEffect, useMemo, useState } from "react"
import ReactMarkdown from "react-markdown"
import remarkGfm from "remark-gfm"
import { Button } from "@/components/ui/button"
import { useSettings } from "@/contexts/SettingsContext"
import { createAgentClient, FINANCE_ASSISTANT_ID, messageText, threadTitle } from "@/lib/agent"
import { cn } from "@/lib/utils"

const SUGGESTIONS = [
  "How much did I spend last month?",
  "What were my largest transactions?",
  "Summarize my account balances.",
]

/** Friendly labels shown while the agent runs a tool. */
const TOOL_LABELS: Record<string, string> = {
  // Finance data tool
  execute_postgres_sql_query: "Querying your financial data…",
  // deepagents harness built-ins
  write_todos: "Planning the analysis…",
  task: "Working on a subtask…",
  ls: "Organizing notes…",
  read_file: "Organizing notes…",
  write_file: "Organizing notes…",
  edit_file: "Organizing notes…",
  glob: "Organizing notes…",
  grep: "Organizing notes…",
}

const ERROR_REPLY = "Something went wrong answering that. Please try again."

/** Time-of-day greeting. Exported so the buckets can be unit-tested directly. */
export function greetingForHour(hour: number): string {
  if (hour < 12) return "Good morning"
  if (hour < 18) return "Good afternoon"
  return "Good evening"
}

/** The transcript to render: user turns and assistant turns that carry text. */
export function visibleMessages(messages: Message[]): Message[] {
  return messages.filter(
    (m) => (m.type === "human" || m.type === "ai") && messageText(m).length > 0,
  )
}

/** Activity label while the agent works, from its most recent tool call. */
export function activityLabel(messages: Message[]): string {
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i]
    if (m.type === "ai") {
      const call = m.tool_calls?.at(-1)
      if (call?.name) return TOOL_LABELS[call.name] ?? "Looking that up…"
      break
    }
  }
  return "Thinking…"
}

export function ChatPage() {
  const { user } = useUser()
  const { getToken } = useAuth()
  const { environment } = useSettings()
  const client = useMemo(() => createAgentClient(getToken), [getToken])
  const [threadId, setThreadId] = useState<string | null>(null)
  const [threads, setThreads] = useState<Thread[]>([])
  const [input, setInput] = useState("")

  const stream = useStream({
    client,
    assistantId: FINANCE_ASSISTANT_ID,
    threadId,
    onThreadId: setThreadId,
    onFinish: () => void refreshThreads(),
  })

  const refreshThreads = useCallback(async () => {
    try {
      // The server's auth handler scopes this to the current user's threads.
      setThreads(await client.threads.search({ limit: 20 }))
    } catch {
      // The list is non-critical; the chat itself still works.
    }
  }, [client])

  useEffect(() => {
    void refreshThreads()
  }, [refreshThreads])

  // Runs execute in the user's active environment (resolved server-side at
  // auth time) — leave the thread on Demo<->Live switch to avoid mixing.
  // biome-ignore lint/correctness/useExhaustiveDependencies: reset-on-change effect
  useEffect(() => {
    setThreadId(null)
  }, [environment])

  function send(text: string) {
    const content = text.trim()
    if (!content || stream.isLoading) return
    setInput("")
    stream.submit({ messages: [{ type: "human", content }] })
  }

  function newChat() {
    if (stream.isLoading) return
    setThreadId(null)
  }

  async function removeThread(id: string) {
    try {
      await client.threads.delete(id)
      setThreads((prev) => prev.filter((t) => t.thread_id !== id))
      if (id === threadId) setThreadId(null)
    } catch {
      // Deletion is best-effort in the UI; the row stays if the call fails.
    }
  }

  const messages = visibleMessages(stream.messages)
  const awaitingReply =
    stream.isLoading && (messages.length === 0 || messages.at(-1)?.type === "human")
  const hasThread = threadId !== null || messages.length > 0 || stream.isLoading
  const firstName = user?.firstName ?? "there"
  const greeting = greetingForHour(new Date().getHours())

  const composer = (
    <form
      className="rounded-2xl border border-input bg-background shadow-sm transition-shadow focus-within:border-ring focus-within:ring-[3px] focus-within:ring-ring/50"
      onSubmit={(e) => {
        e.preventDefault()
        send(input)
      }}
    >
      <textarea
        value={input}
        onChange={(e) => setInput(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault()
            send(input)
          }
        }}
        placeholder="Ask about your finances…"
        rows={3}
        aria-label="Message"
        className="block max-h-60 w-full resize-none bg-transparent px-4 pt-4 type-body outline-none placeholder:text-muted-foreground"
      />
      <div className="flex items-center justify-between px-2 pb-2">
        <Button
          type="button"
          variant="ghost"
          size="icon"
          aria-label="Add attachment"
          className="rounded-full text-muted-foreground"
        >
          <Plus className="size-5" />
        </Button>
        <Button
          type="submit"
          size="icon"
          disabled={!input.trim() || stream.isLoading}
          aria-label="Send"
          className="rounded-full"
        >
          <ArrowUp className="size-4" />
        </Button>
      </div>
    </form>
  )

  if (!hasThread) {
    return (
      <div className="mx-auto flex h-full w-full max-w-2xl flex-col items-center justify-center gap-8">
        <div className="text-center">
          <h1 className="type-display">
            {greeting}, {firstName}
          </h1>
          <p className="mt-2 type-title font-normal text-muted-foreground">
            What can I help you with today?
          </p>
        </div>
        <div className="w-full">
          {composer}
          <div className="mt-4 flex flex-wrap justify-center gap-2">
            {SUGGESTIONS.map((s) => (
              <Button key={s} variant="outline" size="sm" onClick={() => send(s)}>
                {s}
              </Button>
            ))}
          </div>
          {threads.length > 0 && (
            <div className="mt-8" data-testid="recent-chats">
              <h2 className="px-2 type-caption text-muted-foreground">Recent chats</h2>
              <ul className="mt-1">
                {threads.map((t) => (
                  <li key={t.thread_id} className="group flex items-center">
                    <button
                      type="button"
                      onClick={() => setThreadId(t.thread_id)}
                      className="min-w-0 flex-1 truncate rounded-md px-2 py-1.5 text-left type-body hover:bg-muted"
                    >
                      {threadTitle(t)}
                    </button>
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={`Delete ${threadTitle(t)}`}
                      onClick={() => void removeThread(t.thread_id)}
                      className="size-7 shrink-0 text-muted-foreground opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
                    >
                      <Trash2 className="size-4" />
                    </Button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto flex h-full w-full max-w-2xl flex-col">
      <div className="flex justify-end pt-4">
        <Button variant="outline" size="sm" onClick={newChat} disabled={stream.isLoading}>
          <SquarePen className="size-4" />
          New chat
        </Button>
      </div>
      <div className="flex-1 space-y-4 overflow-y-auto py-6" data-testid="chat-messages">
        {messages.map((m, i) => {
          const isUser = m.type === "human"
          return (
            <div key={m.id ?? i} className={cn("flex", isUser ? "justify-end" : "justify-start")}>
              <div
                data-role={isUser ? "user" : "assistant"}
                className={cn(
                  "max-w-[80%] rounded-lg px-4 py-2 type-body",
                  isUser ? "bg-primary text-primary-foreground" : "bg-muted text-foreground",
                )}
              >
                {isUser ? (
                  messageText(m)
                ) : (
                  <div className="space-y-2 [&_a]:underline [&_li]:ml-4 [&_ol]:list-decimal [&_ul]:list-disc [&_code]:rounded [&_code]:bg-background/60 [&_code]:px-1 [&_table]:w-full [&_table]:border-collapse [&_table]:text-sm [&_th]:border [&_th]:border-border [&_th]:px-2 [&_th]:py-1 [&_th]:text-left [&_th]:font-medium [&_td]:border [&_td]:border-border [&_td]:px-2 [&_td]:py-1 [&_td]:numeric">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>{messageText(m)}</ReactMarkdown>
                  </div>
                )}
              </div>
            </div>
          )
        })}
        {awaitingReply && (
          <div className="flex justify-start">
            <div
              data-role="assistant"
              className="max-w-[80%] rounded-lg bg-muted px-4 py-2 type-body text-muted-foreground animate-pulse"
            >
              {activityLabel(stream.messages)}
            </div>
          </div>
        )}
        {Boolean(stream.error) && (
          <div className="flex justify-start">
            <div
              data-role="assistant"
              className="max-w-[80%] rounded-lg bg-muted px-4 py-2 type-body text-destructive"
            >
              {ERROR_REPLY}
            </div>
          </div>
        )}
      </div>
      <div className="sticky bottom-0 bg-background pb-4">{composer}</div>
    </div>
  )
}
