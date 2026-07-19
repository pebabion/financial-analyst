import ClerkKit
import SwiftUI

@main
struct FinancierApp: App {
  @AppStorage(AppearanceTheme.storageKey) private var appearanceRaw = AppearanceTheme.system
    .rawValue

  init() {
    Clerk.configure(publishableKey: AppConfig.clerkPublishableKey)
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
