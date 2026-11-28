#!/usr/bin/env bash
# Run as sunny, not root. sudo prompts privately for the OS prerequisites only.
set -euo pipefail
umask 077
export PATH="$HOME/.local/bin:$PATH"
cd "$HOME/codex-workspace"

printf '\nInstalling Ubuntu sandbox prerequisites (sudo may ask for your password).\n'
sudo apt-get update
sudo apt-get install -y bubblewrap apparmor-profiles apparmor-utils
profile=/etc/apparmor.d/bwrap-userns-restrict
if [[ ! -f "$profile" ]]; then
    sudo install -m 0644 /usr/share/apparmor/extra-profiles/bwrap-userns-restrict "$profile"
fi
sudo apparmor_parser -r "$profile"

printf '\nChecking the Codex sandbox.\n'
codex sandbox -- /usr/bin/true

if ! codex login status; then
    printf '\nSign in yourself using the link and fresh code shown below.\n'
    codex login --device-auth
fi

# Bootstrap establishes the private control socket and managed package. Its
# PID-managed process is then stopped so systemd owns the persistent process.
systemctl --user stop codex-homelab.service
codex app-server daemon bootstrap --remote-control
codex app-server daemon stop
systemctl --user restart codex-homelab.service

printf '\nWaiting for authenticated remote enrollment.\n'
for attempt in {1..12}; do
    if codex remote-control pair --json; then
        printf '\nUse that short-lived pairing code in ChatGPT on your phone.\n'
        printf 'Phone pairing and an actual task must succeed before access is verified.\n'
        exit 0
    fi
    sleep 5
done
journalctl --user -u codex-homelab.service -n 30 --no-pager
printf '\nEnrollment did not finish. Do not assume mobile access works yet.\n' >&2
exit 1
