const API_BASE = import.meta.env.DEV ? "http://localhost:8000/api" : "/api"

export async function apiFetch<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { Authorization: `Bearer ${token}`, ...init?.headers },
  })
  if (!res.ok) {
    throw new Error(`API error ${res.status}: ${await res.text()}`)
  }
  if (res.status === 204) return undefined as T
  return res.json()
}

export interface ChatTurn {
  role: "user" | "assistant"
  content: string
}

export interface ConversationSummary {
  id: string
  title: string
  updated_at: string
}

export interface ConversationDetail extends ConversationSummary {
  messages: ChatTurn[]
}

export type ChatStreamEvent =
  | { type: "conversation"; id: string }
  | { type: "text"; text: string }
  | { type: "tool_use"; name: string }
  | { type: "error"; message: string }
  | { type: "done" }

export function apiListConversations(token: string): Promise<ConversationSummary[]> {
  return apiFetch("/chat/conversations", token)
}

export function apiGetConversation(id: string, token: string): Promise<ConversationDetail> {
  return apiFetch(`/chat/conversations/${id}`, token)
}

export function apiDeleteConversation(id: string, token: string): Promise<void> {
  return apiFetch(`/chat/conversations/${id}`, token, { method: "DELETE" })
}

/**
 * POST one new message to /chat and yield server-sent events as they stream in.
 * Prior turns live server-side (LangGraph checkpoints) keyed by conversationId;
 * pass null to start a new conversation — its id arrives as the first event.
 */
export async function* apiChatStream(
  message: string,
  conversationId: string | null,
  token: string,
): AsyncGenerator<ChatStreamEvent> {
  const res = await fetch(`${API_BASE}/chat`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: JSON.stringify({ message, conversation_id: conversationId }),
  })
  if (!res.ok || !res.body) {
    throw new Error(`API error ${res.status}: ${await res.text()}`)
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ""
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let boundary = buffer.indexOf("\n\n")
    while (boundary !== -1) {
      const frame = buffer.slice(0, boundary)
      buffer = buffer.slice(boundary + 2)
      const data = frame
        .split("\n")
        .filter((line) => line.startsWith("data: "))
        .map((line) => line.slice("data: ".length))
        .join("\n")
      if (data) yield JSON.parse(data) as ChatStreamEvent
      boundary = buffer.indexOf("\n\n")
    }
  }
}
