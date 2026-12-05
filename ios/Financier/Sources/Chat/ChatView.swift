import ClerkKit
import FinancierKit
import SwiftUI

struct ChatView: View {
  @Environment(Clerk.self) private var clerk
  @Environment(SessionStore.self) private var session
  @State private var model: ChatViewModel
  @State private var draft = ""
  @State private var historyPresented = false

  init(client: AgentClient) {
    _model = State(initialValue: ChatViewModel(client: client))
  }

  var body: some View {
    NavigationStack {
      Group {
        if model.messages.isEmpty {
          emptyState
        } else {
          transcript
        }
      }
      .navigationTitle("Chat")
      .navigationBarTitleDisplayMode(.inline)
      .toolbar {
        ToolbarItem(placement: .topBarLeading) {
          Button {
            historyPresented = true
          } label: {
            Image(systemName: "clock.arrow.circlepath")
          }
          .accessibilityLabel("Chat history")
        }
        ToolbarItem(placement: .topBarTrailing) {
          Button {
            model.startNewChat()
          } label: {
            Image(systemName: "square.and.pencil")
          }
          .accessibilityLabel("New chat")
          .disabled(model.messages.isEmpty)
        }
      }
      .safeAreaInset(edge: .bottom) {
        footer
      }
      .sheet(isPresented: $historyPresented) {
        ThreadHistorySheet(model: model)
      }
    }
    #if DEBUG
      .task {
        let args = ProcessInfo.processInfo.arguments
        if let index = args.firstIndex(of: "-chatAutosend"), args.indices.contains(index + 1) {
          model.send(args[index + 1])
        }
      }
    #endif
  }

  // ── Transcript ──────────────────────────────────────────────────

  private var transcript: some View {
    ScrollViewReader { proxy in
      ScrollView {
        LazyVStack(alignment: .leading, spacing: 16) {
          ForEach(model.messages) { message in
            MessageRow(
              message: message,
              isRunning: model.isStreaming && message.id == model.messages.last?.id
                && message.role == .assistant,
              activity: model.activityLabel
            )
            .id(message.id)
          }
          if model.isStreaming, model.messages.last?.role == .user {
            // No assistant output yet — show the activity line alone,
            // like the web's bare StepsTimeline.
            HStack(spacing: 6) {
              Image(systemName: "sparkle").font(.caption2)
              Text(model.activityLabel)
            }
            .font(.caption)
            .foregroundStyle(Theme.mutedForeground)
          }
          if let error = model.errorMessage {
            errorBanner(error)
          }
          Color.clear.frame(height: 1).id("bottom")
        }
        .padding(.horizontal)
        .padding(.top, 8)
      }
      .scrollDismissesKeyboard(.interactively)
      .onChange(of: model.messages) {
        withAnimation(.easeOut(duration: 0.15)) {
          proxy.scrollTo("bottom")
        }
      }
    }
  }

  private func errorBanner(_ message: String) -> some View {
    Label(message, systemImage: "exclamationmark.triangle.fill")
      .font(.footnote)
      .foregroundStyle(Theme.negative)
      .padding(12)
      .frame(maxWidth: .infinity, alignment: .leading)
      .background(
        Theme.negative.opacity(0.1),
        in: RoundedRectangle(cornerRadius: Theme.Radius.control, style: .continuous))
  }

  // ── Empty state ─────────────────────────────────────────────────

  /// The web's suggestion pills, verbatim.
  private static let suggestions = [
    "How much did I spend last month?",
    "How has my net worth changed over time?",
    "What's safe to spend before my next paycheck?",
    "Summarize my account balances.",
  ]

  /// "Good morning" / "Good afternoon" / "Good evening" by local hour,
  /// port of the web's `greetingForHour`.
  static func greeting(hour: Int) -> String {
    if hour < 12 { return "Good morning" }
    if hour < 18 { return "Good afternoon" }
    return "Good evening"
  }

