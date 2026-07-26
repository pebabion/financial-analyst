import FinancierKit
import Foundation
import Observation

@MainActor
@Observable
final class ConnectionsViewModel {
  private(set) var enrollments: [Enrollment] = []
  private(set) var loadState: LoadState = .loading
  private(set) var linking = false
  /// Set once a link completes so the view can show a success banner + haptic.
  private(set) var syncTriggered = false
  /// Transient action errors (disconnect/link failures) — load failures use
  /// loadState so the screen can offer a real retry instead of a toast.
  var actionError: String?

  enum LoadState: Equatable {
    case loading
    case loaded
    case failed
  }

  /// A minted Stripe Financial Connections session. Non-nil drives the native
  /// `FinancialConnectionsSheet` (see ConnectionsView.background).
  struct PendingLink: Identifiable, Equatable {
    /// Backend session id, posted to `/stripe/link-session/complete`.
    let id: String
    let clientSecret: String
  }

  /// How the native sheet finished, reported back by the presenter.
  enum LinkOutcome: Equatable {
    case completed(accountsLinked: Bool)
    case canceled
    case failed(String)
  }

  private(set) var pendingLink: PendingLink?

  private let backend: BackendClient

  var active: [Enrollment] { enrollments.filter { $0.state == .active } }
  var needsAttention: [Enrollment] { enrollments.filter { $0.state == .needsAttention } }
  var disconnected: [Enrollment] { enrollments.filter { $0.state == .disconnected } }

  init(backend: BackendClient) {
    self.backend = backend
  }

  func load() async {
    if enrollments.isEmpty { loadState = .loading }
    do {
      enrollments = try await backend.connections()
      loadState = .loaded
    } catch {
      if enrollments.isEmpty { loadState = .failed }
    }
  }

  func disconnect(_ enrollment: Enrollment) async {
    do {
      try await backend.deleteConnection(id: enrollment.id)
      await load()
    } catch {
      actionError = "Couldn't disconnect \(enrollment.institutionName)."
    }
  }

  // ── Bank linking (Stripe Financial Connections) ─────────────────

  /// Mint a session and hand its client secret to the sheet. Demo/Live and the
  /// Pro gate are enforced server-side, so the client passes no environment — a
  /// 403 means Live was requested without Pro. Mirrors web `useStripeLink.open`.
  func beginLinking(enrollment: Enrollment? = nil) async {
    guard pendingLink == nil, !linking else { return }
    do {
      let session = try await backend.createLinkSession(enrollmentID: enrollment?.id)
      pendingLink = PendingLink(id: session.id, clientSecret: session.clientSecret)
    } catch APIError.http(403, _) {
      actionError = "Live banks need Pro. Switch to Demo, or upgrade on the web."
    } catch {
      actionError = "Couldn't start bank linking. Is the backend reachable?"
    }
  }

  /// The sheet finished. Persist only when accounts were actually linked —
  /// closing the sheet without linking is not an error — then refresh.
  func handleLinkResult(_ outcome: LinkOutcome) async {
    guard let pending = pendingLink else { return }
    pendingLink = nil
    switch outcome {
    case .completed(let accountsLinked):
      guard accountsLinked else { return }
      linking = true
      defer { linking = false }
      do {
        _ = try await backend.completeLinkSession(sessionID: pending.id)
        syncTriggered = true
        await load()
      } catch {
        actionError = "Linked with your bank, but saving the connection failed. Try again."
      }
    case .canceled:
      break
    case .failed(let message):
      actionError = message
    }
  }
}
