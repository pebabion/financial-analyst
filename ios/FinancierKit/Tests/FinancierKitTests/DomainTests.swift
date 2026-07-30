import Foundation
import Testing

@testable import FinancierKit

private func account(
  id: String = "acct_1", institution: String = "Chase", name: String = "Checking",
  type: String = "cash", subtype: String = "checking"
) -> Account {
  let json = """
    {"id":"\(id)","enrollment_id":"enr_1",
     "institution":{"id":"\(InstitutionAvatar.slug(institution))","name":"\(institution)"},
     "name":"\(name)","type":"\(type)","subtype":"\(subtype)","currency":"USD",
     "last_four":"4242","status":"open"}
    """
  return try! JSONCoding.decoder().decode(Account.self, from: Data(json.utf8))
}

private func balance(id: String, available: String?, ledger: String?) -> Balance {
  let json = """
    {"account_id":"\(id)",
     "available":\(available.map { "\"\($0)\"" } ?? "null"),
     "ledger":\(ledger.map { "\"\($0)\"" } ?? "null"),
     "updated_at":"2026-07-28T12:00:00Z"}
    """
  return try! JSONCoding.decoder().decode(Balance.self, from: Data(json.utf8))
}

@Suite struct BankingDomainTests {
  @Test func primaryBalancePrefersAvailableForCash() {
    let cash = account(type: "cash")
    let b = balance(id: "acct_1", available: "100.50", ledger: "90.00")
    #expect(primaryBalance(account: cash, balance: b) == Money("100.50"))
  }

  @Test func primaryBalanceFallsBackToLedger() {
    let cash = account(type: "cash")
    let b = balance(id: "acct_1", available: nil, ledger: "90.00")
    #expect(primaryBalance(account: cash, balance: b) == Money("90.00"))
  }

  @Test func primaryBalanceUsesLedgerForCredit() {
    let card = account(type: "credit", subtype: "credit_card")
    let b = balance(id: "acct_1", available: "5000.00", ledger: "-432.10")
    #expect(primaryBalance(account: card, balance: b) == Money("-432.10"))
  }

  @Test func totalsMatchWebAccountsRule() {
    let accounts = [
      account(id: "a", type: "cash"),
      account(id: "b", type: "credit", subtype: "credit_card"),
      account(id: "c", type: "cash"),  // no balance row: counted, not summed
      account(id: "d", type: "credit", subtype: "credit_card"),
    ]
    let balances = [
      "a": balance(id: "a", available: "100.00", ledger: "120.00"),
      "b": balance(id: "b", available: nil, ledger: "50.25"),
      "d": balance(id: "d", available: nil, ledger: "-9.75"),  // owed is a magnitude
    ]
    let totals = AccountTotals.compute(accounts: accounts, balances: balances)
    #expect(totals.cash == Decimal(string: "100.00"))
    #expect(totals.owed == Decimal(string: "60.00"))
    #expect(totals.net == Decimal(string: "40.00"))
    #expect(totals.cashCount == 2)
    #expect(totals.cardCount == 2)
  }

  @Test func ledgerDateFormatting() {
    var calendar = Calendar(identifier: .gregorian)
    calendar.timeZone = TimeZone(identifier: "UTC")!
    let now = ISO8601DateFormatter().date(from: "2026-07-29T12:00:00Z")!
    #expect(LedgerDate.format("2026-07-23", now: now, calendar: calendar) == "Jul 23")
    #expect(LedgerDate.format("2025-12-01", now: now, calendar: calendar) == "Dec 1, 2025")
    #expect(LedgerDate.format("garbage", now: now, calendar: calendar) == "garbage")
  }

  @Test func accountTypeFormatting() {
    #expect(formatAccountType(account(subtype: "credit_card")) == "Credit card")
    #expect(formatAccountType(account(type: "cash", subtype: "")) == "Cash")
    #expect(formatAccountType(account(subtype: "checking")) == "Checking")
  }

