import FinancierKit
import Foundation

extension Decimal {
  /// Display currency string (e.g. "$1,234.56"). Currency code comes from the
  /// account; defaults to USD for cross-account totals.
  func currencyString(code: String = "USD") -> String {
    formatted(.currency(code: code))
  }
}

extension Money {
  func currencyString(code: String = "USD") -> String {
    amount.currencyString(code: code)
  }
}

/// Prettify a raw account subtype/type like "credit_card" → "Credit card".
func accountTypeLabel(_ account: Account) -> String {
  let raw = (account.subtype.isEmpty ? account.type : account.subtype)
    .replacingOccurrences(of: "_", with: " ")
    .trimmingCharacters(in: .whitespaces)
  guard let first = raw.first else { return "" }
  return first.uppercased() + raw.dropFirst()
}
