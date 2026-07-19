import SwiftUI
import UIKit

/// Financier brand carried into native iOS. Values come from the web design
/// system (`frontend/src/styles/primitives.css` + the app icon): mint #A0F8AB
/// on ink #08090E, monochrome neutrals, and gain/loss/caution finance hues.
/// Change them here once, matching the web's primitives → semantic layering.
enum Theme {
  // ── Brand primitives ────────────────────────────────────────────
  static let mint = Color(red: 160 / 255, green: 248 / 255, blue: 171 / 255)
  static let ink = Color(red: 8 / 255, green: 9 / 255, blue: 14 / 255)

  /// App-wide tint: brand mint in dark mode; a deeper accessible green
  /// (the web's --green-500 territory) on light surfaces where mint washes out.
  static let tint = Color(
    uiColor: UIColor { traits in
      traits.userInterfaceStyle == .dark
        ? UIColor(red: 160 / 255, green: 248 / 255, blue: 171 / 255, alpha: 1)
        : UIColor(red: 0.09, green: 0.51, blue: 0.29, alpha: 1)
    })

  // ── Finance semantics (── primitives.css) ───────────────────────
  static let gain = Color(
    uiColor: UIColor { traits in
      traits.userInterfaceStyle == .dark
        ? UIColor(red: 0.44, green: 0.80, blue: 0.55, alpha: 1)  // green-400
        : UIColor(red: 0.13, green: 0.60, blue: 0.33, alpha: 1)  // green-500
    })
  static let loss = Color(
    uiColor: UIColor { traits in
      traits.userInterfaceStyle == .dark
        ? UIColor(red: 0.91, green: 0.49, blue: 0.42, alpha: 1)  // red-400
        : UIColor(red: 0.76, green: 0.27, blue: 0.19, alpha: 1)  // red-500
    })

  // ── Chat surfaces ───────────────────────────────────────────────
  /// User bubble fill: mint family in both modes, with ink text — the
  /// icon's own pairing, and it reads as "you" against neutral assistant text.
  static let userBubble = Color(
    uiColor: UIColor { traits in
      traits.userInterfaceStyle == .dark
        ? UIColor(red: 160 / 255, green: 248 / 255, blue: 171 / 255, alpha: 1)
        : UIColor(red: 0.78, green: 0.95, blue: 0.82, alpha: 1)
    })
  static let userBubbleText = Color(
    uiColor: UIColor { _ in
      UIColor(red: 8 / 255, green: 9 / 255, blue: 14 / 255, alpha: 1)
    })
}
