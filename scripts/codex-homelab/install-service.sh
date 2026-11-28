#!/usr/bin/env bash
set -euo pipefail
umask 077
source_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
mkdir -p "$HOME/.config/systemd/user" "$HOME/codex-workspace"
install -m 600 "$source_dir/codex-homelab.service" "$HOME/.config/systemd/user/codex-homelab.service"
systemctl --user daemon-reload
systemctl --user enable codex-homelab.service
printf 'Installed and enabled codex-homelab.service.\n'
printf 'After login: systemctl --user start codex-homelab.service\n'
printf 'User lingering must be enabled for startup without an SSH login.\n'
