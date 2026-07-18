import Foundation

/// Shared JSON coding configuration for both services' payloads:
/// snake_case keys, and dates in the shapes FastAPI and LangGraph actually
/// emit (ISO 8601, with or without fractional seconds; FastAPI serializes
/// naive datetimes with no timezone designator — treated as UTC).
public enum JSONCoding {
  public static func decoder() -> JSONDecoder {
    let decoder = JSONDecoder()
    decoder.keyDecodingStrategy = .convertFromSnakeCase
    decoder.dateDecodingStrategy = .custom { decoder in
      let container = try decoder.singleValueContainer()
      let raw = try container.decode(String.self)
      guard let date = parseDate(raw) else {
        throw DecodingError.dataCorruptedError(
          in: container, debugDescription: "Unrecognized date: \(raw)")
      }
      return date
    }
    return decoder
  }

  public static func encoder() -> JSONEncoder {
    let encoder = JSONEncoder()
    encoder.keyEncodingStrategy = .convertToSnakeCase
    encoder.dateEncodingStrategy = .iso8601
    return encoder
  }

  public static func parseDate(_ raw: String) -> Date? {
    var value = raw
    let hasTimeZone =
      value.hasSuffix("Z")
      || value.range(of: #"[+-]\d{2}:?\d{2}$"#, options: .regularExpression) != nil
    if !hasTimeZone { value += "Z" }

    let fractional = Date.ISO8601FormatStyle(includingFractionalSeconds: true)
    let plain = Date.ISO8601FormatStyle()
    return (try? fractional.parse(value)) ?? (try? plain.parse(value))
  }
}
