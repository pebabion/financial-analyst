import FinancierKit
import SwiftUI

/// One account, matching the web accounts page: a header with the
/// institution logo, "institution · type · ···· last4" description and
/// Available/Ledger figures, then the transactions list with its
/// "Balance updated" caption.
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
        transactionsSection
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
    VStack(alignment: .leading, spacing: 12) {
      HStack(spacing: 12) {
        InstitutionLogoView(name: account.institution.name, size: 40)
        VStack(alignment: .leading, spacing: 2) {
          Text(account.name)
            .font(.headline)
          Text(description)
            .font(.caption)
            .foregroundStyle(Theme.mutedForeground)
        }
      }
      if balance?.available != nil || balance?.ledger != nil {
        HStack(spacing: 24) {
          if let available = balance?.available {
            balanceStat("AVAILABLE", available)
          }
          if let ledger = balance?.ledger {
            balanceStat("LEDGER", ledger)
          }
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

  /// "Example Bank · Checking · ···· 6789" — the web's PageHeader description.
  private var description: String {
    var parts = [account.institution.name, formatAccountType(account)]
    if !account.lastFour.isEmpty { parts.append("···· \(account.lastFour)") }
    return parts.joined(separator: " · ")
  }

  private func balanceStat(_ label: String, _ money: Money) -> some View {
    VStack(alignment: .leading, spacing: 2) {
      Text(label)
        .font(.caption2.weight(.semibold))
        .kerning(0.6)
        .foregroundStyle(Theme.mutedForeground)
      Text(money.formattedUSD)
        .font(.subheadline.weight(.semibold))
        .monospacedDigit()
    }
  }

  private var transactionsSection: some View {
    VStack(alignment: .leading, spacing: 8) {
      HStack {
        Text("TRANSACTIONS")
          .font(.caption2.weight(.semibold))
          .kerning(0.6)
          .foregroundStyle(Theme.mutedForeground)
        Spacer()
        if let updated = balance?.updatedAt {
          Text("Balance updated \(updated, format: .dateTime.day().month().year().hour().minute())")
            .font(.caption2)
            .foregroundStyle(Theme.mutedForeground)
        }
      }
      transactions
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
      Text("No transactions yet for this account.")
        .font(.footnote)
        .foregroundStyle(Theme.mutedForeground)
        .frame(maxWidth: .infinity)
        .padding(.vertical, 32)
        .background(
          RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous)
            .strokeBorder(Theme.border, style: StrokeStyle(lineWidth: 1, dash: [4, 4])))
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

/// One transaction, following the web's table semantics: description (+
/// counterparty when it differs), "Jul 23 · Category" caption, and the
/// amount — colour marks the exception, not the rule: only positive
/// amounts are green (with a "+"); outflows are plain ink. A status pill
/// appears only when the transaction isn't simply posted.
struct TransactionRow: View {
  /// nil renders a skeleton row.
  let transaction: FinancierKit.Transaction?

  var body: some View {
    HStack(alignment: .center, spacing: 12) {
      VStack(alignment: .leading, spacing: 3) {
        Text(transaction?.description ?? "Placeholder merchant")
          .font(.subheadline)
          .lineLimit(1)
        if let counterparty, counterparty != transaction?.description {
          Text(counterparty)
            .font(.caption)
            .foregroundStyle(Theme.mutedForeground)
            .lineLimit(1)
        }
        Text(caption)
          .font(.caption)
          .foregroundStyle(Theme.mutedForeground)
      }
      Spacer(minLength: 12)
      VStack(alignment: .trailing, spacing: 3) {
        Text(amountText)
          .font(.subheadline.weight(.medium))
          .monospacedDigit()
          .foregroundStyle(amountColor)
        if let status = transaction?.status, status.lowercased() != "posted" {
          StatusBadge(status: status)
        }
      }
    }
    .padding(.horizontal, 14)
    .padding(.vertical, 10)
  }

  private var counterparty: String? {
    transaction?.details?["counterparty"]?["name"]?.stringValue
  }

  /// "Jul 23 · Groceries" — category from details, falling back to the
  /// top-level column, omitted entirely when absent (the web's conditional
  /// Category column).
  private var caption: String {
    guard let transaction else { return "Jul 0 · —" }
    let date = LedgerDate.format(transaction.date)
    let category =
      transaction.details?["category"]?.stringValue ?? transaction.category
    guard let category, !category.isEmpty else { return date }
    return "\(date) · \(category.prefix(1).uppercased() + category.dropFirst())"
  }

  private var amountText: String {
    guard let transaction else { return "$00.00" }
    let formatted = transaction.amount.formattedUSD
    return transaction.amount.amount > 0 ? "+\(formatted)" : formatted
  }

  private var amountColor: Color {
    guard let transaction else { return .primary }
    return transaction.amount.amount > 0 ? Theme.positive : .primary
  }
}
