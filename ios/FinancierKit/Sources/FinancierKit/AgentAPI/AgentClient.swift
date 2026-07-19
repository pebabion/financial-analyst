import Foundation

/// Client for the LangGraph Server hosting the finance agent (the platform
/// REST surface the web app reaches via `@langchain/langgraph-sdk` — no Swift
/// SDK exists, so this implements the endpoints directly). The server's auth
/// handler verifies the Clerk token and owner-scopes every thread operation;
/// this client sends no owner metadata of its own.
public struct AgentClient: Sendable {
  public static let financeAssistantID = "finance"

  /// Server base URL, e.g. `http://localhost:2024` (dev) or `https://<host>/agent` (prod).
  public let baseURL: URL
  private let tokens: any TokenProvider
  private let session: URLSession

  public init(baseURL: URL, tokenProvider: any TokenProvider, session: URLSession = .financier) {
    self.baseURL = baseURL
    self.tokens = tokenProvider
    self.session = session
  }

  // MARK: - Threads

  public func createThread() async throws -> AgentThread {
    try await send("POST", "threads", body: EmptyBody())
  }

  /// Thread history, newest first. Owner filtering happens server-side;
  /// pass `environment` to scope results to one Teller environment (the
  /// server's auth filter is owner-only, so without it sandbox and live
  /// histories interleave — the web client always sends it).
  public func searchThreads(
    limit: Int = 30, offset: Int = 0, environment: String? = nil
  ) async throws -> [AgentThread] {
    try await send(
      "POST", "threads/search",
      body: SearchBody(
        limit: limit,
        offset: offset,
        metadata: environment.map { ["environment": $0] }))
  }

  public func deleteThread(id: String) async throws {
    _ = try await data(for: makeRequest("DELETE", "threads/\(id)"))
  }

  /// Rehydrate a conversation: the thread's checkpointed messages.
  public func messages(threadID: String) async throws -> [AgentMessage] {
    let payload = try await data(for: makeRequest("GET", "threads/\(threadID)/state"))
    let state = try JSONCoding.decoder().decode(AgentThreadState.self, from: payload)
    return state.values?.messages ?? []
  }

  // MARK: - Runs

  /// Send a user message and stream the run's SSE events. Events come out
  /// loosely typed (`AgentStreamEvent`); the stream throws on transport or
  /// HTTP errors and finishes when the server closes the stream.
  public func streamRun(
    threadID: String,
    userText: String,
    assistantID: String = AgentClient.financeAssistantID,
    streamMode: [String] = ["messages-tuple"]
  ) -> AsyncThrowingStream<AgentStreamEvent, Error> {
    AsyncThrowingStream { continuation in
      let task = Task {
        do {
          var request = try await makeRequest("POST", "threads/\(threadID)/runs/stream")
          request.setValue("application/json", forHTTPHeaderField: "Content-Type")
          request.setValue("text/event-stream", forHTTPHeaderField: "Accept")
          request.httpBody = try JSONCoding.encoder().encode(
            RunBody(
              assistantId: assistantID,
              input: RunInput(messages: [RunMessage(type: "human", content: userText)]),
              streamMode: streamMode))

          let (bytes, response) = try await session.bytes(for: request)
          guard let http = response as? HTTPURLResponse else { throw APIError.invalidResponse }
          guard (200..<300).contains(http.statusCode) else {
            throw APIError.http(status: http.statusCode, body: "")
          }

          var parser = SSEParser()
          for try await byte in bytes {
            for event in parser.feed(CollectionOfOne(byte)) {
              continuation.yield(
                AgentStreamEvent(
                  event: event.event ?? "message",
                  data: Data(event.data.utf8)))
            }
          }
          continuation.finish()
        } catch {
          continuation.finish(throwing: error)
        }
      }
      continuation.onTermination = { _ in task.cancel() }
    }
  }

  // MARK: - Plumbing

  private struct EmptyBody: Encodable {}

  private struct SearchBody: Encodable {
    let limit: Int
    let offset: Int
    let metadata: [String: String]?
  }

  private struct RunMessage: Encodable {
    let type: String
    let content: String
  }

  private struct RunInput: Encodable {
    let messages: [RunMessage]
  }

  private struct RunBody: Encodable {
    let assistantId: String
    let input: RunInput
    let streamMode: [String]
  }

  private func send<T: Decodable>(
    _ method: String, _ path: String, body: some Encodable
  ) async throws -> T {
    var request = try await makeRequest(method, path)
    request.setValue("application/json", forHTTPHeaderField: "Content-Type")
    request.httpBody = try JSONCoding.encoder().encode(body)
    let payload = try await data(for: request)
    return try JSONCoding.decoder().decode(T.self, from: payload)
  }

  private func makeRequest(_ method: String, _ path: String) async throws -> URLRequest {
    var request = URLRequest(url: baseURL.appending(path: path))
    request.httpMethod = method
    let token = try await tokens.token()
    request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
    return request
  }

  private func data(for request: URLRequest) async throws -> Data {
    let (payload, response) = try await session.data(for: request)
    guard let http = response as? HTTPURLResponse else { throw APIError.invalidResponse }
    guard (200..<300).contains(http.statusCode) else {
      throw APIError.http(
        status: http.statusCode,
        body: String(decoding: payload.prefix(1024), as: UTF8.self))
    }
    return payload
  }
}
