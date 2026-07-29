import ClerkKit
import ClerkKitUI
import FinancierKit
import SwiftUI

/// Auth gate + tab shell. Signed out → Clerk's prebuilt AuthView; signed
/// in → the app tabs (Chat, Accounts, Settings — the web app's surfaces).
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
  enum Tab { case chat, accounts, settings }

  /// App-wide session state (environment + plan), the SettingsContext
  /// equivalent — created once per signed-in session.
  @State private var session = SessionStore(
    backend: BackendClient(baseURL: AppConfig.backendBaseURL, tokenProvider: ClerkTokenProvider()))

  /// Chat first: it's the web app's landing surface (`/` → ChatPage).
  @State private var selection: Tab = {
    #if DEBUG
      // Headless verification: land where the harness asks.
      let args = ProcessInfo.processInfo.arguments
      if args.contains("-chatAutosend") { return .chat }
      if let index = args.firstIndex(of: "-initialTab"), args.indices.contains(index + 1) {
        switch args[index + 1] {
        case "accounts", "dashboard": return .accounts
        case "settings": return .settings
        default: return .chat
        }
      }
    #endif
    return .chat
  }()

  var body: some View {
    TabView(selection: $selection) {
      ChatView(
        client: AgentClient(baseURL: AppConfig.agentBaseURL, tokenProvider: agentTokens()),
        backend: BackendClient(
          baseURL: AppConfig.backendBaseURL, tokenProvider: ClerkTokenProvider())
      )
      .tabItem { Label("Chat", systemImage: "bubble.left.and.text.bubble.right") }
      .tag(Tab.chat)

      AccountsView(backend: session.backend)
        .tabItem { Label("Accounts", systemImage: "creditcard") }
        .tag(Tab.accounts)

      SettingsView()
        .tabItem { Label("Settings", systemImage: "gearshape") }
        .tag(Tab.settings)
    }
    .environment(session)
    .task { await session.load() }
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

#Preview {
  RootView()
    .environment(Clerk.shared)
}
