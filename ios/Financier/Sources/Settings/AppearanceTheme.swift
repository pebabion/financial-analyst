import SwiftUI

/// Light/Dark/System, persisted per device — parity with the web's
/// Appearance page (ThemeContext). `nil` colorScheme means follow the system.
enum AppearanceTheme: String, CaseIterable, Identifiable {
  case system
  case light
  case dark

  static let storageKey = "appearanceTheme"

  var id: String { rawValue }

  var colorScheme: ColorScheme? {
    switch self {
    case .system: return nil
    case .light: return .light
    case .dark: return .dark
    }
  }

  var label: String {
    switch self {
    case .system: return "System"
    case .light: return "Light"
    case .dark: return "Dark"
    }
  }

  var description: String {
    switch self {
    case .system: return "Follow your device's appearance setting."
    case .light: return "Bright surfaces, regardless of your device setting."
    case .dark: return "Dimmed surfaces, regardless of your device setting."
    }
  }

  var systemImage: String {
    switch self {
    case .system: return "circle.lefthalf.filled"
    case .light: return "sun.max"
    case .dark: return "moon"
    }
  }
}
