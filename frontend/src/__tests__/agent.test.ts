import type { Message, Thread } from "@langchain/langgraph-sdk"
import { describe, expect, it } from "vitest"
import {
  authHook,
  createAgentClient,
  messageText,
  resolveAgentUrl,
  thinkingTexts,
  threadTitle,
} from "@/lib/agent"

describe("resolveAgentUrl", () => {
  it("prefers the explicit override", () => {
    expect(resolveAgentUrl({ VITE_AGENT_API_URL: "https://x.dev", DEV: true }, "https://a")).toBe(
      "https://x.dev",
    )
  })

  it("uses localhost in dev", () => {
    expect(resolveAgentUrl({ DEV: true }, "http://localhost:5173")).toBe("http://localhost:2024")
  })

  it("builds an absolute same-origin URL in prod (the SDK rejects bare paths)", () => {
    const url = resolveAgentUrl({ DEV: false }, "https://financier.pebabion.com")
    expect(url).toBe("https://financier.pebabion.com/agent")
    expect(() => new URL(url)).not.toThrow()
  })
})

describe("authHook", () => {
  it("adds a fresh bearer token to the request", async () => {
    const hook = authHook(async () => "tok-123")
    const init = await hook(new URL("http://x/threads"), { headers: { "X-A": "1" } })
    expect(init.headers).toEqual({ "X-A": "1", Authorization: "Bearer tok-123" })
  })

  it("throws when there is no token", async () => {
    const hook = authHook(async () => null)
    await expect(hook(new URL("http://x/"), {})).rejects.toThrow("Not authenticated")
  })
})

describe("createAgentClient", () => {
  it("builds an SDK client exposing the threads API", () => {
    const client = createAgentClient(async () => "tok")
    expect(client.threads).toBeDefined()
    expect(client.runs).toBeDefined()
  })
})

describe("messageText", () => {
  it("returns plain string content", () => {
    expect(messageText({ type: "human", content: "hello" } as Message)).toBe("hello")
  })

  it("joins text blocks and skips non-text blocks", () => {
    const message = {
      type: "ai",
      content: [
        { type: "thinking", thinking: "hmm" },
        { type: "text", text: "You spent " },
        { type: "text", text: "$5." },
      ],
    } as unknown as Message
    expect(messageText(message)).toBe("You spent $5.")
  })

  it("returns empty for content-less messages", () => {
    expect(messageText({ type: "ai", content: undefined } as unknown as Message)).toBe("")
  })
})

describe("thinkingTexts", () => {
  it("collects non-empty thinking blocks", () => {
    const message = {
      type: "ai",
      content: [
        { type: "thinking", thinking: "First I'll total June." },
        { type: "thinking", thinking: "  " },
        { type: "text", text: "You spent $5." },
        { type: "thinking", thinking: "Now compare to May." },
      ],
    } as unknown as Message
    expect(thinkingTexts(message)).toEqual(["First I'll total June.", "Now compare to May."])
  })

  it("returns empty for plain-string content", () => {
    expect(thinkingTexts({ type: "ai", content: "hi" } as Message)).toEqual([])
  })
})

describe("threadTitle", () => {
  const thread = (messages: unknown[]): Thread =>
    ({ thread_id: "t", values: { messages }, metadata: {} }) as unknown as Thread

  it("uses the first human message, whitespace-collapsed", () => {
    const t = thread([
      { type: "ai", content: "welcome" },
      { type: "human", content: "  How much\n did I spend?  " },
    ])
    expect(threadTitle(t)).toBe("How much did I spend?")
  })

  it("truncates long titles", () => {
    const t = thread([{ type: "human", content: "x".repeat(100) }])
    expect(threadTitle(t)).toHaveLength(60)
    expect(threadTitle(t).endsWith("…")).toBe(true)
  })

  it("prefers the agent's generated title over the first message", () => {
    const t = {
      thread_id: "t",
      values: {
        title: "June spending",
        messages: [{ type: "human", content: "how much in june" }],
      },
      metadata: {},
    } as unknown as Thread
    expect(threadTitle(t)).toBe("June spending")
  })

  it("ignores a blank generated title", () => {
    const t = {
      thread_id: "t",
      values: { title: "  ", messages: [{ type: "human", content: "how much in june" }] },
      metadata: {},
    } as unknown as Thread
    expect(threadTitle(t)).toBe("how much in june")
  })

  it("falls back when the thread has no messages", () => {
    expect(threadTitle({ thread_id: "t", values: null, metadata: {} } as unknown as Thread)).toBe(
      "New conversation",
    )
  })
})
