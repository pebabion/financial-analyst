import ClerkKit
import StripeFinancialConnections  // re-exports StripeCore → STPAPIClient
import SwiftUI

@main
struct FinancierApp: App {
  @AppStorage(AppearanceTheme.storageKey) private var appearanceRaw = AppearanceTheme.system
    .rawValue

  init() {
    Clerk.configure(publishableKey: AppConfig.clerkPublishableKey)
    // Financial Connections needs the publishable key set before the sheet is
    // presented; skip when unset (local Debug without a Stripe test key).
    if let stripeKey = AppConfig.stripePublishableKey {
      STPAPIClient.shared.publishableKey = stripeKey
    }
  }

  var body: some Scene {
    WindowGroup {
      RootView()
        .environment(Clerk.shared)
        .tint(Theme.tint)
        .preferredColorScheme(
          (AppearanceTheme(rawValue: appearanceRaw) ?? .system).colorScheme)
    }
  }
}
