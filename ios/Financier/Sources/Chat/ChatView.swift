import FinancierKit
import SwiftUI

struct ChatView: View {
  @State private var model: ChatViewModel
  @State private var draft = ""
  @State private var historyPresented = false

  init(client: AgentClient, backend: BackendClient) {
    _model = State(initialValue: ChatViewModel(client: client, backend: backend))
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
        composer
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
            MessageRow(message: message)
              .id(message.id)
          }
          if model.isStreaming, model.messages.last?.role == .user {
            TypingIndicator()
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
      .foregroundStyle(Theme.loss)
      .padding(12)
      .frame(maxWidth: .infinity, alignment: .leading)
      .background(Theme.loss.opacity(0.1), in: RoundedRectangle(cornerRadius: 12))
  }

  // ── Empty state ─────────────────────────────────────────────────

  private static let suggestions = [
    "What's my total balance across accounts?",
    "What did I spend the most on last month?",
    "Any transactions that look unusual?",
  ]

  private var emptyState: some View {
    VStack(spacing: 12) {
      Spacer()
      Image(systemName: "bubble.left.and.text.bubble.right.fill")
        .font(.system(size: 40))
        .foregroundStyle(Theme.tint)
      Text("Ask about your money")
        .font(.title3.bold())
      Text("The agent answers from your synced accounts and transactions.")
        .font(.subheadline)
        .foregroundStyle(.secondary)
        .multilineTextAlignment(.center)
        .padding(.horizontal, 40)
      if let error = model.errorMessage {
        errorBanner(error).padding(.horizontal)
      }
      Spacer()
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
              .background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 14))
          }
          .buttonStyle(.plain)
        }
      }
      .padding(.horizontal)
      .padding(.bottom, 4)
    }
  }

  // ── Composer ────────────────────────────────────────────────────

  private var composer: some View {
    HStack(alignment: .bottom, spacing: 10) {
      TextField("Ask about your finances…", text: $draft, axis: .vertical)
        .lineLimit(1...4)
        .padding(.horizontal, 14)
        .padding(.vertical, 10)
        .background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 20))
        .onSubmit(sendDraft)

      if model.isStreaming {
        Button {
          model.stopStreaming()
        } label: {
          Image(systemName: "stop.circle.fill")
            .font(.system(size: 30))
            .foregroundStyle(Theme.tint)
        }
        .accessibilityLabel("Stop generating")
      } else {
        Button(action: sendDraft) {
          Image(systemName: "arrow.up.circle.fill")
            .font(.system(size: 30))
            .foregroundStyle(
              draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
                ? AnyShapeStyle(.tertiary) : AnyShapeStyle(Theme.tint))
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
