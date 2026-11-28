import SwiftUI
@main struct LitaiApp: App {
    @StateObject private var app = AppState()
    @Environment(\.scenePhase) private var scenePhase
    var body: some Scene {
        WindowGroup {
            Group { if app.signedIn { DashboardView() } else { LoginView() } }
                .environmentObject(app)
                .tint(Color(red: 0.64, green: 0.69, blue: 0.99))
                .preferredColorScheme(.dark)
                .privacySensitive()
                .blur(radius: scenePhase == .active ? 0 : 18)
                .task(id: scenePhase) {
                    guard scenePhase == .active else { return }
                    while !Task.isCancelled {
                        await app.refresh()
                        do { try await Task.sleep(for: .seconds(30)) } catch { break }
                    }
                }
        }
    }
}
