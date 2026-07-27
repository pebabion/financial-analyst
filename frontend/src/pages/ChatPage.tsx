import { useAuth, useUser } from "@clerk/clerk-react"
import type { Message, Thread } from "@langchain/langgraph-sdk"
import { useStream } from "@langchain/langgraph-sdk/react"
import { ArrowUp, PanelLeft, Plus } from "lucide-react"
import {
  type ComponentProps,
  isValidElement,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react"
import ReactMarkdown from "react-markdown"
import { Link, useSearchParams } from "react-router-dom"
import remarkGfm from "remark-gfm"
import { ChartBlock } from "@/components/chat/ChartBlock"
import {
  type Step,
  StepsTimeline,
  toolActivityLabel,
  toolStepLabel,
} from "@/components/chat/StepsTimeline"
import { TableCard } from "@/components/chat/TableCard"
import { ThreadRail } from "@/components/chat/ThreadRail"
import { UpgradePrompt } from "@/components/UpgradePrompt"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet"
import { Skeleton } from "@/components/ui/skeleton"
import { useIsMobile } from "@/hooks/use-mobile"
import { useApi } from "@/hooks/useApi"
import { useEntitlements } from "@/hooks/useEntitlements"
import { usePageTitle } from "@/hooks/usePageTitle"
import {
  createAgentClient,
  FINANCE_ASSISTANT_ID,
  messageText,
  thinkingTexts,
  titleFromText,
} from "@/lib/agent"

const SUGGESTIONS = [
  "How much did I spend last month?",
  "How has my net worth changed over time?",
  "What's safe to spend before my next paycheck?",
  "Summarize my account balances.",
]

const ERROR_REPLY = "Something went wrong answering that. Please try again."

/** Time-of-day greeting. Exported so the buckets can be unit-tested directly. */
export function greetingForHour(hour: number): string {
  if (hour < 12) return "Good morning"
  if (hour < 18) return "Good afternoon"
  return "Good evening"
}

export interface Turn {
  message: Message
  /** Work completed before this message, such as a textless tool-calling turn. */
  stepsBefore?: Step[]
  /** Work initiated by this message, such as tools introduced by a preamble. */
  stepsAfter?: Step[]
}

export interface Transcript {
  turns: Turn[]
  /** Steps of the in-flight turn — work done since the last user message
   * that has no answer text to attach to yet. */
  pendingSteps: Step[]
}

/**
 * The renderable transcript: user turns and assistant turns that carry text.
 * Thinking summaries and tool calls in between are folded into each answer's
 * step timeline; a trailing run-in-progress accumulates as pendingSteps.
 */
export function renderableTurns(messages: Message[]): Transcript {
  const turns: Turn[] = []
  let steps: Step[] = []
  // Positional ids: the stream is append-only, so turn/step position is a
  // stable identity for React keys even while a step's text is still growing.
  for (const m of messages) {
    if (m.type === "human" && messageText(m)) {
      steps = []
      turns.push({ message: m })
    } else if (m.type === "ai") {
      const messageSteps: Step[] = []
      const messageStepId = () => `t${turns.length}.s${steps.length + messageSteps.length}`
      for (const text of thinkingTexts(m)) {
        messageSteps.push({ id: messageStepId(), kind: "thinking", text })
      }
      for (const call of m.tool_calls ?? []) {
        if (call.name) {
          messageSteps.push({
            id: messageStepId(),
            kind: "tool",
            text: toolStepLabel(call.name),
            tool: call.name,
          })
        }
      }
      if (messageText(m)) {
        turns.push({
          message: m,
          // A textless assistant message did this work before the answer.
          // Preserve the existing plain "Done" marker for direct answers.
          stepsBefore: steps.length > 0 || messageSteps.length === 0 ? steps : undefined,
          // Text and tool calls in the same assistant message are a preamble
          // followed by the work it introduces, so render that work afterward.
          stepsAfter: messageSteps.length > 0 ? messageSteps : undefined,
        })
        steps = []
      } else {
        steps.push(...messageSteps)
      }
    }
  }
  return { turns, pendingSteps: steps }
}

function MarkdownCode({ className, children, ...props }: ComponentProps<"code">) {
  // The agent emits ```chart fenced blocks (JSON specs) for trends/comparisons.
  if (className?.includes("language-chart")) {
    return <ChartBlock source={String(children).trim()} />
  }
  return (
    <code className={className} {...props}>
      {children}
    </code>
  )
}

function MarkdownPre({ children, ...props }: ComponentProps<"pre">) {
  // Chart figures must not live inside <pre> — unwrap them.
  const child = Array.isArray(children) ? children[0] : children
  if (
    isValidElement(child) &&
    String((child.props as { className?: string })?.className ?? "").includes("language-chart")
  ) {
    return <>{children}</>
  }
  return <pre {...props}>{children}</pre>
}

/** Activity label while the agent works, from its most recent tool call. */
export function activityLabel(messages: Message[]): string {
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i]
    if (m.type === "ai") {
      const call = m.tool_calls?.at(-1)
      if (call?.name) return toolActivityLabel(call.name)
      break
    }
  }
  return "Thinking…"
}

