import type { Message } from "@langchain/langgraph-sdk"
import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter } from "react-router-dom"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { mockEntitlements, resetEntitlements, setFree } from "./entitlementsStub"

let mockUser: { firstName?: string | null } | null = { firstName: "Kelvin" }

// Stable object identity, like the real Clerk hook — a fresh getToken per
// render would re-trigger every effect that depends on it.
const mockAuth = { getToken: async () => "test-token" }

// ChatPage reads /banking/accounts to tell "no bank linked" from "not Pro".
// Default to one linked account so the existing tests describe a usable chat.
const mockFetch = vi.fn()
global.fetch = mockFetch
const ONE_ACCOUNT = { ok: true, status: 200, json: async () => [{ id: "acc_1" }] }

vi.mock("@/hooks/useEntitlements", () => ({
  useEntitlements: () => mockEntitlements,
}))

vi.mock("@clerk/clerk-react", () => ({
  useUser: () => ({ user: mockUser }),
  useAuth: () => mockAuth,
  useClerk: () => ({ signOut: vi.fn() }),
}))

let mockIsMobile = false

vi.mock("@/hooks/use-mobile", () => ({
  useIsMobile: () => mockIsMobile,
}))

interface StreamStub {
  messages: Message[]
  isLoading: boolean
  error?: unknown
  submit: ReturnType<typeof vi.fn>
}

const mockSubmit = vi.fn()
const mockUseStream = vi.fn<(options: Record<string, unknown>) => StreamStub>()

vi.mock("@langchain/langgraph-sdk/react", () => ({
  useStream: (options: Record<string, unknown>) => mockUseStream(options),
}))

const mockSearch = vi.fn()
const mockDelete = vi.fn()

vi.mock("@/lib/agent", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/agent")>()
  return {
    ...actual,
    createAgentClient: () => ({ threads: { search: mockSearch, delete: mockDelete } }),
  }
})

import { activityLabel, ChatPage, greetingForHour, renderableTurns } from "@/pages/ChatPage"

function renderPage(initialEntry = "/") {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <ChatPage />
    </MemoryRouter>,
  )
}

function streamStub(overrides: Partial<StreamStub> = {}): StreamStub {
  return { messages: [], isLoading: false, error: undefined, submit: mockSubmit, ...overrides }
}

const TRANSCRIPT: Message[] = [
  { id: "m1", type: "human", content: "How much did I spend in June?" },
  { id: "m2", type: "ai", content: "You spent $1,506.50 in June." },
]

/** A turn with thinking + tool work behind the answer. */
const WORKED_TRANSCRIPT: Message[] = [
  { id: "1", type: "human", content: "breakdown?" },
  {
    id: "2",
    type: "ai",
    content: [{ type: "thinking", thinking: "I should total June by account." }],
    tool_calls: [
      { name: "execute_postgres_sql_query", args: {}, id: "c1" },
      { name: "execute_postgres_sql_query", args: {}, id: "c2" },
    ],
  },
  { id: "3", type: "tool", content: '{"rows": []}', tool_call_id: "c1" },
  { id: "4", type: "ai", content: "Here's the breakdown." },
]

/** A tool-calling turn whose visible text introduces the work it starts. */
const PREAMBLE_TRANSCRIPT: Message[] = [
  { id: "1", type: "human", content: "Summarize my spending." },
  {
    id: "2",
    type: "ai",
    content: [
      { type: "thinking", thinking: "I should inspect the available date range." },
      { type: "text", text: "I'll orient myself first, then dig into your spending." },
    ],
    tool_calls: [{ name: "execute_postgres_sql_query", args: {}, id: "c1" }],
  },
  { id: "3", type: "tool", content: '{"rows": []}', tool_call_id: "c1" },
  { id: "4", type: "ai", content: "Here's what I found." },
]

function aThread(id = "t1", updatedAt = new Date().toISOString()) {
  return {
    thread_id: id,
    updated_at: updatedAt,
    values: { messages: [{ id: "m1", type: "human", content: "June spending breakdown" }] },
    metadata: { owner: "user_1" },
  }
}

describe("greetingForHour", () => {
  it("returns a greeting for each part of the day", () => {
    expect(greetingForHour(8)).toBe("Good morning")
    expect(greetingForHour(13)).toBe("Good afternoon")
    expect(greetingForHour(20)).toBe("Good evening")
  })
})

