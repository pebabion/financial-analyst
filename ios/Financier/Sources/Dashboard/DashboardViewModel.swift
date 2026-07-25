import FinancierKit
import Foundation
import Observation

/// Backs the Accounts dashboard: loads accounts + balances together and derives
/// the same figures the web's DashboardPage shows — a cash/card split and a
/// per-account "primary" balance (credit → ledger; else available ?? ledger).
@MainActor
@Observable
final class DashboardViewModel {
  private(set) var loadState: LoadState = .loading
  private(set) var accounts: [Account] = []
  private(set) var balances: [String: Balance] = [:]

  enum LoadState: Equatable {
    case loading
    case loaded
    case failed
  }

  private let backend: BackendClient

  init(backend: BackendClient) {
    self.backend = backend
  }

  var isEmpty: Bool { accounts.isEmpty }

  /// Accounts grouped by institution, preserving the order they arrive in.
  var groups: [(institution: String, accounts: [Account])] {
    var result: [(String, [Account])] = []
    for account in accounts {
      let name = account.institution.name
      if let index = result.firstIndex(where: { $0.0 == name }) {
        result[index].1.append(account)
      } else {
        result.append((name, [account]))
      }
    }
    return result.map { (institution: $0.0, accounts: $0.1) }
  }

  struct Totals: Equatable {
    var cash: Decimal = 0
    var cashCount = 0
    var cards: Decimal = 0
    var cardCount = 0
  }

  /// Honest split: cash you hold (available ?? ledger on non-credit accounts)
  /// vs. what you owe on cards (credit ledger). Only sums what we actually have.
  var totals: Totals {
    var totals = Totals()
    for account in accounts {
      let balance = balances[account.id]
      if account.type == "credit" {
        totals.cardCount += 1
        if let ledger = balance?.ledger { totals.cards += ledger.amount }
      } else {
        totals.cashCount += 1
        if let value = balance?.available ?? balance?.ledger { totals.cash += value.amount }
      }
    }
    return totals
  }

  /// The single figure a person cares about for an account.
  func primaryBalance(_ account: Account) -> Money? {
    let balance = balances[account.id]
    return account.type == "credit" ? balance?.ledger : (balance?.available ?? balance?.ledger)
  }

  func load() async {
    if accounts.isEmpty { loadState = .loading }
    do {
      async let accountsTask = backend.accounts()
      async let balancesTask = backend.balances()
      let (accounts, balances) = try await (accountsTask, balancesTask)
      self.accounts = accounts
      self.balances = Dictionary(balances.map { ($0.accountId, $0) }, uniquingKeysWith: { first, _ in first })
      loadState = .loaded
    } catch {
      if accounts.isEmpty { loadState = .failed }
    }
  }
}
