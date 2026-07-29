import FinancierKit
import Foundation
import Observation

/// Accounts screen state, mirroring the web dashboard's data flow
/// (`DashboardPage`): accounts + balances load together; transactions load
/// per account. Balance failures are non-fatal there, so they are here too.
@MainActor
@Observable
final class AccountsViewModel {
  enum LoadState: Equatable {
    case loading
    case loaded
    case failed(String)
  }

  private(set) var loadState: LoadState = .loading
  private(set) var accounts: [Account] = []
  private(set) var balances: [String: Balance] = [:]
  /// Environment the current data was loaded for — reload when it changes.
  private(set) var loadedEnvironment: BankingEnvironment?

  private let backend: BackendClient

  init(backend: BackendClient) {
    self.backend = backend
  }

  var groups: [InstitutionGroup] { institutionGroups(accounts) }
  var totals: AccountTotals { AccountTotals.compute(accounts: accounts, balances: balances) }

  func load(environment: BankingEnvironment, showSpinner: Bool = true) async {
    if showSpinner { loadState = .loading }
    do {
      async let accountsTask = backend.accounts()
      // Balance errors are silently ignored on the web dashboard too.
      async let balancesTask = try? backend.balances()
      accounts = try await accountsTask
      let list = await balancesTask ?? []
      balances = Dictionary(list.map { ($0.accountId, $0) }, uniquingKeysWith: { first, _ in first })
      loadedEnvironment = environment
      loadState = .loaded
    } catch {
      loadState = .failed(friendly(error))
    }
  }

  private func friendly(_ error: Error) -> String {
    if case APIError.http(let status, _) = error {
      return status == 401
        ? "Session expired — try signing out and back in."
        : "The server returned an error (HTTP \(status))."
    }
    return "Check your connection and try again."
  }
}

/// One account's transactions, loaded when the detail screen opens.
@MainActor
@Observable
final class TransactionsViewModel {
  enum LoadState: Equatable {
    case loading
    case loaded
    case failed(String)
  }

  private(set) var loadState: LoadState = .loading
  private(set) var transactions: [FinancierKit.Transaction] = []

  private let backend: BackendClient
  private let accountID: String

  init(backend: BackendClient, accountID: String) {
    self.backend = backend
    self.accountID = accountID
  }

  func load() async {
    loadState = .loading
    do {
      // Same page size as the web dashboard (backend default 100, no paging).
      transactions = try await backend.transactions(accountID: accountID)
      loadState = .loaded
    } catch {
      loadState = .failed("Couldn't load transactions.")
    }
  }
}
