import { SendHorizontal, Sparkles } from "lucide-react"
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

export function ChatPage() {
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

  return (
    <div className="mx-auto flex h-full w-full max-w-3xl flex-col">
      {hasMessages ? (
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
      ) : (
        <div className="flex flex-1 flex-col items-center justify-center gap-6 text-center">
          <div className="flex size-12 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <Sparkles className="size-6" />
          </div>
          <div>
            <h1 className="type-title">Chat about your finances</h1>
            <p className="mt-1 type-caption">Ask about balances, spending, and transactions.</p>
          </div>
          <div className="flex flex-wrap justify-center gap-2">
            {SUGGESTIONS.map((s) => (
              <Button key={s} variant="outline" size="sm" onClick={() => send(s)}>
                {s}
              </Button>
            ))}
          </div>
        </div>
      )}

      <form
        className="sticky bottom-0 flex items-end gap-2 border-t bg-background py-4"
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
          rows={1}
          aria-label="Message"
          className="flex-1 resize-none rounded-lg border border-input bg-transparent px-3 py-2 type-body outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50"
        />
        <Button type="submit" size="icon" disabled={!input.trim()} aria-label="Send">
          <SendHorizontal className="size-4" />
        </Button>
      </form>
    </div>
  )
}
