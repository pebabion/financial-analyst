import { useAuth, useUser } from "@clerk/clerk-react"
import { ArrowUp, Plus } from "lucide-react"
import { useRef, useState } from "react"
import ReactMarkdown from "react-markdown"
import remarkGfm from "remark-gfm"
import { Button } from "@/components/ui/button"
import { apiChatStream, type ChatTurn } from "@/lib/api"
import { cn } from "@/lib/utils"

interface Message {
  id: number
  role: "user" | "assistant"
  content: string
  error?: boolean
}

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

export function ChatPage() {
  const { user } = useUser()
  const { getToken } = useAuth()
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState("")
  const [isStreaming, setIsStreaming] = useState(false)
  const [activity, setActivity] = useState<string | null>(null)
  const nextId = useRef(0)

  function updateMessage(id: number, patch: Partial<Message>) {
    setMessages((prev) => prev.map((m) => (m.id === id ? { ...m, ...patch } : m)))
  }

  async function respond(history: ChatTurn[], replyId: number) {
    setIsStreaming(true)
    setActivity("Thinking…")
    let content = ""
    try {
      const token = await getToken()
      if (!token) throw new Error("Not authenticated")
      for await (const event of apiChatStream(history, token)) {
        if (event.type === "text") {
          content += event.text
          setActivity(null)
          updateMessage(replyId, { content })
        } else if (event.type === "tool_use") {
          setActivity(TOOL_LABELS[event.name] ?? "Looking that up…")
        } else if (event.type === "error") {
          updateMessage(replyId, { content: event.message, error: true })
        }
      }
      if (!content) {
        // Stream ended without any text (e.g. only an error event already shown).
        setMessages((prev) =>
          prev.map((m) =>
            m.id === replyId && !m.content ? { ...m, content: ERROR_REPLY, error: true } : m,
          ),
        )
      }
    } catch {
      updateMessage(replyId, { content: ERROR_REPLY, error: true })
    } finally {
      setActivity(null)
      setIsStreaming(false)
    }
  }

  function send(text: string) {
    const content = text.trim()
    if (!content || isStreaming) return
    const userMsg: Message = { id: nextId.current++, role: "user", content }
    const reply: Message = { id: nextId.current++, role: "assistant", content: "" }
    const history: ChatTurn[] = [...messages, userMsg]
      .filter((m) => m.content && !m.error)
      .map((m) => ({ role: m.role, content: m.content }))
    setMessages((prev) => [...prev, userMsg, reply])
    setInput("")
    void respond(history, reply.id)
  }

  const hasMessages = messages.length > 0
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
          disabled={!input.trim() || isStreaming}
          aria-label="Send"
          className="rounded-full"
        >
          <ArrowUp className="size-4" />
        </Button>
      </div>
    </form>
  )

  if (!hasMessages) {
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
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto flex h-full w-full max-w-2xl flex-col">
      <div className="flex-1 space-y-4 overflow-y-auto py-6" data-testid="chat-messages">
        {messages.map((m) => {
          if (m.role === "assistant" && !m.content) {
            return (
              <div key={m.id} className="flex justify-start">
                <div
                  data-role="assistant"
                  className="max-w-[80%] rounded-lg bg-muted px-4 py-2 type-body text-muted-foreground animate-pulse"
                >
                  {activity ?? "Thinking…"}
                </div>
              </div>
            )
          }
          return (
            <div
              key={m.id}
              className={cn("flex", m.role === "user" ? "justify-end" : "justify-start")}
            >
              <div
                data-role={m.role}
                className={cn(
                  "max-w-[80%] rounded-lg px-4 py-2 type-body",
                  m.role === "user"
                    ? "bg-primary text-primary-foreground"
                    : "bg-muted text-foreground",
                  m.error && "text-destructive",
                )}
              >
                {m.role === "assistant" ? (
                  <div className="space-y-2 [&_a]:underline [&_li]:ml-4 [&_ol]:list-decimal [&_ul]:list-disc [&_code]:rounded [&_code]:bg-background/60 [&_code]:px-1 [&_table]:w-full [&_table]:border-collapse [&_table]:text-sm [&_th]:border [&_th]:border-border [&_th]:px-2 [&_th]:py-1 [&_th]:text-left [&_th]:font-medium [&_td]:border [&_td]:border-border [&_td]:px-2 [&_td]:py-1 [&_td]:numeric">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>{m.content}</ReactMarkdown>
                  </div>
                ) : (
                  m.content
                )}
              </div>
            </div>
          )
        })}
      </div>
      <div className="sticky bottom-0 bg-background pb-4">{composer}</div>
    </div>
  )
}
