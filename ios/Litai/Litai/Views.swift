import SwiftUI
import LitaiCore

private let accent = Color(red: 0.66, green: 0.70, blue: 0.99)
private func timeLabel(_ timestamp: Double?) -> String { timestamp.map { Date(timeIntervalSince1970: $0).formatted(date: .abbreviated, time: .shortened) } ?? "Never updated" }
private func numeric(_ number: Double?) -> String { number.map { $0.formatted(.number.precision(.fractionLength(0...4))) } ?? "Unavailable" }
struct StatusLine: View {
    let state: String, updated: Double?, message: String?
    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            HStack { Text(state.uppercased()).font(.caption2.bold()).foregroundStyle(state == "ready" ? accent : .orange); Spacer(); Text(timeLabel(updated)).font(.caption2).foregroundStyle(.secondary) }
            if let message { Text(message).font(.caption).foregroundStyle(.secondary) }
        }
    }
}
struct OriginalLink: View {
    let title: String, value: String?
    var body: some View { if let url = ServerPolicy.sourceLink(value) { Link(destination: url) { Label(title, systemImage: "arrow.up.right").font(.subheadline) } } }
}
struct LoginView: View {
    @EnvironmentObject var app: AppState
    @State private var address = ServerPolicy.defaultAddress
    @State private var username = ""
    @State private var password = ""
    @State private var connecting = false
    var body: some View {
        NavigationStack {
            Form {
                Section {
                    VStack(alignment: .leading, spacing: 14) {
                        Text("Λ").font(.custom("Georgia", size: 65)).foregroundStyle(accent)
                        Text("Mount Olympus").font(.custom("Georgia", size: 38))
                        Text("A moment of clarity.").font(.title3)
                        Text("Your server, Litai briefings, and classes in one private app.").foregroundStyle(.secondary)
                    }.padding(.vertical, 20)
                }
                Section("Mount Olympus login") {
                    TextField("Private Tailscale HTTPS address", text: $address).textInputAutocapitalization(.never).autocorrectionDisabled().keyboardType(.URL)
                    TextField("Dashboard username", text: $username).textInputAutocapitalization(.never).autocorrectionDisabled().textContentType(.username)
                    SecureField("Dashboard password", text: $password).textContentType(.password)
                    Button(connecting ? "Connecting…" : "Connect privately") {
                        connecting = true
                        Task { await app.connect(address: address, username: username, password: password); password = ""; connecting = false }
                    }.disabled(connecting || username.isEmpty || password.isEmpty)
                }
                Section {
                    Text("Connect Tailscale on your iPhone first. Your dashboard login is kept in this iPhone’s Keychain. Robinhood and email tokens remain on the server.").font(.footnote).foregroundStyle(.secondary)
                    if let error = app.error { Text(error).foregroundStyle(.orange) }
                }
            }.navigationTitle("Welcome")
        }
    }
}
struct DashboardView: View {
    @EnvironmentObject var app: AppState
    var body: some View {
        TabView {
            NavigationStack { OlympusHomeView() }.tabItem { Label("Home", systemImage: "building.columns") }
            NavigationStack { ServerView() }.tabItem { Label("Server", systemImage: "server.rack") }
            NavigationStack { LitaiHubView() }.tabItem { Label("Litai", systemImage: "sun.max") }
            NavigationStack { ClassesView() }.tabItem { Label("Classes", systemImage: "graduationcap") }
            NavigationStack { PreferencesView() }.tabItem { Label("Settings", systemImage: "gearshape") }
        }
    }
}
struct ConnectionBanner: View {
    @EnvironmentObject var app: AppState
    var body: some View {
        if let notice = app.notice { Text(notice).font(.footnote).foregroundStyle(.secondary) }
        if let error = app.error { Text(error).font(.footnote).foregroundStyle(.orange) }
        if app.cached { Label("Offline cache · check source times", systemImage: "clock.badge.exclamationmark").font(.footnote).foregroundStyle(.orange) }
        if let issue = app.snapshot?.worker_error { Text(issue).font(.footnote).foregroundStyle(.orange) }
    }
}
struct TodayView: View {
    @EnvironmentObject var app: AppState
    var body: some View {
        List {
            Section {
                VStack(alignment: .leading, spacing: 12) {
                    Text("LITAI · MOUNT OLYMPUS").font(.caption2).tracking(2).foregroundStyle(accent)
                    Text("Your day, in\nperspective.").font(.custom("Georgia", size: 36))
                    Text(Date.now.formatted(.dateTime.weekday(.wide).month(.wide).day())).foregroundStyle(.secondary)
                }.padding(.vertical, 16)
                ConnectionBanner()
            }
            if let snapshot = app.snapshot {
                if let briefing = snapshot.briefing {
                    Section { Text(briefing.message); Text("\(briefing.day) · \(briefing.summary_kind)").font(.caption).foregroundStyle(.secondary) }
                    ForEach(briefing.sections) { section in
                        Section(section.title) {
                            StatusLine(state: section.state, updated: section.updated, message: section.error)
                            Text(section.text).font(.subheadline)
                            ForEach(Array(section.items.enumerated()), id: \.offset) { _, item in
                                VStack(alignment: .leading, spacing: 5) {
                                    if let url = ServerPolicy.sourceLink(item.url) { Link(item.title, destination: url).font(.headline) }
                                    else { Text(item.title).font(.headline) }
                                    if !item.detail.isEmpty { Text(item.detail).font(.caption).foregroundStyle(.secondary) }
                                }.padding(.vertical, 3)
                            }
                            switch section.id {
                            case "agenda": NavigationLink("Open calendar") { CalendarView() }
                            case "classes": NavigationLink("Open classes & assignments") { ClassesView() }
                            case "email": NavigationLink("Open inbox") { InboxView() }
                            case "holdings": NavigationLink("Open holdings & sources") { HoldingsView() }
                            case "stocks": NavigationLink("Open market watch") { MarketView() }
                            case "news": NavigationLink("Open news") { NewsView() }
                            case "traffic": NavigationLink("Traffic & commute settings") { TrafficView() }
                            default: EmptyView()
                            }
                        }
                    }
                } else {
                    AgendaSection()
                    Section { Text("Update the private backend for your compact morning briefing.") }
                }
            } else { ProgressView("Opening your briefing…") }
        }.navigationTitle("Today").navigationBarTitleDisplayMode(.inline).refreshable { await app.refresh(manual: true) }
            .toolbar { if app.loading { ProgressView() } }
    }
}
struct MarketRow: View {
    let item: Item
    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack { Text(item.symbol ?? "Quote").font(.headline); Spacer(); Text(numeric(item.price)).monospacedDigit() }
            if let change = item.percent_change { Text(change.formatted(.number.precision(.fractionLength(2))) + "% vs " + (item.change_basis ?? "previous close")).font(.caption).foregroundStyle(change < 0 ? .orange : accent) }
            Text("\(item.market_status ?? "Session unverified") · as of \(item.published?.display ?? "unknown")").font(.caption2).foregroundStyle(.secondary)
            if let error = item.error { Text(error).font(.caption).foregroundStyle(.orange) }
        }.padding(.vertical, 5)
    }
}
struct MarketView: View {
    @EnvironmentObject var app: AppState
    var body: some View {
        List {
            ConnectionBanner()
            if let snapshot = app.snapshot {
                ForEach(Array(snapshot.sections.stocks.enumerated()), id: \.offset) { _, source in
                    Section(source.name ?? "Market watch") {
                        StatusLine(state: source.state, updated: source.updated, message: source.error)
                        ForEach(Array(source.items.enumerated()), id: \.offset) { _, item in MarketRow(item: item) }
                    }
                }
            }
        }.navigationTitle("Market watch").refreshable { await app.refresh(manual: true) }
    }
}
struct HoldingsView: View {
    @EnvironmentObject var app: AppState
    var body: some View {
        List {
            ConnectionBanner()
            if let h = app.snapshot?.holdings {
                Section("Active positions · \(h.positions.items.count)") {
                    StatusLine(state: h.positions.state, updated: h.positions.updated, message: h.positions.error)
                    if h.selection_required { Text("Select accounts in Litai’s server settings.").foregroundStyle(.secondary) }
                    ForEach(Array(h.positions.items.enumerated()), id: \.offset) { _, item in
                        VStack(alignment: .leading, spacing: 5) {
                            HStack { Text(item.symbol ?? "Holding").font(.headline); Spacer(); Text(item.quantity?.formatted(.number.precision(.fractionLength(0...8))) ?? "Unavailable").monospacedDigit() }
                            Text("\(item.account ?? "Account") · \(item.asset_type ?? "Asset") · \(item.position_type ?? "")").font(.caption).foregroundStyle(.secondary)
                            if let cost = item.average_cost, cost > 0 { Text("Average cost $\(numeric(cost))").font(.caption) }
                            if let quote = item.quote { Text("\(item.asset_type == "option" ? "Underlying" : "Quote"): \(numeric(quote.price)) · as of \(quote.published?.display ?? "unknown")").font(.caption).foregroundStyle(.secondary) }
                            if let expiry = item.expiration { Text("Expires \(expiry) · contract …\(item.contract_suffix ?? "")").font(.caption).foregroundStyle(.orange) }
                            if let pending = item.pending, !pending.isEmpty { Text("Pending option events: " + pending.keys.sorted().joined(separator: ", ")).font(.caption).foregroundStyle(.orange) }
                        }.padding(.vertical, 4)
                    }
                }
                Section("Daily rundown · 6 a.m. Eastern") {
                    StatusLine(state: h.daily.state, updated: h.daily.updated, message: h.daily.error)
                    ForEach(Array(h.daily.items.enumerated()), id: \.offset) { _, report in
                        Text(report.day + " · " + report.headline).font(.headline)
                        Text(report.coverage).font(.caption).foregroundStyle(.secondary)
                        ForEach(Array(report.movers.enumerated()), id: \.offset) { _, mover in
                            VStack(alignment: .leading) { Text("\(mover.symbol) · \(mover.percent_change.formatted(.number.precision(.fractionLength(2))))% vs \(mover.basis)"); Text("As of \(mover.published?.display ?? "unknown")").font(.caption2).foregroundStyle(.secondary) }
                        }
                        ForEach(Array(report.news.enumerated()), id: \.offset) { _, item in StoryRow(item: item) }
                        ForEach(Array(report.filings.enumerated()), id: \.offset) { _, filing in
                            VStack(alignment: .leading, spacing: 4) { OriginalLink(title: "\(filing.symbol) · \(filing.form) · \(filing.date)", value: filing.url); Text(filing.description).font(.caption).foregroundStyle(.secondary) }
                        }
                        if !report.issues.isEmpty { DisclosureGroup("Coverage gaps · \(report.issues.count)") { ForEach(report.issues, id: \.self) { Text($0).font(.caption) } } }
                        Text(report.summary_kind).font(.caption2).foregroundStyle(.secondary)
                    }
                }
            }
        }.navigationTitle("Holdings").refreshable { await app.refresh(manual: true) }
    }
}
struct EmailRow: View {
    let item: Item
    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            Text(item.sender ?? "Sender").font(.caption).foregroundStyle(accent)
            Text(item.subject ?? "No subject").font(.headline)
            Text(item.summary ?? "").font(.subheadline)
            Text("\(item.account ?? "") · \(item.published?.display ?? "Time unavailable")").font(.caption2).foregroundStyle(.secondary)
            Text(item.summary_kind ?? "Provider preview").font(.caption2).foregroundStyle(.secondary)
            if let issue = item.summary_error { Text(issue).font(.caption2).foregroundStyle(.orange) }
            NavigationLink("Read in Litai") { EmailDetailView(item: item) }
            Text(item.is_read == false ? "Unread" : item.is_read == true ? "Read" : "Read status unknown").font(.caption2).foregroundStyle(.secondary)
            if let issue = item.read_error { Text(issue).font(.caption).foregroundStyle(.orange) }
            OriginalLink(title: "Open original message", value: item.url)
        }.padding(.vertical, 5)
    }
}
struct InboxView: View {
    @EnvironmentObject var app: AppState
    var body: some View {
        List {
            ConnectionBanner()
            if let sources = app.snapshot?.sections.email {
                ForEach(Array(sources.enumerated()), id: \.offset) { _, source in
                    Section(source.name ?? "Account") { StatusLine(state: source.state, updated: source.updated, message: source.error) }
                }
                ForEach(["needs attention", "updates", "newsletters"], id: \.self) { group in
                    Section(group.capitalized) { ForEach(Array(sources.flatMap(\.items).filter { $0.group == group }.enumerated()), id: \.offset) { _, item in EmailRow(item: item) } }
                }
                if sources.isEmpty { ContentUnavailableView("Connect your inbox", systemImage: "envelope.badge", description: Text("Add Gmail or Outlook in server settings. Read-status sync follows your preferences and account permissions.")) }
            }
        }.navigationTitle("Inbox").refreshable { await app.refresh(manual: true) }
    }
}
struct StoryRow: View {
    let item: Item
    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            Text(item.title ?? "Story").font(.headline)
            if let summary = item.summary, !summary.isEmpty { Text(summary).font(.subheadline).foregroundStyle(.secondary) }
            Text("\(item.source ?? "Publisher") · \(item.published?.display ?? "Time unavailable")").font(.caption2).foregroundStyle(.secondary)
            OriginalLink(title: item.video_id == nil ? "Read original" : "Watch publisher video · \(Int((item.duration ?? 0) / 60)) min", value: item.url)
        }.padding(.vertical, 5)
    }
}
struct NewsView: View {
    @EnvironmentObject var app: AppState
    var body: some View {
        List {
            ConnectionBanner()
            if let sources = app.snapshot?.sections.news {
                ForEach(Array(sources.enumerated()), id: \.offset) { _, source in
                    Section("\(source.name ?? "Publisher") · \(source.section ?? "news")") {
                        StatusLine(state: source.state, updated: source.updated, message: source.error)
                        ForEach(Array(source.items.enumerated()), id: \.offset) { _, item in StoryRow(item: item) }
                    }
                }
            }
        }.navigationTitle("News").refreshable { await app.refresh(manual: true) }
    }
}
struct TrafficView: View {
    @EnvironmentObject var app: AppState
    var body: some View {
        List {
            ConnectionBanner()
            Section { NavigationLink("Set up Ewing ↔ NJIT commute") { CommuteSettingsView() } }
            if let commute = app.snapshot?.commute, commute.enabled {
                Section("Monday–Thursday school commute") {
                    Text(commute.message).font(.caption).foregroundStyle(.secondary)
                    ForEach(commute.routes) { route in
                        VStack(alignment: .leading, spacing: 5) {
                            Text(route.name).font(.headline)
                            if let departure = route.planned_departure { Text("Planned departure: \(timeLabel(departure))") }
                            Text(route.basis).font(.caption).foregroundStyle(.secondary)
                            Button("Check this direction now") { Task { await app.refreshCommute(route.id) } }
                        }
                    }
                }
            }
            if let sources = app.snapshot?.sections.traffic {
                ForEach(Array(sources.enumerated()), id: \.offset) { _, source in
                    Section(source.name ?? "Route") {
                        StatusLine(state: source.state, updated: source.updated, message: source.error)
                        if source.active_window == false { Text("Outside your commute window; cached data shown.").font(.caption).foregroundStyle(.secondary) }
                        ForEach(Array(source.items.enumerated()), id: \.offset) { _, item in
                            VStack(alignment: .leading) { Text("\(Int(ceil((item.seconds ?? 0) / 60))) min").font(.largeTitle); Text(source.direction ?? ""); if let delay = item.delay_seconds { Text("\(Int(ceil(delay / 60))) min traffic delay").font(.caption) }
                                Text(item.forecast == true ? "Forecast for planned departure" : "Leaving now").font(.caption)
                                ForEach(Array((item.route_alerts ?? []).enumerated()), id: \.offset) { _, alert in Text(alert.description).font(.caption) } }
                        }
                        if let incidents = source.incidents {
                            StatusLine(state: incidents.state, updated: incidents.updated, message: incidents.error)
                            ForEach(Array(incidents.items.enumerated()), id: \.offset) { _, incident in Text(incident.description).font(.subheadline) }
                        }
                    }
                }
                if sources.isEmpty { ContentUnavailableView("Save your routes", systemImage: "car", description: Text("Configure fixed routes and commute windows in server settings. No location tracking is needed.")) }
            }
        }.navigationTitle("Your routes").refreshable { await app.refresh(manual: true) }
    }
}
struct PreferencesView: View {
    @EnvironmentObject var app: AppState
    @State private var area = ""
    @State private var localAI = false
    var body: some View {
        Form {
            Section("Daily preferences") {
                TextField("Local area label", text: $area)
                Toggle("Local Ollama email summaries", isOn: $localAI)
                Text("Only the private local model receives short email previews. External AI is disabled.").font(.caption).foregroundStyle(.secondary)
                Button("Save preferences") {
                    guard var settings = app.snapshot?.settings else { return }
                    settings.location = area; settings.summarization = localAI ? "local" : "off"
                    Task { await app.saveSettings(settings) }
                }
            }
            Section("Morning briefing") {
                Text("Daily report: 6:00 a.m. America/New_York.")
                Button("Enable 6 a.m. iPhone reminder") { Task { await app.enableMorningReminder() } }
                Text("The phone reminder opens Litai to fetch the latest private briefing. The full summary appears in Litai → Today. The chat briefing is paused.").font(.caption).foregroundStyle(.secondary)
            }
            Section("Provider connections & routes") {
                NavigationLink("Email & Robinhood accounts") { ConnectionsView() }
                NavigationLink("NJIT Canvas connection") { CanvasConnectionView() }
                if let base = app.serverURL, let settingsURL = URL(string: base.absoluteString + "/#litai") { Link("Open private connection settings", destination: settingsURL) }
                Text("OAuth consent takes place on the provider’s website. Sign in to Mount Olympus in Safari if prompted. Robinhood credentials and tokens are never placed in this app.").font(.caption).foregroundStyle(.secondary)
                if let note = app.snapshot?.market.authorization_note { Text(note).font(.caption).foregroundStyle(.secondary) }
            }
            Section("Privacy") {
                Text("Tailscale HTTPS · login in device-only Keychain · protected cache excluded from backups · no analytics or tracking SDKs.").font(.caption)
                Button("Sign out & remove local cache", role: .destructive) { app.signOut() }
            }
            if let notice = app.notice { Section { Text(notice).font(.footnote) } }
            if let error = app.error { Section { Text(error).foregroundStyle(.orange) } }
        }.navigationTitle("Settings").task { area = app.snapshot?.settings.location ?? ""; localAI = app.snapshot?.settings.summarization == "local" }
    }
}

