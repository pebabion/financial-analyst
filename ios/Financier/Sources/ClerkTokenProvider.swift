import ClerkKit
import FinancierKit
import Foundation

/// Bridges Clerk's session into FinancierKit's `TokenProvider` seam: a fresh
/// short-lived JWT per request (the SDK caches/refreshes internally), same
/// pattern as the web client's `authHook`.
struct ClerkTokenProvider: TokenProvider {
  func token() async throws -> String {
    guard let session = await Clerk.shared.session,
      let jwt = try await session.getToken()
    else {
      throw APIError.http(status: 401, body: "No active Clerk session")
    }
    return jwt
  }
}

#if DEBUG
  /// Decodes a JWT's payload without verifying it — DEBUG-only, for inspecting
  /// what claims (especially `azp`) tokens minted by the native SDK carry.
  /// The empirical check behind the azp_permitted() change in PR #86.
  enum TokenClaims {
    static func decodePayload(_ jwt: String) -> [String: Any]? {
      let segments = jwt.split(separator: ".")
      guard segments.count == 3 else { return nil }
      var base64 = String(segments[1])
        .replacingOccurrences(of: "-", with: "+")
        .replacingOccurrences(of: "_", with: "/")
      while base64.count % 4 != 0 { base64 += "=" }
      guard let data = Data(base64Encoded: base64),
        let object = try? JSONSerialization.jsonObject(with: data)
      else { return nil }
      return object as? [String: Any]
    }
  }
#endif
