import Foundation
import Testing

@testable import FinancierKit

/// End-to-end client tests over `MockURLProtocol`: assert the exact request
/// each method builds (path, query, method, auth header, JSON body) and that
/// fixture-shaped responses decode into the right values. Response bodies
/// reuse `Fixtures/backend/*.json` — the same shapes the drift-lock pins to
/// the pydantic schemas.
@Suite struct BackendClientTests {
  private let transport: MockTransport
  private let client: BackendClient

  init() {
    transport = MockTransport()
    client = BackendClient(
      baseURL: transport.baseURL.appending(path: "api"),
      tokenProvider: StaticTokenProvider("test-token"),
      session: transport.session)
  }

  private func fixture(_ name: String) throws -> Data {
    let url = Bundle.module.url(
      forResource: name, withExtension: nil, subdirectory: "Fixtures/backend")
    return try Data(contentsOf: #require(url))
  }

  /// Wrap a single-object fixture in a JSON array for list endpoints.
  private func listFixture(_ name: String) throws -> Data {
    let object = String(decoding: try fixture(name), as: UTF8.self)
    return Data("[\(object)]".utf8)
  }

  // MARK: - Users & settings

  @Test func meSendsAuthorizedGetAndDecodesProfile() async throws {
    transport.stub(body: try fixture("user.json"))

    let profile = try await client.me()

    #expect(profile.id == "user_test123")
    #expect(profile.email == "kelvin@example.com")
    #expect(profile.name == "Kelvin")

    let request = try #require(transport.requests().first)
    #expect(request.method == "GET")
    #expect(request.url?.path == "/api/users/me")
    #expect(request.url?.query == nil)
    #expect(request.header("Authorization") == "Bearer test-token")
    #expect(request.body == nil)
  }

  @Test func settingsGetThenPutSequence() async throws {
    // Two scripted responses consumed in order by consecutive calls.
    transport.stub(body: try fixture("settings-production.json"))
    transport.stub(body: try fixture("settings-sandbox.json"))

    let current = try await client.settings()
    #expect(current.environment == .production)

    let updated = try await client.updateSettings(environment: .sandbox)
    #expect(updated.environment == .sandbox)

    let requests = transport.requests()
    #expect(requests.count == 2)

    let get = try #require(requests.first)
    #expect(get.method == "GET")
    #expect(get.url?.path == "/api/settings")

    let put = try #require(requests.last)
    #expect(put.method == "PUT")
    #expect(put.url?.path == "/api/settings")
    #expect(put.header("Authorization") == "Bearer test-token")
    #expect(put.header("Content-Type") == "application/json")
    let body = try #require(put.body)
    #expect(String(decoding: body, as: UTF8.self) == #"{"environment":"sandbox"}"#)
  }

  // MARK: - Accounts, balances & transactions

  @Test func accountsDecodesListFixture() async throws {
    transport.stub(body: try fixture("accounts-list.json"))

    let accounts = try await client.accounts()

    #expect(accounts.count == 1)
    #expect(accounts[0].id == "acc_test123")
    #expect(accounts[0].lastFour == "4321")
    #expect(accounts[0].institution.name == "Chase")

    let request = try #require(transport.requests().first)
    #expect(request.method == "GET")
    #expect(request.url?.path == "/api/banking/accounts")
    #expect(request.header("Authorization") == "Bearer test-token")
  }

  @Test func balancesDecodeMoneyExactly() async throws {
    transport.stub(body: try listFixture("balance.json"))

    let balances = try await client.balances()

    #expect(balances.count == 1)
    #expect(balances[0].accountId == "acc_test123")
    #expect(balances[0].available == Money(Decimal(string: "1234.56")!))
    #expect(balances[0].ledger == Money(Decimal(string: "-0.01")!))

    let request = try #require(transport.requests().first)
    #expect(request.method == "GET")
    #expect(request.url?.path == "/api/banking/balances")
  }

  @Test func transactionsSendPaginationQuery() async throws {
    transport.stub(body: try listFixture("transaction.json"))

    let transactions = try await client.transactions(
      accountID: "acc_test123", count: 50, offset: 10)

    #expect(transactions.count == 1)
    #expect(transactions[0].amount == Money(Decimal(string: "-4.50")!))
    #expect(transactions[0].details?["counterparty"]?["name"]?.stringValue == "BLUE BOTTLE")

    let request = try #require(transport.requests().first)
    #expect(request.method == "GET")
    let url = try #require(request.url)
    #expect(url.path == "/api/banking/accounts/acc_test123/transactions")
    let components = try #require(URLComponents(url: url, resolvingAgainstBaseURL: false))
    #expect(
      components.queryItems == [
        URLQueryItem(name: "count", value: "50"),
        URLQueryItem(name: "offset", value: "10"),
      ])
  }

  // MARK: - Connections

  @Test func deleteConnectionSendsDelete() async throws {
    transport.stub(status: 204, headers: [:])

    try await client.deleteConnection(id: "enr_test123")

    let request = try #require(transport.requests().first)
    #expect(request.method == "DELETE")
    #expect(request.url?.path == "/api/connections/enr_test123")
    #expect(request.header("Authorization") == "Bearer test-token")
    #expect(request.body == nil)
  }

  // MARK: - Bank linking (Stripe Financial Connections)

  @Test func createLinkSessionPostsAndDecodesSecret() async throws {
    transport.stub(body: Data(#"{"id": "fcsess_1", "client_secret": "fcsess_1_secret"}"#.utf8))

    let session = try await client.createLinkSession()

    #expect(session.id == "fcsess_1")
    #expect(session.clientSecret == "fcsess_1_secret")

    let request = try #require(transport.requests().first)
    #expect(request.method == "POST")
    #expect(request.url?.path == "/api/stripe/link-session")
    #expect(request.header("Authorization") == "Bearer test-token")
    #expect(request.body == nil)
  }

  @Test func completeLinkSessionPostsSessionIdAndDecodesEnrollment() async throws {
    transport.stub(status: 201, body: try fixture("enrollment.json"))

    let enrollment = try await client.completeLinkSession(sessionID: "fcsess_1")

    #expect(enrollment.disconnectedAt == nil)

    let request = try #require(transport.requests().first)
    #expect(request.method == "POST")
    #expect(request.url?.path == "/api/stripe/link-session/complete")
    #expect(request.header("Content-Type") == "application/json")
    let body = try #require(request.body)
    #expect(String(decoding: body, as: UTF8.self) == #"{"session_id":"fcsess_1"}"#)
  }

  // MARK: - Error mapping

  @Test func non2xxThrowsHTTPErrorWithBody() async throws {
    transport.stub(status: 404, body: Data(#"{"detail":"Not found"}"#.utf8))

    await #expect(throws: APIError.http(status: 404, body: #"{"detail":"Not found"}"#)) {
      _ = try await client.me()
    }
  }

  @Test func serverErrorOnPutThrows() async throws {
    transport.stub(status: 500, body: Data("boom".utf8))

    await #expect(throws: APIError.http(status: 500, body: "boom")) {
      _ = try await client.updateSettings(environment: .production)
    }
  }
}
