import ClerkKit
import FinancierKit
import SwiftUI

/// Settings, at parity with the web app's settings surface (Environment,
/// Connections, Subscription/plan visibility, Appearance): account card,
/// Demo/Live selection cards (Live locked without Pro — no purchase flow or
/// link-out, per App Store rules), bank connections, sync, appearance, and
/// sign out. Environment + plan live in the shared SessionStore.
struct SettingsView: View {
  @Environment(Clerk.self) private var clerk
  @Environment(SessionStore.self) private var session
  @AppStorage(AppearanceTheme.storageKey) private var appearanceRaw = AppearanceTheme.system
    .rawValue

  @State private var syncState: SyncState = .idle
  @State private var proAlert = false
  @State private var errorMessage: String?
  @State private var signOutConfirmation = false
  #if DEBUG
    @State private var claimsDump: String?
  #endif

  private enum SyncState: Equatable {
    case idle, running, done
  }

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
        environmentSection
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
      .alert("Live requires a Pro subscription", isPresented: $proAlert) {
        Button("OK", role: .cancel) {}
      } message: {
        Text("Your current plan includes the Demo environment.")
      }
      .alert(
        "Something went wrong",
        isPresented: Binding(
          get: { errorMessage != nil },
          set: { if !$0 { errorMessage = nil } })
      ) {
        Button("OK", role: .cancel) {}
      } message: {
        Text(errorMessage ?? "")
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
        Text("The free plan includes the Demo environment.")
      }
    }
  }

  // ── Environment ─────────────────────────────────────────────────

  private var environmentSection: some View {
    Section {
      EnvironmentCard(
        title: "Demo",
        description: "Explore the platform with simulated bank data. No real accounts needed.",
        systemImage: "testtube.2",
        isSelected: session.environment == .sandbox,
        isLocked: false
      ) {
        Task { await select(.sandbox) }
      }

      EnvironmentCard(
        title: "Live",
        description: "Connect your real bank accounts and view actual financial data.",
        systemImage: "checkmark.shield",
        isSelected: session.environment == .production,
        isLocked: !session.hasPro
      ) {
        if session.hasPro {
          Task { await select(.production) }
        } else {
          proAlert = true
        }
      }
    } header: {
      Text("Environment")
    } footer: {
      Text("Choose which data this workspace uses.")
    }
  }

  private func select(_ environment: TellerEnvironment) async {
    switch await session.setEnvironment(environment) {
    case .changed:
      break
    case .requiresPro:
      proAlert = true
    case .failed:
      errorMessage = "Couldn't switch environments."
    }
  }

  // ── Data ────────────────────────────────────────────────────────

  private var dataSection: some View {
    Section("Data") {
      NavigationLink(value: Route.connections) {
        Label("Bank connections", systemImage: "building.columns")
      }

      Button {
        Task { await syncNow() }
      } label: {
        HStack {
          Label("Sync now", systemImage: "arrow.triangle.2.circlepath")
          Spacer()
          switch syncState {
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
      .disabled(syncState == .running)
      .foregroundStyle(.primary)
    }
  }

  private func syncNow() async {
    syncState = .running
    do {
      try await session.backend.triggerSync()
      syncState = .done
      try? await Task.sleep(for: .seconds(3))
      if syncState == .done { syncState = .idle }
    } catch {
      syncState = .idle
      errorMessage = "Couldn't start a sync."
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

struct PlanBadge: View {
  let hasPro: Bool

  var body: some View {
    Text(hasPro ? "PRO" : "FREE")
      .font(.caption2.weight(.bold))
      .foregroundStyle(hasPro ? Theme.userBubbleText : Color.secondary)
      .padding(.horizontal, 8)
      .padding(.vertical, 4)
      .background(hasPro ? AnyShapeStyle(Theme.mint) : AnyShapeStyle(.quaternary), in: Capsule())
      .accessibilityLabel(hasPro ? "Pro plan" : "Free plan")
  }
}

/// The web app's environment selection card, translated to native: icon,
/// title + description, trailing checkmark when active, PRO badge when locked.
struct EnvironmentCard: View {
  let title: String
  let description: String
  let systemImage: String
  let isSelected: Bool
  let isLocked: Bool
  let action: () -> Void

  var body: some View {
    Button(action: action) {
      HStack(alignment: .top, spacing: 12) {
        Image(systemName: systemImage)
          .font(.body)
          .frame(width: 24)
          .foregroundStyle(isSelected ? Theme.tint : Color.secondary)
          .padding(.top, 2)
        VStack(alignment: .leading, spacing: 2) {
          HStack(spacing: 8) {
            Text(title)
              .font(.body.weight(.medium))
              .foregroundStyle(isLocked ? .secondary : .primary)
            if isLocked {
              Text("PRO")
                .font(.caption2.weight(.bold))
                .foregroundStyle(.secondary)
                .padding(.horizontal, 6)
                .padding(.vertical, 2)
                .background(.quaternary, in: Capsule())
            }
          }
          Text(description)
            .font(.footnote)
            .foregroundStyle(.secondary)
            .fixedSize(horizontal: false, vertical: true)
        }
        Spacer()
        if isSelected {
          Image(systemName: "checkmark.circle.fill")
            .foregroundStyle(Theme.tint)
            .padding(.top, 2)
        }
      }
      .contentShape(Rectangle())
    }
    .buttonStyle(.plain)
    .accessibilityAddTraits(isSelected ? .isSelected : [])
  }
}
