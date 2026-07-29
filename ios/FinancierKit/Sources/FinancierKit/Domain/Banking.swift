import Foundation

/// Business rules the Accounts surface shares with the web dashboard
/// (`frontend/src/pages/DashboardPage.tsx` + `components/AccountList.tsx`).
/// Ported verbatim so both clients read the same numbers off the same data.

/// The one balance shown next to an account row: credit cards show what you
/// owe (ledger); everything else shows spendable money (available, falling
/// back to ledger).
public func primaryBalance(account: Account, balance: Balance?) -> Money? {
  guard let balance else { return nil }
  if account.type == "credit" { return balance.ledger }
  return balance.available ?? balance.ledger
}

/// The accounts page's summary tiles (Cash / Owed on cards / Net). Every
/// account is counted; only accounts with a known balance contribute to the
/// sums. Card debt is kept as a positive magnitude ("owed"), and
/// net = cash − owed — the web's exact rule.
public struct AccountTotals: Sendable, Equatable {
  public var cash: Decimal = 0
  /// What's owed across credit cards, as a positive magnitude.
  public var owed: Decimal = 0
  public var cashCount = 0
  public var cardCount = 0

  public var net: Decimal { cash - owed }

  public static func compute(accounts: [Account], balances: [String: Balance]) -> AccountTotals {
    var totals = AccountTotals()
    for account in accounts {
      let balance = balances[account.id]
      if account.type == "credit" {
        totals.cardCount += 1
        if let ledger = balance?.ledger { totals.owed += abs(ledger.amount) }
      } else {
        totals.cashCount += 1
        if let value = balance?.available ?? balance?.ledger { totals.cash += value.amount }
      }
    }
    return totals
  }
}

/// "credit_card" → "Credit card": subtype when present, else type,
/// underscores to spaces, sentence-cased.
public func formatAccountType(_ account: Account) -> String {
  let raw = account.subtype.isEmpty ? account.type : account.subtype
  let spaced = raw.replacingOccurrences(of: "_", with: " ").lowercased()
  guard let first = spaced.first else { return spaced }
  return first.uppercased() + spaced.dropFirst()
}

/// Accounts grouped by institution, preserving arrival order (the backend
/// already sorts by institution then account name).
public struct InstitutionGroup: Sendable, Equatable, Identifiable {
  public let institution: Institution
  public var accounts: [Account]

  public var id: String { institution.id }
}

public func institutionGroups(_ accounts: [Account]) -> [InstitutionGroup] {
  var groups: [InstitutionGroup] = []
  var indexByName: [String: Int] = [:]
  for account in accounts {
    if let index = indexByName[account.institution.name] {
      groups[index].accounts.append(account)
    } else {
      indexByName[account.institution.name] = groups.count
      groups.append(InstitutionGroup(institution: account.institution, accounts: [account]))
    }
  }
  return groups
}

public enum InstitutionAvatar {
  /// Logo asset lookup key, port of the web's `slugify`: lowercase,
  /// non-alphanumerics collapsed to "-", edge hyphens stripped.
  public static func slug(_ name: String) -> String {
    var result = ""
    var pendingHyphen = false
    for scalar in name.lowercased().unicodeScalars {
      if ("a"..."z").contains(String(scalar)) || ("0"..."9").contains(String(scalar)) {
        if pendingHyphen, !result.isEmpty { result.append("-") }
        pendingHyphen = false
        result.unicodeScalars.append(scalar)
      } else {
        pendingHyphen = true
      }
    }
    return result
  }

  private static let stopWords: Set<String> = ["of", "the", "and", "for", "&"]

  /// Up to two initials, skipping connector words: "Bank of America" → "BA".
  public static func initials(_ name: String) -> String {
    let words = name.split(separator: " ").map(String.init)
    let meaningful = words.filter { !stopWords.contains($0.lowercased()) }
    let source = meaningful.isEmpty ? words : meaningful
    return source.prefix(2).compactMap(\.first).map(String.init).joined().uppercased()
  }
}
