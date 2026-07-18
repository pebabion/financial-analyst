import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"
import { ErrorState } from "@/components/ErrorState"

describe("ErrorState", () => {
  it("renders a custom title, the message, and a working retry button", async () => {
    const onRetry = vi.fn()
    render(<ErrorState title="Couldn't load" message="boom" onRetry={onRetry} />)
    expect(screen.getByText("Couldn't load")).toBeInTheDocument()
    expect(screen.getByText("boom")).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: /try again/i }))
    expect(onRetry).toHaveBeenCalledOnce()
  })

  it("falls back to a default title and omits the button when no retry is given", () => {
    render(<ErrorState message="nope" />)
    expect(screen.getByText("Something went wrong")).toBeInTheDocument()
    expect(screen.queryByRole("button")).not.toBeInTheDocument()
  })
})
