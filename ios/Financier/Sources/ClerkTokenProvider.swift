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

/// Reads the app's own session-token claims WITHOUT verifying them — for
/// display decisions only (the plan badge, greying the locked Live
/// environment; the iOS counterpart of the web's `useAuth().has()`).
/// Authorization is always the server's job: a tampered claim here changes
/// pixels, not access.
enum SessionClaims {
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

  /// Clerk Billing plans from the `pla` claim (`"u:free,u:pro"` form) —
  /// mirrors backend/app/core/entitlements.py's parsing.
  static func plans(in jwt: String) -> Set<String> {
    guard let pla = decodePayload(jwt)?["pla"] as? String else { return [] }
    return Set(pla.split(separator: ",").map(String.init).filter { !$0.isEmpty })
  }

  static func hasProPlan(_ jwt: String) -> Bool {
    plans(in: jwt).contains("u:pro")
  }
}
