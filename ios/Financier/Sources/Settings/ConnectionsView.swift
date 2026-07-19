import FinancierKit
import SwiftUI
import TellerKit

/// Hosts Teller Connect for one linking session; exists only while a config
/// is active (see ConnectionsView.background).
private struct TellerConnectHost: View {
  let config: Teller.Config
  @State private var presented = false

  var body: some View {
    Color.clear
      .tellerConnect(isPresented: $presented, config: config)
      .onAppear { presented = true }
  }
}

struct ConnectionsView: View {
  @State private var model: ConnectionsViewModel
  @State private var pendingDeletion: Enrollment?

  init(backend: BackendClient, environment: TellerEnvironment) {
    _model = State(initialValue: ConnectionsViewModel(backend: backend, environment: environment))
  }

  var body: some View {
    Group {
      if model.loading && model.enrollments.isEmpty {
        ProgressView()
          .frame(maxWidth: .infinity, maxHeight: .infinity)
      } else if model.enrollments.isEmpty {
        emptyState
      } else {
        list
      }
    }
    .navigationTitle("Connections")
    .toolbar {
      ToolbarItem(placement: .topBarTrailing) {
        Button {
          Task { await model.beginLinking() }
        } label: {
          Image(systemName: "plus")
        }
        .accessibilityLabel("Link a bank")
      }
    }
    .background {
      // TellerKit's modifier force-decodes its remote config the moment it's
      // in the hierarchy (`try!` in ConnectViewController) — a placeholder
      // appId crashes the app. Mount it only when a real config exists.
      if let config = model.connectConfig {
        TellerConnectHost(config: config)
          .id(model.connectSessionID)
      }
    }
    .task { await model.load() }
    .refreshable { await model.load() }
    .alert(
      "Remove \(pendingDeletion?.institutionName ?? "connection")?",
      isPresented: Binding(get: { pendingDeletion != nil }, set: { if !$0 { pendingDeletion = nil } })
    ) {
      Button("Remove", role: .destructive) {
        if let enrollment = pendingDeletion {
          Task { await model.delete(enrollment) }
        }
      }
      Button("Cancel", role: .cancel) {}
    } message: {
      Text("Synced accounts and transactions from this bank will no longer update.")
    }
    .overlay(alignment: .bottom) {
      if let error = model.errorMessage {
        Label(error, systemImage: "exclamationmark.triangle.fill")
          .font(.footnote)
          .foregroundStyle(Theme.loss)
          .padding(12)
          .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 12))
          .padding()
          .task {
            try? await Task.sleep(for: .seconds(5))
            model.errorMessage = nil
          }
      }
    }
    .sensoryFeedback(.success, trigger: model.syncTriggered)
  }

  private var list: some View {
    List {
      if model.syncTriggered {
        Label("Bank linked — syncing your accounts now.", systemImage: "checkmark.circle.fill")
          .font(.footnote)
          .foregroundStyle(Theme.gain)
      }
      ForEach(model.enrollments) { enrollment in
        HStack(spacing: 12) {
          Image(systemName: "building.columns.fill")
            .font(.title3)
            .foregroundStyle(Theme.tint)
            .frame(width: 36, height: 36)
            .background(Theme.tint.opacity(0.12), in: RoundedRectangle(cornerRadius: 8))
          VStack(alignment: .leading, spacing: 2) {
            Text(enrollment.institutionName)
              .font(.body.weight(.medium))
            Text("Connected \(enrollment.createdAt, format: .relative(presentation: .named))")
              .font(.footnote)
              .foregroundStyle(.secondary)
          }
          Spacer()
          if enrollment.disconnectedAt != nil {
            Text("Disconnected")
              .font(.caption.weight(.medium))
              .foregroundStyle(Theme.loss)
              .padding(.horizontal, 8)
              .padding(.vertical, 4)
              .background(Theme.loss.opacity(0.12), in: Capsule())
          }
        }
        .swipeActions {
          Button("Remove", role: .destructive) {
            pendingDeletion = enrollment
          }
        }
      }
    }
  }

  private var emptyState: some View {
    ContentUnavailableView {
      Label("No banks linked", systemImage: "building.columns")
    } description: {
      Text("Link a bank to sync accounts, balances, and transactions.")
    } actions: {
      Button("Link a bank") {
        Task { await model.beginLinking() }
      }
      .buttonStyle(.borderedProminent)
    }
  }
}
