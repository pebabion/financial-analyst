import SwiftUI
import UIKit

/// Financier's design tokens, ported from the web design system
/// (`frontend/src/styles/primitives.css` + `tokens.css`). One accent: the
/// deep-green "pine" brand (hue 158) wired through `--primary`, spent on
/// interaction. Gains/losses colour numerals only (green hue 145 — hotter
/// than the brand on purpose). The chart ramp is a validated categorical
/// set assigned in slot order, never cycled. Change values here to match
/// the web's tokens layer.
enum Theme {
  // ── Core neutrals ───────────────────────────────────────────────
  static let background = dynamic(light: 0xFFFFFF, dark: 0x0A0A0A)
  static let card = dynamic(light: 0xFFFFFF, dark: 0x171717)
  static let popover = dynamic(light: 0xFFFFFF, dark: 0x1C1C1C)
  static let muted = dynamic(light: 0xF5F5F5, dark: 0x262626)
  static let mutedForeground = dynamic(light: 0x686868, dark: 0xA3A3A3)
  static let border = Color(
    uiColor: UIColor { traits in
      traits.userInterfaceStyle == .dark
        ? UIColor(white: 1, alpha: 0.12)
        : UIColor(rgb: 0xE5E5E5)
    })

  // ── Brand (the one accent: pine, --brand-700 light / --brand-500 dark) ──
  static let primary = dynamic(light: 0x1A5C3C, dark: 0x46966B)
  static let primaryForeground = dynamic(light: 0xFAFDFB, dark: 0x041A0E)
  /// Brand-tinted wash for selected rows (--brand-subtle).
  static let brandSubtle = dynamic(light: 0xECF9F1, dark: 0x152F21)
  static let brandSubtleForeground = dynamic(light: 0x11422A, dark: 0xB6E5C8)

  /// App-wide tint = the web's `--primary`.
  static let tint = primary

  // ── Finance semantics (hue 145 — never share a surface with brand) ──
  static let positive = dynamic(light: 0x31983D, dark: 0x5BC663)
  static let negative = dynamic(light: 0xDB2B33, dark: 0xFF645F)
  static let warning = dynamic(light: 0xDFA11A, dark: 0xDFA11A)
  static let warningForeground = dynamic(light: 0x171717, dark: 0x171717)
  static let destructive = dynamic(light: 0xE7000B, dark: 0xFF6467)

  // ── Chart ramp (validated categorical set; slot order, never cycled) ──
  static let chart: [Color] = [
    dynamic(light: 0x008852, dark: 0x3FA773),  // 1 green (brand family)
    dynamic(light: 0x1A68BF, dark: 0x418BE6),  // 2 blue
    dynamic(light: 0xBF7900, dark: 0xC98000),  // 3 gold
    dynamic(light: 0x7B40B1, dark: 0x9E63D7),  // 4 violet
    dynamic(light: 0x008D9C, dark: 0x00A3B1),  // 5 teal
  ]

  // ── Radii (web: --radius 10px; cards rounded-xl 14, composer 18) ─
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
