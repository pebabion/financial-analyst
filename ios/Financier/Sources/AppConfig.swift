import Foundation

/// Server endpoints. Dev defaults match the local stack (`just dev`); the
/// simulator reaches the host's localhost directly. Prod values serve both
/// services behind Caddy on one origin (`/api`, `/agent`).
enum AppConfig {
  #if DEBUG
    static let backendBaseURL = URL(string: "http://localhost:8000/api")!
    static let agentBaseURL = URL(string: "http://localhost:2024")!
    /// Publishable key — a public client identifier by design (the same key
    /// ships in the web bundle via VITE_CLERK_PUBLISHABLE_KEY). Dev instance.
    static let clerkPublishableKey =
      "pk_test_bm90YWJsZS1nb3BoZXItMjYuY2xlcmsuYWNjb3VudHMuZGV2JA"
  #else
    static let backendBaseURL = URL(string: "https://financier.pebabion.com/api")!
    static let agentBaseURL = URL(string: "https://financier.pebabion.com/agent")!
    // TODO: production Clerk instance key before any TestFlight build.
    static let clerkPublishableKey =
      "pk_test_bm90YWJsZS1nb3BoZXItMjYuY2xlcmsuYWNjb3VudHMuZGV2JA"
  #endif
}
