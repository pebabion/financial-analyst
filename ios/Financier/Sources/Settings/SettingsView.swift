import ClerkKit
import FinancierKit
import SwiftUI

/// Settings, at parity with the web app's settings surface: account card with
/// plan badge, bank connections, appearance, and sign out. Plan lives in the
/// shared SessionStore.
struct SettingsView: View {
  @Environment(Clerk.self) private var clerk
  @Environment(SessionStore.self) private var session
  @AppStorage(AppearanceTheme.storageKey) private var appearanceRaw = AppearanceTheme.system
    .rawValue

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

  var body: some View {
    NavigationStack(path: $path) {
      List {
        accountSection
        dataSection
        appearanceSection
        #if DEBUG
          debugSection
        #endif
        signOutSection
      }
      .navigationTitle("Settings")
      .navigationDestination(for: Route.self) { route in
        switch route {
        case .connections:
          ConnectionsView(backend: session.backend)
        }
      }
      .redacted(reason: session.loaded ? [] : .placeholder)
      .task {
        if !session.loaded { await session.load() }
      }
    }
  }

  // ── Account ─────────────────────────────────────────────────────

  private var accountSection: some View {
    Section {
      HStack(spacing: 12) {
        Circle()
          .fill(Theme.tint.opacity(0.15))
          .frame(width: 44, height: 44)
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
        Spacer()
        PlanBadge(hasPro: session.hasPro)
      }
    } footer: {
      if !session.hasPro {
        Text("Upgrade to Pro to connect your bank accounts.")
      }
    }
  }

  // ── Data ────────────────────────────────────────────────────────

  private var dataSection: some View {
    Section {
      NavigationLink(value: Route.connections) {
        Label("Bank connections", systemImage: "building.columns")
      }
    } header: {
      Text("Data")
    } footer: {
      Text("Balances and transactions refresh automatically on a schedule.")
    }
  }

  // ── Appearance ──────────────────────────────────────────────────

  private var appearanceSection: some View {
    Section {
      ForEach(AppearanceTheme.allCases) { theme in
        Button {
          appearanceRaw = theme.rawValue
        } label: {
          HStack(spacing: 12) {
            Image(systemName: theme.systemImage)
              .frame(width: 24)
              .foregroundStyle(appearanceRaw == theme.rawValue ? Theme.tint : Color.secondary)
            VStack(alignment: .leading, spacing: 2) {
              Text(theme.label)
                .foregroundStyle(.primary)
              Text(theme.description)
                .font(.footnote)
                .foregroundStyle(.secondary)
            }
            Spacer()
            if appearanceRaw == theme.rawValue {
              Image(systemName: "checkmark")
                .font(.body.weight(.semibold))
                .foregroundStyle(Theme.tint)
            }
          }
        }
      }
    } header: {
      Text("Appearance")
    } footer: {
      Text("Choose how Financier looks to you.")
    }
  }

  // ── Debug / sign out ────────────────────────────────────────────

  #if DEBUG
    /// Diagnostic, not a data dump: claim NAMES only (values redacted —
    /// unified logs and screenshots persist), plus whether `azp` is present.
    private var debugSection: some View {
      Section("Debug") {
        Button("Dump token claims") {
          Task {
            guard let jwt = try? await ClerkTokenProvider().token(),
              let claims = SessionClaims.decodePayload(jwt)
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

// ── Components ────────────────────────────────────────────────────

/// Plan pill, using the web's badge colors: Pro on the amber warning fill,
/// Free on the muted secondary fill.
struct PlanBadge: View {
  let hasPro: Bool

  var body: some View {
    Text(hasPro ? "PRO" : "FREE")
      .font(.caption2.weight(.bold))
      .foregroundStyle(hasPro ? Theme.warningForeground : Color.secondary)
      .padding(.horizontal, 8)
      .padding(.vertical, 4)
      .background(hasPro ? AnyShapeStyle(Theme.warning) : AnyShapeStyle(.quaternary), in: Capsule())
      .accessibilityLabel(hasPro ? "Pro plan" : "Free plan")
  }
}

