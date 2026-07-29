import FinancierKit
import SwiftUI

struct MessageRow: View {
  let message: DisplayMessage
  /// True only for the assistant message currently being streamed.
  var isRunning = false
  var activity: String = "Thinking…"

  var body: some View {
    switch message.role {
    case .user:
      // The web's user bubble is a neutral card, deliberately not
      // brand-filled — brand is spent on interaction, not identity.
      HStack {
        Spacer(minLength: 48)
        Text(message.text)
          .foregroundStyle(.primary)
          .padding(.horizontal, 14)
          .padding(.vertical, 10)
          .background(
            Theme.card,
            in: RoundedRectangle(cornerRadius: Theme.Radius.bubble, style: .continuous))
          .overlay(
            RoundedRectangle(cornerRadius: Theme.Radius.bubble, style: .continuous)
              .strokeBorder(Theme.border, lineWidth: 1))
      }
    case .assistant:
      // Preamble ordering (web #158): a message's prose introduces the work,
      // so its own steps render AFTER the text; step-only messages stand
      // alone before the next answer.
      VStack(alignment: .leading, spacing: 10) {
        MessageBody(text: message.text)
        if !message.steps.isEmpty || isRunning {
          StepsTimeline(
            steps: message.steps,
            activity: isRunning ? activity : nil,
            toolStepCount: message.toolStepCount)
        }
      }
      .frame(maxWidth: .infinity, alignment: .leading)
    }
  }
}

/// Block-level markdown: paragraphs and lists as inline-styled text, GFM
/// tables as cards, ```chart fences as native Swift Charts — the native
/// translation of the web's ReactMarkdown + TableCard + ChartBlock stack.
struct MessageBody: View {
  let text: String

  var body: some View {
    let blocks = MessageBlockParser.parse(text)
    VStack(alignment: .leading, spacing: 10) {
      ForEach(blocks) { block in
        switch block {
        case .paragraph(let content):
          Text(markdown: content)
            .textSelection(.enabled)
        case .heading(let level, let content):
          Text(markdown: content)
            .font(headingFont(level))
            .padding(.top, 2)
        case .listItem(let marker, let content):
          HStack(alignment: .firstTextBaseline, spacing: 8) {
            Text(marker)
              .foregroundStyle(Theme.mutedForeground)
              .monospacedDigit()
            Text(markdown: content)
              .textSelection(.enabled)
          }
          .padding(.leading, 4)
        case .code(let language, let content):
          CodeBlock(language: language, content: content)
        case .chart(let spec):
          ChartBlockView(spec: spec)
        case .chartPending:
          ChartPlaceholder()
        case .table(let table):
          TableCard(table: table)
        }
      }
    }
  }

  private func headingFont(_ level: Int) -> Font {
    switch level {
    case 1: return .title3.bold()
    case 2: return .headline
    default: return .subheadline.weight(.semibold)
    }
  }
}

// ── Steps timeline ──────────────────────────────────────────────────

/// Port of the web's StepsTimeline: while running it's always expanded with
/// a pulsing "✦ {activity}" row; finished it collapses behind
/// "Done · n queries".
struct StepsTimeline: View {
  let steps: [DisplayMessage.Step]
  /// Non-nil while the agent is working — the in-flight status line.
  let activity: String?
  let toolStepCount: Int

  @State private var expanded = false
  @State private var pulsing = false

  private var isRunning: Bool { activity != nil }

  var body: some View {
    VStack(alignment: .leading, spacing: 8) {
      if !isRunning {
        Button {
          withAnimation(.easeInOut(duration: 0.2)) { expanded.toggle() }
        } label: {
          HStack(spacing: 5) {
            Text(doneLabel)
            Image(systemName: "chevron.right")
              .font(.caption2.weight(.bold))
              .rotationEffect(.degrees(expanded ? 90 : 0))
          }
          .font(.caption)
          .foregroundStyle(Theme.mutedForeground)
        }
        .buttonStyle(.plain)
      }

      if isRunning || expanded {
        VStack(alignment: .leading, spacing: 10) {
          ForEach(steps) { step in
            stepRow(step)
          }
          if !isRunning {
            HStack(spacing: 8) {
              Image(systemName: "checkmark")
                .font(.caption2.weight(.semibold))
              Text("Done")
            }
            .font(.caption)
            .foregroundStyle(Theme.mutedForeground)
          }
        }
        .padding(.leading, 14)
        .overlay(alignment: .leading) {
          Rectangle()
            .fill(Theme.border)
            .frame(width: 1)
            .padding(.vertical, 2)
        }
      }

      if let activity {
        HStack(spacing: 6) {
          Image(systemName: "sparkle")
            .font(.caption2)
          Text(activity)
        }
        .font(.caption)
        .foregroundStyle(Theme.mutedForeground)
        .opacity(pulsing ? 0.45 : 1)
        .animation(.easeInOut(duration: 0.8).repeatForever(autoreverses: true), value: pulsing)
        .onAppear { pulsing = true }
        .accessibilityLabel("Agent is working: \(activity)")
      }
    }
  }

  private var doneLabel: String {
    guard toolStepCount > 0 else { return "Done" }
    return "Done · \(toolStepCount) \(toolStepCount == 1 ? "query" : "queries")"
  }

  @ViewBuilder
  private func stepRow(_ step: DisplayMessage.Step) -> some View {
    switch step {
    case .thinking(_, let text):
      HStack(alignment: .firstTextBaseline, spacing: 8) {
        Text("•")
        Text(text)
      }
      .font(.caption)
      .foregroundStyle(Theme.mutedForeground)
    case .tool(_, let name, let detail):
      ToolStepRow(name: name, detail: detail)
    }
  }
}

/// One tool step: the web shows only the friendly label; native keeps the
/// tap-to-reveal SQL as a transparency extra for the data tool.
struct ToolStepRow: View {
  let name: String
  let detail: String?
  @State private var expanded = false

  var body: some View {
    let info = ToolStepInfo.lookup(name)
    VStack(alignment: .leading, spacing: 6) {
      Button {
        withAnimation(.easeInOut(duration: 0.2)) { expanded.toggle() }
      } label: {
        HStack(spacing: 8) {
          Image(systemName: info.symbol)
            .font(.caption2)
          Text(info.step)
          if detail != nil {
            Image(systemName: "chevron.right")
              .font(.caption2.weight(.bold))
              .rotationEffect(.degrees(expanded ? 90 : 0))
          }
        }
        .font(.caption)
        .foregroundStyle(Theme.mutedForeground)
      }
      .buttonStyle(.plain)
      .disabled(detail == nil)

      if expanded, let detail {
        ScrollView(.horizontal) {
          Text(detail)
            .font(.system(.caption, design: .monospaced))
            .padding(10)
        }
        .background(
          Theme.muted, in: RoundedRectangle(cornerRadius: Theme.Radius.control, style: .continuous))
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

// ── Code block ──────────────────────────────────────────────────────

struct CodeBlock: View {
  let language: String?
  let content: String

  var body: some View {
    ScrollView(.horizontal) {
      Text(content)
        .font(.system(.caption, design: .monospaced))
        .textSelection(.enabled)
        .padding(12)
    }
    .background(
      Theme.muted, in: RoundedRectangle(cornerRadius: Theme.Radius.control, style: .continuous))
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