  @Test func institutionGroupingPreservesArrivalOrder() {
    let accounts = [
      account(id: "1", institution: "Chase"),
      account(id: "2", institution: "Chase"),
      account(id: "3", institution: "American Express"),
    ]
    let groups = institutionGroups(accounts)
    #expect(groups.map(\.institution.name) == ["Chase", "American Express"])
    #expect(groups[0].accounts.map(\.id) == ["1", "2"])
  }

  @Test func slugMatchesWebSlugify() {
    #expect(InstitutionAvatar.slug("Chase") == "chase")
    #expect(InstitutionAvatar.slug("American Express") == "american-express")
    #expect(InstitutionAvatar.slug("  Wells Fargo & Co. ") == "wells-fargo-co")
    #expect(InstitutionAvatar.slug("Bank of América") == "bank-of-am-rica")
  }

  @Test func initialsSkipStopWords() {
    #expect(InstitutionAvatar.initials("Bank of America") == "BA")
    #expect(InstitutionAvatar.initials("Chase") == "C")
    #expect(InstitutionAvatar.initials("The Of And") == "TO")
  }

  @Test func moneyFormatsAsEnUSCurrency() {
    #expect(Money("1234.56")!.formattedUSD == "$1,234.56")
    #expect(Money("-12.34")!.formattedUSD == "-$12.34")
    #expect(Money("0")!.formattedUSD == "$0.00")
  }

  @Test func compactNumbers() {
    #expect(NumberDisplay.compact(8421.5) == "8.4K")
    #expect(NumberDisplay.compact(999) == "999")
    #expect(NumberDisplay.compact(2_100_000) == "2.1M")
    #expect(NumberDisplay.compact(-1500) == "-1.5K")
    #expect(NumberDisplay.compact(1000) == "1K")
  }
}

@Suite struct ThreadGroupingTests {
  private func thread(_ id: String, updatedAt: String) -> AgentThread {
    let json = """
      {"thread_id":"\(id)","created_at":"\(updatedAt)","updated_at":"\(updatedAt)",
       "metadata":{},"values":null}
      """
    return try! JSONCoding.decoder().decode(AgentThread.self, from: Data(json.utf8))
  }

  @Test func bucketsAndOrder() {
    var calendar = Calendar(identifier: .gregorian)
    calendar.timeZone = TimeZone(identifier: "UTC")!
    let now = ISO8601DateFormatter().date(from: "2026-07-28T15:00:00Z")!
    let threads = [
      thread("old", updatedAt: "2026-06-01T10:00:00+00:00"),
      thread("today", updatedAt: "2026-07-28T09:00:00+00:00"),
      thread("week", updatedAt: "2026-07-23T09:00:00+00:00"),
      thread("yesterday", updatedAt: "2026-07-27T23:00:00+00:00"),
    ]
    let groups = groupThreads(threads, now: now, calendar: calendar)
    #expect(groups.map(\.label) == ["Today", "Yesterday", "Previous 7 days", "Earlier"])
    #expect(groups[0].threads.map(\.id) == ["today"])
    #expect(groups[1].threads.map(\.id) == ["yesterday"])
    #expect(groups[2].threads.map(\.id) == ["week"])
    #expect(groups[3].threads.map(\.id) == ["old"])
  }

  @Test func emptyBucketsDropped() {
    var calendar = Calendar(identifier: .gregorian)
    calendar.timeZone = TimeZone(identifier: "UTC")!
    let now = ISO8601DateFormatter().date(from: "2026-07-28T15:00:00Z")!
    let groups = groupThreads(
      [thread("today", updatedAt: "2026-07-28T09:00:00+00:00")], now: now, calendar: calendar)
    #expect(groups.map(\.label) == ["Today"])
  }
}

@Suite struct ToolStepTests {
  @Test func knownTools() {
    #expect(
      ToolStepInfo.lookup("execute_postgres_sql_query").step == "Querying your financial data")
    #expect(ToolStepInfo.lookup("search_web").step == "Searching the web")
    #expect(ToolStepInfo.lookup("search_web").activity == "Searching the web…")
  }

  @Test func unknownToolShowsRawNameButGenericActivity() {
    let info = ToolStepInfo.lookup("mystery_tool")
    #expect(info.step == "mystery_tool")
    #expect(info.activity == "Looking that up…")
  }
}
