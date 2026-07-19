import Foundation
import Testing

@testable import FinancierKit

@Suite struct BackendModelsTests {
  @Test func decodesAccount() throws {
    let json = """
      {
        "id": "acc_1", "enrollment_id": "enr_1",
        "institution": {"id": "chase", "name": "Chase"},
        "name": "Checking", "type": "depository", "subtype": "checking",
        "currency": "USD", "last_four": "1234", "status": "open"
      }
      """
    let account = try JSONCoding.decoder().decode(Account.self, from: Data(json.utf8))
    #expect(account.institution.name == "Chase")
    #expect(account.lastFour == "1234")
  }

  @Test func decodesMoneyFromStringExactly() throws {
    let balance = try JSONCoding.decoder().decode(
      Balance.self,
      from: Data(#"{"account_id": "a", "available": "1234.56", "ledger": null}"#.utf8))
    #expect(balance.available == Money(Decimal(string: "1234.56")!))
    #expect(balance.ledger == nil)
  }

  @Test func decodesMoneyFromNumber() throws {
    let balance = try JSONCoding.decoder().decode(
      Balance.self,
      from: Data(#"{"account_id": "a", "available": 99.5, "ledger": 0}"#.utf8))
    #expect(balance.available?.amount == Decimal(string: "99.5"))
  }

  @Test func moneyEncodesAsString() throws {
    let data = try JSONCoding.encoder().encode(Money(Decimal(string: "10.05")!))
    #expect(String(decoding: data, as: UTF8.self) == "\"10.05\"")
  }

  @Test func decodesTransactionWithDetails() throws {
    let json = """
      {
        "id": "txn_1", "account_id": "acc_1", "date": "2026-07-18",
        "description": "Coffee", "amount": "-4.50", "status": "posted",
        "type": "card_payment", "category": "dining",
        "details": {"counterparty": {"name": "BLUE BOTTLE"}}
      }
      """
    let txn = try JSONCoding.decoder().decode(Transaction.self, from: Data(json.utf8))
    #expect(txn.amount == Money(Decimal(string: "-4.50")!))
    #expect(txn.details?["counterparty"]?["name"]?.stringValue == "BLUE BOTTLE")
  }

  @Test func decodesNullCategoryAndDetails() throws {
    let json = """
      {
        "id": "t", "account_id": "a", "date": "2026-01-01", "description": "x",
        "amount": "1", "status": "posted", "type": "misc",
        "category": null, "details": null
      }
      """
    let txn = try JSONCoding.decoder().decode(Transaction.self, from: Data(json.utf8))
    #expect(txn.category == nil)
  }

  @Test func decodesEnrollmentDates() throws {
    // FastAPI emits naive datetimes (no timezone) — treated as UTC.
    let json = """
      {
        "id": "e1", "institution_name": "Chase",
        "created_at": "2026-07-18T10:30:00.123456",
        "disconnected_at": null
      }
      """
    let enrollment = try JSONCoding.decoder().decode(Enrollment.self, from: Data(json.utf8))
    var calendar = Calendar(identifier: .gregorian)
    calendar.timeZone = TimeZone(identifier: "UTC")!
    #expect(calendar.component(.hour, from: enrollment.createdAt) == 10)
    #expect(enrollment.disconnectedAt == nil)
  }

  @Test func parsesDateVariants() {
    #expect(JSONCoding.parseDate("2026-07-18T10:30:00Z") != nil)
    #expect(JSONCoding.parseDate("2026-07-18T10:30:00.123Z") != nil)
    #expect(JSONCoding.parseDate("2026-07-18T10:30:00+02:00") != nil)
    #expect(JSONCoding.parseDate("2026-07-18T10:30:00") != nil)
    #expect(JSONCoding.parseDate("not a date") == nil)
  }

  @Test func decodesTellerConnectConfig() throws {
    let config = try JSONCoding.decoder().decode(
      TellerConnectConfig.self, from: Data(#"{"application_id": "app_test123"}"#.utf8))
    #expect(config.applicationId == "app_test123")
  }

  @Test func settingsRoundTrip() throws {
    let decoded = try JSONCoding.decoder().decode(
      UserSettings.self, from: Data(#"{"teller_environment": "production"}"#.utf8))
    #expect(decoded.tellerEnvironment == .production)
    let encoded = try JSONCoding.encoder().encode(UserSettings(tellerEnvironment: .sandbox))
    #expect(String(decoding: encoded, as: UTF8.self) == #"{"teller_environment":"sandbox"}"#)
  }
}
