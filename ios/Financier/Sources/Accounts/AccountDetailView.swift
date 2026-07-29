import FinancierKit
import SwiftUI

/// The web dashboard's selected-account panel as a pushed screen: the
/// account header with Available/Ledger, then its transactions (same table
/// columns: date, description, amount, status, category).
struct AccountDetailView: View {
  let account: Account
  let balance: Balance?
  @State private var model: TransactionsViewModel

  init(account: Account, balance: Balance?, backend: BackendClient) {
    self.account = account
    self.balance = balance
    _model = State(initialValue: TransactionsViewModel(backend: backend, accountID: account.id))
  }

  var body: some View {
    ScrollView {
      VStack(alignment: .leading, spacing: 16) {
        header
        transactions
      }
      .padding(.horizontal)
      .padding(.vertical, 12)
    }
    .background(Theme.background)
    .navigationTitle(account.name)
    .navigationBarTitleDisplayMode(.inline)
    .task { await model.load() }
    .refreshable { await model.load() }
  }

  private var header: some View {
    VStack(alignment: .leading, spacing: 10) {
      HStack(spacing: 6) {
        Text(account.name)
          .font(.headline)
        if !account.lastFour.isEmpty {
          Text("···· \(account.lastFour)")
            .font(.headline)
            .foregroundStyle(Theme.mutedForeground)
        }
      }
      HStack(spacing: 16) {
        if let available = balance?.available {
          balanceStat("Available", available)
        }
        if let ledger = balance?.ledger {
          balanceStat("Ledger", ledger)
        }
      }
    }
    .frame(maxWidth: .infinity, alignment: .leading)
    .padding(14)
    .background(Theme.card)
    .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous))
    .overlay(
      RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous)
        .strokeBorder(Theme.border, lineWidth: 1))
  }

  private func balanceStat(_ label: String, _ money: Money) -> some View {
    HStack(spacing: 5) {
      Text(label)
        .font(.caption)
        .foregroundStyle(Theme.mutedForeground)
      Text(money.formattedUSD)
        .font(.caption.weight(.medium))
        .monospacedDigit()
    }
  }

  @ViewBuilder
  private var transactions: some View {
    switch model.loadState {
    case .loading:
      VStack(spacing: 0) {
        ForEach(0..<5, id: \.self) { index in
          if index > 0 { Divider().overlay(Theme.border) }
          TransactionRow(transaction: nil)
        }
      }
      .background(Theme.card)
      .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous))
      .overlay(
        RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous)
          .strokeBorder(Theme.border, lineWidth: 1))
      .redacted(reason: .placeholder)
    case .failed(let message):
      VStack(spacing: 8) {
        Text(message)
          .font(.footnote)
          .foregroundStyle(Theme.destructive)
        Button("Try again") {
          Task { await model.load() }
        }
        .buttonStyle(.bordered)
        .controlSize(.small)
      }
      .frame(maxWidth: .infinity)
      .padding(.vertical, 24)
      .background(
        RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous)
          .strokeBorder(Theme.destructive.opacity(0.3), lineWidth: 1)
          .background(
            Theme.destructive.opacity(0.05),
            in: RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous)))
    case .loaded where model.transactions.isEmpty:
      Text("No transactions found.")
        .font(.footnote)
        .foregroundStyle(Theme.mutedForeground)
        .frame(maxWidth: .infinity)
        .padding(.vertical, 32)
        .background(
          RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous)
            .strokeBorder(Theme.border, lineWidth: 1))
    case .loaded:
      VStack(spacing: 0) {
        ForEach(Array(model.transactions.enumerated()), id: \.element.id) { index, txn in
          if index > 0 { Divider().overlay(Theme.border) }
          TransactionRow(transaction: txn)
        }
      }
      .background(Theme.card)
      .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous))
      .overlay(
        RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous)
          .strokeBorder(Theme.border, lineWidth: 1))
    }
  }
}

/// One transaction: description + date/category caption on the left, the
/// signed amount (green/red like the web) and status pill on the right.
struct TransactionRow: View {
  /// nil renders a skeleton row.
  let transaction: FinancierKit.Transaction?

  var body: some View {
    HStack(alignment: .center, spacing: 12) {
      VStack(alignment: .leading, spacing: 3) {
        Text(transaction?.description ?? "Placeholder merchant")
          .font(.subheadline)
          .lineLimit(1)
        Text(caption)
          .font(.caption)
          .foregroundStyle(Theme.mutedForeground)
      }
      Spacer(minLength: 12)
      VStack(alignment: .trailing, spacing: 3) {
        Text(transaction?.amount.formattedUSD ?? "$00.00")
          .font(.subheadline.weight(.medium))
          .monospacedDigit()
          .foregroundStyle(amountColor)
        StatusBadge(status: transaction?.status ?? "posted")
      }
    }
    .padding(.horizontal, 14)
    .padding(.vertical, 10)
  }

  /// Web: date verbatim (ISO), category from `details.category`, "—" when absent.
  private var caption: String {
    guard let transaction else { return "0000-00-00 · —" }
    let category = transaction.details?["category"]?.stringValue ?? "—"
    return "\(transaction.date) · \(category.capitalized)"
  }

  /// Web colors: negative amounts red, everything else (including 0) green.
  private var amountColor: Color {
    guard let transaction else { return .primary }
    return transaction.amount.amount < 0 ? Theme.negative : Theme.positive
  }
}
