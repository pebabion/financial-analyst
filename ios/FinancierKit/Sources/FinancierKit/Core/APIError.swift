import Foundation

public enum APIError: Error, Sendable, Equatable {
  /// The response was not an HTTP response at all.
  case invalidResponse
  /// A non-2xx status; `body` carries the (possibly truncated) response text.
  case http(status: Int, body: String)
}

extension APIError: LocalizedError {
  public var errorDescription: String? {
    switch self {
    case .invalidResponse:
      return "Invalid response from server"
    case .http(let status, let body):
      return "HTTP \(status): \(body)"
    }
  }
}
