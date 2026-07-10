import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"
import type { ChatStreamEvent, ChatTurn } from "@/lib/api"

let mockUser: { firstName?: string | null } | null = { firstName: "Kelvin" }

vi.mock("@clerk/clerk-react", () => ({
  useUser: () => ({ user: mockUser }),
  useAuth: () => ({ getToken: async () => "test-token" }),
}))

const mockChatStream =
  vi.fn<(messages: ChatTurn[], token: string) => AsyncGenerator<ChatStreamEvent>>()

vi.mock("@/lib/api", () => ({
  apiChatStream: (messages: ChatTurn[], token: string) => mockChatStream(messages, token),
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
      eventsOf([{ type: "text", text: "Here you go." }, { type: "done" }]),
    )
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
    // Input is cleared after sending.
    expect(input).toHaveValue("")
    // Conversation history was sent to the backend.
    expect(mockChatStream).toHaveBeenCalledWith(
      [{ role: "user", content: "How much did I spend?" }],
      "test-token",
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
