import FinancierKit
import Foundation
import Observation

/// App-wide session state: the active Teller environment and the user's plan.
/// The iOS counterpart of the web's `SettingsContext` — loaded once after
/// sign-in, updated by Settings, read by every feature that scopes to an
/// environment. Server-side clamps remain authoritative; this mirrors them.
@MainActor
@Observable
final class SessionStore {
  private(set) var environment: TellerEnvironment = .sandbox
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
      environment = settings.tellerEnvironment
      loaded = true
    }
  }

  func setEnvironment(_ new: TellerEnvironment) async -> EnvironmentChange {
    guard new != environment else { return .changed }
    do {
      environment = try await backend.updateSettings(environment: new).tellerEnvironment
      return .changed
    } catch APIError.http(403, _) {
      return .requiresPro
    } catch {
      return .failed
    }
  }
}