  private var emptyState: some View {
    VStack(spacing: 12) {
      Spacer()
      Text("\(Self.greeting(hour: Calendar.current.component(.hour, from: Date()))), \(firstName)")
        .font(.title.weight(.semibold))
        .multilineTextAlignment(.center)
      Text(
        session.canStartRun
          ? "Ask anything about your accounts, spending, or what's safe to spend."
          : "Your previous conversations are still available."
      )
      .font(.body)
      .foregroundStyle(Theme.mutedForeground)
      .multilineTextAlignment(.center)
      .padding(.horizontal, 24)
      if let error = model.errorMessage {
        errorBanner(error).padding(.horizontal)
      }
      Spacer()
      if session.canStartRun {
        VStack(spacing: 8) {
          ForEach(Self.suggestions, id: \.self) { suggestion in
            Button {
              model.send(suggestion)
            } label: {
              Text(suggestion)
                .font(.subheadline)
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.horizontal, 14)
                .padding(.vertical, 12)
                .background(
                  RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous)
                    .strokeBorder(Theme.border, lineWidth: 1))
            }
            .buttonStyle(.plain)
          }
        }
        .padding(.horizontal)
        .padding(.bottom, 4)
      }
    }
  }

  private var firstName: String {
    clerk.user?.firstName ?? "there"
  }

  // ── Composer / run gate ─────────────────────────────────────────

  /// The web gates only NEW runs — history stays readable. Free users and
  /// bank-less users see an explainer panel instead of the composer.
  @ViewBuilder
  private var footer: some View {
    if !session.loaded {
      gatePanel(title: nil, message: "Checking your plan…")
        .redacted(reason: .placeholder)
    } else if !session.hasPro {
      gatePanel(
        title: "Your finance assistant is a Pro feature",
        message:
          "Your conversation history stays available. Upgrade on the web to ask new questions grounded in your accounts and transactions.")
    } else if session.hasAccounts != true {
      gatePanel(
        title: "Connect a bank to ask a new question",
        message:
          "Your conversation history stays available. New questions need a linked bank, and bank linking returns to the app soon.")
    } else {
      composer
    }
  }

  private func gatePanel(title: String?, message: String) -> some View {
    VStack(alignment: .leading, spacing: 4) {
      if let title {
        Text(title)
          .font(.subheadline.weight(.medium))
      }
      Text(message)
        .font(.footnote)
        .foregroundStyle(Theme.mutedForeground)
    }
    .frame(maxWidth: .infinity, alignment: .leading)
    .padding(14)
    .background(
      RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous)
        .strokeBorder(Theme.border, style: StrokeStyle(lineWidth: 1, dash: [4, 4])))
    .padding(.horizontal)
    .padding(.vertical, 8)
    .background(.bar)
  }

  private var composer: some View {
    HStack(alignment: .bottom, spacing: 10) {
      TextField("Ask about your finances…", text: $draft, axis: .vertical)
        .lineLimit(1...4)
        .padding(.horizontal, 14)
        .padding(.vertical, 10)
        .background(
          Theme.muted, in: RoundedRectangle(cornerRadius: 20, style: .continuous))
        .onSubmit(sendDraft)

      if model.isStreaming {
        Button {
          model.stopStreaming()
        } label: {
          Image(systemName: "stop.circle.fill")
            .font(.system(size: 30))
            .foregroundStyle(Theme.primary)
        }
        .accessibilityLabel("Stop generating")
      } else {
        Button(action: sendDraft) {
          Image(systemName: "arrow.up.circle.fill")
            .font(.system(size: 30))
            .foregroundStyle(
              draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
                ? AnyShapeStyle(.tertiary) : AnyShapeStyle(Theme.primary))
        }
        .disabled(draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
        .accessibilityLabel("Send")
      }
    }
    .padding(.horizontal)
    .padding(.vertical, 8)
    .background(.bar)
  }

  private func sendDraft() {
    let text = draft
    draft = ""
    model.send(text)
  }
}
