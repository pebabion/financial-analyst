import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"
import type { ChatStreamEvent, ConversationDetail, ConversationSummary } from "@/lib/api"

let mockUser: { firstName?: string | null } | null = { firstName: "Kelvin" }

// Stable object identity, like the real Clerk hook — a fresh getToken per
// render would re-trigger every effect that depends on it.
const mockAuth = { getToken: async () => "test-token" }

vi.mock("@clerk/clerk-react", () => ({
  useUser: () => ({ user: mockUser }),
  useAuth: () => mockAuth,
}))

const mockChatStream =
  vi.fn<
    (
      message: string,
      conversationId: string | null,
      token: string,
    ) => AsyncGenerator<ChatStreamEvent>
  >()
const mockListConversations = vi.fn<() => Promise<ConversationSummary[]>>()
const mockGetConversation = vi.fn<(id: string) => Promise<ConversationDetail>>()
const mockDeleteConversation = vi.fn<(id: string) => Promise<void>>()

vi.mock("@/lib/api", () => ({
  apiChatStream: (message: string, conversationId: string | null, token: string) =>
    mockChatStream(message, conversationId, token),
  apiListConversations: () => mockListConversations(),
  apiGetConversation: (id: string) => mockGetConversation(id),
  apiDeleteConversation: (id: string) => mockDeleteConversation(id),
}))

import { ChatPage, greetingForHour } from "@/pages/ChatPage"

async function* eventsOf(events: ChatStreamEvent[]): AsyncGenerator<ChatStreamEvent> {
  for (const event of events) {
    yield event
  }
}

describe("greetingForHour", () => {
  it("returns a greeting for each part of the day", () => {
    expect(greetingForHour(8)).toBe("Good morning")
    expect(greetingForHour(13)).toBe("Good afternoon")
    expect(greetingForHour(20)).toBe("Good evening")
  })
})

