import Foundation

/// Mirrors `backend/app/schemas/` field-for-field (snake_case handled by
/// `JSONCoding`). A CI drift-lock decodes fixtures generated from the pydantic
/// schemas against these types — change them together.

public struct Institution: Codable, Sendable, Equatable, Hashable {
  public let id: String
  public let name: String

  public init(id: String, name: String) {
    self.id = id
    self.name = name
  }
}

public struct Account: Codable, Sendable, Equatable, Hashable, Identifiable {
  public let id: String
  public let enrollmentId: String
  public let institution: Institution
  public let name: String
  public let type: String
  public let subtype: String
  public let currency: String
  public let lastFour: String
  public let status: String

  public init(
    id: String, enrollmentId: String, institution: Institution, name: String, type: String,
    subtype: String, currency: String, lastFour: String, status: String
  ) {
    self.id = id
    self.enrollmentId = enrollmentId
    self.institution = institution
    self.name = name
    self.type = type
    self.subtype = subtype
    self.currency = currency
    self.lastFour = lastFour
    self.status = status
  }
}

public struct Balance: Codable, Sendable, Equatable {
  public let accountId: String
  public let available: Money?
  public let ledger: Money?
  public let updatedAt: Date
}

public struct Transaction: Codable, Sendable, Equatable, Identifiable {
  public let id: String
  public let accountId: String
  /// ISO date (YYYY-MM-DD) as the API sends it.
  public let date: String
  public let description: String
  public let amount: Money
  public let status: String
  public let category: String?
  public let details: JSONValue?

  public init(
    id: String, accountId: String, date: String, description: String, amount: Money,
    status: String, category: String?, details: JSONValue?
  ) {
    self.id = id
    self.accountId = accountId
    self.date = date
    self.description = description
    self.amount = amount
    self.status = status
    self.category = category
    self.details = details
  }
}

public struct Enrollment: Codable, Sendable, Equatable, Identifiable {
  public enum State: String, Codable, Sendable {
    case active
    case needsAttention = "needs_attention"
    case disconnected
  }

  public enum RecoveryAction: String, Codable, Sendable {
    case relink
    case reconnect
  }

  public let id: String
  public let institutionName: String
  public let createdAt: Date
  public let disconnectedAt: Date?
  public let state: State
  public let recoveryAction: RecoveryAction?

  private enum CodingKeys: String, CodingKey {
    case id
    case institutionName
    case createdAt
    case disconnectedAt
    case state
    case recoveryAction
  }

  public init(
    id: String,
    institutionName: String,
    createdAt: Date,
    disconnectedAt: Date?,
    state: State = .active,
    recoveryAction: RecoveryAction? = nil
  ) {
    self.id = id
    self.institutionName = institutionName
    self.createdAt = createdAt
    self.disconnectedAt = disconnectedAt
    self.state = state
    self.recoveryAction = recoveryAction
  }

  public init(from decoder: Decoder) throws {
    let values = try decoder.container(keyedBy: CodingKeys.self)
    id = try values.decode(String.self, forKey: .id)
    institutionName = try values.decode(String.self, forKey: .institutionName)
    createdAt = try values.decode(Date.self, forKey: .createdAt)
    disconnectedAt = try values.decodeIfPresent(Date.self, forKey: .disconnectedAt)
    state =
      try values.decodeIfPresent(State.self, forKey: .state)
      ?? (disconnectedAt == nil ? .active : .disconnected)
    recoveryAction =
      try values.decodeIfPresent(RecoveryAction.self, forKey: .recoveryAction)
      ?? (state == .disconnected ? .reconnect : nil)
  }

  public func encode(to encoder: Encoder) throws {
    var values = encoder.container(keyedBy: CodingKeys.self)
    try values.encode(id, forKey: .id)
    try values.encode(institutionName, forKey: .institutionName)
    try values.encode(createdAt, forKey: .createdAt)
    try values.encodeIfPresent(disconnectedAt, forKey: .disconnectedAt)
    try values.encode(state, forKey: .state)
    try values.encodeIfPresent(recoveryAction, forKey: .recoveryAction)
  }
}

/// `POST /stripe/link-session` — a Stripe Financial Connections session. The
/// `clientSecret` feeds `FinancialConnectionsSheet`; the `id` is posted back
/// to `/stripe/link-session/complete` once the user has linked accounts.
public struct LinkSession: Decodable, Sendable, Equatable {
  public let id: String
  public let clientSecret: String

  public init(id: String, clientSecret: String) {
    self.id = id
    self.clientSecret = clientSecret
  }
}

public struct UserProfile: Codable, Sendable, Equatable {
  public let id: String
  public let email: String
  public let name: String?
}
