import FinancierKit
import SwiftUI

/// M1 shell: tab scaffold with placeholders. Real features land per milestone
/// (M2 dashboard, M3 connections, M4 chat) — each placeholder names its slice.
struct RootView: View {
  var body: some View {
    TabView {
      PlaceholderView(
        title: "Dashboard",
        systemImage: "chart.pie",
        note: "Accounts, balances, and recent transactions arrive in M2."
      )
      .tabItem { Label("Dashboard", systemImage: "chart.pie") }

      PlaceholderView(
        title: "Chat",
        systemImage: "bubble.left.and.text.bubble.right",
        note: "The finance agent arrives in M4."
      )
      .tabItem { Label("Chat", systemImage: "bubble.left.and.text.bubble.right") }

      PlaceholderView(
        title: "Settings",
        systemImage: "gearshape",
        note: "Environment toggle and appearance arrive in M5."
      )
      .tabItem { Label("Settings", systemImage: "gearshape") }
    }
  }
}

struct PlaceholderView: View {
  let title: String
  let systemImage: String
  let note: String

  var body: some View {
    NavigationStack {
      ContentUnavailableView {
        Label(title, systemImage: systemImage)
      } description: {
        Text(note)
      }
      .navigationTitle(ChatTitle.from(title))  // exercises the FinancierKit import
    }
  }
}

#Preview {
  RootView()
}
