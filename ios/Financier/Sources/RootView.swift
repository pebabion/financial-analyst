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
  enum Tab { case dashboard, chat, settings }

  @State private var selection: Tab = {
    #if DEBUG
      // Headless verification: land where the harness asks.
      let args = ProcessInfo.processInfo.arguments
      if args.contains("-chatAutosend") { return .chat }
      if let index = args.firstIndex(of: "-initialTab"), args.indices.contains(index + 1) {
        switch args[index + 1] {
        case "chat": return .chat
        case "settings": return .settings
        default: return .dashboard
        }
      }
    #endif
    return .dashboard
  }()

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
    TabView(selection: $selection) {
      PlaceholderView(
        title: "Dashboard",
        systemImage: "chart.pie",
        note: "Accounts, balances, and recent transactions arrive in M2."
      )
      .tabItem { Label("Dashboard", systemImage: "chart.pie") }
      .tag(Tab.dashboard)

      ChatView(client: AgentClient(baseURL: AppConfig.agentBaseURL, tokenProvider: agentTokens()))
        .tabItem { Label("Chat", systemImage: "bubble.left.and.text.bubble.right") }
        .tag(Tab.chat)

      SettingsView(
        backend: BackendClient(
          baseURL: AppConfig.backendBaseURL, tokenProvider: ClerkTokenProvider())
      )
      .tabItem { Label("Settings", systemImage: "gearshape") }
      .tag(Tab.settings)
    }
  }

  /// Clerk everywhere — except DEBUG runs may point the AGENT at the local
  /// e2e stub server (`langgraph.e2e.json`) via `-agentE2EToken e2e-<u>:<env>`,
  /// so chat is exercisable before the azp auth change ships in the agent.
  private func agentTokens() -> any TokenProvider {
    #if DEBUG
      let args = ProcessInfo.processInfo.arguments
      if let index = args.firstIndex(of: "-agentE2EToken"), args.indices.contains(index + 1) {
        return StaticTokenProvider(args[index + 1])
      }
    #endif
    return ClerkTokenProvider()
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
