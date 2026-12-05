import FinancierKit
import Foundation
import Observation

@MainActor
@Observable
final class ConnectionsViewModel {
  private(set) var enrollments: [Enrollment] = []
  private(set) var loadState: LoadState = .loading
  /// Transient action errors (disconnect failures) — load failures use
  /// loadState so the screen can offer a real retry instead of a toast.
  var actionError: String?

  enum LoadState: Equatable {
    case loading
    case loaded
    case failed
  }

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
}
