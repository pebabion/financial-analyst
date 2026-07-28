import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter, Route, Routes } from "react-router-dom"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@clerk/clerk-react", () => ({
  useUser: () => ({
    user: {
      fullName: "Test User",
      imageUrl: "https://example.com/avatar.png",
      primaryEmailAddress: { emailAddress: "test@example.com" },
    },
  }),
  useClerk: () => ({ signOut: vi.fn() }),
}))

let mockIsMobile = false
vi.mock("@/hooks/use-mobile", () => ({
  useIsMobile: () => mockIsMobile,
}))

import { AppShell } from "@/components/shell/AppShell"
import { RailGroup } from "@/components/shell/RailGroup"
import { RailSection } from "@/components/shell/rail-slot"

function APage() {
  return (
    <>
      <RailSection>
        <RailGroup label="Chats" testId="thread-list">
          <p>a conversation</p>
        </RailGroup>
      </RailSection>
      <p>canvas content</p>
    </>
  )
}

function renderShell(path = "/chat") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/chat" element={<APage />} />
          <Route path="/accounts" element={<p>accounts canvas</p>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  )
}

describe("AppShell", () => {
  beforeEach(() => {
    mockIsMobile = false
  })

  it("leads the rail with the app's identity", async () => {
    renderShell()
    // The app was previously unnamed in its own UI — the rail's first word was
    // the name of a list.
    expect(await screen.findByRole("img", { name: "Financier" })).toBeInTheDocument()
    expect(screen.getByText("Financier")).toBeInTheDocument()
  })

  it("puts module navigation above the contextual section, not below it", async () => {
    renderShell()
    const nav = await screen.findByRole("link", { name: "Chat" })
    const contextual = await screen.findByTestId("thread-list")
    // The old rail pinned Chat/Accounts to the bottom, under a scrolling list
    // of thread titles. Primary navigation must precede page context.
    expect(nav.compareDocumentPosition(contextual) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it("orders the rail identity → modules → context → hub → account", async () => {
    renderShell()
    const order = [
      screen.getByRole("img", { name: "Financier" }),
      await screen.findByRole("link", { name: "Chat" }),
      await screen.findByTestId("thread-list"),
      screen.getByRole("link", { name: "Settings" }),
      screen.getByRole("button", { name: "Account menu" }),
    ]
    for (let i = 1; i < order.length; i++) {
      expect(
        order[i - 1].compareDocumentPosition(order[i]) & Node.DOCUMENT_POSITION_FOLLOWING,
      ).toBeTruthy()
    }
  })

  it("renders the open page's rail section into the rail", async () => {
    renderShell()
    const section = await screen.findByTestId("thread-list")
    expect(within(section).getByText("a conversation")).toBeInTheDocument()
    expect(screen.getByText("canvas content")).toBeInTheDocument()
  })

  it("marks the open module as current", async () => {
    renderShell("/accounts")
    // Base UI renders boolean state as a bare attribute: present when active.
    await waitFor(() =>
      expect(screen.getByRole("link", { name: "Accounts" })).toHaveAttribute("data-active"),
    )
    expect(screen.getByRole("link", { name: "Chat" })).not.toHaveAttribute("data-active")
  })

  it("keeps Settings lit across its sub-routes", async () => {
    render(
      <MemoryRouter initialEntries={["/settings/connections"]}>
        <Routes>
          <Route element={<AppShell />}>
            <Route path="/settings/connections" element={<p>settings canvas</p>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    )
    await waitFor(() =>
      expect(screen.getByRole("link", { name: "Settings" })).toHaveAttribute("data-active"),
    )
  })

  it("offers one drawer control on mobile, where the rail is off-canvas", async () => {
    mockIsMobile = true
    renderShell()
    // Both modules reach their rail through this single control; the old
    // arrangement had a per-page toolbar absolutely positioned against nothing.
    const trigger = await screen.findByRole("button", { name: "Open navigation" })
    expect(screen.queryByTestId("thread-list")).not.toBeInTheDocument()

    await userEvent.click(trigger)
    expect(await screen.findByTestId("thread-list")).toBeInTheDocument()
  })

  it("does not show the mobile bar's brand row on desktop", async () => {
    renderShell()
    await screen.findByTestId("thread-list")
    expect(screen.queryByRole("button", { name: "Open navigation" })).not.toBeInTheDocument()
  })
})
