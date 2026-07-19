import SwiftUI

struct MessageRow: View {
  let message: DisplayMessage

  var body: some View {
    switch message.role {
    case .user:
      HStack {
        Spacer(minLength: 48)
        Text(message.text)
          .foregroundStyle(Theme.userBubbleText)
          .padding(.horizontal, 14)
          .padding(.vertical, 10)
          .background(Theme.userBubble, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
      }
    case .assistant:
      VStack(alignment: .leading, spacing: 8) {
        if !message.thinking.isEmpty {
          ThinkingDisclosure(steps: message.thinking)
        }
        ForEach(message.toolCalls) { call in
          ToolCallChip(call: call)
        }
        if !message.text.isEmpty {
          Text(markdown: message.text)
            .textSelection(.enabled)
        }
      }
      .frame(maxWidth: .infinity, alignment: .leading)
    }
  }
}

/// Collapsed by default: reasoning is a peek-behind-the-curtain, not the
/// content. Mirrors the web chat's summarized-thinking timeline.
struct ThinkingDisclosure: View {
  let steps: [String]
  @State private var expanded = false

  var body: some View {
    VStack(alignment: .leading, spacing: 6) {
      Button {
        withAnimation(.snappy) { expanded.toggle() }
      } label: {
        Label(
          expanded ? "Hide reasoning" : "Reasoned for \(steps.count) step\(steps.count == 1 ? "" : "s")",
          systemImage: "sparkles"
        )
        .font(.footnote.weight(.medium))
        .foregroundStyle(.secondary)
      }
      .buttonStyle(.plain)

      if expanded {
        VStack(alignment: .leading, spacing: 8) {
          ForEach(Array(steps.enumerated()), id: \.offset) { _, step in
            Text(step)
              .font(.footnote)
              .foregroundStyle(.secondary)
          }
        }
        .padding(.leading, 12)
        .overlay(alignment: .leading) {
          Rectangle().fill(.quaternary).frame(width: 2).clipShape(Capsule())
        }
      }
    }
  }
}

/// "The agent looked at your data" — expandable to the exact SQL it ran.
/// Transparency for a tool that reads financial data.
struct ToolCallChip: View {
  let call: DisplayMessage.ToolCall
  @State private var expanded = false

  private var title: String {
    call.name == "execute_postgres_sql_query" ? "Queried your data" : call.name
  }

  var body: some View {
    VStack(alignment: .leading, spacing: 6) {
      Button {
        withAnimation(.snappy) { expanded.toggle() }
      } label: {
        HStack(spacing: 6) {
          Image(systemName: "cylinder.split.1x2")
          Text(title)
          if call.detail != nil {
            Image(systemName: "chevron.right")
              .font(.caption2.weight(.bold))
              .rotationEffect(.degrees(expanded ? 90 : 0))
          }
        }
        .font(.footnote.weight(.medium))
        .foregroundStyle(Theme.tint)
        .padding(.horizontal, 10)
        .padding(.vertical, 6)
        .background(Theme.tint.opacity(0.12), in: Capsule())
      }
      .buttonStyle(.plain)
      .disabled(call.detail == nil)

      if expanded, let sql = call.detail {
        ScrollView(.horizontal) {
          Text(sql)
            .font(.system(.caption, design: .monospaced))
            .padding(10)
        }
        .background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 10))
      }
    }
  }
}

/// Three animated dots while the agent hasn't produced visible output yet.
struct TypingIndicator: View {
  @State private var phase = 0

  var body: some View {
    HStack(spacing: 4) {
      ForEach(0..<3, id: \.self) { index in
        Circle()
          .fill(.secondary)
          .frame(width: 6, height: 6)
          .opacity(phase == index ? 1 : 0.3)
      }
    }
    .task {
      while !Task.isCancelled {
        try? await Task.sleep(for: .milliseconds(300))
        phase = (phase + 1) % 3
      }
    }
    .accessibilityLabel("Agent is thinking")
  }
}

extension Text {
  /// Markdown when it parses, plain text when it doesn't — never render
  /// raw markdown syntax at the user.
  init(markdown: String) {
    if let attributed = try? AttributedString(
      markdown: markdown,
      options: AttributedString.MarkdownParsingOptions(
        interpretedSyntax: .inlineOnlyPreservingWhitespace))
    {
      self.init(attributed)
    } else {
      self.init(verbatim: markdown)
    }
  }
}