struct OlympusHomeView: View {
    @EnvironmentObject var app: AppState
    var body: some View {
        List {
            ConnectionBanner()
            Section {
                VStack(alignment: .leading, spacing: 10) {
                    Image(systemName: "building.columns").font(.largeTitle).foregroundStyle(accent)
                    Text("Your private Olympus").font(.title2.bold())
                    Text("A home for your server, daily life, and studies.").foregroundStyle(.secondary)
                }.padding(.vertical, 16)
            }
            Section("Your day") {
                NavigationLink { CalendarView() } label: { Label("What’s coming up today", systemImage: "calendar") }
                NavigationLink { TodayView() } label: { Label("Litai · daily briefing", systemImage: "sun.max") }
                NavigationLink { HoldingsView() } label: { Label("Active holdings & daily rundown", systemImage: "chart.pie") }
                NavigationLink { ClassesView() } label: {
                    VStack(alignment: .leading, spacing: 4) {
                        Label("Classes & assignments", systemImage: "graduationcap")
                        Text(app.snapshot?.classes?.briefing ?? "Connect NJIT Canvas to get started.").font(.caption).foregroundStyle(.secondary)
                    }
                }
            }
            Section("Mount Olympus") {
                NavigationLink { ServerView() } label: { Label("Server & workloads", systemImage: "server.rack") }
                NavigationLink { ConnectionsView() } label: { Label("Connected accounts", systemImage: "person.crop.circle.badge.checkmark") }
            }
            Section { Text("6:00 a.m. Eastern · Litai briefing, holdings, and classes. Source times and disconnected states stay visible.").font(.footnote).foregroundStyle(.secondary) }
        }.navigationTitle("Mount Olympus").refreshable { await app.refresh(manual: true) }
    }
}
struct LitaiHubView: View {
    var body: some View {
        List {
            Section {
                Text("A moment of clarity.").font(.title2).padding(.vertical, 10)
                NavigationLink { TodayView() } label: { Label("Today", systemImage: "sun.max") }
                NavigationLink { CalendarView() } label: { Label("Calendar & today’s deadlines", systemImage: "calendar") }
                NavigationLink { InboxView() } label: { Label("Unified inbox", systemImage: "envelope") }
                NavigationLink { MarketView() } label: { Label("Market watch", systemImage: "chart.line.uptrend.xyaxis") }
                NavigationLink { HoldingsView() } label: { Label("Holdings & daily rundown", systemImage: "chart.pie") }
                NavigationLink { NewsView() } label: { Label("Local & world news", systemImage: "newspaper") }
                NavigationLink { TrafficView() } label: { Label("Traffic & routes", systemImage: "car") }
            }
            NavigationLink("Manage email & market connections") { ConnectionsView() }
        }.navigationTitle("Litai")
    }
}
struct ServerView: View {
    @EnvironmentObject var app: AppState
    var body: some View {
        List {
            ConnectionBanner()
            if let server = app.infrastructure {
                Section("Host") {
                    Text(server.host?.name ?? "Mount Olympus").font(.headline)
                    if let cpu = server.host?.cpu { LabeledContent("CPU", value: cpu.formatted(.number.precision(.fractionLength(1))) + "%") }
                    if let memory = server.host?.memory, let total = server.host?.memory_total {
                        LabeledContent("Memory", value: ByteCountFormatter.string(fromByteCount: Int64(memory), countStyle: .binary) + " / " + ByteCountFormatter.string(fromByteCount: Int64(total), countStyle: .binary))
                    }
                    Text(timeLabel(server.timestamp)).font(.caption).foregroundStyle(.secondary)
                }
                Section("Workloads") {
                    ForEach(server.services) { service in
                        VStack(alignment: .leading, spacing: 5) {
                            HStack { Text(service.name).font(.headline); Spacer(); Text(service.state).font(.caption).foregroundStyle(accent) }
                            if let description = service.description { Text(description).font(.caption).foregroundStyle(.secondary) }
                        }.padding(.vertical, 5)
                    }
                }
            } else { Section { Text("Server status is unavailable. Connect Tailscale and refresh.").foregroundStyle(.secondary) } }
            Section("Administration & Clio") {
                if let url = app.serverURL { Link("Open private Mount Olympus controls", destination: url) }
                Text("Service controls and Clio publishing open in the existing authenticated dashboard.").font(.caption).foregroundStyle(.secondary)
            }
        }.navigationTitle("Server").refreshable { await app.refresh() }
    }
}
struct ConnectionsView: View {
    @EnvironmentObject var app: AppState
    @State private var label = "Personal account"
    @State private var pendingDisconnect: String?
    @State private var readOnOpen = true
    @State private var readOnSummary = true
    private func configured(_ provider: String) -> Bool {
        if case .bool(let value) = app.snapshot?.connections?[provider] { return value }; return false
    }
    var body: some View {
        Form {
            ConnectionBanner()
            Section("Email accounts") {
                ForEach(Array((app.snapshot?.sections.email ?? []).enumerated()), id: \.offset) { _, source in
                    VStack(alignment: .leading, spacing: 8) {
                        Text(source.name ?? "Email account").font(.headline)
                        StatusLine(state: source.state, updated: source.updated, message: source.error)
                        Text(source.can_mark_read == true ? "Read-status sync authorized" : "Read-only · reconnect for read-status sync").font(.caption).foregroundStyle(.secondary)
                        Button("Enable / reconnect read-status sync") { Task { await app.connectProvider(source.provider ?? "gmail", label: source.name ?? "Email", permissionMode: "mark_read") } }
                        if let id = source.account_id { Button("Disconnect account", role: .destructive) { pendingDisconnect = id } }
                    }
                }
                TextField("Account label", text: $label).autocorrectionDisabled()
                if configured("gmail") {
                    Button("Add another Gmail account") { Task { await app.connectProvider("gmail", label: label) } }
                } else { NavigationLink("Connect Gmail · complete one-time setup") { GoogleSetupView() } }
                Button("Add Microsoft / Outlook account") { Task { await app.connectProvider("microsoft", label: label) } }.disabled(!configured("microsoft"))
                Text("Connect each address separately. Google lets you choose any permitted account; repeat Add another Gmail for personal, school, and other inboxes. Accounts start read-only. You can separately authorize read-status sync.").font(.caption).foregroundStyle(.secondary)
            }
            Section("Email read status") {
                Toggle("Mark read when opened in Litai", isOn: $readOnOpen)
                Toggle("Mark read after a new local AI summary", isOn: $readOnSummary)
                Button("Save read-status preferences") { Task { await app.saveReadPolicy(onOpen: readOnOpen, onSummary: readOnSummary) } }
                Text("Gmail requires gmail.modify; Outlook requires Mail.ReadWrite. Those provider grants are broader than read status. Mount Olympus only changes unread to read. Scrolling, previews, failed summaries and reused summaries leave read status unchanged. Reconnect each account to grant permission.").font(.caption).foregroundStyle(.secondary)
            }
            Section("Calendar") { NavigationLink("Connect & choose Google calendars") { CalendarConnectionsView() } }
            if !configured("gmail") {
                Section("Gmail setup needed once") {
                    NavigationLink("Set up Google connection") { GoogleSetupView() }
                    Text("Mount Olympus needs one Google Cloud OAuth web client with Gmail API enabled. Its client ID and secret stay on your server; they are shared by your separate account consent flows.")
                    Text("Callback: https://homeserver.tail7acae5.ts.net/api/litai/oauth/gmail/callback").font(.caption).textSelection(.enabled)
                    Text("For an External app in Testing, add each address as a test user. Testing grants normally expire after seven days. A school administrator may need to approve access.").font(.caption).foregroundStyle(.secondary)
                }
            }
            Section("Active market watch") {
                Text(app.snapshot?.market.connected == true ? "Robinhood connected · quote polling follows your interval." : "Imported snapshot only. Connect Robinhood to enable unattended refresh.")
                if let note = app.snapshot?.market.authorization_note { Text(note).font(.caption).foregroundStyle(.secondary) }
                NavigationLink("Connect / reconnect Robinhood on your Mac") { RobinhoodSetupView() }
                if let id = app.snapshot?.market.account_id { Button("Disconnect Robinhood", role: .destructive) { pendingDisconnect = id } }
                Button("Refresh watchlist every five minutes") {
                    guard var settings = app.snapshot?.settings else { return }; settings.intervals["stocks"] = 300
                    Task { await app.saveSettings(settings) }
                }
                Text("Watch quotes: five minutes. Full holdings: 15 minutes. Provider limits can defer refresh; source timestamps remain visible. No trading actions are available.").font(.caption).foregroundStyle(.secondary)
            }
            Section { Text("Consent opens in a secure system browser. You may need to sign in to Mount Olympus there once. Provider tokens stay encrypted on the server.").font(.caption).foregroundStyle(.secondary) }
        }.navigationTitle("Connections").task { readOnOpen = app.snapshot?.mail_read_policy?.on_open ?? true; readOnSummary = app.snapshot?.mail_read_policy?.on_summary ?? true }
        .confirmationDialog("Remove this account and its cached data from Mount Olympus?", isPresented: Binding(get: { pendingDisconnect != nil }, set: { if !$0 { pendingDisconnect = nil } })) {
            Button("Disconnect", role: .destructive) { if let id = pendingDisconnect { Task { await app.disconnectAccount(id) } }; pendingDisconnect = nil }
        }
    }
}
struct CanvasConnectionView: View {
    @EnvironmentObject var app: AppState
    @State private var url = "https://njit.instructure.com"
    @State private var token = ""
    @State private var connecting = false
    @State private var disconnect = false
    var body: some View {
        Form {
            ConnectionBanner()
            Section("NJIT Canvas") {
                TextField("Canvas HTTPS address", text: $url).textInputAutocapitalization(.never).autocorrectionDisabled().keyboardType(.URL)
                SecureField("Canvas access token", text: $token).textInputAutocapitalization(.never).autocorrectionDisabled()
                Text("In Canvas: Account → Settings → Approved Integrations → New Access Token, if NJIT permits it. Use a short expiry and purpose “Mount Olympus assignments”. Enter it here, never in chat.").font(.caption).foregroundStyle(.secondary)
                Text("A personal Canvas token can inherit broad account permissions. Mount Olympus permits only fixed GET requests for courses and assignments. For provider-enforced read-only access, NJIT must issue a scoped OAuth developer key.").font(.caption).foregroundStyle(.secondary)
                Button(connecting ? "Connecting…" : "Connect Canvas") {
                    connecting = true; let value = token; token = ""
                    Task { await app.connectCanvas(url: url, token: value); connecting = false }
                }.disabled(connecting || token.isEmpty)
                if app.snapshot?.classes?.connected == true { Button("Disconnect & remove coursework", role: .destructive) { disconnect = true } }
            }
            Section("Course materials") {
                Text("Assignments supply deadlines and instruction excerpts. For a useful review of what to learn, provide each course’s syllabus, weekly schedule, lecture slides/notes, assigned readings, and rubrics.")
                Text("This version syncs assignment metadata and excerpts. It does not download course files or claim to summarize lectures it has not read. No coursework is sent to an external AI service.").font(.caption).foregroundStyle(.secondary)
            }
        }.navigationTitle("Canvas connection").confirmationDialog("Remove the Canvas connection and cached coursework?", isPresented: $disconnect) {
            Button("Disconnect Canvas", role: .destructive) { Task { await app.disconnectCanvas() } }
        }
    }
}
struct AssignmentRow: View {
    let item: CanvasAssignment
    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            Text(item.course).font(.caption).foregroundStyle(accent)
            Text(item.title).font(.headline)
            Text(item.due.map { "Due " + timeLabel($0) } ?? "No due date published").font(.subheadline)
            if !item.summary.isEmpty { Text(item.summary).font(.caption).lineLimit(5).foregroundStyle(.secondary) }
            Text(item.summary_kind).font(.caption2).foregroundStyle(.secondary)
            OriginalLink(title: "Open in Canvas", value: item.url)
        }.padding(.vertical, 6)
    }
}
struct ClassesView: View {
    @EnvironmentObject var app: AppState
    var body: some View {
        List {
            ConnectionBanner()
            if let classes = app.snapshot?.classes {
                Section("Daily class briefing") {
                    StatusLine(state: classes.state, updated: classes.updated, message: classes.error)
                    Text(classes.briefing).font(.headline)
                    if let coverage = classes.coverage { Text(coverage).font(.caption).foregroundStyle(.secondary) }
                    Text("Updated every 15 minutes · included in your morning briefing. Based on Canvas deadlines and submission status; verify instructor changes in Canvas.").font(.caption).foregroundStyle(.secondary)
                }
                if !classes.changes.isEmpty { Section("Changed today") { ForEach(classes.changes) { change in VStack(alignment: .leading) { Text(change.title); Text(change.course).font(.caption).foregroundStyle(.secondary); OriginalLink(title: "Check change in Canvas", value: change.url) } } } }
                Section("Upcoming · next 14 days") { ForEach(classes.upcoming) { AssignmentRow(item: $0) }; if classes.upcoming.isEmpty { Text("No upcoming assignments cached.").foregroundStyle(.secondary) } }
                if !classes.overdue.isEmpty { Section("Past due · not submitted in Canvas") { ForEach(classes.overdue) { AssignmentRow(item: $0) } } }
                if !classes.undated.isEmpty { Section("No published due date") { ForEach(classes.undated) { AssignmentRow(item: $0) } } }
                Section("Courses") { ForEach(classes.courses) { OriginalLink(title: $0.name, value: $0.url) } }
            }
            NavigationLink("Connect / manage NJIT Canvas") { CanvasConnectionView() }
        }.navigationTitle("Classes").refreshable { await app.refresh(manual: true) }
    }
}

