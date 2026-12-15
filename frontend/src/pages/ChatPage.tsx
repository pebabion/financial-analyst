import { useAuth, useUser } from "@clerk/clerk-react"
import type { Message, Thread } from "@langchain/langgraph-sdk"
import { useStream } from "@langchain/langgraph-sdk/react"
import {
  ArrowUp,
  CalendarClock,
  Landmark,
  type LucideIcon,
  Receipt,
  TrendingUp,
  TriangleAlert,
  Wallet,
} from "lucide-react"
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
import { HomeSnapshot } from "@/components/chat/HomeSnapshot"
import {
  type Step,
  StepsTimeline,
  toolActivityLabel,
  toolStepLabel,
} from "@/components/chat/StepsTimeline"
import { TableCard } from "@/components/chat/TableCard"
import { ThreadList } from "@/components/chat/ThreadList"
import { EmptyState } from "@/components/EmptyState"
import { RailSection } from "@/components/shell/rail-slot"
import { UpgradePrompt } from "@/components/UpgradePrompt"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { useIsMobile } from "@/hooks/use-mobile"
import { useApi } from "@/hooks/useApi"
import { useEntitlements } from "@/hooks/useEntitlements"
import { usePageTitle } from "@/hooks/usePageTitle"
import {
  conversationTitle,
  createAgentClient,
  FINANCE_ASSISTANT_ID,
  messageText,
  thinkingTexts,
} from "@/lib/agent"
import { cn } from "@/lib/utils"
import type { Account, Balance } from "@/types/banking"

const SUGGESTIONS: { text: string; icon: LucideIcon }[] = [
  { text: "How much did I spend last month?", icon: Receipt },
  { text: "How has my net worth changed over time?", icon: TrendingUp },
  { text: "What's safe to spend before my next paycheck?", icon: CalendarClock },
  { text: "Summarize my account balances.", icon: Wallet },
]

/**
 * Typography for the assistant's markdown. Headings step *up* from the 16px
 * body: h3 used to be set at 14px, so a section title inside an answer was
 * smaller than the paragraph under it. Lists hang inside the measure and get
 * the same line spacing as paragraphs.
 */
const PROSE =
  "space-y-3 [&_a]:text-primary [&_a]:underline [&_a]:underline-offset-2 [&_blockquote]:border-l-2 [&_blockquote]:pl-4 [&_blockquote]:text-muted-foreground [&_code]:rounded [&_code]:bg-muted [&_code]:px-1 [&_code]:py-0.5 [&_code]:text-[0.875em] [&_h1]:mt-6 [&_h1]:type-heading [&_h2]:mt-6 [&_h2]:type-heading [&_h3]:mt-5 [&_h3]:font-semibold [&_hr]:my-5 [&_li]:pl-1 [&_ol]:list-decimal [&_ol]:space-y-1.5 [&_ol]:pl-5 [&_strong]:font-semibold [&_ul]:list-disc [&_ul]:space-y-1.5 [&_ul]:pl-5 [&_ul]:marker:text-muted-foreground [&>*:first-child]:mt-0"

