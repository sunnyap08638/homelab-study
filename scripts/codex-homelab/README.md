# Codex on the always-on Ubuntu homelab

This installs official Codex CLI 0.172.0 for the `sunny` user on `homeserver`
(`100.75.237.37`). It uses OpenAI-hosted inference and runs tools on Ubuntu.
Neither the MacBook nor gaming PC is needed for that work. Ubuntu, its internet
connection, and OpenAI account access must remain available.

The CLI remote-control transport is experimental. The public mobile guide
describes desktop-app pairing; direct Linux-to-mobile compatibility needs an
actual pairing and phone test before it can be considered working.

## Install and sign in

The package and service were installed on 2026-11-28 UTC. ChatGPT sign-in,
Ubuntu sandbox execution, authenticated enrollment as `homeserver`, and pairing
code generation succeeded. Pairing from the actual phone remains pending.
The service waits for a successful login before starting. Use the helper below
for a fresh account setup; use `codex remote-control pair --json` for a new
phone pairing code on an already authenticated installation.

To finish the staged installation from a Mac terminal:

```bash
ssh -t sunny@100.75.237.37 'bash ~/.local/share/codex-homelab/setup/finish-setup.sh'
```

The helper asks for the Ubuntu sudo password privately, installs the official
Ubuntu sandbox prerequisites and AppArmor profile, checks sandbox execution,
starts a fresh ChatGPT device login if needed, restarts Codex under systemd,
and requests a pairing code. It preserves the global AppArmor restriction.
It stops any bootstrap PID-managed daemon before the systemd service starts,
so only one process owns the private control socket.

For a fresh installation:

Copy this directory to Ubuntu, then run there:

```bash
python3 install.py
bash install-service.sh
bash finish-setup.sh
systemctl --user status codex-homelab.service --no-pager
```

The installer verifies the pinned package's SHA-256, preserves the complete
official bundle and its sandbox helpers, and refuses to overwrite a different
existing `~/.local/bin/codex` command. It creates a configuration only when no
configuration exists, with `workspace-write` and `on-request` approvals.
Account credentials remain in the server's private Codex state directory.

`loginctl show-user sunny -p Linger` must report `Linger=yes` for the service to
start at boot before an SSH login. This was already enabled on this host.
The foreground app-server process belongs to systemd, which restarts it after
failures. It uses Codex's private default Unix control socket, allowing the
CLI pairing command to reach the same process. A bare foreground
`remote-control --no-daemon` process enrolled successfully but did not expose
that socket and cannot be used by the pairing command.
It receives at most two CPU cores and 2 GiB RAM, with memory pressure starting
at 1 GiB, to leave capacity for existing homelab services. Large builds may
need these limits adjusted.

## Pair and verify

After authentication and successful remote registration, generate a fresh,
short-lived pairing code:

```bash
~/.local/bin/codex remote-control pair --json
```

Open ChatGPT on the phone, using the same account and workspace, and open
**Codex** (or **Remote** on older app versions). Use the add-device/manual-code
flow if it is offered. Pairing must be confirmed from the actual phone; a
running service alone is insufficient evidence.

Test a prompt that reads the hostname and writes a small file in
`/home/sunny/codex-workspace`. Then disconnect the Mac and verify a second prompt
from the phone. Also restart the service and reconnect from the phone. Do not
power-cycle Ubuntu solely for this check because it runs other applications.

The initial working directory is `/home/sunny/codex-workspace`. Existing projects
include `/home/sunny/project-clio`, `/home/sunny/signaldesk`,
`/home/sunny/rental-tracker`, and `/home/sunny/auto-apply-homelab`. Select the
specific project when starting work. This installation does not copy Mac-only
files, chats, plugins, or browser sessions to Ubuntu.

If native mobile pairing is unavailable, Codex CLI can still run independently
on Ubuntu through a phone SSH client over Tailscale. A browser frontend would
be a separate integration, not proof that native mobile pairing works.

## Operations

```bash
# Health and logs
systemctl --user status codex-homelab.service --no-pager
journalctl --user -u codex-homelab.service -n 60 --no-pager
~/.local/bin/codex login status

# Restart or stop
systemctl --user restart codex-homelab.service
systemctl --user disable --now codex-homelab.service

# Terminal fallback
cd ~/codex-workspace
~/.local/bin/codex
```

No public listener, router port forwarding, or Tailscale Serve route is needed
for the native outbound remote-control relay. Existing dashboard and Mneme
routes are preserved. Phone SSH fallback uses the existing private Tailscale
network.

Sources: [CLI remote-control command](https://learn.chatgpt.com/docs/cli/reference#codex-remote-control),
[remote connections](https://learn.chatgpt.com/docs/remote-connections),
[headless authentication](https://learn.chatgpt.com/docs/auth#login-on-headless-devices),
[Linux sandbox prerequisites](https://developers.openai.com/codex/concepts/sandboxing#prerequisites),
[pinned official release](https://github.com/openai/codex/releases/tag/rust-v0.172.0).
