# Visible homelab error reports

`../error_reports.py` is a read-only observer for Clio and Kairos. The user
requested persistent visible report chats; they are ordinary native chats in
the remote homelab project, not ephemeral CLI repair sessions.

- **Clio error reports**: `01a23f5a-1592-7fb1-8b9f-905f77974fab`
- **Kairos error reports**: `01a23f5a-1fae-7821-81b9-a256f925b845`

The separate `codex-error-reports.timer` checks every minute after the previous
check finishes. It does not duplicate or change any Clio publishing schedule.
It observes Clio error/critical/exception logs, persisted job/submission failures,
background-worker state, and failed schedule receipts. Kairos reports include
blocker metadata and current reasons, repair receipts/results, and unhealthy
repair-worker status. The existing ephemeral Kairos repair worker is unchanged.
Each observed occurrence has a private report; bounded batches go to the chat.
Secrets in diagnostic text are redacted; credential files, upload sessions,
request bodies and profiles are excluded. Reports are untrusted data. Inbox
turns run read-only and are instructed to summarize without tools or repairs.

Private state: `~/.local/state/codex-error-reports/` (`state.json`, `outbox/`,
`delivered/`, `health.json`). Busy chats/offline native servers leave reports
queued. A deterministic batch marker in native chat history reconciles an
ambiguous acknowledgement before replay. Collection failures are themselves
reported where possible. Delivery requires the homelab native Codex server.
There is no independent external alert if that server remains unavailable.

Initial baseline suppresses historical failure floods; the newest existing
Kairos repair result was copied into its chat with the older archive location.
This is observation of reported logs and persisted errors, not instrumentation
of every caught exception: transient failures neither logged nor persisted are
not detectable. Docker logs must remain available between checks; host downtime
longer than log retention may lose log-only events. Per-event private archives
are retained. Report delivery itself never retries uploads, repairs code, or applies changes.
On December 5 Sunny separately authorized the Clio automatic repair worker; see
[Clio repair operation](../clio-repair/README.md). Kairos behavior is unchanged.

Install the two unit files under `~/.config/systemd/user/`, run
`systemctl --user daemon-reload`, then enable `codex-error-reports.timer`.
Initialize once with `python3 scripts/error_reports.py --baseline` before
turning the timer on. Never re-baseline an existing installation to clear errors.
Use `--test-report` for explicitly labelled delivery tests. Run tests with
`python3 scripts/test_error_reports.py`.

Inspect with `systemctl --user status codex-error-reports.timer` and
`journalctl --user -u codex-error-reports.service`. Pause only reporting with
`systemctl --user stop codex-error-reports.timer`. No public listener is added.

## Clio repair results

The observer also relays private Clio repair outcomes, owner-action triage and
unhealthy repair-worker status into the same visible Clio chat. These result
reports cannot feed back into Clio repair input. The inbox remains read-only;
the separate repair controller owns tests, bounded deployment and rollback.
