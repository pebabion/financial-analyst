import FinancierKit
import SwiftUI

/// The web dashboard (`/settings/accounts`) as a native screen: Cash and
/// Card-balance summary tiles, accounts grouped by institution, and a push
/// into per-account transactions. Same business rules, same numbers.
struct AccountsView: View {
  @Environment(SessionStore.self) private var session
  @State private var model: AccountsViewModel
  @State private var path: [Account] = []

  init(backend: BackendClient) {
    _model = State(initialValue: AccountsViewModel(backend: backend))
  }

  var body: some View {
    NavigationStack(path: $path) {
      Group {
        switch model.loadState {
        case .loading:
          loadingState
        case .failed(let message):
          ContentUnavailableView {
            Label("Couldn't load accounts", systemImage: "wifi.exclamationmark")
          } description: {
            Text(message)
          } actions: {
            Button("Try again") {
              Task { await model.load() }
            }
            .buttonStyle(.borderedProminent)
          }
        case .loaded where model.accounts.isEmpty:
          emptyState
        case .loaded:
          content
        }
      }
      .navigationTitle("Accounts")
      .navigationDestination(for: Account.self) { account in
        AccountDetailView(
          account: account,
          balance: model.balances[account.id],
          backend: session.backend)
      }
      .task {
        guard !model.hasLoaded else { return }
        await model.load()
        #if DEBUG
          // Headless verification: deep-link into an account by last four
          // ("-openAccount 4321"), or the first account with no value.
          let args = ProcessInfo.processInfo.arguments
          if let index = args.firstIndex(of: "-openAccount"), path.isEmpty {
            let wanted = args.indices.contains(index + 1) ? args[index + 1] : ""
            let match =
              model.accounts.first { $0.lastFour == wanted } ?? model.accounts.first
            if let match { path = [match] }
          }
        #endif
      }
      .refreshable {
        await model.load(showSpinner: false)
      }
    }
  }

  // ── Loaded content ──────────────────────────────────────────────

  private var content: some View {
    ScrollView {
      VStack(alignment: .leading, spacing: 20) {
        if session.loaded && !session.hasPro {
          Text(
            "These balances stopped updating when your Pro access ended. Upgrade on the web to resume syncing."
          )
          .font(.footnote)
          .foregroundStyle(Theme.mutedForeground)
          .frame(maxWidth: .infinity, alignment: .leading)
          .padding(14)
          .background(Theme.card)
          .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous))
          .overlay(
            RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous)
              .strokeBorder(Theme.border, lineWidth: 1))
        }
        summaryTiles
        ForEach(model.groups) { group in
          institutionSection(group)
        }
      }
      .padding(.horizontal)
      .padding(.vertical, 12)
    }
    .background(Theme.background)
  }

  /// The web's summary tiles under the "All accounts" eyebrow: Cash, Owed on
  /// cards (a positive magnitude), and Net (cash − owed) when both exist.
  private var summaryTiles: some View {
    let totals = model.totals
    return VStack(alignment: .leading, spacing: 8) {
      Text("ALL ACCOUNTS")
        .font(.caption2.weight(.semibold))
        .kerning(0.6)
        .foregroundStyle(Theme.mutedForeground)
      HStack(spacing: 12) {
        if totals.cashCount > 0 {
          StatTile(
            label: "Cash",
            value: Money(totals.cash).formattedUSD,
            caption: plural(totals.cashCount, "account"))
        }
        if totals.cardCount > 0 {
          StatTile(
            label: "Owed on cards",
            value: Money(totals.owed).formattedUSD,
            caption: plural(totals.cardCount, "card"))
        }
      }
      if totals.cashCount > 0 && totals.cardCount > 0 {
        StatTile(
          label: "Net",
          value: Money(totals.net).formattedUSD,
          caption: "Cash minus card balances",
          valueColor: totals.net < 0 ? Theme.negative : nil)
      }
    }
  }

  private func plural(_ count: Int, _ noun: String) -> String {
    "\(count) \(noun)\(count == 1 ? "" : "s")"
  }

  private func institutionSection(_ group: InstitutionGroup) -> some View {
    VStack(alignment: .leading, spacing: 8) {
      // Text-only group header — the web's account rail deliberately drops
      // the logo tile here (the logo lives on the account detail header).
      Text(group.institution.name)
        .font(.caption)
        .foregroundStyle(Theme.mutedForeground)
      VStack(spacing: 0) {
        ForEach(Array(group.accounts.enumerated()), id: \.element.id) { index, account in
          if index > 0 {
            Divider().overlay(Theme.border)
          }
          NavigationLink(value: account) {
            AccountRow(account: account, balance: model.balances[account.id])
          }
          .buttonStyle(.plain)
        }
      }
      .background(Theme.card)
      .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous))
      .overlay(
        RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous)
          .strokeBorder(Theme.border, lineWidth: 1))
    }
  }

  // ── Empty / loading ─────────────────────────────────────────────

  private var emptyState: some View {
    ContentUnavailableView {
      Label("No accounts yet", systemImage: "creditcard")
    } description: {
      Text("Connect a bank to start tracking balances and transactions.")
    } actions: {
      NavigationLink {
        ConnectionsView(backend: session.backend)
      } label: {
        Text("Connect a bank")
      }
      .buttonStyle(.borderedProminent)
    }
  }

  private var loadingState: some View {
    ScrollView {
      VStack(alignment: .leading, spacing: 20) {
        HStack(spacing: 12) {
          StatTile(label: "Cash", value: "$0,000.00", caption: "0 accounts")
          StatTile(label: "Cards", value: "$000.00", caption: "0 cards")
        }
        VStack(spacing: 0) {
          ForEach(0..<3, id: \.self) { index in
            if index > 0 { Divider().overlay(Theme.border) }
            AccountRow(account: nil, balance: nil)
          }
        }
        .background(Theme.card)
        .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous))
        .overlay(
          RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous)
            .strokeBorder(Theme.border, lineWidth: 1))
      }
      .padding(.horizontal)
      .padding(.vertical, 12)
    }
    .redacted(reason: .placeholder)
    .disabled(true)
  }
}

