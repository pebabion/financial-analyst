import { useUser } from "@clerk/clerk-react"
import { ArrowUp, Plus } from "lucide-react"
import { useRef, useState } from "react"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

interface Message {
  id: number
  role: "user" | "assistant"
  content: string
}

const SUGGESTIONS = [
  "How much did I spend last month?",
  "What were my largest transactions?",
  "Summarize my account balances.",
]

// Placeholder response until the LangGraph chat engine is wired in. Swapping this
// for the real engine is the single seam — see `respond()` below.
const PLACEHOLDER_REPLY =
  "The finance assistant isn't connected yet — it's coming soon. Your message has been noted."

/** Time-of-day greeting. Exported so the buckets can be unit-tested directly. */
export function greetingForHour(hour: number): string {
  if (hour < 12) return "Good morning"
  if (hour < 18) return "Good afternoon"
  return "Good evening"
}

export function ChatPage() {
  const { user } = useUser()
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState("")
  const nextId = useRef(0)

  function respond(_userText: string): string {
    // TODO: stream from the LangGraph chat engine. For now, a static placeholder.
    return PLACEHOLDER_REPLY
  }

  function send(text: string) {
    const content = text.trim()
    if (!content) return
    const userMsg: Message = { id: nextId.current++, role: "user", content }
    const reply: Message = { id: nextId.current++, role: "assistant", content: respond(content) }
    setMessages((prev) => [...prev, userMsg, reply])
    setInput("")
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
          disabled={!input.trim()}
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
        {messages.map((m) => (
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
              )}
            >
              {m.content}
            </div>
          </div>
        ))}
      </div>
      <div className="sticky bottom-0 bg-background pb-4">{composer}</div>
    </div>
  )
}
