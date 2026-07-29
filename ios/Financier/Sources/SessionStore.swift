import FinancierKit
import Foundation
import Observation

/// App-wide session state: the user's plan. Loaded once after sign-in and read
/// by features that gate on Pro. Server-side entitlement clamps remain
/// authoritative; this mirrors them.
@MainActor
@Observable
final class SessionStore {
  private(set) var hasPro = false
  private(set) var loaded = false

  let backend: BackendClient

  init(backend: BackendClient) {
    self.backend = backend
  }

  func load() async {
    if let jwt = try? await ClerkTokenProvider().token() {
      hasPro = SessionClaims.hasProPlan(jwt)
    }
    loaded = true
  }
}
