import Foundation

/// LangGraph message shapes, mirroring what `frontend/src/lib/agent.ts`
/// handles: content is either a plain string or an array of content blocks —
/// the agent runs Claude with summarized adaptive thinking, so `ai` messages
/// interleave `thinking` blocks with text and tool calls.

public enum ContentBlock: Sendable, Equatable {
  case text(String)
  case thinking(String)
  case toolUse(id: String?, name: String, input: JSONValue?)
  case unknown(type: String?)
}

extension ContentBlock: Decodable {
  private enum CodingKeys: String, CodingKey {
    case type, text, thinking, id, name, input
  }

  public init(from decoder: Decoder) throws {
    let container = try decoder.container(keyedBy: CodingKeys.self)
    let type = try container.decodeIfPresent(String.self, forKey: .type)
    switch type {
    case "text":
      self = .text(try container.decodeIfPresent(String.self, forKey: .text) ?? "")
    case "thinking":
      self = .thinking(try container.decodeIfPresent(String.self, forKey: .thinking) ?? "")
    case "tool_use":
      self = .toolUse(
        id: try container.decodeIfPresent(String.self, forKey: .id),
        name: try container.decodeIfPresent(String.self, forKey: .name) ?? "",
        input: try container.decodeIfPresent(JSONValue.self, forKey: .input))
    default:
      self = .unknown(type: type)
    }
  }
}

public enum MessageContent: Sendable, Equatable {
  case plain(String)
  case blocks([ContentBlock])
}

extension MessageContent: Decodable {
  public init(from decoder: Decoder) throws {
    let container = try decoder.singleValueContainer()
    if let string = try? container.decode(String.self) {
      self = .plain(string)
    } else {
      self = .blocks(try container.decode([ContentBlock].self))
    }
  }
}

public struct AgentMessage: Sendable, Equatable, Decodable, Identifiable {
  public let id: String?
  /// "human" | "ai" | "tool" | "system"
  public let type: String
  public let content: MessageContent

  public init(id: String?, type: String, content: MessageContent) {
    self.id = id
    self.type = type
    self.content = content
  }

  /// Plain text of the message (port of `messageText`).
  public var text: String {
    switch content {
    case .plain(let string):
      return string
    case .blocks(let blocks):
      return blocks.compactMap { block in
        if case .text(let text) = block { return text }
        return nil
      }.joined()
    }
  }

  /// Non-empty thinking summaries, one per reasoning step (port of
  /// `thinkingTexts`).
  public var thinkingTexts: [String] {
    guard case .blocks(let blocks) = content else { return [] }
    return blocks.compactMap { block in
      if case .thinking(let text) = block,
        !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
      {
        return text
      }
      return nil
    }
  }
}

public struct AgentThread: Sendable, Decodable, Identifiable {
  public let threadId: String
  public let createdAt: Date?
  public let updatedAt: Date?
  public let metadata: [String: JSONValue]?
  public let values: ThreadValues?

  public struct ThreadValues: Sendable, Decodable {
    public let messages: [AgentMessage]?
    /// Written by the agent during the first turn; absent on older threads.
    public let title: String?
  }

  public var id: String { threadId }

  public var messages: [AgentMessage] {
    values?.messages ?? []
  }

  /// Human-readable title: the agent's generated title, else the first user
  /// message, normalized and truncated (port of `conversationTitle`).
  public var title: String {
    if let generated = values?.title, !ChatTitle.isBlank(generated) {
      return ChatTitle.from(generated)
    }
    let first = messages.first { $0.type == "human" }
    return ChatTitle.from(first?.text ?? "")
  }
}

public enum ChatTitle {
  static func isBlank(_ text: String) -> Bool {
    text.allSatisfy(\.isWhitespace)
  }

  /// Normalize text into a short, single-line title (port of `titleFromText`).
  public static func from(_ text: String, maxLength: Int = 60) -> String {
    let title = text
      .split(whereSeparator: \.isWhitespace)
      .joined(separator: " ")
    if title.isEmpty { return "New conversation" }
    if title.count > maxLength {
      return String(title.prefix(maxLength - 1)) + "…"
    }
    return title
  }
}

/// `GET /threads/{id}/state` envelope. A never-run thread has `values: {}`
/// (empty object, not null) — both decode to no messages.
struct AgentThreadState: Decodable {
  let values: AgentThread.ThreadValues?
}

/// One SSE frame from a run stream: the event name plus its raw JSON payload.
/// Kept loosely typed at this layer; view models decode `data` per event kind.
public struct AgentStreamEvent: Sendable, Equatable {
  public let event: String
  public let data: Data

  public init(event: String, data: Data) {
    self.event = event
    self.data = data
  }
}
