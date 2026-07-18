import Foundation

/// Server endpoints. Dev defaults match the local stack (`just dev`); the
/// simulator reaches the host's localhost directly. Prod values serve both
/// services behind Caddy on one origin (`/api`, `/agent`).
enum AppConfig {
  #if DEBUG
    static let backendBaseURL = URL(string: "http://localhost:8000/api")!
    static let agentBaseURL = URL(string: "http://localhost:2024")!
  #else
    static let backendBaseURL = URL(string: "https://financier.pebabion.com/api")!
    static let agentBaseURL = URL(string: "https://financier.pebabion.com/agent")!
  #endif
}
