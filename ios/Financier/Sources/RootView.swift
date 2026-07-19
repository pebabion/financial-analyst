import ClerkKit
import ClerkKitUI
import FinancierKit
import SwiftUI
import os

/// Auth gate + M1 tab shell. Signed out → Clerk's prebuilt AuthView; signed
/// in → the app tabs. Feature placeholders name their milestone (M2 dashboard,
/// M4 chat).
struct RootView: View {
  @Environment(Clerk.self) private var clerk

  var body: some View {
    if clerk.user != nil {
      SignedInView()
    } else {
      SignedOutView()
    }
  }
}

struct SignedOutView: View {
  @State private var authIsPresented = false

  var body: some View {
    VStack(spacing: 16) {
      Spacer()
      Image(systemName: "chart.pie.fill")
        .font(.system(size: 56))
        .foregroundStyle(.tint)
      Text("Financier")
        .font(.largeTitle.bold())
      Text("Your accounts, balances, and a finance agent that knows your data.")
        .font(.callout)
        .foregroundStyle(.secondary)
        .multilineTextAlignment(.center)
        .padding(.horizontal, 32)
      Spacer()
      Button("Sign in") {
        authIsPresented = true
      }
      .buttonStyle(.borderedProminent)
      .controlSize(.large)
      .padding(.bottom, 32)
    }
    .sheet(isPresented: $authIsPresented) {
      AuthView()
    }
  }
}

struct SignedInView: View {
  var body: some View {
    tabs
      #if DEBUG
        .task {
          // Auto-dump session-token claims to the unified log on launch —
          // readable via `log show --predicate 'process == "Financier"'`.
          // The empirical azp evidence for the native-token auth change.
          guard let jwt = try? await ClerkTokenProvider().token(),
            let claims = TokenClaims.decodePayload(jwt)
          else { return }
          let rendered = claims.sorted { $0.key < $1.key }
            .map { "\($0.key)=\($0.value)" }.joined(separator: " | ")
          os_log("FINANCIER_TOKEN_CLAIMS %{public}@", rendered)
        }
      #endif
  }

  private var tabs: some View {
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

      SettingsView()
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
      .navigationTitle(title)
    }
  }
}

#Preview {
  RootView()
    .environment(Clerk.shared)
}