struct GoogleSetupView: View {
    @EnvironmentObject var app: AppState
    @Environment(\.dismiss) private var dismiss
    @State private var clientID = ""
    @State private var secret = ""
    @State private var saving = false
    var body: some View {
        Form {
            ConnectionBanner()
            Section("1 · Create a Google OAuth client") {
                Text("On your Mac, create a dedicated Google Cloud project. Enable Gmail API. In Google Auth Platform, configure Branding and an External audience for your personal and school accounts.")
                Link("Open Google Cloud setup", destination: URL(string: "https://console.cloud.google.com/apis/library/gmail.googleapis.com")!)
                Text("In Data Access, use only https://www.googleapis.com/auth/gmail.readonly. In Testing, add each Gmail address as a test user. Create a Web application OAuth client under Clients.").font(.caption).foregroundStyle(.secondary)
            }
            Section("2 · Register this callback") {
                Text((app.serverURL?.absoluteString ?? ServerPolicy.defaultAddress) + "/api/litai/oauth/gmail/callback").font(.caption).textSelection(.enabled)
                Text("Use this exact authorized redirect URI. Keep Mount Olympus private over Tailscale; no public ingress is needed.").font(.caption).foregroundStyle(.secondary)
            }
            Section("3 · Save on Mount Olympus") {
                TextField("Google web client ID", text: $clientID).textInputAutocapitalization(.never).autocorrectionDisabled()
                SecureField("Google client secret", text: $secret).textInputAutocapitalization(.never).autocorrectionDisabled()
                Text("The secret is sent only to your private server, saved in its protected configuration, and cleared from this form. Never send it in chat.").font(.caption).foregroundStyle(.secondary)
                Button(saving ? "Saving…" : "Save Google setup") {
                    let value = secret; secret = ""; saving = true
                    Task { let success = await app.saveGoogleClient(id: clientID.trimmingCharacters(in: .whitespacesAndNewlines), secret: value); saving = false; if success { dismiss() } }
                }.disabled(saving || clientID.isEmpty || secret.isEmpty)
            }
            Section("4 · Add each inbox") {
                Text("Return to Connections → Add another Gmail account, choose an address on Google's screen, and approve read-only access. Repeat for every address. Workspace accounts may require administrator approval.")
            }
        }.navigationTitle("Set up Gmail")
    }
}

