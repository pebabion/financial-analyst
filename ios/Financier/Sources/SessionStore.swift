import FinancierKit
import Foundation
import Observation

/// App-wide session state: the active environment (Demo/Live) and the user's
/// plan. The iOS counterpart of the web's `SettingsContext` — loaded once
/// after sign-in, updated by Settings, read by every feature that scopes to an
/// environment. Server-side clamps remain authoritative; this mirrors them.
@MainActor
@Observable
final class SessionStore {
  private(set) var environment: BankingEnvironment = .sandbox
  private(set) var hasPro = false
  private(set) var loaded = false

  enum EnvironmentChange {
    case changed
    case requiresPro
    case failed
  }

  let backend: BackendClient

  init(backend: BackendClient) {
    self.backend = backend
  }

  func load() async {
    if let jwt = try? await ClerkTokenProvider().token() {
      hasPro = SessionClaims.hasProPlan(jwt)
    }
    if let settings = try? await backend.settings() {
      environment = settings.environment
    }
    // Settle even when the fetch fails (sandbox default, like the web's
    // provider) — otherwise every skeleton stays redacted forever.
    loaded = true
  }

  func setEnvironment(_ new: BankingEnvironment) async -> EnvironmentChange {
    guard new != environment else { return .changed }
    do {
      environment = try await backend.updateSettings(environment: new).environment
      return .changed
    } catch APIError.http(403, _) {
      return .requiresPro
    } catch {
      return .failed
    }
  }
}
