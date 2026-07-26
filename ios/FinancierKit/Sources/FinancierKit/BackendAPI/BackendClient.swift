import Foundation

/// Typed client for the FastAPI backend (`/api`). Thin by design: tenant
/// isolation, entitlement clamps, and bank sync all live server-side.
public struct BackendClient: Sendable {
  /// Base URL including the `/api` prefix, e.g. `http://localhost:8000/api`.
  public let baseURL: URL
  private let tokens: any TokenProvider
  private let session: URLSession

  public init(baseURL: URL, tokenProvider: any TokenProvider, session: URLSession = .financier) {
    self.baseURL = baseURL
    self.tokens = tokenProvider
    self.session = session
  }

  // MARK: - Users

  public func me() async throws -> UserProfile {
    try await get("users/me")
  }

  // MARK: - Accounts & transactions

  public func accounts() async throws -> [Account] {
    try await get("banking/accounts")
  }

  /// All balances for the user's accounts, for at-a-glance totals.
  public func balances() async throws -> [Balance] {
    try await get("banking/balances")
  }

  public func balance(accountID: String) async throws -> Balance {
    try await get("banking/accounts/\(accountID)/balances")
  }

  public func transactions(
    accountID: String, count: Int = 100, offset: Int = 0
  ) async throws -> [Transaction] {
    try await get(
      "banking/accounts/\(accountID)/transactions",
      query: [
        URLQueryItem(name: "count", value: String(count)),
        URLQueryItem(name: "offset", value: String(offset)),
      ])
  }

  // MARK: - Connections

  public func connections() async throws -> [Enrollment] {
    try await get("connections")
  }

  public func deleteConnection(id: String) async throws {
    _ = try await data(for: makeRequest("DELETE", "connections/\(id)"))
  }

  // MARK: - Bank linking (Stripe Financial Connections)

  /// Mint a Financial Connections session. Its `clientSecret` drives the
  /// native `FinancialConnectionsSheet`; 403 if Live is requested without Pro.
  public func createLinkSession(enrollmentID: String? = nil) async throws -> LinkSession {
    let request: URLRequest
    if let enrollmentID {
      request = try await encodedRequest(
        "POST",
        "stripe/link-session",
        body: CreateLinkBody(enrollmentId: enrollmentID))
    } else {
      request = try await makeRequest("POST", "stripe/link-session")
    }
    let payload = try await data(for: request)
    return try JSONCoding.decoder().decode(LinkSession.self, from: payload)
  }

  /// After the sheet reports linked accounts, persist them and subscribe to
  /// refreshes. Mirrors the web flow: only called when accounts were linked.
  public func completeLinkSession(sessionID: String) async throws -> Enrollment {
    try await send(
      "POST", "stripe/link-session/complete", body: CompleteLinkBody(sessionId: sessionID))
  }

  // MARK: - Plumbing

  private struct CompleteLinkBody: Encodable { let sessionId: String }
  private struct CreateLinkBody: Encodable { let enrollmentId: String }

  private func encodedRequest(
    _ method: String, _ path: String, body: some Encodable
  ) async throws -> URLRequest {
    var request = try await makeRequest(method, path)
    request.setValue("application/json", forHTTPHeaderField: "Content-Type")
    request.httpBody = try JSONCoding.encoder().encode(body)
    return request
  }

  private func get<T: Decodable>(_ path: String, query: [URLQueryItem] = []) async throws -> T {
    let payload = try await data(for: makeRequest("GET", path, query: query))
    return try JSONCoding.decoder().decode(T.self, from: payload)
  }

  private func send<T: Decodable>(
    _ method: String, _ path: String, body: some Encodable
  ) async throws -> T {
    let request = try await encodedRequest(method, path, body: body)
    let payload = try await data(for: request)
    return try JSONCoding.decoder().decode(T.self, from: payload)
  }

  private func makeRequest(
    _ method: String, _ path: String, query: [URLQueryItem] = []
  ) async throws -> URLRequest {
    var url = baseURL.appending(path: path)
    if !query.isEmpty {
      url.append(queryItems: query)
    }
    var request = URLRequest(url: url)
    request.httpMethod = method
    let token = try await tokens.token()
    request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
    return request
  }

  private func data(for request: URLRequest) async throws -> Data {
    let (payload, response) = try await session.data(for: request)
    guard let http = response as? HTTPURLResponse else { throw APIError.invalidResponse }
    guard (200..<300).contains(http.statusCode) else {
      throw APIError.http(
        status: http.statusCode,
        body: String(decoding: payload.prefix(1024), as: UTF8.self))
    }
    return payload
  }
}