/** The surface a gate takes when it stands where the composer would be. */
const GATE_PANEL = "rounded-2xl border bg-card shadow-card"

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
  } = useApi<Account[]>(isPro ? "/banking/accounts" : null)
  // Only for the home snapshot; the chat works without it.
  const { data: balances } = useApi<Balance[]>(isPro ? "/banking/balances" : null)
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
    // Without this the SDK cancels the run when the page goes away, and a
    // refresh mid-answer reloads a dead thread. With it the run keeps going
    // on the server, its id is kept in sessionStorage, and the hook rejoins
    // the stream on mount.
    reconnectOnMount: true,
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

  // Also re-runs when the agent names the thread mid-run (the title arrives
  // in stream values), so the sidebar shows it without waiting for the answer.
  const generatedTitle = (stream.values as { title?: string } | undefined)?.title
  // biome-ignore lint/correctness/useExhaustiveDependencies: generatedTitle is the trigger
  useEffect(() => {
    void refreshThreads()
  }, [refreshThreads, generatedTitle])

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

  // Tab title tracks the open conversation (its generated title, or its first
  // message until that exists), so multiple chat tabs are tellable apart; the
  // empty screen just shows the app name.
  usePageTitle(hasThread ? conversationTitle(stream.values) : null)

  const composer = (
    <form
      className="rounded-3xl border border-input bg-card shadow-raised transition-[box-shadow,border-color] motion-fast focus-within:border-ring/70 focus-within:ring-4 focus-within:ring-ring/15"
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
        rows={2}
        aria-label="Message"
        className="block max-h-60 min-h-[3.25rem] w-full field-sizing-content resize-none bg-transparent px-5 pt-4 type-body-lg outline-none placeholder:text-muted-foreground"
      />
      {/* There used to be an "Add attachment" button here wired to nothing. A
       * control that does nothing is worse than no control. */}
      <div className="flex items-center justify-between gap-3 py-2.5 pr-3 pl-5">
        {/* Hidden on touch, where Enter inserts a newline. */}
        <span className="hidden type-caption md:block">
          <kbd className="font-sans">Enter</kbd> to send ·{" "}
          <kbd className="font-sans">Shift + Enter</kbd> for a new line
        </span>
        <span className="md:hidden" />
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
      className={cn("flex flex-col gap-3 px-6 py-8", GATE_PANEL)}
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
    <EmptyState
      icon={TriangleAlert}
      title="Couldn't verify your bank connection"
      description="Your history is still available. Try the account check again before asking a new question."
      action={
        <Button variant="outline" onClick={() => void refetchAccounts()}>
          Try again
        </Button>
      }
      className={GATE_PANEL}
    />
  ) : !hasAccounts ? (
    <EmptyState
      icon={Landmark}
      title="Connect a bank to ask a new question"
      description="Your conversation history stays available. The assistant needs financial data before it can start another run."
      action={
        <Button nativeButton={false} render={<Link to="/settings/connections" />}>
          Connect a bank
        </Button>
      }
      className={GATE_PANEL}
    />
  ) : null
  const composerOrGate = runGate ?? composer

  const rail = (
    <RailSection>
      <ThreadList
        threads={threads}
        activeId={threadId}
        loading={threadsLoading}
        disabled={stream.isLoading}
        newDisabled={!canStartRun}
        onNew={newChat}
        onSelect={(id) => setSearchParams({ thread: id })}
        onDelete={(id) => void removeThread(id)}
      />
    </RailSection>
  )

  if (!hasThread) {
    return (
      <div className="relative flex h-full min-h-0 flex-col">
        {rail}
        {/* One soft wash of the accent behind the greeting. It gives the first
         * screen a light source without putting a coloured surface next to a
         * figure, and it is decoration only: nothing depends on seeing it. */}
        <div
          aria-hidden
          className="pointer-events-none absolute inset-x-0 top-0 h-[28rem] bg-[radial-gradient(60%_100%_at_50%_0%,var(--brand)_0%,transparent_70%)] opacity-[0.07] dark:opacity-[0.11]"
        />
        <div className="enter-fade relative flex min-h-0 flex-1 flex-col items-center overflow-y-auto px-4 py-10">
          {/* my-auto, not justify-center: a centred column taller than the
           * viewport would have its top cut off above the scroll origin. */}
          <div className="my-auto w-full max-w-2xl">
            <div className="text-center">
              <h1 className="type-display text-balance font-[560]">
                {greeting}, {firstName}
              </h1>
              {accessLoading ? (
                <Skeleton
                  className="mx-auto mt-3 h-6 w-72 max-w-full"
                  data-testid="chat-intro-loading"
                />
              ) : (
                <p className="mt-2.5 type-body-lg text-muted-foreground">
                  {canStartRun
                    ? "Ask anything about your accounts, spending, or what's safe to spend."
                    : "Your previous conversations are still available."}
                </p>
              )}
            </div>
            <div className="mt-8">{composerOrGate}</div>
            {canStartRun && (
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {SUGGESTIONS.map(({ text, icon: Icon }) => (
                  <button
                    key={text}
                    type="button"
                    onClick={() => send(text)}
                    className="group flex items-center gap-2 rounded-full border bg-card/60 px-3.5 py-2 type-body text-muted-foreground outline-none transition-colors motion-fast hover:border-ring/50 hover:bg-card hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    <Icon
                      aria-hidden
                      className="size-3.5 shrink-0 transition-colors motion-fast group-hover:text-primary"
                    />
                    {text}
                  </button>
                ))}
              </div>
            )}
            {canStartRun && accounts && balances && (
              <HomeSnapshot accounts={accounts} balances={balances} className="mt-10" />
            )}
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      {rail}
      <div
        ref={scrollRef}
        onScroll={(e) => {
          const el = e.currentTarget
          stickToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 96
        }}
        className="min-h-0 flex-1 overflow-y-auto px-4 pt-6 sm:px-6"
        data-testid="chat-messages"
      >
        <div className="mx-auto flex w-full max-w-3xl flex-col gap-6">
          {turns.map(({ message: m, stepsBefore, stepsAfter }, i) =>
            m.type === "human" ? (
              <div
                key={m.id ?? i}
                data-role="user"
                className="max-w-[75%] self-end rounded-2xl rounded-br-md border bg-card px-4 py-2.5 type-body-lg text-card-foreground shadow-card motion-safe:fade-in motion-safe:slide-in-from-bottom-2 motion-safe:animate-in motion-safe:duration-300"
              >
                {messageText(m)}
              </div>
            ) : (
              <div
                key={m.id ?? i}
                data-role="assistant"
                className="type-body-lg motion-safe:fade-in motion-safe:animate-in motion-safe:duration-300"
              >
                {stepsBefore !== undefined && <StepsTimeline steps={stepsBefore} />}
                <div className={PROSE}>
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
      <div className="shrink-0 bg-gradient-to-t from-background via-background to-transparent px-4 pt-3 pb-[max(1rem,env(safe-area-inset-bottom))] sm:px-6">
        <div className="mx-auto w-full max-w-3xl">{composerOrGate}</div>
      </div>
    </div>
  )
}
