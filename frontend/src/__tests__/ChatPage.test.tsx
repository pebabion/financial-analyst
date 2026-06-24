import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"

import { ChatPage } from "@/pages/ChatPage"

describe("ChatPage", () => {
  it("renders the empty state with prompt suggestions", () => {
    render(<ChatPage />)
    expect(
      screen.getByRole("heading", { level: 1, name: "Chat about your finances" }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole("button", { name: "How much did I spend last month?" }),
    ).toBeInTheDocument()
    // No message thread before the user sends anything.
    expect(screen.queryByTestId("chat-messages")).not.toBeInTheDocument()
  })

  it("disables the send button until there is input", async () => {
    render(<ChatPage />)
    const send = screen.getByRole("button", { name: "Send" })
    expect(send).toBeDisabled()
    await userEvent.type(screen.getByLabelText("Message"), "hello")
    expect(send).toBeEnabled()
  })

  it("appends the user message and a placeholder assistant reply on submit", async () => {
    render(<ChatPage />)
    const input = screen.getByLabelText("Message")
    await userEvent.type(input, "What is my balance?")
    await userEvent.click(screen.getByRole("button", { name: "Send" }))

    const thread = screen.getByTestId("chat-messages")
    const bubbles = within(thread).getAllByText(/.+/)
    expect(within(thread).getByText("What is my balance?")).toBeInTheDocument()
    // Assistant placeholder reply is shown.
    expect(within(thread).getByText(/isn't connected yet/i)).toBeInTheDocument()
    expect(bubbles.length).toBeGreaterThanOrEqual(2)
    // Input is cleared after sending.
    expect(input).toHaveValue("")
  })

  it("sends a suggestion when clicked", async () => {
    render(<ChatPage />)
    await userEvent.click(screen.getByRole("button", { name: "Summarize my account balances." }))
    const thread = screen.getByTestId("chat-messages")
    expect(within(thread).getByText("Summarize my account balances.")).toBeInTheDocument()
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
