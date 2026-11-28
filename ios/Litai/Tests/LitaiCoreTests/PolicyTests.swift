import XCTest
@testable import LitaiCore
final class PolicyTests: XCTestCase {
    func testBriefingFreshnessAndTrafficForecastDecode() throws {
        let raw = Data(#"{"day":"2026-11-19","timezone":"America/New_York","updated":1795086000,"summary_kind":"Factual local summary","message":"In-app briefing","sections":[{"id":"traffic","title":"Your commute","text":"Connect TomTom","state":"disconnected","updated":null,"error":"Missing key","items":[]}]}"#.utf8)
        let briefing = try JSONDecoder().decode(Briefing.self, from: raw)
        XCTAssertEqual(briefing.sections[0].state, "disconnected")
        XCTAssertNil(briefing.sections[0].updated)
        let oldSource = try JSONDecoder().decode(Source.self, from: Data(#"{"state":"stale","items":[]}"#.utf8))
        XCTAssertNil(oldSource.key)
        let item = try JSONDecoder().decode(Item.self, from: Data(#"{"seconds":4200,"forecast":true,"departure":"2026-11-19T07:00:00-05:00","route_alerts":[{"description":"Road Work","delay_seconds":120}]}"#.utf8))
        XCTAssertEqual(item.forecast, true)
        XCTAssertEqual(item.route_alerts?.first?.delay_seconds, 120)
    }
    func testDailyAgendaAndTransientEmailDetailDecode() throws {
        let raw = Data(#"{"day":"2026-11-18","timezone":"America/New_York","summary_kind":"Factual daily agenda","message":"Cached data","events":[{"id":"one","title":"Office hours","start":1795017600,"end":1795021200,"all_day":false,"calendar":"School","account":"student@example.com","source":"Google Calendar","location":"Campus","url":"https://calendar.google.com"}],"assignments":[],"sources":[{"account_id":"a","name":"School","state":"stale","updated":1795017500,"error":"Reconnect","calendars":[],"selected":[]}],"classes_state":"error","classes_updated":null,"classes_error":"Unavailable"}"#.utf8)
        let agenda = try JSONDecoder().decode(Agenda.self, from: raw)
        XCTAssertEqual(agenda.events[0].title, "Office hours")
        XCTAssertEqual(agenda.sources[0].state, "stale")
        XCTAssertEqual(agenda.classes_error, "Unavailable")
        let detail = try JSONDecoder().decode(EmailDetail.self, from: Data(#"{"body":"Plain message","is_read":false,"read_error":"Reconnect","message":"Read status unchanged"}"#.utf8))
        XCTAssertFalse(detail.is_read)
        XCTAssertEqual(detail.read_error, "Reconnect")
    }
    func testPrivateAddressBoundary() throws {
        XCTAssertEqual(try ServerPolicy.validated(ServerPolicy.defaultAddress).host, "homeserver.tail7acae5.ts.net")
        for address in ["http://homeserver.tail7acae5.ts.net", "https://example.com", "https://homeserver.tail7acae5.ts.net.evil.com", "https://user:password@homeserver.tail7acae5.ts.net", "https://homeserver.tail7acae5.ts.net:443", "https://homeserver.tail7acae5.ts.net/api/"] {
            XCTAssertThrowsError(try ServerPolicy.validated(address))
        }
    }
    func testUntrustedSourceLinks() {
        XCTAssertNil(ServerPolicy.sourceLink("javascript:alert(1)"))
        XCTAssertNil(ServerPolicy.sourceLink("file:///etc/passwd"))
        XCTAssertNil(ServerPolicy.sourceLink("https://user:password@example.com"))
        XCTAssertNotNil(ServerPolicy.sourceLink("https://www.sec.gov/edgar/search/"))
    }
    func testCanvasCourseworkDecodingWithUndatedAssignmentsAndErrors() throws {
        let raw = Data(#"{"connected":true,"state":"error","updated":1794963600,"error":"Reconnect this account.","briefing":"Cached coursework","summary_kind":"Factual Canvas briefing","courses":[{"id":"1","name":"CS-288","url":"https://njit.instructure.com/courses/1"}],"upcoming":[],"overdue":[],"undated":[{"id":"1:2","course":"CS-288","title":"Homework","due":null,"submitted":false,"summary":"Read pointers","summary_kind":"Canvas excerpt","url":"https://njit.instructure.com/courses/1/assignments/2"}],"changes":[]}"#.utf8)
        let courses = try JSONDecoder().decode(Classes.self, from: raw)
        XCTAssertEqual(courses.state, "error")
        XCTAssertEqual(courses.courses.count, 1)
        XCTAssertNil(courses.undated[0].due)
    }
    func testMixedTimestampFormatsAndMissingPrices() throws {
        let raw = Data("{\"symbol\":\"VIX\",\"price\":null,\"published\":\"2026-11-17T16:15:00-05:00\"}".utf8)
        let quote = try JSONDecoder().decode(Quote.self, from: raw)
        XCTAssertNil(quote.price)
        XCTAssertNotEqual(quote.published?.display, "2026-11-17T16:15:00-05:00")
        let number = try JSONDecoder().decode(JSONValue.self, from: Data("1794963600".utf8))
        if case .number(let value) = number { XCTAssertEqual(value, 1794963600) } else { XCTFail("Expected numeric timestamp") }
    }
}
