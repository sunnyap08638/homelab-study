# Mount Olympus for iPhone

A native SwiftUI app with Home, Server, Litai, Classes, and Settings. Litai is
your daily briefing section with inbox, holdings, market watch, news and traffic.
Server status is native; administration and Clio publishing open the existing
private dashboard. No new public endpoint is created.

Settings → Email & Robinhood accounts adds each Gmail or Outlook account through
its own system-browser consent flow. Configure one server OAuth client first;
repeat Add another Gmail for every address. Server tokens stay on Mount Olympus.
Classes → Connect / manage NJIT Canvas accepts an owner access token over private
HTTPS and stores it encrypted only on the server. Assignments refresh every
15 minutes. Watch quotes can refresh every five minutes, holdings every fifteen.
See [backend connection and privacy details](../../dashboard/litai/README.md).

The source project and signing target remain named Litai to preserve the existing
bundle and Keychain identity; the installed Home Screen name is Mount Olympus.
On November 18, 2026, the user enabled signing and Developer Mode and authorized
installation. The signed Release build was installed and successfully launched
on Sunny’s physical iPhone, preserving `com.mountolympus.Litai` and its app data.
The current Personal Team provisioning profile expires November 25, 2026 at
9:34 a.m. Eastern; rebuild and reinstall before or after that expiry.

## Privacy and behavior

- HTTPS over your existing Tailscale network; no new public ingress.
- Mount Olympus login in the iPhone Keychain using
  `kSecAttrAccessibleWhenUnlockedThisDeviceOnly`. No Robinhood/email tokens on the phone.
- The network client rejects redirects, has no shared cookie/URL cache, and only
  calls a fixed list of dashboard and Litai API endpoints. ATS remains enabled.
- Last successful data is protected with complete iOS file protection, excluded
  from backups and discarded after one day. Offline/error/source timestamps are
  visible. Signing out deletes the local cache and Keychain entry.
- App content is blurred while inactive. No analytics SDK or tracking/location
  access. Source articles and videos open only when tapped.
- The phone refreshes while active and on return to the foreground. iOS does not
  guarantee an exact background network fetch every morning.
- Settings → **Enable 6 a.m. iPhone reminder** requests notification permission
  and schedules a local reminder at 6 a.m. America/New_York, including daylight
  saving changes. It says to open your briefing, not that unverified data is ready.
  The detailed 6 a.m. report is separately scheduled through Codex. A rich remote
  push to this native app would require APNs signing and provider setup; none was
  purchased or silently configured.

## Build and install

1. Complete Xcode's first-launch setup if it requests Apple components. Do not
   accept an agreement on someone else's behalf. Xcode 26.6 and iOS 26.5 SDKs
   were found on this Mac; its system Simulator/device components initially
   needed setup.
2. Open `Litai.xcodeproj` in Xcode. The local Swift package `LitaiCore` contains
   the response models and URL security policy. No remote package is required.
3. Select the **Litai** target → **Signing & Capabilities** → choose your own
   Apple Account/Personal Team. If necessary choose a unique bundle identifier.
   This checkout now has the user-selected development team. Signing private
   keys remain in the Mac Keychain; no signing secret is stored in the project.
4. Connect and unlock your iPhone. Trust the Mac and enable Developer Mode if
   iOS requests it. Choose that phone as the run destination and press Run.
5. Connect Tailscale on the phone, open Litai, and sign in with the existing
   Mount Olympus dashboard username/password. The default URL is
   `https://homeserver.tail7acae5.ts.net`.
6. Open Settings to enable the private 6 a.m. reminder if desired. Use Settings → Email & Robinhood accounts to connect each provider.
   Add Canvas under Classes; traffic/video keys still need server setup.

