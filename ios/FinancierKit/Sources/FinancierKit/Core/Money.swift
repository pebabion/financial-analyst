import Foundation

/// A monetary amount. Decodes from either a JSON string (pydantic v2's JSON
/// form for `Decimal` — exact) or a JSON number (lenient fallback), and always
/// encodes as a string so no precision is lost on the wire. Never use
/// `Double` for money.
public struct Money: Sendable, Equatable, Hashable {
  public var amount: Decimal

  public init(_ amount: Decimal) {
    self.amount = amount
  }

  public init?(_ string: String) {
    guard let amount = Decimal(string: string, locale: Locale(identifier: "en_US_POSIX"))
    else { return nil }
    self.amount = amount
  }
}

extension Money: Codable {
  public init(from decoder: Decoder) throws {
    let container = try decoder.singleValueContainer()
    if let string = try? container.decode(String.self) {
      guard let money = Money(string) else {
        throw DecodingError.dataCorruptedError(
          in: container, debugDescription: "Not a decimal string: \(string)")
      }
      self = money
    } else {
      // JSON number: JSONDecoder routes Decimal through Double internally,
      // so exactness isn't guaranteed — the API serializes money as strings.
      amount = try container.decode(Decimal.self)
    }
  }

  public func encode(to encoder: Encoder) throws {
    var container = encoder.singleValueContainer()
    try container.encode("\(amount)")
  }
}
