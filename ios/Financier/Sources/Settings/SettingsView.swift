import ClerkKit
import FinancierKit
import SwiftUI

struct SettingsView: View {
  @Environment(Clerk.self) private var clerk
  @State private var model: SettingsViewModel
  @State private var signOutConfirmation = false
  #if DEBUG
    @State private var claimsDump: String?
  #endif

  private enum Route: Hashable {
    case connections
  }

  @State private var path: [Route] = {
    #if DEBUG
      // Headless verification: deep-link straight into Connections.
      if ProcessInfo.processInfo.arguments.contains("-openConnections") {
        return [.connections]
      }
    #endif
    return []
  }()

  init(backend: BackendClient) {
    _model = State(initialValue: SettingsViewModel(backend: backend))
  }

  var body: some View {
    NavigationStack(path: $path) {
      List {
        accountSection
        dataSection
        environmentSection
        #if DEBUG
          debugSection
        #endif
        signOutSection
      }
      .navigationTitle("Settings")
      .navigationDestination(for: Route.self) { route in
        switch route {
        case .connections:
          ConnectionsView(backend: model.backend, environment: model.environment)
        }
      }
      .task { await model.load() }
      .alert("Live requires a Pro subscription", isPresented: $model.proRequiredAlert) {
        Button("OK", role: .cancel) {}
      } message: {
        Text("Your current plan includes the sandbox environment.")
      }
      .alert(
        "Something went wrong",
        isPresented: Binding(
          get: { model.errorMessage != nil },
          set: { if !$0 { model.errorMessage = nil } })
      ) {
        Button("OK", role: .cancel) {}
      } message: {
        Text(model.errorMessage ?? "")
      }
    }
  }

  // ── Sections ────────────────────────────────────────────────────

  private var accountSection: some View {
    Section("Account") {
      HStack(spacing: 12) {
        Circle()
          .fill(Theme.tint.opacity(0.15))
          .frame(width: 40, height: 40)
          .overlay {
            Text(initials)
              .font(.subheadline.weight(.semibold))
              .foregroundStyle(Theme.tint)
          }
        VStack(alignment: .leading, spacing: 2) {
          Text(displayName)
            .font(.body.weight(.medium))
          Text(clerk.user?.primaryEmailAddress?.emailAddress ?? "")
            .font(.footnote)
            .foregroundStyle(.secondary)
        }
      }
    }
  }

  private var dataSection: some View {
    Section("Data") {
      NavigationLink(value: Route.connections) {
        Label("Bank connections", systemImage: "building.columns")
      }

      Button {
        Task { await model.syncNow() }
      } label: {
        HStack {
          Label("Sync now", systemImage: "arrow.triangle.2.circlepath")
          Spacer()
          switch model.syncState {
          case .idle:
            EmptyView()
          case .running:
            ProgressView()
          case .done:
            Image(systemName: "checkmark.circle.fill")
              .foregroundStyle(Theme.gain)
          }
        }
      }
      .disabled(model.syncState == .running)
      .foregroundStyle(.primary)
    }
  }

  private var environmentSection: some View {
    Section {
      Picker(
        "Environment",
        selection: Binding(
          get: { model.environment },
          set: { new in Task { await model.setEnvironment(new) } })
      ) {
        Text("Sandbox").tag(TellerEnvironment.sandbox)
        Text("Live").tag(TellerEnvironment.production)
      }
      .pickerStyle(.segmented)
      .disabled(!model.loaded || model.switchingEnvironment)
    } header: {
      Text("Environment")
    } footer: {
      Text(
        model.environment == .sandbox
          ? "Sandbox uses Teller's test banks — safe to explore, no real data."
          : "Live syncs data from your real bank connections.")
    }
  }

  #if DEBUG
    /// Diagnostic, not a data dump: claim NAMES only (values redacted —
    /// unified logs and screenshots persist), plus the one boolean that
    /// matters for native-token auth: whether `azp` is present.
    private var debugSection: some View {
      Section("Debug") {
        Button("Dump token claims") {
          Task {
            guard let jwt = try? await ClerkTokenProvider().token(),
              let claims = TokenClaims.decodePayload(jwt)
            else {
              claimsDump = "no session token"
              return
            }
            let keys = claims.keys.sorted().joined(separator: ", ")
            claimsDump =
              "claims: \(keys)\nazp: \(claims["azp"] == nil ? "absent" : "present")"
          }
        }
        if let claimsDump {
          Text(claimsDump)
            .font(.system(.footnote, design: .monospaced))
            .textSelection(.enabled)
        }
      }
    }
  #endif

  private var signOutSection: some View {
    Section {
      Button("Sign out", role: .destructive) {
        signOutConfirmation = true
      }
      .confirmationDialog("Sign out of Financier?", isPresented: $signOutConfirmation) {
        Button("Sign out", role: .destructive) {
          Task { try? await clerk.auth.signOut() }
        }
      }
    }
  }

  // ── Identity helpers ────────────────────────────────────────────

  private var displayName: String {
    let user = clerk.user
    let name = [user?.firstName, user?.lastName].compactMap(\.self).joined(separator: " ")
    return name.isEmpty ? (user?.primaryEmailAddress?.emailAddress ?? "Account") : name
  }

  private var initials: String {
    let parts = displayName.split(separator: " ")
    let letters = parts.prefix(2).compactMap(\.first)
    return letters.isEmpty ? "•" : String(letters).uppercased()
  }
}
