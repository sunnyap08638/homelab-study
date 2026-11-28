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
- Native cross-host handoff of the original Mac chat failed during preparation
  because its history is paginated. No native chat was imported. A later
  read-only message archive was saved outside live Codex state at
  `/home/sunny/codex-conversation-archive/01a21f9f-73a9-74b3-859e-74649ae4e8d2/`.
  It contains Markdown and HTML snapshots of visible user/assistant messages,
  excluding tool traces and attachment binaries. It is not committed to GitHub.
  Preserve the original chat; use the archive and these notes in a new Ubuntu chat.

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

## Next steps

Start a new chat in the Ubuntu HomeLab project and read these notes. Resume
that same Ubuntu conversation when changing devices; starting a new chat does
not automatically supply earlier full transcripts. At task start, run
`~/.local/bin/project-codex homelab --check`. At task end, record the goal,
decisions, actual validation and remaining work here, then commit and push
only the task's changes. Do not retry this chat's native cross-host migration
without evidence that paginated-history transfer is supported.