// ── Pieces ──────────────────────────────────────────────────────────

/// A summary tile: eyebrow label, large tabular-figure value, count caption.
/// `valueColor` follows the web's StatCard `tone` — only for values whose
/// sign is the point (a negative Net).
struct StatTile: View {
  let label: String
  let value: String
  let caption: String
  var valueColor: Color?

  var body: some View {
    VStack(alignment: .leading, spacing: 4) {
      Text(label.uppercased())
        .font(.caption2.weight(.semibold))
        .kerning(0.6)
        .foregroundStyle(Theme.mutedForeground)
      Text(value)
        .font(.title2.weight(.semibold))
        .monospacedDigit()
        .lineLimit(1)
        .minimumScaleFactor(0.7)
        .foregroundStyle(valueColor ?? .primary)
      Text(caption)
        .font(.caption)
        .foregroundStyle(Theme.mutedForeground)
    }
    .frame(maxWidth: .infinity, alignment: .leading)
    .padding(14)
    .background(Theme.card)
    .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous))
    .overlay(
      RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous)
        .strokeBorder(Theme.border, lineWidth: 1))
  }
}

/// One account row, matching the web rail: name, then "type ···· last4"
/// caption, and the primary balance (credit → ledger, else
/// available ?? ledger) right-aligned.
struct AccountRow: View {
  /// nil renders a fixed-size skeleton row (under `.redacted`).
  let account: Account?
  let balance: Balance?

  var body: some View {
    HStack(spacing: 12) {
      VStack(alignment: .leading, spacing: 2) {
        Text(account?.name ?? "Placeholder account")
          .font(.subheadline.weight(.medium))
          .foregroundStyle(.primary)
        Text(subtitle)
          .font(.caption)
          .foregroundStyle(Theme.mutedForeground)
      }
      Spacer(minLength: 12)
      if let account, let money = primaryBalance(account: account, balance: balance) {
        Text(money.formattedUSD)
          .font(.subheadline.weight(.medium))
          .monospacedDigit()
      } else if account == nil {
        Text("$0,000.00").font(.subheadline).monospacedDigit()
      }
      Image(systemName: "chevron.right")
        .font(.caption.weight(.semibold))
        .foregroundStyle(Theme.mutedForeground)
    }
    .padding(.horizontal, 14)
    .padding(.vertical, 12)
    .contentShape(Rectangle())
  }

  /// "cash ···· 6789", the web rail's second line.
  private var subtitle: String {
    guard let account else { return "cash ···· 0000" }
    let lastFour = account.lastFour.isEmpty ? "" : " ···· \(account.lastFour)"
    return account.type + lastFour
  }
}
