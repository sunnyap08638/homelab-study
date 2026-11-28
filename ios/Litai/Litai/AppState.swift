import Foundation
import SwiftUI
import Security
import UserNotifications
import LitaiCore
import AuthenticationServices
import UIKit

struct Credentials: Codable { let address: String, username: String, password: String }
enum CredentialStore {
    private static let service = "com.mountolympus.Litai.login"
    static func save(_ credentials: Credentials) throws {
        let data = try JSONEncoder().encode(credentials)
        let query: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service, kSecAttrAccount as String: "dashboard"]
        SecItemDelete(query as CFDictionary)
        var item = query
        item[kSecValueData as String] = data
        item[kSecAttrAccessible as String] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
        guard SecItemAdd(item as CFDictionary, nil) == errSecSuccess else { throw AppFailure("iPhone Keychain could not save this login.") }
    }
    static func load() -> Credentials? {
        let query: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service, kSecAttrAccount as String: "dashboard", kSecReturnData as String: true, kSecMatchLimit as String: kSecMatchLimitOne]
        var value: CFTypeRef?
        guard SecItemCopyMatching(query as CFDictionary, &value) == errSecSuccess, let data = value as? Data else { return nil }
        return try? JSONDecoder().decode(Credentials.self, from: data)
    }
    static func delete() {
        SecItemDelete([kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service] as CFDictionary)
    }
}
struct AppFailure: LocalizedError { let message: String; init(_ message: String) { self.message = message }; var errorDescription: String? { message } }
final class NoRedirects: NSObject, URLSessionTaskDelegate, @unchecked Sendable {
    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) { completionHandler(nil) }
}

@MainActor final class OAuthPresenter: NSObject, ASWebAuthenticationPresentationContextProviding {
    func presentationAnchor(for session: ASWebAuthenticationSession) -> ASPresentationAnchor {
        UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.flatMap(\.windows).first { $0.isKeyWindow } ?? ASPresentationAnchor()
    }
}

