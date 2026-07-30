import FinancierKit
import Foundation
import Observation

/// App-wide session state: the user's plan, plus whether any bank is linked
/// (chat's run gate needs both). Loaded once after sign-in. Server-side
/// entitlement clamps remain authoritative; this mirrors them.
@MainActor
@Observable
final class SessionStore {
  private(set) var hasPro = false
  /// nil until checked; the web only checks accounts for Pro users too.
  private(set) var hasAccounts: Bool?
  private(set) var loaded = false

  let backend: BackendClient

  init(backend: BackendClient) {
    self.backend = backend
  }

  /// The web's `canStartRun`: Pro plus at least one linked bank.
  var canStartRun: Bool {
    loaded && hasPro && (hasAccounts ?? false)
  }

  func load() async {
    if let jwt = try? await ClerkTokenProvider().token() {
      hasPro = SessionClaims.hasProPlan(jwt)
    }
    if hasPro {
      hasAccounts = (try? await backend.accounts())?.isEmpty == false
    }
    loaded = true
  }
}
