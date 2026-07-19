import FinancierKit
import SwiftUI
import TellerKit

/// Hosts Teller Connect for one linking session; exists only while a config
/// is active (see ConnectionsView.background) — TellerKit force-decodes its
/// remote config the moment its modifier is in the hierarchy.
private struct TellerConnectHost: View {
  let config: Teller.Config
  @State private var presented = false

  var body: some View {
    Color.clear
      .tellerConnect(isPresented: $presented, config: config)
      .onAppear { presented = true }
  }
}

/// Bank connections, at parity with the web's Connections page: active
/// enrollments with status badges, a separate grayed section for
/// disconnected ones, institution initial avatars, and Teller Connect
/// linking scoped to the active environment (read live from SessionStore,
/// not captured at navigation time).
struct ConnectionsView: View {
  @Environment(SessionStore.self) private var session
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
    .toolbar {
      ToolbarItem(placement: .topBarTrailing) {
        Button {
          Task { await model.beginLinking(environment: session.environment) }
        } label: {
          Image(systemName: "plus")
        }
        .accessibilityLabel("Connect a bank")
      }
    }
    .background {
      if let config = model.connectConfig {
        TellerConnectHost(config: config)
          .id(model.connectSessionID)
      }
    }
    .task { await model.load() }
    .refreshable { await model.load() }
    .alert(
      "Disconnect \(pendingDisconnect?.institutionName ?? "bank")?",
      isPresented: Binding(
        get: { pendingDisconnect != nil }, set: { if !$0 { pendingDisconnect = nil } })
    ) {
      Button("Disconnect", role: .destructive) {
        if let enrollment = pendingDisconnect {
          Task { await model.disconnect(enrollment) }
        }
      }
      Button("Cancel", role: .cancel) {}
    } message: {
      Text("Synced accounts and transactions from this bank will no longer update.")
    }
    .overlay(alignment: .bottom) {
      if let error = model.actionError {
        Label(error, systemImage: "exclamationmark.triangle.fill")
          .font(.footnote)
          .foregroundStyle(Theme.loss)
          .padding(12)
          .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 12))
          .padding()
          .task {
            try? await Task.sleep(for: .seconds(5))
            model.actionError = nil
          }
      }
    }
    .sensoryFeedback(.success, trigger: model.syncTriggered)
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
      Text(
        session.environment == .sandbox
          ? "Connect one of Teller's simulated banks to explore with demo data."
          : "Connect a bank to start syncing your accounts.")
    } actions: {
      Button("Connect a bank") {
        Task { await model.beginLinking(environment: session.environment) }
      }
      .buttonStyle(.borderedProminent)
    }
  }

  private var list: some View {
    List {
      if model.syncTriggered {
        Label("Bank linked — syncing your accounts now.", systemImage: "checkmark.circle.fill")
          .font(.footnote)
          .foregroundStyle(Theme.gain)
      }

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
          Text("Balances and transactions sync on a schedule.")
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

/// One enrollment: initial avatar, name, status line, Active badge — the
/// native translation of the web's connection row + InstitutionLogo fallback.
/// `onDisconnect` (active rows only) adds a visible affordance — an ellipsis
/// menu — because swipe actions alone are undiscoverable (the web shows an
/// explicit Disconnect button).
struct EnrollmentRow: View {
  let enrollment: Enrollment
  var onDisconnect: (() -> Void)?

  private var isActive: Bool { enrollment.disconnectedAt == nil }

  private static let stopWords: Set<String> = ["of", "the", "and", "for", "&"]

  /// Up to two initials, skipping connector words: "Bank of America" → "BA".
  private var initials: String {
    let words = enrollment.institutionName.split(separator: " ").map(String.init)
    let meaningful = words.filter { !Self.stopWords.contains($0.lowercased()) }
    let source = meaningful.isEmpty ? words : meaningful
    return source.prefix(2).compactMap(\.first).map(String.init).joined().uppercased()
  }

  var body: some View {
    HStack(spacing: 12) {
      RoundedRectangle(cornerRadius: 8)
        .fill(isActive ? Theme.tint.opacity(0.12) : Color.gray.opacity(0.15))
        .frame(width: 36, height: 36)
        .overlay {
          Text(initials.isEmpty ? "•" : initials)
            .font(.footnote.weight(.semibold))
            .foregroundStyle(isActive ? Theme.tint : Color.secondary)
        }
      VStack(alignment: .leading, spacing: 2) {
        Text(enrollment.institutionName)
          .font(.body.weight(.medium))
        if let disconnectedAt = enrollment.disconnectedAt {
          Text("Disconnected \(disconnectedAt, format: .relative(presentation: .named))")
            .font(.footnote)
            .foregroundStyle(.secondary)
        } else {
          Text("Connected \(enrollment.createdAt, format: .relative(presentation: .named))")
            .font(.footnote)
            .foregroundStyle(.secondary)
        }
      }
      Spacer()
      if isActive {
        HStack(spacing: 5) {
          Circle().fill(Theme.gain).frame(width: 6, height: 6)
          Text("Active")
            .font(.caption.weight(.medium))
            .foregroundStyle(Theme.gain)
        }
        .padding(.horizontal, 8)
        .padding(.vertical, 4)
        .background(Theme.gain.opacity(0.12), in: Capsule())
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
