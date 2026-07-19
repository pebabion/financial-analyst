import FinancierKit
import Foundation
import Observation
import TellerKit

@MainActor
@Observable
final class ConnectionsViewModel {
  private(set) var enrollments: [Enrollment] = []
  private(set) var loading = false
  private(set) var linking = false
  private(set) var syncTriggered = false
  var errorMessage: String?

  /// Non-nil while the Teller Connect sheet should be presented.
  var connectConfig: Teller.Config?
  /// New identity per linking session so the host view remounts cleanly.
  private(set) var connectSessionID = UUID()

  private let backend: BackendClient
  private let environment: TellerEnvironment

  init(backend: BackendClient, environment: TellerEnvironment) {
    self.backend = backend
    self.environment = environment
  }

  func load() async {
    loading = true
    defer { loading = false }
    do {
      enrollments = try await backend.connections()
      errorMessage = nil
    } catch {
      errorMessage = "Couldn't load connections."
    }
  }

  func delete(_ enrollment: Enrollment) async {
    do {
      try await backend.deleteConnection(id: enrollment.id)
      enrollments.removeAll { $0.id == enrollment.id }
    } catch {
      errorMessage = "Couldn't remove \(enrollment.institutionName)."
    }
  }

  // ── Teller Connect ──────────────────────────────────────────────

  /// The user's app environment maps to Teller's: sandbox → sandbox; live →
  /// the tier in AppConfig (development by default — free, real banks),
  /// mirroring the web's useTellerConnect.
  private var tellerEnvironment: Teller.Config.Environment {
    environment == .sandbox ? .sandbox : AppConfig.tellerLiveEnvironment
  }

  func beginLinking() async {
    do {
      let applicationId = try await backend.tellerConnectConfig().applicationId
      connectSessionID = UUID()
      connectConfig = Teller.Config(
        appId: applicationId,
        environment: tellerEnvironment,
        products: [.transactions, .balance]
      ) { [weak self] completion in
        guard let self else { return }
        Task { @MainActor in
          switch completion {
          case .enrollment(let authorization):
            self.connectConfig = nil
            await self.save(authorization)
          case .failure(let error):
            self.connectConfig = nil
            self.errorMessage = error.message
          case .exit:
            self.connectConfig = nil
          default:
            break
          }
        }
      }
    } catch {
      errorMessage = "Couldn't start bank linking. Is the backend reachable?"
    }
  }

  /// Persist the enrollment server-side and kick a sync. The access token is
  /// forwarded once and never stored on device.
  private func save(_ authorization: Teller.Authorization) async {
    linking = true
    defer { linking = false }
    do {
      let name = authorization.enrollment.institution.name
      _ = try await backend.createConnection(
        CreateEnrollmentRequest(
          enrollmentId: authorization.enrollment.id,
          accessToken: authorization.accessToken,
          // TellerKit surfaces only the institution name (the web widget
          // also gives an id) — slug the name; sync fills canonical ids
          // on accounts from the Teller API.
          institutionId: name.lowercased().replacingOccurrences(of: " ", with: "_"),
          institutionName: name))
      try await backend.triggerSync()
      syncTriggered = true
      await load()
    } catch {
      errorMessage = "Linked with your bank, but saving the connection failed. Try again."
    }
  }
}
