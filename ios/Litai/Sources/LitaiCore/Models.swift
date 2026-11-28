import Foundation

public enum JSONValue: Codable, Sendable {
    case string(String), number(Double), bool(Bool), array([JSONValue]), object([String: JSONValue]), null
    public init(from decoder: Decoder) throws {
        let c = try decoder.singleValueContainer()
        if c.decodeNil() { self = .null }
        else if let b = try? c.decode(Bool.self) { self = .bool(b) }
        else if let n = try? c.decode(Double.self) { self = .number(n) }
        else if let s = try? c.decode(String.self) { self = .string(s) }
        else if let a = try? c.decode([JSONValue].self) { self = .array(a) }
        else { self = .object(try c.decode([String: JSONValue].self)) }
    }
    public func encode(to encoder: Encoder) throws {
        var c = encoder.singleValueContainer()
        switch self { case .string(let v): try c.encode(v); case .number(let v): try c.encode(v)
        case .bool(let v): try c.encode(v); case .array(let v): try c.encode(v)
        case .object(let v): try c.encode(v); case .null: try c.encodeNil() }
    }
    public var display: String {
        switch self { case .string(let v):
            let iso = ISO8601DateFormatter()
            iso.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
            var date = iso.date(from: v)
            if date == nil { iso.formatOptions = [.withInternetDateTime]; date = iso.date(from: v) }
            if date == nil {
                let rss = DateFormatter(); rss.locale = Locale(identifier: "en_US_POSIX")
                rss.dateFormat = "EEE, dd MMM yyyy HH:mm:ss Z"; date = rss.date(from: v)
            }
            return date?.formatted(date: .abbreviated, time: .shortened) ?? v
        case .number(let v): return Date(timeIntervalSince1970: v).formatted(date: .abbreviated, time: .shortened)
        default: return "Time unavailable" }
    }
}
public struct Snapshot: Codable, Sendable {
    public let sections: Sections
    public var settings: Settings
    public let now: Double
    public let preview: Bool
    public let worker_error: String?
    public let market: Market
    public let holdings: Holdings
    public let classes: Classes?
    public let briefing: Briefing?
    public let commute: Commute?
    public let agenda: Agenda?
    public let mail_read_policy: MailReadPolicy?
    public let connections: [String: JSONValue]?
}
public struct Sections: Codable, Sendable {
    public let email: [Source], stocks: [Source], news: [Source], traffic: [Source]
}
public struct Source: Codable, Sendable {
    public let name: String?, state: String, updated: Double?, error: String?, items: [Item]
    public let key: String?
    public let section: String?, direction: String?, active_window: Bool?, roads: [String]?
    public let account_id: String?, provider: String?
    public let can_mark_read: Bool?
    public let incidents: IncidentSource?
}
public struct IncidentSource: Codable, Sendable {
    public let state: String, error: String?, updated: Double?, items: [Incident]
}
public struct Incident: Codable, Sendable { public let description: String, from: String?, to: String? }
public struct Item: Codable, Sendable {
    public let id: String?, symbol: String?, source: String?, currency: String?, price: Double?, change: Double?, percent_change: Double?
    public let published: JSONValue?, retrieved: Double?, market_status: String?, delay: String?, change_basis: String?
    public let error: String?, title: String?, summary: String?, summary_kind: String?, summary_error: String?, url: String?
    public let sender: String?, subject: String?, account: String?, group: String?, video_id: String?, duration: Double?
    public let account_id: String?, is_read: Bool?, read_error: String?
    public let asset_type: String?, quantity: Double?, position_type: String?, average_cost: Double?, expiration: String?, contract_suffix: String?
    public let pending: [String: JSONValue]?, quote: Quote?, estimated_value: Double?
    public let forecast: Bool?, departure: String?, route_alerts: [RouteAlert]?
    public let seconds: Double?, delay_seconds: Double?, distance_meters: Double?, name: String?
}
public struct MailReadPolicy: Codable, Sendable { public var on_open: Bool, on_summary: Bool }
public struct EmailDetail: Codable, Sendable { public let body: String, is_read: Bool, read_error: String?, message: String }
public struct Agenda: Codable, Sendable {
    public let day: String, timezone: String, summary_kind: String, message: String
    public let events: [CalendarEvent], assignments: [AgendaAssignment], sources: [CalendarSource]
    public let classes_state: String, classes_updated: Double?, classes_error: String?
}
public struct CalendarEvent: Codable, Sendable, Identifiable {
    public let id: String, title: String, start: Double, end: Double, all_day: Bool
    public let calendar: String, account: String, source: String, location: String, url: String
}
public struct CalendarSource: Codable, Sendable, Identifiable {
    public var id: String { account_id }
    public let account_id: String, name: String, state: String, updated: Double?, error: String?
    public let calendars: [CalendarChoice], selected: [String]
}
public struct CalendarChoice: Codable, Sendable, Identifiable { public let id: String, name: String, primary: Bool }
public struct AgendaAssignment: Codable, Sendable, Identifiable { public let id: String, title: String, course: String, due: Double, url: String }
public struct Quote: Codable, Sendable {
    public let symbol: String, price: Double?, percent_change: Double?, published: JSONValue?, market_status: String?, error: String?
}
public struct Settings: Codable, Sendable {
    public var watchlist: [String], location: String, timezone: String, feeds: [JSONValue], routes: [JSONValue]
    public var intervals: [String: Int], summarization: String, retention_days: Int
}
public struct Market: Codable, Sendable {
    public let provider: String, name: String?, connected: Bool, authorization_note: String?, account_id: String?
}
public struct Holdings: Codable, Sendable {
    public let positions: HoldingsCache, daily: DailyCache, accounts: [AccountChoice], selected: [String], selection_required: Bool
}
public struct AccountChoice: Codable, Sendable, Identifiable { public let id: String, label: String; public let `default`: Bool }
public struct HoldingsCache: Codable, Sendable { public let items: [Item], state: String, updated: Double?, error: String? }
public struct DailyCache: Codable, Sendable { public let items: [DailyReport], state: String, updated: Double?, error: String? }
public struct DailyReport: Codable, Sendable {
    public let day: String, headline: String, generated: Double, coverage: String, summary_kind: String
    public let movers: [Mover], news: [Item], filings: [Filing], issues: [String]
}
public struct Mover: Codable, Sendable { public let symbol: String, percent_change: Double, price: Double?, published: JSONValue?, basis: String }
public struct Filing: Codable, Sendable { public let symbol: String, form: String, date: String, description: String, url: String, source: String }

