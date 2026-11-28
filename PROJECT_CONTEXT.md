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
