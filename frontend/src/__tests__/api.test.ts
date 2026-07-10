import { beforeEach, describe, expect, it, vi } from "vitest"

const mockFetch = vi.fn()
global.fetch = mockFetch

import { apiChatStream, apiFetch, type ChatStreamEvent } from "@/lib/api"

describe("apiFetch", () => {
  beforeEach(() => {
    mockFetch.mockReset()
  })

  it("adds authorization header", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () => Promise.resolve({ data: "test" }),
    })

    await apiFetch("/test", "my-token")

    expect(mockFetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/test",
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: "Bearer my-token" }),
      }),
    )
  })

  it("returns parsed json", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () => Promise.resolve({ id: 1 }),
    })

    const result = await apiFetch("/test", "token")
    expect(result).toEqual({ id: 1 })
  })

  it("returns undefined for 204 no content", async () => {
    mockFetch.mockResolvedValueOnce({ ok: true, status: 204 })

    const result = await apiFetch("/test", "token")
    expect(result).toBeUndefined()
  })

  it("throws on error response", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 500,
      text: () => Promise.resolve("Internal Server Error"),
    })

    await expect(apiFetch("/test", "token")).rejects.toThrow("API error 500")
  })

  it("passes custom init options", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () => Promise.resolve({}),
    })

    await apiFetch("/test", "token", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: '{"key":"value"}',
    })

    expect(mockFetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/test",
      expect.objectContaining({
        method: "POST",
        body: '{"key":"value"}',
      }),
    )
  })
})

/** Build a Response-like object whose body streams the given chunks. */
function sseResponse(chunks: string[]) {
  const encoder = new TextEncoder()
  const queue = [...chunks]
  return {
    ok: true,
    status: 200,
    body: {
      getReader: () => ({
        read: () =>
          Promise.resolve(
            queue.length
              ? { done: false, value: encoder.encode(queue.shift()) }
              : { done: true, value: undefined },
          ),
      }),
    },
  }
}

async function collect(gen: AsyncGenerator<ChatStreamEvent>): Promise<ChatStreamEvent[]> {
  const events: ChatStreamEvent[] = []
  for await (const event of gen) {
    events.push(event)
  }
  return events
}

describe("apiChatStream", () => {
  beforeEach(() => {
    mockFetch.mockReset()
  })

  it("posts the conversation with auth and parses SSE events", async () => {
    mockFetch.mockResolvedValueOnce(
      sseResponse(['data: {"type":"text","text":"Hi"}\n\ndata: {"type":"done"}\n\n']),
    )

    const messages = [{ role: "user" as const, content: "hello" }]
    const events = await collect(apiChatStream(messages, "my-token"))

    expect(mockFetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/chat",
      expect.objectContaining({
        method: "POST",
        headers: expect.objectContaining({ Authorization: "Bearer my-token" }),
        body: JSON.stringify({ messages }),
      }),
    )
    expect(events).toEqual([{ type: "text", text: "Hi" }, { type: "done" }])
  })

  it("reassembles events split across network chunks", async () => {
    mockFetch.mockResolvedValueOnce(
      sseResponse([
        'data: {"type":"text",',
        '"text":"Hel"}\n\ndata: {"type":"text","text":"lo"}\n\n',
      ]),
    )

    const events = await collect(apiChatStream([{ role: "user", content: "hi" }], "t"))
    expect(events).toEqual([
      { type: "text", text: "Hel" },
      { type: "text", text: "lo" },
    ])
  })

  it("throws on a non-2xx response", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 503,
      text: () => Promise.resolve("not configured"),
    })

    await expect(collect(apiChatStream([{ role: "user", content: "hi" }], "t"))).rejects.toThrow(
      "API error 503",
    )
  })
})