struct RobinhoodSetupView: View {
    @EnvironmentObject var app: AppState
    var body: some View {
        List {
            ConnectionBanner()
            Section("Desktop authorization required") {
                Text("Robinhood's authorization page currently asks you to log in through your agent on a desktop browser. Complete this once on your Mac; Mount Olympus then refreshes the same connection for your iPhone.")
                Text("1. On your Mac, start the private SSH tunnel below, then open http://localhost:8790/#litai and sign in.")
                Text("2. Choose Litai → Settings & status → Connect Robinhood for automatic refresh.")
                Text("3. Complete Robinhood login and consent, let it return to localhost, then close the tunnel. The server can now refresh without your Mac.")
                Text("4. Refresh this screen to verify Connected.")
                Text("ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8790:127.0.0.1:8790 sunny@100.75.237.37").textSelection(.enabled).font(.caption)
            }
            Section("Server connection") {
                Text(app.snapshot?.market.connected == true ? "Connected · automatic refresh enabled" : "Not connected to the server yet")
                Button("Check connection again") { Task { await app.refresh() } }
                if let note = app.snapshot?.market.authorization_note { Text(note).font(.caption).foregroundStyle(.secondary) }
            }
        }.navigationTitle("Connect Robinhood")
    }
}


struct EmailDetailView: View {
    @EnvironmentObject var app: AppState
    let item: Item
    @State private var detail: EmailDetail?
    @State private var failure: String?
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                Text(item.subject ?? "Email").font(.title2.bold())
                Text(item.sender ?? "").foregroundStyle(.secondary)
                if let detail {
                    Text(detail.read_error ?? detail.message).font(.caption).foregroundStyle(detail.read_error == nil ? Color.secondary : Color.orange)
                    Text(detail.body).textSelection(.enabled)
                } else if let failure { Text(failure).foregroundStyle(.orange) }
                else { ProgressView("Loading message…") }
                OriginalLink(title: "Open original message", value: item.url)
            }.frame(maxWidth: .infinity, alignment: .leading).padding()
        }.navigationTitle("Email").navigationBarTitleDisplayMode(.inline)
        .task {
            do { detail = try await app.openEmail(item); await app.refresh() }
            catch { failure = "Message unavailable. Refresh the inbox or open the original." }
        }
    }
}
private func agendaTime(_ value: Double, zone: String) -> String {
    let formatter = DateFormatter(); formatter.timeZone = TimeZone(identifier: zone)
    formatter.dateStyle = .none; formatter.timeStyle = .short
    return formatter.string(from: Date(timeIntervalSince1970: value))
}
struct AgendaSection: View {
    @EnvironmentObject var app: AppState
    var body: some View {
        Section("What’s coming up today") {
            if let agenda = app.snapshot?.agenda {
                Text(agenda.day + " · " + agenda.timezone).font(.caption).foregroundStyle(.secondary)
                ForEach(agenda.sources) { source in
                    Text(source.name).font(.caption)
                    StatusLine(state: source.state, updated: source.updated, message: source.error)
                }
                if agenda.sources.isEmpty { Text(agenda.message).foregroundStyle(.secondary) }
                ForEach(agenda.events) { event in
                    VStack(alignment: .leading, spacing: 5) {
                        Text(event.title).font(.headline)
                        Text(event.all_day ? "All day" : agendaTime(event.start, zone: agenda.timezone) + " – " + agendaTime(event.end, zone: agenda.timezone))
                        if !event.all_day && event.end <= Date.now.timeIntervalSince1970 { Text("Ended").font(.caption).foregroundStyle(.secondary) }
                        else if !event.all_day && event.start <= Date.now.timeIntervalSince1970 { Text("Happening now").font(.caption).foregroundStyle(accent) }
                        Text(event.account + " · " + event.calendar).font(.caption2).foregroundStyle(.secondary)
                        if !event.location.isEmpty { Text(event.location).font(.caption).foregroundStyle(.secondary) }
                        OriginalLink(title: "Open calendar event", value: event.url)
                    }.padding(.vertical, 4)
                }
                if agenda.events.isEmpty { Text("No events cached for today. Check calendar connection and freshness before relying on an empty agenda.").font(.caption).foregroundStyle(.secondary) }
                Text("Assignments due today · \(agenda.assignments.count)").font(.headline)
                StatusLine(state: agenda.classes_state, updated: agenda.classes_updated, message: agenda.classes_error)
                ForEach(agenda.assignments) { assignment in
                    VStack(alignment: .leading, spacing: 4) {
                        Text(assignment.title).font(.headline)
                        Text(assignment.course + " · due " + agendaTime(assignment.due, zone: agenda.timezone)).font(.caption)
                        OriginalLink(title: "Open in Canvas", value: assignment.url)
                    }
                }
                Text(agenda.summary_kind).font(.caption2).foregroundStyle(.secondary)
            } else { Text("Update the backend to include your daily agenda.").foregroundStyle(.secondary) }
            NavigationLink("Manage calendar connections") { CalendarConnectionsView() }
        }
    }
}
struct CalendarView: View {
    @EnvironmentObject var app: AppState
    var body: some View {
        List { ConnectionBanner(); AgendaSection() }.navigationTitle("Calendar").refreshable { await app.refresh(manual: true) }
    }
}
struct CalendarConnectionsView: View {
    @EnvironmentObject var app: AppState
    @State private var email = ""
    var body: some View {
        Form {
            ConnectionBanner()
            Section("Read-only Google Calendar") {
                TextField("Google account email", text: $email).keyboardType(.emailAddress).textInputAutocapitalization(.never).autocorrectionDisabled()
                Button("Connect Google Calendar") { Task { await app.connectProvider("google_calendar", label: email) } }.disabled(email.isEmpty)
                Text("Connect each account separately. Uses the existing Google web client with Calendar API enabled and a calendar callback. Events and the calendar list are read-only. No calendar events are created or changed.").font(.caption).foregroundStyle(.secondary)
            }
            ForEach(app.snapshot?.agenda?.sources ?? []) { source in
                Section(source.name) {
                    StatusLine(state: source.state, updated: source.updated, message: source.error)
                    NavigationLink("Choose calendars · \(source.selected.count)") { CalendarSelectionView(source: source) }
                    Button("Disconnect calendar", role: .destructive) { Task { await app.disconnectAccount(source.account_id) } }
                }
            }
            Section { Text("Calendar events refresh every five minutes. Primary and selected calendars are followed initially, up to twelve per account. Each section shows its source time and any errors.").font(.caption).foregroundStyle(.secondary) }
        }.navigationTitle("Calendar connections")
    }
}
struct CalendarSelectionView: View {
    @EnvironmentObject var app: AppState
    let source: CalendarSource
    @State private var selected: Set<String> = []
    var body: some View {
        Form {
            ForEach(source.calendars) { calendar in
                Toggle(calendar.name + (calendar.primary ? " · primary" : ""), isOn: Binding(get: { selected.contains(calendar.id) }, set: { if $0 { selected.insert(calendar.id) } else { selected.remove(calendar.id) } }))
            }
            Button("Save calendars") { Task { await app.selectCalendars(account: source.account_id, ids: Array(selected)) } }.disabled(selected.count > 12)
            Text("Choose up to twelve calendars. Changes queue a fresh agenda sync.").font(.caption).foregroundStyle(.secondary)
        }.navigationTitle("Choose calendars").task { selected = Set(source.selected) }
    }
}

