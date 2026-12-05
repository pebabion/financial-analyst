import FinancierKit
import SwiftUI

/// Bank connections, at parity with the web's Connections page: active
/// enrollments with status badges, a separate grayed section for
/// disconnected ones, and institution logos. Linking a bank arrives with
/// Plaid Link; until then this screen lists and disconnects connections.
struct ConnectionsView: View {
  @State private var model: ConnectionsViewModel
  @State private var pendingDisconnect: Enrollment?

  init(backend: BackendClient) {
    _model = State(initialValue: ConnectionsViewModel(backend: backend))
  }

  var body: some View {
    Group {
      switch model.loadState {
      case .loading:
        loadingList
      case .failed:
        ContentUnavailableView {
          Label("Couldn't load connections", systemImage: "wifi.exclamationmark")
        } description: {
          Text("Check your connection and try again.")
        } actions: {
          Button("Retry") {
            Task { await model.load() }
          }
          .buttonStyle(.borderedProminent)
        }
      case .loaded where model.enrollments.isEmpty:
        emptyState
      case .loaded:
        list
      }
    }
    .navigationTitle("Connections")
    .task { await model.load() }
    .refreshable { await model.load() }
    .alert(
      "Disconnect \(pendingDisconnect?.institutionName ?? "this bank")?",
      isPresented: Binding(
        get: { pendingDisconnect != nil }, set: { if !$0 { pendingDisconnect = nil } })
    ) {
      Button("Disconnect bank", role: .destructive) {
        if let enrollment = pendingDisconnect {
          Task { await model.disconnect(enrollment) }
        }
      }
      Button("Cancel", role: .cancel) {}
    } message: {
      Text(
        "This stops future balance and transaction updates. Existing financial history stays stored, but will no longer appear in your accounts or assistant.")
    }
    .overlay(alignment: .bottom) {
      if let error = model.actionError {
        Label(error, systemImage: "exclamationmark.triangle.fill")
          .font(.footnote)
          .foregroundStyle(Theme.negative)
          .padding(12)
          .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 12))
          .padding()
          .task {
            try? await Task.sleep(for: .seconds(5))
            model.actionError = nil
          }
      }
    }
  }

  // ── States ──────────────────────────────────────────────────────

  private var loadingList: some View {
    List {
      ForEach(0..<3, id: \.self) { _ in
        EnrollmentRow(
          enrollment: Enrollment(
            id: "placeholder", institutionName: "Placeholder Bank",
            createdAt: Date(), disconnectedAt: nil))
      }
    }
    .redacted(reason: .placeholder)
    .disabled(true)
  }

  private var emptyState: some View {
    ContentUnavailableView {
      Label("No banks linked", systemImage: "building.columns")
    } description: {
      Text("Bank linking is moving to a new provider and will be back in the app soon.")
    }
  }

  private var list: some View {
    List {
      if !model.active.isEmpty {
        Section {
          ForEach(model.active) { enrollment in
            EnrollmentRow(enrollment: enrollment) {
              pendingDisconnect = enrollment
            }
            .swipeActions {
              Button("Disconnect", role: .destructive) {
                pendingDisconnect = enrollment
              }
            }
          }
        } footer: {
          Text("Securely linked bank accounts. Balances and transactions stay in sync automatically.")
        }
      }

      if !model.needsAttention.isEmpty {
        Section("Needs attention") {
          ForEach(model.needsAttention) { enrollment in
            EnrollmentRow(enrollment: enrollment) {
              pendingDisconnect = enrollment
            }
          }
        }
      }

      if !model.disconnected.isEmpty {
        Section("Disconnected") {
          ForEach(model.disconnected) { enrollment in
            EnrollmentRow(enrollment: enrollment)
              .opacity(0.6)
          }
        }
      }
    }
  }
}

/// One enrollment: institution logo (bundled SVG or monogram, like the web's
/// InstitutionLogo), name, status line, Active badge. `onDisconnect` (active
/// rows only) adds a visible affordance — an ellipsis menu — because swipe
/// actions alone are undiscoverable (the web shows an explicit Disconnect
/// button).
struct EnrollmentRow: View {
  let enrollment: Enrollment
  var onDisconnect: (() -> Void)?

  private var isActive: Bool { enrollment.state == .active }

  var body: some View {
    HStack(spacing: 12) {
      InstitutionLogoView(name: enrollment.institutionName)
        .grayscale(isActive ? 0 : 1)
      VStack(alignment: .leading, spacing: 2) {
        Text(enrollment.institutionName)
          .font(.body.weight(.medium))
        if enrollment.state == .needsAttention {
          Text("Authentication needs to be renewed")
            .font(.footnote)
            .foregroundStyle(.secondary)
        } else if let disconnectedAt = enrollment.disconnectedAt {
          // The web shows absolute dates (`formatDate` → toLocaleDateString).
          Text("Disconnected \(disconnectedAt, format: .dateTime.day().month(.defaultDigits).year())")
            .font(.footnote)
            .foregroundStyle(.secondary)
        } else {
          Text("Connected \(enrollment.createdAt, format: .dateTime.day().month(.defaultDigits).year())")
            .font(.footnote)
            .foregroundStyle(.secondary)
        }
      }
      Spacer()
      if isActive {
        HStack(spacing: 5) {
          Circle().fill(Theme.positive).frame(width: 6, height: 6)
          Text("Active")
            .font(.caption.weight(.medium))
            .foregroundStyle(Theme.positive)
        }
        .padding(.horizontal, 8)
        .padding(.vertical, 4)
        .background(Theme.positive.opacity(0.12), in: Capsule())
      }
      if enrollment.state == .needsAttention {
        HStack(spacing: 5) {
          Circle().fill(Theme.warning).frame(width: 6, height: 6)
          Text("Needs attention")
            .font(.caption.weight(.medium))
            .foregroundStyle(Theme.warning)
        }
        .padding(.horizontal, 8)
        .padding(.vertical, 4)
        .background(Theme.warning.opacity(0.15), in: Capsule())
      }
      if let onDisconnect {
        Menu {
          Button("Disconnect", systemImage: "bolt.slash", role: .destructive) {
            onDisconnect()
          }
        } label: {
          Image(systemName: "ellipsis")
            .foregroundStyle(.secondary)
            .frame(width: 28, height: 28)
            .contentShape(Rectangle())
        }
        .accessibilityLabel("Options for \(enrollment.institutionName)")
      }
    }
  }
}
