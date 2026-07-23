import Foundation

/// Server endpoints. Dev defaults match the local stack (`just dev`); the
/// simulator reaches the host's localhost directly. Prod values serve both
/// services behind Caddy on one origin (`/api`, `/agent`).
enum AppConfig {
  /// Custom scheme Stripe Financial Connections redirects back to after the
  /// bank OAuth hop (registered in Info.plist `CFBundleURLTypes`). Demo/Live
  /// is decided server-side from the user's settings + entitlements, so the
  /// client no longer picks a provider environment.
  static let stripeReturnURL = "financier://stripe-connect"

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

  /// Stripe publishable key (public client id) for the Financial Connections
  /// SDK. `nil` when unset — Debug builds ship it blank unless you paste a
  /// Stripe test key in project.yml, so bank-linking is simply unavailable
  /// rather than crashing. Release carries the production key.
  static let stripePublishableKey: String? = {
    let key = Bundle.main.object(forInfoDictionaryKey: "StripePublishableKey") as? String
    return key?.hasPrefix("pk_") == true ? key : nil
  }()
}
