import Foundation

/// Display formatting for money, mirroring the web's single hardcoded
/// formatter (`frontend/src/lib/formatters.ts`): en-US USD, so negatives
/// render "-$12.34". `account.currency` is ignored there too.
extension Money {
  private static let usd: NumberFormatter = {
    let formatter = NumberFormatter()
    formatter.numberStyle = .currency
    formatter.locale = Locale(identifier: "en_US")
    formatter.currencyCode = "USD"
    return formatter
  }()

  /// "$1,234.56" / "-$12.34".
  public var formattedUSD: String {
    Money.usd.string(from: amount as NSDecimalNumber) ?? "$\(amount)"
  }
}

public enum NumberDisplay {
  /// Compact axis ticks, port of the web chart's Y formatter:
  /// 8421.5 → "8.4K", 2_100_000 → "2.1M". Below 1000 the plain value.
  public static func compact(_ value: Double) -> String {
    let magnitude = abs(value)
    func trim(_ scaled: Double, _ suffix: String) -> String {
      let rounded = (scaled * 10).rounded() / 10
      let text =
        rounded == rounded.rounded()
        ? String(Int(rounded)) : String(format: "%.1f", rounded)
      return text + suffix
    }
    if magnitude >= 1_000_000_000 { return trim(value / 1_000_000_000, "B") }
    if magnitude >= 1_000_000 { return trim(value / 1_000_000, "M") }
    if magnitude >= 1000 { return trim(value / 1000, "K") }
    if value == value.rounded() { return String(Int(value)) }
    return String(format: "%.1f", value)
  }
}