export function ChatPage() {
  const { user } = useUser()
  const { getToken } = useAuth()
  const { isPro, isLoaded: entitlementsLoaded } = useEntitlements()
  // The agent needs data to answer from; the server enforces this too.
  const {
    data: accounts,
    loading: accountsLoading,
    error: accountsError,
    refetch: refetchAccounts,
  } = useApi<{ id: string }[]>(isPro ? "/banking/accounts" : null)
  const accountsLoaded = isPro && !accountsLoading && accounts !== null
  const hasAccounts = (accounts?.length ?? 0) > 0
  const canStartRun = entitlementsLoaded && isPro && accountsLoaded && hasAccounts
  const accessLoading = !entitlementsLoaded || (isPro && !accountsError && !accountsLoaded)
  const client = useMemo(() => createAgentClient(getToken), [getToken])
  // The active thread lives in the URL (?thread=<id>) so a refresh or a
  // shared link reopens the same conversation instead of the home screen.
  const [searchParams, setSearchParams] = useSearchParams()
  const threadId = searchParams.get("thread")
  const [threads, setThreads] = useState<Thread[]>([])
  const [threadsLoading, setThreadsLoading] = useState(true)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [input, setInput] = useState("")
  const isMobile = useIsMobile()
  const scrollRef = useRef<HTMLDivElement>(null)
  // Follow the conversation: pinned to the newest message while it streams
  // in, released the moment the user scrolls up to read history.
  const stickToBottom = useRef(true)

  const stream = useStream({
    client,
    assistantId: FINANCE_ASSISTANT_ID,
    threadId,
    // A new thread is minted on first submit: swap it into the URL without a
    // history entry, so Back from a fresh conversation returns home.
    onThreadId: (id) => setSearchParams({ thread: id }, { replace: true }),
    onFinish: () => void refreshThreads(),
  })

  const refreshThreads = useCallback(async () => {
    try {
      // Owner scoping is server-side (the auth handler filters by owner).
      setThreads(await client.threads.search({ limit: 30 }))
    } catch {
      // The list is non-critical; the chat itself still works.
    } finally {
      setThreadsLoading(false)
    }
  }, [client])

  useEffect(() => {
    void refreshThreads()
  }, [refreshThreads])

  // Opening a different thread re-pins: it should land on its latest message.
  const lastThreadId = useRef(threadId)
  if (lastThreadId.current !== threadId) {
    lastThreadId.current = threadId
    stickToBottom.current = true
  }

  // After every render (each streamed chunk re-renders): keep the newest
  // content in view unless the user has scrolled away.
  useEffect(() => {
    const el = scrollRef.current
    if (el && stickToBottom.current) el.scrollTop = el.scrollHeight
  })

  function send(text: string) {
    const content = text.trim()
    if (!canStartRun || !content || stream.isLoading) return
    setInput("")
    stickToBottom.current = true
    stream.submit({ messages: [{ type: "human", content }] })
  }

  function newChat() {
    if (!canStartRun || stream.isLoading) return
    setSearchParams({})
  }

  async function removeThread(id: string) {
    try {
      await client.threads.delete(id)
      setThreads((prev) => prev.filter((t) => t.thread_id !== id))
      if (id === threadId) setSearchParams({}, { replace: true })
    } catch {
      // Deletion is best-effort in the UI; the row stays if the call fails.
    }
  }

  const { turns, pendingSteps } = renderableTurns(stream.messages)
  const awaitingReply =
    stream.isLoading &&
    (pendingSteps.length > 0 || turns.length === 0 || turns.at(-1)?.message.type === "human")
  const hasThread = threadId !== null || turns.length > 0 || stream.isLoading
  const firstName = user?.firstName ?? "there"
  const greeting = greetingForHour(new Date().getHours())

  // Tab title tracks the open conversation (its first message), so multiple
  // chat tabs are tellable apart; the empty screen just shows the app name.
  // titleFromText("") yields "New conversation" for a thread with no message yet.
  const firstHumanMessage = turns.find((t) => t.message.type === "human")?.message
  usePageTitle(
    hasThread ? titleFromText(firstHumanMessage ? messageText(firstHumanMessage) : "") : null,
  )

  const composer = (
    <form
      className="rounded-2xl border border-input bg-background shadow-popover transition-[box-shadow,border-color] motion-fast focus-within:border-ring focus-within:ring-[3px] focus-within:ring-ring/50"
      onSubmit={(e) => {
        e.preventDefault()
        send(input)
      }}
    >
      <textarea
        value={input}
        onChange={(e) => setInput(e.target.value)}
        onKeyDown={(e) => {
          // Mobile keyboards use Enter for newlines; send is the button.
          if (e.key === "Enter" && !e.shiftKey && !isMobile) {
            e.preventDefault()
            send(input)
          }
        }}
        placeholder="Ask about your finances…"
        // rows is the fallback height where field-sizing isn't supported;
        // otherwise the box grows with the message up to max-h-60.
        rows={3}
        aria-label="Message"
        className="block max-h-60 min-h-[4.75rem] w-full field-sizing-content resize-none bg-transparent px-4 pt-4 type-body outline-none placeholder:text-muted-foreground max-md:text-base"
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

  // History is always readable for authenticated owners. Only the composer is
  // gated, because submitting a new run is the operation that incurs model and
  // search cost. A loading gate also prevents a usable composer from flashing
  // before the plan/account decision is known.
  const runGate = accessLoading ? (
    <div
      className="flex flex-col gap-3 rounded-xl border border-dashed px-6 py-8"
      data-testid="chat-access-loading"
    >
      <Skeleton className="h-5 w-48" />
      <Skeleton className="h-4 w-full max-w-md" />
      <Skeleton className="h-9 w-32" />
    </div>
  ) : !isPro ? (
    <UpgradePrompt
      title="Your finance assistant is a Pro feature"
      description="Your conversation history stays available. Upgrade to ask new questions grounded in your accounts and transactions."
    />
  ) : accountsError ? (
    <div className="flex flex-col items-center rounded-xl border border-dashed px-6 py-8 text-center">
      <h3 className="type-title">Couldn't verify your bank connection</h3>
      <p className="mt-2 max-w-sm type-body text-muted-foreground">
        Your history is still available. Try the account check again before asking a new question.
      </p>
      <Button variant="outline" className="mt-5" onClick={() => void refetchAccounts()}>
        Try again
      </Button>
    </div>
  ) : !hasAccounts ? (
    <div className="flex flex-col items-center rounded-xl border border-dashed px-6 py-8 text-center">
      <h3 className="type-title">Connect a bank to ask a new question</h3>
      <p className="mt-2 max-w-sm type-body text-muted-foreground">
        Your conversation history stays available. The assistant needs financial data before it can
        start another run.
      </p>
      <Button nativeButton={false} className="mt-5" render={<Link to="/settings/connections" />}>
        Connect a bank
      </Button>
    </div>
  ) : null
  const composerOrGate = runGate ?? composer

  const railProps = {
    threads,
    activeId: threadId,
    loading: threadsLoading,
    disabled: stream.isLoading,
    newDisabled: !canStartRun,
    onNew: newChat,
    onSelect: (id: string) => setSearchParams({ thread: id }),
    onDelete: (id: string) => void removeThread(id),
  }

  return (
    <div className="flex h-full w-full gap-6">
      <ThreadRail {...railProps} />

      {/* Mobile: the rail is hidden <md, so history lives in a left drawer. */}
      <div
        data-slot="mobile-chat-toolbar"
        className="absolute top-4 left-2 z-10 flex items-center gap-2 md:hidden"
      >
        <Sheet open={historyOpen} onOpenChange={setHistoryOpen}>
          <SheetTrigger
            render={
              <Button
                variant="ghost"
                size="icon"
                aria-label="Chat history"
                className="text-muted-foreground"
              >
                <PanelLeft className="size-5" />
              </Button>
            }
          />
          <SheetContent side="left" className="w-80 max-w-[85vw] gap-0">
            <SheetTitle className="sr-only">Chat history</SheetTitle>
            <ThreadRail
              {...railProps}
              variant="sheet"
              onNew={() => {
                newChat()
                setHistoryOpen(false)
              }}
              onSelect={(id) => {
                setSearchParams({ thread: id })
                setHistoryOpen(false)
              }}
            />
          </SheetContent>
        </Sheet>
      </div>

      {!hasThread ? (
        <div className="enter-fade flex min-w-0 flex-1 flex-col items-center justify-center gap-8">
          <div className="text-center">
            <h1 className="type-display">
              {greeting}, {firstName}
            </h1>
            {accessLoading ? (
              <Skeleton
                className="mx-auto mt-2 h-7 w-72 max-w-full"
                data-testid="chat-intro-loading"
              />
            ) : (
              <p className="mt-2 type-title font-normal text-muted-foreground">
                {canStartRun
                  ? "What can I help you with today?"
                  : "Your previous conversations are still available."}
              </p>
            )}
          </div>
          <div className="w-full max-w-2xl">
            {composerOrGate}
            {canStartRun && (
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {SUGGESTIONS.map((s) => (
                  <Button
                    key={s}
                    variant="outline"
                    size="sm"
                    className="rounded-full"
                    onClick={() => send(s)}
                  >
                    {s}
                  </Button>
                ))}
              </div>
            )}
          </div>
        </div>
      ) : (
        <div className="flex min-w-0 flex-1 flex-col">
          <div
            ref={scrollRef}
            onScroll={(e) => {
              const el = e.currentTarget
              stickToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 96
            }}
            className="flex-1 overflow-y-auto pt-6 max-md:pt-16"
            data-testid="chat-messages"
          >
            <div className="mx-auto flex w-full max-w-3xl flex-col gap-6">
              {turns.map(({ message: m, stepsBefore, stepsAfter }, i) =>
                m.type === "human" ? (
                  <div
                    key={m.id ?? i}
                    data-role="user"
                    className="max-w-[75%] self-end rounded-2xl rounded-br-md bg-primary px-4 py-2 type-body text-primary-foreground motion-safe:fade-in motion-safe:slide-in-from-bottom-2 motion-safe:animate-in motion-safe:duration-300"
                  >
                    {messageText(m)}
                  </div>
                ) : (
                  <div
                    key={m.id ?? i}
                    data-role="assistant"
                    className="type-body motion-safe:fade-in motion-safe:animate-in motion-safe:duration-300"
                  >
                    {stepsBefore !== undefined && <StepsTimeline steps={stepsBefore} />}
                    <div className="space-y-2.5 [&_a]:underline [&_code]:rounded [&_code]:bg-muted [&_code]:px-1 [&_li]:ml-4 [&_ol]:list-decimal [&_ul]:list-disc">
                      <ReactMarkdown
                        remarkPlugins={[remarkGfm]}
                        components={{ table: TableCard, code: MarkdownCode, pre: MarkdownPre }}
                      >
                        {messageText(m)}
                      </ReactMarkdown>
                    </div>
                    {stepsAfter !== undefined && (
                      <StepsTimeline
                        className="mt-2"
                        steps={stepsAfter}
                        activity={
                          stream.isLoading && i === turns.length - 1 && pendingSteps.length === 0
                            ? activityLabel(stream.messages)
                            : undefined
                        }
                      />
                    )}
                  </div>
                ),
              )}
              {awaitingReply && (
                <div data-role="assistant">
                  <StepsTimeline steps={pendingSteps} activity={activityLabel(stream.messages)} />
                </div>
              )}
              {Boolean(stream.error) && (
                <div data-role="assistant" className="flex items-center gap-2 type-caption">
                  <span aria-hidden>✦</span>
                  <span className="text-destructive">{ERROR_REPLY}</span>
                </div>
              )}
            </div>
          </div>
          <div className="sticky bottom-0 bg-gradient-to-t from-background via-background to-transparent pt-3 pb-[max(1rem,env(safe-area-inset-bottom))]">
            <div className="mx-auto w-full max-w-3xl">{composerOrGate}</div>
          </div>
        </div>
      )}
    </div>
  )
}
