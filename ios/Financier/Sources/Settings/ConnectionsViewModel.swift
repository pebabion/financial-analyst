import FinancierKit
import Foundation
import Observation
import TellerKit

@MainActor
@Observable
final class ConnectionsViewModel {
  private(set) var enrollments: [Enrollment] = []
  private(set) var loadState: LoadState = .loading
  private(set) var linking = false
  private(set) var syncTriggered = false
  /// Transient action errors (disconnect/link failures) — load failures use
  /// loadState so the screen can offer a real retry instead of a toast.
  var actionError: String?

  enum LoadState: Equatable {
    case loading
    case loaded
    case failed
  }

  /// Non-nil while the Teller Connect sheet should be presented.
  var connectConfig: Teller.Config?
  /// New identity per linking session so the host view remounts cleanly.
  private(set) var connectSessionID = UUID()

  private let backend: BackendClient

  var active: [Enrollment] { enrollments.filter { $0.disconnectedAt == nil } }
  var disconnected: [Enrollment] { enrollments.filter { $0.disconnectedAt != nil } }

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

  // ── Teller Connect ──────────────────────────────────────────────

  /// The user's app environment maps to Teller's: Demo → sandbox; Live →
  /// the tier in AppConfig (development by default — free, real banks),
  /// mirroring the web's useTellerConnect.
  func beginLinking(environment: TellerEnvironment) async {
    do {
      let applicationId = try await backend.tellerConnectConfig().applicationId
      let tellerEnvironment: Teller.Config.Environment =
        environment == .sandbox ? .sandbox : AppConfig.tellerLiveEnvironment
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
            self.actionError = error.message
          case .exit:
            self.connectConfig = nil
          default:
            break
          }
        }
      }
    } catch {
      actionError = "Couldn't start bank linking. Is the backend reachable?"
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
      actionError = "Linked with your bank, but saving the connection failed. Try again."
    }
  }
}
