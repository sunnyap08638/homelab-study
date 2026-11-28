// swift-tools-version: 6.0
import PackageDescription
let package = Package(name: "LitaiCore", platforms: [.macOS(.v13), .iOS(.v17)], products: [.library(name: "LitaiCore", targets: ["LitaiCore"])], targets: [.target(name: "LitaiCore"), .testTarget(name: "LitaiCoreTests", dependencies: ["LitaiCore"])])
