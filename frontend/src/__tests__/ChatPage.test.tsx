import type { Message } from "@langchain/langgraph-sdk"
import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

let mockUser: { firstName?: string | null } | null = { firstName: "Kelvin" }

// Stable object identity, like the real Clerk hook — a fresh getToken per
// render would re-trigger every effect that depends on it.
const mockAuth = { getToken: async () => "test-token" }

vi.mock("@clerk/clerk-react", () => ({
  useUser: () => ({ user: mockUser }),
  useAuth: () => mockAuth,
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

import { activityLabel, ChatPage, greetingForHour, visibleMessages } from "@/pages/ChatPage"

function streamStub(overrides: Partial<StreamStub> = {}): StreamStub {
  return { messages: [], isLoading: false, error: undefined, submit: mockSubmit, ...overrides }
}

const TRANSCRIPT: Message[] = [
  { id: "m1", type: "human", content: "How much did I spend in June?" },
  { id: "m2", type: "ai", content: "You spent $1,506.50 in June." },
]

function aThread(id = "t1") {
  return {
    thread_id: id,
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

describe("visibleMessages", () => {
  it("keeps only human and ai turns that carry text", () => {
    const messages: Message[] = [
      { id: "1", type: "human", content: "hi" },
      {
        id: "2",
        type: "ai",
        content: "",
        tool_calls: [{ name: "execute_postgres_sql_query", args: {}, id: "c1" }],
      },
      { id: "3", type: "tool", content: '{"rows": []}', tool_call_id: "c1" },
      { id: "4", type: "ai", content: "All done." },
    ]
    expect(visibleMessages(messages).map((m) => m.id)).toEqual(["1", "4"])
  })
})

describe("activityLabel", () => {
  it("labels the latest tool call", () => {
    const messages: Message[] = [
      { id: "1", type: "human", content: "hi" },
      {
        id: "2",
        type: "ai",
        content: "",
        tool_calls: [{ name: "execute_postgres_sql_query", args: {}, id: "c1" }],
      },
    ]
    expect(activityLabel(messages)).toBe("Querying your financial data…")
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
    mockUser = { firstName: "Kelvin" }
    mockSubmit.mockReset()
    mockUseStream.mockReset()
    mockUseStream.mockReturnValue(streamStub())
    mockSearch.mockReset()
    mockSearch.mockResolvedValue([])
    mockDelete.mockReset()
    mockDelete.mockResolvedValue(undefined)
  })

  it("greets the user by name with a prompt and suggestions", () => {
    render(<ChatPage />)
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/, Kelvin$/)
    expect(screen.getByText("What can I help you with today?")).toBeInTheDocument()
    expect(
      screen.getByRole("button", { name: "How much did I spend last month?" }),
    ).toBeInTheDocument()
    // No message thread before the user sends anything.
    expect(screen.queryByTestId("chat-messages")).not.toBeInTheDocument()
  })

  it("falls back to a generic greeting when the name is missing", () => {
    mockUser = null
    render(<ChatPage />)
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/, there$/)
  })

  it("disables the send button until there is input", async () => {
    render(<ChatPage />)
    const send = screen.getByRole("button", { name: "Send" })
    expect(send).toBeDisabled()
    await userEvent.type(screen.getByLabelText("Message"), "hello")
    expect(send).toBeEnabled()
  })

  it("submits the message to the agent and clears the input", async () => {
    render(<ChatPage />)
    const input = screen.getByLabelText("Message")
    await userEvent.type(input, "How much did I spend?")
    await userEvent.click(screen.getByRole("button", { name: "Send" }))

    expect(mockSubmit).toHaveBeenCalledWith({
      messages: [{ type: "human", content: "How much did I spend?" }],
    })
    expect(input).toHaveValue("")
  })

  it("sends a suggestion when clicked", async () => {
    render(<ChatPage />)
    await userEvent.click(screen.getByRole("button", { name: "Summarize my account balances." }))
    expect(mockSubmit).toHaveBeenCalledWith({
      messages: [{ type: "human", content: "Summarize my account balances." }],
    })
  })

  it("submits on Enter but not on Shift+Enter", async () => {
    render(<ChatPage />)
    const input = screen.getByLabelText("Message")

    await userEvent.type(input, "first{Shift>}{Enter}{/Shift}")
    expect(mockSubmit).not.toHaveBeenCalled()

    await userEvent.type(input, "{Enter}")
    expect(mockSubmit).toHaveBeenCalledTimes(1)
  })

  it("renders the streamed transcript", () => {
    mockUseStream.mockReturnValue(streamStub({ messages: TRANSCRIPT }))
    render(<ChatPage />)

    const thread = screen.getByTestId("chat-messages")
    expect(within(thread).getByText("How much did I spend in June?")).toBeInTheDocument()
    expect(within(thread).getByText("You spent $1,506.50 in June.")).toBeInTheDocument()
  })

  it("renders GFM markdown tables from the assistant", () => {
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
    render(<ChatPage />)

    const thread = screen.getByTestId("chat-messages")
    // Without remark-gfm this renders as raw pipes, not a <table>.
    expect(within(thread).getByRole("table")).toBeInTheDocument()
    expect(within(thread).getByRole("cell", { name: "$1,667.92" })).toBeInTheDocument()
  })

  it("shows a tool activity bubble while the agent works", () => {
    mockUseStream.mockReturnValue(
      streamStub({
        isLoading: true,
        messages: [
          { id: "m1", type: "human", content: "How much did I spend?" },
          {
            id: "m2",
            type: "ai",
            content: "",
            tool_calls: [{ name: "execute_postgres_sql_query", args: {}, id: "c1" }],
          },
        ],
      }),
    )
    render(<ChatPage />)

    const thread = screen.getByTestId("chat-messages")
    expect(within(thread).getByText("Querying your financial data…")).toBeInTheDocument()
  })

  it("shows an error bubble when the stream fails", () => {
    mockUseStream.mockReturnValue(
      streamStub({ messages: TRANSCRIPT.slice(0, 1), error: new Error("boom") }),
    )
    render(<ChatPage />)

    const thread = screen.getByTestId("chat-messages")
    expect(within(thread).getByText(/something went wrong/i)).toBeInTheDocument()
  })

  it("lists recent chats and opens one as the active thread", async () => {
    mockSearch.mockResolvedValue([aThread("t1")])
    render(<ChatPage />)

    const recent = await screen.findByTestId("recent-chats")
    await userEvent.click(within(recent).getByRole("button", { name: "June spending breakdown" }))

    // The stream hook is re-rendered bound to the selected thread.
    await waitFor(() =>
      expect(mockUseStream).toHaveBeenLastCalledWith(expect.objectContaining({ threadId: "t1" })),
    )
  })

  it("deletes a recent chat from the list", async () => {
    mockSearch.mockResolvedValue([aThread("t1")])
    render(<ChatPage />)

    const recent = await screen.findByTestId("recent-chats")
    await userEvent.click(
      within(recent).getByRole("button", { name: "Delete June spending breakdown" }),
    )

    expect(mockDelete).toHaveBeenCalledWith("t1")
    await waitFor(() => expect(screen.queryByTestId("recent-chats")).not.toBeInTheDocument())
  })

  it("refreshes the recent-chats list when a run finishes", async () => {
    render(<ChatPage />)
    await waitFor(() => expect(mockSearch).toHaveBeenCalledTimes(1))

    // Simulate the stream completing: the hook's onFinish must refetch history.
    const options = mockUseStream.mock.calls.at(-1)?.[0] as { onFinish: () => void }
    options.onFinish()
    await waitFor(() => expect(mockSearch).toHaveBeenCalledTimes(2))
  })

  it("starts a fresh thread from the New chat button", async () => {
    mockUseStream.mockReturnValue(streamStub({ messages: TRANSCRIPT }))
    render(<ChatPage />)

    await userEvent.click(screen.getByRole("button", { name: /new chat/i }))
    await waitFor(() =>
      expect(mockUseStream).toHaveBeenLastCalledWith(expect.objectContaining({ threadId: null })),
    )
  })
})