describe("renderableTurns", () => {
  it("folds thinking and tool calls into the answer's steps", () => {
    const { turns, pendingSteps } = renderableTurns(WORKED_TRANSCRIPT)
    expect(turns).toHaveLength(2)
    expect(turns[1].stepsBefore).toEqual([
      { id: "t1.s0", kind: "thinking", text: "I should total June by account." },
      {
        id: "t1.s1",
        kind: "tool",
        text: "Querying your financial data",
        tool: "execute_postgres_sql_query",
      },
      {
        id: "t1.s2",
        kind: "tool",
        text: "Querying your financial data",
        tool: "execute_postgres_sql_query",
      },
    ])
    expect(turns[1].stepsAfter).toBeUndefined()
    expect(pendingSteps).toEqual([])
  })

  it("places work introduced by a preamble after that preamble", () => {
    const { turns } = renderableTurns(PREAMBLE_TRANSCRIPT)
    expect(turns[1].stepsBefore).toBeUndefined()
    expect(turns[1].stepsAfter).toEqual([
      {
        id: "t1.s0",
        kind: "thinking",
        text: "I should inspect the available date range.",
      },
      {
        id: "t1.s1",
        kind: "tool",
        text: "Querying your financial data",
        tool: "execute_postgres_sql_query",
      },
    ])
  })

  it("returns in-flight work as pendingSteps until the answer lands", () => {
    const { turns, pendingSteps } = renderableTurns(WORKED_TRANSCRIPT.slice(0, 3))
    expect(turns).toHaveLength(1)
    expect(pendingSteps).toHaveLength(3)
  })

  it("resets steps on each user turn", () => {
    const { turns } = renderableTurns([
      ...WORKED_TRANSCRIPT,
      { id: "5", type: "human", content: "and May?" },
      { id: "6", type: "ai", content: "May was quieter." },
    ])
    expect(turns[3].stepsBefore).toEqual([])
  })
})

describe("activityLabel", () => {
  it("labels the latest tool call", () => {
    expect(activityLabel(WORKED_TRANSCRIPT.slice(0, 2))).toBe("Querying your financial data…")
  })

  it("falls back to thinking before any tool call", () => {
    expect(activityLabel([{ id: "1", type: "human", content: "hi" }])).toBe("Thinking…")
  })

  it("falls back to thinking when the latest ai turn has no tool calls", () => {
    expect(
      activityLabel([
        { id: "1", type: "human", content: "hi" },
        { id: "2", type: "ai", content: "partial answer" },
      ]),
    ).toBe("Thinking…")
  })
})

