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
              Task { await model.load(environment: session.environment) }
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
      .toolbar {
        ToolbarItem(placement: .topBarTrailing) {
          EnvironmentBadge()
        }
      }
      .navigationDestination(for: Account.self) { account in
        AccountDetailView(
          account: account,
          balance: model.balances[account.id],
          backend: session.backend)
      }
      .task(id: "\(session.loaded)-\(session.environment.rawValue)") {
        // First load once the session settles, and reload whenever the
        // Demo/Live environment flips.
        guard session.loaded else { return }
        if model.loadedEnvironment != session.environment {
          await model.load(environment: session.environment)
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
      }
      .refreshable {
        await model.load(environment: session.environment, showSpinner: false)
      }
    }
  }

  // ── Loaded content ──────────────────────────────────────────────

  private var content: some View {
    ScrollView {
      VStack(alignment: .leading, spacing: 20) {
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

  /// The dashboard's two stat tiles; each renders only when it has accounts.
  private var summaryTiles: some View {
    let totals = model.totals
    return HStack(spacing: 12) {
      if totals.cashCount > 0 {
        StatTile(
          label: "Cash",
          value: Money(totals.cash).formattedUSD,
          caption: plural(totals.cashCount, "account"))
      }
      if totals.cardCount > 0 {
        StatTile(
          label: "Card balances",
          value: Money(totals.cards).formattedUSD,
          caption: plural(totals.cardCount, "card"))
      }
    }
  }

  private func plural(_ count: Int, _ noun: String) -> String {
    "\(count) \(noun)\(count == 1 ? "" : "s")"
  }

  private func institutionSection(_ group: InstitutionGroup) -> some View {
    VStack(alignment: .leading, spacing: 8) {
      HStack(spacing: 8) {
        InstitutionLogoView(name: group.institution.name, size: 24)
        Text(group.institution.name.uppercased())
          .font(.caption.weight(.semibold))
          .foregroundStyle(Theme.mutedForeground)
          .kerning(0.5)
      }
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

/// A summary tile: caption label, large tabular-figure value, count caption.
struct StatTile: View {
  let label: String
  let value: String
  let caption: String

  var body: some View {
    VStack(alignment: .leading, spacing: 4) {
      Text(label)
        .font(.caption)
        .foregroundStyle(Theme.mutedForeground)
      Text(value)
        .font(.title2.weight(.semibold))
        .monospacedDigit()
        .lineLimit(1)
        .minimumScaleFactor(0.7)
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

/// One account row: name + masked last four, account-type caption, and the
/// primary balance (credit → ledger, else available ?? ledger) right-aligned.
struct AccountRow: View {
  /// nil renders a fixed-size skeleton row (under `.redacted`).
  let account: Account?
  let balance: Balance?

  var body: some View {
    HStack(spacing: 12) {
      VStack(alignment: .leading, spacing: 2) {
        HStack(spacing: 6) {
          Text(account?.name ?? "Placeholder account")
            .font(.subheadline.weight(.medium))
            .foregroundStyle(.primary)
          if let lastFour = account?.lastFour, !lastFour.isEmpty {
            Text("···· \(lastFour)")
              .font(.subheadline)
              .foregroundStyle(Theme.mutedForeground)
          }
        }
        Text(account.map(formatAccountType) ?? "Checking")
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
}
