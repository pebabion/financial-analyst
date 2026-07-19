import ClerkKit
import SwiftUI

@main
struct FinancierApp: App {
  init() {
    Clerk.configure(publishableKey: AppConfig.clerkPublishableKey)
  }

  var body: some Scene {
    WindowGroup {
      RootView()
        .environment(Clerk.shared)
        .tint(Theme.tint)
    }
  }
}
