import Foundation

/// Mirrors `backend/app/schemas/` field-for-field (snake_case handled by
/// `JSONCoding`). A CI drift-lock decodes fixtures generated from the pydantic
/// schemas against these types — change them together.

public struct Institution: Codable, Sendable, Equatable, Hashable {
  public let id: String
  public let name: String
}

public struct Account: Codable, Sendable, Equatable, Identifiable {
  public let id: String
  public let enrollmentId: String
  public let institution: Institution
  public let name: String
  public let type: String
  public let subtype: String
  public let currency: String
  public let lastFour: String
  public let status: String
}

public struct Balance: Codable, Sendable, Equatable {
  public let accountId: String
  public let available: Money?
  public let ledger: Money?
}

public struct Transaction: Codable, Sendable, Equatable, Identifiable {
  public let id: String
  public let accountId: String
  /// ISO date (YYYY-MM-DD) as the API sends it.
  public let date: String
  public let description: String
  public let amount: Money
  public let status: String
  public let type: String
  public let category: String?
  public let details: JSONValue?
}

public struct Enrollment: Codable, Sendable, Equatable, Identifiable {
  public let id: String
  public let institutionName: String
  public let createdAt: Date
  public let disconnectedAt: Date?

  public init(id: String, institutionName: String, createdAt: Date, disconnectedAt: Date?) {
    self.id = id
    self.institutionName = institutionName
    self.createdAt = createdAt
    self.disconnectedAt = disconnectedAt
  }
}

public struct CreateEnrollmentRequest: Encodable, Sendable, Equatable {
  public let enrollmentId: String
  public let accessToken: String
  public let institutionId: String
  public let institutionName: String

  public init(
    enrollmentId: String, accessToken: String, institutionId: String, institutionName: String
  ) {
    self.enrollmentId = enrollmentId
    self.accessToken = accessToken
    self.institutionId = institutionId
    self.institutionName = institutionName
  }
}

/// `GET /connections/config` — the Teller application id (a public client
/// identifier) served by the backend so clients don't hardcode it.
public struct TellerConnectConfig: Codable, Sendable, Equatable {
  public let applicationId: String
}

public struct UserProfile: Codable, Sendable, Equatable {
  public let id: String
  public let email: String
  public let name: String?
}

public enum TellerEnvironment: String, Codable, Sendable, CaseIterable {
  case sandbox
  case production
}

public struct UserSettings: Codable, Sendable, Equatable {
  public let tellerEnvironment: TellerEnvironment

  public init(tellerEnvironment: TellerEnvironment) {
    self.tellerEnvironment = tellerEnvironment
  }
}
