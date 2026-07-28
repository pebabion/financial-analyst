import { createContext, type ReactNode, useContext } from "react"
import { createPortal } from "react-dom"

/**
 * The rail's contextual section is owned by the page, not the shell: the chat
 * thread list needs the agent client, the account list needs the banking
 * fetches, and hoisting either into the shell would make it fetch for routes
 * that aren't open.
 *
 * So the shell exposes a DOM node and pages portal into it. A portal (rather
 * than a context holding JSX) matters for streaming: portalled children
 * re-render inside the *page's* render pass, so a token arriving every few
 * milliseconds doesn't re-render the shell.
 */
const RailSlotContext = createContext<HTMLElement | null>(null)

export const RailSlotProvider = RailSlotContext.Provider

/**
 * Renders `children` into the sidebar's contextual section. Renders nothing
 * until the slot exists (first paint, and on mobile whenever the drawer is
 * closed and its subtree is unmounted).
 */
export function RailSection({ children }: { children: ReactNode }) {
  const slot = useContext(RailSlotContext)
  return slot ? createPortal(children, slot) : null
}
