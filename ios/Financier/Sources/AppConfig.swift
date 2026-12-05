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

  /// Injected per build configuration via Info.plist (see project.yml):
  /// Debug carries the dev-instance pk_test key (a public client identifier —
  /// the same key the web bundle ships); Release requires a pk_live key at
  /// build time, enforced by a guard build phase.
  static let clerkPublishableKey: String = {
    guard
      let key = Bundle.main.object(forInfoDictionaryKey: "ClerkPublishableKey") as? String,
      key.hasPrefix("pk_")
    else {
      fatalError("ClerkPublishableKey missing from Info.plist — check project.yml")
    }
    return key
  }()

}
