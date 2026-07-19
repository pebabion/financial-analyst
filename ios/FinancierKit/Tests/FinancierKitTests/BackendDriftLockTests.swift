import Foundation
import Testing

@testable import FinancierKit

/// Drift-lock against `backend/app/schemas/`: every fixture under
/// `Fixtures/backend/` is generated straight from the pydantic models
/// (`just ios-fixtures`) and MUST decode into its Swift mirror. A backend
/// field rename/removal fails here, not on a phone.
@Suite struct BackendDriftLockTests {
  private func fixture(_ name: String) throws -> Data {
    let url = Bundle.module.url(
      forResource: name, withExtension: nil, subdirectory: "Fixtures/backend")
    return try Data(contentsOf: #require(url))
  }

  private func decode<T: Decodable>(_ type: T.Type, _ name: String) throws -> T {
    try JSONCoding.decoder().decode(type, from: fixture(name))
  }

  @Test func account() throws {
    let account = try decode(Account.self, "account.json")
    #expect(account.lastFour == "4321")
    #expect(account.institution.id == "chase")
  }

  @Test func accountsList() throws {
    #expect(try decode([Account].self, "accounts-list.json").count == 1)
  }

  @Test func balance() throws {
    let balance = try decode(Balance.self, "balance.json")
    #expect(balance.available == Money(Decimal(string: "1234.56")!))
    #expect(balance.ledger == Money(Decimal(string: "-0.01")!))
  }

  @Test func balanceNulls() throws {
    let balance = try decode(Balance.self, "balance-nulls.json")
    #expect(balance.available == nil && balance.ledger == nil)
  }

  @Test func transaction() throws {
    let txn = try decode(Transaction.self, "transaction.json")
    #expect(txn.amount == Money(Decimal(string: "-4.50")!))
    #expect(txn.details?["counterparty"]?["name"]?.stringValue == "BLUE BOTTLE")
  }

  @Test func transactionNulls() throws {
    let txn = try decode(Transaction.self, "transaction-nulls.json")
    #expect(txn.category == nil && txn.details == nil)
  }

  @Test func enrollment() throws {
    let enrollment = try decode(Enrollment.self, "enrollment.json")
    #expect(enrollment.disconnectedAt == nil)
  }

  @Test func enrollmentNaiveDatetime() throws {
    let enrollment = try decode(Enrollment.self, "enrollment-naive-datetime.json")
    #expect(enrollment.disconnectedAt != nil)
  }

  @Test func user() throws {
    #expect(try decode(UserProfile.self, "user.json").name == "Kelvin")
    #expect(try decode(UserProfile.self, "user-null-name.json").name == nil)
  }

  @Test func settings() throws {
    #expect(
      try decode(UserSettings.self, "settings-sandbox.json").tellerEnvironment == .sandbox)
    #expect(
      try decode(UserSettings.self, "settings-production.json").tellerEnvironment == .production)
  }
}