describe("ChatPage", () => {
  beforeEach(() => {
    mockUser = { firstName: "Kelvin" }
    mockChatStream.mockReset()
    mockChatStream.mockReturnValue(
      eventsOf([
        { type: "conversation", id: "conv-1" },
        { type: "text", text: "Here you go." },
        { type: "done" },
      ]),
    )
    mockListConversations.mockReset()
    mockListConversations.mockResolvedValue([])
    mockGetConversation.mockReset()
    mockDeleteConversation.mockReset()
    mockDeleteConversation.mockResolvedValue(undefined)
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

  it("appends the user message and streams the assistant reply", async () => {
    mockChatStream.mockReturnValue(
      eventsOf([
        { type: "conversation", id: "conv-1" },
        { type: "tool_use", name: "summarize_spending" },
        { type: "text", text: "You spent " },
        { type: "text", text: "$1,506.50 in June." },
        { type: "done" },
      ]),
    )
    render(<ChatPage />)
    const input = screen.getByLabelText("Message")
    await userEvent.type(input, "How much did I spend?")
    await userEvent.click(screen.getByRole("button", { name: "Send" }))

    const thread = screen.getByTestId("chat-messages")
    expect(within(thread).getByText("How much did I spend?")).toBeInTheDocument()
    expect(await within(thread).findByText("You spent $1,506.50 in June.")).toBeInTheDocument()
    // Input is cleared after sending (re-query: the layout swap remounts the textarea).
    expect(screen.getByLabelText("Message")).toHaveValue("")
    // Only the new message is sent; no conversation exists yet.
    expect(mockChatStream).toHaveBeenCalledWith("How much did I spend?", null, "test-token")
  })

  it("continues the conversation the server assigned on follow-ups", async () => {
    render(<ChatPage />)
    await userEvent.type(screen.getByLabelText("Message"), "How much did I spend?")
    await userEvent.click(screen.getByRole("button", { name: "Send" }))
    const thread = screen.getByTestId("chat-messages")
    await within(thread).findByText("Here you go.")

    await userEvent.type(screen.getByLabelText("Message"), "And in May?")
    await userEvent.click(screen.getByRole("button", { name: "Send" }))
    await waitFor(() =>
      expect(mockChatStream).toHaveBeenLastCalledWith("And in May?", "conv-1", "test-token"),
    )
  })

  it("lists recent chats and opens one with its transcript", async () => {
    mockListConversations.mockResolvedValue([
      { id: "conv-9", title: "June spending", updated_at: "2026-07-09T10:00:00Z" },
    ])
    mockGetConversation.mockResolvedValue({
      id: "conv-9",
      title: "June spending",
      updated_at: "2026-07-09T10:00:00Z",
      messages: [
        { role: "user", content: "How much did I spend in June?" },
        { role: "assistant", content: "You spent $1,506.50 in June." },
      ],
    })
    render(<ChatPage />)

    const recent = await screen.findByTestId("recent-chats")
    await userEvent.click(within(recent).getByRole("button", { name: "June spending" }))

    const thread = await screen.findByTestId("chat-messages")
    expect(within(thread).getByText("How much did I spend in June?")).toBeInTheDocument()
    expect(within(thread).getByText("You spent $1,506.50 in June.")).toBeInTheDocument()

    // A follow-up goes to the opened conversation's thread.
    await userEvent.type(screen.getByLabelText("Message"), "And in May?")
    await userEvent.click(screen.getByRole("button", { name: "Send" }))
    await waitFor(() =>
      expect(mockChatStream).toHaveBeenCalledWith("And in May?", "conv-9", "test-token"),
    )
  })

  it("deletes a recent chat from the list", async () => {
    mockListConversations.mockResolvedValue([
      { id: "conv-9", title: "June spending", updated_at: "2026-07-09T10:00:00Z" },
    ])
    render(<ChatPage />)

    const recent = await screen.findByTestId("recent-chats")
    await userEvent.click(within(recent).getByRole("button", { name: "Delete June spending" }))

    expect(mockDeleteConversation).toHaveBeenCalledWith("conv-9")
    await waitFor(() => expect(screen.queryByTestId("recent-chats")).not.toBeInTheDocument())
  })

  it("starts a fresh thread from the New chat button", async () => {
    render(<ChatPage />)
    await userEvent.type(screen.getByLabelText("Message"), "hi")
    await userEvent.click(screen.getByRole("button", { name: "Send" }))
    const thread = screen.getByTestId("chat-messages")
    await within(thread).findByText("Here you go.")

    await userEvent.click(screen.getByRole("button", { name: /new chat/i }))
    expect(screen.queryByTestId("chat-messages")).not.toBeInTheDocument()

    // The next message starts a new server-side conversation.
    await userEvent.type(screen.getByLabelText("Message"), "hello again")
    await userEvent.click(screen.getByRole("button", { name: "Send" }))
    await waitFor(() =>
      expect(mockChatStream).toHaveBeenLastCalledWith("hello again", null, "test-token"),
    )
  })

  it("renders GFM markdown tables from the assistant", async () => {
    mockChatStream.mockReturnValue(
      eventsOf([
        {
          type: "text",
          text: "| Type | Spent |\n|------|------|\n| ACH | $1,667.92 |\n",
        },
        { type: "done" },
      ]),
    )
    render(<ChatPage />)
    await userEvent.type(screen.getByLabelText("Message"), "breakdown by type")
    await userEvent.click(screen.getByRole("button", { name: "Send" }))

    const thread = screen.getByTestId("chat-messages")
    // Without remark-gfm this renders as raw pipes, not a <table>.
    expect(await within(thread).findByRole("table")).toBeInTheDocument()
    expect(within(thread).getByRole("cell", { name: "$1,667.92" })).toBeInTheDocument()
  })

  it("shows an error bubble when the stream fails", async () => {
    mockChatStream.mockImplementation(() => {
      throw new Error("network down")
    })
    render(<ChatPage />)
    await userEvent.type(screen.getByLabelText("Message"), "hi")
    await userEvent.click(screen.getByRole("button", { name: "Send" }))

    const thread = screen.getByTestId("chat-messages")
    expect(await within(thread).findByText(/something went wrong/i)).toBeInTheDocument()
  })

  it("renders server error events in the reply bubble", async () => {
    mockChatStream.mockReturnValue(
      eventsOf([{ type: "error", message: "The assistant is unavailable." }, { type: "done" }]),
    )
    render(<ChatPage />)
    await userEvent.type(screen.getByLabelText("Message"), "hi")
    await userEvent.click(screen.getByRole("button", { name: "Send" }))

    const thread = screen.getByTestId("chat-messages")
    expect(await within(thread).findByText("The assistant is unavailable.")).toBeInTheDocument()
  })

  it("sends a suggestion when clicked", async () => {
    render(<ChatPage />)
    await userEvent.click(screen.getByRole("button", { name: "Summarize my account balances." }))
    const thread = screen.getByTestId("chat-messages")
    expect(within(thread).getByText("Summarize my account balances.")).toBeInTheDocument()
    expect(await within(thread).findByText("Here you go.")).toBeInTheDocument()
  })

  it("submits on Enter but not on Shift+Enter", async () => {
    render(<ChatPage />)
    const input = screen.getByLabelText("Message")

    await userEvent.type(input, "first{Shift>}{Enter}{/Shift}")
    // Shift+Enter inserts a newline instead of sending — no thread yet.
    expect(screen.queryByTestId("chat-messages")).not.toBeInTheDocument()

    await userEvent.type(input, "{Enter}")
    expect(screen.getByTestId("chat-messages")).toBeInTheDocument()
  })
})
