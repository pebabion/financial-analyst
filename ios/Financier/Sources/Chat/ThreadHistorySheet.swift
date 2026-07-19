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
            description: Text("Your past chats will appear here."))
        } else {
          List {
            ForEach(model.threads) { thread in
              Button {
                dismiss()
                Task { await model.open(thread) }
              } label: {
                VStack(alignment: .leading, spacing: 4) {
                  Text(thread.title)
                    .lineLimit(1)
                    .foregroundStyle(.primary)
                  if let created = thread.createdAt {
                    Text(created, format: .relative(presentation: .named))
                      .font(.footnote)
                      .foregroundStyle(.secondary)
                  }
                }
              }
            }
            .onDelete { offsets in
              let doomed = offsets.map { model.threads[$0] }
              Task {
                for thread in doomed {
                  await model.delete(thread)
                }
              }
            }
          }
          .listStyle(.plain)
        }
      }
      .navigationTitle("History")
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
}
