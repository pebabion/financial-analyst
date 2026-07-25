import FinancierKit
import Foundation
import Observation
import SwiftUI

// `Transaction` is qualified as `FinancierKit.Transaction` throughout to avoid
// the clash with SwiftUI.Transaction (the animation type).

@MainActor
@Observable
final class AccountDetailViewModel {
  private(set) var transactions: [FinancierKit.Transaction] = []
  private(set) var loadState: LoadState = .loading

  enum LoadState: Equatable {
    case loading
    case loaded
    case failed
  }

  private let backend: BackendClient
  private let accountID: String

  init(backend: BackendClient, accountID: String) {
    self.backend = backend
    self.accountID = accountID
  }

  func load() async {
    if transactions.isEmpty { loadState = .loading }
    do {
      transactions = try await backend.transactions(accountID: accountID)
      loadState = .loaded
    } catch {
      if transactions.isEmpty { loadState = .failed }
    }
  }
}

/// One account's balances and its transactions — the native counterpart of the
/// web's selected-account panel.
struct AccountDetailView: View {
  let account: Account
  let balance: Balance?
  @State private var model: AccountDetailViewModel

  init(account: Account, balance: Balance?, backend: BackendClient) {
    self.account = account
    self.balance = balance
    _model = State(initialValue: AccountDetailViewModel(backend: backend, accountID: account.id))
  }

  var body: some View {
    List {
      Section {
        if let balance {
          if let available = balance.available {
            balanceRow("Available", available)
          }
          if let ledger = balance.ledger {
            balanceRow("Ledger", ledger)
          }
        }
      } header: {
        Text("···· \(account.lastFour) · \(accountTypeLabel(account))")
      }

      Section("Transactions") {
        switch model.loadState {
        case .loading:
          ForEach(0..<6, id: \.self) { _ in
            TransactionRow(
              transaction: FinancierKit.Transaction(
                id: "p", accountId: account.id, date: "2026-01-01",
                description: "Placeholder transaction", amount: Money(Decimal(0)),
                status: "posted", category: nil, details: nil),
              currency: account.currency)
              .redacted(reason: .placeholder)
          }
        case .failed:
          ContentUnavailableView {
            Label("Couldn't load transactions", systemImage: "wifi.exclamationmark")
          } actions: {
            Button("Retry") { Task { await model.load() } }
          }
        case .loaded where model.transactions.isEmpty:
          Text("No transactions yet.")
            .foregroundStyle(.secondary)
        case .loaded:
          ForEach(model.transactions) { transaction in
            TransactionRow(transaction: transaction, currency: account.currency)
          }
        }
      }
    }
    .navigationTitle(account.name)
    .navigationBarTitleDisplayMode(.inline)
    .task { await model.load() }
    .refreshable { await model.load() }
  }

  private func balanceRow(_ label: String, _ amount: Money) -> some View {
    HStack {
      Text(label).foregroundStyle(.secondary)
      Spacer()
      Text(amount.currencyString(code: account.currency))
        .monospacedDigit()
    }
  }
}

/// A transaction line: description + date, signed amount (loss/gain colored),
/// status and category.
private struct TransactionRow: View {
  let transaction: FinancierKit.Transaction
  let currency: String

  private var isNegative: Bool { transaction.amount.amount < 0 }

  var body: some View {
    HStack(spacing: 12) {
      VStack(alignment: .leading, spacing: 3) {
        Text(transaction.description)
          .lineLimit(1)
        HStack(spacing: 6) {
          Text(transaction.date)
          if let category = transaction.category, !category.isEmpty {
            Text("·")
            Text(category).textCase(.lowercase)
          }
          if transaction.status != "posted" {
            Text("·")
            Text(transaction.status)
          }
        }
        .font(.caption)
        .foregroundStyle(.secondary)
      }
      Spacer(minLength: 8)
      Text(transaction.amount.currencyString(code: currency))
        .font(.body.weight(.medium))
        .monospacedDigit()
        .foregroundStyle(isNegative ? Theme.loss : Theme.gain)
    }
    .padding(.vertical, 2)
  }
}
