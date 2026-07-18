import Foundation
import Testing

@testable import FinancierKit

/// Decodes responses captured from a REAL LangGraph server (`langgraph dev
/// --config langgraph.e2e.json`, stub auth) — see Fixtures/. Regenerate by
/// re-running the capture against a local server if the platform version
/// changes. A run-stream fixture with model output is still TODO (capture
/// needs ANTHROPIC_API_KEY in .env).
@Suite struct FixtureTests {
  private func fixture(_ name: String) throws -> Data {
    let url = Bundle.module.url(
      forResource: name, withExtension: nil, subdirectory: "Fixtures")
    return try Data(contentsOf: #require(url))
  }

  @Test func decodesRealThreadCreateResponse() throws {
    let thread = try JSONCoding.decoder().decode(
      AgentThread.self, from: fixture("thread-create.json"))
    #expect(!thread.threadId.isEmpty)
    #expect(thread.createdAt != nil)
    #expect(thread.metadata?["owner"]?.stringValue == "fixture_user")
    #expect(thread.metadata?["environment"]?.stringValue == "sandbox")
    #expect(thread.messages.isEmpty)  // values: null
    #expect(thread.title == "New conversation")
  }

  @Test func decodesRealThreadSearchResponse() throws {
    let threads = try JSONCoding.decoder().decode(
      [AgentThread].self, from: fixture("thread-search.json"))
    #expect(threads.count >= 2)
    #expect(threads.allSatisfy { $0.metadata?["owner"]?.stringValue == "fixture_user" })
  }

  @Test func decodesRealEmptyThreadState() throws {
    // A never-run thread has `values: {}` (empty object, not null).
    let state = try JSONCoding.decoder().decode(
      AgentThreadState.self, from: fixture("thread-state-empty.json"))
    #expect(state.values?.messages == nil)
  }

  @Test func parsesRealRunStream() throws {
    let raw = try fixture("run-stream-error.sse")
    var parser = SSEParser()
    let events = parser.feed(raw)
    #expect(events.map(\.event) == ["metadata", "error"])

    struct Metadata: Decodable {
      let runId: String
      let attempt: Int
    }
    let metadata = try JSONCoding.decoder().decode(
      Metadata.self, from: Data(events[0].data.utf8))
    #expect(!metadata.runId.isEmpty)

    struct StreamError: Decodable {
      let error: String
      let message: String
    }
    let error = try JSONCoding.decoder().decode(
      StreamError.self, from: Data(events[1].data.utf8))
    #expect(!error.error.isEmpty)
  }
}