A free Apple Account can use a Personal Team to test on a personal device.
Apple documents seven-day limits for Personal Team provisioning; periodic
rebuilding/reinstallation may be needed. TestFlight/App Store distribution
requires the appropriate developer membership and explicit user authorization.
The installed build uses the user-configured Apple Development identity.
No paid membership, App Store submission or terms acceptance was performed. See [Apple's account overview](https://developer.apple.com/help/account/basics/about-your-developer-account)
and [membership overview](https://developer.apple.com/help/account/membership/programs-overview).

Useful commands from the HomeLab repository root (per-command `DEVELOPER_DIR`
leaves your Mac's global developer-directory setting alone):

```sh
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer \
  swift test --package-path ios/Litai --scratch-path /tmp/litai-core-build
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer \
  xcodebuild -project ios/Litai/Litai.xcodeproj -scheme Litai \
  -configuration Debug -destination 'generic/platform=iOS' \
  -derivedDataPath /tmp/litai-ios-build CODE_SIGNING_ALLOWED=NO build
```

The second command produces an unsigned development build; it cannot itself
install on a physical iPhone. Use Xcode with your own signing team for that step.

## Tests and current verification

`LitaiCore` has tests for private-address validation, rejection of credentialed
or unsafe links, mixed timestamp formats, and unknown quotes remaining unavailable
instead of turning into zero. The Python backend separately tests read-only MCP
calls, encryption, account selection, complete pagination and email privacy in
notifications. Both the unsigned physical-iPhone build and Simulator build succeeded. All four
native core tests passed, and the native models decoded the actual deployed API
with 64 positions and its daily report. The Mac’s missing Xcode components were
installed, including the iOS 26.5 simulator. Physical installation was initially deferred. After the user enabled signing
and Developer Mode, the latest signed Release build was installed on the paired
iPhone and `devicectl` confirmed successful app launch on November 18, 2026.

Native Today → Holdings navigation was visually verified in the iPhone Simulator
using an explicitly labeled real-data preview. No mock prices were shown as live.

## Connection troubleshooting update

Google setup is available in Settings → Email & Robinhood accounts → Set up
Google connection. Complete one-time Cloud configuration, save the client secret
through the secure form, then add each Gmail account separately. No secret is
saved on the phone. Robinhood setup uses desktop login; the iPhone now explains
that path instead of opening the provider's blocked mobile flow. Canvas uses
Canvas dashboard favorites when active enrollment lists contain historical
courses beyond the twenty-course limit, and displays the resulting coverage.

The functional connection repair was installed and launched as version 1.0 (1).
A follow-up 1.0 (2) build with the verified localhost reconnection instructions
is prepared; its install attempt found the iPhone disconnected. Robinhood was verified connected
through a temporary localhost:8790 SSH callback and now refreshes independently
on Mount Olympus. The native reconnection instructions describe that tested
loopback path. Canvas is verified ready with nine dashboard favorites. Google
client creation and test-user configuration are separate from mailbox consent;
Gmail does not become connected until its client secret is saved securely and
the owner completes each account's OAuth approval.


## Prepared 1.0(3): calendar and email read status

This signed source revision adds Calendar and What’s coming up today (Google
events plus Canvas deadlines), native calendar account/selection controls, a
plain-text email detail reader, and separate read-status consent/preferences.
The same bundle ID/Team preserves the existing login. A successful build is not
an install: obtain approval, deploy the matching backend, then install on the
paired iPhone. Google Calendar API and its callback/scopes must be configured
and each account must separately consent. Existing Gmail grants remain read-only
until explicitly upgraded. See dashboard/litai/README.md for exact setup,
permission disclosures and the focused deployment manifest.

Backend update status, November 18: deployed and private access verified. The
1.0(3) install attempt failed with a paired-device connection reset; the signed
package remains ready at `/tmp/mount-olympus-agenda/Build/Products/Release-iphoneos/Litai.app`.
Connect the iPhone by USB and unlock it before retrying. Do not claim this build
is installed until devicectl verifies success and the installed version.

Verified phone update, November 18: devicectl installation succeeded, and the
iPhone app inventory reports Mount Olympus version 1.0, build 3, bundle
com.mountolympus.Litai. Launch was denied because the phone was locked; unlock
and open the installed app. No new signing identity or bundle ID was used.

## Prepared 1.0(4): in-app briefing and school commute

The detailed chat automation is paused at the owner's request. Today displays
one compact factual briefing assembled on Mount Olympus, with source freshness,
calendar events, Canvas deadlines, email counts, holdings/news/filings and traffic.
The existing 6 a.m. local reminder still opens the app. It is a private reminder,
not a server-content push notification.

Traffic → Set up Ewing ↔ NJIT commute configures Monday–Thursday travel, a usual
7 a.m. departure, fixed endpoints, a parking buffer, and a return estimate from
the last timed course event. The town-center/campus defaults are approximate;
replace them in the app for better travel-time estimates. A manual check supports
variable returns, while stale/missing calendar data produces an explicit fallback.
TomTom's key can be saved in the secure connection form; no key belongs in chat.
See the backend README for quota, forecast and incident coverage details.

This is a prepared build, not proof of deployment or installation. The owner
requires approval before the new backend files, two commute routes, or the new
physical-phone build are installed. The installed 1.0(3) remains the last verified
phone version until the new deployment/installation is separately confirmed.

Verified November 22: the matching commute backend was deployed and Mount
Olympus 1.0(4) was installed over the existing wireless iPhone pairing. Physical
app inventory confirmed build 4 and the app launched successfully. Open Litai →
Today for the summary and Traffic for commute setup. Traffic still needs its
TomTom key; approximate endpoints can be refined in the app.
