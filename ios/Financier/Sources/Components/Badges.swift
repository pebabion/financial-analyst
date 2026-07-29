import FinancierKit
import SwiftUI

/// The web's persistent Demo/Live indicator (`EnvironmentBadge`): "Live" on
/// the primary fill, "Demo" on the muted fill. Shown in the Chat and
/// Accounts toolbars the way the web pins it to the rail and Settings header.
struct EnvironmentBadge: View {
  @Environment(SessionStore.self) private var session

  var body: some View {
    let isLive = session.environment != .sandbox
    Text(isLive ? "Live" : "Demo")
      .font(.caption.weight(.medium))
      .foregroundStyle(isLive ? Theme.primaryForeground : Color.primary)
      .padding(.horizontal, 8)
      .padding(.vertical, 3)
      .background(isLive ? Theme.primary : Theme.muted, in: Capsule())
      .overlay(Capsule().strokeBorder(Theme.border, lineWidth: isLive ? 0 : 1))
      .redacted(reason: session.loaded ? [] : .placeholder)
      .accessibilityLabel("\(isLive ? "Live" : "Demo") environment")
  }
}

/// Institution avatar, port of the web's `InstitutionLogo`: a bundled logo
/// looked up by name slug, else a monogram with stop-word-aware initials.
struct InstitutionLogoView: View {
  let name: String
  var size: CGFloat = 36

  private static let bundledSlugs: Set<String> = ["chase", "american-express", "example-bank"]

  var body: some View {
    let slug = InstitutionAvatar.slug(name)
    let shape = RoundedRectangle(cornerRadius: size * 0.22, style: .continuous)
    shape
      .fill(Theme.card)
      .overlay(shape.strokeBorder(Theme.border, lineWidth: 1))
      .frame(width: size, height: size)
      .overlay {
        if Self.bundledSlugs.contains(slug) {
          Image("bank-\(slug)")
            .renderingMode(.template)
            .resizable()
            .scaledToFit()
            .foregroundStyle(Color.primary)
            .padding(size * 0.18)
        } else {
          Text(monogram)
            .font(.system(size: size * 0.36, weight: .semibold))
            .foregroundStyle(Color.primary)
        }
      }
      .accessibilityHidden(true)
  }

  private var monogram: String {
    let initials = InstitutionAvatar.initials(name)
    return initials.isEmpty ? "•" : initials
  }
}

/// Transaction status pill, port of the web's `StatusBadge` map.
struct StatusBadge: View {
  let status: String

  private var label: String {
    switch status.lowercased() {
    case "success": return "Success"
    case "posted": return "Posted"
    case "failed": return "Failed"
    case "queued": return "Queued"
    case "pending": return "Pending"
    default: return status.prefix(1).uppercased() + status.dropFirst()
    }
  }

  private var style: (text: Color, fill: Color, stroke: Color) {
    switch status.lowercased() {
    case "success", "posted":
      return (Theme.positive, Theme.positive.opacity(0.12), .clear)
    case "failed":
      return (Theme.destructive, Theme.destructive.opacity(0.12), .clear)
    case "queued":
      return (.primary, Theme.muted, .clear)
    default:  // pending & unknown → outline
      return (.primary, .clear, Theme.border)
    }
  }

  var body: some View {
    Text(label)
      .font(.caption2.weight(.medium))
      .foregroundStyle(style.text)
      .padding(.horizontal, 7)
      .padding(.vertical, 2)
      .background(style.fill, in: Capsule())
      .overlay(Capsule().strokeBorder(style.stroke, lineWidth: 1))
  }
}