struct CommuteSettingsView: View {
    @EnvironmentObject var app: AppState
    @State private var home = ""
    @State private var campus = ""
    @State private var morning = "07:00"
    @State private var enabled = true
    @State private var parking = 15
    @State private var afterClass = 15
    @State private var key = ""
    @State private var freePlan = false
    private var trafficConfigured: Bool {
        if case .bool(true) = app.snapshot?.connections?["traffic"] { return true }
        return false
    }
    var body: some View {
        Form {
            Section("Ewing ↔ NJIT · Monday–Thursday") {
                Toggle("Follow both directions", isOn: $enabled)
                TextField("Usual departure · HH:MM", text: $morning).keyboardType(.numbersAndPunctuation)
                TextField("Ewing · latitude, longitude", text: $home).keyboardType(.numbersAndPunctuation)
                TextField("NJIT · latitude, longitude", text: $campus).keyboardType(.numbersAndPunctuation)
                Stepper("Parking / walking: \(parking) min", value: $parking, in: 0...90)
                Stepper("After final class: \(afterClass) min", value: $afterClass, in: 0...90)
                Text(app.snapshot?.commute?.endpoint_note ?? "Load the updated backend to set up your commute.").font(.caption).foregroundStyle(.secondary)
                Text("Return timing uses fresh timed course events. Assignment deadlines, all-day events and online classes are excluded. Check either direction manually when your departure varies.").font(.caption).foregroundStyle(.secondary)
                Button("Save school commute") {
                    guard var config = app.snapshot?.commute?.config else { app.error = "Update the private backend first."; return }
                    func point(_ value: String) -> [Double]? {
                        let parts = value.split(separator: ",", omittingEmptySubsequences: false)
                        let numbers = parts.compactMap { Double($0.trimmingCharacters(in: .whitespaces)) }
                        return parts.count == 2 && numbers.count == 2 ? numbers : nil
                    }
                    guard let origin = point(home), let destination = point(campus) else { app.error = "Use latitude, longitude for each endpoint."; return }
                    config.enabled = enabled; config.home = origin; config.campus = destination
                    config.morning = morning; config.parking_minutes = parking; config.return_buffer_minutes = afterClass
                    Task { await app.saveCommute(config) }
                }
            }
            Section("TomTom traffic connection") {
                Text(trafficConfigured ? "A key is configured on Mount Olympus." : "Add a free TomTom developer API key to enable travel times.")
                OriginalLink(title: "TomTom setup & pricing", value: "https://docs.tomtom.com/pricing")
                SecureField("TomTom API key", text: $key).textContentType(.password).autocorrectionDisabled().textInputAutocapitalization(.never)
                Toggle("I verified free allowances and disabled paid overages", isOn: $freePlan)
                Text("Local caps: 18,000 routing and 2,000 incident requests per month. The key stays on Mount Olympus. This app does not sign up for a paid plan.").font(.caption).foregroundStyle(.secondary)
                Button("Save key securely") {
                    let value = key; key = ""
                    Task { await app.saveTomTomKey(value, confirmed: freePlan) }
                }.disabled(key.isEmpty || !freePlan)
            }
        }.navigationTitle("School commute")
            .onAppear {
                guard let c = app.snapshot?.commute?.config else { return }
                home = c.home.map { String($0) }.joined(separator: ", ")
                campus = c.campus.map { String($0) }.joined(separator: ", ")
                morning = c.morning; enabled = c.enabled; parking = c.parking_minutes; afterClass = c.return_buffer_minutes
            }
    }
}
