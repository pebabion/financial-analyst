import SwiftUI
import UIKit

/// Financier's design tokens, ported from the web design system
/// (`frontend/src/styles/tokens.css`, light `:root` / dark `.dark`).
/// The brand is neutral grayscale with a near-black primary; the only
/// saturated colors are the finance semantics (green/red/amber) and the
/// blue chart ramp. Change values here to match the web's tokens layer.
enum Theme {
  // ── Core neutrals ───────────────────────────────────────────────
  static let background = dynamic(light: 0xFFFFFF, dark: 0x0A0A0A)
  static let card = dynamic(light: 0xFFFFFF, dark: 0x171717)
  static let muted = dynamic(light: 0xF5F5F5, dark: 0x262626)
  static let mutedForeground = dynamic(light: 0x737373, dark: 0xA1A1A1)
  static let border = Color(
    uiColor: UIColor { traits in
      traits.userInterfaceStyle == .dark
        ? UIColor(white: 1, alpha: 0.10)
        : UIColor(rgb: 0xE5E5E5)
    })

  // ── Primary (interactive accent — near-black / near-white) ──────
  static let primary = dynamic(light: 0x171717, dark: 0xE5E5E5)
  static let primaryForeground = dynamic(light: 0xFAFAFA, dark: 0x171717)

  /// App-wide tint = the web's `--primary`.
  static let tint = primary

  // ── Finance semantics ───────────────────────────────────────────
  static let positive = dynamic(light: 0x03A14A, dark: 0x4AC06C)
  static let negative = dynamic(light: 0xDB2B33, dark: 0xFF645F)
  static let warning = dynamic(light: 0xDFA11A, dark: 0xDFA11A)
  static let warningForeground = dynamic(light: 0x171717, dark: 0x171717)
  static let destructive = dynamic(light: 0xE7000B, dark: 0xFF6467)

  // ── Chart ramp (same in both modes) ─────────────────────────────
  static let chart: [Color] = [
    Color(uiColor: UIColor(rgb: 0x8EC5FF)),
    Color(uiColor: UIColor(rgb: 0x2B7FFF)),
    Color(uiColor: UIColor(rgb: 0x155DFC)),
    Color(uiColor: UIColor(rgb: 0x1447E6)),
    Color(uiColor: UIColor(rgb: 0x193CB8)),
  ]

  // ── Chat surfaces (web: user bubble = bg-primary) ───────────────
  static let userBubble = primary
  static let userBubbleText = primaryForeground

  // ── Radii (web: --radius 10px, cards rounded-xl 14, bubbles 18) ─
  enum Radius {
    static let control: CGFloat = 10
    static let card: CGFloat = 14
    static let bubble: CGFloat = 18
  }

  private static func dynamic(light: UInt32, dark: UInt32) -> Color {
    Color(
      uiColor: UIColor { traits in
        UIColor(rgb: traits.userInterfaceStyle == .dark ? dark : light)
      })
  }
}

extension UIColor {
  fileprivate convenience init(rgb: UInt32) {
    self.init(
      red: CGFloat((rgb >> 16) & 0xFF) / 255,
      green: CGFloat((rgb >> 8) & 0xFF) / 255,
      blue: CGFloat(rgb & 0xFF) / 255,
      alpha: 1)
  }
}
