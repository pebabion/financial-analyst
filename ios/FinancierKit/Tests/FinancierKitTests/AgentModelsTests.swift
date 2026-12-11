import Foundation
import Testing

@testable import FinancierKit

@Suite struct AgentModelsTests {
  @Test func decodesPlainStringContent() throws {
    let json = #"{"id": "m1", "type": "human", "content": "What did I spend on coffee?"}"#
    let message = try JSONCoding.decoder().decode(AgentMessage.self, from: Data(json.utf8))
    #expect(message.text == "What did I spend on coffee?")
    #expect(message.thinkingTexts.isEmpty)
  }

  @Test func decodesContentBlocks() throws {
    let json = """
      {
        "id": "m2", "type": "ai",
        "content": [
          {"type": "thinking", "thinking": "Need to query transactions."},
          {"type": "text", "text": "You spent "},
          {"type": "tool_use", "id": "tu1", "name": "execute_postgres_sql_query",
           "input": {"sql": "SELECT 1"}},
          {"type": "text", "text": "$42."}
        ]
      }
      """
    let message = try JSONCoding.decoder().decode(AgentMessage.self, from: Data(json.utf8))
    #expect(message.text == "You spent $42.")
    #expect(message.thinkingTexts == ["Need to query transactions."])
    guard case .blocks(let blocks) = message.content,
      case .toolUse(_, let name, let input) = blocks[2]
    else {
      Issue.record("expected tool_use block")
      return
    }
    #expect(name == "execute_postgres_sql_query")
    #expect(input?["sql"]?.stringValue == "SELECT 1")
  }

  @Test func unknownBlockTypesAreTolerated() throws {
    let json = """
      {"type": "ai", "content": [{"type": "server_tool_use"}, {"type": "text", "text": "hi"}]}
      """
    let message = try JSONCoding.decoder().decode(AgentMessage.self, from: Data(json.utf8))
    #expect(message.text == "hi")
  }

  @Test func blankThinkingBlocksAreDropped() throws {
    let json = """
      {"type": "ai", "content": [{"type": "thinking", "thinking": "  \\n "}]}
      """
    let message = try JSONCoding.decoder().decode(AgentMessage.self, from: Data(json.utf8))
    #expect(message.thinkingTexts.isEmpty)
  }

  @Test func titleNormalizesWhitespace() {
    #expect(ChatTitle.from("  what's\n my   balance ") == "what's my balance")
  }

  @Test func emptyTitleFallsBack() {
    #expect(ChatTitle.from("") == "New conversation")
    #expect(ChatTitle.from("  \n ") == "New conversation")
  }

  @Test func longTitleTruncatesWithEllipsis() {
    let long = String(repeating: "a", count: 80)
    let title = ChatTitle.from(long)
    #expect(title.count == 60)
    #expect(title.hasSuffix("…"))
  }

  @Test func threadTitlePrefersGeneratedTitle() throws {
    let json = """
      {
        "thread_id": "t1",
        "created_at": "2026-07-18T10:00:00Z",
        "metadata": {"owner": "user_1"},
        "values": {
          "title": "June spending",
          "messages": [{"type": "human", "content": "How much did I spend in June?"}]
        }
      }
      """
    let thread = try JSONCoding.decoder().decode(AgentThread.self, from: Data(json.utf8))
    #expect(thread.title == "June spending")
  }

  @Test func threadTitleUsesFirstHumanMessage() throws {
    let json = """
      {
        "thread_id": "t1",
        "created_at": "2026-07-18T10:00:00Z",
        "metadata": {"owner": "user_1"},
        "values": {
          "messages": [
            {"type": "human", "content": "How much did I spend in June?"},
            {"type": "ai", "content": "Let me check."}
          ]
        }
      }
      """
    let thread = try JSONCoding.decoder().decode(AgentThread.self, from: Data(json.utf8))
    #expect(thread.title == "How much did I spend in June?")
    #expect(thread.id == "t1")
  }

  @Test func threadWithNoValuesGetsFallbackTitle() throws {
    let json = #"{"thread_id": "t2", "created_at": null, "metadata": {}, "values": null}"#
    let thread = try JSONCoding.decoder().decode(AgentThread.self, from: Data(json.utf8))
    #expect(thread.title == "New conversation")
    #expect(thread.messages.isEmpty)
  }
}