@MainActor final class AppState: ObservableObject {
    @Published var snapshot: Snapshot?
    @Published var infrastructure: Infrastructure?
    private var authSession: ASWebAuthenticationSession?
    private let authPresenter = OAuthPresenter()
    @Published var signedIn = false
    @Published var loading = false
    @Published var error: String?
    @Published var cached = false
    @Published var notice: String?
    private var developerPreview = false
    private var credentials: Credentials?
    private let session: URLSession
    private let cacheURL: URL
    var serverURL: URL? { credentials.flatMap { try? ServerPolicy.validated($0.address) } }
    init() {
        let config = URLSessionConfiguration.ephemeral
        config.urlCache = nil
        config.httpShouldSetCookies = false
        config.requestCachePolicy = .reloadIgnoringLocalAndRemoteCacheData
        config.timeoutIntervalForRequest = 20
        session = URLSession(configuration: config, delegate: NoRedirects(), delegateQueue: nil)
        cacheURL = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("Litai/snapshot.json")
        #if DEBUG
        if let file = ProcessInfo.processInfo.environment["LITAI_PREVIEW_FILE"],
           let bytes = try? Data(contentsOf: URL(fileURLWithPath: file)),
           let result = try? JSONDecoder().decode(Snapshot.self, from: bytes) {
            snapshot = result; signedIn = true; cached = true; developerPreview = true
            notice = "Local verification preview · network and credentials disabled."
            return
        }
        #endif
        credentials = CredentialStore.load()
        signedIn = credentials != nil
        if signedIn, let attributes = try? FileManager.default.attributesOfItem(atPath: cacheURL.path), let modified = attributes[.modificationDate] as? Date, Date().timeIntervalSince(modified) < 86400,
           let bytes = try? Data(contentsOf: cacheURL), let decoded = try? JSONDecoder().decode(Snapshot.self, from: bytes) {
            snapshot = decoded; cached = true
        } else { try? FileManager.default.removeItem(at: cacheURL) }
    }
    func connect(address: String, username: String, password: String) async {
        do {
            let url = try ServerPolicy.validated(address)
            guard !username.isEmpty, !username.contains(":"), !password.isEmpty else { throw AppFailure("Enter your Mount Olympus username and password.") }
            credentials = Credentials(address: url.absoluteString, username: username, password: password)
            let bytes = try await request("snapshot")
            let result = try JSONDecoder().decode(Snapshot.self, from: bytes)
            try CredentialStore.save(credentials!)
            snapshot = result; signedIn = true; cached = false; error = nil
            saveCache(bytes)
        } catch { credentials = nil; self.error = friendly(error) }
    }
    private func request(_ endpoint: String, body: Data? = nil) async throws -> Data {
        guard let credentials, let base = try? ServerPolicy.validated(credentials.address), ["snapshot", "refresh", "settings", "connections/prepare", "connections/google-client", "connections/disconnect", "classes/connect", "classes/disconnect", "calendar/settings", "email/open", "email/read-policy", "infrastructure", "commute/settings", "commute/refresh", "connections/tomtom"].contains(endpoint) else { throw AppFailure("Sign in to your private dashboard.") }
        var request = URLRequest(url: base.appendingPathComponent(endpoint == "infrastructure" ? "api/snapshot" : "api/litai/" + endpoint))
        let auth = Data((credentials.username + ":" + credentials.password).utf8).base64EncodedString()
        request.setValue("Basic " + auth, forHTTPHeaderField: "Authorization")
        request.cachePolicy = .reloadIgnoringLocalAndRemoteCacheData
        if let body {
            request.httpMethod = "POST"; request.httpBody = body
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.setValue(base.absoluteString.trimmingCharacters(in: CharacterSet(charactersIn: "/")), forHTTPHeaderField: "Origin")
        }
        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse else { throw AppFailure("Mount Olympus did not respond.") }
        guard (200...299).contains(http.statusCode) else {
            if http.statusCode == 401 { throw AppFailure("Your dashboard login was rejected. Check the username and password.") }
            if http.statusCode == 400 {
                let message = (try? JSONSerialization.jsonObject(with: data)) as? [String: String]
                throw AppFailure(message?["error"] ?? "Check the connection settings and private server address.")
            }
            throw AppFailure("Mount Olympus returned an error (\(http.statusCode)). Cached source times remain visible.")
        }
        guard data.count <= 5_000_000 else { throw AppFailure("Dashboard response is too large.") }
        return data
    }
    func refresh(manual: Bool = false) async {
        guard signedIn, !loading, !developerPreview else { return }
        loading = true; defer { loading = false }
        do {
            if manual { _ = try await request("refresh", body: Data("{}".utf8)) }
            let bytes = try await request("snapshot")
            snapshot = try JSONDecoder().decode(Snapshot.self, from: bytes)
            cached = false; error = nil; saveCache(bytes)
            if let infra = try? await request("infrastructure") { infrastructure = try? JSONDecoder().decode(Infrastructure.self, from: infra) }
        } catch { self.error = friendly(error); cached = snapshot != nil }
    }
    func saveCommute(_ config: CommuteConfig) async {
        do { _ = try await request("commute/settings", body: JSONEncoder().encode(config)); await refresh(); notice = "School commute saved." }
        catch { self.error = friendly(error) }
    }
    func refreshCommute(_ id: String) async {
        do { _ = try await request("commute/refresh", body: JSONEncoder().encode(["route_id":id])); await refresh(); notice = "Traffic check queued within the five-minute cache." }
        catch { self.error = friendly(error) }
    }
    func saveTomTomKey(_ key: String, confirmed: Bool) async {
        do {
            let body = try JSONSerialization.data(withJSONObject: ["key":key, "confirm_free_plan":confirmed])
            _ = try await request("connections/tomtom", body: body); await refresh(); notice = "Traffic key saved on Mount Olympus."
        } catch { self.error = friendly(error) }
    }
    func saveSettings(_ settings: Settings) async {
        do { _ = try await request("settings", body: JSONEncoder().encode(settings)); await refresh(); notice = "Preferences saved." }
        catch { self.error = friendly(error) }
    }
    func connectProvider(_ provider: String, label: String, permissionMode: String = "readonly") async {
        guard !developerPreview else { return }
        do {
            let body = try JSONEncoder().encode(["provider": provider, "label": label, "permission_mode": permissionMode])
            let bytes = try await request("connections/prepare", body: body)
            let response = try JSONDecoder().decode([String: String].self, from: bytes)
            guard let url = response["url"].flatMap(URL.init(string:)), let base = serverURL,
                  url.scheme == "https", url.host == base.host, url.path == "/api/litai/oauth/launch" else { throw AppFailure("Invalid connection handoff.") }
            let session = ASWebAuthenticationSession(url: url, callbackURLScheme: "mountolympus") { [weak self] callback, failure in
                Task { @MainActor in
                    self?.authSession = nil
                    if let callback, callback.host == "oauth-complete", URLComponents(url: callback, resolvingAgainstBaseURL: false)?.queryItems?.first(where: { $0.name == "result" })?.value == "success" {
                        self?.notice = "Account connected. The server will sync shortly."; await self?.refresh()
                    } else { self?.notice = "Connection was not completed. You can try again." }
                }
            }
            session.presentationContextProvider = authPresenter
            authSession = session
            guard session.start() else { authSession = nil; throw AppFailure("Could not open provider consent.") }
        } catch { self.error = friendly(error) }
    }
    func saveGoogleClient(id: String, secret: String) async -> Bool {
        do {
            _ = try await request("connections/google-client", body: JSONEncoder().encode(["client_id": id, "client_secret": secret]))
            await refresh(); notice = "Google setup saved. You can now add your Gmail accounts."; return true
        } catch { self.error = friendly(error); return false }
    }
    func disconnectAccount(_ id: String) async {
        do { _ = try await request("connections/disconnect", body: JSONEncoder().encode(["id": id])); await refresh() }
        catch { self.error = friendly(error) }
    }
    func openEmail(_ item: Item) async throws -> EmailDetail {
        guard !developerPreview, let account = item.account_id, let message = item.id else { throw AppFailure("Refresh to load this message’s account.") }
        let bytes = try await request("email/open", body: JSONEncoder().encode(["account_id": account, "message_id": message]))
        return try JSONDecoder().decode(EmailDetail.self, from: bytes)
    }
    func saveReadPolicy(onOpen: Bool, onSummary: Bool) async {
        do { _ = try await request("email/read-policy", body: JSONEncoder().encode(["on_open": onOpen, "on_summary": onSummary])); await refresh(); notice = "Read-status preferences saved. Each account needs mark-read consent." }
        catch { self.error = friendly(error) }
    }
    func selectCalendars(account: String, ids: [String]) async {
        do {
            let body = try JSONSerialization.data(withJSONObject: ["account_id": account, "calendars": ids])
            _ = try await request("calendar/settings", body: body); await refresh(); notice = "Calendar selection saved. Refresh queued."
        } catch { self.error = friendly(error) }
    }
    func connectCanvas(url: String, token: String) async {
        do { _ = try await request("classes/connect", body: JSONEncoder().encode(["url": url, "token": token])); notice = "Canvas connected. Sync is starting."; await refresh() }
        catch { self.error = friendly(error) }
    }
    func disconnectCanvas() async {
        do { _ = try await request("classes/disconnect", body: Data("{}".utf8)); await refresh() }
        catch { self.error = friendly(error) }
    }
    func signOut() {
        authSession?.cancel(); authSession = nil; infrastructure = nil
        credentials = nil; snapshot = nil; signedIn = false; error = nil
        CredentialStore.delete(); try? FileManager.default.removeItem(at: cacheURL)
    }
    private func saveCache(_ data: Data) {
        do {
            try FileManager.default.createDirectory(at: cacheURL.deletingLastPathComponent(), withIntermediateDirectories: true, attributes: [.protectionKey: FileProtectionType.complete])
            try data.write(to: cacheURL, options: [.atomic, .completeFileProtection])
            var url = cacheURL; var values = URLResourceValues(); values.isExcludedFromBackup = true; try url.setResourceValues(values)
        } catch { notice = "Live data loaded. The protected offline cache could not be saved." }
    }
    private func friendly(_ error: Error) -> String {
        if error is DecodingError { return "The server response is incompatible. Update the Litai backend and try again." }
        if error is URLError { return "Mount Olympus is unreachable. Connect Tailscale and check the server; cached data may be stale." }
        return (error as? LocalizedError)?.errorDescription ?? "Could not refresh Litai."
    }
    func enableMorningReminder() async {
        do {
            let center = UNUserNotificationCenter.current()
            guard try await center.requestAuthorization(options: [.alert, .sound]) else { notice = "Notifications are disabled in iPhone Settings."; return }
            let content = UNMutableNotificationContent()
            content.title = "Mount Olympus · your morning briefing"
            content.body = "Open Litai for today’s calendar, class deadlines, inbox, and holdings briefing."
            content.sound = .default
            var time = DateComponents(); time.hour = 6; time.minute = 0; time.timeZone = TimeZone(identifier: "America/New_York")
            let request = UNNotificationRequest(identifier: "litai-morning", content: content, trigger: UNCalendarNotificationTrigger(dateMatching: time, repeats: true))
            try await center.add(request)
            notice = "A private reminder is set for 6:00 a.m. Eastern. Open Litai to fetch the latest report."
        } catch { notice = "The morning reminder could not be scheduled." }
    }
}
