import FinancierKit
import Foundation
import Observation

/// What the chat screen renders. Built two ways: accumulated live from
/// stream chunks, then replaced by the canonical thread state when the run
/// finishes (the state carries what streaming can't, e.g. complete tool-call
/// inputs for the SQL disclosure).
struct DisplayMessage: Identifiable, Equatable {
  enum Role { case user, assistant }

  /// One agent-work step, in arrival order — the web's StepsTimeline
  /// interleaves thinking summaries and tool calls the same way.
  enum Step: Identifiable, Equatable {
    case thinking(id: String, text: String)
    case tool(id: String, name: String, detail: String?)

    var id: String {
      switch self {
      case .thinking(let id, _): return id
      case .tool(let id, _, _): return id
      }
    }

    var isTool: Bool {
      if case .tool = self { return true }
      return false
    }
  }

  let id: String
  let role: Role
  var text: String
  var steps: [Step] = []

  var toolStepCount: Int { steps.filter(\.isTool).count }
}

@MainActor
@Observable
final class ChatViewModel {
  private(set) var messages: [DisplayMessage] = []
  private(set) var isStreaming = false
  private(set) var threads: [AgentThread] = []
  var errorMessage: String?

  private(set) var threadID: String?
  private let client: AgentClient
  private let backend: BackendClient
  private var streamTask: Task<Void, Never>?

  init(client: AgentClient, backend: BackendClient) {
    self.client = client
    self.backend = backend
  }

  /// In-flight status line, port of the web's `activityLabel`: the last tool
  /// call's activity, else "Thinking…".
  var activityLabel: String {
    for message in messages.reversed() where message.role == .assistant {
      for step in message.steps.reversed() {
        if case .tool(_, let name, _) = step {
          return ToolStepInfo.lookup(name).activity
        }
      }
      break
    }
    return "Thinking…"
  }

  // ── Sending & streaming ─────────────────────────────────────────

  func send(_ text: String) {
    let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
    guard !trimmed.isEmpty, !isStreaming else { return }
    errorMessage = nil
    messages.append(DisplayMessage(id: UUID().uuidString, role: .user, text: trimmed))
    isStreaming = true

    streamTask = Task {
      do {
        let threadID: String
        if let existing = self.threadID {
          threadID = existing
        } else {
          threadID = try await client.createThread().threadId
          self.threadID = threadID
        }

        var currentChunkID: String?
        for try await event in client.streamRun(threadID: threadID, userText: trimmed) {
          guard event.event == "messages" else { continue }
          guard let chunk = decodeChunk(event.data) else { continue }
          apply(chunk, currentChunkID: &currentChunkID)
        }

        // Replace the accumulation with the checkpointed truth.
        messages = try await client.messages(threadID: threadID).compactMap(Self.display)
      } catch is CancellationError {
        // user navigated away / started over — keep what streamed
      } catch {
        errorMessage = friendly(error)
      }
      isStreaming = false
    }
  }

  func stopStreaming() {
    streamTask?.cancel()
  }

  // ── Threads ─────────────────────────────────────────────────────

  func startNewChat() {
    stopStreaming()
    threadID = nil
    messages = []
    errorMessage = nil
  }

  func loadHistory() async {
    do {
      // Scope history to the active environment (server auth filters by
      // owner only; unscoped search interleaves sandbox and live threads).
      // If settings can't be fetched, show everything rather than nothing.
      let environment = try? await backend.settings().environment.rawValue
      threads = try await client.searchThreads(limit: 30, environment: environment)
    } catch {
      errorMessage = friendly(error)
    }
  }

  func open(_ thread: AgentThread) async {
    stopStreaming()
    threadID = thread.threadId
    errorMessage = nil
    do {
      messages = try await client.messages(threadID: thread.threadId).compactMap(Self.display)
    } catch {
      messages = []
      errorMessage = friendly(error)
    }
  }

  func delete(_ thread: AgentThread) async {
    do {
      try await client.deleteThread(id: thread.threadId)
      threads.removeAll { $0.threadId == thread.threadId }
      if threadID == thread.threadId { startNewChat() }
    } catch {
      errorMessage = friendly(error)
    }
  }

  // ── Chunk accumulation ──────────────────────────────────────────

  private struct MessagesTuple: Decodable {
    let chunk: AgentMessage
    init(from decoder: Decoder) throws {
      var container = try decoder.unkeyedContainer()
      chunk = try container.decode(AgentMessage.self)
    }
  }

  private func decodeChunk(_ data: Data) -> AgentMessage? {
    try? JSONCoding.decoder().decode(MessagesTuple.self, from: data).chunk
  }

  private func apply(_ chunk: AgentMessage, currentChunkID: inout String?) {
    // Only AI chunks paint the transcript; tool results arrive via the
    // final state refresh.
    guard chunk.type.lowercased().contains("ai") else { return }

    if chunk.id != currentChunkID || messages.last?.role != .assistant {
      currentChunkID = chunk.id
      messages.append(
        DisplayMessage(id: chunk.id ?? UUID().uuidString, role: .assistant, text: ""))
    }
    guard var last = messages.last else { return }

    last.text += chunk.text
    if case .blocks(let blocks) = chunk.content {
      for block in blocks {
        switch block {
        case .thinking(let delta) where !delta.isEmpty:
          // Deltas of one reasoning block extend the trailing thinking step;
          // a tool call in between starts a fresh step (order preserved).
          if case .thinking(let id, let text) = last.steps.last {
            last.steps[last.steps.count - 1] = .thinking(id: id, text: text + delta)
          } else {
            last.steps.append(.thinking(id: UUID().uuidString, text: delta))
          }
        case .toolUse(let id, let name, _) where !name.isEmpty:
          let stepID = id ?? UUID().uuidString
          if !last.steps.contains(where: { $0.id == stepID }) {
            last.steps.append(.tool(id: stepID, name: name, detail: nil))
          }
        default:
          break
        }
      }
    }
    messages[messages.count - 1] = last
  }

  // ── Mapping canonical state → display ───────────────────────────

  static func display(_ message: AgentMessage) -> DisplayMessage? {
    switch message.type {
    case "human":
      return DisplayMessage(
        id: message.id ?? UUID().uuidString, role: .user, text: message.text)
    case "ai":
      var steps: [DisplayMessage.Step] = []
      if case .blocks(let blocks) = message.content {
        for block in blocks {
          switch block {
          case .thinking(let text)
          where !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty:
            steps.append(.thinking(id: "t\(steps.count)", text: text))
          case .toolUse(let id, let name, let input):
            steps.append(
              .tool(
                id: id ?? "s\(steps.count)",
                name: name,
                detail: input?["sql"]?.stringValue))
          default:
            break
          }
        }
      }
      let display = DisplayMessage(
        id: message.id ?? UUID().uuidString,
        role: .assistant,
        text: message.text,
        steps: steps)
      // Pure step turns (no prose) still render for their timeline.
      return display.text.isEmpty && steps.isEmpty ? nil : display
    default:
      return nil  // tool results & system messages don't render as bubbles
    }
  }

  private func friendly(_ error: Error) -> String {
    if case APIError.http(let status, _) = error {
      return status == 401
        ? "Session expired — try signing out and back in."
        : "The agent returned an error (HTTP \(status))."
    }
    return "Couldn't reach the agent. Check your connection and try again."
  }
}
