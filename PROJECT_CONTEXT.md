# HomeLab: shared project context

## Current goal

Keep Codex available from the phone while the MacBook and gaming PC are off.
Use Ubuntu as the shared execution host, with GitHub-backed project files and
saved conversations that can be resumed from another device.

Read [the detailed continuation notes](docs/CODEX_SESSION_HANDOFF.md) before
continuing the Codex setup. They summarize the original Mac conversation;
they are not an imported conversation transcript.

## Decisions and constraints

- Ubuntu host: `codex-homelab` over SSH; phone host label: `homeserver`.
- Shared development projects live under `/home/sunny/codex-workspace/projects`.
- The HomeLab development checkout uses branch `homelab-sync` and the private
  `homelab` remote. Existing upstream/public repositories were retained.
- Source synchronization must preserve uncommitted work and stop on conflicts.
- Keep credentials, live Codex state, dependencies and databases off GitHub.
- Development checkouts are separate from running services. Deployment and
  actions in external accounts need their own task authorization.
- Built-in cross-host Hand off rejected the paginated Mac chat. A custom
  experimental importer was subsequently implemented and succeeded: the same
  thread ID and title are now in the homelab's normal native history, with
  12 turns and 543 items from the 2026-11-28 01:11:54 America/New_York snapshot.
  A prior read-only message archive also remains available at
  `/home/sunny/codex-conversation-archive/01a21f9f-73a9-74b3-859e-74649ae4e8d2/`.
  It contains Markdown and HTML snapshots of visible user/assistant messages,
  excluding tool traces and attachment binaries. It is not committed to GitHub.
  The Mac original remains available. Continue the imported Ubuntu copy; this
  is a one-way snapshot, and later messages on the Mac do not merge into it.

## Completed work and validation

- Official Codex CLI 0.172.0 installed on Ubuntu; authenticated user systemd
  service `codex-homelab.service` was verified active.
- Ubuntu sandbox execution and phone pairing succeeded.
- Twelve projects plus the setup repository have private GitHub destinations
  and Ubuntu development checkouts; all 13 commit IDs matched across the Mac,
  GitHub and Ubuntu at the end of setup.
- Eight sync/startup integration tests passed on both machines, including
  conflict preservation and safe latest-version checks.
- A live Ubuntu-to-GitHub-to-Mac-and-back context-file round trip passed.
- The Mac app has a saved SSH HomeLab project on `codex-homelab`.
- An isolated same-ID native import was listed, paged and resumed successfully;
  a model turn recalled three historical branch names without tools. The
  normal homelab profile import then succeeded and was verified through the
  desktop connector. Repeating that import was a no-op.

## Next steps

Open **Enable Always-On Homelab Codex** on the homelab to continue the imported
native conversation. Resume that same Ubuntu conversation when changing devices;
starting a new chat does
not automatically supply earlier full transcripts. At task start, run
`~/.local/bin/project-codex homelab --check`. At task end, record the goal,
decisions, actual validation and remaining work here, then commit and push
only the task's changes. Do not overwrite the imported history with a newer
Mac snapshot after work has continued on Ubuntu. The custom importer is
experimental; built-in Hand off remains a separate unsupported path for this format.

## Jellyfin download requests — November 28, 2026

- User requested movie and TV downloads only on explicit request, per-request
  quality selection, and download safety checks.
- Deployed `scripts/media-downloads/` to `/home/sunny/media-downloads` on Ubuntu.
  Seerr is at `http://100.75.237.37:5055` over Tailscale. Radarr, Sonarr,
  Prowlarr, qBittorrent and the quarantine gate are installed; original Jellyfin
  libraries and its container are unchanged. YTS and Knaben search passed.
- Quality profiles are 720p, 1080p (default), and 4K/2160p, without automatic
  upgrades. No watchlist sync or automatic collection was configured.
- Incoming torrents are isolated from library managers. The gate scans an
  independent staging copy, checks paths/types, runs ClamAV and ffprobe, then
  explicitly submits a copy import. Large files use overlapping byte scans with
  reduced container-aware coverage; checks do not guarantee safety.
- User systemd `media-downloads.service` supervises the expected USB drive,
  stale bind mounts, and a 20 GiB free-space floor. Secrets and live configuration
  remain outside Git. Operating details are in `scripts/media-downloads/README.md`.
- Ten local tests passed. The live scanner accepted a generated video, blocked
  the harmless EICAR test signature and a renamed non-video, and promoted a checked
  copy through a fake import API without touching a real library.
- Seerr setup is complete. The user signed in, enabled the Movies and Shows
  libraries, and the assistant finished the final services screen. Both Seerr
  connection tests passed with all three quality profiles and the expected root
  folders; the safety gate reported ready. No movie/TV downloads were started
  during setup; validate the complete torrent-to-library route using the user's
  first requested title.

## Jellyfin import repair — December 1, 2026

