# Continue the always-on Codex setup

Updated 2026-11-28. This is a durable summary of the Mac conversation
**Enable Always-On Homelab Codex**, not a migration of its full history.

## User intent

Sunny wants to work on projects from the phone when the MacBook and gaming PC
are off. At the beginning of work, the selected project should check GitHub
for the latest version. Conversation context should survive switching devices.
The user explicitly approved private synchronization of all twelve projects.

## Implemented architecture

Ubuntu is the execution host. Its user systemd service runs official Codex CLI
0.172.0 with authenticated remote control and a private Unix socket. The Mac's
SSH alias is `codex-homelab`; the phone paired directly to `homeserver`.
User lingering was already enabled, allowing startup without an SSH login.
The service has two-core CPU and 2 GiB memory limits to preserve homelab capacity.
No public listener, router forwarding or new Tailscale Serve route was added.

GitHub holds committed source and context notes. Saved conversations and live
Codex state remain on Ubuntu. Existing local Mac chats remain on the Mac.
The Mac and phone can work against the same Ubuntu conversation. Mac-only
desktop apps, browser logins, tools and credentials need their own local tasks
or separately authorized Ubuntu setup.

The setup code is in the private repository
<https://github.com/sunnyap08638/codex-homelab>. On Ubuntu it is checked out at
`/home/sunny/codex-workspace/projects/codex-homelab`.

## Project locations and GitHub destinations

All Ubuntu paths below are under `/home/sunny/codex-workspace/projects/`.
Dedicated project repositories use `homelab-sync`; the setup uses `main`.

| Folder | Private GitHub repository | Branch |
| --- | --- | --- |
| codex-homelab | sunnyap08638/codex-homelab | main |
| homelab | sunnyap08638/workspace-homelab | homelab-sync |
| signaldesk | sunnyap08638/workspace-signaldesk | homelab-sync |
| rental-tracker | sunnyap08638/workspace-rental-tracker | homelab-sync |
| clio | sunnyap08638/workspace-clio | homelab-sync |
| resume | sunnyap08638/workspace-resume | homelab-sync |
| portfolio | sunnyap08638/workspace-portfolio | homelab-sync |
| cs288 | sunnyap08638/workspace-cs288 | homelab-sync |
| cs341 | sunnyap08638/workspace-cs341 | homelab-sync |
| shopify | sunnyap08638/workspace-shopify | homelab-sync |
| weekly-calendar | sunnyap08638/workspace-homelab | workspace-weekly-calendar |
| notetaking | sunnyap08638/workspace-homelab | workspace-notetaking |
| kairos | sunnyap08638/workspace-homelab | workspace-kairos |

GitHub throttled creation after ten repositories. The last three projects use
isolated branches in the existing private workspace repository, with separate
Ubuntu checkouts. All destinations were verified private; GitHub Actions were
disabled on these sync copies. Existing public/upstream remotes remain intact.
Ubuntu uses repository-scoped write-enabled deploy keys, not the Mac's OAuth
token. Credentials, databases and installed dependencies were excluded.

## Commands and expected behavior

Both machines have a private registry at
`~/.config/codex-homelab/projects.json` and launchers in `~/.local/bin`.

```bash
# On the Mac: connect to Ubuntu, fetch first, then open the resume picker.
~/.local/bin/project-codex homelab

# Start a new Ubuntu conversation, or resume one by its ID.
~/.local/bin/project-codex homelab --new
~/.local/bin/project-codex homelab --session SESSION_ID

# Noninteractive preflight, suitable for the phone's agent shell.
~/.local/bin/project-codex homelab --check

# Operate on the current machine's registered checkout.
~/.local/bin/project-sync status all
~/.local/bin/project-sync pull homelab
~/.local/bin/project-sync save homelab -m "Describe the task changes"
```

The startup preflight fetches GitHub, fast-forwards a clean old checkout and
preserves in-progress edits when the latest remote commit is already present.
It stops if updating would overwrite edits or require a merge. A local-ahead
checkout retains its commits and reports that they still need pushing.
`project-sync pull` requires a clean checkout. `save` stages nonignored changes,
commits and pushes; use it only when every pending file belongs to the task.
Otherwise stage and commit the task's files explicitly, then push.
Never reset, force-push or discard changes to resolve synchronization conflicts.

Ubuntu's `/home/sunny/codex-workspace/AGENTS.md` describes the startup and
context-update workflow. `PROJECTS.md` there lists registered paths. Each
project has `PROJECT_CONTEXT.md` for confirmed decisions and unfinished work.
These development copies are separate from application deployment directories.

## Native history transfer limitation

The Mac app saved the SSH HomeLab project at
`/home/sunny/codex-workspace/projects/homelab`. Repository aliases were aligned
with the Mac sources, and the app recognized `codex-homelab` as a handoff host.
The user did not see the documented footer option, so another chat attempted
the supported handoff tool for this conversation.

That attempt failed during preparation: cross-host handoff rejected this
chat's paginated history. The user reported that nothing was copied. This is
distinct from the working SSH connection and Git source synchronization.
The available `codex migrate-rollouts` command only converts legacy history
to paginated history; no reverse conversion was found in the checked CLI or
documentation. No database changes or manual live-state copying were attempted.

For continuation now, start a new chat in the Ubuntu HomeLab project and read
`PROJECT_CONTEXT.md` plus this file. Resume that same remote conversation from
the other device later. The original Mac conversation remains the full record.
Do not describe these notes as a migrated transcript or retry the unsupported
transfer unless a newer version explicitly supports paginated cross-host history.

## Verified setup results

- Real Codex command execution returned hostname `homeserver`.
- The user completed direct phone pairing.
- The shared app-server history interface exposed the saved phone conversation
  to an SSH client without copying its transcript.
- Eight integration tests passed on macOS and Ubuntu.
- All thirteen source/GitHub/Ubuntu commit IDs matched with clean working trees
  at final setup verification.
- A live context update traveled Ubuntu → GitHub → Mac → GitHub → Ubuntu.
- The Mac remote launcher and a shared-branch project preflight both succeeded.

## Readable message archive

After the native handoff failure, the history-reading tool successfully paged
through this chat's visible messages. A snapshot containing 73 user/assistant
messages across 11 turns was saved in Markdown and HTML at:

`/home/sunny/codex-conversation-archive/01a21f9f-73a9-74b3-859e-74649ae4e8d2/`

Read `conversation.md` from a homelab chat or terminal; `conversation.html` is a
standalone readable version with no external assets. The directory is private
to the Ubuntu user and outside Git repositories. Local archive files are also
Git-ignored. Matching checksums verified the Mac and Ubuntu copies.

This is a point-in-time text archive, not a native import or automatic live
history sync. Tool traces, hidden reasoning and attachment binaries are not
included. It may end during the response that created it. The original Mac
conversation remains the full live record; native cross-host transfer has not
succeeded. The archive can provide detailed source context to a new Ubuntu chat.
