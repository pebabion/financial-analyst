import FinancierKit
import StripeFinancialConnections
import SwiftUI
import UIKit

/// Presents the Stripe Financial Connections sheet for one linking session.
/// Mounted (via ConnectionsView.background) only while a session is pending
/// and keyed by `.id(pending.id)` so each session gets a fresh presentation.
///
/// The sheet is presented from the window's top-most view controller, not from
/// this representable's own controller: a UIViewControllerRepresentable placed
/// in `.background` isn't reliably in the presentation hierarchy, so presenting
/// from it silently no-ops.
private struct StripeLinkHost: UIViewControllerRepresentable {
  let pending: ConnectionsViewModel.PendingLink
  let onResult: (ConnectionsViewModel.LinkOutcome) -> Void

  func makeCoordinator() -> Coordinator { Coordinator() }

  func makeUIViewController(context: Context) -> UIViewController {
    context.coordinator.present(clientSecret: pending.clientSecret, onResult: onResult)
    return UIViewController()
  }

  func updateUIViewController(_ controller: UIViewController, context: Context) {}

  @MainActor final class Coordinator {
    // Retained for the flow's lifetime; the sheet is otherwise deallocated.
    private var sheet: FinancialConnectionsSheet?

    func present(
      clientSecret: String,
      onResult: @escaping (ConnectionsViewModel.LinkOutcome) -> Void
    ) {
      guard sheet == nil else { return }
      let sheet = FinancialConnectionsSheet(
        financialConnectionsSessionClientSecret: clientSecret,
        returnURL: AppConfig.stripeReturnURL)
      self.sheet = sheet
      // Defer a run loop so the presenting controller is settled in the window.
      DispatchQueue.main.async {
        guard let presenter = Self.topViewController() else {
          onResult(.failed("Couldn't open the bank-linking screen."))
          return
        }
        sheet.present(from: presenter) { result in
          switch result {
          case .completed(let session):
            onResult(.completed(accountsLinked: !session.accounts.data.isEmpty))
          case .canceled:
            onResult(.canceled)
          case .failed(let error):
            onResult(.failed(error.localizedDescription))
          }
        }
      }
    }

    /// Top-most presented controller of the active foreground window scene.
    private static func topViewController() -> UIViewController? {
      let scene = UIApplication.shared.connectedScenes
        .compactMap { $0 as? UIWindowScene }
        .first { $0.activationState == .foregroundActive }
      var top = scene?.windows.first(where: \.isKeyWindow)?.rootViewController
      while let presented = top?.presentedViewController { top = presented }
      return top
    }
  }
}

/// Bank connections, at parity with the web's Connections page: active
/// enrollments with status badges, a separate grayed section for
/// disconnected ones, institution initial avatars, and Stripe Financial
/// Connections linking (the Pro gate enforced server-side).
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
    .toolbar {
      ToolbarItem(placement: .topBarTrailing) {
        Button {
          Task { await model.beginLinking() }
        } label: {
          Image(systemName: "plus")
        }
        .accessibilityLabel("Connect a bank")
      }
    }
    .background {
      if let pending = model.pendingLink {
        StripeLinkHost(pending: pending) { outcome in
          Task { await model.handleLinkResult(outcome) }
        }
        .id(pending.id)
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
      Text("Connect a bank to start syncing your accounts.")
    } actions: {
      Button("Connect a bank") {
        Task { await model.beginLinking() }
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

      if !model.needsAttention.isEmpty {
        Section("Needs attention") {
          ForEach(model.needsAttention) { enrollment in
            EnrollmentRow(enrollment: enrollment) {
              pendingDisconnect = enrollment
            } onReconnect: {
              Task { await model.beginLinking(enrollment: enrollment) }
            }
          }
        }
      }

      if !model.disconnected.isEmpty {
        Section("Disconnected") {
          ForEach(model.disconnected) { enrollment in
            EnrollmentRow(
              enrollment: enrollment,
              onReconnect: {
                Task { await model.beginLinking(enrollment: enrollment) }
              })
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
  var onReconnect: (() -> Void)?

  private var isActive: Bool { enrollment.state == .active }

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
        if enrollment.state == .needsAttention {
          Text("Authentication needs to be renewed")
            .font(.footnote)
            .foregroundStyle(.secondary)
        } else if let disconnectedAt = enrollment.disconnectedAt {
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
      if enrollment.state == .needsAttention {
        Text("Needs attention")
          .font(.caption.weight(.medium))
          .foregroundStyle(.orange)
      }
      if let onReconnect {
        Button(enrollment.state == .disconnected ? "Connect again" : "Reconnect") {
          onReconnect()
        }
        .buttonStyle(.bordered)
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
