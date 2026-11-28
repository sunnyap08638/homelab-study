import Foundation

public enum ServerPolicy {
    public static let defaultAddress = "https://homeserver.tail7acae5.ts.net"
    public static func validated(_ address: String) throws -> URL {
        guard let parts = URLComponents(string: address.trimmingCharacters(in: .whitespacesAndNewlines)),
              parts.scheme == "https", let host = parts.host?.lowercased(),
              host.hasSuffix(".ts.net"), host.split(separator: ".").count == 4,
              parts.user == nil, parts.password == nil, parts.port == nil,
              parts.query == nil, parts.fragment == nil, parts.path.isEmpty || parts.path == "/",
              let url = URL(string: "https://" + host) else { throw PolicyError.privateHTTPSRequired }
        return url
    }
    public enum PolicyError: LocalizedError {
        case privateHTTPSRequired
        public var errorDescription: String? { "Use your private Tailscale HTTPS address, without a port or path." }
    }
    public static func sourceLink(_ value: String?) -> URL? {
        guard let value, let parts = URLComponents(string: value), parts.scheme == "https", parts.host != nil,
              parts.user == nil, parts.password == nil else { return nil }
        return parts.url
    }
}
