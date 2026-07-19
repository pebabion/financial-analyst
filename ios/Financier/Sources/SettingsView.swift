import ClerkKit
import FinancierKit
import SwiftUI

/// M1 settings: who's signed in, a live backend round-trip check
/// (`GET /users/me` through ClerkTokenProvider), and sign-out. The full
/// environment toggle arrives in M5. DEBUG builds add a token-claims dump —
/// the empirical azp check for PR #86.
struct SettingsView: View {
  @Environment(Clerk.self) private var clerk
  @State private var backendCheck: BackendCheckState = .idle
  #if DEBUG
    @State private var claimsDump: String?
  #endif

  private let backend = BackendClient(
    baseURL: AppConfig.backendBaseURL, tokenProvider: ClerkTokenProvider())

  enum BackendCheckState {
    case idle, running
    case success(UserProfile)
    case failure(String)
  }

  var body: some View {
    NavigationStack {
      List {
        Section("Account") {
          LabeledContent(
            "Signed in as",
            value: clerk.user?.primaryEmailAddress?.emailAddress ?? clerk.user?.id ?? "—")
        }

        Section("Backend") {
          switch backendCheck {
          case .idle:
            Button("Check connection") { runBackendCheck() }
          case .running:
            HStack {
              ProgressView()
              Text("Calling /users/me…").foregroundStyle(.secondary)
            }
          case .success(let profile):
            LabeledContent("Connected", value: profile.email)
              .foregroundStyle(.green)
            Button("Check again") { runBackendCheck() }
          case .failure(let message):
            Text(message).foregroundStyle(.red).font(.footnote)
            Button("Retry") { runBackendCheck() }
          }
        }

        #if DEBUG
          Section("Debug") {
            Button("Dump token claims") { dumpClaims() }
            if let claimsDump {
              Text(claimsDump)
                .font(.system(.footnote, design: .monospaced))
                .textSelection(.enabled)
            }
          }
        #endif

        Section {
          Button("Sign out", role: .destructive) {
            Task { try? await clerk.auth.signOut() }
          }
        }
      }
      .navigationTitle("Settings")
    }
  }

  private func runBackendCheck() {
    backendCheck = .running
    Task {
      do {
        backendCheck = .success(try await backend.me())
      } catch {
        backendCheck = .failure(String(describing: error))
      }
    }
  }

  #if DEBUG
    /// Diagnostic, not a data dump: claim NAMES only (values redacted —
    /// unified logs and screenshots persist), plus the one boolean that
    /// matters for native-token auth: whether `azp` is present.
    private func dumpClaims() {
      Task {
        guard let jwt = try? await ClerkTokenProvider().token(),
          let claims = TokenClaims.decodePayload(jwt)
        else {
          claimsDump = "no session token"
          return
        }
        let keys = claims.keys.sorted().joined(separator: ", ")
        claimsDump = "claims: \(keys)\nazp: \(claims["azp"] == nil ? "absent" : "present")"
      }
    }
  #endif
}
