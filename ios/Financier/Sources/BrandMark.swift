import SwiftUI

/// The Financier "f", as a real vector.
///
/// The brand exists only as raster — `frontend/public/icon-512.png`, the favicon
/// set, and `Assets.xcassets/AppIcon`, no SVG source anywhere — so native code
/// had nothing scalable to draw with and used an SF Symbol pie chart instead.
/// These points were traced off the 512px icon at 4× supersample and simplified
/// to 69 vertices, which matches the source to within a third of a pixel and,
/// unlike a bundled PNG, takes a tint and scales to any size.
///
/// Coordinates are the glyph's own bounding box normalised to 0…1 (y down, as
/// SwiftUI draws). `path(in:)` fits that box into the rect it's handed without
/// distorting it.
struct BrandMark: Shape {
  /// Glyph width ÷ height. Lives next to the points — change one without the
  /// other and the logo stretches.
  static let aspectRatio: CGFloat = 0.5526

  /// Flat x,y pairs, one closed contour.
  private static let vertices: [CGFloat] = [
    0.7050, 0.0000, 1.0000, 0.0007, 1.0000, 0.2244, 0.7472, 0.2251, 0.7126, 0.2287,
    0.6896, 0.2336, 0.6538, 0.2477, 0.6270, 0.2653, 0.6118, 0.2844, 0.6066, 0.2957,
    0.6053, 0.4192, 0.6104, 0.4220, 0.9987, 0.4220, 1.0000, 0.5039, 0.9949, 0.5215,
    0.9834, 0.5427, 0.9694, 0.5589, 0.9477, 0.5773, 0.9081, 0.6006, 0.8659, 0.6168,
    0.8161, 0.6281, 0.7892, 0.6316, 0.7599, 0.6330, 0.3856, 0.6330, 0.3818, 0.6351,
    0.3806, 0.9986, 0.3601, 1.0000, 0.0013, 0.9993, 0.0000, 0.5822, 0.0116, 0.5519,
    0.0204, 0.5392, 0.0422, 0.5173, 0.0715, 0.4975, 0.1086, 0.4799, 0.1431, 0.4686,
    0.1813, 0.4601, 0.2311, 0.4545, 0.4368, 0.4545, 0.4611, 0.4580, 0.4803, 0.4637,
    0.4955, 0.4714, 0.5096, 0.4841, 0.5159, 0.4996, 0.5159, 0.5512, 0.5197, 0.5533,
    0.5364, 0.5526, 0.5632, 0.5448, 0.5823, 0.5314, 0.5874, 0.5229, 0.5874, 0.4672,
    0.5823, 0.4566, 0.5671, 0.4418, 0.5530, 0.4340, 0.5300, 0.4255, 0.5159, 0.4227,
    0.4942, 0.4213, 0.2210, 0.4213, 0.2172, 0.4192, 0.2172, 0.2992, 0.2197, 0.2639,
    0.2363, 0.2096, 0.2568, 0.1743, 0.2823, 0.1433, 0.3219, 0.1087, 0.3742, 0.0762,
    0.4227, 0.0543, 0.4904, 0.0318, 0.5505, 0.0176, 0.6245, 0.0064,
  ]

  func path(in rect: CGRect) -> Path {
    let height = min(rect.width / Self.aspectRatio, rect.height)
    let width = height * Self.aspectRatio
    let originX = rect.midX - width / 2
    let originY = rect.midY - height / 2

    var path = Path()
    for index in stride(from: 0, to: Self.vertices.count, by: 2) {
      let point = CGPoint(
        x: originX + Self.vertices[index] * width,
        y: originY + Self.vertices[index + 1] * height)
      if index == 0 {
        path.move(to: point)
      } else {
        path.addLine(to: point)
      }
    }
    path.closeSubpath()
    return path
  }
}

#Preview {
  VStack(spacing: 32) {
    BrandMark().fill(Theme.primary).frame(height: 40)
    BrandMark().fill(Theme.primary).frame(height: 160)
  }
  .padding(48)
  .background(Theme.background)
}