describe("ChatPage", () => {
  beforeEach(() => {
    resetEntitlements()
    mockFetch.mockReset()
    mockFetch.mockResolvedValue(ONE_ACCOUNT)
    mockUser = { firstName: "Kelvin" }
    mockIsMobile = false
    mockSubmit.mockReset()
    mockUseStream.mockReset()
    mockUseStream.mockReturnValue(streamStub())
    mockSearch.mockReset()
    mockSearch.mockResolvedValue([])
    mockDelete.mockReset()
    mockDelete.mockResolvedValue(undefined)
  })

  it("greets the user by name with a prompt and suggestions", async () => {
    renderPage()
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/, Kelvin$/)
    expect(await screen.findByText("What can I help you with today?")).toBeInTheDocument()
    expect(
      screen.getByRole("button", { name: "How much did I spend last month?" }),
    ).toBeInTheDocument()
    // No message thread before the user sends anything.
    expect(screen.queryByTestId("chat-messages")).not.toBeInTheDocument()
    await waitFor(() => expect(mockSearch).toHaveBeenCalled())
  })

  it("falls back to a generic greeting when the name is missing", async () => {
    mockUser = null
    renderPage()
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/, there$/)
    await waitFor(() => expect(mockSearch).toHaveBeenCalled())
  })

  it("disables the send button until there is input", async () => {
    renderPage()
    const send = await screen.findByRole("button", { name: "Send" })
    expect(send).toBeDisabled()
    await userEvent.type(screen.getByLabelText("Message"), "hello")
    expect(send).toBeEnabled()
  })

  it("submits the message to the agent and clears the input", async () => {
    renderPage()
    const input = await screen.findByLabelText("Message")
    await userEvent.type(input, "How much did I spend?")
    await userEvent.click(screen.getByRole("button", { name: "Send" }))

    expect(mockSubmit).toHaveBeenCalledWith({
      messages: [{ type: "human", content: "How much did I spend?" }],
    })
    expect(input).toHaveValue("")
  })

  it("submits on Enter but not on Shift+Enter", async () => {
    renderPage()
    const input = await screen.findByLabelText("Message")

    await userEvent.type(input, "first{Shift>}{Enter}{/Shift}")
    expect(mockSubmit).not.toHaveBeenCalled()

    await userEvent.type(input, "{Enter}")
    expect(mockSubmit).toHaveBeenCalledTimes(1)
  })

  it("keeps Enter as a newline on mobile — send is the button", async () => {
    mockIsMobile = true
    renderPage()
    const input = await screen.findByLabelText("Message")

    await userEvent.type(input, "line one{Enter}line two")
    expect(mockSubmit).not.toHaveBeenCalled()
    expect(input).toHaveValue("line one\nline two")

    await userEvent.click(screen.getByRole("button", { name: "Send" }))
    expect(mockSubmit).toHaveBeenCalledWith({
      messages: [{ type: "human", content: "line one\nline two" }],
    })
  })

  it("sends a suggestion when clicked", async () => {
    renderPage()
    await userEvent.click(
      await screen.findByRole("button", { name: "Summarize my account balances." }),
    )
    expect(mockSubmit).toHaveBeenCalledWith({
      messages: [{ type: "human", content: "Summarize my account balances." }],
    })
  })

  it("opens the thread from the URL so a refresh stays in the conversation", async () => {
    renderPage("/?thread=t42")
    await waitFor(() =>
      expect(mockUseStream).toHaveBeenLastCalledWith(expect.objectContaining({ threadId: "t42" })),
    )
    // Thread view, not the greeting.
    expect(screen.queryByText("What can I help you with today?")).not.toBeInTheDocument()
  })

  it("puts a freshly minted thread id into the URL", async () => {
    renderPage()
    const options = mockUseStream.mock.calls.at(-1)?.[0] as { onThreadId: (id: string) => void }
    options.onThreadId("t-new")
    await waitFor(() =>
      expect(mockUseStream).toHaveBeenLastCalledWith(
        expect.objectContaining({ threadId: "t-new" }),
      ),
    )
  })

  it("loads the thread list scoped to the user (no env filter)", async () => {
    renderPage()
    await waitFor(() => expect(mockSearch).toHaveBeenCalledWith({ limit: 30 }))
  })

  it("renders the transcript with a collapsed steps disclosure per answer", async () => {
    mockUseStream.mockReturnValue(streamStub({ messages: WORKED_TRANSCRIPT }))
    renderPage()

    const thread = screen.getByTestId("chat-messages")
    expect(within(thread).getByText("Here's the breakdown.")).toBeInTheDocument()
    const disclosure = within(thread).getByRole("button", { name: /Done · 2 queries/ })
    const answer = within(thread).getByText("Here's the breakdown.")
    expect(
      disclosure.compareDocumentPosition(answer) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
    expect(disclosure).toHaveAttribute("aria-expanded", "false")
    // Steps stay mounted (the collapse animates) but are hidden from
    // assistive tech and visually collapsed until expanded.
    const body = thread.querySelector('[data-slot="steps-body"]')
    expect(body).toHaveAttribute("aria-hidden", "true")
    expect(body).toHaveAttribute("data-state", "closed")

    await userEvent.click(disclosure)
    expect(body).toHaveAttribute("aria-hidden", "false")
    expect(body).toHaveAttribute("data-state", "open")
    expect(within(thread).getByText("I should total June by account.")).toBeInTheDocument()
    expect(within(thread).getAllByText("Querying your financial data")).toHaveLength(2)
  })

  it("renders a preamble before the action group it introduces", async () => {
    mockUseStream.mockReturnValue(streamStub({ messages: PREAMBLE_TRANSCRIPT }))
    renderPage()

    const preamble = screen.getByText("I'll orient myself first, then dig into your spending.")
    const assistantTurn = preamble.closest('[data-role="assistant"]')
    expect(assistantTurn).not.toBeNull()
    const disclosure = within(assistantTurn as HTMLElement).getByRole("button", {
      name: /Done · 1 query/,
    })
    expect(
      preamble.compareDocumentPosition(disclosure) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
    await waitFor(() => expect(mockSearch).toHaveBeenCalled())
  })

  it("shows plain Done for answers without tool work", async () => {
    mockUseStream.mockReturnValue(streamStub({ messages: TRANSCRIPT }))
    renderPage()
    expect(screen.getByRole("button", { name: "Done" })).toBeInTheDocument()
    await waitFor(() => expect(mockSearch).toHaveBeenCalled())
  })

  it("streams the in-flight steps expanded with a pulsing activity label", async () => {
    mockUseStream.mockReturnValue(
      streamStub({ isLoading: true, messages: WORKED_TRANSCRIPT.slice(0, 3) }),
    )
    renderPage()

    const thread = screen.getByTestId("chat-messages")
    // Live steps are visible without any disclosure to click.
    expect(within(thread).getByText("I should total June by account.")).toBeInTheDocument()
    expect(within(thread).getByText("Querying your financial data…")).toBeInTheDocument()
    expect(within(thread).queryByRole("button", { name: /Done/ })).not.toBeInTheDocument()
    await waitFor(() => expect(mockSearch).toHaveBeenCalled())
  })

  it("renders chart blocks from the assistant as themed figures", async () => {
    const spec = JSON.stringify({
      type: "bar",
      xKey: "category",
      series: [{ key: "total" }],
      data: [{ category: "housing", total: 1500 }],
    })
    mockUseStream.mockReturnValue(
      streamStub({
        messages: [
          { id: "m1", type: "human", content: "chart it" },
          { id: "m2", type: "ai", content: `Here you go:\n\n\`\`\`chart\n${spec}\n\`\`\`\n` },
        ],
      }),
    )
    renderPage()
    const thread = screen.getByTestId("chat-messages")
    expect(thread.querySelector('[data-slot="chart-block"]')).toBeInTheDocument()
    // Plain code blocks still render as code.
    await waitFor(() => expect(mockSearch).toHaveBeenCalled())
  })

  it("renders plain fenced code blocks as code, not charts", async () => {
    mockUseStream.mockReturnValue(
      streamStub({
        messages: [
          { id: "m1", type: "human", content: "show sql" },
          { id: "m2", type: "ai", content: "```sql\nSELECT 1\n```\n" },
        ],
      }),
    )
    renderPage()
    const thread = screen.getByTestId("chat-messages")
    expect(thread.querySelector("pre > code")).toHaveTextContent("SELECT 1")
    expect(thread.querySelector('[data-slot="chart-block"]')).not.toBeInTheDocument()
    await waitFor(() => expect(mockSearch).toHaveBeenCalled())
  })

  it("renders GFM tables from the assistant as data cards", async () => {
    mockUseStream.mockReturnValue(
      streamStub({
        messages: [
          { id: "m1", type: "human", content: "breakdown by type" },
          {
            id: "m2",
            type: "ai",
            content: "| Type | Spent |\n|------|------|\n| ACH | $1,667.92 |\n",
          },
        ],
      }),
    )
    renderPage()

    const thread = screen.getByTestId("chat-messages")
    // Without remark-gfm this renders as raw pipes, not a <table>.
    expect(within(thread).getByRole("table")).toBeInTheDocument()
    const cell = within(thread).getByRole("cell", { name: "$1,667.92" })
    // The table card right-aligns numeric columns with tabular figures.
    expect(cell).toHaveClass("text-right", "numeric")
    expect(within(thread).getByRole("button", { name: "Copy table" })).toBeInTheDocument()
    await waitFor(() => expect(mockSearch).toHaveBeenCalled())
  })

  it("shows an error line when the stream fails", async () => {
    mockUseStream.mockReturnValue(
      streamStub({ messages: TRANSCRIPT.slice(0, 1), error: new Error("boom") }),
    )
    renderPage()

    const thread = screen.getByTestId("chat-messages")
    expect(within(thread).getByText(/something went wrong/i)).toBeInTheDocument()
    await waitFor(() => expect(mockSearch).toHaveBeenCalled())
  })

  it("lists threads in the rail and opens one as the active thread", async () => {
    mockSearch.mockResolvedValue([aThread("t1")])
    renderPage()

    const rail = await screen.findByTestId("thread-rail")
    await userEvent.click(within(rail).getByRole("button", { name: "June spending breakdown" }))

    // The stream hook is re-rendered bound to the selected thread (via URL).
    await waitFor(() =>
      expect(mockUseStream).toHaveBeenLastCalledWith(expect.objectContaining({ threadId: "t1" })),
    )
  })

  it("deletes a thread from the rail", async () => {
    mockSearch.mockResolvedValue([aThread("t1")])
    renderPage()

    const rail = await screen.findByTestId("thread-rail")
    await userEvent.click(
      within(rail).getByRole("button", { name: "Delete June spending breakdown" }),
    )

    expect(mockDelete).toHaveBeenCalledWith("t1")
    await waitFor(() =>
      expect(
        within(rail).queryByRole("button", { name: "June spending breakdown" }),
      ).not.toBeInTheDocument(),
    )
  })

  it("shows an empty-state hint once the thread list has loaded", async () => {
    renderPage()
    expect(await screen.findByText("Your conversations will appear here.")).toBeInTheDocument()
    expect(screen.queryByTestId("thread-rail-loading")).not.toBeInTheDocument()
  })

  it("shows loading skeletons while the thread list fetches", async () => {
    let resolveSearch: (v: unknown[]) => void = () => {}
    mockSearch.mockReturnValue(
      new Promise((resolve) => {
        resolveSearch = resolve
      }),
    )
    renderPage()
    expect(screen.getByTestId("thread-rail-loading")).toBeInTheDocument()

    resolveSearch([aThread("t1")])
    const rail = screen.getByTestId("thread-rail")
    expect(
      await within(rail).findByRole("button", { name: "June spending breakdown" }),
    ).toBeInTheDocument()
    expect(screen.queryByTestId("thread-rail-loading")).not.toBeInTheDocument()
  })

  it("opens chat history in a drawer and selects a thread from it", async () => {
    mockSearch.mockResolvedValue([aThread("t1")])
    renderPage()

    await userEvent.click(screen.getByRole("button", { name: "Chat history" }))
    const drawer = await screen.findByTestId("thread-rail-sheet")
    await userEvent.click(within(drawer).getByRole("button", { name: "June spending breakdown" }))

    // Selecting navigates to the thread and closes the drawer.
    await waitFor(() =>
      expect(mockUseStream).toHaveBeenLastCalledWith(expect.objectContaining({ threadId: "t1" })),
    )
    await waitFor(() => expect(screen.queryByTestId("thread-rail-sheet")).not.toBeInTheDocument())
  })

  it("starts a new chat from the drawer and closes it", async () => {
    mockUseStream.mockReturnValue(streamStub({ messages: TRANSCRIPT }))
    renderPage("/?thread=t1")

    await userEvent.click(screen.getByRole("button", { name: "Chat history" }))
    const drawer = await screen.findByTestId("thread-rail-sheet")
    const drawerNewChat = within(drawer).getByRole("button", { name: "New chat" })
    await waitFor(() => expect(drawerNewChat).toBeEnabled())
    await userEvent.click(drawerNewChat)

    await waitFor(() =>
      expect(mockUseStream).toHaveBeenLastCalledWith(expect.objectContaining({ threadId: null })),
    )
    await waitFor(() => expect(screen.queryByTestId("thread-rail-sheet")).not.toBeInTheDocument())
  })

  it("refreshes the thread list when a run finishes", async () => {
    renderPage()
    await waitFor(() => expect(mockSearch).toHaveBeenCalledTimes(1))

    // Simulate the stream completing: the hook's onFinish must refetch history.
    const options = mockUseStream.mock.calls.at(-1)?.[0] as { onFinish: () => void }
    options.onFinish()
    await waitFor(() => expect(mockSearch).toHaveBeenCalledTimes(2))
  })

  it("starts a fresh thread from the New chat button", async () => {
    mockUseStream.mockReturnValue(streamStub({ messages: TRANSCRIPT }))
    renderPage("/?thread=t1")

    const newChat = screen.getByRole("button", { name: /new chat/i })
    await waitFor(() => expect(newChat).toBeEnabled())
    await userEvent.click(newChat)
    await waitFor(() =>
      expect(mockUseStream).toHaveBeenLastCalledWith(expect.objectContaining({ threadId: null })),
    )
  })
})