- Checked all three user requests. Only Godzilla Minus One (2023) had downloaded;
  the approved 10,026,873,186-byte video was never imported because the gate sent
  a lowercase torrent ID while Radarr tracked the uppercase form. Radarr then
  tried to identify the opaque hash directory as a movie and imported nothing.
- Corrected ID normalization and import verification. The gate now reconciles
  real import history and marks unsuccessful/expired commands for review without
  blocking unrelated downloads. Thirteen tests passed locally and on Ubuntu.
  Previous source/image and the original report were preserved for rollback/audit.
- Verified the approved movie's SHA-256 still matched its original scan report,
  retried the copy import, and refreshed Jellyfin and Seerr. Godzilla Minus One
  appeared in SunnyAp's library (Jellyfin item `8d34f5300ee8bb2ba64a9d64fcffa574`),
  and a direct video range request returned HTTP 206 with 1024 bytes.
  Seerr marks it available and the gate confirms imported. Private evidence:
  `~/media-downloads/config/gate/verification.json`.
- Godzilla Minus Zero and Ramayana: Rise of a Legend have not downloaded. Radarr
  lists both as in cinemas, with minimum availability `released` and no digital
  or physical release date. Fresh searches returned zero passing releases for
  either request; their requested quality and eligibility rules were preserved.

## Movie-only sharing links

- User requested a sendable movie link that grants no other homelab access.
  Implemented `scripts/movie-share/` and installed in `/home/sunny/movie-share`.
- The private manager reuses the Mount Olympus login, lists Jellyfin movies,
  creates 720p/1080p browser copies, and creates/revokes links with 6/24/48-hour
  or 7-day expiry. Tokens are shown once and stored only as SHA-256 hashes.
- The public player is a separate read-only Docker container with no network
  interface, no library mount, credentials, admin routes or Docker socket. Its
  only writable mount holds a local Unix socket. It reads only the public share
  registry and prepared copies, checking share-scoped signed cookies and live
  expiry/revocation on media requests. Original media is never modified.
- Ten access/range/path tests passed on Mac and Ubuntu. A real temporary FFmpeg
  job produced an MP4, the installed player served HTTP 206, and revocation made
  the existing playback cookie fail with 404. Test shares/videos were removed.
  Generic player layout was browser-checked; authenticated admin API listed 28
  movies. Browser Basic-auth prevented admin UI interaction in the preview tab.
- Activation remains blocked by host permissions: unprivileged `tailscale serve`
  returned `Access denied: serve config denied` and requested sudo. Existing
  private 443/8443 routes are unchanged. Public Funnel is NOT enabled.
- User's final activation command:
  `ssh -t codex-homelab 'sudo bash /home/sunny/movie-share/enable-sharing.sh'`.
  The reviewed helper preserves routes, adds private `/movie-shares` on 443 and
  public port 10000 pointing only to the player Unix socket. Tailscale may require
  its own Funnel web approval. Then verify external HTTPS, private manager UI,
  real browser playback, and revocation before declaring public sharing ready.

## Clio and Kairos visible error chats — December 3, 2026

- Added a read-only Ubuntu observer and minute timer; normal Clio schedules and
  the existing Kairos repair worker are unchanged. See
  `scripts/error-reporting/README.md` for chat IDs, coverage and operation.
- Both native chats are visible through the remote app history. Labelled test
  reports reached both, and the latest existing Kairos repair result was copied
  to its chat. Six tests cover redaction, diagnostic-field selection, durable
  deduplication, busy/offline delivery and ambiguous-acknowledgement recovery.
- Private reports/outbox stay outside Git. Unlogged/unpersisted transient
  exceptions cannot be detected, and native Codex downtime delays chat delivery.

## Clio automatic repair — December 5, 2026

Sunny authorized automatic diagnosis, tested fixes and guarded deployment for Clio.
The separate clio-repair.timer consumes private diagnostic events every five minutes;
existing publishing schedules and the unrelated Kairos worker are unchanged. Codex
proposes an isolated source patch using workspace-write and on-request approvals.
A controller requires a new failing-before/passing-after regression, unchanged
protection tests, permitted method-only diffs, matching live baselines, a drained
media/upload window, deployed hash/health verification and rollback on failure.
It preserves permission, approval, quota, account, dedup and no-replay controls.
Blocked accounts/providers and expected content rejections are triaged separately.
Private state lives in ~/.local/state/clio-repair; repair outcomes go to the existing
visible Clio error reports chat. Fourteen repair tests and six observer tests pass.
The user-level timer is enabled and active. The first live scan triaged one expected
quality rejection, three account/permission reports and three provider/rate reports;
it deferred Codex diagnosis because live host load/RAM failed the resource guard.
No code fix or production deployment is claimed from that scan. Remaining validation:
observe the first real eligible patch through the regression/deployment gate when
resource headroom permits. Existing publishing remains unpaused and daily clipping
enabled; neither setting was changed by repair activation.
See scripts/clio-repair/README.md for controls, limits and review-only cases.
