import Foundation

/// Typed client for the FastAPI backend (`/api`). Thin by design: tenant
/// isolation, entitlement clamps, and Teller sync all live server-side.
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

  // MARK: - Users & settings

  public func me() async throws -> UserProfile {
    try await get("users/me")
  }

  public func settings() async throws -> UserSettings {
    try await get("settings")
  }

  public func updateSettings(environment: TellerEnvironment) async throws -> UserSettings {
    try await send("PUT", "settings", body: UserSettings(tellerEnvironment: environment))
  }

  // MARK: - Accounts & transactions

  public func accounts() async throws -> [Account] {
    try await get("teller/accounts")
  }

  /// All balances for the user's accounts, for at-a-glance totals.
  public func balances() async throws -> [Balance] {
    try await get("teller/balances")
  }

  public func balance(accountID: String) async throws -> Balance {
    try await get("teller/accounts/\(accountID)/balances")
  }

  public func transactions(
    accountID: String, count: Int = 100, offset: Int = 0
  ) async throws -> [Transaction] {
    try await get(
      "teller/accounts/\(accountID)/transactions",
      query: [
        URLQueryItem(name: "count", value: String(count)),
        URLQueryItem(name: "offset", value: String(offset)),
      ])
  }

  // MARK: - Connections

  public func tellerConnectConfig() async throws -> TellerConnectConfig {
    try await get("connections/config")
  }

  public func connections() async throws -> [Enrollment] {
    try await get("connections")
  }

  /// Persist a fresh Teller Connect enrollment. The access token inside the
  /// request must never be stored on device — the server is its only home.
  public func createConnection(_ request: CreateEnrollmentRequest) async throws -> Enrollment {
    try await send("POST", "connections", body: request)
  }

  public func deleteConnection(id: String) async throws {
    _ = try await data(for: makeRequest("DELETE", "connections/\(id)"))
  }

  // MARK: - Sync

  /// Kick a background Teller sync (wired to pull-to-refresh).
  public func triggerSync() async throws {
    _ = try await data(for: makeRequest("POST", "worker/sync"))
  }

  // MARK: - Plumbing

  private func get<T: Decodable>(_ path: String, query: [URLQueryItem] = []) async throws -> T {
    let payload = try await data(for: makeRequest("GET", path, query: query))
    return try JSONCoding.decoder().decode(T.self, from: payload)
  }

  private func send<T: Decodable>(
    _ method: String, _ path: String, body: some Encodable
  ) async throws -> T {
    var request = try await makeRequest(method, path)
    request.setValue("application/json", forHTTPHeaderField: "Content-Type")
    request.httpBody = try JSONCoding.encoder().encode(body)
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
