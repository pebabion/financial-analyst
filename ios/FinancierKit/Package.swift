// swift-tools-version: 6.0
import PackageDescription

let package = Package(
  name: "FinancierKit",
  platforms: [.iOS(.v17), .macOS(.v14)],
  products: [
    .library(name: "FinancierKit", targets: ["FinancierKit"])
  ],
  targets: [
    .target(name: "FinancierKit"),
    .testTarget(
      name: "FinancierKitTests",
      dependencies: ["FinancierKit"],
      resources: [.copy("Fixtures")]
    ),
  ]
)
