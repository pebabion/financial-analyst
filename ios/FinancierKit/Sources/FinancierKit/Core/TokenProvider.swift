import Foundation

/// Supplies a fresh auth token per request. The app injects Clerk's session
/// (tokens are short-lived, so callers must not cache what this returns) —
/// mirrors the web client's `authHook` in `frontend/src/lib/agent.ts`.
/// FinancierKit never imports the Clerk SDK; this protocol is the seam.
public protocol TokenProvider: Sendable {
  func token() async throws -> String
}

/// Fixed-token provider, for tests and the LangGraph e2e stub authenticator
/// (`Bearer e2e-<user>:<env>`, see `agent/langgraph.e2e.json`).
public struct StaticTokenProvider: TokenProvider {
  private let value: String

  public init(_ value: String) {
    self.value = value
  }

  public func token() async throws -> String {
    value
  }
}
