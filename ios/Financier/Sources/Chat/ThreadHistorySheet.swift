import FinancierKit
import SwiftUI

struct ThreadHistorySheet: View {
  @Bindable var model: ChatViewModel
  @Environment(\.dismiss) private var dismiss
  @State private var loading = true

  var body: some View {
    NavigationStack {
      Group {
        if loading {
          ProgressView()
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        } else if model.threads.isEmpty {
          ContentUnavailableView(
            "No conversations yet",
            systemImage: "clock.arrow.circlepath",
            description: Text("Your conversations will appear here."))
        } else {
          // Grouped like the web rail: Today / Yesterday / Previous 7 days /
          // Earlier, empty buckets dropped.
          List {
            ForEach(groupThreads(model.threads)) { group in
              Section(group.label) {
                ForEach(group.threads) { thread in
                  row(thread)
                }
                .onDelete { offsets in
                  let doomed = offsets.map { group.threads[$0] }
                  Task {
                    for thread in doomed {
                      await model.delete(thread)
                    }
                  }
                }
              }
            }
          }
          .listStyle(.insetGrouped)
        }
      }
      .navigationTitle("Chats")
      .navigationBarTitleDisplayMode(.inline)
      .toolbar {
        ToolbarItem(placement: .topBarTrailing) {
          Button("Done") { dismiss() }
        }
      }
    }
    .presentationDetents([.medium, .large])
    .task {
      loading = true
      await model.loadHistory()
      loading = false
    }
  }

  private func row(_ thread: AgentThread) -> some View {
    Button {
      dismiss()
      Task { await model.open(thread) }
    } label: {
      HStack {
        Text(thread.title)
          .lineLimit(1)
          .foregroundStyle(.primary)
        Spacer()
        if let stamp = thread.updatedAt ?? thread.createdAt {
          Text(stamp, format: .relative(presentation: .named))
            .font(.footnote)
            .foregroundStyle(.secondary)
        }
      }
    }
    .swipeActions {
      Button("Delete", role: .destructive) {
        Task { await model.delete(thread) }
      }
    }
  }
}
