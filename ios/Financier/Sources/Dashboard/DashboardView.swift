import FinancierKit
import SwiftUI

/// The Accounts dashboard — native translation of the web's DashboardPage:
/// a cash/card summary, accounts grouped by institution, and (via push) each
/// account's balances + transactions.
struct DashboardView: View {
  private let backend: BackendClient
  @State private var model: DashboardViewModel

  init(backend: BackendClient) {
    self.backend = backend
    _model = State(initialValue: DashboardViewModel(backend: backend))
  }

  var body: some View {
    NavigationStack {
      Group {
        switch model.loadState {
        case .loading:
          loading
        case .failed:
          ContentUnavailableView {
            Label("Couldn't load accounts", systemImage: "wifi.exclamationmark")
          } description: {
            Text("Check your connection and try again.")
          } actions: {
            Button("Retry") { Task { await model.load() } }
              .buttonStyle(.borderedProminent)
          }
        case .loaded where model.isEmpty:
          ContentUnavailableView {
            Label("No accounts yet", systemImage: "building.columns")
          } description: {
            Text("Link a bank in Settings → Bank connections to track balances and transactions.")
          }
        case .loaded:
          content
        }
      }
      .navigationTitle("Accounts")
      .task { await model.load() }
      .refreshable { await model.load() }
    }
  }

  // ── Loaded content ──────────────────────────────────────────────

  private var content: some View {
    ScrollView {
      VStack(spacing: 20) {
        summary
        ForEach(model.groups, id: \.institution) { group in
          institution(group.institution, accounts: group.accounts)
        }
      }
      .padding()
    }
  }

  @ViewBuilder private var summary: some View {
    let totals = model.totals
    if totals.cashCount > 0 || totals.cardCount > 0 {
      HStack(spacing: 12) {
        if totals.cashCount > 0 {
          SummaryCard(
            label: "Cash", amount: totals.cash.currencyString(),
            detail: count(totals.cashCount, "account"))
        }
        if totals.cardCount > 0 {
          SummaryCard(
            label: "Card balances", amount: totals.cards.currencyString(),
            detail: count(totals.cardCount, "card"))
        }
      }
    }
  }

  private func institution(_ name: String, accounts: [Account]) -> some View {
    VStack(alignment: .leading, spacing: 8) {
      HStack(spacing: 8) {
        InstitutionBadge(name: name)
        Text(name.uppercased())
          .font(.caption.weight(.semibold))
          .tracking(0.5)
          .foregroundStyle(.secondary)
      }
      .padding(.leading, 2)

      VStack(spacing: 0) {
        ForEach(Array(accounts.enumerated()), id: \.element.id) { index, account in
          if index > 0 { Divider().padding(.leading, 16) }
          NavigationLink {
            AccountDetailView(
              account: account, balance: model.balances[account.id], backend: backend)
          } label: {
            AccountRow(account: account, balance: model.primaryBalance(account))
          }
          .buttonStyle(.plain)
        }
      }
      .background(.background.secondary, in: RoundedRectangle(cornerRadius: 12))
    }
  }

  private var loading: some View {
    ScrollView {
      VStack(spacing: 20) {
        HStack(spacing: 12) {
          SummaryCard(label: "Cash", amount: "$0.00", detail: "0 accounts")
          SummaryCard(label: "Card balances", amount: "$0.00", detail: "0 cards")
        }
        VStack(spacing: 0) {
          ForEach(0..<3, id: \.self) { index in
            if index > 0 { Divider().padding(.leading, 16) }
            AccountRow(
              account: Account(
                id: "placeholder", enrollmentId: "e",
                institution: Institution(id: "i", name: "Bank"),
                name: "Checking account", type: "depository", subtype: "checking",
                currency: "USD", lastFour: "0000", status: "open"),
              balance: Money(Decimal(0)))
          }
        }
        .background(.background.secondary, in: RoundedRectangle(cornerRadius: 12))
      }
      .padding()
    }
    .redacted(reason: .placeholder)
    .disabled(true)
  }

  private func count(_ n: Int, _ word: String) -> String {
    "\(n) \(word)\(n == 1 ? "" : "s")"
  }
}

/// One summary tile (Cash / Card balances).
private struct SummaryCard: View {
  let label: String
  let amount: String
  let detail: String

  var body: some View {
    VStack(alignment: .leading, spacing: 4) {
      Text(label)
        .font(.caption)
        .foregroundStyle(.secondary)
      Text(amount)
        .font(.title2.weight(.semibold))
        .monospacedDigit()
        .lineLimit(1)
        .minimumScaleFactor(0.7)
      Text(detail)
        .font(.caption)
        .foregroundStyle(.secondary)
    }
    .frame(maxWidth: .infinity, alignment: .leading)
    .padding(14)
    .background(.background.secondary, in: RoundedRectangle(cornerRadius: 12))
  }
}

/// Institution initial badge — mirrors the Connections avatar style.
private struct InstitutionBadge: View {
  let name: String

  private var initials: String {
    let stop: Set<String> = ["of", "the", "and", "for", "&"]
    let words = name.split(separator: " ").map(String.init)
    let meaningful = words.filter { !stop.contains($0.lowercased()) }
    let source = meaningful.isEmpty ? words : meaningful
    return source.prefix(2).compactMap(\.first).map(String.init).joined().uppercased()
  }

  var body: some View {
    RoundedRectangle(cornerRadius: 6)
      .fill(Theme.tint.opacity(0.12))
      .frame(width: 24, height: 24)
      .overlay {
        Text(initials.isEmpty ? "•" : initials)
          .font(.caption2.weight(.semibold))
          .foregroundStyle(Theme.tint)
      }
  }
}

/// One account row: name ···· last four, type, primary balance.
private struct AccountRow: View {
  let account: Account
  let balance: Money?

  var body: some View {
    HStack(spacing: 12) {
      VStack(alignment: .leading, spacing: 2) {
        (Text(account.name).foregroundStyle(.primary)
          + Text("  ···· \(account.lastFour)").foregroundStyle(.secondary))
          .font(.body)
          .lineLimit(1)
        let type = accountTypeLabel(account)
        if !type.isEmpty {
          Text(type).font(.caption).foregroundStyle(.secondary)
        }
      }
      Spacer(minLength: 8)
      if let balance {
        Text(balance.currencyString(code: account.currency))
          .font(.body.weight(.medium))
          .monospacedDigit()
      }
      Image(systemName: "chevron.right")
        .font(.caption.weight(.semibold))
        .foregroundStyle(.tertiary)
    }
    .padding(.horizontal, 16)
    .padding(.vertical, 12)
    .contentShape(Rectangle())
  }
}
