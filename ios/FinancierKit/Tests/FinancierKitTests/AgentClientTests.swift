import Foundation
import Testing

@testable import FinancierKit

/// `AgentClient` over `MockURLProtocol`: asserts the exact LangGraph platform
/// requests (paths, JSON bodies — including the environment metadata scoping
/// on thread search, the issue-#70 class of logic) and the mapped responses.
/// Response bodies reuse the fixtures captured from a real LangGraph server.
@Suite struct AgentClientTests {
  private let transport: MockTransport
  private let client: AgentClient

  init() {
    transport = MockTransport()
    client = AgentClient(
      baseURL: transport.baseURL,
      tokenProvider: StaticTokenProvider("agent-token"),
      session: transport.session)
  }

  private func fixture(_ name: String) throws -> Data {
    let url = Bundle.module.url(
      forResource: name, withExtension: nil, subdirectory: "Fixtures")
    return try Data(contentsOf: #require(url))
  }

  // MARK: - Threads

  @Test func createThreadPostsEmptyBody() async throws {
    transport.stub(body: try fixture("thread-create.json"))

    let thread = try await client.createThread()

    #expect(thread.threadId == "019f77a6-97e7-7dc2-a96e-c8238a92ebdb")
    #expect(thread.metadata?["environment"]?.stringValue == "sandbox")

    let request = try #require(transport.requests().first)
    #expect(request.method == "POST")
    #expect(request.url?.path == "/threads")
    #expect(request.header("Authorization") == "Bearer agent-token")
    #expect(request.header("Content-Type") == "application/json")
    let body = try #require(request.body)
    #expect(String(decoding: body, as: UTF8.self) == "{}")
  }

  @Test func searchThreadsScopesByEnvironmentMetadata() async throws {
    transport.stub(body: try fixture("thread-search.json"))

    let threads = try await client.searchThreads(limit: 5, offset: 2, environment: "sandbox")
    #expect(threads.count == 2)

    let request = try #require(transport.requests().first)
    #expect(request.method == "POST")
    #expect(request.url?.path == "/threads/search")

    struct BodyMirror: Decodable {
      let limit: Int
      let offset: Int
      let metadata: [String: String]?
    }
    let body = try #require(request.body)
    let mirror = try JSONCoding.decoder().decode(BodyMirror.self, from: body)
    #expect(mirror.limit == 5)
    #expect(mirror.offset == 2)
    // The server's auth filter is owner-only; this metadata filter is the
    // client's environment scoping. It must be exactly this key/value.
    #expect(mirror.metadata == ["environment": "sandbox"])
  }

  @Test func searchThreadsWithoutEnvironmentOmitsMetadata() async throws {
    transport.stub(body: try fixture("thread-search.json"))

    _ = try await client.searchThreads()

    let request = try #require(transport.requests().first)
    let body = try #require(request.body)
    struct BodyMirror: Decodable {
      let limit: Int
      let offset: Int
      let metadata: [String: String]?
    }
    let mirror = try JSONCoding.decoder().decode(BodyMirror.self, from: body)
    #expect(mirror.limit == 30)
    #expect(mirror.offset == 0)
    #expect(mirror.metadata == nil)
    // The key must be absent entirely, not `"metadata": null` — an explicit
    // null could read as "filter for no metadata" server-side.
    #expect(!String(decoding: body, as: UTF8.self).contains("metadata"))
  }

  @Test func deleteThreadSendsDelete() async throws {
    transport.stub(status: 204, headers: [:])

    try await client.deleteThread(id: "019f77a6-97e7-7dc2-a96e-c8238a92ebdb")

    let request = try #require(transport.requests().first)
    #expect(request.method == "DELETE")
    #expect(request.url?.path == "/threads/019f77a6-97e7-7dc2-a96e-c8238a92ebdb")
    #expect(request.header("Authorization") == "Bearer agent-token")
  }

  @Test func messagesFetchesThreadState() async throws {
    transport.stub(body: try fixture("thread-state-messages.json"))

    let messages = try await client.messages(threadID: "t1")

    #expect(messages.count == 2)
    #expect(messages[0].type == "human")
    #expect(messages[1].type == "ai")
    #expect(messages[1].text == "Hello from Financier!")

    let request = try #require(transport.requests().first)
    #expect(request.method == "GET")
    #expect(request.url?.path == "/threads/t1/state")
  }

  // MARK: - Runs

  @Test func streamRunSendsRunBodyAndYieldsEvents() async throws {
    // Minimal messages-tuple stream (shape borrowed from
    // Fixtures/run-stream-chat.sse), delivered in small chunks so boundaries
    // fall mid-line — exercises the incremental SSE path end to end.
    let sse =
      "event: metadata\n"
      + "data: {\"run_id\":\"r1\",\"attempt\":1}\n\n"
      + "event: messages\n"
      + "data: [{\"content\":[{\"text\":\"Hello from Financier!\",\"type\":\"text\"}],"
      + "\"type\":\"AIMessageChunk\"},{\"langgraph_node\":\"model\"}]\n\n"
    let bytes = Array(sse.utf8)
    let chunks = stride(from: 0, to: bytes.count, by: 7).map {
      Data(bytes[$0..<min($0 + 7, bytes.count)])
    }
    transport.stub(headers: ["Content-Type": "text/event-stream"], chunks: chunks)

    var events: [AgentStreamEvent] = []
    for try await event in client.streamRun(threadID: "t1", userText: "hi") {
      events.append(event)
    }

    #expect(events.map(\.event) == ["metadata", "messages"])

    struct Tuple: Decodable {
      let chunk: AgentMessage
      init(from decoder: Decoder) throws {
        var container = try decoder.unkeyedContainer()
        chunk = try container.decode(AgentMessage.self)
      }
    }
    let tuple = try JSONCoding.decoder().decode(Tuple.self, from: events[1].data)
    #expect(tuple.chunk.text == "Hello from Financier!")

    let request = try #require(transport.requests().first)
    #expect(request.method == "POST")
    #expect(request.url?.path == "/threads/t1/runs/stream")
    #expect(request.header("Authorization") == "Bearer agent-token")
    #expect(request.header("Accept") == "text/event-stream")
    #expect(request.header("Content-Type") == "application/json")

    struct BodyMirror: Decodable {
      struct Message: Decodable {
        let type: String
        let content: String
      }
      struct Input: Decodable {
        let messages: [Message]
      }
      let assistantId: String
      let input: Input
      let streamMode: [String]
    }
    let body = try #require(request.body)
    let mirror = try JSONCoding.decoder().decode(BodyMirror.self, from: body)
    #expect(mirror.assistantId == "finance")
    #expect(mirror.streamMode == ["messages-tuple"])
    #expect(mirror.input.messages.count == 1)
    #expect(mirror.input.messages[0].type == "human")
    #expect(mirror.input.messages[0].content == "hi")
    // The wire format must be snake_case (convertFromSnakeCase decoding above
    // would accept camelCase too, so pin the raw keys).
    let bodyText = String(decoding: body, as: UTF8.self)
    #expect(bodyText.contains("\"assistant_id\""))
    #expect(bodyText.contains("\"stream_mode\""))
  }

  @Test func streamRunThrowsOnNon2xx() async throws {
    transport.stub(status: 403, headers: [:], body: Data(#"{"detail":"forbidden"}"#.utf8))

    await #expect(throws: APIError.http(status: 403, body: "")) {
      for try await _ in client.streamRun(threadID: "t1", userText: "hi") {}
    }
  }

  // MARK: - Error mapping

  @Test func non2xxThrowsHTTPErrorWithBody() async throws {
    transport.stub(status: 409, body: Data("conflict".utf8))

    await #expect(throws: APIError.http(status: 409, body: "conflict")) {
      _ = try await client.createThread()
    }
  }
}