public struct Classes: Codable, Sendable {
    public let connected: Bool, state: String, updated: Double?, error: String?, briefing: String, summary_kind: String
    public let coverage: String?
    public let courses: [CanvasCourse], upcoming: [CanvasAssignment], overdue: [CanvasAssignment], undated: [CanvasAssignment], changes: [CanvasChange]
}
public struct CanvasCourse: Codable, Sendable, Identifiable { public let id: String, name: String, url: String }
public struct CanvasAssignment: Codable, Sendable, Identifiable {
    public let id: String, course: String, title: String, due: Double?, submitted: Bool, summary: String, summary_kind: String, url: String
}
public struct CanvasChange: Codable, Sendable, Identifiable { public let id: String, title: String, course: String, due: Double?, url: String }
public struct Infrastructure: Codable, Sendable {
    public let timestamp: Double?, host: HostResources?, services: [ServerService]
}
public struct HostResources: Codable, Sendable { public let name: String?, cpu: Double?, memory: Double?, memory_total: Double? }
public struct ServerService: Codable, Sendable, Identifiable { public let id: String, name: String, state: String, description: String? }

public struct Briefing: Codable, Sendable {
    public let day: String, timezone: String, updated: Double, summary_kind: String, message: String
    public let sections: [BriefingSection]
}
public struct BriefingSection: Codable, Sendable, Identifiable {
    public let id: String, title: String, text: String, state: String, updated: Double?, error: String?
    public let items: [BriefingItem]
}
public struct BriefingItem: Codable, Sendable { public let title: String, detail: String, url: String }
public struct RouteAlert: Codable, Sendable { public let description: String, delay_seconds: Double? }
public struct Commute: Codable, Sendable {
    public let enabled: Bool, config: CommuteConfig, days: [Int], timezone: String, schedule_state: String, message: String, endpoint_note: String
    public let routes: [CommutePlan]
}
public struct CommuteConfig: Codable, Sendable {
    public var enabled: Bool, home: [Double], campus: [Double], morning: String, parking_minutes: Int, return_buffer_minutes: Int
}
public struct CommutePlan: Codable, Sendable, Identifiable {
    public let id: String, name: String, planned_departure: Double?, first_class: Double?, last_class: Double?, suggested_leave_by: Double?, basis: String, active_window: Bool, depart_at: String
}
