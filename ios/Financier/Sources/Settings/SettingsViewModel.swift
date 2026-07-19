import FinancierKit
import Foundation
import Observation

@MainActor
@Observable
final class SettingsViewModel {
  private(set) var environment: TellerEnvironment = .sandbox
  private(set) var loaded = false
  private(set) var switchingEnvironment = false
  private(set) var syncState: SyncState = .idle
  var proRequiredAlert = false
  var errorMessage: String?

  enum SyncState: Equatable {
    case idle, running, done
  }

  let backend: BackendClient

  init(backend: BackendClient) {
    self.backend = backend
  }

  func load() async {
    do {
      environment = try await backend.settings().tellerEnvironment
      loaded = true
    } catch {
      errorMessage = "Couldn't load settings."
    }
  }

  /// PUT the new environment. A 403 means the plan doesn't include live —
  /// explain, don't upsell (App Store rules: no purchase flow, no
  /// go-to-our-website copy).
  func setEnvironment(_ new: TellerEnvironment) async {
    guard new != environment else { return }
    let previous = environment
    environment = new  // optimistic; picker feels instant
    switchingEnvironment = true
    defer { switchingEnvironment = false }
    do {
      environment = try await backend.updateSettings(environment: new).tellerEnvironment
    } catch APIError.http(403, _) {
      environment = previous
      proRequiredAlert = true
    } catch {
      environment = previous
      errorMessage = "Couldn't switch environments."
    }
  }

  func syncNow() async {
    syncState = .running
    do {
      try await backend.triggerSync()
      syncState = .done
      try? await Task.sleep(for: .seconds(3))
      if syncState == .done { syncState = .idle }
    } catch {
      syncState = .idle
      errorMessage = "Couldn't start a sync."
    }
  }
}
