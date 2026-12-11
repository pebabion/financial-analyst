import { Client, type Message, type Thread } from "@langchain/langgraph-sdk"

/**
 * The LangGraph Server hosting the finance agent. Threads, streaming, and
 * checkpointing are platform features — the frontend talks to it directly
 * with the SDK; the server's auth handler verifies the Clerk token and scopes
 * every thread operation to its owner.
 */
// Must be an ABSOLUTE URL: the SDK client does `new URL(apiUrl)`, which
// throws on a bare path like "/agent" (prod serves the agent behind Caddy
// on the same origin). Exported as a function so both branches are testable.
export function resolveAgentUrl(
  env: { VITE_AGENT_API_URL?: string; DEV: boolean },
  origin: string,
): string {
  return env.VITE_AGENT_API_URL ?? (env.DEV ? "http://localhost:2024" : `${origin}/agent`)
}

export const AGENT_API_URL = resolveAgentUrl(import.meta.env, window.location.origin)

export const FINANCE_ASSISTANT_ID = "finance"

/**
 * Factory for the SDK client's `onRequest` hook: forwards a fresh Clerk token
 * on every request. Exported (not inlined) so tests can exercise it directly.
 */
export const authHook =
  (getToken: () => Promise<string | null>) =>
  async (_url: URL, init: RequestInit): Promise<RequestInit> => {
    const token = await getToken()
    if (!token) throw new Error("Not authenticated")
    return {
      ...init,
      headers: { ...init.headers, Authorization: `Bearer ${token}` },
    }
  }

/** SDK client that forwards a fresh Clerk token on every request. */
export function createAgentClient(getToken: () => Promise<string | null>): Client {
  return new Client({ apiUrl: AGENT_API_URL, onRequest: authHook(getToken) })
}

/** Plain text of a LangGraph message (string or content-block form). */
export function messageText(message: Message): string {
  const { content } = message
  if (typeof content === "string") return content
  if (Array.isArray(content)) {
    return content
      .map((block) => (typeof block === "object" && block?.type === "text" ? block.text : ""))
      .join("")
  }
  return ""
}

/**
 * Thinking summaries carried by an assistant message. The agent runs Claude
 * with adaptive thinking (`display: "summarized"`), so ai messages interleave
 * `thinking` blocks with text and tool calls; each non-empty block is one
 * reasoning step for the timeline.
 */
export function thinkingTexts(message: Message): string[] {
  const { content } = message
  if (!Array.isArray(content)) return []
  return content
    .map((block) => {
      // The SDK's block union doesn't model Anthropic thinking blocks yet.
      const b = block as { type?: string; thinking?: string }
      return typeof b === "object" && b?.type === "thinking" ? (b.thinking ?? "") : ""
    })
    .filter((text) => text.trim().length > 0)
}

/** Normalize a message into a short, single-line title. */
export function titleFromText(text: string): string {
  const title = text.replace(/\s+/g, " ").trim()
  if (!title) return "New conversation"
  return title.length > 60 ? `${title.slice(0, 59)}…` : title
}

/**
 * Human-readable title. The agent writes `title` into thread state during the
 * first turn (`agent/agent_graph/title.py`); until it lands, and for threads
 * older than that feature, fall back to the first user message, truncated.
 */
export function conversationTitle(values: unknown): string {
  const { title, messages } = (values ?? {}) as { title?: unknown; messages?: Message[] }
  if (typeof title === "string" && title.trim()) return titleFromText(title)
  const first = (messages ?? []).find((m) => m.type === "human")
  return titleFromText(first ? messageText(first) : "")
}

/** Human-readable title for a thread in the list. */
export function threadTitle(thread: Thread): string {
  return conversationTitle(thread.values)
}