describe("ChatPage plan gating", () => {
  beforeEach(() => {
    resetEntitlements()
    mockFetch.mockReset()
    mockFetch.mockResolvedValue(ONE_ACCOUNT)
    mockUser = { firstName: "Kelvin" }
    mockUseStream.mockReturnValue(streamStub())
    mockSearch.mockResolvedValue([])
  })

  it("shows the paywall instead of the composer to a free user", async () => {
    setFree()
    renderPage()

    expect(await screen.findByText(/finance assistant is a Pro feature/i)).toBeInTheDocument()
    expect(screen.getAllByText(/previous conversations are still available/i)).not.toHaveLength(0)
    expect(screen.queryByRole("textbox", { name: "Message" })).not.toBeInTheDocument()
  })

  it("keeps an expired user's existing transcript readable and deletable", async () => {
    setFree()
    mockUseStream.mockReturnValue(streamStub({ messages: TRANSCRIPT }))
    mockSearch.mockResolvedValue([aThread("t1")])
    renderPage("/?thread=t1")

    expect(await screen.findByText("You spent $1,506.50 in June.")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Delete June spending breakdown" })).toBeEnabled()
    expect(screen.queryByRole("textbox", { name: "Message" })).not.toBeInTheDocument()
  })

  it("offers the trial to a never-trialed user", async () => {
    setFree({ canStartTrial: true })
    renderPage()

    expect(await screen.findByRole("button", { name: "Start free trial" })).toBeInTheDocument()
  })

  it("blocks the composer while the plan is still loading", () => {
    setFree({ isLoaded: false })
    renderPage()

    expect(screen.queryByText(/finance assistant is a Pro feature/i)).not.toBeInTheDocument()
    expect(screen.getByTestId("chat-access-loading")).toBeInTheDocument()
    expect(screen.getByTestId("chat-intro-loading")).toBeInTheDocument()
    expect(screen.queryByText("What can I help you with today?")).not.toBeInTheDocument()
    expect(
      screen.queryByText(/previous conversations are still available/i),
    ).not.toBeInTheDocument()
    expect(screen.queryByRole("textbox", { name: "Message" })).not.toBeInTheDocument()
  })
})

describe("ChatPage bank requirement", () => {
  beforeEach(() => {
    resetEntitlements()
    mockFetch.mockReset()
    mockUser = { firstName: "Kelvin" }
    mockUseStream.mockReturnValue(streamStub())
    mockSearch.mockResolvedValue([])
  })

  it("asks a Pro user with no linked bank to connect one", async () => {
    mockFetch.mockResolvedValue({ ok: true, status: 200, json: async () => [] })
    renderPage()

    expect(await screen.findByText(/Connect a bank to ask a new question/i)).toBeInTheDocument()
    expect(screen.queryByRole("textbox", { name: "Message" })).not.toBeInTheDocument()
  })

  it("keeps history readable after the last bank is disconnected", async () => {
    mockFetch.mockResolvedValue({ ok: true, status: 200, json: async () => [] })
    mockUseStream.mockReturnValue(streamStub({ messages: TRANSCRIPT }))
    renderPage("/?thread=t1")

    expect(await screen.findByText("You spent $1,506.50 in June.")).toBeInTheDocument()
    expect(screen.getByText(/Connect a bank to ask a new question/i)).toBeInTheDocument()
    expect(screen.queryByRole("textbox", { name: "Message" })).not.toBeInTheDocument()
  })

  it("offers upgrading, not linking, when the user is not Pro", async () => {
    /** The two states are different actions and must not be confused. */
    setFree()
    mockFetch.mockResolvedValue({ ok: true, status: 200, json: async () => [] })
    renderPage()

    expect(await screen.findByText(/finance assistant is a Pro feature/i)).toBeInTheDocument()
    expect(screen.queryByText(/Connect a bank to ask a new question/i)).not.toBeInTheDocument()
  })

  it("shows the composer once a bank is linked", async () => {
    mockFetch.mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => [{ id: "acc_1" }],
    })
    renderPage()

    expect(await screen.findByRole("textbox", { name: "Message" })).toBeInTheDocument()
  })

  it("blocks the composer while accounts are still loading", () => {
    mockFetch.mockReturnValue(new Promise(() => {}))
    renderPage()

    expect(screen.queryByText(/Connect a bank to ask a new question/i)).not.toBeInTheDocument()
    expect(screen.getByTestId("chat-access-loading")).toBeInTheDocument()
    expect(screen.getByTestId("chat-intro-loading")).toBeInTheDocument()
    expect(screen.queryByText("What can I help you with today?")).not.toBeInTheDocument()
    expect(
      screen.queryByText(/previous conversations are still available/i),
    ).not.toBeInTheDocument()
    expect(screen.queryByRole("textbox", { name: "Message" })).not.toBeInTheDocument()
  })
})
